"""Probe seeded MT19937 uniform and normal streams against GNU Octave.

GNU Octave is an independent reference. A match is evidence for that
implementation/version only; MathWorks MATLAB parity still needs a
MathWorks-produced fixture.
"""
from __future__ import annotations

from pathlib import Path
import subprocess
import tempfile

import numpy as np
from scipy.io import loadmat

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="plottwist-rng-probe-") as directory:
        output = Path(directory) / "rng.mat"
        escaped = str(output).replace("'", "''")
        expression = (
            "rng(42, 'twister'); "
            "uniform_probe = rand(1, 16); "
            "probe = randn(1, 16); "
            f"save('-mat7-binary','{escaped}','uniform_probe','probe');"
        )
        completed = subprocess.run(
            ["octave", "--quiet", "--eval", expression],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        if completed.returncode:
            raise RuntimeError(completed.stdout + completed.stderr)
        reference = loadmat(output)
        expected_uniform = np.asarray(reference["uniform_probe"]).reshape(-1)
        expected = np.asarray(reference["probe"]).reshape(-1)

    legacy = np.random.RandomState(42)
    uniform_candidate = legacy.random_sample(16)
    normal_legacy = np.random.RandomState(42).standard_normal(16)

    # Reuse the exact legacy MT19937 state with NumPy's newer Ziggurat-based
    # Generator normal transform to separate seeding from normal conversion.
    state_source = np.random.RandomState(42).get_state()
    bit_generator = np.random.MT19937()
    bit_generator.state = {
        "bit_generator": "MT19937",
        "state": {"key": state_source[1], "pos": state_source[2]},
    }
    normal_from_legacy_state = np.random.Generator(bit_generator).standard_normal(16)

    print(
        "NumPy RandomState uniform: "
        f"max_abs_error={np.max(np.abs(uniform_candidate - expected_uniform)):.17g}"
    )
    print("  candidate:", np.array2string(uniform_candidate[:5], precision=17))
    print("  Octave:   ", np.array2string(expected_uniform[:5], precision=17))

    candidates = {
        "NumPy RandomState legacy normal": normal_legacy,
        "NumPy Generator MT19937 normal": np.random.Generator(
            np.random.MT19937(42)
        ).standard_normal(16),
        "NumPy Generator normal from legacy MT state": normal_from_legacy_state,
    }
    for label, candidate in candidates.items():
        print(f"{label}: max_abs_error={np.max(np.abs(candidate - expected)):.17g}")
        print("  candidate:", np.array2string(candidate[:5], precision=17))
    print("GNU Octave reference:", np.array2string(expected[:5], precision=17))


if __name__ == "__main__":
    main()
