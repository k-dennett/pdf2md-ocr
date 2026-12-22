"""Check the exported page against the source without loading model weights."""

import unittest
from importlib.util import find_spec
from types import SimpleNamespace as Item

from pdf2md_ocr.reports import PageReview, Review
from pdf2md_ocr.review import render_and_review


def render(doc, *, predictions=None, images=False, **options):
    predictions = predictions or {}
    pages = [Item(page_no=n, predictions=Item(vlm_response=predictions.get(n))) for n in doc.pages]
    return render_and_review(
        Item(document=doc, pages=pages),
        "embedded" if images else "placeholder",
        images=images,
        token_limit=None,
        **options,
    )


class ReviewTests(unittest.TestCase):
    def test_summary_uses_singular_for_single_page_image_and_table(self):
        page = PageReview(1, None, 10, 0, 10, 1, 1, [])
        self.assertIn("1 página · 1 imagen · 1 tabla", Review("OCR", 1, [page]).summary())

    def test_no_pages_is_not_a_success(self):
        with self.assertRaisesRegex(ValueError, "ninguna página"):
            render(Item(pages={}), markers=False)

    def test_keep_unlocated_content_if_page_breaks_are_ambiguous(self):
        def export(*, page_no=None, **kwargs):
            return str(page_no) if page_no else "1 material sin ubicación 2"

        doc = Item(
            pages={1: Item(image=None), 2: Item(image=None)},
            texts=[Item(prov=[Item(page_no=n)], text=str(n), content_layer="body") for n in (1, 2)],
            tables=[],
            pictures=[],
            export_to_markdown=export,
        )
        text, _, warning = render(doc, markers=True)
        self.assertEqual(text, export())
        self.assertIn("Se omitieron las marcas", warning)

    def test_missing_table_is_not_counted_as_an_exported_table(self):
        doc = Item(
            pages={5: Item(image=None)},
            texts=[],
            pictures=[],
            tables=[Item(prov=[Item(page_no=5)], data=Item(table_cells=[]))],
            export_to_markdown=lambda **kwargs: "Nombre Fecha",
        )
        _, reviews, _ = render(doc, markers=False)
        self.assertEqual(reviews[0].tables, 0)
        self.assertIn("tablas", reviews[0].warnings[0])

    def test_unreadable_table_recognized_in_prediction(self):
        doc = Item(
            pages={5: Item(image=None)},
            texts=[],
            pictures=[],
            tables=[],
            export_to_markdown=lambda **kwargs: "Nombre Fecha",
        )
        prediction = Item(
            text="<PAGE><BLOCK>table[1,2,3,4]<FORK>Nombre Fecha",
            stop_reason=None,
            num_tokens=100,
        )
        _, reviews, _ = render(doc, markers=False, predictions={5: prediction})
        self.assertIn("reconstruir", reviews[0].warnings[0])

    def test_one_exported_table_does_not_hide_a_second_missing_one(self):
        doc = Item(
            pages={8: Item(image=None)},
            texts=[],
            pictures=[],
            tables=[],
            export_to_markdown=lambda **kwargs: "|Nombre|Fecha|\n|---|---|\nNombre Fecha",
        )
        prediction = Item(
            text="<BLOCK>table<FORK><table><tr><td>Nombre</td></tr></table>",
            stop_reason=None,
            num_tokens=100,
        )
        _, pages, _ = render(doc, markers=False, predictions={8: prediction})
        self.assertFalse(pages[0].warnings)
        prediction.text += "<BLOCK>table<FORK>Nombre Fecha"
        _, pages, _ = render(doc, markers=False, predictions={8: prediction})
        self.assertIn("reconstruir", pages[0].warnings[0])


