"""Plottwist-owned intermediate representation for MATLAB source.

The IR intentionally preserves MATLAB distinctions. It is independent of
MISS_HIT classes so later semantic analysis and code generation do not depend
on the parser's internal AST API.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


@dataclass(frozen=True, slots=True)
class SourceLocation:
    """Zero-based source column and one-based source line."""

    line: int
    column: int


class DiagnosticSeverity(StrEnum):
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


class DiagnosticCategory(StrEnum):
    SEMANTIC_ADAPTATION = "semantic_adaptation"
    BEHAVIOURAL_DIFFERENCE = "behavioural_difference"
    UNSUPPORTED_CONSTRUCT = "unsupported_construct"


@dataclass(frozen=True, slots=True)
class TranslationDiagnostic:
    """Stable, structured translation diagnostic.

    The adapter emits unsupported-construct errors. Semantic adaptation and
    behavioural-difference warnings are emitted by later translation stages.
    """

    code: str
    severity: DiagnosticSeverity
    category: DiagnosticCategory
    message: str
    location: SourceLocation | None = None


@dataclass(frozen=True, slots=True)
class Name:
    value: str
    location: SourceLocation | None = None


@dataclass(frozen=True, slots=True)
class Literal:
    raw: str
    kind: str
    location: SourceLocation | None = None


@dataclass(frozen=True, slots=True)
class UnaryExpression:
    operator: str
    operand: Expression
    location: SourceLocation | None = None


@dataclass(frozen=True, slots=True)
class BinaryExpression:
    operator: str
    left: Expression
    right: Expression
    location: SourceLocation | None = None


@dataclass(frozen=True, slots=True)
class ReferenceExpression:
    """MATLAB parenthesized reference; call-vs-index is intentionally unresolved."""

    base: Expression
    arguments: tuple[Expression, ...]
    location: SourceLocation | None = None


@dataclass(frozen=True, slots=True)
class CommandCallExpression:
    """MISS_HIT command-form call, distinct from parenthesized references."""

    name: str
    arguments: tuple[Expression, ...]
    location: SourceLocation | None = None


@dataclass(frozen=True, slots=True)
class MatrixExpression:
    rows: tuple[tuple[Expression, ...], ...]
    location: SourceLocation | None = None


@dataclass(frozen=True, slots=True)
class RangeExpression:
    start: Expression
    end: Expression
    step: Expression | None = None
    location: SourceLocation | None = None


@dataclass(frozen=True, slots=True)
class ColonExpression:
    location: SourceLocation | None = None


@dataclass(frozen=True, slots=True)
class UnsupportedExpression:
    node_type: str
    location: SourceLocation | None = None


Expression = (
    Name
    | Literal
    | UnaryExpression
    | BinaryExpression
    | ReferenceExpression
    | CommandCallExpression
    | MatrixExpression
    | RangeExpression
    | ColonExpression
    | UnsupportedExpression
)


@dataclass(frozen=True, slots=True)
class Assignment:
    targets: tuple[Expression, ...]
    value: Expression
    location: SourceLocation | None = None


@dataclass(frozen=True, slots=True)
class ExpressionStatement:
    expression: Expression
    location: SourceLocation | None = None


@dataclass(frozen=True, slots=True)
class ConditionalBranch:
    condition: Expression
    body: tuple[Statement, ...]


@dataclass(frozen=True, slots=True)
class IfStatement:
    branches: tuple[ConditionalBranch, ...]
    else_body: tuple[Statement, ...] = ()
    location: SourceLocation | None = None


@dataclass(frozen=True, slots=True)
class ForStatement:
    variable: Name
    iterable: Expression
    body: tuple[Statement, ...]
    location: SourceLocation | None = None


@dataclass(frozen=True, slots=True)
class UnsupportedStatement:
    node_type: str
    location: SourceLocation | None = None


Statement = (
    Assignment
    | ExpressionStatement
    | IfStatement
    | ForStatement
    | UnsupportedStatement
)


@dataclass(frozen=True, slots=True)
class Script:
    statements: tuple[Statement, ...]
    source_name: str
    diagnostics: tuple[TranslationDiagnostic, ...] = ()
)