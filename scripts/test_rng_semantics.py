"""Acceptance tests for generated native MATLAB RNG semantics."""
from __future__ import annotations

from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from miss_hit_poc import assert_parses
from core.transpiler.miss_hit_adapter import MissHitAdapter
from core.transpiler.codegen import generate_python
from core.transpiler.semantic import analyze_script


def main() -> None:
    source = """
rng(42, 'twister');
first = randn(1, 100000);
rng(42, 'twister');
replay = randn(1, 100000);
rng(42, 'twister');
first_chunk = randn(1, 32);
second_chunk = randn(1, 32);
rng(7, 'twister');
shaped = randn(size([1 2 3 4]));
"""
    tree, _ = assert_parses(source, "rng_native.m")
    script = MissHitAdapter().adapt(tree, "rng_native.m")
    result = generate_python(analyze_script(script))
    assert result.success, result.error
    assert "_mt." not in result.python_code
    assert "_pt_compat_" not in result.python_code
    namespace = {}
    exec(compile(result.python_code, "<generated-rng>", "exec"), namespace)

    first = namespace["first"]
    replay = namespace["replay"]
    np.testing.assert_array_equal(first, replay)
    assert first.shape == (1, 100_000)
    assert not np.array_equal(namespace["first_chunk"], namespace["second_chunk"])
    assert namespace["shaped"].shape == (1, 4)

    samples = first.ravel()
    mean = float(np.mean(samples))
    std = float(np.std(samples))
    skew = float(np.mean(samples ** 3))
    kurtosis = float(np.mean(samples ** 4))
    assert abs(mean) < 0.015, mean
    assert 0.985 < std < 1.015, std
    assert abs(skew) < 0.06, skew
    assert 2.90 < kurtosis < 3.10, kurtosis

    print("PASS: generated rng seed resets reproduce identical samples.")
    print("PASS: generated randn advances state and preserves requested shape.")
    print(f"PASS: normal sample statistics (mean={mean:.5f}, std={std:.5f}).")


if __name__ == "__main__":
    main()
