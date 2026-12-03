import io
import json
import os
from pathlib import Path
from runpy import run_path
import subprocess
import sys
import tempfile
import textwrap
import time
from types import SimpleNamespace
from unittest.mock import ANY, patch
from zipfile import ZipFile

import httpx
from django.test import Client, SimpleTestCase, TestCase, override_settings
from django.urls import resolve, reverse
from groq import (
    APIConnectionError,
    APIResponseValidationError,
    APIStatusError,
    APITimeoutError,
    AuthenticationError,
    BadRequestError,
    Groq,
    InternalServerError,
    NotFoundError,
    PermissionDeniedError,
    RateLimitError,
    UnprocessableEntityError,
)
from groq.types.chat import ChatCompletion
from PIL import Image, ImageDraw
from pypdf import PdfReader
from docx import Document

from .translation import TRANSLATION_INSTRUCTIONS, translate_matlab
from .execution import execute_python, MAX_OUTPUT_BYTES, MAX_SOURCE_BYTES
from .exports import export_figure, export_figures, export_matlab, export_python
from . import artifacts


def _diagnostics(logs):
    return [json.loads(record.getMessage()) for record in logs.records]


class HomepageTests(TestCase):
    def test_homepage_renders_workspace(self):
        url = reverse('core:home')
        self.assertEqual(url, '/workspace/')
        self.assertEqual(resolve(url).view_name, 'core:home')

        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'core/workspace.html')
        self.assertContains(response, 'plottwist')
        self.assertContains(response, 'MATLAB to Python. Code to plots.')
        self.assertContains(response, 'MATLAB source')
        self.assertContains(response, 'Generated Python')
        self.assertContains(response, 'Figures')
        self.assertContains(response, 'Command window')


