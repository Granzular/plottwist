"""Probe seeded MT19937 normal streams against GNU Octave.

GNU Octave is used as an independent reference here. A match is evidence for
that implementation/version only; MathWorks MATLAB parity still needs a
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
            "rng(42, 'twister'); probe = randn(1, 16); "
            f"save('-mat7-binary','{escaped}','probe');"
        )
        completed = subprocess.run(
            ["octave", "--quiet", "--eval", expression],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        if completed.returncode:
            raise RuntimeError(completed.stdout + completed.stderr)
        expected = np.asarray(loadmat(output)["probe"]).reshape(-1)

    candidates = {
        "NumPy RandomState legacy normal": np.random.RandomState(42).standard_normal(16),
        "NumPy Generator MT19937 normal": np.random.Generator(
            np.random.MT19937(42)
        ).standard_normal(16),
    }
    for label, candidate in candidates.items():
        print(f"{label}: max_abs_error={np.max(np.abs(candidate - expected)):.17g}")
        print("  candidate:", np.array2string(candidate[:5], precision=17))
    print("GNU Octave reference:", np.array2string(expected[:5], precision=17))


if __name__ == "__main__":
    main()
