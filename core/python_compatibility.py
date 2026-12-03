"""Check generated Python for verified API incompatibilities using its AST."""

import ast
from collections import Counter


_PYPLOT = 'matplotlib.pyplot'
_AXES = 'matplotlib.axes.Axes'
_FIGURE = 'matplotlib.figure.Figure'
STEM_APIS = (f'{_PYPLOT}.stem', f'{_AXES}.stem')
_UNSUPPORTED_KEYWORDS = {
    # Matplotlib 3.11.2 raises TypeError for this keyword on either entry point.
    api: {'use_line_collection'} for api in STEM_APIS
}
_PLOT_RETURN_TYPES = {
    f'{_PYPLOT}.figure': _FIGURE,
    f'{_PYPLOT}.gcf': _FIGURE,
    _FIGURE: _FIGURE,
    f'{_PYPLOT}.axes': _AXES,
    f'{_PYPLOT}.gca': _AXES,
    f'{_PYPLOT}.subplot': _AXES,
    f'{_PYPLOT}.subplots': (_FIGURE, _AXES),
    f'{_FIGURE}.add_axes': _AXES,
    f'{_FIGURE}.add_subplot': _AXES,
    f'{_FIGURE}.gca': _AXES,
    f'{_FIGURE}.get_axes': _AXES,
    f'{_FIGURE}.subplots': _AXES,
}
_SCOPED_EXPRESSIONS = (ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)


def find_compatibility_issues(tree):
    issues = []
    for api, call in find_resolved_calls(tree, _UNSUPPORTED_KEYWORDS):
        keywords = [(keyword.arg, keyword.lineno) for keyword in call.keywords]
        for keyword in call.keywords:
            if keyword.arg is None and isinstance(keyword.value, ast.Dict):
                keywords.extend(
                    (key.value, key.lineno) for key in keyword.value.keys
                    if isinstance(key, ast.Constant) and isinstance(key.value, str)
                )
        issues.extend(
            {'api': api, 'argument': argument, 'line': line}
            for argument, line in keywords if argument in _UNSUPPORTED_KEYWORDS[api]
        )
    return sorted(issues, key=lambda issue: issue['line'])


def find_resolved_calls(tree, apis, *, for_rewrite=False):
    """Find calls with keywords through imports and recognized plotting receivers."""
    visitor = _CallVisitor(apis, for_rewrite=for_rewrite)
    visitor.visit(tree)
    return visitor.calls


def _bound_names(statements):
    """Find names bound by these statements in the current lexical scope."""
    pending = list(statements)
    while pending:
        node = pending.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            yield node.name
            continue
        if isinstance(node, _SCOPED_EXPRESSIONS):
            continue
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            yield node.id
        elif isinstance(node, ast.alias) and node.name != '*':
            yield node.asname or node.name.split('.', 1)[0]
        elif isinstance(node, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar)) and node.name:
            yield node.name
        elif isinstance(node, ast.MatchMapping) and node.rest:
            yield node.rest
        pending.extend(ast.iter_child_nodes(node))


