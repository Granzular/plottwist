"""First semantic-analysis slice for the native MATLAB transpiler.

This module annotates the parser-independent IR with MATLAB meaning. It does
not emit Python or execute translated code. Ambiguous references are resolved
only when the script's assigned names or the explicit function registry make
the decision defensible; otherwise an error is returned.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Iterable

from .ir import (
    Assignment,
    BinaryExpression,
    ColonExpression,
    CommandCallExpression,
    DiagnosticCategory,
    DiagnosticSeverity,
    Expression,
    ExpressionStatement,
    ForStatement,
    IfStatement,
    Literal,
    MatrixExpression,
    Name,
    RangeExpression,
    ReferenceExpression,
    Script,
    SourceLocation,
    TranslationDiagnostic,
    UnaryExpression,
    UnsupportedExpression,
    UnsupportedStatement,
)


class ReferenceKind(StrEnum):
    FUNCTION_CALL = "function_call"
    ARRAY_INDEX = "array_index"


@dataclass(frozen=True, slots=True)
class FunctionMapping:
    matlab_name: str
    python_target: str
    returns_multiple_values: bool = False
    notes: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ReferenceResolution:
    expression: ReferenceExpression
    kind: ReferenceKind
    function: FunctionMapping | None = None


@dataclass(frozen=True, slots=True)
class OperatorMapping:
    matlab_operator: str
    python_operator: str
    meaning: str
    reverse_operands: bool = False
    lowering: str | None = None


@dataclass(frozen=True, slots=True)
class OperatorResolution:
    expression: UnaryExpression | BinaryExpression
    mapping: OperatorMapping


@dataclass(frozen=True, slots=True)
class RangeResolution:
    expression: RangeExpression
    strategy: str = "numpy_arange_inclusive"
    endpoint: str = "inclusive"


@dataclass(frozen=True, slots=True)
class IndexResolution:
    expression: ReferenceExpression
    source_index_base: int = 1
    target_index_base: int = 0
    colon_is_full_slice: bool = True
    range_end_is_inclusive: bool = True


@dataclass(frozen=True, slots=True)
class OperandFact:
    """Static value category and known MATLAB dimensions for one IR expression."""

    expression: Expression
    kind: str
    shape: tuple[int | None, ...] | None = None


@dataclass(frozen=True, slots=True)
class SemanticAnalysis:
    """Semantic annotations retain references to their original IR nodes."""

    script: Script
    symbols: frozenset[str]
    references: tuple[ReferenceResolution, ...]
    operators: tuple[OperatorResolution, ...]
    ranges: tuple[RangeResolution, ...]
    indexes: tuple[IndexResolution, ...]
    operand_facts: tuple[OperandFact, ...]
    diagnostics: tuple[TranslationDiagnostic, ...]

    @property
    def errors(self) -> tuple[TranslationDiagnostic, ...]:
        return tuple(
            item for item in self.diagnostics
            if item.severity == DiagnosticSeverity.ERROR
        )

    @property
    def warnings(self) -> tuple[TranslationDiagnostic, ...]:
        return tuple(
            item for item in self.diagnostics
            if item.severity == DiagnosticSeverity.WARNING
        )


# This is an intentionally explicit subset, not a claim of general MATLAB
# built-in coverage. Add a function only with a documented semantic contract.
FUNCTION_MAPPINGS: dict[str, FunctionMapping] = {
    "mtimes": FunctionMapping("mtimes", "numpy.matmul"),
    "mrdivide": FunctionMapping("mrdivide", "MATLAB right matrix division"),
    "mldivide": FunctionMapping("mldivide", "MATLAB left matrix division"),
    "mpower": FunctionMapping("mpower", "numpy.linalg.matrix_power"),
    "ctranspose": FunctionMapping("ctranspose", "numpy.conjugate + transpose"),
    "transpose": FunctionMapping("transpose", "numpy.transpose"),
    "bilinear": FunctionMapping("bilinear", "scipy.signal.bilinear", True),
    "rng": FunctionMapping("rng", "numpy.random.seed"),
    "randn": FunctionMapping("randn", "numpy.random.randn"),
    "fprintf": FunctionMapping("fprintf", "builtins.print with MATLAB format lowering"),
    "string": FunctionMapping("string", "builtins.str"),
    "figure": FunctionMapping("figure", "matplotlib.pyplot.figure"),
    "subplot": FunctionMapping("subplot", "matplotlib.pyplot.subplot"),
    "plot": FunctionMapping("plot", "matplotlib.pyplot.plot"),
    "stem": FunctionMapping("stem", "matplotlib.pyplot.stem"),
    "grid": FunctionMapping("grid", "matplotlib.pyplot.grid"),
    "title": FunctionMapping("title", "matplotlib.pyplot.title"),
    "xlabel": FunctionMapping("xlabel", "matplotlib.pyplot.xlabel"),
    "ylabel": FunctionMapping("ylabel", "matplotlib.pyplot.ylabel"),
    "xline": FunctionMapping("xline", "matplotlib.pyplot.axvline"),
    "xlim": FunctionMapping("xlim", "matplotlib.pyplot.xlim"),
    "zplane": FunctionMapping("zplane", "matplotlib.pyplot pole-zero composition"),
    "clear": FunctionMapping("clear", "no-op (discarded MATLAB workspace command)"),
    "clc": FunctionMapping("clc", "no-op (discarded MATLAB console command)"),
    "close": FunctionMapping("close", "matplotlib.pyplot.close"),
    "butter": FunctionMapping(
        "butter", "scipy.signal.butter", True,
        ("Implements analogue low-pass 's' and digital low/high/bandpass/bandstop forms used by this bounded subset.",),
    ),
    "filter": FunctionMapping(
        "filter", "scipy.signal.lfilter", False,
        ("Zero-state row/column vector cases are covered; nonzero initial conditions and non-default dimensions are not implemented.",),
    ),
    "freqz": FunctionMapping("freqz", "scipy.signal.freqz", True),
    "fft": FunctionMapping(
        "fft", "numpy.fft.fft",
        notes=("MATLAB's default first-nonsingleton dimension differs from NumPy's default axis.",),
    ),
    "ifft": FunctionMapping(
        "ifft", "numpy.fft.ifft",
        notes=("MATLAB's default first-nonsingleton dimension differs from NumPy's default axis.",),
    ),
    "sin": FunctionMapping("sin", "numpy.sin"),
    "tan": FunctionMapping("tan", "numpy.tan"),
    "cos": FunctionMapping("cos", "numpy.cos"),
    "abs": FunctionMapping("abs", "numpy.abs"),
    "angle": FunctionMapping("angle", "numpy.angle"),
    "unwrap": FunctionMapping("unwrap", "numpy.unwrap with MATLAB default axis"),
    "log10": FunctionMapping("log10", "numpy.log10"),
    "tf2zp": FunctionMapping(
        "tf2zp", "scipy.signal.tf2zpk", True,
        ("MATLAB and SciPy coefficient normalization must be checked for the selected filter form.",),
    ),
    "impz": FunctionMapping(
        "impz", "scipy.signal.lfilter + numpy.arange", True,
        ("The initial implementation supports a finite requested sample count.",),
    ),
    "nextpow2": FunctionMapping("nextpow2", "numpy.ceil + numpy.log2"),
    "length": FunctionMapping(
        "length", "builtins.max",
        notes=("MATLAB returns the largest array dimension.",),
    ),
    "size": FunctionMapping(
        "size", "numpy.shape",
        notes=("MATLAB size(A, dim) and trailing singleton dimensions need MATLAB-compatible handling.",),
    ),
    "all": FunctionMapping(
        "all", "numpy.all",
        notes=("MATLAB's default reduction dimension differs from NumPy's flattening default.",),
    ),
    "max": FunctionMapping(
        "max", "numpy.max",
        notes=("MATLAB's default reduction dimension and two-input elementwise form need handling.",),
    ),
}

_BINARY_OPERATORS: dict[str, OperatorMapping] = {
    "+": OperatorMapping("+", "+", "addition"),
    "-": OperatorMapping("-", "-", "subtraction"),
    "*": OperatorMapping(
        "*", "matlab_mtimes", "matrix_multiplication",
        lowering="numpy.matmul with scalar dispatch",
    ),
    ".*": OperatorMapping(".*", "*", "elementwise_multiplication"),
    "/": OperatorMapping("/", "/", "matrix_right_division", lowering="numpy.linalg.lstsq on conjugate-transposed operands with scalar dispatch"),
    "./": OperatorMapping("./", "/", "elementwise_right_division"),
    "\\": OperatorMapping("\\", "/", "matrix_left_division", lowering="numpy.linalg.lstsq"),
    ".\\": OperatorMapping(".\\", "/", "elementwise_left_division", reverse_operands=True),
    "^": OperatorMapping(
        "^", "matlab_mpower", "matrix_power",
        lowering="numpy.linalg.matrix_power with scalar dispatch",
    ),
    ".^": OperatorMapping(".^", "**", "elementwise_power"),
    "==": OperatorMapping("==", "==", "equality"),
    "~=": OperatorMapping("~=", "!=", "inequality"),
    "<": OperatorMapping("<", "<", "less_than"),
    "<=": OperatorMapping("<=", "<=", "less_equal"),
    ">": OperatorMapping(">", ">", "greater_than"),
    ">=": OperatorMapping(">=", ">=", "greater_equal"),
    "&": OperatorMapping("&", "logical_and", "elementwise_logical_and", lowering="numpy.logical_and"),
    "|": OperatorMapping("|", "logical_or", "elementwise_logical_or", lowering="numpy.logical_or"),
    "&&": OperatorMapping("&&", "logical_and", "short_circuit_and", lowering="matlab_short_circuit_and"),
    "||": OperatorMapping("||", "logical_or", "short_circuit_or", lowering="matlab_short_circuit_or"),
}

_UNARY_OPERATORS: dict[str, OperatorMapping] = {
    "+": OperatorMapping("+", "+", "unary_plus"),
    "-": OperatorMapping("-", "-", "unary_minus"),
    "~": OperatorMapping("~", "logical_not", "logical_not", lowering="numpy.logical_not"),
    "!": OperatorMapping("!", "logical_not", "logical_not", lowering="numpy.logical_not"),
    "'": OperatorMapping(
        "'", "conjugate_transpose", "conjugate_transpose",
        lowering="numpy.conjugate plus transpose",
    ),
    ".'": OperatorMapping(
        ".'", "transpose", "nonconjugate_transpose",
        lowering="numpy.transpose",
    ),
}


def _walk_expression(expression: Expression) -> Iterable[Expression]:
    yield expression
    if isinstance(expression, (UnaryExpression,)):
        yield from _walk_expression(expression.operand)
    elif isinstance(expression, BinaryExpression):
        yield from _walk_expression(expression.left)
        yield from _walk_expression(expression.right)
    elif isinstance(expression, ReferenceExpression):
        yield from _walk_expression(expression.base)
        for argument in expression.arguments:
            yield from _walk_expression(argument)
    elif isinstance(expression, MatrixExpression):
        for row in expression.rows:
            for item in row:
                yield from _walk_expression(item)
    elif isinstance(expression, RangeExpression):
        yield from _walk_expression(expression.start)
        if expression.step is not None:
            yield from _walk_expression(expression.step)
        yield from _walk_expression(expression.end)


def _statement_expressions(statements: tuple) -> Iterable[Expression]:
    for statement in statements:
        if isinstance(statement, Assignment):
            for target in statement.targets:
                yield target
            yield statement.value
        elif isinstance(statement, ExpressionStatement):
            yield statement.expression
        elif isinstance(statement, IfStatement):
            for branch in statement.branches:
                yield branch.condition
                yield from _statement_expressions(branch.body)
            yield from _statement_expressions(statement.else_body)
        elif isinstance(statement, ForStatement):
            yield statement.variable
            yield statement.iterable
            yield from _statement_expressions(statement.body)


def _assigned_symbols(script: Script) -> frozenset[str]:
    symbols: set[str] = set()
    for statement in _iter_statements(script.statements):
        if isinstance(statement, Assignment):
            for target in statement.targets:
                if isinstance(target, Name):
                    symbols.add(target.value)
                elif (
                    isinstance(target, ReferenceExpression)
                    and isinstance(target.base, Name)
                ):
                    # Indexed assignment also declares/uses the base array.
                    symbols.add(target.base.value)
        elif isinstance(statement, ForStatement):
            symbols.add(statement.variable.value)
    return frozenset(symbols)


def _iter_statements(statements: tuple):
    for statement in statements:
        yield statement
        if isinstance(statement, IfStatement):
            for branch in statement.branches:
                yield from _iter_statements(branch.body)
            yield from _iter_statements(statement.else_body)
        elif isinstance(statement, ForStatement):
            yield from _iter_statements(statement.body)


class SemanticAnalyzer:
    """Resolve the supported semantic subset and report uncertain constructs."""

    def analyze(self, script: Script) -> SemanticAnalysis:
        self._references: list[ReferenceResolution] = []
        self._operators: list[OperatorResolution] = []
        self._ranges: list[RangeResolution] = []
        self._indexes: list[IndexResolution] = []
        self._diagnostics = list(script.diagnostics)
        self._symbols = _assigned_symbols(script)
        for expression in _statement_expressions(script.statements):
            self._analyze_expression(expression)
        operand_facts = self._collect_operand_facts(script)
        self._validate_static_operand_requirements(script, operand_facts)
        return SemanticAnalysis(
            script=script,
            symbols=self._symbols,
            references=tuple(self._references),
            operators=tuple(self._operators),
            ranges=tuple(self._ranges),
            indexes=tuple(self._indexes),
            operand_facts=operand_facts,
            diagnostics=tuple(self._diagnostics),
        )


    def _collect_operand_facts(self, script: Script) -> tuple[OperandFact, ...]:
        """Infer bounded scalar/array/string categories and dimensions in source order."""
        resolutions = {id(item.expression): item for item in self._references}
        facts: dict[int, OperandFact] = {}
        environment: dict[str, OperandFact] = {}

        def number(expression: Expression):
            if isinstance(expression, Literal):
                try:
                    return float(expression.raw)
                except (TypeError, ValueError):
                    return None
            if isinstance(expression, Name) and expression.value in {"pi", "eps"}:
                import math
                return math.pi
            if isinstance(expression, UnaryExpression):
                value = number(expression.operand)
                if value is not None and expression.operator in {"+", "-"}:
                    return value if expression.operator == "+" else -value
            if isinstance(expression, BinaryExpression):
                left, right = number(expression.left), number(expression.right)
                if left is None or right is None:
                    return None
                try:
                    if expression.operator == "+": return left + right
                    if expression.operator == "-": return left - right
                    if expression.operator in {"*", ".*"}: return left * right
                    if expression.operator in {"/", "./"} and right != 0: return left / right
                    if expression.operator in {"^", ".^"}: return left ** right
                except (ArithmeticError, OverflowError, ValueError):
                    return None
            return None

        def dimension_value(expression: Expression):
            value = number(expression)
            if value is not None:
                return value
            if isinstance(expression, MatrixExpression):
                values = [dimension_value(item) for row in expression.rows for item in row]
                return tuple(values) if values and all(item is not None for item in values) else None
            if isinstance(expression, ReferenceExpression) and isinstance(expression.base, Name) and expression.base.value == "size" and len(expression.arguments) == 2:
                source = facts.get(id(expression.arguments[0]))
                dimension = number(expression.arguments[1])
                if source is None:
                    source = infer(expression.arguments[0])
                if source.shape is not None and dimension is not None and dimension > 0 and float(dimension).is_integer():
                    index = int(dimension) - 1
                    return source.shape[index] if index < len(source.shape) else 1
            return None

        def remember(expression: Expression, kind: str, shape=None):
            fact = OperandFact(expression, kind, shape)
            facts[id(expression)] = fact
            return fact

        def infer(expression: Expression) -> OperandFact:
            # Constant evaluation must not skip facts for nested IR operands.
            if isinstance(expression, BinaryExpression):
                infer(expression.left)
                infer(expression.right)
            elif isinstance(expression, UnaryExpression):
                infer(expression.operand)
            constant = number(expression)
            if constant is not None:
                return remember(expression, "scalar", (1, 1))
            if isinstance(expression, Literal):
                if expression.kind in {"char_array", "string"}:
                    return remember(expression, "string", (1, 1))
                try:
                    float(expression.raw)
                    return remember(expression, "scalar", (1, 1))
                except (TypeError, ValueError):
                    return remember(expression, "unknown", None)
            if isinstance(expression, Name):
                if expression.value in {"pi", "eps"}:
                    return remember(expression, "scalar", (1, 1))
                if expression.value in {"true", "false"}:
                    return remember(expression, "logical", (1, 1))
                if expression.value == "end":
                    return remember(expression, "scalar", (1, 1))
                return remember(expression, environment.get(expression.value, OperandFact(expression, "unknown")).kind,
                                environment.get(expression.value, OperandFact(expression, "unknown")).shape)
            if isinstance(expression, MatrixExpression):
                for row in expression.rows:
                    for item in row:
                        infer(item)
                rows = len(expression.rows)
                columns = len(expression.rows[0]) if rows else 0
                return remember(expression, "array", (rows, columns))
            if isinstance(expression, RangeExpression):
                infer(expression.start)
                infer(expression.end)
                if expression.step is not None:
                    infer(expression.step)
                start, stop = number(expression.start), number(expression.end)
                step = number(expression.step) if expression.step is not None else 1
                count = None
                if start is not None and stop is not None and step not in (None, 0):
                    import math
                    count = max(0, int(math.floor((stop - start) / step + 1e-12)) + 1)
                return remember(expression, "array", (1, count))
            if isinstance(expression, ColonExpression):
                return remember(expression, "array", (None, 1))
            if isinstance(expression, UnaryExpression):
                operand = infer(expression.operand)
                if expression.operator in {"'", ".'"}:
                    shape = tuple(reversed(operand.shape)) if operand.shape and len(operand.shape) == 2 else operand.shape
                    return remember(expression, "array", shape)
                return remember(expression, operand.kind, operand.shape)
            if isinstance(expression, BinaryExpression):
                left, right = infer(expression.left), infer(expression.right)
                kind = "scalar" if left.kind == right.kind == "scalar" else (
                    "array" if left.kind in {"scalar", "array"} and right.kind in {"scalar", "array"} else "unknown"
                )
                shape = (1, 1) if kind == "scalar" else None
                if kind == "array":
                    if expression.operator == "*":
                        if left.kind == "array" and right.kind == "scalar":
                            shape = left.shape
                        elif left.kind == "scalar" and right.kind == "array":
                            shape = right.shape
                        elif left.shape and right.shape and len(left.shape) == len(right.shape) == 2:
                            if left.shape[1] == right.shape[0]:
                                shape = (left.shape[0], right.shape[1])
                    elif expression.operator == "/":
                        if right.kind == "scalar":
                            shape = left.shape
                        elif left.kind == "scalar" and right.shape and len(right.shape) == 2:
                            shape = (right.shape[1], right.shape[0])
                        elif left.shape and right.shape and len(left.shape) == len(right.shape) == 2:
                            if left.shape[1] == right.shape[1]:
                                shape = (left.shape[0], right.shape[0])
                    elif expression.operator == "\\":
                        if left.kind == "scalar":
                            shape = right.shape
                        elif right.kind == "scalar" and left.shape and len(left.shape) == 2:
                            shape = (left.shape[1], left.shape[0])
                        elif left.shape and right.shape and len(left.shape) == len(right.shape) == 2:
                            if left.shape[0] == right.shape[0]:
                                shape = (left.shape[1], right.shape[1])
                    elif expression.operator in {".*", "./", ".\\", ".^", "+", "-", "<", ">", "<=", ">=", "==", "~="}:
                        if left.kind == "array" and right.kind == "scalar":
                            shape = left.shape
                        elif left.kind == "scalar" and right.kind == "array":
                            shape = right.shape
                        elif left.shape == right.shape:
                            shape = left.shape
                    elif expression.operator == "^":
                        shape = left.shape
                return remember(expression, kind, shape)
            if isinstance(expression, ReferenceExpression):
                base_fact = infer(expression.base)
                arguments = [infer(item) for item in expression.arguments]
                resolution = resolutions.get(id(expression))
                if resolution and resolution.kind == ReferenceKind.ARRAY_INDEX:
                    if arguments and all(item.kind == "scalar" for item in arguments):
                        return remember(expression, "scalar", (1, 1))
                    if len(expression.arguments) == 1:
                        if expression.arguments[0].__class__ is ColonExpression:
                            return remember(expression, "array", (None, 1))
                        if base_fact.shape and len(base_fact.shape) == 2 and base_fact.shape[0] == 1:
                            return remember(expression, "array", (1, None))
                        return remember(expression, "array", (None, 1))
                    return remember(expression, "array", None)
                name = expression.base.value if isinstance(expression.base, Name) else ""
                if name in {"length", "fprintf"}:
                    return remember(expression, "scalar", (1, 1))
                if name == "size":
                    base_shape = arguments[0].shape if arguments else None
                    return remember(expression, "array" if len(arguments) == 1 else "scalar",
                                    (1, len(base_shape)) if len(arguments) == 1 and base_shape else
                                    ((1, None) if len(arguments) == 1 else (1, 1)))
                if name == "string":
                    source = arguments[0] if arguments else OperandFact(expression, "unknown")
                    return remember(expression, "string_array" if source.kind == "array" else "string",
                                    source.shape)
                if name == "nextpow2":
                    source = arguments[0] if arguments else OperandFact(expression, "unknown")
                    return remember(expression, source.kind, source.shape)
                if name in {"freqz", "tf2zp", "impz", "butter", "bilinear"}:
                    return remember(expression, "array", None)
                if name in {"fft", "ifft", "filter"}:
                    source_index = 2 if name == "filter" else 0
                    source = arguments[source_index] if len(arguments) > source_index else OperandFact(expression, "unknown")
                    return remember(expression, source.kind, source.shape)
                if name == "mpower":
                    base = arguments[0] if arguments else OperandFact(expression, "unknown")
                    exponent = arguments[1] if len(arguments) > 1 else OperandFact(expression, "unknown")
                    return remember(expression, "scalar" if base.kind == "scalar" else "array",
                                    (1, 1) if base.kind == "scalar" else None)
                if name in {"mrdivide", "mldivide", "mtimes"}:
                    kind = "scalar" if len(arguments) == 2 and all(item.kind == "scalar" for item in arguments) else "array"
                    shape = (1, 1) if kind == "scalar" else None
                    if len(arguments) == 2 and kind == "array":
                        left, right = arguments
                        if name == "mtimes":
                            if left.kind == "array" and right.kind == "scalar": shape = left.shape
                            elif left.kind == "scalar" and right.kind == "array": shape = right.shape
                            elif left.shape and right.shape and len(left.shape) == len(right.shape) == 2 and left.shape[1] == right.shape[0]:
                                shape = (left.shape[0], right.shape[1])
                        elif name == "mrdivide":
                            if right.kind == "scalar": shape = left.shape
                            elif left.kind == "scalar" and right.shape and len(right.shape) == 2: shape = (right.shape[1], right.shape[0])
                            elif left.shape and right.shape and len(left.shape) == len(right.shape) == 2 and left.shape[1] == right.shape[1]:
                                shape = (left.shape[0], right.shape[0])
                        else:
                            if left.kind == "scalar": shape = right.shape
                            elif right.kind == "scalar" and left.shape and len(left.shape) == 2: shape = (left.shape[1], left.shape[0])
                            elif left.shape and right.shape and len(left.shape) == len(right.shape) == 2 and left.shape[0] == right.shape[0]:
                                shape = (left.shape[1], right.shape[1])
                    return remember(expression, kind, shape)
                if name in {"max", "all"}:
                    source = arguments[0] if arguments else OperandFact(expression, "unknown")
                    if name == "max" and len(arguments) == 2:
                        return remember(expression, "array" if "array" in {item.kind for item in arguments} else "scalar", None)
                    vector = bool(source.shape and len(source.shape) == 2 and 1 in source.shape)
                    if vector:
                        return remember(expression, "scalar", (1, 1))
                    return remember(expression, "array" if source.kind == "array" else source.kind,
                                    (1, source.shape[1]) if source.shape and len(source.shape) == 2 else None)
                if name in {"sin", "cos", "tan", "abs", "angle", "log10", "unwrap"}:
                    source = arguments[0] if arguments else OperandFact(expression, "unknown")
                    return remember(expression, source.kind, source.shape)
                if name == "randn":
                    if not arguments:
                        return remember(expression, "scalar", (1, 1))
                    dimensions = None
                    if len(arguments) == 1:
                        requested = dimension_value(expression.arguments[0])
                        if isinstance(requested, tuple):
                            dimensions = requested if len(requested) > 1 else (requested[0], requested[0])
                        elif requested is not None:
                            dimensions = (requested, requested)
                    else:
                        requested = tuple(dimension_value(item) for item in expression.arguments)
                        if all(item is not None and not isinstance(item, tuple) for item in requested):
                            dimensions = requested
                    if dimensions is not None and all(float(item).is_integer() and item > 0 for item in dimensions):
                        return remember(expression, "array", tuple(int(item) for item in dimensions))
                    return remember(expression, "array", None)
                if name in {"transpose", "ctranspose"}:
                    source = arguments[0] if arguments else OperandFact(expression, "unknown")
                    shape = tuple(reversed(source.shape)) if source.shape and len(source.shape) == 2 else source.shape
                    return remember(expression, "array", shape)
                return remember(expression, "array", None)
            if isinstance(expression, CommandCallExpression):
                arguments = [infer(item) for item in expression.arguments]
                name = expression.name
                if name in {"length", "fprintf"}:
                    return remember(expression, "scalar", (1, 1))
                if name == "size":
                    base_shape = arguments[0].shape if arguments else None
                    return remember(expression, "array" if len(arguments) == 1 else "scalar",
                                    (1, len(base_shape)) if len(arguments) == 1 and base_shape else
                                    ((1, None) if len(arguments) == 1 else (1, 1)))
                if name == "string":
                    source = arguments[0] if arguments else OperandFact(expression, "unknown")
                    return remember(expression, "string_array" if source.kind == "array" else "string",
                                    source.shape)
                if name == "nextpow2":
                    source = arguments[0] if arguments else OperandFact(expression, "unknown")
                    return remember(expression, source.kind, source.shape)
                if name in {"fft", "ifft"}:
                    source = arguments[0] if arguments else OperandFact(expression, "unknown")
                    return remember(expression, source.kind, source.shape)
                if name in {"freqz", "tf2zp", "impz", "butter", "bilinear"}:
                    return remember(expression, "array", None)
                if name == "filter":
                    source = arguments[2] if len(arguments) > 2 else OperandFact(expression, "unknown")
                    return remember(expression, source.kind, source.shape)
                if name == "mpower":
                    base = arguments[0] if arguments else OperandFact(expression, "unknown")
                    return remember(expression, "scalar" if base.kind == "scalar" else "array",
                                    (1, 1) if base.kind == "scalar" else base.shape)
                if name in {"mrdivide", "mldivide", "mtimes"}:
                    kind = "scalar" if len(arguments) == 2 and all(item.kind == "scalar" for item in arguments) else "array"
                    shape = (1, 1) if kind == "scalar" else None
                    if len(arguments) == 2 and kind == "array":
                        left, right = arguments
                        if name == "mtimes":
                            if left.kind == "array" and right.kind == "scalar": shape = left.shape
                            elif left.kind == "scalar" and right.kind == "array": shape = right.shape
                            elif left.shape and right.shape and len(left.shape) == len(right.shape) == 2 and left.shape[1] == right.shape[0]:
                                shape = (left.shape[0], right.shape[1])
                        elif name == "mrdivide":
                            if right.kind == "scalar": shape = left.shape
                            elif left.kind == "scalar" and right.shape and len(right.shape) == 2: shape = (right.shape[1], right.shape[0])
                            elif left.shape and right.shape and len(left.shape) == len(right.shape) == 2 and left.shape[1] == right.shape[1]:
                                shape = (left.shape[0], right.shape[0])
                        else:
                            if left.kind == "scalar": shape = right.shape
                            elif right.kind == "scalar" and left.shape and len(left.shape) == 2: shape = (left.shape[1], left.shape[0])
                            elif left.shape and right.shape and len(left.shape) == len(right.shape) == 2 and left.shape[0] == right.shape[0]:
                                shape = (left.shape[1], right.shape[1])
                    return remember(expression, kind, shape)
                if name in {"max", "all"}:
                    source = arguments[0] if arguments else OperandFact(expression, "unknown")
                    if name == "max" and len(arguments) == 2:
                        return remember(expression, "array" if "array" in {item.kind for item in arguments} else "scalar", None)
                    vector = bool(source.shape and len(source.shape) == 2 and 1 in source.shape)
                    if vector:
                        return remember(expression, "scalar", (1, 1))
                    return remember(expression, "array" if source.kind == "array" else source.kind,
                                    (1, source.shape[1]) if source.shape and len(source.shape) == 2 else None)
                if name in {"sin", "cos", "tan", "abs", "angle", "log10", "unwrap"}:
                    source = arguments[0] if arguments else OperandFact(expression, "unknown")
                    return remember(expression, source.kind, source.shape)
                if name == "randn":
                    if not arguments:
                        return remember(expression, "scalar", (1, 1))
                    dimensions = None
                    if len(arguments) == 1:
                        requested = dimension_value(expression.arguments[0])
                        if isinstance(requested, tuple):
                            dimensions = requested if len(requested) > 1 else (requested[0], requested[0])
                        elif requested is not None:
                            dimensions = (requested, requested)
                    else:
                        requested = tuple(dimension_value(item) for item in expression.arguments)
                        if all(item is not None and not isinstance(item, tuple) for item in requested):
                            dimensions = requested
                    if dimensions is not None and all(float(item).is_integer() and item > 0 for item in dimensions):
                        return remember(expression, "array", tuple(int(item) for item in dimensions))
                    return remember(expression, "array", None)
                if name in {"transpose", "ctranspose"}:
                    source = arguments[0] if arguments else OperandFact(expression, "unknown")
                    shape = tuple(reversed(source.shape)) if source.shape and len(source.shape) == 2 else source.shape
                    return remember(expression, "array", shape)
                return remember(expression, "unknown", None)
            return remember(expression, "unknown", None)

        def visit(statements: tuple):
            for statement in statements:
                if isinstance(statement, Assignment):
                    value_fact = infer(statement.value)
                    call_name = (
                        statement.value.name if isinstance(statement.value, CommandCallExpression)
                        else statement.value.base.value
                        if isinstance(statement.value, ReferenceExpression) and isinstance(statement.value.base, Name)
                        else None
                    )
                    for target_index, target in enumerate(statement.targets):
                        target_fact = value_fact
                        if call_name in {"freqz", "tf2zp", "impz", "butter", "bilinear"}:
                            if call_name == "tf2zp" and target_index == 2:
                                target_fact = OperandFact(statement.value, "scalar", (1, 1))
                            else:
                                shape = (
                                    (None, 1) if call_name in {"freqz", "tf2zp"} and target_index in {0, 1}
                                    else (None, 1) if call_name == "impz" and target_index == 0
                                    else (1, None) if call_name == "impz" and target_index == 1
                                    else (1, None) if call_name in {"butter", "bilinear"}
                                    else None
                                )
                                target_fact = OperandFact(statement.value, "array", shape)
                        if isinstance(target, Name):
                            environment[target.value] = OperandFact(target, target_fact.kind, target_fact.shape)
                        elif isinstance(target, ReferenceExpression) and isinstance(target.base, Name):
                            infer(target)
                            environment[target.base.value] = OperandFact(target.base, "array", None)
                elif isinstance(statement, ExpressionStatement):
                    infer(statement.expression)
                elif isinstance(statement, IfStatement):
                    incoming = environment.copy()
                    branch_environments = []
                    for branch in statement.branches:
                        environment.clear()
                        environment.update(incoming)
                        infer(branch.condition)
                        visit(branch.body)
                        branch_environments.append(environment.copy())
                    if statement.else_body:
                        environment.clear()
                        environment.update(incoming)
                        visit(statement.else_body)
                        branch_environments.append(environment.copy())
                    else:
                        branch_environments.append(incoming)
                    common_names = set(branch_environments[0])
                    for branch_environment in branch_environments[1:]:
                        common_names.intersection_update(branch_environment)
                    merged = {}
                    for name in common_names:
                        candidate = branch_environments[0][name]
                        if all(
                            branch_environment[name].kind == candidate.kind
                            and branch_environment[name].shape == candidate.shape
                            for branch_environment in branch_environments[1:]
                        ):
                            merged[name] = OperandFact(Name(name), candidate.kind, candidate.shape)
                    environment.clear()
                    environment.update(merged)
                elif isinstance(statement, ForStatement):
                    infer(statement.iterable)
                    environment[statement.variable.value] = OperandFact(statement.variable, "scalar", (1, 1))
                    visit(statement.body)
                    for name in self._symbols:
                        environment[name] = OperandFact(Name(name), "unknown", None)

        visit(script.statements)
        # Preserve facts for parser nodes that appear in nested command-call trees.
        for root in _statement_expressions(script.statements):
            for expression in _walk_expression(root):
                if id(expression) in facts:
                    continue
                if isinstance(expression, Literal):
                    try:
                        float(expression.raw)
                        remember(expression, "scalar", (1, 1))
                    except (TypeError, ValueError):
                        remember(
                            expression,
                            "string" if expression.kind in {"char_array", "string"} else "unknown",
                            (1, 1) if expression.kind in {"char_array", "string"} else None,
                        )
                elif isinstance(expression, Name):
                    if expression.value in {"pi", "eps", "end"}:
                        remember(expression, "scalar", (1, 1))
                    elif expression.value in {"true", "false"}:
                        remember(expression, "logical", (1, 1))
                    elif expression.value in environment:
                        known = environment[expression.value]
                        remember(expression, known.kind, known.shape)
                    else:
                        remember(expression, "unknown", None)
        return tuple(facts.values())


    def _validate_static_operand_requirements(
        self, script: Script, operand_facts: tuple[OperandFact, ...]
    ) -> None:
        """Reject matrix operators whose scalar/array meaning is not statically known."""
        facts = {id(item.expression): item for item in operand_facts}
        assignment_targets = {
            id(target)
            for statement in _iter_statements(script.statements)
            if isinstance(statement, Assignment)
            for target in statement.targets
            if isinstance(target, ReferenceExpression)
        }
        required = {"scalar", "array"}
        for root in _statement_expressions(script.statements):
            for expression in _walk_expression(root):
                if isinstance(expression, RangeExpression):
                    parts = [expression.start, expression.end]
                    if expression.step is not None:
                        parts.append(expression.step)
                    if any(
                        facts.get(id(part)) is None or facts[id(part)].kind != "scalar"
                        for part in parts
                    ):
                        self._diagnostic(
                            "UNRESOLVED_COLON_OPERAND_KIND",
                            "MATLAB colon range bounds and step must be statically known scalars in this subset.",
                            expression.location,
                            severity=DiagnosticSeverity.ERROR,
                            category=DiagnosticCategory.UNSUPPORTED_CONSTRUCT,
                        )
                elif isinstance(expression, ReferenceExpression):
                    resolution = {id(item.expression): item for item in self._references}.get(id(expression))
                    if resolution and resolution.kind == ReferenceKind.ARRAY_INDEX and id(expression) not in assignment_targets:
                        base_fact = facts.get(id(expression.base))
                        index_facts = [facts.get(id(argument)) for argument in expression.arguments]
                        if base_fact is None or base_fact.kind not in {"array", "scalar"} or any(
                            item is None or item.kind not in {"scalar", "array", "logical"}
                            for item in index_facts
                        ):
                            self._diagnostic(
                                "UNRESOLVED_INDEX_SEMANTICS",
                                "MATLAB indexing requires a statically known array base and supported scalar/array subscripts.",
                                expression.location,
                                severity=DiagnosticSeverity.ERROR,
                                category=DiagnosticCategory.UNSUPPORTED_CONSTRUCT,
                            )
                if isinstance(expression, BinaryExpression) and expression.operator in {"*", "/", "\\", "^"}:
                    left = facts.get(id(expression.left))
                    right = facts.get(id(expression.right))
                    if left is None or right is None or left.kind not in required or right.kind not in required:
                        self._diagnostic(
                            "UNRESOLVED_MATRIX_OPERAND_KIND",
                            f"Cannot statically determine scalar/array semantics for MATLAB operator '{expression.operator}' at {expression.location.line if expression.location else '?'}:{expression.location.column if expression.location else '?'} (left={left.kind if left else 'unknown'} {type(expression.left).__name__}:{getattr(expression.left, 'raw', getattr(expression.left, 'value', ''))}, right={right.kind if right else 'unknown'} {type(expression.right).__name__}:{getattr(expression.right, 'raw', getattr(expression.right, 'value', ''))}).",
                            expression.location,
                            severity=DiagnosticSeverity.ERROR,
                            category=DiagnosticCategory.UNSUPPORTED_CONSTRUCT,
                        )
                    elif expression.operator == "^" and right.kind != "scalar":
                        self._diagnostic(
                            "NONSCALAR_MATRIX_EXPONENT",
                            "MATLAB matrix power requires a statically scalar exponent in this subset.",
                            expression.location,
                            severity=DiagnosticSeverity.ERROR,
                            category=DiagnosticCategory.UNSUPPORTED_CONSTRUCT,
                        )
                elif isinstance(expression, ReferenceExpression):
                    resolution = {id(item.expression): item for item in self._references}.get(id(expression))
                    if resolution and resolution.kind == ReferenceKind.FUNCTION_CALL and isinstance(expression.base, Name):
                        name = expression.base.value
                        if name in {"mtimes", "mrdivide", "mldivide", "mpower"}:
                            argument_facts = [facts.get(id(argument)) for argument in expression.arguments]
                            if len(argument_facts) != 2 or any(
                                item is None or item.kind not in required for item in argument_facts
                            ):
                                self._diagnostic(
                                    "UNRESOLVED_MATRIX_FUNCTION_OPERAND_KIND",
                                    f"Cannot statically determine scalar/array semantics for MATLAB {name}().",
                                    expression.location,
                                    severity=DiagnosticSeverity.ERROR,
                                    category=DiagnosticCategory.UNSUPPORTED_CONSTRUCT,
                                )
                            elif name == "mpower" and argument_facts[1].kind != "scalar":
                                self._diagnostic(
                                    "NONSCALAR_MATRIX_EXPONENT",
                                    "MATLAB matrix power requires a statically scalar exponent in this subset.",
                                    expression.location,
                                    severity=DiagnosticSeverity.ERROR,
                                    category=DiagnosticCategory.UNSUPPORTED_CONSTRUCT,
                                )
                elif isinstance(expression, CommandCallExpression) and expression.name in {"mtimes", "mrdivide", "mldivide", "mpower"}:
                    argument_facts = [facts.get(id(argument)) for argument in expression.arguments]
                    if len(argument_facts) != 2 or any(
                        item is None or item.kind not in required for item in argument_facts
                    ):
                        self._diagnostic(
                            "UNRESOLVED_MATRIX_FUNCTION_OPERAND_KIND",
                            f"Cannot statically determine scalar/array semantics for MATLAB {expression.name}().",
                            expression.location,
                            severity=DiagnosticSeverity.ERROR,
                            category=DiagnosticCategory.UNSUPPORTED_CONSTRUCT,
                        )
                    elif expression.name == "mpower" and argument_facts[1].kind != "scalar":
                        self._diagnostic(
                            "NONSCALAR_MATRIX_EXPONENT",
                            "MATLAB matrix power requires a statically scalar exponent in this subset.",
                            expression.location,
                            severity=DiagnosticSeverity.ERROR,
                            category=DiagnosticCategory.UNSUPPORTED_CONSTRUCT,
                        )

    def _diagnostic(
        self,
        code: str,
        message: str,
        location: SourceLocation | None,
        *,
        severity: DiagnosticSeverity = DiagnosticSeverity.WARNING,
        category: DiagnosticCategory = DiagnosticCategory.SEMANTIC_ADAPTATION,
    ) -> None:
        self._diagnostics.append(
            TranslationDiagnostic(code, severity, category, message, location)
        )

    def _analyze_expression(self, expression: Expression) -> None:
        if isinstance(expression, ReferenceExpression):
            self._analyze_expression(expression.base)
            for argument in expression.arguments:
                self._analyze_expression(argument)
            if isinstance(expression.base, Name):
                name = expression.base.value
                if name in self._symbols:
                    self._references.append(
                        ReferenceResolution(expression, ReferenceKind.ARRAY_INDEX)
                    )
                    self._indexes.append(IndexResolution(expression))
                elif name in FUNCTION_MAPPINGS:
                    mapping = FUNCTION_MAPPINGS[name]
                    self._references.append(
                        ReferenceResolution(
                            expression, ReferenceKind.FUNCTION_CALL, mapping
                        )
                    )
                else:
                    self._references.append(
                        ReferenceResolution(expression, ReferenceKind.FUNCTION_CALL)
                    )
                    self._diagnostic(
                        "UNSUPPORTED_OR_AMBIGUOUS_FUNCTION",
                        f"Cannot safely resolve or map MATLAB function/reference '{name}'.",
                        expression.location,
                        severity=DiagnosticSeverity.ERROR,
                        category=DiagnosticCategory.UNSUPPORTED_CONSTRUCT,
                    )
            else:
                self._diagnostic(
                    "UNSUPPORTED_REFERENCE_BASE",
                    "Only named MATLAB functions and array variables are supported as reference bases.",
                    expression.location,
                    severity=DiagnosticSeverity.ERROR,
                    category=DiagnosticCategory.UNSUPPORTED_CONSTRUCT,
                )
        elif isinstance(expression, UnaryExpression):
            mapping = _UNARY_OPERATORS.get(expression.operator)
            if mapping is None:
                self._diagnostic(
                    "UNSUPPORTED_UNARY_OPERATOR",
                    f"MATLAB unary operator '{expression.operator}' has no defined mapping.",
                    expression.location,
                    severity=DiagnosticSeverity.ERROR,
                    category=DiagnosticCategory.UNSUPPORTED_CONSTRUCT,
                )
            else:
                self._operators.append(OperatorResolution(expression, mapping))
            self._analyze_expression(expression.operand)
        elif isinstance(expression, BinaryExpression):
            mapping = _BINARY_OPERATORS.get(expression.operator)
            if mapping is None:
                self._diagnostic(
                    "UNSUPPORTED_BINARY_OPERATOR",
                    f"MATLAB binary operator '{expression.operator}' has no defined mapping.",
                    expression.location,
                    severity=DiagnosticSeverity.ERROR,
                    category=DiagnosticCategory.UNSUPPORTED_CONSTRUCT,
                )
            else:
                self._operators.append(OperatorResolution(expression, mapping))
            self._analyze_expression(expression.left)
            self._analyze_expression(expression.right)
        elif isinstance(expression, RangeExpression):
            self._ranges.append(RangeResolution(expression))
            self._analyze_expression(expression.start)
            if expression.step is not None:
                self._analyze_expression(expression.step)
            self._analyze_expression(expression.end)
        elif isinstance(expression, MatrixExpression):
            for row in expression.rows:
                for item in row:
                    self._analyze_expression(item)
        elif isinstance(expression, CommandCallExpression):
            if expression.name not in FUNCTION_MAPPINGS:
                self._diagnostic(
                    "UNSUPPORTED_COMMAND_FORM",
                    f"MATLAB command-form call '{expression.name}' has no implemented mapping.",
                    expression.location,
                    severity=DiagnosticSeverity.ERROR,
                    category=DiagnosticCategory.UNSUPPORTED_CONSTRUCT,
                )
            for argument in expression.arguments:
                self._analyze_expression(argument)
        elif isinstance(expression, UnsupportedExpression):
            self._diagnostic(
                "UNSUPPORTED_EXPRESSION",
                f"MATLAB expression node '{expression.node_type}' is not supported.",
                expression.location,
                severity=DiagnosticSeverity.ERROR,
                category=DiagnosticCategory.UNSUPPORTED_CONSTRUCT,
            )


def analyze_script(script: Script) -> SemanticAnalysis:
    """Convenience entry point for semantic analysis."""
    return SemanticAnalyzer().analyze(script)
