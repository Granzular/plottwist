"""End-to-end execution and numerical acceptance checks for Benchmark 4.

The test verifies complete generated-program execution and deterministic DSP
reference outputs. Random-number behaviour is tested separately for
reproducibility and statistical properties within Plottwist.
"""
from __future__ import annotations

from pathlib import Path
import os
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.io import loadmat, savemat

from miss_hit_poc import assert_parses
from core.transpiler.miss_hit_adapter import MissHitAdapter
from core.transpiler.semantic import analyze_script
from core.transpiler.codegen import generate_python


def main() -> None:
    source_path = ROOT / "docs" / "benchmark4.m"
    source = source_path.read_text(encoding="utf-8")
    tree, _ = assert_parses(source, str(source_path))
    script = MissHitAdapter().adapt(tree, str(source_path))
    assert not script.diagnostics, script.diagnostics

    analysis = analyze_script(script)
    errors = analysis.errors
    for diagnostic in errors:
        print(f"ERROR {diagnostic.code}: {diagnostic.message}")
    assert not errors, errors

    rng_warnings = [
        item for item in analysis.warnings
        if item.code == "MATLAB_FUNCTION_SEMANTICS_REVIEW"
        and item.message.startswith(("rng:", "randn:"))
    ]
    assert not rng_warnings, f"RNG sequence identity is not a compatibility warning: {rng_warnings}"

    generated = generate_python(analysis)
    assert generated.success, generated.error
    assert generated.python_code
    generated_bytes = len(generated.python_code.encode("utf-8"))
    assert generated_bytes < 64 * 1024, (
        f"Generated Benchmark 4 Python exceeds the 64 KiB execution limit: {generated_bytes} bytes"
    )
    assert "np.where(" not in generated.python_code, (
        "Benchmark 4 still contains generic runtime index/type dispatch."
    )
    print(f"PASS: complete Benchmark 4 source generated ({generated_bytes} bytes; below 64 KiB).")

    namespace: dict[str, object] = {}
    exec(compile(generated.python_code, "<benchmark4-generated>", "exec"), namespace)
    expected_variables = (
        "t", "x_signal", "x_noise1", "x_noise2", "noise", "x",
        "ba", "aa", "bz", "az", "b_ref", "a_ref",
        "coefficient_error_b", "coefficient_error_a",
        "z", "p", "k", "pole_magnitudes", "is_stable", "y",
        "H", "f", "magnitude_db", "phase_response",
        "impulse_response", "impulse_samples", "nfft",
        "X", "Y", "P2_x", "P2_y", "P1_x", "P1_y", "f_fft",
    )
    for name in expected_variables:
        assert name in namespace, f"Generated benchmark omitted {name}."
    assert np.asarray(namespace["x"]).shape == (1, 4000)
    assert np.asarray(namespace["y"]).shape == (1, 4000)
    assert np.asarray(namespace["H"]).shape == (2048, 1)
    assert np.asarray(namespace["f"]).shape == (2048, 1)
    assert np.asarray(namespace["impulse_response"]).shape == (64, 1)
    assert np.asarray(namespace["impulse_samples"]).shape == (1, 64)
    assert namespace["nfft"] == 4096
    assert bool(np.asarray(namespace["is_stable"]).item())
    assert np.isfinite(namespace["y"]).all()
    assert np.isfinite(namespace["magnitude_db"]).all()
    assert np.isfinite(namespace["phase_response"]).all()
    assert np.isfinite(namespace["P1_x"]).all()
    assert np.isfinite(namespace["P1_y"]).all()
    assert len(plt.get_fignums()) == 5, plt.get_fignums()
    print("PASS: generated Benchmark 4 executes and produces all five figures.")
    print("PASS: DSP outputs, vector orientations, FFT dimensions and stability.")

    if os.environ.get("PLOTTWIST_SKIP_OCTAVE_REFERENCE") == "1":
        print("SKIP: independent GNU Octave comparison was disabled by the workflow.")
        return

    # Independent GNU Octave reference: use the exact same generated input
    # vector x in both runtimes. This validates the entire deterministic DSP
    # pipeline without conflating it with the distinct randn algorithms.
    octave = os.environ.get("OCTAVE", "octave")
    reference_source = ROOT / "scripts" / "octave_benchmark4_reference.m"
    with tempfile.TemporaryDirectory(prefix="plottwist-benchmark4-") as directory:
        input_mat = Path(directory) / "benchmark4-input.mat"
        output_mat = Path(directory) / "benchmark4-reference.mat"
        savemat(input_mat, {"x": np.asarray(namespace["x"])})
        names = (
            "ba", "aa", "bz", "az", "b_ref", "a_ref",
            "coefficient_error_b", "coefficient_error_a",
            "z", "p", "k", "pole_magnitudes", "is_stable",
            "y", "H", "f", "magnitude_db", "phase_response",
            "impulse_response", "impulse_samples",
            "nfft", "X", "Y", "P2_x", "P2_y", "P1_x", "P1_y", "f_fft",
        )
        args = ", ".join(f"'{name}'" for name in names)
        escaped_source = str(reference_source).replace("'", "''")
        escaped_input = str(input_mat).replace("'", "''")
        escaped_output = str(output_mat).replace("'", "''")
        expression = (
            "pkg load signal; "
            f"load('{escaped_input}', 'x'); "
            f"run('{escaped_source}'); "
            f"save('-mat7-binary','{escaped_output}',{args});"
        )
        completed = subprocess.run(
            [octave, "--quiet", "--eval", expression],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        if completed.returncode:
            raise RuntimeError(
                "GNU Octave Benchmark 4 reference failed:\\n"
                + completed.stdout + completed.stderr
            )
        reference = loadmat(output_mat)

    for name in names:
        actual = np.atleast_2d(np.asarray(namespace[name]))
        expected = np.atleast_2d(np.asarray(reference[name]))
        assert actual.shape == expected.shape, (
            f"{name}: Python shape {actual.shape}, Octave shape {expected.shape}"
        )
        if name == "z":
            # A fifth-order bilinear design creates a tightly clustered set
            # of repeated zeros at -1. Individual roots are ill-conditioned,
            # while their reconstructed polynomial remains well-conditioned.
            np.testing.assert_allclose(
                np.sort_complex(actual.ravel()),
                np.sort_complex(expected.ravel()),
                rtol=5e-4, atol=5e-4, err_msg=name,
            )
            np.testing.assert_allclose(
                np.poly(actual.ravel()),
                np.poly(expected.ravel()),
                rtol=1e-8, atol=1e-10, err_msg=f"{name} polynomial",
            )
        elif name == "p":
            np.testing.assert_allclose(
                np.sort_complex(actual.ravel()),
                np.sort_complex(expected.ravel()),
                rtol=1e-8, atol=1e-10, err_msg=name,
            )
        elif name == "magnitude_db":
            # Deep stopband bins are near the floating-point floor; compare
            # them with an absolute dB tolerance rather than relative error.
            np.testing.assert_allclose(
                actual, expected, rtol=1e-7, atol=2e-5, err_msg=name,
            )
        elif name == "phase_response":
            # Phase is numerically undefined where the response is near zero.
            # Compare it only where both implementations retain > -120 dB.
            actual_db = np.asarray(namespace["magnitude_db"]).ravel()
            expected_db = np.asarray(reference["magnitude_db"]).ravel()
            meaningful = np.minimum(actual_db, expected_db) > -120
            np.testing.assert_allclose(
                actual.ravel()[meaningful], expected.ravel()[meaningful],
                rtol=1e-8, atol=1e-8, err_msg=name,
            )
        else:
            np.testing.assert_allclose(
                actual, expected, rtol=1e-9, atol=1e-11, err_msg=name,
            )
        print(f"PASS: GNU Octave Benchmark 4 DSP parity — {name}")

    print("PASS: RNG sequence identity with MATLAB is not required; see RNG semantic tests.")
    plt.close("all")


if __name__ == "__main__":
    main()