@override_settings(
    GROQ_API_KEY='test-api-key',
    GROQ_MODEL='test-model',
    GROQ_TIMEOUT_SECONDS='12.5',
    GROQ_MAX_COMPLETION_TOKENS='8192',
    GROQ_RESPONSE_FORMAT='json_schema',
)
class TranslationTests(SimpleTestCase):
    def setUp(self):
        # Patch every test at the SDK boundary, including failure paths.
        groq_patch = patch('core.translation.Groq')
        self.groq = groq_patch.start()
        self.addCleanup(groq_patch.stop)
        self.client = self.groq.return_value.__enter__.return_value
        self.respond(json.dumps({'python_code': 'x = 1\n', 'warnings': []}))

    def respond(self, content, finish_reason='stop', *, usage=None, **message_fields):
        self.client.chat.completions.create.return_value = ChatCompletion(
            id='mock-completion',
            object='chat.completion',
            created=0,
            model='test-model',
            x_groq={'id': 'req_fixture'},
            usage=usage,
            choices=[{
                'index': 0,
                'finish_reason': finish_reason,
                'message': {'role': 'assistant', 'content': content, **message_fields},
            }],
        )

    def translate_once(self, source='x = 1;'):
        create = self.client.chat.completions.create
        create.reset_mock()
        result = translate_matlab(source)
        create.assert_called_once()
        return result

    def assert_failed(self, result):
        self.assertEqual(set(result), {'success', 'python_code', 'warnings', 'error'})
        self.assertIs(result['success'], False)
        self.assertEqual(result['python_code'], '')
        self.assertIsInstance(result['warnings'], list)
        self.assertIsInstance(result['error'], str)
        self.assertTrue(result['error'].strip())

    def test_success_and_configurable_request(self):
        source = 'x = 1;\nplot(x);'
        code = 'import matplotlib.pyplot as plt\nx = 1\nplt.plot([x])\n'
        warning = 'A translation warning with private user details.'
        self.respond(
            json.dumps({'python_code': code, 'warnings': [warning]}),
            usage={
                'prompt_tokens': 100, 'completion_tokens': 40, 'total_tokens': 140,
                'completion_tokens_details': {'reasoning_tokens': 20},
                'prompt_tokens_details': {'cached_tokens': 10},
            },
        )

        with self.assertLogs('core.translation', level='INFO') as logs:
            result = self.translate_once(source)

        self.assertEqual(result, {
            'success': True, 'python_code': code, 'warnings': [warning], 'error': None,
        })
        self.groq.assert_called_once_with(
            api_key='test-api-key', timeout=12.5, max_retries=0,
        )
        request = self.client.chat.completions.create.call_args.kwargs
        self.assertEqual(request['model'], 'test-model')
        self.assertEqual(request['messages'], [
            {'role': 'system', 'content': TRANSLATION_INSTRUCTIONS},
            {'role': 'user', 'content': source},
        ])
        self.assertEqual(request['temperature'], 0)
        self.assertEqual(request['max_completion_tokens'], 8192)
        self.assertNotIn('max_tokens', request)
        self.assertEqual(request['response_format']['type'], 'json_schema')
        schema = request['response_format']['json_schema']
        self.assertIs(schema['strict'], True)
        self.assertEqual(set(schema['schema']['required']), {'python_code', 'warnings'})
        self.assertIs(schema['schema']['additionalProperties'], False)

        events = _diagnostics(logs)
        self.assertEqual([entry['event'] for entry in events], [
            'translation.started', 'translation.request_prepared', 'translation.provider_request_started',
            'translation.provider_request_completed', 'translation.completed',
        ])
        started, prepared, _, provider, completed = events
        self.assertRegex(started['correlation_id'], r'^[a-f0-9]{32}$')
        self.assertEqual({entry['correlation_id'] for entry in events}, {started['correlation_id']})
        self.assertEqual(started['source_chars'], len(source))
        self.assertEqual(prepared['model'], 'test-model')
        self.assertEqual(prepared['response_format'], 'json_schema')
        self.assertIs(prepared['strict_json_schema'], True)
        self.assertEqual(prepared['temperature'], 0)
        self.assertEqual(prepared['timeout_seconds'], 12.5)
        self.assertEqual(prepared['max_retries'], 0)
        self.assertEqual(prepared['max_completion_tokens'], 8192)
        self.assertEqual(provider['provider_request_id'], 'req_fixture')
        self.assertEqual(provider['finish_reason'], 'stop')
        self.assertEqual(provider['usage'], {
            'prompt_tokens': 100, 'completion_tokens': 40, 'total_tokens': 140,
            'reasoning_tokens': 20, 'cached_prompt_tokens': 10,
        })
        self.assertIs(completed['success'], True)
        self.assertEqual(completed['python_chars'], len(code))
        self.assertEqual(completed['warning_count'], 1)
        self.assertGreaterEqual(completed['elapsed_ms'], provider['provider_elapsed_ms'])
        self.assertIsNone(completed['failure_stage'])
        self.assertIsNone(completed['failure_category'])
        for private in ('test-api-key', 'plot(x);', 'import matplotlib.pyplot', warning):
            self.assertNotIn(private, '\n'.join(logs.output))

    def test_prompt_targets_locked_runtime_versions(self):
        for target in ('Python 3.13', 'NumPy 2.5.5', 'SciPy 1.18.1', 'Matplotlib 3.11.2'):
            with self.subTest(target=target):
                self.assertIn(target, TRANSLATION_INSTRUCTIONS)
        prompt = ' '.join(TRANSLATION_INSTRUCTIONS.split())
        self.assertIn('documented APIs and signatures for these exact versions', prompt)
        self.assertIn('obsolete arguments or APIs removed from the target versions', prompt)

    def test_prompt_covers_benchmark_four_plot_requirements(self):
        prompt = ' '.join(TRANSLATION_INSTRUCTIONS.split())
        for instruction in (
            'Never pass the removed use_line_collection argument',
            'Plot zeros as circles (o) and poles as crosses (x)',
            'Draw the unit circle and both the real and imaginary axes',
            'equal aspect ratio',
            'with a legend or equivalent labels',
            'discrete-time unit impulse with value 1 at sample zero',
            'signal.lfilter(b, a, impulse) from zero initial state',
            'requested response length and sample order',
            'five distinct Python figures in the same order',
        ):
            with self.subTest(instruction=instruction):
                self.assertIn(instruction, prompt)

    def test_prompt_requires_per_figure_layout(self):
        prompt = ' '.join(TRANSLATION_INSTRUCTIONS.split())
        for instruction in (
            'the number and arrangement of subplots',
            'For each figure, apply layout after constructing its subplots',
            'before the figure is rendered or saved',
            'Use fig.tight_layout() by default',
            'plt.tight_layout() when the intended figure is current',
            'vertical and horizontal spacing between subplots',
            'subplot titles, axis labels, tick labels, and legends readable and free of overlap',
            'Keep the intended figure dimensions unless resizing is needed for readability',
            'Use fig.subplots_adjust() only when additional manual spacing is needed',
            'If constrained_layout=True is needed, use it as the only layout engine',
        ):
            with self.subTest(instruction=instruction):
                self.assertIn(instruction, prompt)

    def test_prompt_retains_matlab_semantics_and_names_dsp_equivalents(self):
        prompt = ' '.join(TRANSLATION_INSTRUCTIONS.split())
        for instruction in (
            '1-based indexing to 0-based indexing', 'column-major linear indexing',
            'interpret end', 'colon expressions with their inclusive endpoint',
            'Distinguish matrix operations', 'from element-wise operations',
            "conjugate transpose (') from nonconjugate transpose (.')",
            'complex-valued calculations', 'sample rate, sample count, time axes, signal generation',
            'signal.freqz', 'signal.lfilter(b, a, x)', 'np.convolve', 'signal.butter',
            'signal.bilinear', 'np.fft.fft and np.fft.fftshift',
            'FFT length, normalization, and transform axis', 'keep frequency bins aligned',
        ):
            with self.subTest(instruction=instruction):
                self.assertIn(instruction, prompt)

    @override_settings(GROQ_RESPONSE_FORMAT='json_object')
    def test_json_object_mode_keeps_the_same_validated_contract(self):
        self.assertTrue(self.translate_once()['success'])
        request = self.client.chat.completions.create.call_args.kwargs
        self.assertEqual(request['response_format'], {'type': 'json_object'})
        self.respond('{"python_code": "x = 1"}')
        result = self.translate_once()
        self.assert_failed(result)
        self.assertIn('expected format', result['error'])
        self.respond(json.dumps({'python_code': '', 'warnings': ['Unsupported operation.']}))
        result = self.translate_once()
        self.assert_failed(result)
        self.assertIn('Unsupported operation.', result['error'])

    def test_rejects_malformed_json_and_surrounding_prose(self):
        private = 'generated_response_marker'
        for content in (
            '', '{', '{"python_code": "x = 1", "warnings": [],}',
            '```json\n{"python_code": "x = 1", "warnings": []}\n```',
            'Here is the translation: {"python_code": "x = 1", "warnings": []}',
            f'{{"python_code": "{private}"',
        ):
            with self.subTest(content=content):
                self.respond(content)
                with self.assertLogs('core.translation', level='WARNING') as logs:
                    result = self.translate_once()
                self.assert_failed(result)
                self.assertIn('invalid JSON', result['error'])
                failure, = _diagnostics(logs)
                self.assertEqual(failure['event'], 'translation.invalid_json')
                self.assertEqual(failure['stage'], 'response_parsing')
                self.assertEqual(failure['response_chars'], len(content))
                self.assertTrue(failure['json_error'])
                self.assertGreaterEqual(failure['json_error_position'], 0)
                self.assertGreaterEqual(failure['json_error_line'], 1)
                self.assertGreaterEqual(failure['json_error_column'], 1)
                self.assertNotIn(private, logs.output[0])

    def test_rejects_missing_and_unexpected_response_fields(self):
        untrusted_name = 'untrusted_field_name_fixture'
        for payload, category, details in (
            (None, 'non_object_json', {'expected_type': 'dict', 'actual_type': 'NoneType'}),
            ([], 'non_object_json', {'expected_type': 'dict', 'actual_type': 'list'}),
            ('x = 1', 'non_object_json', {'expected_type': 'dict', 'actual_type': 'str'}),
            ({untrusted_name: 1}, 'missing_fields', {'missing_fields': ['python_code', 'warnings']}),
            ({'python_code': 'x = 1'}, 'missing_fields', {'missing_fields': ['warnings']}),
            ({'warnings': []}, 'missing_fields', {'missing_fields': ['python_code']}),
            ({'python_code': 'x = 1', 'warnings': [], untrusted_name: 'unexpected'},
             'unexpected_fields', {'unexpected_field_count': 1}),
        ):
            with self.subTest(payload=payload):
                self.respond(json.dumps(payload))
                with self.assertLogs('core.translation', level='WARNING') as logs:
                    result = self.translate_once()
                self.assert_failed(result)
                self.assertIn('expected format', result['error'])
                failure, = _diagnostics(logs)
                self.assertEqual(failure['event'], f'translation.{category}')
                self.assertEqual(failure['stage'], 'response_validation')
                self.assertEqual(failure['schema_issues'][0], {'category': category, **details})
                self.assertNotIn(untrusted_name, logs.output[0])

    def test_rejects_invalid_response_field_values(self):
        for payload, category, field, expected_type, actual_type in (
            ({'python_code': None, 'warnings': []}, 'invalid_field_type', 'python_code', 'str', 'NoneType'),
            ({'python_code': 123, 'warnings': []}, 'invalid_field_type', 'python_code', 'str', 'int'),
            ({'python_code': 'x = 1', 'warnings': None}, 'invalid_field_type', 'warnings', 'list', 'NoneType'),
            ({'python_code': 'x = 1', 'warnings': 'warning'}, 'invalid_field_type', 'warnings', 'list', 'str'),
            ({'python_code': 'x = 1', 'warnings': [123]}, 'invalid_warnings', 'warnings', 'str', 'int'),
            ({'python_code': 'x = 1', 'warnings': ['']}, 'invalid_warnings', 'warnings', 'nonempty str', 'str'),
            ({'python_code': 'x = 1', 'warnings': ['   ']}, 'invalid_warnings', 'warnings', 'nonempty str', 'str'),
        ):
            with self.subTest(payload=payload):
                self.respond(json.dumps(payload))
                with self.assertLogs('core.translation', level='WARNING') as logs:
                    result = self.translate_once()
                self.assert_failed(result)
                self.assertIn('invalid code or warnings', result['error'])
                failure, = _diagnostics(logs)
                self.assertEqual(failure['event'], f'translation.{category}')
                details = failure['schema_issues'][0]
                self.assertEqual(details['field'], field)
                self.assertEqual(details['expected_type'], expected_type)
                self.assertEqual(details['actual_type'], actual_type)
                if category == 'invalid_warnings':
                    self.assertEqual(details['item_index'], 0)

    def test_rejects_invalid_generated_python(self):
        for code, phase in (
            ('def broken(', 'parse'), ('return 1', 'compile'), ('break', 'compile'),
            ('await work()', 'compile'), ('    x = 1', 'parse'), ('```python\nx = 1\n```', 'parse'),
            ('\x00', 'parse'),
        ):
            with self.subTest(code=code):
                self.respond(json.dumps({'python_code': code, 'warnings': []}))
                with (
                    patch('core.translation.PythonPostProcessor.process') as process,
                    self.assertLogs('core.translation', level='WARNING') as logs,
                ):
                    result = self.translate_once()
                process.assert_not_called()
                self.assert_failed(result)
                self.assertIn('generated Python code is invalid', result['error'])
                failure, = _diagnostics(logs)
                self.assertEqual(failure['event'], 'translation.python_syntax_error')
                self.assertEqual(failure['stage'], 'python_validation')
                self.assertEqual(failure['syntax_phase'], phase)

    def test_syntax_error_includes_line_number_without_source(self):
        self.respond(json.dumps({'python_code': 'x = 1\nprivate_fixture = (', 'warnings': []}))
        with self.assertLogs('core.translation', level='WARNING') as logs:
            result = self.translate_once()
        self.assert_failed(result)
        self.assertIn('at line 2', result['error'])
        failure, = _diagnostics(logs)
        self.assertEqual(failure['syntax_line'], 2)
        self.assertIsInstance(failure['syntax_column'], int)
        self.assertNotIn('private_fixture', json.dumps(result) + str(logs.output))

    def test_returns_corrected_python_in_the_translation_contract(self):
        code = 'import matplotlib.pyplot as plt\nplt.stem([1], use_line_collection=True, label="samples")\n'
        processed = 'import matplotlib.pyplot as plt\nplt.stem([1], label="samples")\n'
        warnings = ['Approximate the filter response length.']
        self.respond(json.dumps({'python_code': code, 'warnings': warnings}))

        with self.assertLogs('core.translation', level='INFO') as logs:
            result = self.translate_once()

        self.assertEqual(result, {'success': True, 'python_code': processed, 'warnings': warnings, 'error': None})
        events = {entry['event']: entry for entry in _diagnostics(logs)}
        self.assertEqual(events['translation.python_post_processed']['original_python_chars'], len(code))
        self.assertEqual(events['translation.completed']['python_chars'], len(processed))
        self.assertNotIn('label="samples"', str(logs.output))

    def test_revalidates_processed_python_syntax(self):
        warnings = ['Approximate the filter response length.']
        self.respond(json.dumps({'python_code': 'x = 1\n', 'warnings': warnings}))
        for corrupted, phase in (('def invalid(', 'parse'), ('return 1', 'compile')):
            with self.subTest(phase=phase):
                with (
                    patch('core.translation.PythonPostProcessor.process', return_value=corrupted),
                    self.assertLogs('core.translation', level='WARNING') as logs,
                ):
                    result = self.translate_once()

                self.assert_failed(result)
                self.assertEqual(result['warnings'], warnings)
                failure, = _diagnostics(logs)
                self.assertEqual(failure['event'], 'translation.python_syntax_error')
                self.assertEqual(failure['stage'], 'python_post_validation')
                self.assertEqual(failure['syntax_phase'], phase)

    def test_post_processing_failure_keeps_diagnostics_private(self):
        warnings = ['Approximate the filter response length.']
        self.respond(json.dumps({'python_code': 'private_fixture = 1\n', 'warnings': warnings}))
        with (
            patch('core.translation.PythonPostProcessor.process', side_effect=RuntimeError('private failure')),
            self.assertLogs('core.translation', level='ERROR') as logs,
        ):
            result = self.translate_once()

        self.assert_failed(result)
        self.assertIn('internal error', result['error'])
        self.assertEqual(result['warnings'], warnings)
        failure, = _diagnostics(logs)
        self.assertEqual(failure['event'], 'translation.python_post_processing_error')
        self.assertEqual(failure['stage'], 'python_post_processing')
        self.assertEqual(failure['exception_class'], 'RuntimeError')
        self.assertNotIn('private', str(logs.output) + json.dumps(result))

    def test_reports_multiple_matplotlib_incompatibilities_in_source_order(self):
        code = textwrap.dedent('''\
            import matplotlib.pyplot as plt
            fig, ax = plt.subplots()
            if True:
                plt.stem(
                    [1], use_line_collection=private_flag(),
                )
            fig.axes[0].stem([1], **{
                "use_line_collection": private_keyword_value,
            })
            plt.stem([2], use_line_collection=False)
        ''')
        warnings = ['Approximate the filter response length.']
        self.respond(json.dumps({'python_code': code, 'warnings': warnings}))
        with self.assertLogs('core.translation', level='WARNING') as logs:
            result = self.translate_once()

        self.assert_failed(result)
        self.assertEqual(result['warnings'], warnings)
        self.assertIn('use_line_collection at line 5 in matplotlib.pyplot.stem()', result['error'])
        self.assertIn('use_line_collection at line 8 in matplotlib.axes.Axes.stem()', result['error'])
        failure, = _diagnostics(logs)
        self.assertEqual(failure['compatibility_issues'], [
            {'api': 'matplotlib.pyplot.stem', 'argument': 'use_line_collection', 'line': 5},
            {'api': 'matplotlib.axes.Axes.stem', 'argument': 'use_line_collection', 'line': 8},
        ])
        self.assertNotIn('private_keyword_value', result['error'] + str(logs.output))

    def test_valid_stem_calls_and_unrelated_keyword_uses_pass_unchanged(self):
        code = textwrap.dedent('''\
            import matplotlib.pyplot as plt
            from matplotlib.pyplot import stem

            class OtherPlot:
                def stem(self, *, use_line_collection):
                    return use_line_collection

            fig, ax = plt.subplots()
            stem([1], label="direct")
            plt.stem([1], bottom=0)
            ax.stem([1], orientation="horizontal")

            def draw_other(ax):
                ax.stem(use_line_collection=True)

            def stem(*, use_line_collection):
                return use_line_collection

            draw_other(OtherPlot())
            stem(use_line_collection=False)
        ''')
        self.respond(json.dumps({'python_code': code, 'warnings': []}))
        with self.assertLogs('core.translation', level='INFO') as logs:
            result = self.translate_once()

        self.assertEqual(result, {'success': True, 'python_code': code, 'warnings': [], 'error': None})
        self.assertNotIn('translation.python_api_incompatibility', [event['event'] for event in _diagnostics(logs)])

    def test_valid_deep_expression_passes_unchanged(self):
        code = 'x = ' + ' + '.join(['1'] * 1000) + '\n'
        self.respond(json.dumps({'python_code': code, 'warnings': []}))
        with self.assertLogs('core.translation', level='INFO'):
            result = self.translate_once()
        self.assertEqual(result, {'success': True, 'python_code': code, 'warnings': [], 'error': None})

    def test_rejects_empty_or_comment_only_code(self):
        for code, category, explanation in (
            ('', 'empty_python', 'provider gave no usable explanation'),
            (' \t\n', 'empty_python', 'provider gave no usable explanation'),
            ('# Only a comment\n', 'unusable_python', 'contains only comments'),
        ):
            with self.subTest(code=code):
                self.respond(json.dumps({'python_code': code, 'warnings': []}))
                with self.assertLogs('core.translation', level='WARNING') as logs:
                    result = self.translate_once()
                self.assert_failed(result)
                self.assertIn(explanation, result['error'])
                failure, = _diagnostics(logs)
                self.assertEqual(failure['event'], f'translation.{category}')
                self.assertEqual(failure['python_chars'], len(code))

    def test_preserves_translation_warnings(self):
        warnings = ['Column orientation is ambiguous.', 'Unsupported toolbox function.']
        self.respond(json.dumps({'python_code': 'x = 1\n', 'warnings': warnings}))
        result = self.translate_once()
        self.assertIs(result['success'], True)
        self.assertEqual(result['warnings'], warnings)

    def test_model_reported_translation_failure_includes_explanation(self):
        warnings = ['The required toolbox operation is unsupported.']
        self.respond(json.dumps({'python_code': '', 'warnings': warnings}))
        result = self.translate_once('unsupported_toolbox(x);')
        self.assert_failed(result)
        self.assertIn(warnings[0], result['error'])
        self.assertEqual(result['warnings'], warnings)

    def test_retains_warnings_on_python_validation_failure(self):
        warnings = ['Column orientation is ambiguous.']
        self.respond(json.dumps({'python_code': 'def broken(', 'warnings': warnings}))
        result = self.translate_once()
        self.assert_failed(result)
        self.assertEqual(result['warnings'], warnings)

    def test_model_diagnostics_omit_private_values(self):
        warnings = [
            'The provider returned test-api-key.',
            '"Authorization": "Bearer private-token"',
            'Traceback (most recent call last):\n  File "C:\\private\\runner.py"',
            'The required toolbox operation is unsupported.',
        ]
        self.respond(json.dumps({'python_code': '', 'warnings': warnings}))
        with self.assertLogs('core.translation', level='WARNING') as logs:
            result = self.translate_once()
        self.assert_failed(result)
        self.assertEqual(result['warnings'], [warnings[-1]])
        self.assertIn(warnings[-1], result['error'])
        self.assertNotIn('private', json.dumps(result) + str(logs.output))
        self.assertNotIn('test-api-key', json.dumps(result) + str(logs.output))
        failure, = _diagnostics(logs)
        self.assertEqual(failure['provider_request_id'], 'req_fixture')
        self.assertEqual(failure['finish_reason'], 'stop')
        self.assertGreaterEqual(failure['provider_elapsed_ms'], 0)

    def test_generated_python_is_not_executed(self):
        code = 'raise RuntimeError("Generated code was executed")\n'
        self.respond(json.dumps({'python_code': code, 'warnings': []}))
        self.assertTrue(self.translate_once()['success'])

    def test_empty_or_invalid_matlab_input_does_not_call_groq(self):
        for source in ('', ' \n\t', None, 123):
            with self.subTest(source=source):
                self.assert_failed(translate_matlab(source))
        self.groq.assert_not_called()

    def test_missing_api_key_does_not_call_groq(self):
        for api_key in ('', '   ', None):
            with self.subTest(api_key=api_key), override_settings(GROQ_API_KEY=api_key):
                with self.assertLogs('core.translation', level='INFO') as logs:
                    result = translate_matlab('x = 1;')
                self.assert_failed(result)
                self.assertIn('no Groq API key', result['error'])
                started, failure, completed = _diagnostics(logs)
                self.assertEqual(started['event'], 'translation.started')
                self.assertEqual(failure['event'], 'translation.invalid_configuration')
                self.assertEqual(failure['setting'], 'GROQ_API_KEY')
                self.assertEqual(failure['reason'], 'missing')
                self.assertIs(completed['success'], False)
                self.assertEqual(completed['failure_stage'], 'request_preparation')
                self.assertEqual(completed['failure_category'], 'invalid_configuration')
        self.groq.assert_not_called()

    def test_invalid_configuration_does_not_call_groq(self):
        overrides = [
            {'GROQ_MODEL': ''},
            {'GROQ_MODEL': None},
            {'GROQ_RESPONSE_FORMAT': 'text'},
            *({'GROQ_TIMEOUT_SECONDS': timeout} for timeout in (
                '', 'not-a-number', None, '0', '-1', 'nan', 'inf',
            )),
        ]
        for values in overrides:
            with self.subTest(values=values), override_settings(**values):
                with self.assertLogs('core.translation', level='WARNING') as logs:
                    self.assert_failed(translate_matlab('x = 1;'))
                failure, = _diagnostics(logs)
                self.assertEqual(failure['event'], 'translation.invalid_configuration')
                self.assertEqual(failure['setting'], next(iter(values)))
        self.groq.assert_not_called()

    def test_completion_token_limit_from_environment(self):
        name = 'GROQ_MAX_COMPLETION_TOKENS'
        settings_path = Path(__file__).resolve().parent.parent / 'config' / 'settings.py'
        for override, expected in ((None, 8192), (' 12288 ', 12288)):
            with self.subTest(override=override):
                with patch.dict(os.environ), patch('dotenv.load_dotenv'):
                    if override is None:
                        os.environ.pop(name, None)
                    else:
                        os.environ[name] = override
                    configured_limit = run_path(str(settings_path))[name]

                with override_settings(GROQ_MAX_COMPLETION_TOKENS=configured_limit):
                    with self.assertLogs('core.translation', level='INFO') as logs:
                        self.assertTrue(self.translate_once()['success'])
                request = self.client.chat.completions.create.call_args.kwargs
                prepared = next(event for event in _diagnostics(logs) if event['event'] == 'translation.request_prepared')
                self.assertEqual(request['max_completion_tokens'], expected)
                self.assertEqual(prepared['max_completion_tokens'], expected)

    def test_invalid_completion_token_limit_does_not_call_groq(self):
        for value in ('', ' ', None, '0', '-1', '1.5', '8192.0', 'bad-value', True, 8192.0):
            with self.subTest(value=value), override_settings(GROQ_MAX_COMPLETION_TOKENS=value):
                with self.assertLogs('core.translation', level='WARNING') as logs:
                    result = translate_matlab('x = 1;')

                self.assert_failed(result)
                self.assertIn('completion token limit must be a positive integer', result['error'])
                failure, = _diagnostics(logs)
                self.assertEqual(failure['event'], 'translation.invalid_configuration')
                self.assertEqual(failure['setting'], 'GROQ_MAX_COMPLETION_TOKENS')
        self.groq.assert_not_called()

    def test_provider_errors_are_useful_and_do_not_expose_details(self):
        request = httpx.Request(
            'POST', 'https://api.groq.com/openai/v1/chat/completions',
            headers={'Authorization': 'Bearer private-token'},
        )
        private = 'private provider details must not appear'
        errors = [
            (AuthenticationError, 401, 'authentication', 'authentication failed'),
            (PermissionDeniedError, 403, 'permission_denied', 'access was denied'),
            (RateLimitError, 429, 'rate_limit', 'rate-limited'),
            (BadRequestError, 400, 'bad_request', 'rejected the request'),
            (NotFoundError, 404, 'not_found', 'could not find the requested model'),
            (APIStatusError, 408, 'timeout', 'Translation timed out.'),
            (UnprocessableEntityError, 422, 'unprocessable_request', 'could not process the request'),
            (InternalServerError, 500, 'provider_unavailable', 'temporarily unavailable'),
            (InternalServerError, 503, 'provider_unavailable', 'temporarily unavailable'),
            (APIStatusError, 409, 'conflict', 'could not complete the request'),
        ]
        for error_type, status, category, expected in errors:
            response = httpx.Response(status, request=request, headers={'x-request-id': 'req_fixture'})
            with self.subTest(status=status):
                self.client.chat.completions.create.side_effect = error_type(
                    private, response=response, body={'error': private},
                )
                with self.assertLogs('core.translation', level='WARNING') as logs:
                    result = self.translate_once()
                self.assert_failed(result)
                self.assertIn(expected, result['error'])
                diagnostics = json.dumps(result) + str(logs.output)
                self.assertNotIn(private, diagnostics)
                self.assertNotIn('private-token', diagnostics)
                failure, = _diagnostics(logs)
                self.assertEqual(failure['event'], 'translation.provider_error')
                self.assertEqual(failure['category'], category)
                self.assertEqual(failure['exception_class'], error_type.__name__)
                self.assertEqual(failure['http_status'], status)
                self.assertEqual(failure['provider_request_id'], 'req_fixture')
                self.assertGreaterEqual(failure['provider_elapsed_ms'], 0)
                self.assertIs(failure['structured_output_related'], False)
                self.assertEqual(failure['failed_generation'], {'present': False})
                self.assertNotIn('req_fixture', json.dumps(result))
                if status == 409:
                    self.assertEqual(result['error'], 'The translation provider could not complete the request.')

    @override_settings(GROQ_MODEL='model-without-strict-output')
    def test_bad_request_points_to_incompatible_configuration(self):
        request = httpx.Request('POST', 'https://api.groq.com/openai/v1/chat/completions')
        private = 'Private provider detail about unsupported json_schema'
        self.client.chat.completions.create.side_effect = BadRequestError(
            private, response=httpx.Response(400, request=request), body={'error': private},
        )
        result = self.translate_once()
        self.assert_failed(result)
        self.assertIn('Check the model and response format configuration', result['error'])
        self.assertNotIn(private, json.dumps(result))

    def test_groq_sdk_exposes_failed_generation_from_benchmark_error(self):
        source = 'benchmark_signal = [1, 2, 3];'
        generation = '{"python_code": "private_generated_code = 123", "warnings": ["' + source + '"],}'
        provider_message = (
            "Failed to generate JSON. Please adjust your prompt. See 'failed_generation' for more details."
        )
        sent_limits = []

        def reject(request):
            sent_limits.append(json.loads(request.content).get('max_completion_tokens'))
            return httpx.Response(400, headers={'x-request-id': 'req_fixture'}, json={'error': {
                'message': provider_message, 'code': 'json_validate_failed', 'type': 'invalid_request_error',
                'param': None, 'failed_generation': generation, 'debug': 'private debug detail',
            }})

        with httpx.Client(transport=httpx.MockTransport(reject)) as http_client:
            self.groq.side_effect = lambda **kwargs: Groq(http_client=http_client, **kwargs)
            with self.assertLogs('core.translation', level='INFO') as logs:
                result = translate_matlab(source)

        self.assert_failed(result)
        self.assertEqual(sent_limits, [8192])
        self.assertIn('rejected the request', result['error'])
        events = {entry['event']: entry for entry in _diagnostics(logs)}
        failure = events['translation.provider_error']
        self.assertEqual(failure['stage'], 'provider_structured_output')
        self.assertEqual(failure['category'], 'provider_structured_output_validation')
        self.assertEqual(failure['exception_class'], 'BadRequestError')
        self.assertEqual(failure['http_status'], 400)
        self.assertEqual(failure['provider_request_id'], 'req_fixture')
        self.assertEqual(failure['provider_message'], provider_message)
        self.assertEqual(failure['error_code'], 'json_validate_failed')
        self.assertEqual(failure['error_type'], 'invalid_request_error')
        self.assertIsNone(failure['param'])
        self.assertIs(failure['structured_output_related'], True)
        generation_details = failure['failed_generation']
        self.assertEqual(generation_details['chars'], len(generation))
        self.assertEqual(generation_details['category'], 'malformed_json')
        self.assertEqual(generation_details['json_error'], 'Illegal trailing comma before end of object')
        self.assertEqual(generation_details['json_error_position'], len(generation) - 2)
        self.assertEqual(generation_details['json_error_line'], 1)
        completed = events['translation.completed']
        self.assertEqual(completed['failure_category'], failure['category'])
        self.assertEqual(completed['failure_stage'], failure['stage'])
        self.assertEqual({entry['correlation_id'] for entry in events.values()}, {failure['correlation_id']})
        self.assertNotIn('translation.provider_request_completed', events)
        for private in (source, 'private_generated_code', 'private debug detail', 'test-api-key'):
            self.assertNotIn(private, json.dumps(result) + str(logs.output))
        for internal in (provider_message, 'json_validate_failed', 'req_fixture', failure['correlation_id']):
            self.assertNotIn(internal, json.dumps(result))

    def test_failed_generation_is_classified_without_excerpts(self):
        request = httpx.Request('POST', 'https://api.groq.com/openai/v1/chat/completions')
        response = httpx.Response(400, request=request)
        marker = 'private_generation_fixture'
        valid = json.dumps({'python_code': marker, 'warnings': []})
        for generation, category, details in (
            ('Here is the translation.\n```json\n' + valid + '\n```',
             'markdown_wrapped_json', {'json_error': 'Expecting value'}),
            ('The translation could not be produced. ' + marker, 'non_json_text', {'json_error_position': 0}),
            (json.dumps({'python_code': marker}), 'schema_violation', {'schema_issues': [
                {'category': 'missing_fields', 'missing_fields': ['warnings']},
            ]}),
            (json.dumps({'python_code': False, 'warnings': [None], marker: 1}),
             'schema_violation', {'schema_issues': [
                 {'category': 'unexpected_fields', 'unexpected_field_count': 1},
                 {'category': 'invalid_field_type', 'field': 'python_code',
                  'expected_type': 'str', 'actual_type': 'bool'},
                 {'category': 'invalid_warnings', 'field': 'warnings', 'item_index': 0,
                  'expected_type': 'str', 'actual_type': 'NoneType'},
             ]}),
            (valid, 'schema_valid_locally', {'schema_issues': []}),
            ('{"python_code": "x", ' + valid[1:], 'duplicate_json_fields', {'duplicate_field_count': 1}),
            ('{"python_code": NaN, "warnings": []}', 'malformed_json', {'non_json_constant_count': 1}),
            (' \t', 'empty', {}),
            ({'python_code': marker}, 'unexpected_type', {'value_type': 'dict'}),
            (marker * 12000, 'inspection_limit', {'inspection_limit_chars': 256 * 1024}),
        ):
            with self.subTest(category=category):
                self.client.chat.completions.create.side_effect = BadRequestError(
                    'private exception', response=response,
                    body={
                        'error': {'code': 'json_validate_failed', 'param': 'response_format.json_schema'},
                        'failed_generation': generation,
                    },
                )
                with self.assertLogs('core.translation', level='WARNING') as logs:
                    self.assert_failed(self.translate_once())
                failure, = _diagnostics(logs)
                self.assertEqual(failure['param'], 'response_format.json_schema')
                recorded = failure['failed_generation']
                self.assertIs(recorded['present'], True)
                self.assertEqual(recorded['location'], 'body')
                self.assertEqual(recorded['category'], category)
                self.assertEqual(recorded['chars'], len(generation) if isinstance(generation, str) else None)
                for field, expected in details.items():
                    self.assertEqual(recorded[field], expected)
                self.assertNotIn(marker, logs.output[0])

    def test_missing_failed_generation_is_explicit_for_structured_output_failure(self):
        request = httpx.Request('POST', 'https://api.groq.com/openai/v1/chat/completions')
        self.client.chat.completions.create.side_effect = BadRequestError(
            'private exception', response=httpx.Response(400, request=request),
            body={'error': {'code': 'json_validate_failed'}},
        )
        with self.assertLogs('core.translation', level='WARNING') as logs:
            self.assert_failed(self.translate_once())
        failure, = _diagnostics(logs)
        self.assertEqual(failure['category'], 'provider_structured_output_validation')
        self.assertIs(failure['structured_output_related'], True)
        self.assertEqual(failure['failed_generation'], {'present': False})

    def test_bad_request_handles_flat_missing_and_mistyped_fields(self):
        request = httpx.Request('POST', 'https://api.groq.com/openai/v1/chat/completions')
        response = httpx.Response(400, request=request)
        for body, shape, message, error_type, param in (
            ({'message': 'The response format is unsupported.', 'parameter': 'messages[0].content'},
             'flat', 'The response format is unsupported.', None, 'messages[0].content'),
            ({'error': {'type': 'invalid_request_error', 'param': None, 'message': ['private item']}},
             'nested', None, 'invalid_request_error', None),
            ({'error': 'private error'}, 'invalid_error_envelope', None, None, None),
            ('private raw response', 'non_object', None, None, None),
            (['private raw response'], 'non_object', None, None, None),
            (None, 'absent', None, None, None),
        ):
            with self.subTest(body=body):
                self.client.chat.completions.create.side_effect = BadRequestError(
                    'private exception', response=response, body=body,
                )
                with self.assertLogs('core.translation', level='WARNING') as logs:
                    result = self.translate_once()

                self.assert_failed(result)
                failure, = _diagnostics(logs)
                self.assertEqual(failure['event'], 'translation.provider_error')
                self.assertEqual(failure['body_shape'], shape)
                self.assertEqual(failure['body_type'], type(body).__name__)
                self.assertEqual(failure['failed_generation'], {'present': False})
                self.assertIsNone(failure['error_code'])
                self.assertIsNone(failure['provider_request_id'])
                self.assertEqual(failure['provider_message'], message)
                self.assertEqual(failure['error_type'], error_type)
                self.assertEqual(failure['param'], param)
                self.assertNotIn('private', logs.output[0])

    def test_bad_request_redacts_sensitive_message_content(self):
        source = 'dsp_signal = fft(samples);\nplot(dsp_signal);'
        request = httpx.Request('POST', 'https://api.groq.com/openai/v1/chat/completions')
        response = httpx.Response(400, request=request)
        for message, forbidden in (
            ('Token test-api-key was rejected.', 'test-api-key'),
            ('Authorization: Bearer private-token', 'private-token'),
            ('Invalid key gsk_privatefixture', 'gsk_privatefixture'),
            ('password: private-value', 'private-value'),
            ('The access token is private-value.', 'private-value'),
            ('The provider echoed plot(dsp_signal);', 'plot(dsp_signal);'),
            ('The provider echoed fft(samples) in the error.', 'fft(samples)'),
            ('request payload: private request body', 'private request body'),
            ('The result was {"failed_generation": "private generated code"}', 'private generated code'),
            ('Invalid input.\nprivate second line', 'private second line'),
            ('The request for project "private project" failed.', 'private project'),
            ('Invalid input private_unquoted_identifier', 'private_unquoted_identifier'),
            ('The message is too long. ' + 'private' * 80, 'private'),
        ):
            with self.subTest(message=message):
                self.client.chat.completions.create.side_effect = BadRequestError(
                    'private exception', response=response,
                    body={'error': {
                        'message': message, 'code': 'test-api-key',
                        'type': 'invalid_request_error', 'param': ['private parameter'],
                    }},
                )
                with self.assertLogs('core.translation', level='WARNING') as logs:
                    result = self.translate_once(source)

                self.assert_failed(result)
                failure, = _diagnostics(logs)
                self.assertEqual(failure['provider_message'], '[redacted]')
                self.assertIsNone(failure['error_code'])
                self.assertEqual(failure['error_type'], 'invalid_request_error')
                self.assertIsNone(failure['param'])
                for private in (forbidden, 'test-api-key', 'private parameter', 'private exception'):
                    self.assertNotIn(private, logs.output[0])

    @override_settings(GROQ_MODEL='gsk_model_setting_fixture')
    def test_diagnostics_omit_credential_like_config_and_unknown_error_identifiers(self):
        request = httpx.Request('POST', 'https://api.groq.com/openai/v1/chat/completions')
        self.client.chat.completions.create.side_effect = BadRequestError(
            'private exception', response=httpx.Response(400, request=request),
            body={'error': {
                'code': 'sensitive_user_identifier', 'type': 'sensitive_type_identifier',
                'param': 'sensitive.param_identifier',
            }},
        )
        with self.assertLogs('core.translation', level='INFO') as logs:
            self.assert_failed(self.translate_once())
        events = {entry['event']: entry for entry in _diagnostics(logs)}
        self.assertIsNone(events['translation.request_prepared']['model'])
        failure = events['translation.provider_error']
        for field in ('error_code', 'error_type', 'param'):
            self.assertIsNone(failure[field])
        self.assertNotIn('sensitive', str(logs.output))
        self.assertNotIn('gsk_model_setting_fixture', str(logs.output))

    def test_connection_and_malformed_sdk_responses(self):
        request = httpx.Request('POST', 'https://api.groq.com/openai/v1/chat/completions')
        private = 'private provider details must not appear'
        response = httpx.Response(200, request=request, headers={'x-request-id': 'secret fixture header'})
        failures = (
            (APIConnectionError(message=private, request=request), 'connection_error', 'Could not connect'),
            (APIResponseValidationError(response, private), 'sdk_response_validation', 'invalid response'),
            (json.JSONDecodeError(private, private, 0), 'invalid_provider_json', 'invalid JSON'),
        )

        for error, category, expected in failures:
            with self.subTest(error_type=type(error).__name__):
                self.client.chat.completions.create.side_effect = error
                with self.assertLogs('core.translation', level='WARNING') as logs:
                    result = self.translate_once()
                self.assert_failed(result)
                self.assertIn(expected, result['error'])
                failure, = _diagnostics(logs)
                self.assertEqual(failure['category'], category)
                self.assertIsNone(failure['provider_request_id'])
                if category == 'invalid_provider_json':
                    self.assertEqual(failure['json_error'], 'Unrecognized JSON parser error')
                diagnostics = json.dumps(result) + str(logs.output)
                self.assertNotIn(private, diagnostics)
                self.assertNotIn('secret fixture header', diagnostics)

    def test_timeout_returns_a_safe_error(self):
        request = httpx.Request('POST', 'https://api.groq.com/openai/v1/chat/completions')
        self.client.chat.completions.create.side_effect = APITimeoutError(request=request)
        with self.assertLogs('core.translation', level='WARNING') as logs:
            result = self.translate_once()
        self.assert_failed(result)
        self.assertTrue(result['error'].startswith('Translation timed out.'))
        failure, = _diagnostics(logs)
        self.assertEqual(failure['category'], 'timeout')
        self.assertIsNone(failure['http_status'])

    def test_incomplete_response_is_not_accepted(self):
        for reason, explanation in (
            ('length', 'output token limit'),
            ('tool_calls', 'attempted a tool call'),
            ('function_call', 'attempted a tool call'),
        ):
            with self.subTest(reason=reason):
                self.respond(json.dumps({'python_code': 'x = 1', 'warnings': []}), reason)
                with self.assertLogs('core.translation', level='WARNING') as logs:
                    result = self.translate_once()
                self.assert_failed(result)
                self.assertIn('incomplete', result['error'])
                self.assertIn(explanation, result['error'])
                failure, = _diagnostics(logs)
                self.assertEqual(failure['finish_reason'], reason)

    def test_unrecognized_finish_reason_is_incomplete_and_omitted_from_logs(self):
        self.client.chat.completions.create.return_value = SimpleNamespace(choices=[
            SimpleNamespace(finish_reason='private_fixture'),
        ])
        with self.assertLogs('core.translation', level='WARNING') as logs:
            result = self.translate_once()
        self.assert_failed(result)
        self.assertIn('incomplete', result['error'])
        failure, = _diagnostics(logs)
        self.assertEqual(failure['event'], 'translation.incomplete_response')
        self.assertEqual(failure['finish_reason'], 'unknown')
        self.assertNotIn('private_fixture', json.dumps(result) + str(logs.output))

    def test_refusal_metadata_is_classified_without_exposing_its_contents(self):
        private = 'private refusal details'
        self.respond(None, refusal=private)
        with self.assertLogs('core.translation', level='WARNING') as logs:
            result = self.translate_once()
        self.assert_failed(result)
        self.assertIn('blocked or refused', result['error'])
        failure, = _diagnostics(logs)
        self.assertEqual(failure['event'], 'translation.provider_refusal')
        self.assertNotIn(private, json.dumps(result) + str(logs.output))

        self.client.chat.completions.create.return_value = SimpleNamespace(choices=[
            SimpleNamespace(finish_reason='content_filter'),
        ])
        result = self.translate_once()
        self.assert_failed(result)
        self.assertIn('blocked or refused', result['error'])

    def test_missing_completion_or_message_content(self):
        completions = [
            None, SimpleNamespace(choices=[]),
            SimpleNamespace(choices=[SimpleNamespace(finish_reason='stop')]),
        ]
        for completion, category in zip(completions, ('invalid_choices', 'invalid_choices', 'invalid_content')):
            with self.subTest(completion=completion):
                self.client.chat.completions.create.return_value = completion
                with self.assertLogs('core.translation', level='WARNING') as logs:
                    result = self.translate_once()
                self.assert_failed(result)
                self.assertIn('invalid response', result['error'])
                failure, = _diagnostics(logs)
                self.assertEqual(failure['event'], f'translation.{category}')
        self.respond(None)
        result = self.translate_once()
        self.assert_failed(result)
        self.assertIn('invalid response', result['error'])

    def test_unexpected_exception_returns_safe_failure(self):
        private = 'private exception detail'
        create = self.client.chat.completions.create
        for target, expected_requests, stage, category in (
            (create, 1, 'provider_request', 'internal_error'),
            (self.groq, 0, 'request_preparation', 'request_preparation_error'),
        ):
            with self.subTest(expected_requests=expected_requests):
                target.side_effect = RuntimeError(private)
                create.reset_mock()
                with self.assertLogs('core.translation', level='INFO') as logs:
                    result = translate_matlab('x = 1;')
                target.side_effect = None
                self.assertEqual(create.call_count, expected_requests)
                self.assert_failed(result)
                self.assertIn('internal error', result['error'])
                events = {entry['event']: entry for entry in _diagnostics(logs)}
                failure = events[f'translation.{category}']
                self.assertEqual(failure['stage'], stage)
                self.assertEqual(failure['exception_class'], 'RuntimeError')
                self.assertTrue(any(frame['function'] == '_translate_matlab' for frame in failure['stack']))
                self.assertTrue(all(frame.keys() == {'module', 'function', 'line'} for frame in failure['stack']))
                self.assertEqual(events['translation.completed']['failure_stage'], stage)
                self.assertEqual(events['translation.completed']['failure_category'], category)
                self.assertNotIn(private, json.dumps(result) + str(logs.output))


