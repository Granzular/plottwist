"""Conservative Python generator for the first native DSP translation slice.

Only constructs with an implemented runtime mapping are emitted. This module
never executes generated code.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass

from .ir import (
    Assignment, BinaryExpression, ColonExpression, CommandCallExpression, Expression,
    ExpressionStatement, ForStatement, IfStatement, Literal, MatrixExpression,
    Name, RangeExpression, ReferenceExpression, Script, UnaryExpression,
    UnsupportedExpression, UnsupportedStatement, TranslationDiagnostic,
)
from .semantic import (
    ReferenceKind, SemanticAnalysis, analyze_script,
)


@dataclass(frozen=True, slots=True)
class CodeGenerationResult:
    success: bool
    python_code: str
    error: str | None = None
    diagnostics: tuple[TranslationDiagnostic, ...] = ()


_FUNCTIONS = {
    "bilinear": "_mt.bilinear",
    "rng": "_mt.rng",
    "randn": "_mt.randn",
    "fprintf": "_mt.fprintf",
    "string": "_mt.string",
    "figure": "_mt.figure",
    "subplot": "_mt.subplot",
    "plot": "_mt.plot",
    "stem": "_mt.stem",
    "grid": "_mt.grid",
    "title": "_mt.title",
    "xlabel": "_mt.xlabel",
    "ylabel": "_mt.ylabel",
    "xline": "_mt.xline",
    "xlim": "_mt.xlim",
    "zplane": "_mt.zplane",
    "clear": "_mt.clear",
    "clc": "_mt.clc",
    "close": "_mt.close",
    "butter": "_mt.butter",
    "filter": "_mt.filter",
    "freqz": "_mt.freqz",
    "fft": "_mt.fft",
    "ifft": "_mt.ifft",
    "sin": "np.sin",
    "tan": "np.tan",
    "cos": "np.cos",
    "abs": "np.abs",
    "angle": "np.angle",
    "unwrap": "_mt.unwrap",
    "log10": "np.log10",
    "tf2zp": "_mt.tf2zp",
    "impz": "_mt.impz",
    "nextpow2": "_mt.nextpow2",
    "length": "_mt.length",
    "size": "_mt.size",
    "all": "_mt.all",
    "max": "_mt.max",
}


class PythonGenerator:
    """Generate Python from the currently supported semantic subset."""

    def generate(self, analysis: SemanticAnalysis) -> CodeGenerationResult:
        if analysis.errors:
            messages = "; ".join(item.message for item in analysis.errors)
            return CodeGenerationResult(
                False, "", f"Semantic analysis failed: {messages}",
                analysis.diagnostics,
            )
        self._references = {id(item.expression): item for item in analysis.references}
        self._operators = {id(item.expression): item.mapping for item in analysis.operators}
        try:
            body = self._statements(analysis.script.statements)
        except (ValueError, TypeError, SyntaxError) as exc:
            return CodeGenerationResult(False, "", str(exc), analysis.diagnostics)
        if not body:
            return CodeGenerationResult(
                False, "", "No executable statements were generated.",
                analysis.diagnostics,
            )
        imports = [
            "import numpy as np",
            "from scipy import signal",
        ]
        # Keep output independent of Plottwist when no compatibility helpers
        # are required by the translated program.
        if any("_mt." in line for line in body):
            imports.append("from core.transpiler import matlab_compat as _mt")
        code = "\n".join(imports) + "\n\n" + "\n".join(body) + "\n"
        try:
            ast.parse(code)
        except SyntaxError as exc:
            return CodeGenerationResult(
                False, "", f"Generated invalid Python: {exc}",
                analysis.diagnostics,
            )
        return CodeGenerationResult(True, code, diagnostics=analysis.diagnostics)

    def _statements(self, statements: tuple, indent: int = 0) -> list[str]:
        output: list[str] = []
        pad = "    " * indent
        for statement in statements:
            if isinstance(statement, Assignment):
                if len(statement.targets) == 1 and isinstance(statement.targets[0], ReferenceExpression):
                    target = statement.targets[0]
                    resolution = self._references.get(id(target))
                    if resolution is None or resolution.kind != ReferenceKind.ARRAY_INDEX:
                        raise ValueError("Indexed assignment target has no array-index resolution.")
                    if not isinstance(target.base, Name):
                        raise ValueError("Only named arrays can be assigned through an index.")
                    indices = ", ".join(
                        self._index_argument(arg, target.base.value, position, len(target.arguments))
                        for position, arg in enumerate(target.arguments)
                    )
                    output.append(
                        f"{pad}{target.base.value} = _mt.set_index({target.base.value}, ({indices}), {self._expr(statement.value)})"
                    )
                elif all(isinstance(target, Name) for target in statement.targets):
                    lhs = ", ".join(target.value for target in statement.targets)
                    output.append(f"{pad}{lhs} = {self._expr(statement.value)}")
                else:
                    raise ValueError("This indexed/destructuring assignment form is not supported.")
            elif isinstance(statement, ExpressionStatement):
                output.append(f"{pad}{self._expr(statement.expression)}")
            elif isinstance(statement, IfStatement):
                for index, branch in enumerate(statement.branches):
                    keyword = "if" if index == 0 else "elif"
                    output.append(f"{pad}{keyword} {self._expr(branch.condition)}:")
                    nested = self._statements(branch.body, indent + 1)
                    output.extend(nested or [pad + "    pass"])
                if statement.else_body:
                    output.append(f"{pad}else:")
                    nested = self._statements(statement.else_body, indent + 1)
                    output.extend(nested or [pad + "    pass"])
            elif isinstance(statement, ForStatement):
                if not isinstance(statement.iterable, RangeExpression):
                    raise ValueError("Only MATLAB colon ranges are supported as for-loop iterables.")
                output.append(f"{pad}for {statement.variable.value} in np.asarray({self._expr(statement.iterable)}).flat:")
                nested = self._statements(statement.body, indent + 1)
                output.extend(nested or [pad + "    pass"])
            elif isinstance(statement, UnsupportedStatement):
                raise ValueError(f"Unsupported MATLAB statement: {statement.node_type}")
            else:
                raise ValueError(f"Unsupported statement type: {type(statement).__name__}")
        return output

    def _contains_end(self, expression: Expression) -> bool:
        if isinstance(expression, Name):
            return expression.value == "end"
        if isinstance(expression, BinaryExpression):
            return self._contains_end(expression.left) or self._contains_end(expression.right)
        if isinstance(expression, RangeExpression):
            return self._contains_end(expression.start) or self._contains_end(expression.end) or (
                expression.step is not None and self._contains_end(expression.step)
            )
        if isinstance(expression, UnaryExpression):
            return self._contains_end(expression.operand)
        return False

    def _index_argument(
        self, expression: Expression, base: str, position: int, count: int
    ) -> str:
        if isinstance(expression, ColonExpression):
            return "slice(None)"
        if isinstance(expression, RangeExpression):
            start = self._index_expr(expression.start, base, position, count)
            stop = self._index_expr(expression.end, base, position, count)
            step = (
                self._index_expr(expression.step, base, position, count)
                if expression.step is not None else "1"
            )
            return f"_mt.index_range({start}, {step}, {stop})"
        return self._index_expr(expression, base, position, count)

    def _index_expr(
        self, expression: Expression, base: str, position: int, count: int
    ) -> str:
        if isinstance(expression, Name) and expression.value == "end":
            return f"_mt.end_index({base}, {position + 1}, {count})"
        if isinstance(expression, BinaryExpression):
            mapping = self._operators.get(id(expression))
            if mapping is None:
                raise ValueError(f"Unresolved index operator: {expression.operator}")
            left = self._index_expr(expression.left, base, position, count)
            right = self._index_expr(expression.right, base, position, count)
            if mapping.reverse_operands:
                return f"({right} {mapping.python_operator} {left})"
            if mapping.meaning == "elementwise_logical_and":
                return f"np.logical_and({left}, {right})"
            if mapping.meaning == "elementwise_logical_or":
                return f"np.logical_or({left}, {right})"
            return f"({left} {mapping.python_operator} {right})"
        if isinstance(expression, UnaryExpression):
            mapping = self._operators.get(id(expression))
            if mapping is None:
                raise ValueError(f"Unresolved index unary operator: {expression.operator}")
            operand = self._index_expr(expression.operand, base, position, count)
            if mapping.meaning == "logical_not":
                return f"np.logical_not({operand})"
            return f"({mapping.python_operator}{operand})"
        return self._expr(expression)

    def _expr(self, expression: Expression) -> str:
        if isinstance(expression, Name):
            constants = {"pi": "np.pi", "eps": "np.finfo(float).eps"}
            return constants.get(expression.value, expression.value)
        if isinstance(expression, Literal):
            try:
                value = ast.literal_eval(expression.raw)
            except (ValueError, SyntaxError):
                if expression.kind == "number":
                    raise ValueError(f"Invalid MATLAB numeric literal: {expression.raw}")
                if expression.kind in {"char_array", "string"}:
                    # MISS_HIT token text is not consistently quote-preserving
                    # for command-form string arguments (for example: clear all).
                    return repr(expression.raw)
                raise ValueError(f"Unsupported MATLAB literal: {expression.raw}")
            return repr(value)
        if isinstance(expression, MatrixExpression):
            rows = ["[" + ", ".join(self._expr(item) for item in row) + "]" for row in expression.rows]
            if not rows:
                return "np.empty((0, 0))"
            if len(rows) == 1:
                return "np.array(" + rows[0] + ", ndmin=2)"
            return "np.array([" + ", ".join(rows) + "], ndmin=2)"
        if isinstance(expression, RangeExpression):
            start = self._expr(expression.start)
            end = self._expr(expression.end)
            step = self._expr(expression.step) if expression.step is not None else "1"
            return f"_mt.colon({start}, {step}, {end})"
        if isinstance(expression, ColonExpression):
            raise ValueError("Standalone colon indexing is not supported by this code-generation slice.")
        if isinstance(expression, UnaryExpression):
            mapping = self._operators.get(id(expression))
            if mapping is None:
                raise ValueError(f"Unresolved unary operator: {expression.operator}")
            operand = self._expr(expression.operand)
            if mapping.meaning == "conjugate_transpose":
                return f"_mt.ctranspose({operand})"
            if mapping.meaning == "nonconjugate_transpose":
                return f"_mt.transpose({operand})"
            if mapping.meaning == "logical_not":
                return f"np.logical_not({operand})"
            return f"({mapping.python_operator}{operand})"
        if isinstance(expression, BinaryExpression):
            mapping = self._operators.get(id(expression))
            if mapping is None:
                raise ValueError(f"Unresolved binary operator: {expression.operator}")
            left, right = self._expr(expression.left), self._expr(expression.right)
            if mapping.meaning == "matrix_multiplication":
                return f"_mt.mtimes({left}, {right})"
            if mapping.meaning == "matrix_power":
                return f"_mt.mpower({left}, {right})"
            if mapping.meaning == "matrix_right_division":
                return f"_mt.mrdivide({left}, {right})"
            if mapping.meaning == "matrix_left_division":
                return f"_mt.mldivide({left}, {right})"
            if mapping.reverse_operands:
                return f"({right} {mapping.python_operator} {left})"
            if mapping.meaning == "elementwise_logical_and":
                return f"np.logical_and({left}, {right})"
            if mapping.meaning == "elementwise_logical_or":
                return f"np.logical_or({left}, {right})"
            if mapping.meaning == "short_circuit_and":
                return f"(bool({left}) and bool({right}))"
            if mapping.meaning == "short_circuit_or":
                return f"(bool({left}) or bool({right}))"
            if mapping.helper:
                raise ValueError(f"Operator '{expression.operator}' requires an unimplemented helper: {mapping.helper}")
            return f"({left} {mapping.python_operator} {right})"
        if isinstance(expression, ReferenceExpression):
            resolution = self._references.get(id(expression))
            if resolution is None:
                raise ValueError("Reference has no semantic resolution.")
            if resolution.kind == ReferenceKind.ARRAY_INDEX:
                if not isinstance(expression.base, Name):
                    raise ValueError("Only named arrays can be indexed.")
                indices = ", ".join(
                    self._index_argument(arg, expression.base.value, position, len(expression.arguments))
                    for position, arg in enumerate(expression.arguments)
                )
                return f"_mt.index({expression.base.value}, ({indices}))"
            name = expression.base.value if isinstance(expression.base, Name) else ""
            target = _FUNCTIONS.get(name)
            if target is None:
                raise ValueError(f"Function '{name}' has no implemented code-generation mapping.")
            return f"{target}(" + ", ".join(self._expr(arg) for arg in expression.arguments) + ")"
        if isinstance(expression, CommandCallExpression):
            target = _FUNCTIONS.get(expression.name)
            if target is None:
                raise ValueError(f"Command-form function '{expression.name}' has no implemented mapping.")
            return f"{target}(" + ", ".join(self._expr(arg) for arg in expression.arguments) + ")"
        if isinstance(expression, UnsupportedExpression):
            raise ValueError(f"Unsupported MATLAB expression: {expression.node_type}")
        raise ValueError(f"Unsupported expression type: {type(expression).__name__}")


def generate_python(analysis: SemanticAnalysis) -> CodeGenerationResult:
    return PythonGenerator().generate(analysis)


def translate_script(script: Script) -> tuple[SemanticAnalysis, CodeGenerationResult]:
    analysis = analyze_script(script)
    return analysis, generate_python(analysis)
