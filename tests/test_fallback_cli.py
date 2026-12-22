"""Exercise selective OCR through the CLI without downloading either model."""

import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, call, patch

from pdf2md_ocr import models

if __package__:
    from . import test_review_cli
else:
    import test_review_cli


RECOVERED = (
    "El registro de convivencia escolar recoge las observaciones del equipo docente "
    "sobre el comportamiento de cada estudiante durante el año lectivo.\n\n"
    "Los profesores pueden anotar las entrevistas con los apoderados, los acuerdos "
    "alcanzados y las medidas de apoyo que se aplicarán en el curso."
)


class FallbackCliTests(unittest.TestCase):
    invoke = test_review_cli.ReviewCliTests.invoke
    run_selection = test_review_cli.ReviewCliTests.run_selection
    selection = ("--pages", "25-27", "--fallback-model", "granite-docling")

    def setUp(self):
        test_review_cli.ReviewCliTests.setUp(self)
        # The first pass has a normal page, a blank page and 362 repeated lines.
        self.primary = self.load.return_value
        self.secondary = MagicMock()
        spec = self.secondary.format_to_options["pdf"].pipeline_options.vlm_options.model_spec
        spec.max_new_tokens = 8000
        self.load.side_effect = [self.primary, self.secondary]
        document = test_review_cli.SampleDocument()
        document.pages = {27: document.pages[27]}
        document.texts = document.texts[-1:]
        document.texts[0].text = RECOVERED
        self.secondary.convert.return_value = SimpleNamespace(
            status="success", document=document, pages=self.convert.return_value.pages[-1:],
            errors=[],
        )

    def test_same_model_and_unknown_model_rejected_before_conversion(self):
        for args in [
            ("--fallback-model", "unlimited-ocr-2"),
            ("--model", "granite_docling", "--fallback-model", "granite-docling"),
            ("--fallback-model", "unknown"),
        ]:
            with self.subTest(args=args):
                self.assertEqual(self.invoke(*args), 2)
        self.load.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_preview_shows_possible_second_model_without_starting_it(self):
        log = self.run_selection("--dry-run", "--quality-report")
        self.assertIn("Unlimited-OCR 2", log)
        self.assertIn("Granite Docling", log)
        self.load.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_doctor_checks_both_models_and_propagates_failure(self):
        with patch("pdf2md_ocr.doctor.run_doctor", side_effect=[0, 1]) as doctor:
            status = self.invoke("--doctor", "--fallback-model", "granite-docling")
        self.assertEqual(status, 1)
        self.assertEqual(doctor.call_args_list, [call(models.DEFAULT_MODEL), call("granite_docling")])
        self.load.assert_not_called()

    def test_native_pdf_skips_second_read_even_if_repeated_lines_are_present(self):
        self.detect.return_value = True
        self.run_selection()
        self.load.assert_called_once_with(True, "native")
        self.secondary.convert.assert_not_called()
        self.assertEqual(self.text.read_text().splitlines().count("28"), 362)

    def test_clean_ocr_does_not_load_second_model(self):
        doc = self.convert.return_value.document
        doc.texts = doc.texts[:2]
        doc.texts[-1].text = "Página sin anomalías"
        self.run_selection()
        self.load.assert_called_once_with(True, models.DEFAULT_MODEL)
        self.assertIn("Página sin anomalías", self.images.read_text())

    def test_stop_loops_only_on_the_first_doctags_read_and_report_both_times(self):
        self.selection = ("--pages", "25-27")
        log = self.run_selection(
            "--model", "granite-docling", "--fallback-model", "unlimited-ocr-2",
            "--format", "images", "--quality-report", "--verbose",
        )
        self.assertEqual(self.load.call_args_list, [
            call(True, "granite_docling", stop_loops=True),
            call(True, models.DEFAULT_MODEL),
        ])
        for text in (log, self.image_report.read_text()):
            self.assertIn("Lectura principal", text)
            self.assertIn("Segunda lectura 0:", text)
            self.assertIn("Revisión y guardado", text)

    def test_one_retry_for_both_formats_keeps_original_page_numbers_and_cached_reviews(self):
        self.run_selection("--format", "both", "--page-markers")
        self.assertEqual(self.load.call_count, 2)
        self.assertEqual(self.load.call_args.args[-1], "granite_docling")
        self.convert.assert_called_once()
        self.assertEqual(self.convert.call_args.kwargs["page_range"], (25, 27))
        self.secondary.convert.assert_called_once()
        self.assertEqual(self.secondary.convert.call_args.args[0], self.pdf)
        self.assertEqual(self.secondary.convert.call_args.kwargs["page_range"], (27, 27))
        for path in self.text, self.images:
            self.assertEqual(
                path.read_text().strip(),
                "<!-- Página 25 -->\n\nRegistro de evaluaciones\n\n"
                "<!-- Página 26 -->\n\n<!-- Página 27 -->\n\n" + RECOVERED,
            )
        # Requesting reports after the fact must not repeat either conversion.
        self.load.reset_mock()
        self.run_selection("--page-markers", "--quality-report")
        self.load.assert_not_called()
        for report in self.text_report, self.image_report:
            contents = report.read_text()
            self.assertIn("Segunda lectura · Granite Docling", contents)
            self.assertIn("- Página 27 · ", contents)
            self.assertIn(f"| 27 | — | 362 | 0 | {len(RECOVERED.split())} | 0 | 0 |", contents)
            self.assertNotIn("convivencia escolar", contents)

    def test_retry_without_markers_only_writes_requested_format(self):
        self.run_selection("--format", "images", "--quality-report")
        markdown = self.images.read_text()
        self.assertIn(RECOVERED, markdown)
        self.assertNotIn("<!-- Página", markdown)
        self.assertTrue(self.image_report.is_file())
        self.assertFalse(self.text.exists())
        self.assertFalse(self.text_report.exists())

    def test_formatting_is_applied_to_the_second_reading_and_reported_when_reused(self):
        self.secondary.convert.return_value.document.texts[0].text = (
            RECOVERED + "\n\n- • Primera visita\n- • Segunda visita\n\n"
            "Se exige una nota mínima de 4.0 23 .\n\n23 Artículo del reglamento escolar."
        )
        self.run_selection("--page-markers")
        for path in self.text, self.images:
            text = path.read_text()
            self.assertIn("- Primera visita\n- Segunda visita", text)
            self.assertIn("4.0²³.\n\n²³ Artículo", text)
            self.assertEqual(text.count("<!-- Página"), 3)
        self.load.reset_mock()
        self.run_selection("--page-markers", "--quality-report")
        self.load.assert_not_called()
        for path in self.text_report, self.image_report:
            report = path.read_text()
            self.assertIn("## Cambios de formato", report)
            self.assertIn("Página 27 · Viñetas", report)
            self.assertIn("superíndice", report)
            self.assertIn("No quedan avisos pendientes", report)
            self.assertNotIn("Primera visita", report)

    def test_image_only_in_first_read_is_kept_once_in_the_correct_format(self):
        image = "![Formulario](data:image/png;base64,YWJj)"
        doc = self.convert.return_value.document
        export = doc.export_to_markdown

        def with_image(*, image_mode, **options):
            text = export(image_mode=image_mode, **options)
            return text + ("\n\n" + image if image_mode == "embedded" else "")

        doc.export_to_markdown = with_image
        self.run_selection("--page-markers", "--quality-report")
        self.assertEqual(self.images.read_text().count(image), 1)
        self.assertNotIn("data:image/", self.text.read_text())
        for path in self.text, self.images:
            text = path.read_text().split("<!-- Página 27 -->")[1]
            self.assertIn(RECOVERED, text)
            self.assertNotIn("28", text.splitlines())
        self.assertIn("1 imagen", self.image_report.read_text())
        self.assertIn("0 imágenes", self.text_report.read_text())

    def test_loading_failure_saves_the_first_pass_with_warnings(self):
        self.load.side_effect = [self.primary, RuntimeError("offline")]
        log = self.run_selection("--quality-report")
        self.assertIn("362 veces", log)
        for path in self.text, self.images:
            self.assertEqual(path.read_text().splitlines().count("28"), 362)
        self.assertIn("Granite Docling", self.image_report.read_text())

    def test_failed_conversion_keeps_the_first_pass(self):
        self.secondary.convert.side_effect = RuntimeError("unavailable")
        self.run_selection("--format", "text", "--quality-report")
        self.secondary.convert.assert_called_once()
        self.assertEqual(self.text.read_text().splitlines().count("28"), 362)
        self.assertIn("362 veces", self.text_report.read_text())
        self.assertIn("pendiente la segunda lectura", self.text_report.read_text())
        self.load.side_effect = [self.primary, self.secondary]
        self.secondary.convert.side_effect = None
        self.run_selection("--format", "text", "--quality-report")
        self.assertEqual(self.secondary.convert.call_count, 2)
        self.assertIn(RECOVERED, self.text.read_text())
        self.assertNotIn("pendiente la segunda lectura", self.text_report.read_text())

    def test_failed_image_export_does_not_block_or_repeat_text_recovery(self):
        doc = self.secondary.convert.return_value.document
        export = doc.export_to_markdown

        def broken_image(*, image_mode, **options):
            if image_mode == "embedded":
                raise ValueError("bad picture")
            return export(image_mode=image_mode, **options)

        doc.export_to_markdown = broken_image
        self.run_selection("--quality-report")
        self.assertIn(RECOVERED, self.text.read_text())
        self.assertIn("362 veces", self.image_report.read_text())
        preview = self.run_selection("--dry-run")
        self.assertIn(str(self.images), preview)
        self.assertNotIn(str(self.text), preview)

    def test_unlocated_content_skips_retry_and_is_preserved(self):
        self.primary.convert.return_value.document.texts.insert(
            1, SimpleNamespace(text="Nota sin página", prov=[], content_layer="body")
        )
        log = self.run_selection("--page-markers")
        self.assertIn("Se omitieron las marcas", log)
        self.assertIn("Nota sin página", self.images.read_text())
        self.secondary.convert.assert_not_called()

    def test_wrong_page_cannot_replace_the_requested_one(self):
        doc = self.secondary.convert.return_value.document
        doc.pages = {1: doc.pages[27]}
        doc.texts[0].prov[0].page_no = 1
        self.run_selection("--format", "text")
        self.secondary.convert.assert_called_once()
        text = self.text.read_text()
        self.assertEqual(text.splitlines().count("28"), 362)
        self.assertNotIn(RECOVERED, text)

    def test_truncated_response_and_repetitions_retry_only_the_affected_pages(self):
        self.convert.return_value.pages[0].predictions.vlm_response = SimpleNamespace(
            text="Registro de evaluaciones", stop_reason="length", num_tokens=8000,
        )
        self.secondary.convert.side_effect = [
            RuntimeError("one page failed"), self.secondary.convert.return_value,
        ]
        self.run_selection("--format", "text", "--page-markers")
        self.assertEqual(
            [attempt.kwargs["page_range"] for attempt in self.secondary.convert.call_args_list],
            [(25, 25), (27, 27)],
        )
        text = self.text.read_text()
        self.assertIn("<!-- Página 25 -->\n\nRegistro de evaluaciones", text)
        self.assertIn("<!-- Página 27 -->\n\n" + RECOVERED, text)

    def test_interrupted_retry_does_not_overwrite_the_previous_result(self):
        self.text.parent.mkdir(parents=True)
        self.text.write_text("Edición anterior")
        self.secondary.convert.side_effect = KeyboardInterrupt
        self.assertEqual(self.invoke(*self.selection, "--format", "text", "--force"), 130)
        self.assertEqual(self.text.read_text(), "Edición anterior")
