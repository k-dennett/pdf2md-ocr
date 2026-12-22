"""Exercise page markers, quality reports and reuse through the public CLI."""

import json
import unittest
from types import SimpleNamespace

if __package__:
    from . import test_cli
else:
    import test_cli


class SampleDocument:
    """Docling stand-in with an empty middle page and a degenerate OCR result."""

    def __init__(self):
        self.pages = {n: SimpleNamespace(image=None) for n in (25, 26, 27)}
        self.pictures = []
        self.tables = []
        self.texts = [
            SimpleNamespace(text=text, prov=[SimpleNamespace(page_no=n)], content_layer="body")
            for n, text in [(25, "Registro de evaluaciones")] + [(27, "28")] * 362
        ]

    def export_to_markdown(
        self, *, image_mode, include_picture_classification, page_break_placeholder=None, page_no=None
    ):
        # Docling emits separators between populated pages, skipping empty ones.
        parts = []
        previous = None
        for item in self.texts:
            if page_no is not None and (not item.prov or item.prov[0].page_no != page_no):
                continue
            if item.prov:
                current = item.prov[0].page_no
                if previous is not None and previous != current and page_break_placeholder:
                    parts.append(page_break_placeholder)
                previous = current
            parts.append(item.text)
        return "\n\n".join(parts)


