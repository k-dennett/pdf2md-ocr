"""Exercise real crops from synthetic model replies without loading OCR models."""

import base64
import re
import unittest
from importlib.util import find_spec
from io import BytesIO
from types import SimpleNamespace

from pdf2md_ocr.images import (
    crop_region,
    generate_picture_images,
    inspect_picture,
    padded_picture,
    page_coverage,
)
from pdf2md_ocr.models import DEFAULT_MODEL, MODELS


class PageCoverageTests(unittest.TestCase):
    def test_missing_scan_is_unknown(self):
        self.assertEqual(page_coverage(SimpleNamespace(image=None), []), (None, False))

    @unittest.skipUnless(find_spec("PIL"), "Pillow required")
    def test_blank_scan_and_isolated_dust(self):
        from PIL import Image

        image = Image.new("RGB", (240, 320), "white")
        page = SimpleNamespace(
            image=SimpleNamespace(pil_image=image), size=SimpleNamespace(width=240, height=320)
        )
        self.assertEqual(page_coverage(page, []), (False, False))
        image.putpixel((25, 75), (0, 0, 0))
        self.assertEqual(page_coverage(page, []), (False, False))

    @unittest.skipUnless(find_spec("PIL"), "Pillow required")
    def test_uncovered_middle_block_at_both_page_scales_leaves_scan_intact(self):
        from PIL import Image

        # A grayscale scan larger than the preview exercises both masking
        # and resizing. The middle block should remain visible in the gap.
        image = Image.new("L", (900, 1200), 255)
        regions = [(80, 120, 740, 240), (80, 400, 740, 520), (80, 900, 740, 1020)]
        for region in regions:
            image.paste(0, region)
        original = image.tobytes()

        def box(region, scale):
            left, top, right, bottom = (coordinate / scale for coordinate in region)
            rect = SimpleNamespace(l=left, t=top, r=right, b=bottom)
            return SimpleNamespace(to_top_left_origin=lambda page_height: rect)

        for scale in (1, 2):
            with self.subTest(scale=scale):
                page = SimpleNamespace(
                    image=SimpleNamespace(pil_image=image),
                    size=SimpleNamespace(width=900 / scale, height=1200 / scale),
                )
                boxes = [box(region, scale) for region in regions]
                self.assertEqual(page_coverage(page, [boxes[0], boxes[2]]), (True, True))
                self.assertEqual(page_coverage(page, boxes), (True, False))
                self.assertEqual(image.size, (900, 1200))
                self.assertEqual(image.tobytes(), original)

    @unittest.skipUnless(find_spec("docling_core"), "Docling Core required")
    def test_bottom_left_coordinates(self):
        from docling_core.types.doc import BoundingBox, CoordOrigin, Size
        from PIL import Image

        image = Image.new("L", (300, 400), 255)
        image.paste(0, (60, 300, 180, 380))
        page = SimpleNamespace(image=SimpleNamespace(pil_image=image), size=Size(width=150, height=200))
        box = BoundingBox(l=30, t=50, r=90, b=10, coord_origin=CoordOrigin.BOTTOMLEFT)
        self.assertEqual(page_coverage(page, [box]), (True, False))


