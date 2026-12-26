"""Focused AST-to-IR checks for the pinned MISS_HIT release."""
from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from miss_hit_poc import assert_parses
from core.transpiler.ir import (
    Assignment,
    BinaryExpression,
    ColonExpression,
    CommandCallExpression,
    DiagnosticCategory,
    DiagnosticSeverity,
    SourceLocation,
    TranslationDiagnostic,
    ExpressionStatement,
    ForStatement,
    IfStatement,
    MatrixExpression,
    RangeExpression,
    ReferenceExpression,
    UnaryExpression,
    UnsupportedStatement,
)
from core.transpiler.miss_hit_adapter import MissHitAdapter


def main() -> None:
    source = """clear all
fs = 1000;
t = 0:1/fs:1-1/fs;
M = [1 2; 3 4];
A = M';
B = M.';
[b, a] = butter(4, 100/(fs/2));
y = M(1, :);
P = M * M;
Q = M .* M;
if fs > 0
    for k = 1:3
        y(k) = y(k) + 1;
    end
end
"""
    tree, _ = assert_parses(source, "adapter_fixture.m")
    script = MissHitAdapter().adapt(tree, "adapter_fixture.m")
    assert not script.diagnostics, script.diagnostics
    assert len(script.statements) == 11, script.statements

    command = script.statements[0]
    assert isinstance(command, ExpressionStatement)
    assert isinstance(command.expression, CommandCallExpression)
    assert command.expression.name == "clear"
    assert command.expression.location is not None
    assert command.expression.location.line == 1

    assignments = [item for item in script.statements if isinstance(item, Assignment)]
    assert len(assignments) == 9, assignments
    assert isinstance(assignments[1].value, RangeExpression)
    assert isinstance(assignments[2].value, MatrixExpression)
    assert isinstance(assignments[3].value, UnaryExpression)
    assert assignments[3].value.operator == "'"
    assert isinstance(assignments[4].value, UnaryExpression)
    assert assignments[4].value.operator == ".'"
    assert len(assignments[5].targets) == 2
    assert isinstance(assignments[5].value, ReferenceExpression)
    assert isinstance(assignments[6].value, ReferenceExpression)
    assert isinstance(assignments[6].value.arguments[1], ColonExpression)
    assert isinstance(assignments[7].value, BinaryExpression)
    assert assignments[7].value.operator == "*"
    assert isinstance(assignments[8].value, BinaryExpression)
    assert assignments[8].value.operator == ".*"

    conditional = next(item for item in script.statements if isinstance(item, IfStatement))
    loop = conditional.branches[0].body[0]
    assert isinstance(loop, ForStatement)
    assert len(loop.body) == 1
    assert isinstance(loop.body[0], Assignment)
    assert isinstance(loop.body[0].value, BinaryExpression)

    assert assignments[0].location is not None
    assert assignments[0].location.line == 2
    print("PASS: AST-to-IR structure and source locations")
    command_tree, _ = assert_parses("clear; clc; close all;", "zero_arg_commands.m")
    command_script = MissHitAdapter().adapt(command_tree, "zero_arg_commands.m")
    command_names = [
        item.expression.name
        for item in command_script.statements
        if isinstance(item, ExpressionStatement)
        and isinstance(item.expression, CommandCallExpression)
    ]
    assert command_names == ["clear", "clc", "close"], command_names
    print("PASS: command-form calls remain distinct from parenthesized references")
    print("PASS: conjugate and nonconjugate transpose remain distinct")
    print("PASS: matrix and element-wise operators remain distinct")
    print("PASS: matrix rows, ranges, multiple outputs, indexing and control flow")

    unsupported_tree, _ = assert_parses(
        "x = 1;\nwhile x > 0\n    x = x - 1;\nend\n",
        "unsupported_fixture.m",
    )
    unsupported_script = MissHitAdapter().adapt(
        unsupported_tree, "unsupported_fixture.m"
    )
    assert any(
        isinstance(item, UnsupportedStatement)
        for item in unsupported_script.statements
    )
    assert len(unsupported_script.diagnostics) == 1
    diagnostic = unsupported_script.diagnostics[0]
    assert diagnostic.category == DiagnosticCategory.UNSUPPORTED_CONSTRUCT
    assert diagnostic.severity == DiagnosticSeverity.ERROR
    print("PASS: unsupported constructs produce explicit error diagnostics")

    warning = TranslationDiagnostic(
        code="MATLAB_INDEX_ADJUSTMENT",
        severity=DiagnosticSeverity.WARNING,
        category=DiagnosticCategory.SEMANTIC_ADAPTATION,
        message="MATLAB 1-based indexing was adjusted for Python.",
        location=SourceLocation(line=4, column=2),
    )
    assert warning.severity == DiagnosticSeverity.WARNING
    assert warning.category == DiagnosticCategory.SEMANTIC_ADAPTATION
    assert warning.location == SourceLocation(line=4, column=2)
    print("PASS: semantic adaptation warnings have structured metadata")

    benchmark_path = ROOT / "docs" / "benchmark4.m"
    benchmark_tree, _ = assert_parses(
        benchmark_path.read_text(encoding="utf-8"), str(benchmark_path)
    )
    benchmark_ir = MissHitAdapter().adapt(benchmark_tree, str(benchmark_path))
    assert benchmark_ir.statements
    unsupported_count = len(benchmark_ir.diagnostics)
    print(
        "PASS: Benchmark 4 AST adapts without crashing:",
        f"{len(benchmark_ir.statements)} top-level IR statements,",
        f"{unsupported_count} unsupported diagnostic(s)",
    )


if __name__ == "__main__":
    main()
