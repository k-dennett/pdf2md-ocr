"""Exercise the standard methods without loading weights or starting Apple Vision."""

import unittest
from importlib.util import find_spec
from types import SimpleNamespace
from unittest.mock import patch

from pdf2md_ocr.review import render_document
from pdf2md_ocr.standard import create_standard_converter


class StandardTests(unittest.TestCase):
    def test_unknown_method_is_rejected_before_loading_docling(self):
        with self.assertRaisesRegex(ValueError, "desconocido"):
            create_standard_converter(False, "native")

    @unittest.skipUnless(find_spec("docling_core"), "Docling Core required")
    def test_scanned_text_nested_in_a_picture_survives_both_exports(self):
        from docling_core.types.doc import (
            BoundingBox, DocItemLabel, DoclingDocument, ImageRef, ImageRefMode, ProvenanceItem, Size,
        )
        from PIL import Image

        doc = DoclingDocument(name="figura")
        doc.add_page(page_no=3, size=Size(width=500, height=700))
        area = ProvenanceItem(
            page_no=3, bbox=BoundingBox(l=100, t=300, r=300, b=200), charspan=(0, 5),
        )
        picture = doc.add_picture(
            image=ImageRef.from_pil(Image.new("RGB", (100, 120), "lightblue"), dpi=72), prov=area,
        )
        text = "Instrucciones de la actividad dentro de una figura"
        doc.add_text(text=text, parent=picture, prov=area, label=DocItemLabel.TEXT)
        result = SimpleNamespace(document=doc, pages=[])
        for images, mode in [(False, ImageRefMode.PLACEHOLDER), (True, ImageRefMode.EMBEDDED)]:
            rendered = render_document(
                result, mode, images=images, markers=True, token_limit=None, structured=True,
            )
            self.assertEqual(rendered.markdown(True).count(text), 1)
            self.assertEqual(rendered.markdown(True).count("data:image/"), int(images))
            self.assertNotIn("export_loss", rendered.pages[0].issues)

    @unittest.skipUnless(find_spec("docling"), "Full installation required")
    def test_standard_methods_use_local_models_and_preserve_page_images_for_review(self):
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import OcrMacOptions, OcrMode
        from docling.document_converter import DocumentConverter

        for engine in ("layout", "vision"):
            for images in (False, True):
                with self.subTest(engine=engine, images=images):
                    with patch.object(DocumentConverter, "initialize_pipeline") as init:
                        converter = create_standard_converter(images, engine)
                    init.assert_called_once_with(InputFormat.PDF)
                    options = converter.format_to_options[InputFormat.PDF].pipeline_options
                    self.assertFalse(options.enable_remote_services)
                    self.assertTrue(options.do_table_structure)
                    self.assertTrue(options.generate_page_images)
                    self.assertEqual(options.generate_picture_images, images)
                    self.assertEqual(options.do_ocr, engine == "vision")
                    if engine == "vision":
                        self.assertIsInstance(options.ocr_options, OcrMacOptions)
                        self.assertEqual(options.ocr_options.mode, OcrMode.FULL_PAGE)
                        self.assertEqual(options.ocr_options.lang, ["es-ES", "en-US"])
                        self.assertEqual(options.ocr_options.recognition, "accurate")
