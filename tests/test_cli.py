"""Exercise the public CLI and filesystem without Docling, a GPU or model weights."""

import os
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from pdf2md_ocr import cli


def convert(pdf, **kwargs):
    """Stand in for OCR, making both the source and image mode observable."""
    contents = pdf.read_text()

    def save_as_markdown(path, *, image_mode):
        path.write_text(f"{image_mode}: {contents}")

    document = SimpleNamespace(save_as_markdown=save_as_markdown)
    return SimpleNamespace(status="success", document=document)


class CliTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.source = root / "input"
        self.source.mkdir()
        self.output = root / "output"
        self.pdf = self.source / "sample.pdf"
        self.pdf.write_text("original")
        self.text = self.output / "text/sample.md"
        self.images = self.output / "with-images/sample.md"

        self.enterContext(patch("platform.system", return_value="Darwin"))
        self.enterContext(patch("platform.machine", return_value="arm64"))
        modes = SimpleNamespace(PLACEHOLDER="placeholder", EMBEDDED="embedded")
        doc = SimpleNamespace(ImageRefMode=modes)
        self.enterContext(patch.dict(sys.modules, {"docling_core.types.doc": doc}))
        self.load = self.enterContext(patch.object(cli, "load_converter"))
        self.convert = self.load.return_value.convert
        self.convert.side_effect = convert

    def invoke(self, *args, source=None):
        argv = [
            "pdf2md-ocr",
            "--input",
            str(source or self.source),
            "--output",
            str(self.output),
            *args,
        ]
        self.stdout, self.stderr = StringIO(), StringIO()
        with (
            patch.object(sys, "argv", argv),
            redirect_stdout(self.stdout),
            redirect_stderr(self.stderr),
        ):
            try:
                return cli.main()
            except SystemExit as exc:
                return exc.code

    def test_recursive_batch_uses_one_model_and_one_conversion_per_pdf(self):
        subdir = self.source / "other files"
        subdir.mkdir()
        (subdir / "sample.PDF").write_text("nested")
        (subdir / "notes.txt").write_text("ignored")
        self.assertEqual(self.invoke(), 0)
        self.load.assert_called_once_with(True)
        self.assertEqual(self.convert.call_count, 2)
        self.assertEqual(self.text.read_text(), "placeholder: original")
        self.assertEqual(self.images.read_text(), "embedded: original")
        self.assertEqual(
            (self.output / "text/other files/sample.md").read_text(),
            "placeholder: nested",
        )

    def test_unchanged_outputs_skip_model_but_force_regenerates(self):
        self.assertEqual(self.invoke(), 0)
        self.load.reset_mock()
        self.assertEqual(self.invoke(), 0)
        self.load.assert_not_called()
        self.assertEqual(self.invoke("--force", "--format", "text"), 0)
        self.load.assert_called_once_with(False)
        self.convert.assert_called_once()

    def test_missing_format_does_not_overwrite_existing_one(self):
        self.assertEqual(self.invoke("--format", "images"), 0)
        self.assertFalse(self.text.exists())
        self.images.write_text("manual edit")
        self.load.reset_mock()
        self.assertEqual(self.invoke(), 0)
        self.load.assert_called_once_with(False)
        self.assertTrue(self.text.exists())
        self.assertEqual(self.images.read_text(), "manual edit")

    def test_replaced_pdf_refreshes_each_format_even_with_same_size_and_mtime(self):
        self.assertEqual(self.invoke(), 0)
        stamp = self.pdf.stat().st_mtime_ns
        self.pdf.write_text("revision")
        os.utime(self.pdf, ns=(stamp, stamp))
        self.assertEqual(self.invoke("--format", "text"), 0)
        self.assertEqual(self.text.read_text(), "placeholder: revision")
        self.assertEqual(self.images.read_text(), "embedded: original")
        self.assertEqual(self.invoke(), 0)
        self.assertEqual(self.images.read_text(), "embedded: revision")

    def test_legacy_outputs_are_recognized(self):
        for folder in ("text_only", "markdown-with-images"):
            old = self.output / folder / "sample.md"
            old.parent.mkdir(parents=True)
            old.write_text("legacy")
        self.assertEqual(self.invoke(), 0)
        self.load.assert_not_called()

    def test_outdated_markdown_without_fingerprint_is_regenerated(self):
        self.text.parent.mkdir(parents=True)
        self.text.write_text("outdated")
        os.utime(self.text, (1, 1))
        self.assertEqual(self.invoke("--format", "text"), 0)
        self.assertEqual(self.text.read_text(), "placeholder: original")

    def test_dry_run_needs_no_gpu_and_writes_nothing(self):
        with patch("platform.system", return_value="Linux"):
            self.assertEqual(self.invoke("--dry-run"), 0)
        self.assertIn("sample.pdf", self.stdout.getvalue())
        self.assertIn("sample.md", self.stdout.getvalue())
        self.assertFalse(self.output.exists())
        self.load.assert_not_called()

    def test_pending_work_requires_apple_silicon(self):
        with patch("platform.machine", return_value="x86_64"):
            self.assertEqual(self.invoke(), 2)
        self.load.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_page_range_has_separate_output_and_cache(self):
        self.assertEqual(self.invoke(source=self.pdf), 0)
        self.text.write_text("complete")
        self.assertEqual(self.invoke("--pages", "1-10", source=self.pdf), 0)
        self.assertEqual(self.convert.call_args.kwargs["page_range"], (1, 10))
        self.assertTrue((self.output / "text/sample.pages-1-10.md").is_file())
        self.assertEqual(self.text.read_text(), "complete")
        self.load.reset_mock()
        self.assertEqual(self.invoke("--pages", "1-10", source=self.pdf), 0)
        self.load.assert_not_called()

    def test_invalid_page_ranges_are_rejected_before_loading(self):
        for value in ("0-1", "2-1", "1-", "a-b"):
            with self.subTest(value=value):
                self.assertEqual(self.invoke("--pages", value), 2)
        self.load.assert_not_called()

    def test_missing_input_is_an_error(self):
        self.assertEqual(self.invoke(source=self.source / "missing.pdf"), 2)
        self.load.assert_not_called()

    def test_doctor_skips_input_validation_and_propagates_exit_code(self):
        with patch("pdf2md_ocr.doctor.run_doctor", return_value=1) as doctor:
            self.assertEqual(self.invoke("--doctor", source=self.source / "missing"), 1)
            doctor.assert_called_once_with()
        self.load.assert_not_called()

    def test_version_skips_input_validation(self):
        self.assertEqual(self.invoke("--version", source=self.source / "missing"), 0)
        self.assertIn("pdf2md-ocr", self.stdout.getvalue())
        self.load.assert_not_called()

    def test_wrapped_metal_error_reports_cause_and_stops_the_batch(self):
        (self.source / "second.pdf").write_text("other")
        wrapper = ImportError("mlx-vlm is not installed")
        wrapper.__context__ = ImportError("No Metal device available")
        self.load.side_effect = wrapper
        self.assertEqual(self.invoke(), 1)
        self.assertIn("No Metal device available", self.stderr.getvalue())
        self.assertNotIn("mlx-vlm is not installed", self.stderr.getvalue())
        self.load.assert_called_once()
        self.convert.assert_not_called()

    def test_bad_document_does_not_stop_the_batch(self):
        (self.source / "bad.pdf").write_text("broken")
        self.convert.side_effect = [ValueError("bad document"), convert(self.pdf)]
        self.assertEqual(self.invoke("--verbose"), 1)
        self.assertIn("ValueError: bad document", self.stderr.getvalue())
        self.assertTrue(self.text.is_file())
        self.assertFalse((self.output / "text/bad.md").exists())

    def test_interrupted_export_keeps_previous_file_and_retries(self):
        self.assertEqual(self.invoke("--format", "text"), 0)
        self.pdf.write_text("new")

        def interrupted(path, *, image_mode):
            path.write_text("incomplete")
            raise KeyboardInterrupt

        document = SimpleNamespace(save_as_markdown=interrupted)
        self.convert.side_effect = [
            SimpleNamespace(status="success", document=document)
        ]
        self.assertEqual(self.invoke("--format", "text"), 130)
        self.assertEqual(self.text.read_text(), "placeholder: original")
        self.convert.side_effect = convert
        self.assertEqual(self.invoke("--format", "text"), 0)
        self.assertEqual(self.text.read_text(), "placeholder: new")
