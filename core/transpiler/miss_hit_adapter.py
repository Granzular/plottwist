"""Thin adapter from the pinned MISS_HIT AST into Plottwist's stable IR.

No Python is generated here. In particular, ReferenceExpression remains
ambiguous between a MATLAB function call and array indexing until semantic
analysis has enough context to resolve it.
"""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from .ir import (
    Assignment,
    BinaryExpression,
    ColonExpression,
    CommandCallExpression,
    ConditionalBranch,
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
    Statement,
    TranslationDiagnostic,
    UnaryExpression,
    UnsupportedExpression,
    UnsupportedStatement,
)


def _node_type(node: Any) -> str:
    return type(node).__name__


def _is_ast_node(value: Any) -> bool:
    return hasattr(value, "__dict__") and (
        value.__class__.__module__.startswith("miss_hit_core")
    )


def _iter_ast_children(node: Any) -> Iterable[Any]:
    for name, value in vars(node).items():
        if name == "n_parent":
            continue
        if _is_ast_node(value):
            yield value
        elif isinstance(value, (list, tuple)):
            yield from (item for item in value if _is_ast_node(item))


def _token_location(node: Any) -> SourceLocation | None:
    for value in vars(node).values():
        candidates = value if isinstance(value, (list, tuple)) else (value,)
        for candidate in candidates:
            if type(candidate).__name__ != "MATLAB_Token":
                continue
            location = getattr(candidate, "location", None)
            if location is None:
                continue
            line = getattr(location, "line", None)
            column = getattr(location, "col_start", None)
            if isinstance(line, int) and isinstance(column, int):
                return SourceLocation(line=line, column=column)

    for child in _iter_ast_children(node):
        location = _token_location(child)
        if location is not None:
            return location
    return None


def _token_text(node: Any, *field_names: str) -> str:
    for field_name in field_names:
        token = getattr(node, field_name, None)
        if token is not None:
            raw_text = getattr(token, "raw_text", None)
            if isinstance(raw_text, str):
                return raw_text
    return ""


def _sequence(node: Any) -> tuple[Any, ...]:
    if node is None:
        return ()
    attributes = vars(node)
    for preferred in ("l_items", "l_statements"):
        items = attributes.get(preferred)
        if isinstance(items, (list, tuple)):
            return tuple(items)
    for name, value in attributes.items():
        if name == "n_parent":
            continue
        if isinstance(value, (list, tuple)) and all(
            _is_ast_node(item) for item in value
        ):
            return tuple(value)
    return ()