@unittest.skipUnless(find_spec("docling_core"), "Docling Core required")
class CropTests(unittest.TestCase):
    def setUp(self):
        from docling_core.types.doc import BoundingBox, Size
        from PIL import Image

        self.image = Image.new("RGB", (800, 1000), "white")
        self.page = SimpleNamespace(
            page_no=26, image=SimpleNamespace(pil_image=self.image, dpi=144),
            size=Size(width=400, height=500),
        )
        self.box = BoundingBox(l=100, t=200, r=300, b=300)

    def test_recovers_table_borders_without_the_nearby_caption(self):
        # The model ends the crop a few pixels before the right and bottom
        # borders. Just expanding the box also brings in text from above.
        from PIL import ImageDraw

        draw = ImageDraw.Draw(self.image)
        draw.rectangle((200, 400, 603, 602), outline="black", width=2)
        draw.rectangle((300, 392, 500, 394), fill="red")
        crop = crop_region(self.page, self.box)
        self.assertEqual(crop.size, (416, 213))
        self.assertEqual(crop.getpixel((411, 110)), (0, 0, 0))
        self.assertEqual(crop.getpixel((200, 207)), (0, 0, 0))
        self.assertEqual(crop.getpixel((0, 0)), (255, 255, 255))
        self.assertEqual(crop.getpixel((200, 0)), (255, 255, 255))

    def test_bottom_origin_and_pixel_coordinates_produce_the_same_crop(self):
        from docling_core.types.doc import BoundingBox, CoordOrigin, Size

        self.image.paste("red", (232, 412, 267, 445))
        bottom = BoundingBox(l=100, t=300, r=300, b=200, coord_origin=CoordOrigin.BOTTOMLEFT)
        expected = crop_region(self.page, bottom)
        self.assertEqual(expected.size, (416, 216))
        self.assertEqual(expected.getpixel((40, 20)), (255, 0, 0))
        self.page.size = Size(width=800, height=1000)
        self.assertEqual(crop_region(self.page, self.box.scaled(2)), expected)

    def test_page_edges_do_not_introduce_black_pixels(self):
        from docling_core.types.doc import BoundingBox

        self.image.putpixel((799, 999), (120, 120, 120))
        crop = crop_region(self.page, BoundingBox(l=390.2, t=490.1, r=402, b=504))
        self.assertEqual(crop.size, (28, 28))
        self.assertEqual(crop.getextrema(), ((120, 255),) * 3)

    def test_missing_or_unusable_regions_do_not_replace_the_original(self):
        from docling_core.types.doc import BoundingBox

        item = SimpleNamespace(prov=[SimpleNamespace(page_no=26, bbox=self.box)])
        for color in ("black", "white"):
            self.image.paste(color, (0, 0, *self.image.size))
            self.assertIsNone(crop_region(self.page, self.box))
            self.assertIs(padded_picture(self.page, item), item)
        self.image.paste("red", (0, 0, *self.image.size))
        for left, right in ((300, 300), (301, 300), (400, 420), (-100, -2), (0, float("inf"))):
            box = BoundingBox(l=left, t=50, r=right, b=100)
            self.assertIsNone(crop_region(self.page, box))
        self.page.page_no = 27
        self.assertIs(padded_picture(self.page, item), item)
        self.page.image = None
        self.assertIsNone(crop_region(self.page, self.box))


class PictureTests(unittest.TestCase):
    def test_only_unlimited_requires_a_second_pipeline_crop(self):
        for model in MODELS:
            with self.subTest(model=model):
                self.assertFalse(generate_picture_images(False, model))
                self.assertEqual(generate_picture_images(True, model), model == DEFAULT_MODEL)

    def test_picture_without_an_image(self):
        self.assertEqual(inspect_picture(SimpleNamespace(image=None)), "missing")

    @unittest.skipUnless(find_spec("PIL"), "Pillow required")
    def test_inspect_visible_pixels(self):
        from PIL import Image

        def inspect(image):
            return inspect_picture(SimpleNamespace(image=SimpleNamespace(pil_image=image)))

        self.assertEqual(inspect(None), "missing")
        self.assertEqual(inspect(object()), "invalid")
        self.assertEqual(inspect(Image.new("RGB", (0, 1))), "invalid")
        self.assertEqual(inspect(Image.new("RGB", (10, 10))), "black")
        self.assertEqual(inspect(Image.new("L", (10, 10), 255)), "blank")
        signature = Image.new("RGBA", (100, 100), (0, 0, 0, 0))
        self.assertEqual(inspect(signature), "blank")
        signature.putpixel((7, 4), (0, 0, 0, 255))
        self.assertIsNone(inspect(signature))
        signature.close()
        self.assertEqual(inspect(signature), "invalid")

    @unittest.skipUnless(find_spec("docling"), "Full installation required")
    def test_embedded_picture_keeps_position_and_resolution(self):
        from docling.pipeline.vlm_pipeline import VlmPipeline
        from docling.utils.unlimited_ocr2_utils import parse_unlimited_ocr2
        from docling_core.types.doc import ImageRefMode, Size
        from PIL import Image

        # The figure sits beyond the midpoint. Applying the scale twice
        # would sample entirely outside the page and produce a black PNG.
        image = Image.new("RGB", (300, 400), "white")
        image.paste("red", (180, 240, 240, 320))
        page = SimpleNamespace(image=image, size=Size(width=150, height=200))
        for model in ("granite_docling", "smoldocling", DEFAULT_MODEL):
            with self.subTest(model=model):
                if model == DEFAULT_MODEL:
                    doc = parse_unlimited_ocr2(
                        "<PAGE><BLOCK>figure[600,600,799,799]<FORK>[figure]",
                        original_page_size=page.size,
                        page_no=1,
                        page_image=image,
                    )
                else:
                    doc = VlmPipeline._doctags_page_document(
                        "<picture><loc_300><loc_300><loc_400><loc_400></picture>", image
                    )
                options = SimpleNamespace(
                    generate_picture_images=generate_picture_images(True, model),
                    generate_page_images=True,
                    images_scale=2.0,
                )
                pipeline = SimpleNamespace(force_backend_text=False, pipeline_options=options)
                VlmPipeline._finalize_page_output(pipeline, doc, page)
                self.assertIsNone(inspect_picture(doc.pictures[0]))
                text = doc.export_to_markdown(image_mode=ImageRefMode.PLACEHOLDER)
                self.assertIn("<!-- image -->", text)
                embedded = doc.export_to_markdown(image_mode=ImageRefMode.EMBEDDED)
                data = re.search(r"data:image/png;base64,([^)]+)", embedded)
                self.assertIsNotNone(data)
                with Image.open(BytesIO(base64.b64decode(data[1]))) as crop:
                    self.assertEqual(crop.size, (60, 80))
                    self.assertEqual(crop.getextrema(), ((255, 255), (0, 0), (0, 0)))

                item = doc.pictures[0]
                expanded = padded_picture(doc.pages[1], item)
                self.assertIsNot(expanded, item)
                self.assertEqual(expanded.image.dpi, 144)
                self.assertEqual(expanded.image.pil_image.size, (66, 86))
                self.assertEqual(expanded.image.pil_image.getpixel((3, 3)), (255, 0, 0))
                self.assertEqual(expanded.image.pil_image.getpixel((2, 2)), (255, 255, 255))
                self.assertEqual(doc.export_to_markdown(image_mode=ImageRefMode.EMBEDDED), embedded)


