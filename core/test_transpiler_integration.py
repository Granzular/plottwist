import ast
from pathlib import Path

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
        self.assertNotIn("import numpy", result["python_code"])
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
            "from core.transpiler import matlab_compat as _mt\n"
            "x = _mt.length([1, 2])\n"
        )
        application_source = ast.parse("from core.accounts import User\n")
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
        self.assertIn("import matplotlib.pyplot as _pt_pyplot", code)
        self.assertIn("_pt_pyplot.plot(", code)
        self.assertIn("_pt_pyplot.xlabel(_pt_compat_string('Time (s)'))", code)
        self.assertIn("_pt_pyplot.ylabel(_pt_compat_string('Amplitude'))", code)
        self.assertIn("_pt_pyplot.grid(True)", code)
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
        self.assertIn("_pt_compat__rng = _pt_numpy.random.RandomState()", code)
        self.assertIn("def _pt_compat_rng(", code)
        self.assertIn("def _pt_compat_randn(", code)
        self.assertNotIn("_mt.", code)

    def test_fprintf_helper_runs_with_its_standard_library_dependency(self):
        result = run_matlab("fprintf('Value: %d', 7);", engine="native")

        self.assertTrue(result["success"], result["error"])
        self.assertIn("Value: 7", result["stdout"])
        self.assertNotIn("core.transpiler", result["python_code"])


    def test_bare_figure_and_one_argument_plot_execute(self):
        result = run_matlab(
            "figure; plot([1 2 3]); stem([3 2 1]);",
            engine="native",
        )
        self.assertTrue(result["success"], result["error"])
        self.assertEqual(len(result["figures"]), 1)
        self.assertNotIn("_mt.", result["python_code"])

    def test_generated_names_do_not_collide_with_matlab_variables(self):
        result = run_matlab(
            "np = 5; signal = [1 0 0]; plt = 2; "
            "_pt_compat_fft = 7; y = sin(1); z = fft(signal); "
            "b = butter(2, 0.2);\nfigure;",
            engine="native",
        )
        self.assertTrue(result["success"], result["error"])
        self.assertIn("import numpy as _pt_numpy", result["python_code"])
        self.assertIn("from scipy import signal as _pt_signal", result["python_code"])
        self.assertIn("import matplotlib.pyplot as _pt_pyplot", result["python_code"])
        self.assertNotIn("import numpy as np", result["python_code"])
        self.assertNotIn("from scipy import signal\n", result["python_code"])
        self.assertIn("def _pt_compat_fft", result["python_code"])

    def test_clear_command_removes_named_variables(self):
        result = run_matlab(
            "x = 1; clear x; y = 2;",
            engine="native",
        )
        self.assertTrue(result["success"], result["error"])
        self.assertNotIn("globals()", result["python_code"])
        self.assertIn("del x", result["python_code"])

    def test_function_files_have_explicit_unsupported_diagnostic(self):
        result = translate_matlab_native(
            "function y = f(x)\ny = x + 1;\nend"
        )
        self.assertFalse(result["success"])
        self.assertIn("function files are not supported", result["error"].lower())




    def test_full_benchmark4_executes_through_workspace_pipeline(self):
        source = (
            Path(__file__).resolve().parents[1] / "docs" / "benchmark4.m"
        ).read_text(encoding="utf-8")
        result = run_matlab(source, engine="native")
        self.assertTrue(result["success"], result["error"])
        self.assertEqual(len(result["figures"]), 5)
        self.assertNotIn("_mt.", result["python_code"])
        self.assertNotIn("core.transpiler", result["python_code"])

    def test_character_arrays_are_normalized_for_text_arguments(self):
        result = run_matlab(
            "label = 'Amplitude'; mode = 'high'; generator = 'twister'; "
            "fmt = 'value=%d'; state = 'off'; close_mode = 'all'; "
            "x = [1 2 3]; y = [3 2 1]; "
            "plot(x, y, 'Color', 'r'); title(label); grid(state); "
            "rng(42, generator); b = butter(2, 0.2, mode); "
            "fprintf(fmt, 7); close(close_mode); figure('Name', label);",
            engine="native",
        )
        self.assertTrue(result["success"], result["error"])
        self.assertIn("_pt_compat_string", result["python_code"])

    def test_array_valued_if_conditions_are_rejected(self):
        result = translate_matlab_native(
            "x = [1 1]; if x; y = 1; end"
        )
        self.assertFalse(result["success"])
        self.assertIn("scalar logical", result["error"].lower())

    def test_clear_all_is_lowered_without_compatibility_helpers(self):
        result = run_matlab(
            "x = 1; y = 2; clear all; z = 3;",
            engine="native",
        )
        self.assertTrue(result["success"], result["error"])
        self.assertNotIn("_pt_compat_clear", result["python_code"])
        self.assertNotIn("globals()", result["python_code"])

    def test_unknown_engine_is_rejected(self):
        result = run_matlab("x = 1;", engine="other")

        self.assertFalse(result["success"])
        self.assertEqual(result["error_code"], "invalid_request")
