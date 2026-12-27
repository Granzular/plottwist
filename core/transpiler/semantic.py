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
    helper: str | None = None


@dataclass(frozen=True, slots=True)
class OperatorResolution:
    expression: UnaryExpression | BinaryExpression
    mapping: OperatorMapping


@dataclass(frozen=True, slots=True)
class RangeResolution:
    expression: RangeExpression
    strategy: str = "matlab_colon"
    endpoint: str = "inclusive"


@dataclass(frozen=True, slots=True)
class IndexResolution:
    expression: ReferenceExpression
    source_index_base: int = 1
    target_index_base: int = 0
    colon_is_full_slice: bool = True
    range_end_is_inclusive: bool = True


@dataclass(frozen=True, slots=True)
class SemanticAnalysis:
    """Semantic annotations retain references to their original IR nodes."""

    script: Script
    symbols: frozenset[str]
    references: tuple[ReferenceResolution, ...]
    operators: tuple[OperatorResolution, ...]
    ranges: tuple[RangeResolution, ...]
    indexes: tuple[IndexResolution, ...]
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
    "bilinear": FunctionMapping("bilinear", "core.transpiler.matlab_compat.bilinear", True),
    "rng": FunctionMapping("rng", "core.transpiler.matlab_compat.rng"),
    "randn": FunctionMapping("randn", "core.transpiler.matlab_compat.randn"),
    "fprintf": FunctionMapping("fprintf", "core.transpiler.matlab_compat.fprintf"),
    "string": FunctionMapping("string", "core.transpiler.matlab_compat.string"),
    "figure": FunctionMapping("figure", "core.transpiler.matlab_compat.figure"),
    "subplot": FunctionMapping("subplot", "matplotlib.pyplot.subplot"),
    "plot": FunctionMapping("plot", "core.transpiler.matlab_compat.plot"),
    "stem": FunctionMapping("stem", "core.transpiler.matlab_compat.stem"),
    "grid": FunctionMapping("grid", "matplotlib.pyplot.grid"),
    "title": FunctionMapping("title", "core.transpiler.matlab_compat.title"),
    "xlabel": FunctionMapping("xlabel", "core.transpiler.matlab_compat.xlabel"),
    "ylabel": FunctionMapping("ylabel", "core.transpiler.matlab_compat.ylabel"),
    "xline": FunctionMapping("xline", "core.transpiler.matlab_compat.xline"),
    "xlim": FunctionMapping("xlim", "matplotlib.pyplot.xlim"),
    "zplane": FunctionMapping("zplane", "core.transpiler.matlab_compat.zplane"),
    "close": FunctionMapping("close", "matplotlib.pyplot.close"),
    "butter": FunctionMapping(
        "butter", "core.transpiler.matlab_compat.butter", True,
        ("Implements analogue low-pass 's' and digital low/high/bandpass/bandstop forms used by this bounded subset.",),
    ),
    "filter": FunctionMapping(
        "filter", "core.transpiler.matlab_compat.filter", False,
        ("Zero-state row/column vector cases are covered; nonzero initial conditions and non-default dimensions are not implemented.",),
    ),
    "freqz": FunctionMapping("freqz", "core.transpiler.matlab_compat.freqz", True),
    "fft": FunctionMapping(
        "fft", "core.transpiler.matlab_compat.fft",
        notes=("MATLAB's default first-nonsingleton dimension differs from NumPy's default axis.",),
    ),
    "ifft": FunctionMapping(
        "ifft", "core.transpiler.matlab_compat.ifft",
        notes=("MATLAB's default first-nonsingleton dimension differs from NumPy's default axis.",),
    ),
    "sin": FunctionMapping("sin", "numpy.sin"),
    "tan": FunctionMapping("tan", "numpy.tan"),
    "cos": FunctionMapping("cos", "numpy.cos"),
    "abs": FunctionMapping("abs", "numpy.abs"),
    "angle": FunctionMapping("angle", "numpy.angle"),
    "unwrap": FunctionMapping("unwrap", "core.transpiler.matlab_compat.unwrap"),
    "log10": FunctionMapping("log10", "numpy.log10"),
    "tf2zp": FunctionMapping(
        "tf2zp", "core.transpiler.matlab_compat.tf2zp", True,
        ("MATLAB and SciPy coefficient normalization must be checked for the selected filter form.",),
    ),
    "impz": FunctionMapping(
        "impz", "core.transpiler.matlab_compat.impz", True,
        ("The initial implementation supports a finite requested sample count.",),
    ),
    "nextpow2": FunctionMapping("nextpow2", "core.transpiler.matlab_compat.nextpow2"),
    "length": FunctionMapping(
        "length", "core.transpiler.matlab_compat.length",
        notes=("MATLAB returns the largest array dimension.",),
    ),
    "size": FunctionMapping(
        "size", "core.transpiler.matlab_compat.size",
        notes=("MATLAB size(A, dim) and trailing singleton dimensions need MATLAB-compatible handling.",),
    ),
    "all": FunctionMapping(
        "all", "core.transpiler.matlab_compat.all",
        notes=("MATLAB's default reduction dimension differs from NumPy's flattening default.",),
    ),
    "max": FunctionMapping(
        "max", "core.transpiler.matlab_compat.max",
        notes=("MATLAB's default reduction dimension and two-input elementwise form need handling.",),
    ),
}

