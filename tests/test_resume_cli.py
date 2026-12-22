"""Exercise interrupted hybrid conversions through the CLI without loading models."""

import unittest
from unittest.mock import call, patch

from pdf2md_ocr import models

if __package__:
    from . import test_cli
else:
    import test_cli


class ResumeCliTests(unittest.TestCase):
    invoke = test_cli.CliTests.invoke
    selection = (
        "--pages", "6-7,1,3-6", "--block-size", "3", "--page-markers", "--quality-report",
    )
    plan = [(1, "native"), (3, "native"), (4, "layout"), (5, "blank"), (6, "vision"), (7, "layout")]
    all_reads = [(1, 1), (3, 3), (4, 4), (6, 6), (7, 7)]

    def setUp(self):
        test_cli.CliTests.setUp(self)
        self.inspect = self.enterContext(patch("pdf2md_ocr.jobs.inspect_pdf", return_value=self.plan))
        self.convert.side_effect = self.read_page
        self.interrupt_at = None
        self.outputs = {}
        for folder, mode in (("text", "placeholder"), ("with-images", "embedded")):
            markdown = self.output / folder / "sample.pages-1,3-7.md"
            report = self.output / "reports" / folder / "sample.pages-1,3-7.revision.md"
            self.outputs[mode] = (markdown, report)

    def read_page(self, pdf, *, page_range, **kwargs):
        number = page_range[0]
        if number == self.interrupt_at:
            raise KeyboardInterrupt
        result = test_cli.convert(pdf, page_range=page_range)
        export = result.document.export_to_markdown
        result.document.export_to_markdown = lambda **options: f"{export(**options)} · {number}"
        return result

    def run_selection(self, *args, status=0):
        result = self.invoke(*self.selection, *args)
        log = self.stdout.getvalue() + self.stderr.getvalue()
        self.assertEqual(result, status, log)
        return log

    def assert_reads(self, ranges):
        self.assertEqual([c.kwargs["page_range"] for c in self.convert.call_args_list], ranges)

    def interrupt(self, reads=all_reads):
        # Page 6 has been read when page 7 fails. Neither belongs to a complete block.
        self.interrupt_at = 7
        self.run_selection(status=130)
        self.assert_reads(reads)
        self.interrupt_at = None
        self.load.reset_mock()

    def test_resume_preserves_both_previous_outputs_then_publishes_in_pdf_order(self):
        for markdown, report in self.outputs.values():
            for path in (markdown, report):
                path.parent.mkdir(parents=True)
                path.write_text("Versión anterior")
        self.interrupt()
        self.inspect.assert_called_once_with(self.pdf, ((1, 1), (3, 7)), "auto", models.DEFAULT_MODEL)
        for markdown, report in self.outputs.values():
            self.assertEqual(markdown.read_text(), "Versión anterior")
            self.assertEqual(report.read_text(), "Versión anterior")

        self.run_selection()
        self.assert_reads([(6, 6), (7, 7)])
        self.assertEqual(self.load.call_args_list, [call(True, "vision"), call(True, "layout")])
        for mode, (markdown, report) in self.outputs.items():
            parts = []
            for number, engine in self.plan:
                parts.append(f"<!-- Página {number} -->")
                if engine != "blank":
                    parts.append(f"{mode}: original · {number}")
            self.assertEqual(markdown.read_text(), "\n\n".join(parts))
            review = report.read_text()
            self.assertIn("3 páginas reutilizadas", review)
            rows = [line.split("|") for line in review.splitlines() if line.startswith("| ")]
            self.assertEqual(
                [(int(row[1]), row[-2].strip()) for row in rows[1:]],
                [(1, "texto del PDF"), (3, "texto del PDF"), (4, "Docling sin OCR"),
                 (5, "en blanco"), (6, "Apple Vision"), (7, "Docling sin OCR")],
            )
        self.load.reset_mock()
        self.run_selection()
        self.load.assert_not_called()

    def test_upgrade_preserves_completed_legacy_layout_even_with_manual_edits(self):
        from pdf2md_ocr.jobs import digest_path

        self.run_selection()
        for markdown, _ in self.outputs.values():
            key = digest_path(self.output, markdown)
            previous = key.read_text()
            self.assertIn("+columns-v1", previous)
            self.assertIn("+linear-v1", previous)
            key.write_text(previous.replace("+columns-v1", "").replace("+linear-v1", ""))
            markdown.write_text("Corrección manual")
        self.load.reset_mock()
        self.run_selection()
        self.load.assert_not_called()
        for markdown, _ in self.outputs.values():
            self.assertEqual(markdown.read_text(), "Corrección manual")
        self.run_selection("--force")
        self.assert_reads(self.all_reads)

    def test_dry_run_with_and_without_force_never_changes_pending_work(self):
        self.run_selection("--dry-run")
        self.assertFalse(self.output.exists())
        self.load.assert_not_called()
        self.interrupt()
        before = {p: p.read_bytes() for p in self.output.rglob("*") if p.is_file()}
        self.assertIn("Se reutilizarían 3 páginas", self.run_selection("--dry-run"))
        self.assertNotIn("reutilizarían", self.run_selection("--force", "--dry-run"))
        self.assertEqual(before, {p: p.read_bytes() for p in self.output.rglob("*") if p.is_file()})
        self.load.assert_not_called()
        self.run_selection()
        self.assert_reads([(6, 6), (7, 7)])

    def test_force_restarts_from_the_first_selected_page(self):
        self.interrupt()
        self.run_selection("--force")
        self.assert_reads(self.all_reads)
        for _, report in self.outputs.values():
            self.assertNotIn("reutilizadas", report.read_text())

    def test_interrupted_refresh_can_resume_without_force_over_previous_output(self):
        self.run_selection()
        self.load.reset_mock()
        self.interrupt_at = 7
        self.run_selection("--force", status=130)
        self.load.reset_mock()
        self.interrupt_at = None
        self.run_selection()
        self.assert_reads([(6, 6), (7, 7)])

    def test_resumed_report_keeps_the_method_that_actually_read_each_page(self):
        def fail_first_read(*args, **kwargs):
            self.convert.side_effect = self.read_page
            raise ValueError("No se pudo extraer el texto de la primera página.")

        self.convert.side_effect = fail_first_read
        self.interrupt([(1, 1), *self.all_reads])
        self.run_selection()
        self.assert_reads([(6, 6), (7, 7)])
        for _, report in self.outputs.values():
            review = report.read_text()
            self.assertRegex(review, r"(?m)^\| 1 \| .* \| Docling sin OCR \|$")
            self.assertRegex(review, r"(?m)^\| 3 \| .* \| texto del PDF \|$")

    def test_replaced_pdf_invalidates_previous_blocks(self):
        self.interrupt()
        self.pdf.write_text("revision")
        self.run_selection()
        self.assert_reads(self.all_reads)
        for markdown, _ in self.outputs.values():
            self.assertNotIn("original", markdown.read_text())

    def test_pdf_change_mid_block_does_not_poison_a_resume(self):
        def changing_pdf(pdf, **kwargs):
            if kwargs["page_range"] == (3, 3):
                pdf.write_text("revision")
            return self.read_page(pdf, **kwargs)

        self.convert.side_effect = changing_pdf
        self.assertIn("El PDF cambió", self.run_selection(status=1))
        self.assertFalse(list(self.output.rglob("*.block")))
        self.assertFalse(list(self.output.rglob("*.md")))
        self.pdf.write_text("original")
        self.load.reset_mock()
        self.convert.side_effect = self.read_page
        self.run_selection()
        self.assert_reads(self.all_reads)

    def test_prevent_overwrite_if_destination_changed_while_reading(self):
        edited = self.outputs["embedded"][0]

        def editing(pdf, **kwargs):
            if kwargs["page_range"] == (7, 7):
                edited.parent.mkdir(parents=True)
                edited.write_text("Edición manual")
            return self.read_page(pdf, **kwargs)

        self.convert.side_effect = editing
        self.assertIn("conservar la edición", self.run_selection(status=1))
        self.assertEqual(edited.read_text(), "Edición manual")
        self.assertFalse(self.outputs["placeholder"][0].exists())

    def test_resume_each_format_independently(self):
        self.interrupt()
        self.run_selection("--format", "text")
        self.assert_reads([(6, 6), (7, 7)])
        for path in self.outputs["embedded"]:
            self.assertFalse(path.exists())
        self.load.reset_mock()
        self.run_selection()
        self.assert_reads([(6, 6), (7, 7)])
        for _, report in self.outputs.values():
            self.assertIn("3 páginas reutilizadas", report.read_text())

    def test_failed_native_read_tracks_the_visual_model_that_was_needed(self):
        self.inspect.return_value = [(1, "native")]
        self.selection = ("--quality-report",)

        def visual_only(*args, **kwargs):
            if self.load.call_args.args[1] not in models.MODELS:
                raise ValueError("Pérdida de lectura")
            return self.read_page(*args, **kwargs)

        self.convert.side_effect = visual_only
        self.run_selection("--model", "granite-docling")
        report = self.output / "reports/text/sample.revision.md"
        self.assertIn("Granite Docling", report.read_text().splitlines()[2])
        self.load.reset_mock()
        self.run_selection("--model", "granite-docling")
        self.load.assert_not_called()
        self.run_selection("--model", "smoldocling")
        self.assertEqual(self.load.call_args.args[-1], "smoldocling")
        self.assertIn("SmolDocling", report.read_text().splitlines()[2])

    def test_edit_between_the_two_exports_is_not_overwritten(self):
        from pdf2md_ocr import cli

        publish = cli.publish
        edited = self.outputs["embedded"][0]

        def edit_second(*args, **kwargs):
            result = publish(*args, **kwargs)
            edited.parent.mkdir(parents=True, exist_ok=True)
            edited.write_text("Edición del segundo archivo")
            return result

        with patch.object(cli, "publish", edit_second):
            log = self.run_selection(status=1)
        self.assertIn("otro --output", log)
        self.assertEqual(edited.read_text(), "Edición del segundo archivo")
        self.assertTrue(self.outputs["placeholder"][0].is_file())

    def test_interrupt_between_publishing_formats_only_keeps_unfinished_blocks(self):
        from pdf2md_ocr import cli

        save = cli.record_digest

        def interrupt_images(root, dest, digest):
            if "with-images" in dest.parts:
                raise KeyboardInterrupt
            save(root, dest, digest)

        with patch.object(cli, "record_digest", interrupt_images):
            self.run_selection(status=130)
        self.assertFalse(list(self.output.rglob("*-text-*.block")))
        self.assertTrue(list(self.output.rglob("*-images-*.block")))
        self.load.reset_mock()
        self.run_selection()
        self.load.assert_not_called()
        self.assertFalse(list(self.output.rglob("*.block")))
