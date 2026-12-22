"""Recover a missing heading only when its position can be verified."""

import unittest
from importlib.util import find_spec
from types import SimpleNamespace as Item
from unittest.mock import Mock, patch

from pdf2md_ocr.headings import (
    _candidate, _confirmed_title, _line_above, insert_heading, recover_headings,
)
from pdf2md_ocr.reports import PageReview
from pdf2md_ocr.review import RenderedDocument, markdown_counts


TITLE = "B. REGISTRO DE LAS ACTIVIDADES DEL CURSO."
PARAGRAPH = "Aquí se deben indicar todas las actividades que se realizaron durante el mes."
IMAGE = "![Planilla](data:image/png;base64,YWJj)"


def document(images):
    text = f"{IMAGE}\n\n{PARAGRAPH}" if images else PARAGRAPH
    page = PageReview(8, None, 0, 0, *markdown_counts(text), [])
    return RenderedDocument(text, [page], {8: text})


class HeadingTests(unittest.TestCase):
    def test_line_requires_whitespace_and_excludes_rules(self):
        profile = bytearray(600)
        profile[350:355] = bytes([70] * 5)
        self.assertIsNotNone(_line_above(bytes(profile), 370, 400))
        self.assertIsNone(_line_above(bytes(profile), 360, 400))
        profile[345:348] = bytes([32] * 3)
        self.assertIsNone(_line_above(bytes(profile), 370, 400))
        profile[350:355] = bytes([213] * 5)
        self.assertIsNone(_line_above(bytes(profile), 370, 400))

    def test_heading_must_be_numbered_and_followed_by_matching_prose(self):
        for title in (TITLE, "3.1. SOLICITUD DE INGRESO"):
            self.assertEqual(_confirmed_title([title, PARAGRAPH], PARAGRAPH), title)
        for lines in (
            [TITLE],
            [TITLE, "Corresponde a otra página."],
            ["FIGURA Nº 5. ACTIVIDADES", PARAGRAPH],
            ["B. Una frase ordinaria.", PARAGRAPH],
            ["B. NUEVO <script>", PARAGRAPH],
        ):
            self.assertIsNone(_confirmed_title(lines, PARAGRAPH))

    def test_protect_existing_titles_and_ambiguous_anchors(self):
        for text in (
            "## " + TITLE.lower().rstrip(".") + "\n\n" + PARAGRAPH,
            TITLE.lower().rstrip(".") + "\n\n" + PARAGRAPH,
            "## Otra sección\n\n" + PARAGRAPH,
            PARAGRAPH + "\n\n" + PARAGRAPH,
            "| " + PARAGRAPH + " |",
            "~~~\n\n" + PARAGRAPH + "\n\n~~~",
            "- " + PARAGRAPH,
        ):
            self.assertEqual(insert_heading(text, TITLE, PARAGRAPH), text)

    @patch("pdf2md_ocr.headings._read", return_value=[TITLE, PARAGRAPH])
    @patch("pdf2md_ocr.headings._candidate", return_value=(PARAGRAPH, object()))
    def test_one_read_for_both_formats_preserves_original_and_page_numbers(self, candidate, read):
        outputs = {"text": document(False), "images": document(True)}
        source = Item(pages={8: object()}, texts=[], tables=[], pictures=[])
        recover_headings(source, outputs, Mock(), Mock())
        candidate.assert_called_once()
        read.assert_called_once()
        for name, output in outputs.items():
            output.format_ocr()
            self.assertEqual(output.markdown(False).replace(f"## {TITLE}\n\n", ""), output.original)
            self.assertIn(f"## {TITLE}\n\n{PARAGRAPH}", output.markdown(True))
            self.assertTrue(output.markdown(True).startswith("<!-- Página 8 -->"))
            self.assertEqual(output.markdown(True).count(IMAGE), int(name == "images"))
            page = output.pages[0]
            self.assertEqual(page.exported, markdown_counts(output.markdown(False))[0])
            self.assertIn("Título recuperado", page.adjustments[0])
            output.format_ocr()
            self.assertEqual(len(page.adjustments), 1)

    @patch("pdf2md_ocr.headings._read", return_value=[TITLE, PARAGRAPH])
    @patch("pdf2md_ocr.headings._candidate", return_value=(PARAGRAPH, object()))
    def test_text_only_detects_form_without_an_exported_image(self, candidate, read):
        output = document(False)
        source = Item(pages={8: object()}, texts=[], tables=[], pictures=[])
        with patch("pdf2md_ocr.headings._grids", return_value=iter([object()])):
            recover_headings(source, {"text": output}, Mock(), Mock())
        output.format_ocr()
        self.assertEqual(output.markdown(False), f"## {TITLE}\n\n{PARAGRAPH}")
        self.assertEqual(output.pages[0].images, 0)

    def test_failure_is_reported_without_losing_content(self):
        output = document(True)
        source = Item(pages={8: object()}, texts=[], tables=[], pictures=[])
        with patch("pdf2md_ocr.headings._candidate", side_effect=ValueError("bad crop")):
            recover_headings(source, {"images": output}, Mock(), Mock())
        output.format_ocr()
        self.assertEqual(output.pages[0].issues, ["heading_failed"])
        self.assertEqual(output.markdown(False), output.original)

    @unittest.skipUnless(find_spec("docling_core"), "Docling Core required")
    def test_only_unclaimed_ink_is_read_with_its_following_paragraph(self):
        from docling_core.types.doc import BoundingBox, ImageRef, Size
        from PIL import Image, ImageDraw

        scan = Image.new("L", (500, 800), 255)
        draw = ImageDraw.Draw(scan)
        draw.rectangle((40, 320, 460, 321), fill=0)
        draw.rectangle((80, 343, 265, 349), fill=0)
        draw.rectangle((56, 370, 423, 379), fill=0)
        page = Item(size=Size(width=250, height=400), image=ImageRef.from_pil(scan, dpi=144))

        def item(top, bottom, text):
            box = BoundingBox(l=10, t=top, r=210, b=bottom)
            return Item(label="text", text=text, prov=[Item(bbox=box)])

        block = item(185, 190, PARAGRAPH)
        text, crop = _candidate(page, [block])
        self.assertEqual(text, PARAGRAPH)
        self.assertEqual(crop.width, 500)
        self.assertEqual(crop.height, 59)
        self.assertIsNone(_candidate(page, [block, item(171, 175, TITLE)]))
