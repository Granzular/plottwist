"""Build self-contained Python from native-transpiler compatibility calls.

The compatibility module remains the source of truth. This module resolves the
helpers referenced by generated code, rewrites simple library wrappers to their
native equivalents, and copies only the remaining helper dependency closure.
"""
from __future__ import annotations

import ast
from pathlib import Path


_COMPAT_SOURCE = Path(__file__).with_name("matlab_compat.py")

class _CompatibilityTransformer(ast.NodeTransformer):
    def __init__(self, aliases):
        self.aliases = aliases
        self.needs_pyplot = False

    def _attribute(self, name):
        return ast.Attribute(
            value=ast.Name(id=self.aliases["plt"], ctx=ast.Load()),
            attr=name,
            ctx=ast.Load(),
        )

    @staticmethod
    def _call(function, args):
        return ast.Call(func=function, args=args, keywords=[])

    def visit_Call(self, node):
        self.generic_visit(node)
        function = node.func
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
                                value=ast.Name(id=self.aliases["np"], ctx=ast.Load()),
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

        if name == "subplot":
            self.needs_pyplot = True
            return ast.copy_location(self._call(self._attribute(name), args), node)

        if name in {"title", "xlabel", "ylabel"} and len(args) == 1:
            self.needs_pyplot = True
            converted = ast.Call(
                func=ast.Attribute(
                    value=ast.Name(id="_mt", ctx=ast.Load()),
                    attr="string",
                    ctx=ast.Load(),
                ),
                args=args,
                keywords=[],
            )
            return ast.copy_location(self._call(self._attribute(name), [converted]), node)

        if name == "grid" and len(args) <= 1:
            if not args:
                enabled = ast.Constant(value=True)
            elif isinstance(args[0], ast.Constant):
                state = str(args[0].value).lower()
                if state in {"on", "true", "1"}:
                    enabled = ast.Constant(value=True)
                elif state in {"off", "false", "0"}:
                    enabled = ast.Constant(value=False)
                else:
                    raise ValueError(f"Unsupported MATLAB grid state: {args[0].value!r}.")
            else:
                state = ast.Call(
                    func=ast.Attribute(
                        value=ast.Call(
                            func=ast.Attribute(
                                value=ast.Name(id="_mt", ctx=ast.Load()),
                                attr="string",
                                ctx=ast.Load(),
                            ),
                            args=[args[0]],
                            keywords=[],
                        ),
                        attr="lower",
                        ctx=ast.Load(),
                    ),
                    args=[],
                    keywords=[],
                )
                enabled = ast.Compare(
                    left=state,
                    ops=[ast.NotIn()],
                    comparators=[ast.Set(elts=[ast.Constant(value="off"), ast.Constant(value="false"), ast.Constant(value="0")])],
                )
            self.needs_pyplot = True
            return ast.copy_location(self._call(self._attribute("grid"), [enabled]), node)

        if name == "xlim" and len(args) == 1:
            self.needs_pyplot = True
            values = ast.Call(
                func=ast.Attribute(
                    value=ast.Call(
                        func=ast.Attribute(
                            value=ast.Name(id=self.aliases["np"], ctx=ast.Load()),
                            attr="asarray",
                            ctx=ast.Load(),
                        ),
                        args=args,
                        keywords=[],
                    ),
                    attr="ravel",
                    ctx=ast.Load(),
                ),
                args=[],
                keywords=[],
            )
            return ast.copy_location(
                self._call(self._attribute("xlim"), [ast.Starred(value=values, ctx=ast.Load())]),
                node,
            )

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

    def visit_Import(self, node):
        for alias in node.names:
            if alias.asname:
                alias.asname = self.names.get(alias.asname, alias.asname)
        return node

    def visit_ImportFrom(self, node):
        for alias in node.names:
            if alias.asname:
                alias.asname = self.names.get(alias.asname, alias.asname)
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


def make_standalone(
    source: str,
    *,
    compat_source: str | None = None,
    dependency_aliases: dict[str, str] | None = None,
) -> str:
    """Rewrite native wrappers and include only required standalone dependencies."""
    tree = ast.parse(source)
    source_names = {
        node.id for node in ast.walk(tree) if isinstance(node, ast.Name)
    }
    aliases = dict(dependency_aliases or {})
    for dependency, base in (("np", "_pt_numpy"), ("signal", "_pt_signal"), ("plt", "_pt_pyplot")):
        if dependency not in aliases:
            alias = base
            while alias in source_names:
                alias += "_"
            aliases[dependency] = alias
            source_names.add(alias)
    transformer = _CompatibilityTransformer(aliases)
    tree = transformer.visit(tree)
    ast.fix_missing_locations(tree)

    compatibility_source = (
        _COMPAT_SOURCE.read_text(encoding="utf-8")
        if compat_source is None else compat_source
    )
    helper_nodes = _collect_helpers(tree, compatibility_source)

    # Allocate helper names outside every identifier already used by the script.
    helper_names = set()
    for node in helper_nodes:
        helper_names.update(_target_names(node))
    helper_prefix = "_pt_compat_"
    while any(helper_prefix + name in source_names for name in helper_names):
        helper_prefix += "_"
    renamed = {name: f"{helper_prefix}{name}" for name in helper_names}
    if renamed:
        tree = _ResolveCompatibilityCalls(renamed).visit(tree)
    helper_renames = {**renamed, **aliases}
    if helper_renames:
        helper_nodes = [
            _RenameCompatibilityNames(helper_renames).visit(node)
            for node in helper_nodes
        ]
    ast.fix_missing_locations(tree)
    for node in helper_nodes:
        ast.fix_missing_locations(node)

    body = ast.unparse(tree)
    body_loaded_names = {
        node.id for node in ast.walk(tree)
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)
    }
    helper_loaded_names = set()
    for node in helper_nodes:
        helper_loaded_names.update(
            item.id for item in ast.walk(node)
            if isinstance(item, ast.Name) and isinstance(item.ctx, ast.Load)
        )
    sections = []
    if aliases["np"] in body_loaded_names or aliases["np"] in helper_loaded_names:
        sections.append(f"import numpy as {aliases['np']}")
    if aliases["signal"] in body_loaded_names or aliases["signal"] in helper_loaded_names:
        sections.append(f"from scipy import signal as {aliases['signal']}")
    if transformer.needs_pyplot or aliases["plt"] in body_loaded_names:
        sections.append(f"import matplotlib.pyplot as {aliases['plt']}")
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
