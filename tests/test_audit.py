"""Integration checks with real PDF pages, marked Markdown and synthetic OCR."""

import unittest
from contextlib import closing, redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from pdf2md_ocr import cli
from pdf2md_ocr.audit import _sections, audit_document
from pdf2md_ocr.critical import compare_page
from pdf2md_ocr.critical_types import Difference
from pdf2md_ocr.fallback import apply_retry
from pdf2md_ocr.jobs import record_digest
from pdf2md_ocr.pipeline import read_block
from pdf2md_ocr.reports import PageReview, Review, save_review
from pdf2md_ocr.review import RenderedDocument

if __package__:
    from .test_native import add_image, add_text, pdfium
else:
    from test_native import add_image, add_text, pdfium


TABLE = "| Zona | Aporte |\n|---|---|\n| Norte | 25 |\n| Sur | 75 |"
SWAPPED = TABLE.replace("Norte | 25", "Norte | 75").replace("Sur | 75", "Sur | 25")


def section(n, text):
    return f"<!-- Página {n} -->\n\n{text}\n\n"


def document(text, *codes):
    page = PageReview(3, None, 20, 0, 20, 0, 0, list(codes), issues=list(codes))
    return RenderedDocument(text, [page], {3: text})


class ComparisonTests(unittest.TestCase):
    def test_comments_links_superscripts_and_pictures(self):
        first = ("<!-- Artículo 7 --> [Artículo 8](folio-20) <sup>12</sup> "
                 "![Folio 14](data:image/png;base64,AAAA) [25 %](#25)")
        result = compare_page(first, "Artículo 8, 25 %")
        self.assertEqual(result.differences, [])
        self.assertEqual(result.observations, 2)

    def test_flattened_table_is_a_gap_not_a_changed_percent(self):
        comp = compare_page(TABLE.replace("25", "25 %"), "Zona Aporte Norte 25 % Sur 75")
        self.assertEqual([d.kind for d in comp.differences], ["table"])
        self.assertEqual((comp.tables, comp.cells, comp.observations), (1, 0, 1))

    def test_do_not_count_a_table_amount_or_percentage_twice(self):
        a, b = TABLE.replace("25", "$25"), TABLE.replace("25", "$75")
        comp = compare_page(a, b)
        self.assertEqual((comp.tables, comp.cells, comp.observations), (1, 2, 0))
        self.assertEqual([item.kind for item in comp.differences], ["cell"])

    def test_conflict_blocks_retry_even_if_other_text_is_recoverable(self):
        text = "Esta es la primera oración que sirve como punto de referencia. Folio 047."
        first = document(text, "uncovered")
        extra = "Cada equipo recibe las indicaciones para preparar un informe del trabajo durante el semestre."
        second = document(extra + "\n\n" + text.replace("047", "074"))
        page = first.pages[0]
        apply_retry(first, page, second)
        self.assertEqual(first.markdown(False), text)
        self.assertIn("critical", page.issues)
        self.assertIn("folio", page.warnings[-1])
        self.assertNotIn("047", str(page))
        self.assertNotIn("074", str(page))

    def test_conflict_during_hybrid_recovery_keeps_first_reading(self):
        def read(engine, span):
            doc = document(TABLE, "detached_amounts") if engine == "vision" else document(SWAPPED)
            return {"text": doc}

        result = read_block([(3, "vision")], ["text"], read, "granite_docling", Mock())["text"]
        self.assertEqual(result.sections[3], TABLE)
        self.assertEqual(result.pages[0].method, "Apple Vision")
        self.assertIn("critical", result.pages[0].issues)
        self.assertNotIn("Norte", str(result.pages[0]))

    def test_recovery_cannot_erase_text_or_demote_a_table_to_an_image_or_list(self):
        for original, alternate, issue in (
            ("Artículo 15", "", "empty_retry"),
            (TABLE, "![Foto](foto.png)", "empty_retry"),
            (TABLE, "Zona Aporte Norte 75 Sur 25", "unmatched_table"),
        ):
            with self.subTest(alternate=alternate):
                def read(engine, span):
                    doc = document(original, "truncated") if engine == "vision" else document(alternate)
                    return {"text": doc}

                doc = read_block([(3, "vision")], ["text"], read, "granite_docling", Mock())["text"]
                self.assertEqual(doc.sections[3], original)
                self.assertIn(issue, doc.pages[0].issues)

    def test_equivalent_reading_can_still_recover_text(self):
        first = document("Artículo 15. El curso debe responder en un plazo de treinta días.", "uncovered")
        extra = "Cada equipo recibe las indicaciones para preparar un informe del trabajo durante el semestre."
        second = document(extra + "\n\n" + first.original.replace("treinta", "30"))
        apply_retry(first, first.pages[0], second)
        self.assertIn(extra, first.markdown(False))
        self.assertNotIn("critical", first.pages[0].issues)


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.output = self.root / "out"
        self.pdf = self.root / "Acta 1.pdf"
        self.md = self.root / "text" / "Acta 1.md"
        self.md.parent.mkdir()
        self.ref = self.root / "reference.md"
        self.index = self.output / "reports/critical/RESUMEN.md"
        self.report = self.index.with_name("Acta 1.critical.md")
        self.write_pdf("Rige el articulo 15. Plazo de 30 dias.", "scan", "")
        self.md.write_text(section(1, "Rige el artículo 16. Plazo de 20 días.") + section(2, SWAPPED) + section(3, ""))
        self.ref.write_text(section(2, TABLE))

    def write_pdf(self, *bodies):
        with pdfium.PdfDocument.new() as pdf:
            for text in bodies:
                with closing(pdf.new_page(600, 800)) as page:
                    if text == "scan":
                        add_image(page, 500)
                    elif text:
                        add_text(page, text)
                    page.gen_content()
            pdf.save(self.pdf)

    def invoke(self, *options, status=0, path=None, pdf=None):
        args = ["cmd", "--input", str(pdf or self.pdf), "--output", str(self.output),
                "--audit", str(path or self.md), *map(str, options)]
        stream = StringIO()
        with patch("sys.argv", args), redirect_stdout(stream), redirect_stderr(stream), \
                patch.object(cli, "load_converter", side_effect=AssertionError):
            self.assertEqual(cli.run(), status, stream.getvalue())
        return stream.getvalue()

    def test_audit_read_only_uses_physical_numbers_and_partial_reference(self):
        before = {p: p.read_bytes() for p in (self.md, self.ref, self.pdf)}
        log = self.invoke("--reference", self.ref, path=self.md.parent)
        self.assertNotIn("20 días", log)
        self.assertNotIn("Norte", log)
        self.assertEqual(before, {p: p.read_bytes() for p in before})
        report = self.report.read_text()
        self.assertIn("4 avisos en 2 páginas", report)
        self.assertIn("Artículo | 16 | 15 | Texto del PDF", report)
        self.assertIn("20 días | 30 dias", report)
        self.assertIn("Celda | 75 | 25 | Otra lectura | Tabla 1 · fila Norte · columna Aporte", report)
        self.assertIn("3 | En blanco", report)
        self.assertIn("Acta%201.pdf#page=2", report)
        self.assertIn("Acta%201.critical.md", self.index.read_text())

    def test_no_reference_for_scan_is_reported(self):
        self.invoke()
        self.assertIn("2 | Sin referencia legible", self.report.read_text())
        self.assertIn("Sin referencia para contrastar las celdas", self.report.read_text())
        self.assertNotIn("| Celda |", self.report.read_text())

    def test_blank_reference_never_invents_disagreement(self):
        self.ref.write_text(section(1, "") + section(2, "![Imagen](foto.png)"))
        digital, page, _ = audit_document(self.pdf, self.md, self.ref)
        self.assertEqual((digital.source, len(digital.changes)), ("pdf", 2))
        self.assertEqual((page.source, page.changes), ("unavailable", []))

    def test_displaced_paragraph_is_not_cancelled_across_pages(self):
        self.write_pdf("Se concede un plazo de 30 dias.", "Cierre del acta.")
        self.md.write_text(section(1, "") + section(2, "Cierre del acta. Se concede un plazo de 30 días."))
        a, b = audit_document(self.pdf, self.md)
        self.assertEqual(a.changes, [Difference("deadline", "", "30 dias")])
        self.assertEqual(b.changes, [Difference("deadline", "30 días", "")])

    def test_only_the_requested_pages_in_each_reading_are_compared(self):
        self.md.write_text(section(2, SWAPPED))
        self.invoke("--reference", self.ref, "--pages", "2")
        report = self.index.with_name("Acta 1.pages-2-2.critical.md").read_text()
        self.assertIn("Celdas contrastadas · 2", report)
        self.assertNotIn("En blanco", report)
        self.invoke(status=1)
        self.assertIn("2 sin página en el Markdown", self.index.read_text())

    def test_markers_must_be_unique_ordered_and_within_bounds(self):
        for text in ("Texto", "Intro\n" + section(1, "a"), section(4, ""), section(0, ""),
                     section(1, "") * 2, section(2, "") + section(1, "")):
            with self.subTest(text=text), self.assertRaises(ValueError):
                self.md.write_text(text)
                _sections(self.md, 3)

    def test_single_page_needs_no_mark_and_original_may_have_been_edited(self):
        self.write_pdf("Folio 00027")
        self.md.write_text("Folio 00072")
        self.assertEqual(audit_document(self.pdf, self.md)[0].changes, [Difference("folio", "00072", "00027")])

    def test_reference_and_output_must_not_be_the_input(self):
        self.assertIn("distinta", self.invoke("--reference", self.md, status=1))
        self.report.write_text(self.md.read_text())
        before = self.report.read_bytes()
        self.assertIn("sobrescribiría", self.invoke(path=self.report, status=1))
        self.assertEqual(self.report.read_bytes(), before)

    def test_refuse_stale_metadata_and_preserve_the_source(self):
        record_digest(self.root, self.md, "stale")
        self.assertIn("no corresponde", self.invoke(status=1))
        self.assertFalse(self.report.exists())

    def test_formats_of_same_conversion_are_not_independent_readings(self):
        from hashlib import sha256

        other = self.root / "with-images" / self.md.name
        other.parent.mkdir()
        other.write_text(self.md.read_text() + "![Foto](foto.png)")
        for dest in [self.md, other]:
            record_digest(self.root, dest, sha256(self.pdf.read_bytes()).hexdigest() + "\nmodelo")
        self.assertIn("misma lectura", self.invoke("--reference", other, status=1))

    def test_recognize_saved_crops_separately_from_editable_tables(self):
        from hashlib import sha256

        record_digest(self.root, self.md, sha256(self.pdf.read_bytes()).hexdigest())
        page = PageReview(2, None, 1, 0, 1, 1, 1, ["Recorte"], ["backup"])
        save_review(self.root, self.md, Review("OCR", 1.0, [page]), False)
        result = audit_document(self.pdf, self.md, self.ref)[1]
        self.assertEqual((result.crop, result.tables, result.cells), (True, 1, 2))

    def test_dry_run_does_not_write(self):
        self.invoke("--dry-run", "--reference", self.ref)
        self.assertFalse(self.output.exists())

    def test_gate_reports_missing_data_before_unresolved_critical_alerts(self):
        self.md.write_text(section(1, "Rige el artículo 16."))
        self.invoke("--fail-on", "critical", status=1)
        self.assertIn("2 sin página", self.index.read_text())

    def test_gate_distinguishes_unavailable_evidence_from_disagreement(self):
        self.invoke("--pages", "2", "--fail-on", "critical")
        for level in ("important", "any"):
            self.invoke("--pages", "2", "--fail-on", level, status=3)

    def test_empty_collection_cannot_pass_audit(self):
        empty = self.root / "empty"
        empty.mkdir()
        self.invoke("--fail-on", "any", status=1, pdf=empty, path=empty)
        self.assertFalse(self.index.exists())

    def test_external_half_pages_are_not_silently_joined(self):
        self.md.write_text("<!-- pdf-page: 1; half: left -->\nTexto\n<!-- pdf-page: 1; half: right -->\nFin")
        self.assertIn("mitades", self.invoke("--export-json", status=1))

    def test_passage_check_is_opt_in_and_stays_within_selection(self):
        lost = "Al término de la jornada cada equipo debe guardar todos los materiales en una caja cerrada."
        self.md.write_text(section(1, "Inicio.") + section(2, lost) + section(3, ""))
        self.ref.write_text(section(1, "Inicio.\n\n" + lost) + section(2, "Cierre."))
        self.invoke("--reference", self.ref, "--fail-on", "any")
        self.invoke("--reference", self.ref, "--check-paragraphs", "--fail-on", "important", status=3)
        self.assertIn("Encontrado en la página 2", self.report.read_text())
        self.invoke("--reference", self.ref, "--check-paragraphs", "--pages", "1", "--fail-on", "critical")
        selected = self.index.with_name("Acta 1.pages-1-1.critical.md").read_text()
        self.assertIn("Posible omisión de texto", selected)
        self.assertNotIn("Encontrado en la página 2", selected)

    def test_a_missing_document_does_not_prevent_the_next_report(self):
        (self.root / "A.pdf").write_bytes(self.pdf.read_bytes())
        self.invoke(path=self.md.parent, pdf=self.root, status=1)
        self.assertTrue(self.report.is_file())
        self.assertIn("Archivos sin revisar", self.index.read_text())
        self.assertIn("A.pdf", self.index.read_text())