@override_settings(EXECUTION_TIMEOUT_SECONDS='60')
class ExecutionTests(SimpleTestCase):
    def run_source(self, source):
        return execute_python(textwrap.dedent(source))

    def assert_success(self, result, figure_count=0):
        self.assertEqual(set(result), {
            'success', 'figures', 'stdout', 'stderr', 'error', 'execution_time',
        })
        self.assertTrue(result['success'], result['stderr'] or result['error'])
        self.assertIsNone(result['error'])
        self.assertEqual(len(result['figures']), figure_count)
        self.assertIsInstance(result['execution_time'], float)
        self.assertGreaterEqual(result['execution_time'], 0)
        for index, figure in enumerate(result['figures'], start=1):
            self.assertEqual(figure['name'], f'figure-{index:03d}.png')
            self.assertEqual(figure['content_type'], 'image/png')
            self.assertIsInstance(figure['data'], bytes)
            self.assertTrue(figure['data'].startswith(b'\x89PNG\r\n\x1a\n'))

    def test_valid_numerical_code_without_plots(self):
        result = self.run_source('''
            import numpy as np
            from scipy import signal
            b, a = signal.butter(2, 0.25)
            print(np.round(np.sum(np.arange(4))))
        ''')
        self.assert_success(result)
        self.assertEqual(result['stdout'], '6\n')

    def test_single_plot_and_agg_backend(self):
        result = self.run_source('''
            import matplotlib
            import matplotlib.pyplot as plt
            print(matplotlib.get_backend())
            plt.plot([0, 1], [0, 1])
            plt.xlabel('Time (s)')
        ''')
        self.assert_success(result, 1)
        self.assertEqual(result['stdout'].strip().lower(), 'agg')

    def test_multiple_figures_preserve_creation_order_even_when_closed(self):
        result = self.run_source('''
            import matplotlib.pyplot as plt
            first = plt.figure(10, figsize=(2, 1))
            plt.plot([1, 2])
            second = plt.figure(2, figsize=(3, 2))
            plt.plot([3, 4])
            plt.figure(10)
            plt.close(first)
        ''')
        self.assert_success(result, 2)
        # PNG dimensions distinguish creation order from numeric/active order.
        from PIL import Image
        sizes = [Image.open(io.BytesIO(figure['data'])).size for figure in result['figures']]
        self.assertEqual(sizes, [(200, 100), (300, 200)])

    def test_subplots_are_captured_as_one_figure(self):
        result = self.run_source('''
            import matplotlib.pyplot as plt
            fig, axes = plt.subplots(2, 1)
            axes[0].plot([1, 2, 3])
            axes[1].stem([3, 2, 1])
            fig.suptitle('Two subplots')
            print(len(fig.axes))
        ''')
        self.assert_success(result, 1)
        self.assertEqual(result['stdout'], '2\n')

    def test_captures_stdout_and_stderr(self):
        result = self.run_source('''
            import warnings
            print('DSP output: π')
            warnings.warn('Numerical warning')
        ''')
        self.assert_success(result)
        self.assertEqual(result['stdout'], 'DSP output: π\n')
        self.assertIn('Numerical warning', result['stderr'])

    def test_invalid_python_has_useful_location(self):
        result = execute_python('def broken(')
        self.assertFalse(result['success'])
        self.assertIn('SyntaxError', result['stderr'])
        self.assertIn('source.py', result['stderr'])
        self.assertEqual(result['figures'], [])

    def test_runtime_exception_and_partial_plot(self):
        result = self.run_source('''
            import matplotlib.pyplot as plt
            plt.plot([1, 2])
            print('before failure')
            raise ValueError('DSP calculation failed')
        ''')
        self.assertFalse(result['success'])
        self.assertEqual(len(result['figures']), 1)
        self.assertEqual(result['error'], 'ValueError: DSP calculation failed')
        self.assertIn('Traceback', result['stderr'])
        self.assertIn('source.py', result['stderr'])
        self.assertIn('DSP calculation failed', result['stderr'])
        self.assertEqual(result['stdout'], 'before failure\n')

    def test_missing_dependency_reports_import_failure(self):
        result = execute_python('import scipy.plottwist_missing_dependency')
        self.assertFalse(result['success'])
        self.assertIn('ModuleNotFoundError', result['error'])
        self.assertIn('plottwist_missing_dependency', result['stderr'])

    def test_timeout_kills_child_and_cleans_temporary_files(self):
        real_popen = subprocess.Popen
        children = []

        def launch(*args, **kwargs):
            process = real_popen(*args, **kwargs)
            children.append(process)
            return process

        with tempfile.TemporaryDirectory() as parent:
            with patch('core.execution.tempfile.tempdir', parent), patch(
                'core.execution.subprocess.Popen', side_effect=launch,
            ) as popen, override_settings(EXECUTION_TIMEOUT_SECONDS='30'):
                started = time.perf_counter()
                result = execute_python('print("started", flush=True)\nwhile True: pass')
                self.assertLess(time.perf_counter() - started, 35)
                working_directory = Path(popen.call_args.kwargs['cwd'])
                self.assertFalse(working_directory.exists())
                self.assertEqual(list(Path(parent).iterdir()), [])
        self.assertFalse(result['success'])
        self.assertIn('timeout', result['error'])
        self.assertEqual(result['stdout'], 'started\n')
        self.assertIsNotNone(children[0].poll())
        self.assertEqual(result['figures'], [])

    def test_empty_source_is_rejected_before_launch(self):
        with patch('core.execution.subprocess.Popen') as popen:
            for source in ('', ' \t\n', None):
                with self.subTest(source=source):
                    result = execute_python(source)
                    self.assertFalse(result['success'])
                    self.assertEqual(result['figures'], [])
            popen.assert_not_called()

    def test_rejects_dangerous_imports_and_operations_before_launch(self):
        sources = [
            'import os', 'import subprocess as sp', 'from socket import socket',
            'import sys', 'import ctypes', 'from numpy import *',
            'eval("1 + 1")', 'exec("print(1)")', 'compile("x = 1", "x", "exec")',
            'f = eval\nf("1")', '__import__("os")', 'open("secret.txt")',
            'import numpy as np\nnp.load("secret.npy")',
            'import matplotlib as mpl\nmpl.use("TkAgg")',
            'import matplotlib.pyplot as plt\nplt.savefig("outside.png")',
            '(1).__class__', 'getattr(1, "__class__")',
        ]
        with patch('core.execution.subprocess.Popen') as popen:
            for source in sources:
                with self.subTest(source=source):
                    result = execute_python(source)
                    self.assertFalse(result['success'])
                    self.assertIn('not allowed', result['error'])
            popen.assert_not_called()

    def test_source_and_stream_output_limits(self):
        too_large = execute_python('#' + 'x' * MAX_SOURCE_BYTES)
        self.assertFalse(too_large['success'])
        self.assertIn('64 KiB', too_large['error'])
        result = execute_python('import warnings\nprint("x" * 200000)\nwarnings.warn("y" * 200000)')
        self.assert_success(result)
        for stream in ('stdout', 'stderr'):
            self.assertLessEqual(len(result[stream].encode()), MAX_OUTPUT_BYTES)
            self.assertIn('[Output truncated]', result[stream])

    def test_png_rendering_limits_are_reported(self):
        result = execute_python('import matplotlib.pyplot as plt\nplt.figure(figsize=(100, 100))')
        self.assertFalse(result['success'])
        self.assertIn('pixel', result['error'])
        self.assertEqual(result['figures'], [])

    def test_child_uses_current_interpreter_and_excludes_parent_credentials(self):
        real_popen = subprocess.Popen
        with patch.dict('os.environ', {'GROQ_API_KEY': 'test-only', 'DJANGO_SECRET_KEY': 'test-only'}):
            with patch('core.execution.subprocess.Popen', wraps=real_popen) as popen:
                result = execute_python('print("isolated process")')
        self.assert_success(result)
        self.assertEqual(popen.call_args.args[0][0], sys.executable)
        self.assertIn('-I', popen.call_args.args[0])
        environment = popen.call_args.kwargs['env']
        self.assertNotIn('GROQ_API_KEY', environment)
        self.assertNotIn('DJANGO_SECRET_KEY', environment)

    def test_child_cache_directories_are_writable_before_launch_and_reused(self):
        real_popen = subprocess.Popen

        def launch(*args, **kwargs):
            for name in ('XDG_CACHE_HOME', 'MPLCONFIGDIR'):
                with tempfile.TemporaryFile(dir=kwargs['env'][name]) as probe:
                    probe.write(b'writable')
            return real_popen(*args, **kwargs)

        with tempfile.TemporaryDirectory() as parent:
            caches = {
                'XDG_CACHE_HOME': str(Path(parent) / 'cache'),
                'MPLCONFIGDIR': str(Path(parent) / 'mpl-config'),
            }
            with patch.dict('os.environ', caches), patch(
                'core.execution.subprocess.Popen', side_effect=launch,
            ) as popen:
                for _ in range(2):
                    result = self.run_source('''
                        import matplotlib
                        import matplotlib.pyplot as plt
                        print(matplotlib.get_configdir())
                        plt.plot([0, 1], [0, 1])
                        plt.xlabel('Time (s)')
                    ''')
                    self.assert_success(result, 1)
                    self.assertEqual(result['stdout'].strip(), caches['MPLCONFIGDIR'])
                    self.assertNotIn('Fontconfig error', result['stderr'])
                    self.assertNotIn('Matplotlib created a temporary cache', result['stderr'])
                    environment = popen.call_args.kwargs['env']
                    for name, path in caches.items():
                        self.assertEqual(environment[name], path)
            self.assertTrue(list(Path(caches['MPLCONFIGDIR']).glob('fontlist-*.json')))

    def test_child_cache_defaults_work_without_startup_configuration(self):
        real_popen = subprocess.Popen
        with patch.dict('os.environ', {'XDG_CACHE_HOME': '', 'MPLCONFIGDIR': ''}), patch(
            'core.execution.subprocess.Popen', wraps=real_popen,
        ) as popen:
            result = self.run_source('''
                import matplotlib
                import matplotlib.pyplot as plt
                print(matplotlib.get_configdir())
                plt.plot([0, 1], [0, 1])
            ''')
        self.assert_success(result, 1)
        self.assertNotIn('Fontconfig error', result['stderr'])
        environment = popen.call_args.kwargs['env']
        working_directory = Path(popen.call_args.kwargs['cwd'])
        self.assertEqual(result['stdout'].strip(), environment['MPLCONFIGDIR'])
        for name in ('XDG_CACHE_HOME', 'MPLCONFIGDIR'):
            self.assertEqual(Path(environment[name]).parent, working_directory)
        self.assertFalse(working_directory.exists())

    def test_artifact_bytes_survive_temporary_directory_cleanup(self):
        real_temporary = tempfile.TemporaryDirectory
        with tempfile.TemporaryDirectory() as parent:
            with patch('core.execution.tempfile.TemporaryDirectory', side_effect=lambda **kwargs:
                real_temporary(dir=parent, **kwargs)
            ):
                result = execute_python('import matplotlib.pyplot as plt\nplt.plot([1, 2])')
            self.assert_success(result, 1)
            self.assertEqual(list(Path(parent).iterdir()), [])
            self.assertTrue(result['figures'][0]['data'].startswith(b'\x89PNG'))

    def test_process_start_failure_is_reported_and_cleaned_up(self):
        with tempfile.TemporaryDirectory() as parent:
            with patch('core.execution.tempfile.tempdir', parent), patch(
                'core.execution.subprocess.Popen', side_effect=OSError('test start failure'),
            ):
                result = execute_python('x = 1')
            self.assertEqual(list(Path(parent).iterdir()), [])
        self.assertFalse(result['success'])
        self.assertIn('could not be accessed', result['error'])

    def test_invalid_timeout_configuration(self):
        with patch('core.execution.subprocess.Popen') as popen:
            for timeout in ('0', '-1', 'nan', 'inf', 'bad', None):
                with self.subTest(timeout=timeout), override_settings(EXECUTION_TIMEOUT_SECONDS=timeout):
                    self.assertFalse(execute_python('x = 1')['success'])
            popen.assert_not_called()


