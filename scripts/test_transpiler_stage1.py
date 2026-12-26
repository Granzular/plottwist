"""Regression checks for correctness fixes in transpiler stages 1-3."""
from __future__ import annotations

from types import SimpleNamespace
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np

from miss_hit_poc import assert_parses
from core.transpiler.ir import UnsupportedStatement
from core.transpiler.miss_hit_adapter import MissHitAdapter
from core.transpiler.semantic import analyze_script
from core.transpiler.codegen import generate_python


def compile_source(source: str):
    tree, _ = assert_parses(source, "stage1_regression.m")
    script = MissHitAdapter().adapt(tree, "stage1_regression.m")
    analysis = analyze_script(script)
    result = generate_python(analysis)
    assert result.success, result.error
    return result, analysis


def main() -> None:
    # MATLAB A.\\B means B./A. This regression protects operand order.
    result, analysis = compile_source(
        "A = [2 4];\nB = [8 12];\nC = A.\\B;\n"
    )
    namespace = {}
    exec(compile(result.python_code, "<left-division>", "exec"), namespace)
    assert np.array_equal(namespace["C"], [[4, 3]]), namespace["C"]
    assert result.diagnostics == analysis.diagnostics
    print("PASS: element-wise left division reverses operands")
    print("PASS: code-generation result preserves semantic diagnostics")

    # The parser's compound-assignment node is intentionally rejected until
    # its exact operator token and MATLAB read/modify/write semantics are
    # represented in the IR. It must never be rewritten as plain assignment.
    adapter = MissHitAdapter()
    compound_type = type("Compound_Assignment_Statement", (), {})
    fake_compound = compound_type()
    fake_compound.n_lhs = SimpleNamespace()
    fake_compound.n_rhs = SimpleNamespace()
    statement = adapter._statement(fake_compound)
    assert isinstance(statement, UnsupportedStatement)
    assert adapter.diagnostics
    assert adapter.diagnostics[0].code == "UNSUPPORTED_AST_COMPOUND_ASSIGNMENT_STATEMENT"
    print("PASS: compound assignment fails closed instead of losing its operator")

    result, _ = compile_source(
        "a = [1 0];\nb = [0 1];\nc = a & b;\nd = a | b;\ne = 1 && 0;\nf = 1 || 0;\n"
    )
    namespace = {}
    exec(compile(result.python_code, "<logical-operators>", "exec"), namespace)
    assert np.array_equal(namespace["c"], [[False, False]])
    assert np.array_equal(namespace["d"], [[True, True]])
    assert namespace["e"] is False
    assert namespace["f"] is True
    print("PASS: element-wise and scalar short-circuit logical operators")


if __name__ == "__main__":
    main()
