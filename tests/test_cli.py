"""Exercise the public CLI and filesystem without Docling, a GPU or model weights."""

import os
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import call, patch

from pdf2md_ocr import cli, models


def convert(pdf, **kwargs):
    """Stand in for OCR, making both the source and image mode observable."""
    contents = pdf.read_text()

    def export_to_markdown(*, image_mode, **options):
        return f"{image_mode}: {contents}"

    number = kwargs.get("page_range", (1, 1))[0]
    page = SimpleNamespace(page_no=number, predictions=SimpleNamespace(vlm_response=None))
    text = SimpleNamespace(text=contents, prov=[SimpleNamespace(page_no=number)], content_layer="body")
    document = SimpleNamespace(
        export_to_markdown=export_to_markdown,
        pages={number: SimpleNamespace(image=None)}, texts=[text], pictures=[], tables=[],
    )
    return SimpleNamespace(status="success", document=document, pages=[page])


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
        pipeline = self.load.return_value.format_to_options["pdf"].pipeline_options
        pipeline.vlm_options.model_spec.max_new_tokens = 8000
        self.detect = self.enterContext(patch("pdf2md_ocr.jobs.has_native_text", return_value=False))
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
        self.load.assert_called_once_with(True, models.DEFAULT_MODEL)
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
        self.load.assert_called_once_with(False, models.DEFAULT_MODEL)
        self.convert.assert_called_once()

    def test_missing_format_does_not_overwrite_existing_one(self):
        self.assertEqual(self.invoke("--format", "images"), 0)
        self.assertFalse(self.text.exists())
        self.images.write_text("manual edit")
        self.load.reset_mock()
        self.assertEqual(self.invoke(), 0)
        self.load.assert_called_once_with(False, models.DEFAULT_MODEL)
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

    def test_non_apple_model_commands_and_text_conversion_explain_audit(self):
        with patch("platform.system", return_value="Linux"):
            self.detect.return_value = True
            for args in ((), ("--download-model",)):
                self.assertEqual(self.invoke(*args), 2)
                self.assertIn("--audit", self.stderr.getvalue())
        self.load.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_new_review_options_never_start_a_conversion(self):
        for flags in (("--check-paragraphs",), ("--fail-on", "critical"),
                      ("--audit", str(self.source), "--fail-on", "any", "--dry-run")):
            self.assertEqual(self.invoke(*flags), 2)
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
        for value in ("0-1", "2-1", "1-", "a-b", "1,", ",2", "1,,3", "3-5,0", "9" * 30):
            with self.subTest(value=value):
                self.assertEqual(self.invoke("--pages", value), 2)
        self.load.assert_not_called()

    def test_invalid_block_size_is_rejected_before_loading(self):
        for value in ("0", "-2", "1.5", "9" * 30):
            with self.subTest(value=value):
                self.assertEqual(self.invoke("--block-size", value), 2)
        self.load.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_missing_input_is_an_error(self):
        self.assertEqual(self.invoke(source=self.source / "missing.pdf"), 2)
        self.load.assert_not_called()

    def test_doctor_skips_input_validation_and_propagates_exit_code(self):
        with patch("pdf2md_ocr.doctor.run_doctor", return_value=1) as doctor:
            self.assertEqual(self.invoke("--doctor", source=self.source / "missing"), 1)
            doctor.assert_called_once_with(models.DEFAULT_MODEL)
            self.assertEqual(self.invoke("--doctor", "--model", "granite-docling"), 1)
            doctor.assert_called_with("granite_docling")
        self.load.assert_not_called()

    def test_model_commands_work_without_input_or_converter(self):
        self.assertEqual(self.invoke("--list-models", source=self.source / "missing"), 0)
        self.assertIn("unlimited-ocr-2", self.stdout.getvalue())
        with patch.object(models, "download_model", return_value=0) as download:
            self.assertEqual(self.invoke("--download-model", "granite-docling"), 0)
            download.assert_called_once_with("granite_docling")
            self.assertEqual(self.invoke("--download-model"), 0)
            download.assert_called_with(models.DEFAULT_MODEL)
            download.return_value = 1
            self.assertEqual(self.invoke("--model", "smoldocling", "--download-model"), 1)
            download.assert_called_with("smoldocling")
            self.assertEqual(self.invoke("--download-model", "--dry-run"), 2)
            self.assertEqual(self.invoke("--model", "smoldocling", "--download-model", "granite-docling"), 2)
            self.assertEqual(download.call_count, 3)
        self.assertEqual(self.invoke("--model", "unknown"), 2)
        self.detect.assert_not_called()
        self.load.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_switch_model_only_refreshes_requested_formats(self):
        self.assertEqual(self.invoke(), 0)
        self.load.reset_mock()
        self.assertEqual(self.invoke("--model", "granite-docling", "--format", "text"), 0)
        self.load.assert_called_once_with(False, "granite_docling")
        self.load.reset_mock()
        self.assertEqual(self.invoke("--model", "granite_docling", "--format", "text"), 0)
        self.load.assert_not_called()
        self.assertEqual(self.invoke("--model", "granite-docling"), 0)
        self.load.assert_called_once_with(True, "granite_docling")
        self.load.reset_mock()
        self.assertEqual(self.invoke(), 0)
        self.load.assert_called_once_with(True, models.DEFAULT_MODEL)

    def test_old_output_is_only_reused_with_original_model(self):
        from hashlib import sha256

        self.assertEqual(self.invoke(), 0)
        old = self.output / ".pdf2md-ocr/text/sample.sha256"
        old.write_text(sha256(self.pdf.read_bytes()).hexdigest() + "\n")
        self.load.reset_mock()
        self.assertEqual(self.invoke("--format", "text"), 0)
        self.load.assert_not_called()
        self.assertEqual(self.invoke("--format", "text", "--model", "smoldocling"), 0)
        self.load.assert_called_once_with(False, "smoldocling")

    def test_method_preview_and_forced_ocr_on_native_document(self):
        self.detect.return_value = True
        self.assertEqual(self.invoke("--dry-run", "--pages", "1-3"), 0)
        self.detect.assert_called_once_with(self.pdf, (1, 3))
        self.assertIn("texto del PDF", self.stdout.getvalue())
        self.load.assert_not_called()
        self.assertEqual(self.invoke(), 0)
        self.load.assert_called_once_with(True, "native")
        self.load.reset_mock()
        self.assertEqual(self.invoke("--model", "smoldocling"), 0)
        self.load.assert_not_called()
        self.detect.reset_mock()
        self.assertEqual(self.invoke("--mode", "ocr", "--model", "smoldocling"), 0)
        self.detect.assert_not_called()
        self.load.assert_called_once_with(True, "smoldocling")
        self.load.reset_mock()
        self.assertEqual(self.invoke(), 0)
        self.load.assert_called_once_with(True, "native")

    def test_legacy_ocr_does_not_mix_with_direct_text(self):
        from hashlib import sha256

        self.assertEqual(self.invoke("--format", "text"), 0)
        old = self.output / ".pdf2md-ocr/text/sample.sha256"
        old.write_text(sha256(self.pdf.read_bytes()).hexdigest() + "\n")
        self.detect.return_value = True
        self.text.write_text("old OCR")
        self.assertEqual(self.invoke(), 0)
        self.assertEqual(self.text.read_text(), "placeholder: original")
        self.assertEqual(self.images.read_text(), "embedded: original")

    def test_failed_final_record_never_reuses_the_wrong_model(self):
        self.assertEqual(self.invoke("--format", "text"), 0)
        save_record = cli.record_digest

        def fail_after_replacement(output, destination, digest):
            if digest:
                raise OSError("disk full")
            save_record(output, destination, digest)

        with patch.object(cli, "record_digest", side_effect=fail_after_replacement):
            self.assertEqual(self.invoke("--format", "text", "--model", "smoldocling"), 1)
        self.load.reset_mock()
        self.assertEqual(self.invoke("--format", "text"), 0)
        self.load.assert_called_once_with(False, models.DEFAULT_MODEL)

    def test_mixed_batch_initializes_each_converter_once(self):
        (self.source / "scan.pdf").write_text("scan")
        (self.source / "text.pdf").write_text("text")
        self.detect.side_effect = lambda path, pages: path.name != "scan.pdf"
        self.assertEqual(self.invoke("--model", "smoldocling"), 0)
        self.assertEqual(self.load.call_args_list, [call(True, "native"), call(True, "smoldocling")])
        self.assertEqual(self.convert.call_count, 3)

    def test_no_empty_native_export(self):
        self.pdf.write_text(" ")
        self.detect.return_value = True
        self.assertEqual(self.invoke(), 1)
        self.assertIn("--mode ocr", self.stderr.getvalue())
        self.assertFalse(self.text.exists())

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

        def interrupted(path, *args, **kwargs):
            path.write_bytes(b"incomplete")
            raise KeyboardInterrupt

        with patch.object(Path, "write_text", interrupted):
            self.assertEqual(self.invoke("--format", "text"), 130)
        self.assertEqual(self.text.read_text(), "placeholder: original")
        self.convert.side_effect = convert
        self.assertEqual(self.invoke("--format", "text"), 0)
        self.assertEqual(self.text.read_text(), "placeholder: new")
