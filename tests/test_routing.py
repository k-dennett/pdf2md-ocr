"""Check page planning without initializing a converter or loading model weights."""

import unittest
from contextlib import closing, redirect_stdout
from importlib.util import find_spec
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from pdf2md_ocr import cli
from pdf2md_ocr.routing import _repeating_background, inspect_pdf, make_blocks

if __package__:
    from .test_native import add_image, add_text, pdfium
else:
    from test_native import add_image, add_text, pdfium


def add_rule(page, y, height=3):
    raw = pdfium.raw
    obj = pdfium.PdfObject(raw.FPDFPageObj_CreateNewRect(30, y, 540, height))
    raw.FPDFPageObj_SetFillColor(obj, 0, 0, 0, 255)
    raw.FPDFPath_SetDrawMode(obj, raw.FPDF_FILLMODE_WINDING, 0)
    page.insert_obj(obj)


def add_background(page):
    raw = pdfium.raw
    obj = pdfium.PdfObject(raw.FPDFPageObj_CreateNewRect(0, 0, 600, 800))
    raw.FPDFPageObj_SetFillColor(obj, 200, 210, 220, 255)
    raw.FPDFPath_SetDrawMode(obj, raw.FPDF_FILLMODE_WINDING, 0)
    page.insert_obj(obj)