class MissHitAdapter:
    """Convert a successfully parsed MISS_HIT Script_File into Plottwist IR."""

    def __init__(self) -> None:
        self.diagnostics: list[TranslationDiagnostic] = []

    def adapt(self, tree: Any, source_name: str = "<string>") -> Script:
        if _node_type(tree) != "Script_File":
            raise TypeError("MISS_HIT adapter expects a Script_File root.")
        self.diagnostics = []
        statement_list = getattr(tree, "n_statements", None)
        statements = self._statements(statement_list)
        return Script(
            statements=statements,
            source_name=source_name,
            diagnostics=tuple(self.diagnostics),
        )

    def _unsupported(self, node: Any, *, expression: bool) -> Any:
        node_type = _node_type(node)
        self.diagnostics.append(
            TranslationDiagnostic(
                code=f"UNSUPPORTED_AST_{node_type.upper()}",
                severity=DiagnosticSeverity.ERROR,
                category=DiagnosticCategory.UNSUPPORTED_CONSTRUCT,
                message=f"MATLAB construct {node_type} is not supported by the native transpiler yet.",
                location=_token_location(node),
            )
        )
        if expression:
            return UnsupportedExpression(node_type, _token_location(node))
        return UnsupportedStatement(node_type, _token_location(node))

    def _statements(self, node: Any) -> tuple[Statement, ...]:
        if node is None:
            return ()
        if _node_type(node) == "Sequence_Of_Statements":
            return tuple(
                statement
                for child in _sequence(node)
                if (statement := self._statement(child)) is not None
            )
        statement = self._statement(node)
        return (statement,) if statement is not None else ()

    def _statement(self, node: Any) -> Statement | None:
        kind = _node_type(node)
        location = _token_location(node)

        if kind == "Simple_Assignment_Statement":
            return Assignment(
                targets=(self._expression(node.n_lhs),),
                value=self._expression(node.n_rhs),
                location=location,
            )
        if kind == "Compound_Assignment_Statement":
            # MISS_HIT 0.9.44 uses this node for multiple assignment targets
            # (for example, [b, a] = butter(...)). Its l_lhs list is the
            # authoritative target sequence; this is not an augmented
            # read/modify/write operator.
            targets = getattr(node, "l_lhs", None)
            if not isinstance(targets, (list, tuple)) or not targets:
                return self._unsupported(node, expression=False)
            return Assignment(
                targets=tuple(self._expression(target) for target in targets),
                value=self._expression(node.n_rhs),
                location=location,
            )
        if kind == "Naked_Expression_Statement":
            children = tuple(_iter_ast_children(node))
            if children:
                expression = self._expression(children[0])
                if isinstance(expression, Name) and expression.value in {"clear", "clc"}:
                    # Zero-argument MATLAB workspace/command-window commands
                    # can appear as naked identifiers terminated by semicolons.
                    expression = CommandCallExpression(expression.value, (), location)
                return ExpressionStatement(expression, location)
            return self._unsupported(node, expression=False)
        if kind == "If_Statement":
            branches: list[ConditionalBranch] = []
            else_body: tuple[Statement, ...] = ()
            for action in getattr(node, "l_actions", ()):
                body = self._statements(getattr(action, "n_body", None))
                condition = getattr(action, "n_expr", None)
                keyword = _token_text(action, "t_kw").lower()
                if keyword == "else" or condition is None:
                    else_body = body
                elif keyword in {"if", "elseif"}:
                    branches.append(
                        ConditionalBranch(self._expression(condition), body)
                    )
            return IfStatement(tuple(branches), else_body, location)
        if kind == "General_For_Statement":
            variable = self._expression(node.n_ident)
            if not isinstance(variable, Name):
                return self._unsupported(node, expression=False)
            return ForStatement(
                variable=variable,
                iterable=self._expression(node.n_expr),
                body=self._statements(node.n_body),
                location=location,
            )
        return self._unsupported(node, expression=False)

    def _expression(self, node: Any) -> Expression:
        kind = _node_type(node)
        location = _token_location(node)

        if kind == "Identifier":
            return Name(_token_text(node, "t_ident"), location)
        if kind == "Number_Literal":
            return Literal(_token_text(node, "t_value"), "number", location)
        if kind == "Char_Array_Literal":
            return Literal(_token_text(node, "t_string"), "char_array", location)
        if kind == "String_Literal":
            return Literal(_token_text(node, "t_string"), "string", location)
        if kind == "Unary_Operation":
            return UnaryExpression(
                _token_text(node, "t_op"),
                self._expression(node.n_expr),
                location,
            )
        if kind in {"Binary_Operation", "Binary_Logical_Operation"}:
            return BinaryExpression(
                _token_text(node, "t_op"),
                self._expression(node.n_lhs),
                self._expression(node.n_rhs),
                location,
            )
        if kind == "Reference":
            return ReferenceExpression(
                self._expression(node.n_ident),
                tuple(self._expression(arg) for arg in getattr(node, "l_args", ())),
                location,
            )
        if kind == "Function_Call":
            name_node = getattr(node, "n_name", None)
            name = _token_text(name_node, "t_ident") if name_node is not None else ""
            command_arguments = []
            for argument in getattr(node, "l_args", ()):
                if _node_type(argument) == "Identifier":
                    # In MATLAB command syntax, a bare token is an argument
                    # value (for example: grid on, close all), not a variable.
                    raw = _token_text(argument, "t_ident")
                    command_arguments.append(Literal(repr(raw), "string", _token_location(argument)))
                else:
                    command_arguments.append(self._expression(argument))
            return CommandCallExpression(name, tuple(command_arguments), location)
        if kind == "Matrix_Expression":
            content = getattr(node, "n_content", None)
            rows = tuple(
                tuple(self._expression(item) for item in _sequence(row))
                for row in _sequence(content)
            )
            return MatrixExpression(rows, location)
        if kind == "Range_Expression":
            start = self._expression(node.n_first)
            end = self._expression(node.n_last)
            stride = getattr(node, "n_stride", None)
            return RangeExpression(
                start=start,
                end=end,
                step=self._expression(stride) if stride is not None else None,
                location=location,
            )
        if kind == "Reshape":
            return ColonExpression(location)

        return self._unsupported(node, expression=True)
