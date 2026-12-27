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
from .standalone import make_standalone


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
        used_names = set(analysis.symbols)
        self._dependency_aliases = {}
        for dependency, base in (("np", "_pt_numpy"), ("signal", "_pt_signal"), ("plt", "_pt_pyplot")):
            alias = base
            while alias in used_names:
                alias += "_"
            used_names.add(alias)
            self._dependency_aliases[dependency] = alias
        self._numpy_alias = self._dependency_aliases["np"]
        self._script_symbols = analysis.symbols
        self._char_symbols = set()
        for statement in analysis.script.statements:
            if (
                isinstance(statement, Assignment)
                and isinstance(statement.value, Literal)
                and statement.value.kind == "char_array"
            ):
                self._char_symbols.update(
                    target.value for target in statement.targets
                    if isinstance(target, Name)
                )
        try:
            body = self._statements(analysis.script.statements)
        except (ValueError, TypeError, SyntaxError) as exc:
            return CodeGenerationResult(False, "", str(exc), analysis.diagnostics)
        if not body:
            return CodeGenerationResult(
                False, "", "No executable statements were generated.",
                analysis.diagnostics,
            )
        code = "\n".join(body) + "\n"
        try:
            code = make_standalone(code, dependency_aliases=self._dependency_aliases)
            ast.parse(code)
        except (SyntaxError, TypeError, ValueError) as exc:
            return CodeGenerationResult(
                False, "", f"Generated invalid or unresolved standalone Python: {exc}",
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
                    rhs = self._expr(statement.value)
                    resolution = self._references.get(id(statement.value)) if isinstance(statement.value, ReferenceExpression) else None
                    if resolution and resolution.function and resolution.function.returns_multiple_values:
                        function_name = resolution.function.matlab_name
                        maximum_outputs = 3 if function_name == "tf2zp" else 2
                        if len(statement.targets) > maximum_outputs:
                            raise ValueError(
                                f"MATLAB function '{function_name}' provides at most "
                                f"{maximum_outputs} outputs in the supported subset."
                            )
                        rhs = f"({rhs})[0]" if len(statement.targets) == 1 else f"({rhs})[:{len(statement.targets)}]"
                    output.append(f"{pad}{lhs} = {rhs}")
                else:
                    raise ValueError("This indexed/destructuring assignment form is not supported.")
            elif isinstance(statement, ExpressionStatement):
                generated = self._expr(statement.expression)
                output.extend(f"{pad}{line}" for line in generated.splitlines())
            elif isinstance(statement, IfStatement):
                for index, branch in enumerate(statement.branches):
                    keyword = "if" if index == 0 else "elif"
                    condition = self._expr(branch.condition)
                    output.append(f"{pad}{keyword} bool({self._numpy_alias}.asarray({condition}).item()):")
                    nested = self._statements(branch.body, indent + 1)
                    output.extend(nested or [pad + "    pass"])
                if statement.else_body:
                    output.append(f"{pad}else:")
                    nested = self._statements(statement.else_body, indent + 1)
                    output.extend(nested or [pad + "    pass"])
            elif isinstance(statement, ForStatement):
                if not isinstance(statement.iterable, RangeExpression):
                    raise ValueError("Only MATLAB colon ranges are supported as for-loop iterables.")
                output.append(f"{pad}for {statement.variable.value} in {self._numpy_alias}.asarray({self._expr(statement.iterable)}).flat:")
                nested = self._statements(statement.body, indent + 1)
                output.extend(nested or [pad + "    pass"])
            elif isinstance(statement, UnsupportedStatement):
                raise ValueError(f"Unsupported MATLAB statement: {statement.node_type}")
            else:
                raise ValueError(f"Unsupported statement type: {type(statement).__name__}")
        return output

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
            return f"{self._numpy_alias}.asarray(_mt.colon({start}, {step}, {stop}), dtype=int)"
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
            if mapping.meaning == "matrix_multiplication":
                return f"({left} * {right})"
            if mapping.meaning == "matrix_power":
                return f"({left} ** {right})"
            if mapping.meaning == "matrix_left_division":
                return f"({right} / {left})"
            if mapping.meaning == "elementwise_logical_and":
                return f"{self._numpy_alias}.logical_and({left}, {right})"
            if mapping.meaning == "elementwise_logical_or":
                return f"{self._numpy_alias}.logical_or({left}, {right})"
            return f"({left} {mapping.python_operator} {right})"
        if isinstance(expression, UnaryExpression):
            mapping = self._operators.get(id(expression))
            if mapping is None:
                raise ValueError(f"Unresolved index unary operator: {expression.operator}")
            operand = self._index_expr(expression.operand, base, position, count)
            if mapping.meaning == "logical_not":
                return f"{self._numpy_alias}.logical_not({operand})"
            return f"({mapping.python_operator}{operand})"
        return self._expr(expression)

    @staticmethod
    def _literal_value(expression: Literal):
        raw = expression.raw
        if expression.kind in {"char_array", "string"}:
            if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in {"'", '"'}:
                return raw[1:-1].replace(raw[0] * 2, raw[0])
        try:
            return ast.literal_eval(raw)
        except (ValueError, SyntaxError):
            return raw

    def _expr(self, expression: Expression) -> str:
        if isinstance(expression, Name):
            if expression.value == "end":
                raise ValueError("MATLAB 'end' is only valid inside an indexing expression.")
            if expression.value in self._script_symbols:
                return expression.value
            constants = {
                "pi": f"{self._numpy_alias}.pi",
                "eps": f"{self._numpy_alias}.finfo(float).eps",
                "true": "True",
                "false": "False",
                "NaN": f"{self._numpy_alias}.nan",
                "Inf": f"{self._numpy_alias}.inf",
            }
            return constants.get(expression.value, expression.value)
        if isinstance(expression, Literal):
            if expression.kind in {"char_array", "string"}:
                value = self._literal_value(expression)
                if not isinstance(value, str):
                    value = str(value)
                if expression.kind == "char_array":
                    return f"{self._numpy_alias}.array(list({value!r}), ndmin=2)"
                return repr(value)
            try:
                value = ast.literal_eval(expression.raw)
            except (ValueError, SyntaxError):
                if expression.kind == "number":
                    raise ValueError(f"Invalid MATLAB numeric literal: {expression.raw}")
                raise ValueError(f"Unsupported MATLAB literal: {expression.raw}")
            return repr(value)
        if isinstance(expression, MatrixExpression):
            if not expression.rows:
                return f"{self._numpy_alias}.empty((0, 0))"
            row_expressions = []
            for row in expression.rows:
                if not row:
                    raise ValueError("Empty rows inside MATLAB matrix construction are unsupported.")
                values = ", ".join(
                    f"{self._numpy_alias}.atleast_2d({self._expr(item)})"
                    for item in row
                )
                row_expressions.append(
                    f"{self._numpy_alias}.concatenate([{values}], axis=1)"
                    if len(row) > 1 else f"{self._numpy_alias}.atleast_2d({self._expr(row[0])})"
                )
            if len(row_expressions) == 1:
                return row_expressions[0]
            return f"{self._numpy_alias}.concatenate([{', '.join(row_expressions)}], axis=0)"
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
                return f"{self._numpy_alias}.logical_not({operand})"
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
                return f"{self._numpy_alias}.logical_and({left}, {right})"
            if mapping.meaning == "elementwise_logical_or":
                return f"{self._numpy_alias}.logical_or({left}, {right})"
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
            target = target.replace("np.", self._numpy_alias + ".")
            rendered_arguments = []
            for position, argument in enumerate(expression.arguments):
                text_argument = (
                    name == "butter" and position >= 2
                    or name == "rng" and position == 1
                    or name in {"grid", "close"} and position == 0
                    or name == "figure"
                    or name in {"title", "xlabel", "ylabel"}
                    or name in {"plot", "stem"} and position >= 2
                    or name == "xline" and position >= 1
                    or name == "fprintf" and position == 0
                )
                if text_argument and isinstance(argument, Literal) and argument.kind == "char_array":
                    rendered_arguments.append(repr(self._literal_value(argument)))
                elif (
                    name == "close" and position == 0
                    and isinstance(argument, Name)
                    and argument.value in self._char_symbols
                ):
                    rendered_arguments.append(f"_mt.string({self._expr(argument)})")
                else:
                    rendered_arguments.append(self._expr(argument))
            return f"{target}(" + ", ".join(rendered_arguments) + ")"
        if isinstance(expression, CommandCallExpression):
            if expression.name == "clc":
                return "pass"
            if expression.name == "clear":
                names = []
                if not expression.arguments or (
                    len(expression.arguments) == 1
                    and isinstance(expression.arguments[0], Literal)
                    and self._literal_value(expression.arguments[0]) == "all"
                ):
                    names = sorted(self._script_symbols)
                else:
                    for argument in expression.arguments:
                        if isinstance(argument, Literal):
                            names.append(str(self._literal_value(argument)))
                        elif isinstance(argument, Name):
                            names.append(argument.value)
                        else:
                            raise ValueError("clear only supports explicit variable names or clear all.")
                return "\n".join(
                    f"try:\n    del {name}\nexcept NameError:\n    pass"
                    for name in names
                ) or "pass"
            target = _FUNCTIONS.get(expression.name)
            if target is None:
                raise ValueError(f"Command-form function '{expression.name}' has no implemented mapping.")
            target = target.replace("np.", self._numpy_alias + ".")
            rendered_arguments = []
            for position, argument in enumerate(expression.arguments):
                if (
                    expression.name in {"grid", "close"} and position == 0
                    and isinstance(argument, Literal) and argument.kind == "char_array"
                ):
                    rendered_arguments.append(repr(self._literal_value(argument)))
                else:
                    rendered_arguments.append(self._expr(argument))
            return f"{target}(" + ", ".join(rendered_arguments) + ")"
        if isinstance(expression, UnsupportedExpression):
            raise ValueError(f"Unsupported MATLAB expression: {expression.node_type}")
        raise ValueError(f"Unsupported expression type: {type(expression).__name__}")


def generate_python(analysis: SemanticAnalysis) -> CodeGenerationResult:
    return PythonGenerator().generate(analysis)


def translate_script(script: Script) -> tuple[SemanticAnalysis, CodeGenerationResult]:
    analysis = analyze_script(script)
    return analysis, generate_python(analysis)
