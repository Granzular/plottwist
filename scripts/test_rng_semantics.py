"""Acceptance tests for Plottwist deterministic pseudorandom semantics."""
from __future__ import annotations

from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.transpiler import matlab_compat as mt


def main() -> None:
    mt.rng(42, "twister")
    first = mt.randn((1, 100_000))
    mt.rng(42, "twister")
    replay = mt.randn((1, 100_000))
    np.testing.assert_array_equal(first, replay)
    assert first.shape == (1, 100_000)

    mt.rng(42, "twister")
    first_chunk = mt.randn((1, 32))
    second_chunk = mt.randn((1, 32))
    assert not np.array_equal(first_chunk, second_chunk)

    samples = first.ravel()
    mean = float(np.mean(samples))
    std = float(np.std(samples))
    skew = float(np.mean(samples ** 3))
    kurtosis = float(np.mean(samples ** 4))
    assert abs(mean) < 0.015, mean
    assert 0.985 < std < 1.015, std
    assert abs(skew) < 0.06, skew
    assert 2.90 < kurtosis < 3.10, kurtosis

    mt.rng(7, "twister")
    shaped = mt.randn(np.array([[1, 4000]]))
    assert shaped.shape == (1, 4000)

    print("PASS: identical seed and call sequence reproduce identical samples.")
    print("PASS: generator state advances between calls.")
    print(f"PASS: normal sample statistics (mean={mean:.5f}, std={std:.5f}).")
    print("PASS: randn(size) preserves requested row-vector shape.")


if __name__ == "__main__":
    main()