class _CallVisitor(ast.NodeVisitor):
    def __init__(self, apis, *, for_rewrite):
        self.apis = apis
        self.for_rewrite = for_rewrite
        self.bindings = {}
        self.rebound_names = set()
        self.overridden_attributes = set()
        self.calls = []

    def visit_Module(self, node):
        if self.for_rewrite:
            names = Counter(_bound_names(node.body))
            self.rebound_names = {name for name, count in names.items() if count > 1}
        self.generic_visit(node)

    def visit(self, node):
        if isinstance(node, ast.expr):
            # Expressions can be deeper than the recursive NodeVisitor can walk.
            if self.for_rewrite:
                nodes = list(self._rewrite_expressions(node))
                for child in nodes:
                    if isinstance(child, ast.Name) and isinstance(child.ctx, (ast.Store, ast.Del)):
                        self.bindings.pop(child.id, None)
                    elif isinstance(child, ast.Attribute) and isinstance(child.ctx, (ast.Store, ast.Del)):
                        self.overridden_attributes.add(self._resolve(child))
            else:
                nodes = ast.walk(node)
            for child in nodes:
                if isinstance(child, ast.Call) and child.keywords:
                    api = self._resolve(child.func)
                    if api in self.apis:
                        self.calls.append((api, child))
        else:
            super().visit(node)

    @staticmethod
    def _rewrite_expressions(node):
        # Comprehensions and lambdas can shadow aliases. F-strings can include
        # expression text in their displayed value.
        pending = [node]
        while pending:
            child = pending.pop()
            if isinstance(child, _SCOPED_EXPRESSIONS) or isinstance(child, ast.JoinedStr):
                continue
            yield child
            pending.extend(reversed(list(ast.iter_child_nodes(child))))

    def visit_Import(self, node):
        for alias in node.names:
            if alias.asname:
                self.bindings[alias.asname] = alias.name
            else:
                root = alias.name.split('.', 1)[0]
                self.bindings[root] = root

    def visit_ImportFrom(self, node):
        for alias in node.names:
            if alias.name == '*':
                if self.for_rewrite:
                    self.bindings.clear()
            else:
                self.bindings[alias.asname or alias.name] = (
                    f'{node.module}.{alias.name}' if node.level == 0 else None
                )

    def visit_Assign(self, node):
        self.visit(node.value)
        value = self._resolve(node.value)
        for target in node.targets:
            self._bind(target, value)

    def visit_AnnAssign(self, node):
        if node.value is not None:
            self.visit(node.value)
            self._bind(node.target, self._resolve(node.value))

    def visit_FunctionDef(self, node):
        for decorator in node.decorator_list:
            self.visit(decorator)
        self.visit(node.args)
        self.bindings.pop(node.name, None)
        outer = self.bindings
        outer_rebound = self.rebound_names
        self.bindings = outer.copy()
        if self.for_rewrite:
            local = Counter(_bound_names(node.body))
            for name in local.keys() | outer_rebound:
                self.bindings.pop(name, None)
            self.rebound_names = outer_rebound | {name for name, count in local.items() if count > 1}
        for argument in ast.iter_child_nodes(node.args):
            if isinstance(argument, ast.arg):
                self.bindings.pop(argument.arg, None)
        for statement in node.body:
            self.visit(statement)
        self.bindings = outer
        self.rebound_names = outer_rebound

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node):
        outer = self.bindings
        outer_rebound = self.rebound_names
        self.bindings = outer.copy()
        if self.for_rewrite:
            # Methods look up names outside the class namespace.
            self.rebound_names = outer_rebound.union(_bound_names(node.body))
        self.generic_visit(node)
        self.bindings = outer
        self.rebound_names = outer_rebound
        self.bindings.pop(node.name, None)

    def visit_For(self, node):
        self.visit(node.iter)
        self._bind(node.target, _AXES if self._resolve(node.iter) == _AXES else None)
        for statement in (*node.body, *node.orelse):
            self.visit(statement)

    def visit_If(self, node):
        if not self.for_rewrite:
            self.generic_visit(node)
            return
        self.visit(node.test)
        before = self.bindings.copy()
        for statement in node.body:
            self.visit(statement)
        if_bindings = self.bindings
        self.bindings = before
        for statement in node.orelse:
            self.visit(statement)
        self.bindings = {name: value for name, value in self.bindings.items()
                         if if_bindings.get(name) == value}

    def _bind(self, target, value):
        if isinstance(target, ast.Name):
            self.bindings[target.id] = value
        elif isinstance(target, (ast.Tuple, ast.List)):
            if isinstance(value, tuple) and len(value) == len(target.elts):
                values = value
            else:
                values = [value if value == _AXES else None] * len(target.elts)
            for item, member in zip(target.elts, values):
                self._bind(item, member)
        else:
            self.visit(target)

    def _resolve(self, node):
        chain = []
        while isinstance(node, (ast.Attribute, ast.Call, ast.Subscript)):
            chain.append(node)
            node = node.func if isinstance(node, ast.Call) else node.value

        value = self.bindings.get(node.id) if isinstance(node, ast.Name) else None
        for step in reversed(chain):
            if value is None:
                break
            match step:
                case ast.Attribute(attr=attribute):
                    value = f'{value}.{attribute}' if isinstance(value, str) else None
                    if value in self.overridden_attributes:
                        return None
                case ast.Call():
                    value = _PLOT_RETURN_TYPES.get(value)
                case ast.Subscript(slice=ast.Constant(value=index)) if isinstance(value, tuple):
                    value = value[index] if type(index) is int and -len(value) <= index < len(value) else None
                case ast.Subscript():
                    value = _AXES if value in (_AXES, f'{_AXES}.flat', f'{_FIGURE}.axes') else None
        return value
