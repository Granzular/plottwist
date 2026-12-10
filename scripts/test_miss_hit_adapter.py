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
    DiagnosticCategory,
    ForStatement,
    IfStatement,
    MatrixExpression,
    RangeExpression,
    ReferenceExpression,
    UnaryExpression,
)
from core.transpiler.miss_hit_adapter import MissHitAdapter


def main() -> None:
    source = """fs = 1000;
t = 0:1/fs:1-1/fs;
M = [1 2; 3 4];
A = M';
B = M.';
[b, a] = butter(4, 100/(fs/2));
y = M(1, :);
if fs > 0
    for k = 1:3
        y(k) = y(k) + 1;
    end
end
"""
    tree, _ = assert_parses(source, "adapter_fixture.m")
    script = MissHitAdapter().adapt(tree, "adapter_fixture.m")
    assert not script.diagnostics, script.diagnostics
    assert len(script.statements) == 8, script.statements

    assignments = [item for item in script.statements if isinstance(item, Assignment)]
    assert len(assignments) == 7, assignments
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

    conditional = next(item for item in script.statements if isinstance(item, IfStatement))
    loop = conditional.branches[0].body[0]
    assert isinstance(loop, ForStatement)
    assert len(loop.body) == 1
    assert isinstance(loop.body[0], Assignment)
    assert isinstance(loop.body[0].value, BinaryExpression)

    assert assignments[0].location is not None
    assert assignments[0].location.line == 1
    print("PASS: AST-to-IR structure and source locations")
    print("PASS: conjugate and nonconjugate transpose remain distinct")
    print("PASS: parenthesized references remain unresolved for semantic analysis")
    print("PASS: matrix rows, ranges, multiple outputs, indexing and control flow")


if __name__ == "__main__":
    main()
