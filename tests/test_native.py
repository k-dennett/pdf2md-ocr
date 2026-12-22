"""Exercise automatic routing with small, synthetic PDFs and no OCR models."""

import ctypes
import unittest
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory

from pdf2md_ocr.native import create_native_converter, has_native_text, read_linear_text

try:
    import pypdfium2 as pdfium
except ImportError:
    pdfium = None


LINE = "A short paragraph of ordinary selectable text from a PDF."


def add_text(page, text=LINE, x=40, y=700, *, invisible=False):
    raw = pdfium.raw
    obj = pdfium.PdfObject(raw.FPDFPageObj_NewTextObj(page.pdf, b"Helvetica", 12))
    chars = (ctypes.c_ushort * (len(text) + 1))(*map(ord, text))
    if not raw.FPDFText_SetText(obj, chars):
        raise RuntimeError("Could not create the sample PDF text")
    if invisible:
        raw.FPDFTextObj_SetTextRenderMode(obj, raw.FPDF_TEXTRENDERMODE_INVISIBLE)
    obj.set_matrix(pdfium.PdfMatrix().translate(x, y))
    page.insert_obj(obj)


def add_image(page, size):
    bitmap = pdfium.PdfBitmap.new_native(20, 20, pdfium.raw.FPDFBitmap_BGR)
    bitmap.fill_rect((40, 90, 180, 255), 0, 0, 20, 20)
    image = pdfium.PdfImage.new(page.pdf)
    image.set_bitmap(bitmap)
    image.set_matrix(pdfium.PdfMatrix().scale(size, size).translate(40, 80))
    page.insert_obj(image)


@unittest.skipUnless(pdfium, "PDF detection requires pypdfium2")
class NativeTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "test.pdf"

    def write_pages(self, *draw_pages):
        with pdfium.PdfDocument.new() as pdf:
            for draw in draw_pages:
                page = pdf.new_page(600, 800)
                draw(page)
                page.gen_content()
            pdf.save(self.path)

    def test_sample_requires_ocr_for_table_and_illustration(self):
        sample = Path(__file__).resolve().parents[1] / "examples/sample.pdf"
        self.assertTrue(sample.is_file())
        self.assertFalse(has_native_text(sample))

    def test_every_page_in_selected_range_must_have_text(self):
        self.write_pages(add_text, lambda page: add_image(page, 500), add_text)
        self.assertFalse(has_native_text(self.path))
        self.assertFalse(has_native_text(self.path, (1, 2)))
        self.assertFalse(has_native_text(self.path, (2, 3)))
        self.assertTrue(has_native_text(self.path, (1, 1)))
        self.assertTrue(has_native_text(self.path, (3, 5)))
        self.assertFalse(has_native_text(self.path, (4, 5)))

    def test_linear_reader_preserves_page_numbers_and_both_formats(self):
        self.write_pages(add_text, add_text, add_text)
        docs = read_linear_text(self.path, (2, 3), ["text", "images"])
        for doc in docs.values():
            self.assertEqual(doc.sections, {2: LINE, 3: LINE})
            self.assertEqual(doc.original, LINE + "\n\n" + LINE)
            self.assertEqual([p.number for p in doc.pages], [2, 3])
            self.assertEqual(doc.pages[0].body, doc.pages[0].exported)
        self.assertIsNot(docs["text"].pages[0], docs["images"].pages[0])

    def test_linear_reader_refuses_images_markup_hidden_text_or_multiple_columns(self):
        for make in (lambda p: add_image(p, 30), lambda p: add_text(p, x=385),
                     lambda p: add_text(p, y=670, invisible=True),
                     lambda p: add_text(p, y=670, text="<!-- Página 3 -->"),
                     lambda p: add_text(p, y=670, text="| Fila | Datos |")):
            with self.subTest(make=make):
                self.write_pages(add_text, lambda p: (add_text(p), make(p)))
                self.assertIsNone(read_linear_text(self.path, (1, 2), ["text"]))

    def test_ambiguous_pages_use_ocr(self):
        self.write_pages(
            lambda page: add_text(page, "Page 1"),
            lambda page: add_text(page, invisible=True),
            lambda page: (add_text(page), add_image(page, 500)),
            lambda page: (add_text(page), add_text(page, "Total", x=450)),
            lambda page: None,
        )
        for number in range(1, 6):
            with self.subTest(page=number):
                self.assertFalse(has_native_text(self.path, (number, number)))

    def test_unreadable_pdf_defers_to_converter(self):
        self.path.write_bytes(b"not a PDF")
        self.assertFalse(has_native_text(self.path))

    def test_logo_does_not_require_ocr(self):
        self.write_pages(lambda page: (add_text(page), add_image(page, 50)))
        self.assertTrue(has_native_text(self.path))

    @unittest.skipUnless(find_spec("docling"), "Full installation required")
    def test_native_converter_exports_selected_text_and_picture(self):
        from docling_core.types.doc import ImageRefMode

        self.write_pages(
            lambda page: add_text(page, "Page to skip"),
            lambda page: (add_text(page), add_image(page, 50)),
        )
        converter = create_native_converter(include_images=True)
        result = converter.convert(self.path, page_range=(2, 2))
        self.assertEqual(result.status, "success")
        text = result.document.export_to_markdown(image_mode=ImageRefMode.PLACEHOLDER)
        embedded = result.document.export_to_markdown(image_mode=ImageRefMode.EMBEDDED)
        self.assertIn(LINE, text)
        self.assertNotIn("Page to skip", text)
        self.assertIn("<!-- image -->", text)
        self.assertIn("data:image/", embedded)
