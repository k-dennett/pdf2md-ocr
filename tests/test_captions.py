"""Captions must be present in the OCR and correspond to exactly one visual."""

import unittest
from importlib.util import find_spec
from types import SimpleNamespace

from pdf2md_ocr.captions import restore_caption
from pdf2md_ocr.review import render_document


PICTURE = "![Image](data:image/png;base64,AAAA)"
TABLE = "| Hora | Nombre |\n|---|---|\n| 10 | Ana |"
CAPTION = "FIGURA N° 2. REGISTRO DEL CURSO"


class CaptionTests(unittest.TestCase):
    @unittest.skipUnless(find_spec("docling_core"), "Docling Core required")
    def test_recovered_caption_and_warning_match_the_saved_markdown(self):
        from docling_core.types.doc import DoclingDocument
        from docling_core.types.doc.doctags import DocTagsDocument
        from PIL import Image

        raw = (
            "<text><loc_20><loc_60><loc_120><loc_80>Fecha</text>"
            "<picture><loc_20><loc_100><loc_480><loc_320></picture>"
            f"<page_header><loc_40><loc_10><loc_470><loc_40>{CAPTION}</page_header>"
        )
        tags = DocTagsDocument.from_doctags_and_image_pairs([raw], [Image.new("RGB", (500, 600))])
        doc = DoclingDocument.load_from_doctags(tags)
        result = SimpleNamespace(document=doc, pages=[])
        for margins in (True, False):
            rendered = render_document(
                result, "placeholder", images=False, markers=False,
                token_limit=8000, include_margins=margins,
            )
            for markers in (True, False):
                text = rendered.markdown(markers)
                self.assertEqual(text.count(CAPTION), 1)
                self.assertNotIn("excluded_header_footer", rendered.pages[0].issues)
                self.assertEqual(bool(rendered.pages[0].adjustments), not margins)
                if not margins:
                    self.assertLess(text.index(CAPTION), text.index("Fecha"))

    def test_only_the_numbered_caption_is_restored_before_the_visual(self):
        for visual in (PICTURE, TABLE, "<!-- image -->"):
            original = f"Antes\n\n{visual}\n\nDespués"
            expected = f"Antes\n\n{CAPTION}\n\n{visual}\n\nDespués"
            self.assertEqual(restore_caption(original, ["Boletín", "22", CAPTION]), expected)
            self.assertEqual(restore_caption(expected, [CAPTION]), expected)

    def test_caption_before_table_and_backup_as_a_unit(self):
        caption = "FIGURA N 3. CORRECCIONES DEL REGISTRO."
        page = f"{TABLE}\n\n{PICTURE}\n\nDespués"
        self.assertEqual(restore_caption(page, [caption], backups=1), f"{caption}\n\n{page}")

    def test_position_can_put_margin_caption_before_form_labels(self):
        page = f"DÍA\n\nMES\n\n{TABLE}\n\n{PICTURE}"
        self.assertEqual(
            restore_caption(page, [CAPTION], backups=1, first_text=CAPTION),
            f"{CAPTION}\n\n{page}",
        )

    def test_move_trailing_caption_only_when_physically_first(self):
        body = f"FECHA\n\n{PICTURE}\n\nDespués"
        page = f"\n\n{body}\n\n{CAPTION}\n\n"
        self.assertEqual(restore_caption(page, []), page)
        self.assertEqual(restore_caption(page, [], first_text="Otra línea"), page)
        self.assertEqual(
            restore_caption(page, ["31"], first_text=CAPTION),
            f"\n\n{CAPTION}\n\n{body}\n\n",
        )
        self.assertEqual(restore_caption(body, [], first_text=CAPTION), body)

    def test_different_number_styles_are_preserved(self):
        for label in ("Figura 1.", "Tabla Nº 12:", "Figure No. 6.", "Table 20."):
            caption = f"{label} X e Y"
            self.assertEqual(restore_caption(TABLE, [caption]), f"{caption}\n\n{TABLE}")

    def test_never_repeat_caption_already_present_in_a_heading(self):
        page = f"## Figura 2. Registro del curso.\n\n{PICTURE}"
        self.assertEqual(restore_caption(page, [CAPTION]), page)

    def test_skip_ambiguous_or_missing_visuals_and_code(self):
        for page in (
            "Párrafo sin imagen",
            f"{TABLE}\n\n{PICTURE}",
            f"{PICTURE}\n\n{PICTURE}",
            f"```md\n\n{TABLE}\n\n```",
        ):
            self.assertEqual(restore_caption(page, [CAPTION]), page)
        page = f"{TABLE}\n\nOtro párrafo\n\n{PICTURE}"
        self.assertEqual(restore_caption(page, [CAPTION], backups=1), page)

    def test_skip_ambiguous_headers_page_numbers_and_markup(self):
        for margins in (
            [CAPTION, "Figura 3. Otra ilustración."],
            ["Tabla de contenidos", "En la figura 2. Ver detalles.", "25"],
            ["FIGURA N° 5."],
            ["Tabla 3. [Enlace](https://example.org)"],
            ["Tabla 3. Cabecera\nPie de página"],
        ):
            self.assertEqual(restore_caption(PICTURE, margins), PICTURE)