_BINARY_OPERATORS: dict[str, OperatorMapping] = {
    "+": OperatorMapping("+", "+", "addition"),
    "-": OperatorMapping("-", "-", "subtraction"),
    "*": OperatorMapping(
        "*", "matlab_mtimes", "matrix_multiplication",
        helper="core.transpiler.matlab_compat.mtimes",
    ),
    ".*": OperatorMapping(".*", "*", "elementwise_multiplication"),
    "/": OperatorMapping("/", "/", "matrix_right_division", helper="core.transpiler.matlab_compat.mrdivide"),
    "./": OperatorMapping("./", "/", "elementwise_right_division"),
    "\\": OperatorMapping("\\", "/", "matrix_left_division", helper="core.transpiler.matlab_compat.mldivide"),
    ".\\": OperatorMapping(".\\", "/", "elementwise_left_division", reverse_operands=True),
    "^": OperatorMapping(
        "^", "matlab_mpower", "matrix_power",
        helper="core.transpiler.matlab_compat.mpower",
    ),
    ".^": OperatorMapping(".^", "**", "elementwise_power"),
    "==": OperatorMapping("==", "==", "equality"),
    "~=": OperatorMapping("~=", "!=", "inequality"),
    "<": OperatorMapping("<", "<", "less_than"),
    "<=": OperatorMapping("<=", "<=", "less_equal"),
    ">": OperatorMapping(">", ">", "greater_than"),
    ">=": OperatorMapping(">=", ">=", "greater_equal"),
    "&": OperatorMapping("&", "logical_and", "elementwise_logical_and", helper="numpy.logical_and"),
    "|": OperatorMapping("|", "logical_or", "elementwise_logical_or", helper="numpy.logical_or"),
    "&&": OperatorMapping("&&", "logical_and", "short_circuit_and", helper="matlab_short_circuit_and"),
    "||": OperatorMapping("||", "logical_or", "short_circuit_or", helper="matlab_short_circuit_or"),
}