@unittest.skipUnless(find_spec("docling_core"), "Docling Core required")
class RuledFormTests(unittest.TestCase):
    def setUp(self):
        from docling_core.types.doc import BoundingBox, ImageRef, Size
        from PIL import Image, ImageDraw

        self.scan = Image.new("L", (480, 700), 255)
        self.draw = ImageDraw.Draw(self.scan)
        for y in range(160, 461, 20):
            self.draw.line((40, y, 440, y), fill=0)
        self.page = SimpleNamespace(page_no=3, size=Size(width=240, height=350), image=None)
        self.box = BoundingBox(l=20, t=80, r=220, b=230)
        self.ref = ImageRef

    def regions(self, rows=None, pictures=()):
        from pdf2md_ocr.tables import _regions

        self.page.image = self.ref.from_pil(self.scan, dpi=144)
        tables = []
        if rows is not None:
            cell = SimpleNamespace(text="Fecha")
            data = SimpleNamespace(num_rows=rows, num_cols=2, table_cells=[cell])
            tables.append(SimpleNamespace(prov=[SimpleNamespace(bbox=self.box)], data=data))
        return list(_regions(self.page, tables, pictures, ""))

    def test_horizontal_lines_and_decorative_borders_are_not_tables(self):
        self.assertEqual(self.regions(), [])
        for x in (40, 440):
            self.draw.line((x, 160, x, 460), fill=0)
        self.assertEqual(self.regions(), [])

    def test_restore_only_unrepresented_or_mostly_missing_rows(self):
        for x in (40, 170, 440):
            self.draw.line((x, 160, x, 460), fill=0)
        for rows in [None, 3]:
            boxes = self.regions(rows=rows)
            self.assertEqual(len(boxes), 1)
            self.assertGreater(boxes[0].intersection_over_union(self.box), 0.95)
        self.assertEqual(self.regions(rows=15), [])
        already_shown = SimpleNamespace(image=self.page.image, prov=[SimpleNamespace(bbox=self.box)])
        self.assertEqual(self.regions(pictures=[already_shown]), [])

    def test_whole_grid_includes_header_outside_the_predicted_box(self):
        from pdf2md_ocr.tables import _regions

        for x in (40, 170, 440):
            self.draw.line((x, 160, x, 460), fill=0)
        self.page.image = self.ref.from_pil(self.scan, dpi=144)
        partial = self.box.model_copy(update={"t": 98})
        data = SimpleNamespace(num_rows=0, num_cols=0, table_cells=[])
        table = SimpleNamespace(prov=[SimpleNamespace(bbox=partial)], data=data)
        boxes = list(_regions(self.page, [table], [], ""))
        self.assertEqual(len(boxes), 1)
        self.assertLessEqual(boxes[0].t, self.box.t)
        self.assertGreaterEqual(boxes[0].b, self.box.b)

    def test_ink_cut_across_opposite_edges_is_flagged(self):
        def check():
            return inspect_picture(SimpleNamespace(image=self.ref.from_pil(self.scan, dpi=144)))

        self.assertIsNone(check())
        self.draw.line((85, 0, 85, 699), fill=0, width=4)
        self.assertEqual(check(), "edges")
