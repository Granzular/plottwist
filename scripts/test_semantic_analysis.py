"""Semantic mapping regression checks for the native MATLAB transpiler."""
from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from miss_hit_poc import assert_parses
from core.transpiler.ir import (
    Assignment,
    BinaryExpression,
    DiagnosticCategory,
    DiagnosticSeverity,
    ForStatement,
    IfStatement,
    RangeExpression,
    ReferenceExpression,
    UnaryExpression,
)
from core.transpiler.miss_hit_adapter import MissHitAdapter
from core.transpiler.codegen import _FUNCTIONS
from core.transpiler.semantic import (
    FUNCTION_MAPPINGS,
    ReferenceKind,
    analyze_script,
)


def main() -> None:
    source = """fs = 1000;
t = 0:1/fs:1-1/fs;
M = [1 2; 3 4];
A = M';
B = M.';
P = M * M;
Q = M .* M;
R = M ^ 2;
S = M .^ 2;
[b, a] = butter(4, 100/(fs/2));
y = filter(b, a, M(1, :));
[H, f] = freqz(b, a, 512, fs);
X = fft(y);
Z = ifft(X);
"""
    tree, _ = assert_parses(source, "semantic_fixture.m")
    script = MissHitAdapter().adapt(tree, "semantic_fixture.m")
    analysis = analyze_script(script)

    assert {"fs", "t", "M", "A", "B", "P", "Q", "R", "S", "b", "a", "y", "H", "f", "X", "Z"} <= analysis.symbols
    assert len(analysis.ranges) == 1
    assert analysis.ranges[0].strategy == "matlab_colon"
    assert analysis.ranges[0].endpoint == "inclusive"

    # Use direct structural assertions rather than relying on ordering.
    calls = {item.function.matlab_name for item in analysis.references if item.function}
    assert {"butter", "filter", "freqz", "fft", "ifft"} <= calls
    assert any(
        item.kind == ReferenceKind.ARRAY_INDEX
        for item in analysis.references
    )
    assert len(analysis.indexes) == 1

    operator_meanings = {item.mapping.meaning for item in analysis.operators}
    assert {
        "matrix_multiplication",
        "elementwise_multiplication",
        "matrix_power",
        "elementwise_power",
        "conjugate_transpose",
        "nonconjugate_transpose",
    } <= operator_meanings

    # These are deterministic semantic adaptations, not user-facing warnings.
    # Keep the semantic annotations above: only the routine warning policy changed.
    warning_codes = {item.code for item in analysis.warnings}
    routine_adaptation_codes = {
        "MATLAB_INDEX_BASE_ADJUSTMENT",
        "MATLAB_RANGE_INCLUSIVE_ENDPOINT",
        "MATLAB_OPERATOR_MATRIX_MULTIPLICATION",
        "MATLAB_OPERATOR_CONJUGATE_TRANSPOSE",
    }
    assert not (warning_codes & routine_adaptation_codes), warning_codes
    assert not analysis.errors, analysis.errors

    butter = next(item for item in analysis.references if item.function and item.function.matlab_name == "butter")
    assert butter.function.python_target == "core.transpiler.matlab_compat.butter"
    assert butter.function.returns_multiple_values
    assert FUNCTION_MAPPINGS["filter"].python_target == "core.transpiler.matlab_compat.filter"
    assert next(
        item.mapping.helper for item in analysis.operators
        if item.mapping.meaning == "matrix_multiplication"
    ) == "core.transpiler.matlab_compat.mtimes"
    assert next(
        item.mapping.helper for item in analysis.operators
        if item.mapping.meaning == "conjugate_transpose"
    ) == "core.transpiler.matlab_compat.ctranspose"
    assert FUNCTION_MAPPINGS["freqz"].python_target == "core.transpiler.matlab_compat.freqz"
    assert set(FUNCTION_MAPPINGS) == set(_FUNCTIONS), (set(FUNCTION_MAPPINGS) - set(_FUNCTIONS), set(_FUNCTIONS) - set(FUNCTION_MAPPINGS))

    # A name assigned in the script is an array/scalar variable, not a call.
    ambiguous_source = "candidate = 2; result = candidate(1);"
    ambiguous_tree, _ = assert_parses(ambiguous_source, "index_resolution.m")
    ambiguous = analyze_script(
        MissHitAdapter().adapt(ambiguous_tree, "index_resolution.m")
    )
    assert ambiguous.references[0].kind == ReferenceKind.ARRAY_INDEX
    assert not ambiguous.errors

    # An unregistered function must fail closed rather than become a guessed
    # Python call or be silently passed through.
    unknown_tree, _ = assert_parses(
        "x = mystery_function(1);", "unknown_function.m"
    )
    unknown = analyze_script(
        MissHitAdapter().adapt(unknown_tree, "unknown_function.m")
    )
    assert any(
        item.code == "UNSUPPORTED_OR_AMBIGUOUS_FUNCTION"
        and item.severity == DiagnosticSeverity.ERROR
        and item.category == DiagnosticCategory.UNSUPPORTED_CONSTRUCT
        for item in unknown.errors
    )

    # Nested control-flow traversal must still discover variables and calls.
    control_tree, _ = assert_parses(
        "x = 1; if x > 0\n for k = 1:3\n y(k) = sin(k);\n end\nend",
        "nested_semantics.m",
    )
    control = analyze_script(
        MissHitAdapter().adapt(control_tree, "nested_semantics.m")
    )
    assert "k" in control.symbols
    assert "y" in control.symbols
    assert "sin" in {item.function.matlab_name for item in control.references if item.function}
    assert not control.errors, control.errors


    array_condition_tree, _ = assert_parses(
        "x = [1 1]; if x; y = 1; end",
        "array_condition.m",
    )
    array_condition = analyze_script(
        MissHitAdapter().adapt(array_condition_tree, "array_condition.m")
    )
    assert any(
        item.code == "ARRAY_CONDITION_UNSUPPORTED"
        for item in array_condition.errors
    )

    invalid_arity_tree, _ = assert_parses("x = max();", "invalid_arity.m")
    invalid_arity = analyze_script(
        MissHitAdapter().adapt(invalid_arity_tree, "invalid_arity.m")
    )
    assert any(
        item.code == "UNSUPPORTED_FUNCTION_ARITY"
        for item in invalid_arity.errors
    )

    multi_output_tree, _ = assert_parses(
        "[values, indices] = max([1 2]);",
        "unsupported_max_outputs.m",
    )
    multi_output = analyze_script(
        MissHitAdapter().adapt(multi_output_tree, "unsupported_max_outputs.m")
    )
    assert any(
        item.code == "UNSUPPORTED_FUNCTION_OUTPUT_ARITY"
        for item in multi_output.errors
    )

    print("PASS: script symbols and nested control-flow traversal")
    print("PASS: function-vs-index resolution uses explicit symbols and registry")
    print("PASS: DSP function registry maps butter/filter/freqz/fft/ifft")
    print("PASS: every semantically accepted function has a generator mapping")
    print("PASS: MATLAB matrix/element-wise operators retain distinct semantics")
    print("PASS: transpose, 1-based indexing and inclusive ranges are annotated without routine warnings")
    print("PASS: unknown functions fail closed with structured errors")


if __name__ == "__main__":
    main()