class ExportTests(SimpleTestCase):
    def setUp(self):
        self.figures = []
        self.sizes = [(640, 480), (320, 640)]
        for index, size in enumerate(self.sizes):
            with Image.new('RGB', size, ('white', 'lightblue')[index]) as image:
                draw = ImageDraw.Draw(image)
                draw.line((10, size[1] - 10, size[0] - 10, 10), fill='black', width=3)
                output = io.BytesIO()
                image.save(output, format='PNG')
            self.figures.append({
                'name': f'figure-{index + 1:03d}.png',
                'content_type': 'image/png', 'data': output.getvalue(),
            })

    def assert_artifact(self, artifact, name, content_type):
        self.assertEqual(set(artifact), {'name', 'content_type', 'data'})
        self.assertEqual(artifact['name'], name)
        self.assertEqual(artifact['content_type'], content_type)
        self.assertIsInstance(artifact['data'], bytes)
        self.assertTrue(artifact['data'])

    def inspect_pdf(self, artifact, expected_sizes):
        reader = PdfReader(io.BytesIO(artifact['data']), strict=True)
        self.assertEqual(len(reader.pages), len(expected_sizes))
        for page, (width, height) in zip(reader.pages, expected_sizes):
            self.assertAlmostEqual(float(page.mediabox.width / page.mediabox.height), width / height)
            # Resource dictionaries can share all images across pages. Inspect
            # actual drawing commands to verify each page uses exactly one chart.
            operations = page.get_contents().operations
            drawn = [operands[0] for operands, operator in operations if operator == b'Do']
            self.assertEqual(len(drawn), 1)
            self.assertEqual(page.images[drawn[0]].image.size, (width, height))
            matrix = next(operands for operands, operator in reversed(operations) if operator == b'cm')
            self.assertAlmostEqual(abs(float(matrix[0])), float(page.mediabox.width))
            self.assertAlmostEqual(abs(float(matrix[3])), float(page.mediabox.height))

    def inspect_docx(self, artifact, expected_sizes):
        with ZipFile(io.BytesIO(artifact['data'])) as archive:
            self.assertIsNone(archive.testzip())
            self.assertIn('[Content_Types].xml', archive.namelist())
            self.assertIn('word/document.xml', archive.namelist())
            self.assertEqual(len([name for name in archive.namelist() if name.startswith('word/media/')]),
                             len(expected_sizes))
        document = Document(io.BytesIO(artifact['data']))
        self.assertEqual(len(document.inline_shapes), len(expected_sizes))
        self.assertEqual(len(document.paragraphs), len(expected_sizes))
        breaks = [paragraph.paragraph_format.page_break_before for paragraph in document.paragraphs]
        self.assertEqual(breaks, [False] + [True] * (len(expected_sizes) - 1))
        section = document.sections[0]
        for shape, (width, height) in zip(document.inline_shapes, expected_sizes):
            self.assertAlmostEqual(shape.width / shape.height, width / height, places=5)
            self.assertLessEqual(shape.width, section.page_width - section.left_margin - section.right_margin)
            self.assertLess(shape.height, section.page_height - section.top_margin - section.bottom_margin)

    def test_individual_png_is_returned_without_modification(self):
        artifact = export_figure(self.figures, 1, 'png')
        self.assert_artifact(artifact, 'figure-002.png', 'image/png')
        self.assertIs(artifact['data'], self.figures[1]['data'])

    def test_individual_pdf_contains_selected_chart(self):
        artifact = export_figure(self.figures, 1, 'pdf')
        self.assert_artifact(artifact, 'figure-002.pdf', 'application/pdf')
        self.inspect_pdf(artifact, [self.sizes[1]])

    def test_individual_docx_contains_selected_chart(self):
        artifact = export_figure(self.figures, 1, 'docx')
        self.assert_artifact(artifact, 'figure-002.docx',
                             'application/vnd.openxmlformats-officedocument.wordprocessingml.document')
        self.inspect_docx(artifact, [self.sizes[1]])
        with ZipFile(io.BytesIO(artifact['data'])) as archive:
            image = next(name for name in archive.namelist() if name.startswith('word/media/'))
            self.assertEqual(archive.read(image), self.figures[1]['data'])

    def test_combined_pdf_has_one_chart_per_page_in_input_order(self):
        artifact = export_figures(self.figures, 'pdf')
        self.assert_artifact(artifact, 'charts.pdf', 'application/pdf')
        self.inspect_pdf(artifact, self.sizes)

    def test_combined_docx_has_one_chart_per_page_in_input_order(self):
        artifact = export_figures(self.figures, 'docx')
        self.assert_artifact(artifact, 'charts.docx',
                             'application/vnd.openxmlformats-officedocument.wordprocessingml.document')
        self.inspect_docx(artifact, self.sizes)

    def test_pdf_page_is_tight_to_image_and_bounded_by_a4(self):
        output = io.BytesIO()
        with Image.new('RGB', (1600, 800), 'white') as image:
            image.save(output, format='PNG')
        artifact = export_figure([{'data': output.getvalue()}], format='pdf')
        reader = PdfReader(io.BytesIO(artifact['data']), strict=True)
        page = reader.pages[0]
        self.assertAlmostEqual(float(page.mediabox.width / page.mediabox.height), 2)
        self.assertLessEqual(float(page.mediabox.width), 297 / 25.4 * 72 + 0.001)
        self.assertLessEqual(float(page.mediabox.height), 210 / 25.4 * 72 + 0.001)

    def test_python_source_export_preserves_text_exactly(self):
        source = '# Signal π\r\n\r\n  x = 1;  \r\n'
        artifact = export_python(source)
        self.assert_artifact(artifact, 'generated.py', 'text/x-python; charset=utf-8')
        self.assertEqual(artifact['data'], source.encode('utf-8'))

    def test_python_source_is_never_executed_or_parsed(self):
        for source in ('raise RuntimeError("must not execute")', 'def invalid('):
            with self.subTest(source=source):
                self.assertEqual(export_python(source)['data'], source.encode('utf-8'))

    def test_matlab_source_export_preserves_text_exactly(self):
        source = '% Signal π\r\n\r\n  x = [1,\t2];  \n% trailing spaces  \r\n'
        artifact = export_matlab(source)
        self.assert_artifact(artifact, 'generated.m', 'text/x-matlab; charset=utf-8')
        self.assertEqual(artifact['data'], source.encode('utf-8'))
        self.assertEqual(export_matlab('unformatted MATLAB (')['data'], b'unformatted MATLAB (')

    def test_invalid_matlab_source_export(self):
        for source in ('', ' \r\n\t', '\ud800'):
            with self.subTest(source=repr(source)), self.assertRaises(ValueError):
                export_matlab(source)
        with self.assertRaises(TypeError):
            export_matlab(None)

    def test_invalid_figure_indices(self):
        for index in (-1, len(self.figures), 100):
            with self.subTest(index=index), self.assertRaises(IndexError):
                export_figure(self.figures, index)
        for index in (True, 0.5, '0', None):
            with self.subTest(index=index), self.assertRaises(TypeError):
                export_figure(self.figures, index)

    def test_empty_figure_collections(self):
        for figures in (None, [], ()):
            for export in (export_figure, export_figures):
                with self.subTest(figures=figures, export=export.__name__), self.assertRaises(ValueError):
                    export(figures)

    def test_invalid_image_data_is_rejected_in_every_format(self):
        jpeg = io.BytesIO()
        with Image.new('RGB', (10, 10)) as image:
            image.save(jpeg, format='JPEG')
        data_values = (b'', b'not an image', self.figures[0]['data'][:-20], jpeg.getvalue(), None)
        for data in data_values:
            for format in ('png', 'pdf', 'docx'):
                with self.subTest(format=format, data_length=len(data) if data else 0):
                    with self.assertRaises(ValueError):
                        export_figure([{'data': data}], format=format)

    def test_invalid_later_figure_does_not_return_a_partial_document(self):
        figures = [self.figures[0], {'data': b'invalid'}]
        for format in ('pdf', 'docx'):
            with self.subTest(format=format), self.assertRaises(ValueError):
                export_figures(figures, format)

    def test_empty_python_source(self):
        for source in ('', ' \r\n\t'):
            with self.subTest(source=source), self.assertRaises(ValueError):
                export_python(source)
        with self.assertRaises(TypeError):
            export_python(None)

    def test_unsupported_formats(self):
        for format in ('csv', 'svg', 'py', '', 'jpeg'):
            with self.subTest(format=format), self.assertRaises(ValueError):
                export_figure(self.figures, format=format)
        for format in ('png', 'csv', 'py', ''):
            with self.subTest(format=format), self.assertRaises(ValueError):
                export_figures(self.figures, format=format)

    def test_export_does_not_mutate_input_artifacts(self):
        original = [dict(figure) for figure in self.figures]
        export_figures(self.figures, 'pdf')
        export_figures(self.figures, 'docx')
        self.assertEqual(self.figures, original)


