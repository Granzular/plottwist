import ast

from django.test import SimpleTestCase

from .execution import _check_source
from .transpiler.engine import translate_matlab_native
from .workflow import run_matlab


class NativeTranspilerIntegrationTests(SimpleTestCase):
    def test_native_translation_uses_the_shared_execution_pipeline(self):
        result = run_matlab("x = 1;", engine="native")

        self.assertTrue(result["success"], result["error"])
        self.assertEqual(result["stage"], "complete")
        self.assertNotIn("core.transpiler", result["python_code"])
        self.assertNotIn("_mt.", result["python_code"])
        self.assertIn("import numpy as np", result["python_code"])
        self.assertEqual(result["figures"], [])

    def test_indexing_and_colon_adaptations_are_not_user_warnings(self):
        result = translate_matlab_native("x = [10 20 30 40]; y = x(1:3);")

        self.assertTrue(result["success"], result["error"])
        self.assertEqual(result["warnings"], [])

    def test_native_engine_fails_closed_on_unsupported_construct(self):
        result = translate_matlab_native("while true\n    x = 1;\nend")

        self.assertFalse(result["success"])
        self.assertEqual(result["python_code"], "")
        self.assertIn("not supported", result["error"].lower())

    def test_only_the_native_compatibility_package_is_allowed(self):
        allowed_source = ast.parse(
            "from core.transpiler import matlab_compat as _mt\n"
            "x = _mt.length([1, 2])\n"
        )
        blocked_source = ast.parse("from core.accounts import User\n")

        self.assertIsNone(_check_source(allowed_source))
        self.assertIn("not allowed", _check_source(blocked_source))

    def test_unknown_engine_is_rejected(self):
        result = run_matlab("x = 1;", engine="other")

        self.assertFalse(result["success"])
        self.assertEqual(result["error_code"], "invalid_request")
