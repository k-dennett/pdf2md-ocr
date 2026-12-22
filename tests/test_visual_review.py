"""Exercise the offline report, confidence levels and replay of manual edits."""

import json
import unittest
from contextlib import closing, redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PIL import Image

from benchmarks.critical import CASES
from pdf2md_ocr import cli
from pdf2md_ocr.audit import AuditPage, audit_document
from pdf2md_ocr.confidence import confidence, conversion_status, notices
from pdf2md_ocr.critical import compare_readings
from pdf2md_ocr.decisions import resolve
from pdf2md_ocr.preview import _scan_box
from pdf2md_ocr.reports import PageReview

if __package__:
    from .test_native import add_text, pdfium
else:
    from test_native import add_text, pdfium


class PriorityTests(unittest.TestCase):
    def test_known_errors_and_controls(self):
        for case in CASES:
            with self.subTest(case=case.title):
                page = AuditPage(1, "reference", 0, False)
                page.changes = [d for d in compare_readings(case.primary, case.reference) if d.kind != "table"]
                alerts = notices(page)
                self.assertEqual(len(alerts), len(case.expected))
                self.assertTrue(all(a.severity == 3 for a in alerts))
                self.assertEqual(confidence(page, alerts)[0] == "Baja", bool(case.expected))

    def test_evidence_is_distinct_from_severity(self):
        for source, observations, crop, level, trust in [
            ("unavailable", 0, False, 2, "Sin contraste"),
            ("blank", 0, False, 0, "No aplica"),
            ("missing", 0, False, 3, "Baja"),
            ("reference", 0, False, 0, "Sin contraste"),
            ("pdf", 3, False, 0, "Media"),
            ("reference", 3, True, 2, "Media"),
            ("reference", 3, False, 0, "Alta"),
        ]:
            with self.subTest(source=source, observations=observations, crop=crop):
                page = AuditPage(1, source, 0, crop, observations=observations)
                alerts = notices(page)
                self.assertEqual(max((a.severity for a in alerts), default=0), level)
                self.assertEqual(confidence(page, alerts)[0], trust)

    def test_original_conversion_risk_overrides_apparent_agreement(self):
        page = AuditPage(1, "reference", 1, True, cells=5,
                         warnings=[("backup", "Recorte"), ("truncated", "Texto cortado")])
        alerts = notices(page)
        self.assertEqual([a.severity for a in alerts], [3, 2])
        self.assertEqual(confidence(page, alerts)[0], "Baja")
        original = PageReview(1, None, 0, 0, 0, 0, 0, [])
        self.assertEqual(conversion_status(original), ("Sin contraste", 0))
        original.issues.append("truncated")
        self.assertEqual(conversion_status(original), ("Baja", 3))

    def test_scan_region_is_optional_and_must_be_unique(self):
        line = ("Sello 3335", .9, (.25, .1, .5, .2))
        self.assertEqual(_scan_box([line], ["3335"], 400, 500), [100, 350, 300, 450])
        self.assertIsNone(_scan_box([line, line], ["3335"], 400, 500))
        self.assertIsNone(_scan_box([line], ["35"], 400, 500))


def section(n, text):
    return f"<!-- Página {n} -->\n\n{text}\n\n"


def correction(page, old, value, index=0):
    item = page["items"][index]
    return {item["id"]: {"revision": item["revision"], "action": "correct",
                        "old": old, "start": page["text"].index(old), "value": value}}


class VisualTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.pdf = self.root / "Acta 1.pdf"
        self.md = self.root / "Acta 1.md"
        self.ref = self.root / "otra.md"
        self.output = self.root / "out"
        self.index = self.output / "reports/critical/index.html"
        self.copy = self.output / "reviewed/Acta 1.md"
        self.decisions = self.root / "decisiones.json"
        self.write_pdf("Rige el articulo 15. El plazo es de 30 dias.", "Folio 12345.")
        body = ("📄 Rige el artículo 16. El plazo es de 20 días.\n"
                "![sello](data:image/png;base64,AAABBB)\n</script><script>alert(1)</script>")
        markdown = "\ufeff" + section(1, body) + section(2, "Folio 12345.")
        self.md.write_bytes(markdown.replace("\n", "\r\n").encode())
        self.ref.write_text(section(2, "Folio 12345."))

    def write_pdf(self, *texts):
        with pdfium.PdfDocument.new() as doc:
            for text in texts:
                with closing(doc.new_page(600, 800)) as page:
                    add_text(page, text)
                    page.gen_content()
            doc.save(self.pdf)

    def invoke(self, *options, status=0):
        args = ["cmd", "--input", str(self.pdf), "--output", str(self.output),
                "--audit", str(self.md), "--reference", str(self.ref), *map(str, options)]
        stream = StringIO()
        with patch("sys.argv", args), redirect_stdout(stream), redirect_stderr(stream), \
                patch.object(cli, "load_converter", side_effect=AssertionError):
            self.assertEqual(cli.run(), status, stream.getvalue())
        return stream.getvalue()

    def model(self):
        html = self.index.read_text()
        return json.loads(html.split('id="review-data">', 1)[1].split("</script>", 1)[0])

    def review(self):
        self.invoke("--visual-review")
        return self.model()["docs"][0]["pages"]

    def save(self, records):
        self.decisions.write_text(json.dumps({"version": 1, "decisions": records}))

    def test_preserve_maehr_markers_and_gate_only_unresolved_pages(self):
        raw = self.md.read_bytes().replace("Página ".encode(), b"pdf-page: ")
        self.md.write_bytes(raw)
        self.invoke("--visual-review", "--export-json", "--fail-on", "critical", status=3)
        first, second = self.model()["docs"][0]["pages"]
        self.assertEqual(second["number"], 2)
        self.assertEqual(first["items"][0]["primary"], "16")
        self.save(correction(first, "16", "15"))
        self.invoke("--apply-review", self.decisions, "--fail-on", "critical", status=3)
        self.save(correction(first, "16", "15") | correction(first, "20 días", "30 días", 1))
        self.invoke("--apply-review", self.decisions, "--fail-on", "any", "--export-json")
        self.assertEqual(self.copy.read_bytes(), raw.replace(b"16", b"15").replace(b"20 ", b"30 "))
        self.assertEqual(self.md.read_bytes(), raw)
        summary = json.loads(self.index.with_name("collection.json").read_text())["summary"]
        self.assertEqual((summary["pending"], summary["corrected"]), (0, 2))
        value, applied = resolve(first, correction(first, "16", "<!-- pdf-page: 2 -->"))
        self.assertEqual((value, applied), (first["text"], {}))

    def test_report_crops_and_escapes_input(self):
        first, second = self.review()
        self.assertEqual(first["confidence"], "Baja")
        self.assertEqual(second["confidence"], "Alta")
        self.assertEqual(first["items"][0]["primary"], "16")
        x1, y1, x2, y2 = first["items"][0]["box"]
        with Image.open(self.index.parent / first["image"]) as img:
            self.assertEqual(first["size"], list(img.size))
            self.assertTrue(0 <= x1 < x2 <= img.width and 0 <= y1 < y2 <= img.height)
            img.verify()
        self.assertNotIn("<script>alert(1)", self.index.read_text())
        self.assertIn("</script><script>alert(1)", first["text"])
        self.assertIn("⟦Imagen 1⟧", first["text"])
        self.assertIn("index.html", self.index.with_name("RESUMEN.md").read_text())
        self.assertFalse(self.copy.exists())

    def test_reapply_after_regeneration_is_lossless_and_idempotent(self):
        original = {p: p.read_bytes() for p in (self.pdf, self.md, self.ref)}
        first, second = self.review()
        confirmed = second["items"][0]
        self.save({
            **correction(first, "16", "15"), **correction(first, "20 días", "30 días", 1),
            confirmed["id"]: {"action": "confirm", "revision": confirmed["revision"]},
        })
        expected = original[self.md].replace(b"16", b"15").replace(b"20 d", b"30 d")
        for _ in range(2):
            log = self.invoke("--apply-review", self.decisions)
            self.assertIn("Decisiones vigentes: 3", log)
            self.assertEqual(self.copy.read_bytes(), expected)
            self.assertEqual(original, {p: p.read_bytes() for p in original})
        self.assertEqual(self.copy.read_bytes().count(b"AAABBB"), 1)

    def test_change_in_pdf_only_reopens_affected_page(self):
        first, second = self.review()
        self.save({**correction(first, "16", "15"), **correction(second, "12345", "23456")})
        self.write_pdf("Otro articulo 15. El plazo es de 30 dias.", "Folio 12345.")
        log = self.invoke("--apply-review", self.decisions)
        self.assertIn("Decisiones vigentes: 1 · Por revisar: 1", log)
        self.assertEqual(self.model()["stale"], [first["items"][0]["id"]])
        self.assertEqual(self.copy.read_bytes(), self.md.read_bytes().replace(b"12345", b"23456"))

    def test_unrelated_line_can_shift_a_unique_value_but_changed_fragment_cannot_be_reused(self):
        page, _ = self.review()
        self.save(correction(page, "16", "15"))
        self.md.write_bytes(self.md.read_bytes().replace("📄".encode(), "Anexo\r\n📄".encode()))
        self.invoke("--apply-review", self.decisions)
        self.assertEqual(self.copy.read_bytes(), self.md.read_bytes().replace(b"16", b"15"))
        self.md.write_bytes(self.md.read_bytes().replace(b"Rige", b"No rige"))
        log = self.invoke("--apply-review", self.decisions)
        self.assertIn("Decisiones vigentes: 0 · Por revisar: 1", log)
        self.assertEqual(self.copy.read_bytes(), self.md.read_bytes())

    def test_changed_reference_reopens_confirmed_value(self):
        _, second = self.review()
        item = second["items"][0]
        self.save({item["id"]: {"revision": item["revision"], "action": "confirm"}})
        self.ref.write_text(section(2, "Folio 12346."))
        self.invoke("--apply-review", self.decisions)
        self.assertEqual(self.model()["decisions"], {})
        self.assertEqual(self.model()["stale"], [item["id"]])

    def test_refuse_overlaps_and_protect_images_and_page_markers(self):
        page, _ = self.review()
        with self.assertRaisesRegex(ValueError, "mismo fragmento"):
            resolve(page, {**correction(page, "16", "15"), **correction(page, "16.", "15.", 1)})
        for old, new in [("Imagen", "foto"), ("16", "<!-- Página 99 -->"), ("16", "⟦Imagen 2⟧")]:
            self.assertEqual(resolve(page, correction(page, old, new)), (page["text"], {}))

    def test_corrupt_decisions_dry_run_and_selection(self):
        self.invoke("--visual-review", "--dry-run")
        self.assertFalse(self.output.exists())
        self.decisions.write_text('{"version":1,"decisions":{"bad":null}}')
        self.invoke("--apply-review", self.decisions, status=1)
        self.assertFalse(self.output.exists())
        self.invoke("--visual-review", "--pages", "2")
        doc = self.model()["docs"][0]
        self.assertEqual(doc["filename"], "Acta 1.pages-2-2.md")
        self.assertEqual([p["number"] for p in doc["pages"]], [2])

    def test_a_page_number_alone_is_not_a_missing_paragraph(self):
        self.write_pdf("1", "Un parrafo completo de texto que debe figurar en el resultado.")
        self.md.write_text(section(1, "") + section(2, ""))
        number, paragraph = audit_document(self.pdf, self.md)
        self.assertEqual(notices(number)[0].severity, 1)
        self.assertEqual(notices(paragraph)[0].severity, 3)

    def test_visual_options_require_an_audit(self):
        for options in (["--visual-review"], ["--apply-review", str(self.decisions)]):
            with patch("sys.argv", ["cmd", *options]), redirect_stderr(StringIO()), self.assertRaises(SystemExit) as exc:
                cli.run()
            self.assertEqual(exc.exception.code, 2)
        self.assertFalse(self.output.exists())

    def test_a_reviewed_copy_cannot_overwrite_a_reading(self):
        page, _ = self.review()
        self.save(correction(page, "16", "15"))
        self.copy.parent.mkdir()
        self.md.rename(self.copy)
        self.md = self.copy
        before = self.md.read_bytes()
        log = self.invoke("--apply-review", self.decisions, status=1)
        self.assertIn("sobrescribiría", log)
        self.assertEqual(self.md.read_bytes(), before)

    def test_incomplete_document_cannot_be_exported_as_reviewed(self):
        page, _ = self.review()
        self.save(correction(page, "16", "15"))
        self.md.write_bytes(self.md.read_bytes().split("<!-- Página 2".encode())[0])
        self.invoke("--apply-review", self.decisions, status=1)
        self.assertTrue(self.model()["docs"][0]["pages"][1]["missing"])
        self.assertFalse(self.copy.exists())

    def test_adding_text_to_an_empty_page_keeps_markers_on_separate_lines(self):
        self.md.write_text("<!-- Página 1 -->\n<!-- Página 2 -->")
        a, b = self.review()
        self.save({**correction(a, "", "Primera"), **correction(b, "", "Segunda")})
        self.invoke("--apply-review", self.decisions)
        self.assertEqual(self.copy.read_text(), "<!-- Página 1 -->\nPrimera\n<!-- Página 2 -->\nSegunda")

    def test_different_selection_does_not_produce_a_spurious_copy(self):
        page, _ = self.review()
        self.save(correction(page, "16", "15"))
        log = self.invoke("--pages", "2", "--apply-review", self.decisions)
        self.assertIn("Fuera de la selección: 1", log)
        self.assertFalse(self.copy.parent.exists())
