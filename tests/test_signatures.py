"""Recover clipped strokes without redrawing the signature or disturbing tables."""

import unittest
from importlib.util import find_spec

from pdf2md_ocr.images import crop_region, inspect_picture, padded_picture


@unittest.skipUnless(find_spec("docling_core"), "Docling Core required")
class SignatureTests(unittest.TestCase):
    def setUp(self):
        from docling_core.types.doc import BoundingBox, DoclingDocument, ImageRef, ProvenanceItem, Size
        from PIL import Image, ImageDraw

        self.ImageRef = ImageRef
        self.scan = Image.new("RGB", (500, 700), "white")
        self.draw = ImageDraw.Draw(self.scan)
        self.draw.ellipse((145, 315, 180, 355), outline="black", width=3)
        self.box = BoundingBox(l=120, t=290, r=380, b=410)
        doc = DoclingDocument(name="firma")
        doc.add_page(page_no=3, size=Size(width=500, height=700))
        self.page = doc.pages[3]
        self.item = doc.add_picture(
            image=ImageRef.from_pil(self.scan.crop((120, 290, 380, 410)), dpi=144),
            prov=ProvenanceItem(page_no=3, bbox=self.box, charspan=(0, 0)),
        )

    def signature(self, start=250, end=465):
        self.draw.line((245, start, 251, end), fill="black", width=3)
        self.draw.line((264, start + 10, 260, end - 9), fill="black", width=2)

    def prepare(self):
        self.page.image = self.ImageRef.from_pil(self.scan, dpi=144)
        expanded = set()
        result = padded_picture(self.page, self.item, expanded=expanded)
        return result, expanded

    def assert_pixels(self, item, expected):
        actual = item.image.pil_image
        self.assertEqual(actual.size, expected.size)
        self.assertEqual(actual.tobytes(), expected.tobytes())

    def test_complete_signature_preserves_exact_scan_and_original_item(self):
        self.signature()
        # Independent marks beyond the blank gutters must remain outside.
        for y in (232, 490):
            self.draw.rectangle((125, y, 260, y + 8), fill="red")
        before = self.scan.tobytes()
        item, expanded = self.prepare()
        self.assertEqual(expanded, {3})
        self.assertIsNone(inspect_picture(item))
        self.assert_pixels(item, self.scan.crop((115, 247, 385, 469)))
        self.assertEqual(item.image.dpi, 144)
        self.assertEqual(before, self.scan.tobytes())
        self.assertEqual(self.item.image.pil_image.size, (260, 120))
        # Direct crops (including table backups) keep the standard margin.
        self.assertEqual(crop_region(self.page, self.box).size, (270, 130))

    def test_crossing_text_is_not_cut_in_half_or_erased(self):
        self.signature()
        self.draw.rectangle((60, 269, 443, 274), fill="navy")
        self.draw.rectangle((80, 430, 320, 437), fill="navy")
        item, expanded = self.prepare()
        self.assertEqual(expanded, {3})
        self.assert_pixels(item, self.scan.crop((55, 247, 449, 469)))

    def test_clipped_grid_and_dense_photo_keep_regular_margin(self):
        self.signature()
        for y in range(310, 400, 18):
            self.draw.line((136, y, 363, y), fill="black")
        for photo in (False, True):
            if photo:
                self.draw.rectangle((145, 300, 320, 380), fill="black")
            item, expanded = self.prepare()
            self.assertFalse(expanded)
            self.assert_pixels(item, crop_region(self.page, self.box))

    def test_nearby_marks_do_not_bridge_a_gap(self):
        self.signature(start=283, end=416)
        for y in (269, 424):
            self.draw.rectangle((210, y, 310, y + 5), fill="black")
        item, expanded = self.prepare()
        self.assertFalse(expanded)
        self.assertEqual(inspect_picture(item), "edges")

    def test_unbounded_strokes_keep_the_warning_and_fallback(self):
        self.signature(start=0, end=699)
        item, expanded = self.prepare()
        self.assertFalse(expanded)
        self.assertEqual(inspect_picture(item), "edges")
        self.assert_pixels(item, crop_region(self.page, self.box))
