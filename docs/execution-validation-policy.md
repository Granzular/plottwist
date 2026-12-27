# Python Execution Validation Policy

## Scope

The execution validator is a structural preflight guard for generated Python. It is not a complete Python sandbox. The child process, time limit, output limits, temporary working directory, and restricted environment remain separate execution controls.

## Policy

- Parse Python into an AST and inspect syntax nodes; never scan source text for blocked words.
- Allow normal identifiers, user-defined functions, variables, strings, comments, and harmless attributes even when their spelling matches a restricted capability.
- Permit the built-in `compile()`: it constructs a code object but does not execute it. Dynamic execution through the built-in `eval()` and `exec()` remains restricted.
- Resolve imported module aliases before checking sensitive module operations. Restrictions on file-oriented NumPy APIs and Matplotlib backend/output APIs apply to qualified module paths, not unrelated objects with methods named `load`, `savefig`, or `use`.
- Continue to reject unapproved imports, relative imports, wildcard/private imports, and private runtime attributes.
- A user-defined function or variable may shadow a restricted built-in name; the validator must not confuse that binding with access to the built-in capability.

## Limitations and security boundary

AST checks are not a security boundary. Python's object model and permitted libraries expose complex capabilities, and static name binding is not full scope or data-flow analysis. The existing subprocess, timeout, output caps, and environment filtering reduce exposure but do not provide OS-level filesystem or network isolation. A stronger hostile-code threat model requires OS controls such as a dedicated low-privilege identity, filesystem isolation, and network restrictions.

## Regression coverage

Tests cover ordinary identifiers and strings, `compile()`, direct and aliased dynamic execution, user-defined shadowing, module-qualified sensitive APIs, harmless same-named object methods, and private runtime introspection.