class ReviewCliTests(unittest.TestCase):
    # Reuse the isolated CLI fixture without inheriting its other test methods.
    invoke = test_cli.CliTests.invoke
    selection = ("--pages", "25-27")

    def setUp(self):
        test_cli.CliTests.setUp(self)
        document = SampleDocument()
        pages = [
            SimpleNamespace(page_no=n, predictions=SimpleNamespace(vlm_response=None))
            for n in document.pages
        ]
        self.convert.side_effect = None
        self.convert.return_value = SimpleNamespace(
            status="success", document=document, pages=pages, errors=[]
        )
        self.text = self.output / "text/sample.pages-25-27.md"
        self.images = self.output / "with-images/sample.pages-25-27.md"
        self.text_report = self.output / "reports/text/sample.pages-25-27.revision.md"
        self.image_report = self.output / "reports/with-images/sample.pages-25-27.revision.md"

    def run_selection(self, *args):
        status = self.invoke(*self.selection, *args)
        log = self.stdout.getvalue() + self.stderr.getvalue()
        self.assertEqual(status, 0, log)
        return log

    def test_native_text_keeps_its_own_formatting(self):
        self.detect.return_value = True
        text = "- • Primero\n- • Segundo\n\nUna llamada 9 .\n\n9 Una explicación."
        self.convert.return_value.document.texts[0].text = text
        self.run_selection("--quality-report")
        self.assertIn(text, self.text.read_text())
        self.assertNotIn("Cambios de formato", self.text_report.read_text())

    def test_markers_preserve_indented_code_and_markdown_line_breaks(self):
        self.detect.return_value = True
        text = "    print('ejemplo')\n\nPrimera línea  \nSegunda línea  "
        self.convert.return_value.document.texts[0].text = text
        self.run_selection("--page-markers", "--format", "text")
        self.assertTrue(self.text.read_text().startswith(
            f"<!-- Página 25 -->\n\n{text}\n\n<!-- Página 26 -->"
        ))

    def test_incomplete_conversion_preserves_previous_output_and_report(self):
        self.run_selection("--quality-report")
        self.text.write_text("Versión anterior")
        self.text_report.write_text("Revisión anterior")
        result = self.convert.return_value
        del result.document.pages[26]
        self.assertEqual(self.invoke(*self.selection, "--force", "--quality-report"), 1)
        self.assertIn("páginas", self.stderr.getvalue())
        self.assertEqual(self.text.read_text(), "Versión anterior")
        self.assertEqual(self.text_report.read_text(), "Revisión anterior")

    def test_duplicate_source_pages_cannot_silently_replace_predictions(self):
        result = self.convert.return_value
        result.pages.append(result.pages[0])
        self.assertEqual(self.invoke(*self.selection), 1)
        self.assertFalse(self.text.exists())

    def test_missing_last_page_is_detected_even_if_both_page_lists_agree(self):
        result = self.convert.return_value
        result.input = SimpleNamespace(page_count=28, limits=SimpleNamespace(page_range=(25, 28)))
        self.assertEqual(self.invoke("--pages", "25-28"), 1)
        self.assertFalse(self.text.exists())
        # A range that extends beyond the end of a PDF is valid in Docling.
        result.input.page_count = 27
        self.assertEqual(self.invoke("--pages", "25-28"), 0)

    def test_markers_keep_original_numbers_and_the_blank_page(self):
        self.run_selection("--page-markers", "--format", "images", "--quality-report")
        lines = [line for line in self.images.read_text().splitlines() if line.strip()]
        self.assertEqual(
            lines[:4],
            [
                "<!-- Página 25 -->",
                "Registro de evaluaciones",
                "<!-- Página 26 -->",
                "<!-- Página 27 -->",
            ],
        )
        # A warning must not silently remove or truncate content.
        self.assertEqual(lines[4:], ["28"] * 362)
        report = self.image_report.read_text()
        self.assertRegex(report, r"Página 27 .*362 veces")
        self.assertNotIn("Registro de evaluaciones", report)
        self.assertFalse(self.text.exists())
        self.assertFalse(self.text_report.exists())

    def test_markers_preserve_text_without_page_provenance(self):
        note = "Nota sin página asignada"
        self.convert.return_value.document.texts.insert(
            1, SimpleNamespace(text=note, prov=[], content_layer="body")
        )
        log = self.run_selection("--page-markers", "--format", "text")
        self.assertEqual(self.text.read_text().count(note), 1)
        self.assertNotIn("<!-- Página", self.text.read_text())
        self.assertIn("Se omitieron las marcas", log)

    def test_prediction_warning_points_to_original_page_without_quoting_ocr(self):
        self.convert.return_value.pages[0].predictions.vlm_response = SimpleNamespace(
            text="<text>Registro de evaluaciones</text><text>DatoReservado",
            stop_reason="unspecified",
            num_tokens=40,
        )
        log = self.run_selection("--quality-report", "--format", "text")
        report = self.text_report.read_text()
        self.assertRegex(report, r"Página 25 .*etiqueta sin cerrar")
        self.assertNotIn("DatoReservado", log + report)

    def test_cached_warnings_are_visible_on_repeat_and_dry_run(self):
        args = ("--format", "text")
        log = self.run_selection(*args)
        self.assertIn("362 veces", log)
        self.load.reset_mock()
        for extra in [(), ("--dry-run",)]:
            with self.subTest(extra=extra):
                log = self.run_selection(*args, *extra)
                self.assertIn("362 veces", log)
                self.load.assert_not_called()
        self.assertFalse(self.text_report.exists())

    def test_forced_reconversion_replaces_outdated_warnings(self):
        args = ("--format", "text")
        self.run_selection(*args, "--quality-report")
        self.assertIn("362 veces", self.text_report.read_text())
        doc = self.convert.return_value.document
        doc.texts = doc.texts[:2]
        doc.texts[-1].text = "Registro de convivencia escolar"
        self.run_selection(*args, "--force")
        self.assertNotIn("362 veces", self.text_report.read_text())
        self.assertNotIn("362 veces", self.run_selection(*args, "--dry-run"))
        self.assertEqual(self.convert.call_count, 2)

    def test_requested_reports_reuse_prior_review_without_rewriting_markdown(self):
        self.run_selection()
        self.assertFalse(self.text_report.exists())
        self.assertFalse(self.image_report.exists())
        self.text.write_text("Edición manual")
        self.load.reset_mock()
        self.run_selection("--quality-report", "--dry-run")
        self.assertFalse(self.text_report.exists())
        self.assertFalse(self.image_report.exists())
        self.run_selection("--quality-report", "--format", "text")
        self.assertIn("362 veces", self.text_report.read_text())
        self.assertFalse(self.image_report.exists())
        self.run_selection("--quality-report")
        self.assertIn("362 veces", self.image_report.read_text())
        self.assertEqual(self.text.read_text(), "Edición manual")
        self.load.assert_not_called()
        self.convert.assert_not_called()

    def test_cached_report_and_manually_edited_notes_are_preserved(self):
        self.run_selection("--quality-report")
        self.image_report.write_text("Verificado contra el PDF original.")
        log = self.run_selection("--quality-report")
        self.assertIn("362 veces", log)
        self.assertEqual(self.image_report.read_text(), "Verificado contra el PDF original.")
        self.convert.assert_called_once()

    def test_old_output_without_review_does_not_look_verified(self):
        self.run_selection("--format", "images")
        cached = self.output / ".pdf2md-ocr/with-images/sample.pages-25-27.review.json"
        cached.write_text("incompleto")
        log = self.run_selection("--format", "images", "--quality-report")
        self.assertIn("Sin revisión previa", log)
        self.assertIn("--force", log)
        self.assertFalse(self.image_report.exists())
        self.convert.assert_called_once()

    def test_invalid_cached_review_does_not_interrupt_preview_or_rewrite_output(self):
        self.run_selection("--format", "text")
        self.text.write_text("Edición manual")
        cached = self.output / ".pdf2md-ocr/text/sample.pages-25-27.review.json"
        data = json.loads(cached.read_text())
        self.load.reset_mock()
        for change in (
            {"warnings": None}, {"warnings": "incompleto"}, {"adjustments": [1]}, {"tables": None},
        ):
            with self.subTest(change=change):
                broken = {**data, "pages": [{**data["pages"][0], **change}]}
                cached.write_text(json.dumps(broken))
                for extra in [("--dry-run",), ()]:
                    log = self.run_selection("--format", "text", "--quality-report", *extra)
                    self.assertIn("Sin revisión previa", log)
        self.load.assert_not_called()
        self.assertFalse(self.text_report.exists())
        self.assertEqual(self.text.read_text(), "Edición manual")

    def test_switching_markers_refreshes_only_the_selected_format(self):
        self.run_selection()
        self.assertNotIn("<!-- Página", self.text.read_text())
        self.assertNotIn("<!-- Página", self.images.read_text())
        self.run_selection("--page-markers", "--format", "text")
        self.assertIn("<!-- Página 25 -->", self.text.read_text())
        self.assertNotIn("<!-- Página", self.images.read_text())
        self.load.reset_mock()
        self.run_selection("--page-markers", "--format", "text")
        self.run_selection("--format", "images")
        self.load.assert_not_called()
        self.run_selection("--format", "text")
        self.assertNotIn("<!-- Página", self.text.read_text())
        self.convert.assert_called_once()
