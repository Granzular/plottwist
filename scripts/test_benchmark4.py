"""Run the complete Benchmark 4 source through the native transpiler stages.

This is an acceptance-gate test, not a claim that Benchmark 4 is supported.
It verifies parsing/adaptation/analysis, then requires code generation to fail
closed while unsupported constructs remain. Once the benchmark is supported,
replace the expected-blocker assertions with Octave numerical and plot-data
comparisons.
"""
from __future__ import annotations

from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from miss_hit_poc import assert_parses
from core.transpiler.miss_hit_adapter import MissHitAdapter
from core.transpiler.semantic import analyze_script
from core.transpiler.codegen import generate_python
from core.transpiler.ir import UnsupportedStatement, DiagnosticSeverity


def main() -> None:
    source_path = ROOT / "docs" / "benchmark4.m"
    source = source_path.read_text(encoding="utf-8")

    tree, _ = assert_parses(source, str(source_path))
    print("PASS: complete Benchmark 4 source parses with MISS_HIT")

    script = MissHitAdapter().adapt(tree, str(source_path))
    unsupported_statements = [
        item for item in script.statements
        if isinstance(item, UnsupportedStatement)
    ]
    adapter_errors = [
        item for item in script.diagnostics
        if item.severity == DiagnosticSeverity.ERROR
    ]
    print(f"Adapter: {len(script.statements)} top-level statements")
    print(f"Adapter unsupported statements: {len(unsupported_statements)}")
    print(f"Adapter diagnostics: {len(script.diagnostics)}")

    analysis = analyze_script(script)
    errors = analysis.errors
    print(f"Semantic errors: {len(errors)}")
    print(f"Semantic warnings: {len(analysis.warnings)}")
    for diagnostic in errors:
        location = diagnostic.location
        where = (
            f"{location.line}:{location.column + 1}"
            if location is not None else "unknown location"
        )
        print(f"BLOCKER [{where}] {diagnostic.code}: {diagnostic.message}")

    result = generate_python(analysis)
    if result.success:
        raise AssertionError(
            "Benchmark 4 unexpectedly generated Python despite the known "
            "unsupported language/runtime features. Replace this gate with "
            "full Octave reference execution before claiming support."
        )
    print(f"PASS: code generation failed closed: {result.error}")

    # The complete benchmark must not be silently accepted as a translation.
    assert errors or adapter_errors or unsupported_statements, (
        "Benchmark 4 was rejected without a structured unsupported diagnostic."
    )
    print(
        "PASS: Benchmark 4 is explicitly classified as not yet translatable; "
        "no partial Python is accepted as a successful translation."
    )


if __name__ == "__main__":
    main()
