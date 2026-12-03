import textwrap

from django.test import SimpleTestCase

from .python_post_processor import PythonPostProcessor


class PythonPostProcessorTests(SimpleTestCase):
    def test_removes_literal_keyword_from_resolved_stem_calls(self):
        processor = PythonPostProcessor()
        for setup, call, expected in (
            ('import matplotlib.pyplot as plt', 'plt.stem(n, x, use_line_collection=True)', 'plt.stem(n, x)'),
            ('from matplotlib import pyplot as plot',
             'plot.stem(n, x, use_line_collection=False, label="samples")', 'plot.stem(n, x, label="samples")'),
            ('from matplotlib.pyplot import stem', 'stem(n, x, use_line_collection=True)', 'stem(n, x)'),
            ('from matplotlib.pyplot import stem as draw',
             'draw(use_line_collection=False, *samples, bottom=0)', 'draw(*samples, bottom=0)'),
            ('import matplotlib.pyplot as plt\nfig, ax = plt.subplots()',
             'ax.stem(n, x, use_line_collection=False)', 'ax.stem(n, x)'),
            ('import matplotlib.pyplot as plt\nfig, axes = plt.subplots(1, 2)',
             'axes[0].stem(n, x, use_line_collection=True,)', 'axes[0].stem(n, x,)'),
            ('import matplotlib.pyplot',
             'matplotlib.pyplot.gcf().add_subplot(111).stem(n, x, use_line_collection=True)',
             'matplotlib.pyplot.gcf().add_subplot(111).stem(n, x)'),
            ('from matplotlib.axes import Axes as Axis',
             'Axis.stem(ax, n, x, use_line_collection=False)', 'Axis.stem(ax, n, x)'),
        ):
            with self.subTest(call=call):
                source = f'{setup}\n{call}\n'
                result = processor.process(source)
                self.assertEqual(result, f'{setup}\n{expected}\n')
                compile(result, '<processed>', 'exec')

    def test_preserves_comments_line_endings_and_remaining_source(self):
        original = textwrap.dedent('''\
            import matplotlib.pyplot as plt

            note = "use_line_collection=True"
            # use_line_collection is mentioned here
            plt.stem(
                n, x,  # positional args
                use_line_collection=(  # keep this comment
                    True  # use_line_collection was enabled
                ),
                markerfmt="ro",
                label="use_line_collection",
            )
            plt.stem("μ", use_line_collection=False)  # keep the inline comment
        ''').replace('\n', '\r\n')
        expected = textwrap.dedent('''\
            import matplotlib.pyplot as plt

            note = "use_line_collection=True"
            # use_line_collection is mentioned here
            plt.stem(
                n, x,  # positional args
                # keep this comment
                    # use_line_collection was enabled
                markerfmt="ro",
                label="use_line_collection",
            )
            plt.stem("μ")  # keep the inline comment
        ''').replace('\n', '\r\n')

        processed = PythonPostProcessor().process(original)

        self.assertEqual(processed, expected)
        compile(processed, '<processed>', 'exec')

    def test_preserves_calls_without_a_safe_match(self):
        source = textwrap.dedent('''\
            import matplotlib.pyplot as plt
            from matplotlib.pyplot import stem
            from other_package import stem as maybe_stem

            def draw(stem):
                return stem(use_line_collection=True)

            if choose_matplotlib:
                from matplotlib.pyplot import stem as maybe_stem

            maybe_stem(use_line_collection=False)
            other.stem(use_line_collection=True)
            plt.plot(n, x, use_line_collection=True)
            plt.stem(n, x, use_line_collection=compute_flag())
            plt.stem(n, x, **{"use_line_collection": True})
            results = [stem(use_line_collection=True) for stem in other_renderers]
            with other_renderer() as stem:
                stem(use_line_collection=True)
            plt.stem(n, x, label="existing call")
            plt.stem = custom_stem
            plt.stem(n, x, use_line_collection=True)
        ''')

        self.assertEqual(PythonPostProcessor().process(source), source)

    def test_token_removal_rules_are_configurable(self):
        source = 'from plot_helpers import draw\ndraw(data, obsolete=True)\n'
        processor = PythonPostProcessor(token_removal_rules=(('obsolete', ('plot_helpers.draw',)),))

        self.assertEqual(PythonPostProcessor().process(source), source)
        self.assertEqual(processor.process(source), 'from plot_helpers import draw\ndraw(data)\n')

    def test_deferred_calls_require_a_stable_outer_binding(self):
        source = textwrap.dedent('''\
            import matplotlib.pyplot as plt
            from matplotlib.pyplot import stem as draw

            def render():
                plt.stem([1], use_line_collection=True)
                draw([1], use_line_collection=True)

            from other_package import stem as draw
            render()
        ''')
        expected = source.replace('plt.stem([1], use_line_collection=True)', 'plt.stem([1])', 1)

        self.assertEqual(PythonPostProcessor().process(source), expected)
