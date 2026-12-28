# Native semantic lowering: focused matrix and range slice

## Scope

This change addresses four closely related cases in the existing native code generator:

- MATLAB `mtimes` and binary `*`: emit scalar `*` when an operand is statically known to be scalar; otherwise emit matrix `@`.
- MATLAB `mrdivide` / binary `/`: emit scalar division for a statically scalar denominator, scalar-times-inverse for a statically scalar numerator, and a transposed linear solve for matrix operands.
- MATLAB `mldivide` / binary `\\`: emit scalar division for a statically scalar left operand, inverse-times-scalar for a statically scalar right operand, and a direct linear solve for matrix operands.
- MATLAB colon ranges: fold ranges whose bounds and step are compile-time numeric expressions into a literal NumPy row array. This includes simple propagation through scalar assignments, such as `fs = 1000; t = 0:1/fs:1-1/fs;`.

The compatibility implementations in `matlab_compat.py` remain the behavioural reference. Their runtime dispatch is not copied into generated code.

## Decisions

- Keep the current IR and semantic-analysis structure; this slice uses small compile-time facts in the generator rather than introducing a new type-inference subsystem.
- Do not emit runtime `np.ndim` branches for the cases above.
- Use `np.linalg.solve` for matrix division instead of embedding a least-squares fallback in every expression.
- Keep generated programs standalone: no Plottwist compatibility imports or helper calls.

## Boundaries and limitations

- Scalar/array selection is only made when the current generator can establish the operand kind from literals, constant scalar assignments, matrix literals, ranges, and transpose expressions.
- Unknown operands currently take the matrix-operation path for `*`, `/`, and `\\`. Dynamic scalar-vs-matrix dispatch is intentionally not generated; ambiguous inputs need a later explicit semantic diagnostic or stronger static facts.
- The matrix division path assumes the supported square/nonsingular solve cases. General MATLAB rectangular, rank-deficient, and least-squares behaviour is not claimed by this slice.
- Colon constant folding applies only when all three numeric values are known at translation time. Dynamic ranges use a compact `np.arange` expression and remain subject to floating-point endpoint limitations.
- This is a focused regression slice, not a claim of complete MATLAB compatibility.

## Verification

Run:

```bash
python scripts/test_codegen.py
python scripts/test_native_semantic_slice.py
```

The focused test checks numeric results and asserts that generated code contains no runtime `np.ndim` dispatch, `np.matmul` wrapper, least-squares expansion, or Plottwist compatibility calls.
