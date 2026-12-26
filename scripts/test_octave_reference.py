"""Compare generated Python outputs against an independent GNU Octave run.

This is an integration-level numerical oracle for the deliberately bounded
MATLAB syntax fixture in octave_reference_source.m. Octave executes the
original source; the native transpiler executes generated Python. scipy.io
reads Octave's MAT-file without altering array dimensions.
"""
from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
from scipy.io import loadmat

from test_codegen import compile_source


VARIABLES = (
    "row",
    "column",
    "matrix",
    "row_transposed",
    "column_transposed",
    "matrix_transposed",
    "matrix_nonconjugate_transposed",
    "linear_column",
    "selected_row",
    "colon_values",
    "elementwise_product",
    "left_division",
    "logical_mask",
    "logical_selection",
)


def octave_quote(value: str) -> str:
    return value.replace("'", "''")


def main() -> None:
    octave = shutil.which("octave-cli") or shutil.which("octave")
    if not octave:
        raise RuntimeError("GNU Octave is required for independent reference testing.")

    source_path = ROOT / "scripts" / "octave_reference_source.m"
    source = source_path.read_text(encoding="utf-8")
    generated, _ = compile_source(source)
    namespace: dict[str, object] = {}
    exec(compile(generated, "<octave-reference-fixture>", "exec"), namespace)

    with tempfile.TemporaryDirectory(prefix="plottwist-octave-") as directory:
        mat_path = Path(directory) / "octave-reference.mat"
        variable_args = ", ".join(f"'{name}'" for name in VARIABLES)
        expression = (
            f"run('{octave_quote(str(source_path))}'); "
            f"save('-mat7-binary','{octave_quote(str(mat_path))}',{variable_args});"
        )
        completed = subprocess.run(
            [octave, "--quiet", "--eval", expression],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        if completed.returncode:
            raise RuntimeError(
                "GNU Octave reference execution failed:\\n"
                + completed.stdout + completed.stderr
            )
        if not mat_path.is_file():
            raise RuntimeError("GNU Octave did not create its reference MAT-file.")
        reference = loadmat(mat_path)

    for name in VARIABLES:
        if name not in namespace:
            raise AssertionError(f"Generated Python did not define {name!r}.")
        expected = np.asarray(reference[name])
        actual = np.asarray(namespace[name])
        if expected.shape != actual.shape:
            raise AssertionError(
                f"{name}: shape mismatch; Octave={expected.shape}, Python={actual.shape}"
            )
        if expected.dtype.kind in "biu" and actual.dtype.kind in "biu":
            np.testing.assert_array_equal(actual, expected, err_msg=name)
        else:
            np.testing.assert_allclose(
                actual, expected, rtol=1e-12, atol=1e-12, equal_nan=True,
                err_msg=name,
            )
        print(f"PASS: Octave reference parity — {name} {expected.shape}")

    print(
        f"PASS: {len(VARIABLES)} outputs match GNU Octave for the bounded "
        "matrix, orientation, indexing and operator fixture."
    )

    dsp_source_path = ROOT / "scripts" / "octave_dsp_reference_source.m"
    dsp_source = dsp_source_path.read_text(encoding="utf-8")
    dsp_generated, _ = compile_source(dsp_source)
    dsp_namespace: dict[str, object] = {}
    exec(compile(dsp_generated, "<octave-dsp-reference>", "exec"), dsp_namespace)
    dsp_variables = (
        "b", "a", "filtered_signal", "filtered_column_signal", "frequency_response",
        "frequency_axis", "spectrum", "reconstructed_signal",
        "column_spectrum", "column_reconstructed_signal",
        "impulse_response", "impulse_samples", "z_roots", "p_roots",
        "gain", "peak_pole", "is_stable",
    )
    with tempfile.TemporaryDirectory(prefix="plottwist-octave-dsp-") as directory:
        dsp_mat_path = Path(directory) / "octave-dsp-reference.mat"
        dsp_variable_args = ", ".join(f"'{name}'" for name in dsp_variables)
        expression = (
            "pkg load signal; "
            f"run('{octave_quote(str(dsp_source_path))}'); "
            f"save('-mat7-binary','{octave_quote(str(dsp_mat_path))}',{dsp_variable_args});"
        )
        completed = subprocess.run(
            [octave, "--quiet", "--eval", expression],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        if completed.returncode:
            raise RuntimeError(
                "GNU Octave signal reference execution failed:\\n"
                + completed.stdout + completed.stderr
            )
        if not dsp_mat_path.is_file():
            raise RuntimeError("GNU Octave did not create its DSP reference MAT-file.")
        dsp_reference = loadmat(dsp_mat_path)

    for name in dsp_variables:
        expected = np.asarray(dsp_reference[name])
        actual = np.asarray(dsp_namespace[name])
        if expected.shape != actual.shape:
            raise AssertionError(
                f"DSP {name}: shape mismatch; Octave={expected.shape}, Python={actual.shape}"
            )
        if name in {"z_roots", "p_roots"}:
            # Root order is not part of the transfer-function contract.
            # Repeated zeros at -1 are ill-conditioned: tiny coefficient
            # round-off can split a triple root into a nearby complex cluster.
            # Poles remain under the strict numerical tolerance.
            root_rtol, root_atol = (
                (1e-5, 2e-5) if name == "z_roots" else (1e-9, 1e-11)
            )
            np.testing.assert_allclose(
                np.sort_complex(actual.ravel()),
                np.sort_complex(expected.ravel()),
                rtol=root_rtol,
                atol=root_atol,
                equal_nan=True,
                err_msg=f"DSP {name}",
            )
        else:
            np.testing.assert_allclose(
                actual, expected, rtol=1e-9, atol=1e-11, equal_nan=True,
                err_msg=f"DSP {name}",
            )
        print(f"PASS: Octave DSP reference parity — {name} {expected.shape}")

    print(
        f"PASS: {len(dsp_variables)} DSP outputs match GNU Octave signal-package "
        "references for Butterworth design, filtering, frequency response, FFT/IFFT and impulse response."
    )


if __name__ == "__main__":
    main()
