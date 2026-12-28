"""Finalize standalone Python output from the native MATLAB transpiler.

Current semantic lowering emits direct library calls and does not require
compatibility helpers. The compatibility-call closure below remains available
for legacy internal callers; it is not used by the current code generator.
"""
from __future__ import annotations

import ast
from pathlib import Path


_COMPAT_SOURCE = Path(__file__).with_name("matlab_compat.py")

class _CompatibilityTransformer(ast.NodeTransformer):
    def __init__(self):
        self.needs_pyplot = False

    @staticmethod
    def _attribute(name):
        return ast.Attribute(
            value=ast.Name(id="plt", ctx=ast.Load()),
            attr=name,
            ctx=ast.Load(),
        )

    @staticmethod
    def _call(function, args):
        return ast.Call(func=function, args=args, keywords=[])

    def visit_Call(self, node):
        self.generic_visit(node)
        function = node.func
        if isinstance(function, ast.Attribute) and isinstance(function.value, ast.Name) and function.value.id == "plt":
            self.needs_pyplot = True
            return node
        if not (
            isinstance(function, ast.Attribute)
            and isinstance(function.value, ast.Name)
            and function.value.id == "_mt"
        ):
            return node

        name = function.attr
        args = node.args
        if node.keywords:
            return node

        if name in {"plot", "stem"} and len(args) == 2:
            self.needs_pyplot = True
            # Match the compatibility wrapper's vector-shape normalization.
            normalized = [
                ast.Call(
                    func=ast.Attribute(
                        value=ast.Call(
                            func=ast.Attribute(
                                value=ast.Name(id="np", ctx=ast.Load()),
                                attr="asarray",
                                ctx=ast.Load(),
                            ),
                            args=[argument],
                            keywords=[],
                        ),
                        attr="squeeze",
                        ctx=ast.Load(),
                    ),
                    args=[],
                    keywords=[],
                )
                for argument in args
            ]
            return ast.copy_location(self._call(self._attribute(name), normalized), node)

        if name in {"title", "xlabel", "ylabel"} and len(args) == 1:
            self.needs_pyplot = True
            converted = ast.Call(func=ast.Name(id="str", ctx=ast.Load()), args=args, keywords=[])
            return ast.copy_location(self._call(self._attribute(name), [converted]), node)

        if name == "grid" and len(args) == 1 and isinstance(args[0], ast.Constant):
            state = str(args[0].value).lower()
            if state in {"on", "true", "1"}:
                enabled = ast.Constant(value=True)
            elif state in {"off", "false", "0"}:
                enabled = ast.Constant(value=False)
            else:
                return node
            self.needs_pyplot = True
            return ast.copy_location(self._call(self._attribute("grid"), [enabled]), node)

        if name == "figure" and not args:
            self.needs_pyplot = True
            return ast.copy_location(self._call(self._attribute("figure"), []), node)

        if name == "close" and len(args) <= 1:
            self.needs_pyplot = True
            close_args = args if args else [ast.Constant(value="all")]
            return ast.copy_location(self._call(self._attribute("close"), close_args), node)

        return node


class _ResolveCompatibilityCalls(ast.NodeTransformer):
    def __init__(self, names):
        self.names = names

    def visit_Attribute(self, node):
        if (
            isinstance(node.value, ast.Name)
            and node.value.id == "_mt"
        ):
            if node.attr not in self.names:
                raise ValueError(f"Unknown compatibility helper {node.attr!r}.")
            return ast.copy_location(
                ast.Name(id=self.names[node.attr], ctx=ast.Load()),
                node,
            )
        return self.generic_visit(node)


class _RenameCompatibilityNames(ast.NodeTransformer):
    def __init__(self, names):
        self.names = names

    def visit_Name(self, node):
        if node.id in self.names:
            node.id = self.names[node.id]
        return node

    def visit_FunctionDef(self, node):
        node.name = self.names.get(node.name, node.name)
        return self.generic_visit(node)

    def visit_AsyncFunctionDef(self, node):
        node.name = self.names.get(node.name, node.name)
        return self.generic_visit(node)

    def visit_ClassDef(self, node):
        node.name = self.names.get(node.name, node.name)
        return self.generic_visit(node)

    def visit_Global(self, node):
        node.names = [self.names.get(name, name) for name in node.names]
        return node

    def visit_Nonlocal(self, node):
        node.names = [self.names.get(name, name) for name in node.names]
        return node


def _target_names(node):
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return {node.name}
    if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        names = set()
        for target in targets:
            names.update(item.id for item in ast.walk(target) if isinstance(item, ast.Name))
        return names
    return set()


def _compatibility_definitions(source):
    module = ast.parse(source, filename="matlab_compat.py")
    definitions = {}
    for node in module.body:
        for name in _target_names(node):
            definitions[name] = node
    return definitions


def _loaded_names(node):
    loaded = {
        item.id for item in ast.walk(node)
        if isinstance(item, ast.Name) and isinstance(item.ctx, ast.Load)
    }
    local = {
        item.id for item in ast.walk(node)
        if isinstance(item, ast.Name) and isinstance(item.ctx, ast.Store)
    }
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
        arguments = node.args
        local.update(
            argument.arg for argument in (
                *arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs
            )
        )
        if arguments.vararg:
            local.add(arguments.vararg.arg)
        if arguments.kwarg:
            local.add(arguments.kwarg.arg)
    global_names = {
        name for item in ast.walk(node) if isinstance(item, ast.Global)
        for name in item.names
    }
    return (loaded - local) | global_names


