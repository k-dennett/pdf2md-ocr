"""Exercise PDF geometry on the redistributable development document."""

import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import pypdfium2 as pdfium

from pdf2md_ocr.audit import audit_document
from pdf2md_ocr.columns import _lines, compare_columns, realign, verified_tables
from pdf2md_ocr.critical import compare_page


FIXTURES = Path(__file__).resolve().parents[1] / "benchmarks/es"
PDF = FIXTURES / "desarrollo/pdf/biblioteca.pdf"
GOLD = """| Serie | Préstamos | Reservas |
|---|---:|---:|
| Costa | 25 | 75 |
| Centro | 50 | 28 |
| Valle | 75 | 31 |"""
BROKEN = GOLD.replace("Costa | 25 | 75", "Costa | 25 75 |").replace("Centro | 50 | 28", "| Centro | 50 28")


class PrintedColumnsTests(unittest.TestCase):
    def setUp(self):
        pdf = self.enterContext(pdfium.PdfDocument(PDF))
        self.page = self.enterContext(closing(pdf[3]))

    def test_preserve_every_token_even_with_two_different_kinds_of_shift(self):
        text = "Título\n\n" + BROKEN + "\n\nNota\n"
        self.assertEqual(realign(self.page, text), text.replace(BROKEN, GOLD))
        self.assertEqual(realign(self.page, GOLD), GOLD)
        self.assertEqual(realign(self.page, BROKEN.replace("\n", "\r\n")), GOLD.replace("\n", "\r\n"))

    def test_never_auto_correct_a_disputed_quantity(self):
        for damaged in (BROKEN.replace("25 75", "26 75"), BROKEN.replace("25 75", "25"),
                        BROKEN.replace("25 75", "25 75 75"), BROKEN.replace("25 75", "**25 75**")):
            with self.subTest(table=damaged):
                self.assertEqual(realign(self.page, damaged), damaged)
        # Preserve a complete but conflicted row even beside a malformed row.
        def swap(s):
            return s.replace("Valle | 75 | 31", "Valle | 31 | 75")

        self.assertEqual(realign(self.page, swap(BROKEN)), swap(GOLD))
        self.assertEqual(realign(self.page, swap(GOLD)), swap(GOLD))

    def test_no_guess_for_changed_label_repeated_table_or_partial_header(self):
        for damaged in (BROKEN.replace("Costa", "Costa Azul"), BROKEN.replace("Costa", "Centro"),
                        BROKEN + "\n\n" + BROKEN, BROKEN.replace("Reservas", "Préstamos"),
                        BROKEN.replace("25 75", "25 | 75"), "~~~\n" + BROKEN + "\n~~~"):
            with self.subTest(table=damaged):
                self.assertFalse(verified_tables(self.page, damaged))
                self.assertEqual(realign(self.page, damaged), damaged)

    def test_no_guess_if_positions_missing_or_ambiguous(self):
        lines = _lines(self.page)
        i = next(i for i, row in enumerate(lines) if row[0][-1] == "Serie")
        for faulty in (lines + lines, lines[:i+2], lines[:i+1] + lines[i+2:]):
            with patch("pdf2md_ocr.columns._lines", return_value=faulty):
                self.assertEqual(realign(self.page, BROKEN), BROKEN)
        with patch("pdf2md_ocr.columns._lines", side_effect=pdfium.PdfiumError):
            self.assertEqual(realign(self.page, BROKEN), BROKEN)
        with patch("pdf2md_ocr.columns._painted", return_value=False):
            self.assertEqual(realign(self.page, BROKEN), BROKEN)
        with patch.object(self.page, "get_rotation", return_value=90):
            self.assertEqual(realign(self.page, BROKEN), BROKEN)

    def test_only_close_one_coverage_gap_and_never_count_a_table_twice(self):
        text = "Folio 0012\n\n" + GOLD + "\n\n| A | B |\n|---|---|\n| X | 2 |"
        result = compare_page(text, "Folio 0045")
        compare_columns(self.page, text, result)
        compare_columns(self.page, text, result)
        self.assertEqual(result.cells, 6)
        self.assertEqual([(d.kind, d.primary) for d in result.differences], [("folio", "0012"), ("table", "Tabla 2")])

    def test_pdf_can_expose_swaps_without_a_reference_markdown(self):
        page, = audit_document(PDF, FIXTURES / "errores/biblioteca.md", ranges=((4, 4),))
        self.assertEqual((page.source, page.tables, page.cells, page.gaps), ("pdf", 1, 6, []))
        self.assertEqual([(d.primary, d.reference) for d in page.changes], [("75", "25"), ("25", "75")])
        self.assertTrue(all("fila Costa" in d.context for d in page.changes))

    def test_recover_labels_without_positional_guess_in_transcript_comparison(self):
        mixed = BROKEN.splitlines()
        mixed[-2], mixed[-1] = mixed[-1], mixed[-2]
        compared = compare_page("\n".join(mixed), GOLD)
        self.assertEqual(compared.cells, 6)
        self.assertEqual([d.reference for d in compared.differences], ["25", "75", "50", "28"])
        ambiguous = compare_page(BROKEN.replace("Costa", "Centro"), GOLD)
        self.assertTrue(any(d.kind == "table" for d in ambiguous.differences))
        self.assertLess(ambiguous.cells, 6)
