"""Recover failed tables from synthetic model responses without running OCR."""

import base64
import re
import unittest
from importlib.util import find_spec
from io import BytesIO
from types import SimpleNamespace as Item

from pdf2md_ocr.review import render_and_review, render_document
from pdf2md_ocr.tables import _bridge_gaps, _overlaps


class TableRegionTests(unittest.TestCase):
    @unittest.skipUnless(find_spec("PIL"), "Pillow required")
    def test_grid_expansion_matches_the_original_filter_including_page_edges(self):
        from random import Random

        from PIL import Image, ImageFilter

        rng = Random(17)
        for w, h in ((3, 3), (50, 101), (398, 125)):
            ink = Image.new("L", (w, h))
            for _ in range(max(w * h // 25, 1)):
                ink.putpixel((rng.randrange(w), rng.randrange(h)), 255)
            ink.putpixel((0, 0), 255)
            ink.putpixel((w - 1, h - 1), 255)
            original = ink.copy()
            self.assertEqual(_bridge_gaps(ink), ink.filter(ImageFilter.MaxFilter(3)))
            self.assertEqual(ink, original)

    def test_only_substantially_covered_regions_count_as_duplicates(self):
        existing = Item(area=lambda: 1000, intersection_area_with=lambda box: box.shared)
        self.assertTrue(_overlaps(existing, Item(area=lambda: 100, shared=90)))
        self.assertFalse(_overlaps(existing, Item(area=lambda: 100, shared=10)))
        self.assertFalse(_overlaps(existing, Item(area=lambda: 0, shared=0)))


@unittest.skipUnless(find_spec("docling_core"), "Docling Core required")
class TableRecoveryTests(unittest.TestCase):
    def setUp(self):
        from PIL import Image

        self.scan = Image.new("RGB", (240, 600), "white")
        # A different color in each region exposes a crop of the wrong table.
        self.scan.paste("red", (90, 150, 150, 210))
        self.scan.paste("green", (90, 320, 150, 350))

    def from_doctags(self, first):
        from docling_core.types.doc import DoclingDocument
        from docling_core.types.doc.doctags import DocTagsDocument

        raw = [first, "<text><loc_40><loc_10><loc_470><loc_60>Página siguiente</text>"]
        tags = DocTagsDocument.from_doctags_and_image_pairs(raw, [self.scan, self.scan])
        return self.result(DoclingDocument.load_from_doctags(tags), raw)

    @staticmethod
    def result(doc, replies):
        pages = []
        for number, raw in zip(doc.pages, replies, strict=True):
            prediction = Item(text=raw, stop_reason=None, num_tokens=100)
            pages.append(Item(page_no=number, predictions=Item(vlm_response=prediction)))
        return Item(document=doc, pages=pages)

    def render(self, result, *, images=True, markers=False):
        markdown, pages, notice = render_and_review(
            result,
            "embedded" if images else "placeholder",
            images=images,
            markers=markers,
            token_limit=8000,
        )
        self.assertIsNone(notice)
        return markdown, pages

    def assert_single_crop(self, markdown):
        from PIL import Image

        regions = re.findall(r"data:image/png;base64,([^)]+)", markdown)
        self.assertEqual(len(regions), 1)
        with Image.open(BytesIO(base64.b64decode(regions[0], validate=True))) as crop:
            self.assertEqual(crop.getpixel((crop.width // 2, crop.height // 2)), (255, 0, 0))

    def test_granite_keeps_caption_valid_table_and_source_across_exports(self):
        result = self.from_doctags(
            "<text><loc_40><loc_10><loc_470><loc_60>Inicio</text>"
            "<otsl><loc_40><loc_100><loc_470><loc_200>"
            "<caption><loc_60><loc_75><loc_400><loc_94>Figura 7</caption></otsl>"
            "<otsl><loc_40><loc_250><loc_470><loc_310><fcel>Evaluaciones<ecel><nl></otsl>"
        )
        doc = result.document
        baseline = doc.export_to_markdown()
        original_order = list(doc.body.children)
        for markers in (False, True):
            with self.subTest(markers=markers):
                text, pages = self.render(result, markers=markers)
                self.assert_single_crop(text)
                self.assertEqual([(p.images, p.tables) for p in pages], [(1, 1), (0, 0)])
                self.assertTrue(any("recorte" in w for w in pages[0].warnings))
                self.assertEqual(text.count("Figura 7"), 1)
                self.assertEqual(text.count("Evaluaciones"), 1)
                self.assertLess(text.index("Figura 7"), text.index("data:image"))
                self.assertLess(text.index("data:image"), text.index("Evaluaciones"))
                self.assertLess(text.index("Evaluaciones"), text.index("Página siguiente"))
                self.assertEqual(text.count("<!-- Página "), 2 if markers else 0)
                if markers:
                    self.assertIn("<!-- Página 2 -->\n\nPágina siguiente", text)

        plain, pages = self.render(result, images=False)
        self.assertEqual(plain, baseline)
        self.assertFalse(any("recorte" in w for w in pages[0].warnings))
        self.assertEqual(doc.pictures, [])
        self.assertEqual(doc.body.children, original_order)

    def test_granite_table_stays_before_the_following_list(self):
        result = self.from_doctags(
            "<otsl><loc_40><loc_100><loc_470><loc_200></otsl>"
            "<unordered_list><list_item><loc_40><loc_250><loc_470><loc_310>"
            "Primer elemento</list_item></unordered_list>"
        )
        text, _ = self.render(result)
        self.assertLess(text.index("data:image"), text.index("Primer elemento"))

    def test_two_empty_tables_remain_on_their_own_page(self):
        result = self.from_doctags(
            "<otsl><loc_40><loc_100><loc_470><loc_200></otsl>"
            "<otsl><loc_40><loc_250><loc_470><loc_310></otsl>"
        )
        text, pages = self.render(result, markers=True)
        self.assertEqual(text.partition("<!-- Página 2 -->")[0].count("data:image"), 2)
        self.assertEqual([page.images for page in pages], [2, 0])
        self.assertTrue(any("2 recortes" in w for w in pages[0].warnings))
        plain, _ = self.render(result, markers=True, images=False)
        self.assertEqual(plain, "<!-- Página 1 -->\n\n<!-- Página 2 -->\n\nPágina siguiente")

    def test_review_combines_missing_tables_with_crops_only_after_recovery(self):
        result = self.from_doctags(
            "<otsl><loc_40><loc_100><loc_470><loc_200></otsl>"
            "<otsl><loc_40><loc_250><loc_470><loc_310></otsl>"
        )
        output = render_document(
            result, "embedded", images=True, markers=True, token_limit=8000, for_retry=True,
        )
        page = output.pages[0]
        self.assertIn("backup", page.issues)
        self.assertIn("table", page.issues)
        original = output.markdown(True)
        output.format_ocr()
        self.assertEqual(output.markdown(True), original)
        self.assertNotIn("backup", page.issues)
        self.assertIn("table", page.issues)
        self.assertIn("2 recortes", page.warnings[page.issues.index("table")])
        self.assertEqual(len(page.issues), len(page.warnings))

    def test_existing_picture_covers_an_empty_table(self):
        result = self.from_doctags(
            "<picture><loc_40><loc_100><loc_470><loc_200></picture>"
            "<otsl><loc_50><loc_105><loc_440><loc_195></otsl>"
        )
        original = result.document.pictures[0]
        text, pages = self.render(result, markers=True)
        self.assert_single_crop(text)
        self.assertFalse(any("recorte" in w for w in pages[0].warnings))
        self.assertIs(result.document.pictures[0], original)
        plain, _ = self.render(result, images=False)
        self.assertEqual(plain.count("<!-- image -->"), 1)

    def test_missing_scan_does_not_claim_a_recovery(self):
        result = self.from_doctags(
            "<text><loc_40><loc_10><loc_470><loc_60>Inicio</text>"
            "<otsl><loc_40><loc_100><loc_470><loc_200></otsl>"
        )
        result.document.pages[1].image = None
        text, pages = self.render(result)
        self.assertNotIn("data:image", text)
        self.assertTrue(any("tabla" in w for w in pages[0].warnings))
        self.assertFalse(any("recorte" in w for w in pages[0].warnings))

    @unittest.skipUnless(find_spec("docling"), "Full installation required")
    def test_unlimited_keeps_plain_text_recovered_from_unfinished_html(self):
        from docling.utils.unlimited_ocr2_utils import parse_unlimited_ocr2
        from docling_core.types.doc import Size

        # This exceeds Docling's HTML grid limit. The unclosed table is
        # reduced to a text item with the same provenance as the raw block.
        raw = (
            "<PAGE><BLOCK>table_caption[100,100,800,160]<FORK>Registro de asistencia"
            "<BLOCK>table[100,200,850,400]<FORK><table><tr><td>Día 31</td>"
            + "<td/>" * 1001
            + "<BLOCK>table[100,500,850,650]<FORK><table><tr><td>Horas</td></tr></table>"
            "<BLOCK>text[100,700,850,800]<FORK>Fin del registro"
        )
        with self.assertLogs("docling.utils.unlimited_ocr2_utils", level="WARNING"):
            doc = parse_unlimited_ocr2(
                raw, Size(width=120, height=300), page_no=25, page_image=self.scan
            )
        result = self.result(doc, [raw])
        baseline = doc.export_to_markdown()
        self.assertEqual(len(doc.tables), 1)
        text, pages = self.render(result, markers=True)
        self.assert_single_crop(text)
        self.assertEqual((pages[0].number, pages[0].images, pages[0].tables), (25, 1, 1))
        labels = [
            "<!-- Página 25 -->", "Registro de asistencia", "Día 31",
            "data:image", "Horas", "Fin del registro",
        ]
        for label in labels:
            self.assertEqual(text.count(label), 1)
        offsets = [text.index(label) for label in labels]
        self.assertEqual(offsets, sorted(offsets))
        plain, _ = self.render(result, images=False)
        self.assertEqual(plain, baseline)
        self.assertEqual(doc.pictures, [])
