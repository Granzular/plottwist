import ast
import json
from unittest.mock import patch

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


    def test_unexpected_native_translation_errors_reach_workflow_logger(self):
        with patch(
            "core.transpiler.engine.translate_script",
            side_effect=RuntimeError("internal native translation failure"),
        ):
            with self.assertLogs("core.workflow", level="ERROR") as captured:
                result = run_matlab("x = 1;", engine="native")

        self.assertFalse(result["success"])
        self.assertEqual(result["error_code"], "translation_failed")
        self.assertEqual(result["error"], "Translation is unavailable. Try again later.")

        event = json.loads(captured.output[0].split(":", 2)[-1].strip())
        self.assertEqual(event["event"], "workflow.service_error")
        self.assertEqual(event["stage"], "translation")
        self.assertEqual(event["exception_class"], "RuntimeError")
        self.assertTrue(event["stack"])
        self.assertNotIn("internal native translation failure", captured.output[0])

    def test_native_engine_fails_closed_on_unsupported_construct(self):
        result = translate_matlab_native("while true\n    x = 1;\nend")

        self.assertFalse(result["success"])
        self.assertEqual(result["python_code"], "")
        self.assertIn("not supported", result["error"].lower())

    def test_plottwist_imports_are_not_allowed_in_generated_python(self):
        compatibility_source = ast.parse(
            "from core.transpiler import matlab_compat as _mt\n"
            "x = _mt.length([1, 2])\n"
        )
        application_source = ast.parse("from core.accounts import User\n")
        self.assertIn("not allowed", _check_source(compatibility_source))
        self.assertIn("not allowed", _check_source(application_source))

    def test_plotting_calls_are_lowered_to_matplotlib(self):
        result = run_matlab(
            "t = 0:0.1:1; x = sin(2*pi*t); plot(t, x); "
            "xlabel('Time (s)'); ylabel('Amplitude'); grid('on');",
            engine="native",
        )

        self.assertTrue(result["success"], result["error"])
        code = result["python_code"]
        self.assertIn("import matplotlib.pyplot as plt", code)
        self.assertIn("plt.plot(", code)
        self.assertIn("plt.xlabel('Time (s)')", code)
        self.assertIn("plt.ylabel('Amplitude')", code)
        self.assertIn("plt.grid(", code)
        self.assertNotIn("_mt.", code)
        self.assertNotIn("core.transpiler", code)
        self.assertNotIn("_pt_compat_plot", code)
        self.assertEqual(len(result["figures"]), 1)

    def test_dsp_calls_generate_native_numpy_and_scipy(self):
        result = run_matlab("x = [1 2 3]; y = fft(x);", engine="native")

        self.assertTrue(result["success"], result["error"])
        code = result["python_code"]
        self.assertIn("np.fft.fft(", code)
        self.assertIn("np.fft.fft(x, axis=1)", code)
        self.assertNotIn("axis=next(", code)
        self.assertNotIn("_pt_compat_", code)
        self.assertNotIn("_mt.", code)
        self.assertNotIn("core.transpiler", code)

    def test_rng_and_randn_generate_native_numpy_calls(self):
        result = run_matlab("rng(42); x = randn(2, 2);", engine="native")

        self.assertTrue(result["success"], result["error"])
        code = result["python_code"]
        self.assertIn("np.random.seed(42)", code)
        self.assertIn("np.random.standard_normal((int(2), int(2)))", code)
        self.assertNotIn("_pt_compat_", code)
        self.assertNotIn("_mt.", code)

    def test_fprintf_native_lowering_runs(self):
        result = run_matlab("fprintf('Value: %d', 7);", engine="native")

        self.assertTrue(result["success"], result["error"])
        self.assertIn("Value: 7", result["stdout"])
        self.assertNotIn("core.transpiler", result["python_code"])

    def test_unknown_engine_is_rejected(self):
        result = run_matlab("x = 1;", engine="other")

        self.assertFalse(result["success"])
        self.assertEqual(result["error_code"], "invalid_request")