@unittest.skipUnless(pdfium, "Page inspection requires pypdfium2")
class RoutingTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "sample.pdf"

    def write_pages(self, *draw_pages):
        with pdfium.PdfDocument.new() as pdf:
            for draw in draw_pages:
                with closing(pdf.new_page(600, 800)) as page:
                    draw(page)
                    page.gen_content()
            pdf.save(self.path)

    def inspect(self, ranges=None, mode="auto"):
        return inspect_pdf(self.path, ranges, mode, "granite_docling")

    def test_mix_includes_blank_and_ink_without_text(self):
        self.write_pages(
            add_text,
            lambda p: (add_text(p), add_text(p, "Total", x=450)),
            lambda p: add_image(p, 500),
            lambda p: None,
            lambda p: add_rule(p, 100),
            lambda p: add_text(p, "Capítulo 2"),
        )
        self.assertEqual(self.inspect(), [
            (1, "native"), (2, "layout"), (3, "vision"),
            (4, "blank"), (5, "vision"), (6, "layout"),
        ])

    def test_header_rules_are_distinct_from_body_and_wide_artwork(self):
        self.write_pages(
            lambda p: (add_text(p), add_rule(p, 10)),
            lambda p: (add_text(p), add_rule(p, 760)),
            lambda p: (add_text(p), add_rule(p, 400)),
            lambda p: (add_text(p), add_rule(p, 10, height=30)),
        )
        self.assertEqual(self.inspect(), [
            (1, "native"), (2, "native"), (3, "layout"), (4, "layout"),
        ])

    def test_scanned_pages_with_hidden_text_or_a_short_header_need_ocr(self):
        self.write_pages(
            lambda p: add_text(p, invisible=True),
            lambda p: (add_text(p), add_image(p, 500)),
            lambda p: (add_text(p, "Página 1"), add_image(p, 350)),
            lambda p: (add_text(p), add_image(p, 50)),
        )
        self.assertEqual(self.inspect(), [
            (1, "vision"), (2, "vision"), (3, "vision"), (4, "native"),
        ])

    def test_text_layer_damage_does_not_force_ocr_for_an_isolated_separator(self):
        self.write_pages(add_text)
        for text, expected in (
            ("Texto digital con un carácter\x02de control aislado en el párrafo.", "layout"),
            ("Texto digital con \ufffd en lugar de un nombre", "vision"),
            ("\x02" * 10 + "Palabras", "vision"),
            ("(cid:123)" * 20, "vision"),
        ):
            with self.subTest(expected=expected), patch.object(
                pdfium.PdfTextPage, "get_text_bounded", return_value=text
            ):
                self.assertEqual(self.inspect(), [(1, expected)])

    def test_no_skipping_a_page_when_blank_verification_fails(self):
        self.write_pages(lambda p: None)
        with patch.object(pdfium.PdfPage, "render", side_effect=pdfium.PdfiumError("bad image")):
            self.assertEqual(self.inspect(), [(1, "vision")])

    def test_vector_fill_stops_being_a_background_with_a_single_mark(self):
        self.write_pages(
            add_background,
            lambda p: (add_background(p), add_rule(p, 200)),
            lambda p: (add_background(p), add_text(p, "Título")),
            lambda p: (add_background(p), add_image(p, 500)),
        )
        self.assertEqual(self.inspect(), [
            (1, "background"), (2, "vision"), (3, "layout"), (4, "vision"),
        ])

    def test_exact_pattern_in_both_directions_only(self):
        rows = [b"\xff\xff\xff\xaa\xbb\xcc" * 100, b"\xff\xff\xff" * 200] * 100
        self.assertTrue(_repeating_background(rows, 3))
        rows[124] = rows[124][:200] + b"\x00" + rows[124][201:]
        self.assertFalse(_repeating_background(rows, 3))

    def test_selection_uses_each_original_page_once_and_never_reads_gaps(self):
        self.write_pages(add_text, add_text, lambda p: None, add_text, add_text)
        with patch("pdf2md_ocr.routing._page_engine", return_value="native") as classify:
            plan = self.inspect(((4, 5), (1, 1), (4, 4), (5, 5)))
            self.assertEqual(classify.call_count, 3)
        self.assertEqual(plan, [(1, "native"), (4, "native"), (5, "native")])

    def test_force_ocr_includes_blanks_without_inspecting_pages(self):
        self.write_pages(add_text, lambda p: None, add_text)
        with patch("pdf2md_ocr.routing._page_engine") as classify:
            self.assertEqual(
                self.inspect(((2, 3),), mode="ocr"),
                [(2, "granite_docling"), (3, "granite_docling")],
            )
            classify.assert_not_called()

    def test_invalid_range_rejected_before_reading_the_first_page(self):
        self.write_pages(add_text, add_text)
        for ranges in ((), ((0, 1),), ((2, 1),), ((1, 1), (2, 10**15))):
            with self.subTest(ranges=ranges), patch("pdf2md_ocr.routing._page_engine") as classify:
                with self.assertRaisesRegex(ValueError, "página"):
                    self.inspect(ranges)
                classify.assert_not_called()

    @unittest.skipUnless(find_spec("docling"), "Full installation required")
    def test_mixed_selection_runs_without_ocr_and_ignores_model_changes(self):
        self.write_pages(
            add_text, lambda p: add_image(p, 500), add_background, lambda p: None, add_text,
        )
        out = self.path.parent / "output"
        args = [
            "pdf2md-ocr", "--input", str(self.path), "--output", str(out),
            "--pages", "5,3-5,1", "--page-markers", "--block-size", "2",
        ]
        with patch("sys.argv", args), redirect_stdout(StringIO()):
            self.assertEqual(cli.main(), 0)
        for folder in ("text", "with-images"):
            md = (out / folder / "sample.pages-1,3-5.md").read_text()
            self.assertEqual(md.count("<!-- Página "), 4)
            self.assertNotIn("Página 2", md)
            self.assertIn("<!-- Página 3 -->\n\n<!-- Página 4 -->\n\n<!-- Página 5 -->", md)
            self.assertEqual(md.count("A short paragraph"), 2)
        with (
            patch("sys.argv", [*args, "--model", "granite-docling"]),
            redirect_stdout(StringIO()), patch.object(cli, "load_converter") as load,
        ):
            self.assertEqual(cli.main(), 0)
            load.assert_not_called()

    def test_unreadable_pdf_defers_to_converter(self):
        self.path.write_bytes(b"Not a PDF")
        self.assertEqual(self.inspect(), [])


class BlockTests(unittest.TestCase):
    def test_block_boundaries_count_selected_pages_including_blanks(self):
        plan = [(1, "native"), (4, "vision"), (7, "blank"), (8, "layout"), (12, "vision")]
        self.assertEqual(make_blocks(plan, 2), [plan[:2], plan[2:4], plan[4:]])
        self.assertEqual(make_blocks(plan), [plan])
        self.assertEqual(make_blocks([]), [])
        with self.assertRaises(ValueError):
            make_blocks(plan, 0)