_UNARY_OPERATORS: dict[str, OperatorMapping] = {
    "+": OperatorMapping("+", "+", "unary_plus"),
    "-": OperatorMapping("-", "-", "unary_minus"),
    "~": OperatorMapping("~", "logical_not", "logical_not", helper="numpy.logical_not"),
    "!": OperatorMapping("!", "logical_not", "logical_not", helper="numpy.logical_not"),
    "'": OperatorMapping(
        "'", "conjugate_transpose", "conjugate_transpose",
        helper="core.transpiler.matlab_compat.ctranspose",
    ),
    ".'": OperatorMapping(
        ".'", "transpose", "nonconjugate_transpose",
        helper="core.transpiler.matlab_compat.transpose",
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
        array_symbols = set()
        for statement in _iter_statements(script.statements):
            if isinstance(statement, Assignment):
                value_is_array = any(
                    isinstance(item, RangeExpression)
                    or isinstance(item, MatrixExpression)
                    and sum(len(row) for row in item.rows) != 1
                    for item in _walk_expression(statement.value)
                )
                if value_is_array:
                    array_symbols.update(
                        target.value for target in statement.targets
                        if isinstance(target, Name)
                    )
        for statement in _iter_statements(script.statements):
            if (
                isinstance(statement, Assignment)
                and len(statement.targets) > 1
                and isinstance(statement.value, ReferenceExpression)
                and isinstance(statement.value.base, Name)
            ):
                function_name = statement.value.base.value
                mapping = FUNCTION_MAPPINGS.get(function_name)
                if mapping and not mapping.returns_multiple_values:
                    self._diagnostic(
                        "UNSUPPORTED_FUNCTION_OUTPUT_ARITY",
                        f"MATLAB function '{function_name}' does not support multiple outputs in the native subset.",
                        statement.value.location,
                        severity=DiagnosticSeverity.ERROR,
                        category=DiagnosticCategory.UNSUPPORTED_CONSTRUCT,
                    )
            if isinstance(statement, IfStatement):
                for branch in statement.branches:
                    condition = branch.condition
                    contains_array = (
                        isinstance(condition, (RangeExpression, ColonExpression))
                        or isinstance(condition, MatrixExpression)
                        and sum(len(row) for row in condition.rows) != 1
                        or any(
                            isinstance(item, Name) and item.value in array_symbols
                            for item in _walk_expression(condition)
                        )
                    )
                    if contains_array:
                        self._diagnostic(
                            "ARRAY_CONDITION_UNSUPPORTED",
                            "MATLAB if/elseif conditions must evaluate to a scalar logical value.",
                            condition.location,
                            severity=DiagnosticSeverity.ERROR,
                            category=DiagnosticCategory.UNSUPPORTED_CONSTRUCT,
                        )
        for expression in _statement_expressions(script.statements):
            self._analyze_expression(expression)
        return SemanticAnalysis(
            script=script,
            symbols=self._symbols,
            references=tuple(self._references),
            operators=tuple(self._operators),
            ranges=tuple(self._ranges),
            indexes=tuple(self._indexes),
            diagnostics=tuple(self._diagnostics),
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
                    argument_count = len(expression.arguments)
                    invalid_arity = (
                        name in {"bilinear", "tf2zp"} and argument_count != (3 if name == "bilinear" else 2)
                        or name == "butter" and not 2 <= argument_count <= 4
                        or name == "freqz" and not 2 <= argument_count <= 4
                        or name in {"fft", "ifft"} and not 1 <= argument_count <= 2
                        or name == "filter" and argument_count != 3
                        or name == "impz" and not 2 <= argument_count <= 3
                        or name == "max" and not 1 <= argument_count <= 2
                        or name == "size" and not 1 <= argument_count <= 2
                        or name == "all" and argument_count != 1
                        or name in {"plot", "stem"} and argument_count < 1
                        or name in {"close", "grid"} and argument_count > 1
                        or name == "xlim" and argument_count != 1
                        or name == "subplot" and argument_count != 3
                        or name in {"title", "xlabel", "ylabel", "xline", "plot", "stem"} and argument_count < 1
                        or name == "zplane" and argument_count != 2
                        or name == "fprintf" and argument_count < 1
                        or name == "rng" and not 1 <= argument_count <= 2
                        or name in {"string", "length", "nextpow2", "unwrap", "sin", "tan", "cos", "abs", "angle", "log10"} and argument_count != 1
                    )
                    if invalid_arity:
                        self._diagnostic(
                            "UNSUPPORTED_FUNCTION_ARITY",
                            f"MATLAB function '{name}' does not support {argument_count} argument(s) in the native subset.",
                            expression.location,
                            severity=DiagnosticSeverity.ERROR,
                            category=DiagnosticCategory.UNSUPPORTED_CONSTRUCT,
                        )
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
            if expression.name not in FUNCTION_MAPPINGS and expression.name not in {"clear", "clc"}:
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