@unittest.skipUnless(find_spec("docling_core"), "Full installation required")
class DoclingReviewTests(unittest.TestCase):
    def setUp(self):
        from docling_core.types.doc import BoundingBox, DoclingDocument, Size
        from docling_core.types.doc.document import ContentLayer, DocItemLabel, ProvenanceItem

        self.doc = DoclingDocument(name="Fixture")
        for n in [25, 26, 27]:
            self.doc.add_page(page_no=n, size=Size(width=100, height=100))

        def add(n, text, margin=False):
            self.doc.add_text(
                text=text,
                label=DocItemLabel.PAGE_HEADER if margin else DocItemLabel.TEXT,
                content_layer=ContentLayer.FURNITURE if margin else ContentLayer.BODY,
                prov=ProvenanceItem(
                    page_no=n,
                    bbox=BoundingBox(l=10, t=10, r=90, b=20),
                    charspan=(0, len(text)),
                ),
            )

        add(25, "Primera página")
        add(26, "Aviso de modificación importante para esta circular", margin=True)
        add(27, "Última página")

    def test_default_matches_original_export(self):
        text, pages, _ = render(self.doc, markers=False)
        self.assertEqual(text, self.doc.export_to_markdown())
        self.assertNotIn("Aviso", text)
        self.assertIn("--include-margins", pages[1].warnings[0])
        self.assertEqual(pages[1].exported, 0)

    def test_margins_can_be_included(self):
        text, pages, _ = render(self.doc, markers=True, include_margins=True)
        self.assertIn("<!-- Página 26 -->\n\nAviso de modificación", text)
        self.assertEqual(len(pages), 3)
        self.assertGreater(pages[1].exported, 0)
        self.assertFalse(pages[1].warnings)

    def test_prediction_class_is_hidden_but_real_caption_and_description_remain(self):
        from docling_core.types.doc import DoclingDocument
        from docling_core.types.doc.doctags import DocTagsDocument
        from docling_core.types.doc.document import DescriptionMetaField
        from PIL import Image

        raw = (
            "<doctag><picture><loc_10><loc_110><loc_490><loc_310><bar_chart>"
            "<caption><loc_10><loc_20><loc_300><loc_80>Figura 7.</caption></picture>"
            "<text><loc_30><loc_320><loc_400><loc_360>Texto real Bar chart</text></doctag>"
        )
        tags = DocTagsDocument.from_doctags_and_image_pairs([raw], [Image.new("RGB", (80, 90))])
        doc = DoclingDocument.load_from_doctags(tags)
        doc.pictures[0].meta.description = DescriptionMetaField(text="Descripción auténtica")
        self.assertEqual(doc.export_to_markdown().count("Bar chart"), 2)
        for images in (True, False):
            text, _, _ = render(doc, images=images, markers=False)
            self.assertIn("Figura 7.", text)
            self.assertIn("Texto real Bar chart", text)
            self.assertIn("Descripción auténtica", text)
            self.assertEqual(text.count("Bar chart"), 1)

    def test_rescued_form_precedes_header_and_list_on_next_page(self):
        from docling_core.types.doc import BoundingBox, DoclingDocument, ImageRef, Size
        from docling_core.types.doc.document import ContentLayer, DocItemLabel, ProvenanceItem
        from PIL import Image, ImageDraw

        scan = Image.new("L", (400, 500), 255)
        draw = ImageDraw.Draw(scan)
        for y in range(130, 271, 20):
            draw.line((30, y, 370, y), fill=0)
        for x in [30, 120, 370]:
            draw.line((x, 130, x, 270), fill=0)

        def pos(n, top):
            return ProvenanceItem(
                page_no=n, bbox=BoundingBox(l=30, t=top, r=370, b=top + 10), charspan=(0, 4)
            )

        doc = DoclingDocument(name="registro")
        for n in [25, 26]:
            doc.add_page(page_no=n, size=Size(width=400, height=500))
        doc.pages[25].image = ImageRef.from_pil(scan, dpi=72)
        doc.add_text(text="Antes", label=DocItemLabel.TEXT, prov=pos(25, 60))
        doc.add_text(
            text="Encabezado", label=DocItemLabel.PAGE_HEADER,
            content_layer=ContentLayer.FURNITURE, prov=pos(26, 10),
        )
        group = doc.add_list_group()
        doc.add_list_item(text="Elemento", parent=group, prov=pos(26, 25))
        for margins in (True, False):
            text, pages, notice = render(doc, images=True, markers=True, include_margins=margins)
            self.assertIsNone(notice)
            self.assertEqual([p.images for p in pages], [1, 0])
            first, last = text.split("<!-- Página 26 -->")
            self.assertIn("Antes", first)
            self.assertIn("data:image/", first)
            self.assertEqual("Encabezado" in last, margins)
            self.assertIn("Elemento", last)