class WorkflowTests(TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        override = override_settings(EXECUTION_ARTIFACT_ROOT=Path(self.temporary.name), ARTIFACT_TTL_SECONDS=900)
        override.enable()
        self.addCleanup(override.disable)
        translated = patch('core.workflow.translate_matlab')
        executed = patch('core.workflow.execute_python')
        self.translate = translated.start()
        self.execute = executed.start()
        self.addCleanup(translated.stop)
        self.addCleanup(executed.stop)
        self.translate.return_value = {
            'success': True, 'python_code': 'print("DSP output")\n',
            'warnings': ['Indexing was converted to zero-based.'], 'error': None,
        }
        self.figures = []
        for size in ((80, 40), (40, 80)):
            output = io.BytesIO()
            with Image.new('RGB', size, 'white') as image:
                image.save(output, format='PNG')
            self.figures.append({'name': 'figure.png', 'content_type': 'image/png', 'data': output.getvalue()})
        self.execute.return_value = {
            'success': True, 'figures': self.figures, 'stdout': 'DSP output\n',
            'stderr': '', 'error': None, 'execution_time': 0.2,
        }
        self.client.get(reverse('core:home'))

    def post(self, data=None, client=None, **kwargs):
        return (client or self.client).post(
            reverse('core:run'), data if data is not None else {'matlab_code': 'x = 1;'},
            HTTP_ACCEPT='application/json', **kwargs,
        )

    def content(self, response):
        data = b''.join(response.streaming_content) if response.streaming else response.content
        response.close()
        return data

    def test_success_runs_services_in_order_and_stores_only_private_files(self):
        with self.assertLogs('core.workflow', level='INFO') as logs:
            response = self.post()
        result = response.json()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(result['stage'], 'complete')
        self.translate.assert_called_once_with('x = 1;', correlation_id=ANY)
        self.execute.assert_called_once_with('print("DSP output")\n')
        execution, completed = _diagnostics(logs)
        self.assertEqual(execution['event'], 'workflow.execution_started')
        self.assertEqual(completed['event'], 'workflow.completed')
        self.assertEqual(completed['stage'], 'complete')
        self.assertIs(completed['success'], True)
        self.assertEqual(completed['figure_count'], 2)
        self.assertEqual(execution['correlation_id'], completed['correlation_id'])
        self.assertEqual(completed['correlation_id'], self.translate.call_args.kwargs['correlation_id'].hex)
        self.assertNotIn(completed['correlation_id'], response.content.decode())
        self.assertNotIn('DSP output', str(logs.output))
        self.assertEqual(result['stdout'], 'DSP output\n')
        self.assertEqual(result['warnings'], self.translate.return_value['warnings'])
        self.assertEqual(len(result['figures']), 2)
        self.assertNotIn('data', result['figures'][0])
        self.assertNotIn('owner', result)
        session = self.client.session
        self.assertEqual(set(session.keys()), {'plottwist_owner', 'plottwist_last_run'})
        metadata = artifacts.load_result(result['execution_id'], session['plottwist_owner'])
        self.assertEqual(metadata['python_code'], self.translate.return_value['python_code'])
        self.assertEqual(artifacts.read_figure(metadata, 0)['data'], self.figures[0]['data'])
        home = self.client.get(reverse('core:home'))
        self.assertContains(home, 'Download Python')
        self.assertContains(home, 'Download MATLAB')
        self.assertContains(home, 'Combined PDF')
        self.assertContains(home, 'Combined DOCX')
        self.assertContains(home, 'Figure 2')
        self.assertContains(home, 'Translation warnings')
        self.assertContains(home, 'Execution output')
        self.assertContains(home, 'type="submit"')
        self.assertContains(home, 'action="/run/"')
        self.assertContains(home, 'id="python-code"')
        self.assertNotContains(home, '<textarea id="python-code"')
        self.assertIn(result['execution_id'], result['html'])

    def test_matlab_download_preserves_submitted_source_and_headers(self):
        source = '% Signal π\r\n\r\n  x = [1,\t2];  \n% trailing spaces  \r\n'
        result = self.post({'matlab_code': source}).json()
        url = reverse('core:download_matlab', args=[result['execution_id']])
        self.assertEqual(resolve(url).view_name, 'core:download_matlab')
        self.assertEqual(result['matlab_download_url'], url)
        self.assertNotIn('matlab_code', result)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'text/x-matlab; charset=utf-8')
        self.assertEqual(response['Content-Disposition'], 'attachment; filename="generated.m"')
        self.assertEqual(response['Cache-Control'], 'private, no-store')
        self.assertEqual(self.content(response), source.encode('utf-8'))
        self.translate.assert_called_once_with(source, correlation_id=ANY)
        metadata = artifacts.load_result(result['execution_id'], self.client.session['plottwist_owner'])
        self.assertEqual(metadata['matlab_code'], source)
        self.assertEqual(self.client.get(reverse('core:home')).context['matlab_code'], source)
        self.execute.assert_called_once()

    def test_matlab_download_is_private_and_expires_with_its_artifact(self):
        from uuid import uuid4
        result = self.post().json()
        url = result['matlab_download_url']
        other = Client()
        self.assertEqual(other.get(url).status_code, 404)
        other.get(reverse('core:home'))
        self.assertEqual(other.get(url).status_code, 404)
        self.assertEqual(self.client.get(reverse('core:download_matlab', args=[uuid4()])).status_code, 404)
        with patch('core.artifacts.time.time', return_value=time.time() + 901):
            self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(os.listdir(self.temporary.name), ['.run-locks.guard'])
        self.assertEqual(self.client.get(reverse('core:home')).status_code, 200)
        self.assertNotIn('plottwist_last_run', self.client.session)

    def test_matlab_and_python_downloads_remain_attached_to_their_own_run(self):
        first = self.post({'matlab_code': '  x = 1;  \r\n'}).json()
        self.translate.return_value['python_code'] = 'print("second run")\n'
        second = self.post({'matlab_code': '% second\nx = 2;\n'}).json()
        self.assertNotEqual(first['execution_id'], second['execution_id'])
        for result, source in ((first, '  x = 1;  \r\n'), (second, '% second\nx = 2;\n')):
            self.assertEqual(self.content(self.client.get(result['matlab_download_url'])), source.encode())
            python = self.client.get(reverse('core:download_python', args=[result['execution_id']]))
            self.assertEqual(self.content(python), result['python_code'].encode())

    def test_source_downloads_survive_execution_failure_without_figures(self):
        self.execute.return_value.update(success=False, figures=[], error='ValueError: DSP failed')
        result = self.post({'matlab_code': 'invalid_dsp(x);\r\n'}).json()
        self.assertEqual(result['stage'], 'execution')
        self.assertEqual(self.content(self.client.get(result['matlab_download_url'])), b'invalid_dsp(x);\r\n')
        python = self.client.get(reverse('core:download_python', args=[result['execution_id']]))
        self.assertEqual(self.content(python), result['python_code'].encode())

    def test_figure_checkboxes_default_to_the_entire_stored_collection(self):
        result = self.post().json()
        for index in range(len(self.figures)):
            self.assertIn(f'type="checkbox" name="indices" value="{index}" checked', result['html'])
        self.assertIn('name="selection" value="1"', result['html'])
        self.assertIn('Select all', result['html'])
        self.assertIn('Clear selection', result['html'])
        self.execute.return_value['figures'] = self.figures[:1]
        replacement = self.post().json()
        self.assertIn('type="checkbox" name="indices" value="0" checked', replacement['html'])
        self.assertNotIn('id="figure-select-1"', replacement['html'])

    def test_translation_failure_prevents_execution(self):
        self.translate.return_value.update(success=False, python_code='', error='Translation is unavailable.')
        response = self.post()
        self.assertEqual(response.status_code, 502)
        result = response.json()
        self.assertEqual(result['stage'], 'translation')
        self.assertIn('Translation failed', result['html'])
        self.execute.assert_not_called()
        self.assertIsNone(result['execution_id'])

    def test_model_explanation_that_mentions_timeout_is_a_translation_failure(self):
        warning = 'The MATLAB script checks whether a read timed out, which is unsupported.'
        self.translate.return_value.update(
            success=False, python_code='', error=f'No Python code was generated. {warning}',
            warnings=[warning],
        )
        response = self.post()
        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.json()['error_code'], 'translation_failed')
        self.assertIn(warning, response.json()['error'])
        self.execute.assert_not_called()

    def test_execution_failure_preserves_code_and_translation_warnings(self):
        self.execute.return_value.update(
            success=False, error='ValueError: DSP failed',
            stderr='Traceback\nFile "C:\\private\\runner.py"\nValueError: DSP failed',
        )
        result = self.post().json()
        self.assertEqual(result['stage'], 'execution')
        self.assertEqual(result['python_code'], self.translate.return_value['python_code'])
        self.assertEqual(result['warnings'], self.translate.return_value['warnings'])
        self.assertIn('Execution failed', result['html'])
        self.assertIn('Download Python', result['html'])
        self.assertNotIn('C:\\private', json.dumps(result))
        self.assertEqual(result['stderr'], '')
        response = self.client.get(reverse('core:download_python', args=[result['execution_id']]))
        self.assertEqual(self.content(response), result['python_code'].encode())

    @override_settings(
        GROQ_API_KEY='workflow-groq-fixture',
        GROQ_MODEL='openai/gpt-oss-120b',
        GROQ_RESPONSE_FORMAT='json_schema',
        GROQ_TIMEOUT_SECONDS='12.5',
        GROQ_MAX_COMPLETION_TOKENS='8192',
        EXECUTION_TIMEOUT_SECONDS='60',
    )
    def test_run_correlates_translation_and_execution_outcomes(self):
        source = 'private_matlab_signal = 1;'
        code = 'print("private_execution_output")\nraise ValueError("private_execution_error")\n'
        self.translate.side_effect = translate_matlab
        self.execute.side_effect = execute_python
        with patch('core.translation.Groq') as groq:
            create = groq.return_value.__enter__.return_value.chat.completions.create
            create.return_value = SimpleNamespace(choices=[SimpleNamespace(
                finish_reason='stop', message=SimpleNamespace(
                    content=json.dumps({'python_code': code, 'warnings': []}),
                ),
            )])
            with self.assertLogs('core', level='INFO') as execution_logs:
                response = self.post({'matlab_code': source})

            failed_generation = 'private_failed_generation'
            request = httpx.Request('POST', 'https://api.groq.com/openai/v1/chat/completions')
            create.side_effect = BadRequestError(
                'private exception', response=httpx.Response(400, request=request),
                body={'error': {'code': 'json_validate_failed', 'failed_generation': failed_generation}},
            )
            with (
                override_settings(DEBUG=True),
                patch('sys.stderr', new_callable=io.StringIO) as stderr,
                self.assertLogs('core', level='INFO') as translation_logs,
            ):
                rejected = self.post({'matlab_code': source})

        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()['python_code'], code)
        self.assertIn('private_execution_error', response.json()['error'])
        self.assertEqual(rejected.status_code, 502)
        self.assertNotIn(failed_generation, stderr.getvalue())
        self.assertNotIn(failed_generation, rejected.content.decode())
        self.execute.assert_called_once_with(code)
        execution = {entry['event']: entry for entry in _diagnostics(execution_logs)}
        translation = {entry['event']: entry for entry in _diagnostics(translation_logs)}
        self.assertIs(execution['translation.completed']['success'], True)
        self.assertIn('workflow.execution_started', execution)
        self.assertEqual(execution['workflow.completed']['stage'], 'execution')
        self.assertEqual(execution['workflow.completed']['error_code'], 'execution_failed')
        self.assertIs(execution['workflow.completed']['success'], False)
        self.assertIs(translation['translation.completed']['success'], False)
        self.assertNotIn('workflow.execution_started', translation)
        self.assertEqual(translation['workflow.completed']['stage'], 'translation')
        self.assertEqual(translation['workflow.completed']['error_code'], 'translation_failed')
        for events, run_response in ((execution, response), (translation, rejected)):
            correlation_id = events['workflow.completed']['correlation_id']
            self.assertEqual({entry['correlation_id'] for entry in events.values()}, {correlation_id})
            self.assertNotIn(correlation_id, run_response.content.decode())
        self.assertNotEqual(
            execution['workflow.completed']['correlation_id'], translation['workflow.completed']['correlation_id'],
        )
        self.assertNotIn('json_validate_failed', rejected.content.decode())
        for sensitive in (
            'private_matlab_signal', 'private_execution_output', 'private_execution_error',
            'workflow-groq-fixture', 'private exception', failed_generation,
        ):
            self.assertNotIn(sensitive, str(execution_logs.output + translation_logs.output))

    @override_settings(
        GROQ_API_KEY='workflow-groq-fixture',
        GROQ_MODEL='test-model',
        GROQ_RESPONSE_FORMAT='json_schema',
        GROQ_TIMEOUT_SECONDS='12.5',
        GROQ_MAX_COMPLETION_TOKENS='8192',
        EXECUTION_TIMEOUT_SECONDS='60',
    )
    def test_run_executes_and_exports_corrected_python(self):
        original = (
            'import matplotlib.pyplot as plt\n'
            'plt.stem([0, 1], [2, 3], use_line_collection=True)\n'
            'fig, ax = plt.subplots()\n'
            'ax.stem([0, 1], [2, 3], use_line_collection=False, linefmt="r-")\n'
        )
        expected = (
            'import matplotlib.pyplot as plt\n'
            'plt.stem([0, 1], [2, 3])\n'
            'fig, ax = plt.subplots()\n'
            'ax.stem([0, 1], [2, 3], linefmt="r-")\n'
        )
        self.translate.side_effect = translate_matlab
        self.execute.side_effect = execute_python
        with patch('core.translation.Groq') as groq:
            create = groq.return_value.__enter__.return_value.chat.completions.create
            create.return_value = SimpleNamespace(choices=[SimpleNamespace(
                finish_reason='stop', message=SimpleNamespace(
                    content=json.dumps({'python_code': original, 'warnings': []}),
                ),
            )])
            response = self.post()

        result = response.json()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(result['python_code'], expected)
        self.assertEqual(len(result['figures']), 2)
        self.assertNotIn('use_line_collection', result['html'])
        self.execute.assert_called_once_with(expected)
        download = self.client.get(reverse('core:download_python', args=[result['execution_id']]))
        self.assertEqual(self.content(download), expected.encode('utf-8'))

    def test_success_without_figures_is_not_an_error(self):
        self.execute.return_value['figures'] = []
        result = self.post().json()
        self.assertTrue(result['success'])
        self.assertEqual(result['figures'], [])
        self.assertIn('Execution completed without figures', result['html'])
        self.assertNotIn('Combined PDF', result['html'])

    def test_invalid_empty_oversized_and_malformed_requests_do_not_translate(self):
        for source, status in (('', 400), ('   ', 400), (None, 400), ('x' * (MAX_SOURCE_BYTES + 1), 413)):
            with self.subTest(status=status, size=len(source) if source else 0):
                response = self.post(json.dumps({'matlab_code': source}), content_type='application/json')
                self.assertEqual(response.status_code, status)
                self.assertEqual(response.json()['stage'], 'validation')
        for data in ('{', '[]', 'null'):
            self.assertEqual(self.post(data, content_type='application/json').status_code, 400)
        self.assertEqual(self.post('x=1', content_type='text/plain').status_code, 415)
        self.assertEqual(self.client.get(reverse('core:run')).status_code, 405)
        self.translate.assert_not_called()

    def test_duplicate_request_is_rejected_while_session_lock_is_held(self):
        owner = self.client.session['plottwist_owner']
        with artifacts.run_lock(owner):
            lock = next(Path(self.temporary.name).glob('*.run-lock'))
            old_time = time.time() - artifacts._legacy_lock_lifetime() - 1
            os.utime(lock, (old_time, old_time))
            self.assertEqual(artifacts.cleanup_expired(), 0)
            self.assertTrue(lock.exists())
            response = self.post()
            self.assertEqual(response.status_code, 409)
            self.assertEqual(response.json()['error_code'], 'busy')
        self.assertFalse(lock.exists())
        self.translate.assert_not_called()

    def test_run_reclaims_a_lock_left_by_a_worker_exit(self):
        owner = self.client.session['plottwist_owner']
        script = textwrap.dedent('''
            import os
            from pathlib import Path
            import sys

            from django.conf import settings

            settings.configure(EXECUTION_ARTIFACT_ROOT=Path(sys.argv[1]), ARTIFACT_TTL_SECONDS=900)
            from core.artifacts import run_lock

            with run_lock(sys.argv[2]):
                os._exit(0)
        ''')
        subprocess.run([sys.executable, '-c', script, self.temporary.name, owner], check=True, timeout=15)
        lock = next(Path(self.temporary.name).glob('*.run-lock'))

        response = self.post()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['stage'], 'complete')
        self.assertFalse(lock.exists())
        self.translate.assert_called_once()

    def test_legacy_run_lock_is_honored_until_expiry(self):
        owner = self.client.session['plottwist_owner']
        lock = Path(self.temporary.name) / f'{artifacts._owner_hash(owner)}.lock'
        lock.write_text('a' * 32)
        response = self.post()
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()['error_code'], 'busy')
        self.translate.assert_not_called()

        old_time = time.time() - artifacts._legacy_lock_lifetime() - 1
        os.utime(lock, (old_time, old_time))
        self.assertEqual(self.post().status_code, 200)
        self.assertFalse(lock.exists())

    def test_all_individual_download_formats_and_headers(self):
        result = self.post().json()
        types = {
            'png': 'image/png', 'pdf': 'application/pdf',
            'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        }
        for format, content_type in types.items():
            with self.subTest(format=format):
                response = self.client.get(reverse('core:download_figure', args=[result['execution_id'], 1, format]))
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response['Content-Type'], content_type)
                self.assertIn('attachment; filename="figure-002.' + format + '"', response['Content-Disposition'])
                data = self.content(response)
                if format == 'png':
                    self.assertEqual(data, self.figures[1]['data'])
                elif format == 'pdf':
                    self.assertEqual(len(PdfReader(io.BytesIO(data)).pages), 1)
                else:
                    self.assertEqual(len(Document(io.BytesIO(data)).inline_shapes), 1)

    def test_combined_download_formats(self):
        result = self.post().json()
        for format in ('pdf', 'docx'):
            response = self.client.get(reverse('core:download_figures', args=[result['execution_id'], format]))
            self.assertEqual(response.status_code, 200)
            self.assertIn(f'filename="charts.{format}"', response['Content-Disposition'])
            data = self.content(response)
            if format == 'pdf':
                self.assertEqual(len(PdfReader(io.BytesIO(data)).pages), 2)
            else:
                self.assertEqual(len(Document(io.BytesIO(data)).inline_shapes), 2)

    def test_selected_subsets_preserve_original_order_in_combined_documents(self):
        for size in ((90, 30), (50, 100), (60, 60)):
            output = io.BytesIO()
            with Image.new('RGB', size, 'white') as image:
                image.save(output, format='PNG')
            self.figures.append({'name': 'figure.png', 'content_type': 'image/png', 'data': output.getvalue()})
        result = self.post().json()
        metadata = artifacts.load_result(result['execution_id'], self.client.session['plottwist_owner'])
        directory = Path(self.temporary.name) / result['execution_id'].replace('-', '')
        original_files = {path.name: path.read_bytes() for path in directory.iterdir()}
        for format in ('pdf', 'docx'):
            for submitted, expected in ((['4', '0', '2'], [0, 2, 4]), (['3'], [3])):
                with self.subTest(format=format, indices=submitted):
                    response = self.client.get(
                        reverse('core:download_figures', args=[result['execution_id'], format]),
                        {'selection': '1', 'indices': submitted},
                    )
                    self.assertEqual(response.status_code, 200)
                    data = self.content(response)
                    if format == 'pdf':
                        pages = PdfReader(io.BytesIO(data), strict=True).pages
                        sizes = []
                        for page in pages:
                            drawn = [args[0] for args, op in page.get_contents().operations if op == b'Do']
                            self.assertEqual(len(drawn), 1)
                            image = page['/Resources']['/XObject'][drawn[0]].get_object()
                            sizes.append((image['/Width'], image['/Height']))
                        expected_sizes = [Image.open(io.BytesIO(self.figures[i]['data'])).size for i in expected]
                        self.assertEqual(sizes, expected_sizes)
                    else:
                        document = Document(io.BytesIO(data))
                        images = [document.part.related_parts[shape._inline.xpath('.//a:blip/@r:embed')[0]].blob
                                  for shape in document.inline_shapes]
                        self.assertEqual(images, [self.figures[i]['data'] for i in expected])
        self.assertEqual(artifacts.load_result(result['execution_id'], self.client.session['plottwist_owner']), metadata)
        self.assertEqual({path.name: path.read_bytes() for path in directory.iterdir()}, original_files)
        for index, figure in enumerate(self.figures):
            response = self.client.get(reverse('core:download_figure', args=[result['execution_id'], index, 'png']))
            self.assertEqual(self.content(response), figure['data'])
        self.translate.assert_called_once()
        self.execute.assert_called_once()

    def test_explicit_full_selection_exports_all_figures(self):
        result = self.post().json()
        for format in ('pdf', 'docx'):
            response = self.client.get(
                reverse('core:download_figures', args=[result['execution_id'], format]),
                {'selection': '1', 'indices': ['1', '0']},
            )
            self.assertEqual(response.status_code, 200)
            data = self.content(response)
            if format == 'pdf':
                self.assertEqual(len(PdfReader(io.BytesIO(data)).pages), 2)
            else:
                self.assertEqual(len(Document(io.BytesIO(data)).inline_shapes), 2)

    def test_invalid_combined_selections_are_rejected_before_reading_figures(self):
        result = self.post().json()
        selections = ([], [''], ['0', '0'], ['bad'], ['0,1'], ['[0,1]'], ['0.5'],
                      ['-1'], ['2'], ['99'], [' 0'], ['+1'], ['1e0'], ['٠'], ['00'], ['9' * 5000])
        with patch('core.views.artifacts.read_figure') as read:
            for format in ('pdf', 'docx'):
                url = reverse('core:download_figures', args=[result['execution_id'], format])
                for indices in selections:
                    with self.subTest(format=format, indices=indices):
                        response = self.client.get(url, {'selection': '1', 'indices': indices})
                        self.assertEqual(response.status_code, 400)
                        if not indices:
                            self.assertIn('at least one figure', response.json()['error'])
                self.assertEqual(self.client.get(url, {'indices': ''}).status_code, 400)
            read.assert_not_called()
        self.translate.assert_called_once()
        self.execute.assert_called_once()

    def test_selected_combined_exports_enforce_ownership_before_selection_validation(self):
        result = self.post().json()
        other = Client()
        other.get(reverse('core:home'))
        for format in ('pdf', 'docx'):
            url = reverse('core:download_figures', args=[result['execution_id'], format])
            for indices in (['1'], ['bad'], []):
                self.assertEqual(other.get(url, {'selection': '1', 'indices': indices}).status_code, 404)

    def test_expired_selected_combined_exports_remove_the_whole_run(self):
        for format in ('pdf', 'docx'):
            result = self.post().json()
            with patch('core.artifacts.time.time', return_value=time.time() + 901):
                response = self.client.get(
                    reverse('core:download_figures', args=[result['execution_id'], format]),
                    {'selection': '1', 'indices': ['0']},
                )
                self.assertEqual(response.status_code, 404)
            self.assertEqual(os.listdir(self.temporary.name), ['.run-locks.guard'])

    def test_figures_and_exports_are_session_private(self):
        result = self.post().json()
        other = Client()
        other.get(reverse('core:home'))
        urls = [
            reverse('core:figure', args=[result['execution_id'], 0]),
            reverse('core:download_python', args=[result['execution_id']]),
            reverse('core:download_matlab', args=[result['execution_id']]),
            reverse('core:download_figure', args=[result['execution_id'], 0, 'png']),
            reverse('core:download_figures', args=[result['execution_id'], 'pdf']),
        ]
        for url in urls:
            self.assertEqual(other.get(url).status_code, 404)
        image = self.client.get(urls[0])
        self.assertEqual(image['Cache-Control'], 'private, no-store')
        self.assertEqual(self.content(image), self.figures[0]['data'])

    def test_expired_missing_and_invalid_indices(self):
        from uuid import uuid4
        result = self.post().json()
        self.assertEqual(self.client.get(reverse('core:figure', args=[uuid4(), 0])).status_code, 404)
        self.assertEqual(self.client.get(reverse('core:figure', args=[result['execution_id'], 99])).status_code, 404)
        self.assertEqual(self.client.get(reverse('core:download_figure', args=[result['execution_id'], 99, 'png'])).status_code, 404)
        future = time.time() + 901
        with patch('core.artifacts.time.time', return_value=future):
            response = self.client.get(reverse('core:download_python', args=[result['execution_id']]))
            self.assertEqual(response.status_code, 404)
        self.assertEqual(os.listdir(self.temporary.name), ['.run-locks.guard'])

    def test_export_errors_are_safe(self):
        result = self.post().json()
        url = reverse('core:download_figure', args=[result['execution_id'], 0, 'pdf'])
        with patch('core.views.exports.export_figure', side_effect=RuntimeError('C:\\private\\secret')):
            response = self.client.get(url)
        self.assertEqual(response.status_code, 500)
        self.assertNotIn('secret', response.json()['error'])
        self.assertEqual(self.client.get(reverse('core:download_figures', args=[result['execution_id'], 'csv'])).status_code, 400)

    def test_csrf_is_required(self):
        client = Client(enforce_csrf_checks=True)
        client.get(reverse('core:home'))
        self.assertEqual(self.post(client=client).status_code, 403)
        self.translate.assert_not_called()
        response = self.post(client=client, HTTP_X_CSRFTOKEN=client.cookies['csrftoken'].value)
        self.assertEqual(response.status_code, 200)

    def test_private_diagnostics_and_code_html_are_not_executed(self):
        self.translate.return_value['python_code'] = 'print("</code><script>alert(1)</script>")'
        self.execute.return_value.update(stdout='GROQ_API_KEY=not-for-the-browser\nDSP output',
                                         stderr='C:\\private\\library.py: warning')
        result = self.post().json()
        self.assertNotIn('not-for-the-browser', result['html'])
        self.assertNotIn('C:\\private', result['html'])
        self.assertNotIn('<script>alert(1)</script>', result['html'])
        self.assertIn('&lt;script&gt;', result['html'])

    def test_abandoned_artifacts_are_cleaned_without_following_client_paths(self):
        result = self.post().json()
        owner = self.client.session['plottwist_owner']
        with self.assertRaises(FileNotFoundError):
            artifacts.load_result('../outside', owner)
        with patch('core.artifacts.time.time', return_value=time.time() + 901):
            self.assertEqual(artifacts.cleanup_expired(), 1)
        self.assertEqual(os.listdir(self.temporary.name), ['.run-locks.guard'])

    def test_timeouts_and_unexpected_service_errors_keep_the_correct_stage(self):
        self.translate.return_value.update(success=False, error='Translation timed out.', python_code='')
        response = self.post()
        self.assertEqual(response.status_code, 504)
        self.assertEqual(response.json()['stage'], 'translation')
        self.execute.assert_not_called()
        self.translate.side_effect = RuntimeError('private provider details')
        result = self.post().json()
        self.assertEqual(result['stage'], 'translation')
        self.assertNotIn('private provider details', result['error'])

    def test_execution_timeout_and_unexpected_failure_preserve_source(self):
        self.execute.return_value.update(success=False, error='Python execution exceeded the timeout.')
        response = self.post()
        self.assertEqual(response.status_code, 504)
        self.assertEqual(response.json()['stage'], 'execution')
        self.assertEqual(response.json()['python_code'], self.translate.return_value['python_code'])
        self.execute.side_effect = RuntimeError('private execution details')
        with self.assertLogs('core.workflow', level='INFO') as logs:
            result = self.post().json()
        self.assertEqual(result['stage'], 'execution')
        self.assertIn('Download Python', result['html'])
        self.assertNotIn('private execution details', result['error'])
        _, failure, completed = _diagnostics(logs)
        self.assertEqual(failure['event'], 'workflow.service_error')
        self.assertEqual(failure['stage'], 'execution')
        self.assertEqual(failure['exception_class'], 'RuntimeError')
        self.assertTrue(failure['stack'])
        self.assertEqual(failure['correlation_id'], completed['correlation_id'])
        self.assertNotIn('private execution details', str(logs.output))

    def test_storage_failure_does_not_misrepresent_translation_or_drop_code(self):
        with patch('core.views.artifacts.save_result', side_effect=FileExistsError('private filesystem')):
            response = self.post()
        self.assertEqual(response.status_code, 503)
        result = response.json()
        self.assertEqual(result['stage'], 'storage')
        self.assertEqual(result['python_code'], self.translate.return_value['python_code'])
        self.assertEqual(result['warnings'], self.translate.return_value['warnings'])
        self.assertNotIn('private filesystem', result['error'])
