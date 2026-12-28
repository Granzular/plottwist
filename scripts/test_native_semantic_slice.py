"""Focused regression tests for compile-time matrix and colon lowering."""
from __future__ import annotations

import numpy as np

from test_codegen import compile_source


def main() -> None:
    source = """
fs = 1000;
T = 1;
t = 0:1/fs:T-1/fs;
A = [1 2; 3 5];
B = [2 1; 1 3];
scalar_product = 2 * t;
matrix_product = A * B;
function_product = mtimes(A, B);
operator_matrix_power = A ^ 2;
function_matrix_power = mpower(A, 2);
scalar_function_power = mpower(3, 2);
right_division = A / B;
left_division = A \\ B;
scalar_right = A / 2;
scalar_left = 2 \\ A;
"""

    code, _ = compile_source(source)
    namespace = {}
    exec(compile(code, "<native-lowering-regression>", "exec"), namespace)

    assert namespace["t"].shape == (1, 1000)
    assert namespace["t"][0, 0] == 0
    assert np.isclose(namespace["t"][0, -1], 0.999)
    assert np.array_equal(namespace["scalar_product"], 2 * namespace["t"])

    expected_product = np.array([[4, 7], [11, 18]])
    assert np.array_equal(namespace["matrix_product"], expected_product)
    assert np.array_equal(namespace["function_product"], expected_product)
    expected_power = np.linalg.matrix_power(namespace["A"], 2)
    assert np.array_equal(namespace["operator_matrix_power"], expected_power)
    assert np.array_equal(namespace["function_matrix_power"], expected_power)
    assert namespace["scalar_function_power"] == 9
    assert np.allclose(namespace["right_division"], np.linalg.solve(
        namespace["B"].T, namespace["A"].T
    ).T)
    assert np.allclose(namespace["left_division"], np.linalg.solve(
        namespace["A"], namespace["B"]
    ))
    assert np.allclose(namespace["scalar_right"], namespace["A"] / 2)
    assert np.allclose(namespace["scalar_left"], namespace["A"] / 2)

    # These checks target the original failure: semantic dispatch must not
    # be expanded into runtime ndim conditionals in generated expressions.
    assert "np.ndim(" not in code
    assert "np.matmul(" not in code
    assert "np.linalg.lstsq(" in code
    assert "np.linalg.solve(" not in code
    assert "_mt." not in code and "_pt_compat_" not in code

    print("PASS: compile-time scalar/matrix operation selection")
    print("PASS: mtimes, mpower, mrdivide, and mldivide numerical semantics")
    print("PASS: compile-time colon evaluation and MATLAB row-vector shape")
    print("PASS: generated expressions contain no runtime ndim dispatch")


if __name__ == "__main__":
    main()
