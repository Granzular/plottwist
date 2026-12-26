"""Regression checks for correctness fixes in transpiler stages 1-3."""
from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np

from miss_hit_poc import assert_parses
from core.transpiler.ir import Assignment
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

    # MISS_HIT 0.9.44 names its multi-output assignment node
    # Compound_Assignment_Statement. Preserve every LHS target.
    multi_tree, _ = assert_parses("[left, right] = butter(2, 0.2);", "multi_output.m")
    multi_script = MissHitAdapter().adapt(multi_tree, "multi_output.m")
    multi_assignment = multi_script.statements[0]
    assert isinstance(multi_assignment, Assignment)
    assert len(multi_assignment.targets) == 2
    assert [target.value for target in multi_assignment.targets] == ["left", "right"]
    print("PASS: MISS_HIT compound-assignment node preserves multiple output targets")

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
