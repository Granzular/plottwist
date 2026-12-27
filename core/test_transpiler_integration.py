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
        result = run_matlab("x = [10 20 30 40]; y = x(1:3);", engine="native")

        self.assertTrue(result["success"], result["error"])
        self.assertEqual(result["stage"], "complete")
        self.assertEqual(result["warnings"], [])
        self.assertNotIn("_mt.", result["python_code"])

    def test_native_engine_fails_closed_on_unsupported_construct(self):
        result = translate_matlab_native("while true\n    x = 1;\nend")

        self.assertFalse(result["success"])
        self.assertEqual(result["python_code"], "")
        self.assertIn("not supported", result["error"].lower())

    def test_plottwist_imports_are_not_allowed_in_generated_python(self):
        compatibility_source = ast.parse(
            "from core.transpiler import matlab_compat as _mt\\n"
            "x = _mt.length([1, 2])\\n"
        )
        application_source = ast.parse("from core.accounts import User\\n")
        self.assertIn("not allowed", _check_source(compatibility_source))
        self.assertIn("not allowed", _check_source(application_source))

    def test_plotting_wrappers_are_rewritten_to_matplotlib(self):
        result = run_matlab(
            "t = 0:0.1:1; x = sin(2*pi*t); plot(t, x); "
            "xlabel('Time (s)'); ylabel('Amplitude'); grid('on');",
            engine="native",
        )

        self.assertTrue(result["success"], result["error"])
        code = result["python_code"]
        self.assertIn("import matplotlib.pyplot as plt", code)
        self.assertIn("plt.plot(", code)
        self.assertIn("plt.xlabel(str('Time (s)'))", code)
        self.assertIn("plt.ylabel(str('Amplitude'))", code)
        self.assertIn("plt.grid(True)", code)
        self.assertNotIn("_mt.", code)
        self.assertNotIn("core.transpiler", code)
        self.assertNotIn("_pt_compat_plot", code)
        self.assertEqual(len(result["figures"]), 1)

    def test_compatibility_dependency_closure_is_included_and_executes(self):
        result = run_matlab("x = [1 2 3]; y = fft(x);", engine="native")

        self.assertTrue(result["success"], result["error"])
        code = result["python_code"]
        self.assertIn("def _pt_compat_fft(", code)
        self.assertIn("def _pt_compat__first_nonsingleton_axis(", code)
        self.assertNotIn("_mt.", code)
        self.assertNotIn("core.transpiler", code)

    def test_module_state_dependencies_are_included(self):
        result = run_matlab("rng(42); x = randn(2, 2);", engine="native")

        self.assertTrue(result["success"], result["error"])
        code = result["python_code"]
        self.assertIn("_pt_compat__rng = np.random.RandomState()", code)
        self.assertIn("def _pt_compat_rng(", code)
        self.assertIn("def _pt_compat_randn(", code)
        self.assertNotIn("_mt.", code)

    def test_fprintf_helper_runs_with_its_standard_library_dependency(self):
        result = run_matlab("fprintf('Value: %d', 7);", engine="native")

        self.assertTrue(result["success"], result["error"])
        self.assertIn("Value: 7", result["stdout"])
        self.assertNotIn("core.transpiler", result["python_code"])

    def test_unknown_engine_is_rejected(self):
        result = run_matlab("x = 1;", engine="other")

        self.assertFalse(result["success"])
        self.assertEqual(result["error_code"], "invalid_request")