def _collect_helpers(tree, compat_source):
    available = _compatibility_definitions(compat_source)
    required = set()
    visiting = set()
    ordered = []

    def visit(name):
        if name not in available:
            raise ValueError(f"Compatibility helper {name!r} is not defined.")
        if name in required:
            return
        if name in visiting:
            raise ValueError(f"Circular compatibility dependency involving {name!r}.")
        visiting.add(name)
        node = available[name]
        for dependency in sorted(_loaded_names(node) & available.keys()):
            visit(dependency)
        visiting.remove(name)
        required.add(name)
        if node not in ordered:
            ordered.append(node)

    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "_mt"
        ):
            visit(node.func.attr)

    return ordered


class _SimplifyExpressions(ast.NodeTransformer):
    """Apply conservative, side-effect-safe simplifications to generated Python."""

    _BINARY = {
        ast.Add: lambda a, b: a + b,
        ast.Sub: lambda a, b: a - b,
        ast.Mult: lambda a, b: a * b,
        ast.Div: lambda a, b: a / b,
        ast.Pow: lambda a, b: a ** b,
    }

    @staticmethod
    def _numeric(node):
        return (
            isinstance(node, ast.Constant)
            and isinstance(node.value, (int, float))
            and not isinstance(node.value, bool)
        )

    @staticmethod
    def _safe_to_discard(node):
        return isinstance(node, (ast.Name, ast.Constant))

    def visit_BinOp(self, node):
        self.generic_visit(node)
        operation = self._BINARY.get(type(node.op))
        if operation and self._numeric(node.left) and self._numeric(node.right):
            try:
                value = operation(node.left.value, node.right.value)
                if isinstance(value, (int, float)) and value == value and abs(value) != float("inf"):
                    return ast.copy_location(ast.Constant(value=value), node)
            except (ArithmeticError, OverflowError, ValueError):
                pass

        if isinstance(node.op, ast.Add):
            if self._numeric(node.right) and node.right.value == 0:
                return node.left
            if self._numeric(node.left) and node.left.value == 0:
                return node.right
        elif isinstance(node.op, ast.Sub):
            if self._numeric(node.right) and node.right.value == 0:
                return node.left
        elif isinstance(node.op, ast.Mult):
            if self._numeric(node.right) and node.right.value == 1:
                return node.left
            if self._numeric(node.left) and node.left.value == 1:
                return node.right
        elif isinstance(node.op, ast.Div):
            if self._numeric(node.right) and node.right.value == 1:
                return node.left
        elif isinstance(node.op, ast.Pow):
            if self._numeric(node.right) and node.right.value == 1:
                return node.left
            if self._numeric(node.right) and node.right.value == 0 and self._safe_to_discard(node.left):
                return ast.copy_location(ast.Constant(value=1), node)
        return node

    def visit_UnaryOp(self, node):
        self.generic_visit(node)
        if self._numeric(node.operand):
            if isinstance(node.op, ast.UAdd):
                return ast.copy_location(ast.Constant(value=+node.operand.value), node)
            if isinstance(node.op, ast.USub):
                return ast.copy_location(ast.Constant(value=-node.operand.value), node)
        return node


def make_standalone(source: str, *, compat_source: str | None = None) -> str:
    """Rewrite native wrappers and include only the required compatibility code."""
    tree = ast.parse(source)
    transformer = _CompatibilityTransformer()
    tree = transformer.visit(tree)
    tree = _SimplifyExpressions().visit(tree)
    ast.fix_missing_locations(tree)

    compatibility_source = (
        _COMPAT_SOURCE.read_text(encoding="utf-8")
        if compat_source is None else compat_source
    )
    helper_nodes = _collect_helpers(tree, compatibility_source)

    # Prefix copied names to avoid collisions with variables in the translated
    # script. The same rename is applied to calls, global declarations and state.
    helper_names = set()
    for node in helper_nodes:
        helper_names.update(_target_names(node))
    renamed = {name: f"_pt_compat_{name}" for name in helper_names}
    if renamed:
        tree = _ResolveCompatibilityCalls(renamed).visit(tree)
        helper_nodes = [_RenameCompatibilityNames(renamed).visit(node) for node in helper_nodes]
        ast.fix_missing_locations(tree)
        for node in helper_nodes:
            ast.fix_missing_locations(node)

    body = ast.unparse(tree)
    sections = ["import numpy as np", "from scipy import signal"]
    if any(
        isinstance(node, ast.Attribute) and node.attr == "stdout"
        and isinstance(node.value, ast.Name) and node.value.id == "sys"
        for node in ast.walk(tree)
    ):
        sections.append("import sys")
    if transformer.needs_pyplot:
        sections.append("import matplotlib.pyplot as plt")
    if helper_nodes:
        sections.append("\n\n".join(ast.unparse(node) for node in helper_nodes))
    sections.append(body)
    result = "\n\n".join(section for section in sections if section.strip()) + "\n"

    final_tree = ast.parse(result)
    for node in ast.walk(final_tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "_mt":
            raise ValueError("Standalone generation left an unresolved compatibility reference.")
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            modules = (
                [alias.name for alias in node.names]
                if isinstance(node, ast.Import) else [node.module or ""]
            )
            if any(module == "core" or module.startswith("core.") for module in modules):
                raise ValueError("Standalone generation cannot import Plottwist modules.")
    compile(final_tree, "<standalone-python>", "exec")
    return result
