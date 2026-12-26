"""DSP laboratory selection, continuous-stream experiment, and navigation tests."""

from django.test import SimpleTestCase, TestCase
from django.urls import resolve, reverse


class LabsPageTests(SimpleTestCase):
    def test_labs_route_renders_the_first_continuous_stream_experiment(self):
        self.assertEqual(reverse("core:labs"), "/labs/")
        self.assertEqual(resolve("/labs/").view_name, "core:labs")

        response = self.client.get(reverse("core:labs"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "core/labs/index.html")
        self.assertContains(response, "DSP experiments")
        self.assertContains(response, "Continuous Signal Generation")
        self.assertContains(response, "Sampling and Quantization")
        self.assertContains(response, "Digital Low-Pass Filtering")
        self.assertEqual(response.content.decode().count('data-lab-choice="'), 3)
        self.assertContains(response, reverse("core:laboratory"))
        self.assertFalse(response.wsgi_request.session.modified)
        self.assertEqual(dict(response.cookies), {})

    def test_labs_page_supports_head_and_rejects_post(self):
        self.assertEqual(self.client.head(reverse("core:labs")).status_code, 200)
        self.assertEqual(self.client.post(reverse("core:labs")).status_code, 405)


class LabsWorkspaceTests(SimpleTestCase):
    def test_laboratory_route_renders_the_continuous_wasm_experiment(self):
        self.assertEqual(reverse("core:laboratory"), "/labs/laboratory/")
        self.assertEqual(resolve("/labs/laboratory/").view_name, "core:laboratory")

        response = self.client.get(reverse("core:laboratory"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "core/labs/workspace.html")
        self.assertTemplateUsed(response, "core/public/base.html")
        self.assertContains(response, "data-labs-workspace")
        self.assertContains(response, "wasm/dsp-engine")
        self.assertContains(response, "Start generation")
        self.assertContains(response, "Freeze signal")
        self.assertContains(response, "Original signal")
        self.assertContains(response, "Processed signal")
        self.assertNotContains(response, "integrated-dsp-lab.js")
        self.assertNotContains(response, "Generate a signal")

    def test_laboratory_page_is_read_only(self):
        self.assertEqual(self.client.head(reverse("core:laboratory")).status_code, 200)
        self.assertEqual(self.client.post(reverse("core:laboratory")).status_code, 405)


class WorkspaceLabsNavigationTests(TestCase):
    def test_labs_link_remains_in_the_existing_workspace_actions_panel(self):
        response = self.client.get(reverse("core:home"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="workspace-actions-panel"')
        self.assertContains(response, 'id="workspace-labs-link"')
        self.assertContains(response, f'href="{reverse("core:labs")}"')
        self.assertContains(response, "Labs")
