"""Regression tests for structural Python execution policy checks."""
import ast

from django.test import SimpleTestCase

from .execution import _check_source, execute_python


class ExecutionPolicyStructureTests(SimpleTestCase):
    def check_allowed(self, source):
        self.assertIsNone(_check_source(ast.parse(source)), source)

    def check_rejected(self, source):
        self.assertIn("not allowed", _check_source(ast.parse(source)) or "", source)

    def test_restricted_words_are_valid_identifiers_and_text(self):
        for source in (
            'compile = "translation mode"',
            'message = "compile eval exec open"',
            "# compile eval exec open\\nvalue = 1",
            "def compile(source):\\n    return source.upper()",
            "def eval(value):\\n    return value",
            "def call(eval):\\n    return eval(1)",
        ):
            with self.subTest(source=source):
                self.check_allowed(source)

    def test_compile_builtin_is_allowed(self):
        result = execute_python(
            'code = compile("answer = 42", "<generated>", "exec")\\n'
            'print(type(code).__name__)',
        )
        self.assertTrue(result["success"], result["error"])
        self.assertEqual(result["stdout"].strip(), "code")

    def test_actual_dynamic_execution_builtins_remain_restricted(self):
        for source in ("eval(1)", "exec(1)", "f = eval\\nf(1)"):
            with self.subTest(source=source):
                self.check_rejected(source)

    def test_user_defined_names_can_shadow_restricted_builtins(self):
        self.check_allowed('def eval(value):\\n    return value\\nresult = eval("ok")')
        self.check_allowed('open = lambda value: value\\nresult = open("ok")')

    def test_module_capabilities_are_checked_by_qualified_path(self):
        self.check_rejected('import numpy as np\\nnp.load("data.npy")')
        self.check_rejected('import matplotlib.pyplot as plt\\nplt.savefig("chart.png")')
        self.check_rejected('import matplotlib as mpl\\nmpl.use("TkAgg")')

    def test_same_attribute_names_on_unrelated_objects_are_allowed(self):
        self.check_allowed("class Store:\\n    def load(self):\\n        return 1\\nStore().load()")
        self.check_allowed('class Plot:\\n    def savefig(self, name):\\n        return name\\nPlot().savefig("chart")')
        self.check_allowed('class Other:\\n    def compile(self, source):\\n        return source\\nOther().compile("x")')

    def test_private_runtime_introspection_remains_restricted(self):
        self.check_rejected("(1).__class__")
        self.check_rejected("value.__dict__")
