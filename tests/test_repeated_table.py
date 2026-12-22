"""Keep the original form when OCR fills a column with a repeated label."""

import unittest
from importlib.util import find_spec
from types import SimpleNamespace as Item

from pdf2md_ocr.tables import has_repeated_column, prepare_images


def column(text="Historia", *, count=10, rows=12, cols=3, **attributes):
    cells = [
        Item(text=text, start_row_offset_idx=i, start_col_offset_idx=1, **attributes)
        for i in range(count)
    ]
    return Item(data=Item(num_rows=rows, num_cols=cols, table_cells=cells))


class RepeatedColumnTests(unittest.TestCase):
    def test_requires_ten_distinct_rows_and_eighty_percent_of_the_table(self):
        table = column("Artes visuales", count=12, rows=15)
        table.data.table_cells[-1].text = "  ARTES  VISUALES "
        self.assertTrue(has_repeated_column(table))
        table.data.table_cells[-1].start_col_offset_idx = 2
        self.assertFalse(has_repeated_column(table))
        self.assertFalse(has_repeated_column(column(count=9, rows=10)))
        self.assertFalse(has_repeated_column(column(cols=2)))
        table = column()
        table.data.table_cells[-1].start_row_offset_idx = 0
        self.assertFalse(has_repeated_column(table))

    def test_ignores_merged_fields_numbers_and_empty_cells(self):
        for label in ("", "  ", "0", "5,2", "12:30", "---", "X"):
            with self.subTest(label=label):
                self.assertFalse(has_repeated_column(column(label)))
        for attr in ("row_span", "col_span"):
            with self.subTest(attr=attr):
                self.assertFalse(has_repeated_column(column(**{attr: 2})))
        self.assertFalse(has_repeated_column(column(end_col_offset_idx=3)))
        self.assertFalse(has_repeated_column(Item(data=Item(table_cells=[Item(text="Hora")]))))


@unittest.skipUnless(find_spec("docling_core"), "Docling Core required")
class RepeatedTableCropTests(unittest.TestCase):
    def test_reference_image_is_optional_and_preserves_table_order_and_original(self):
        from docling_core.types.doc import DoclingDocument
        from docling_core.types.doc.doctags import DocTagsDocument
        from PIL import Image, ImageDraw

        scan = Image.new("RGB", (500, 660), "white")
        draw = ImageDraw.Draw(scan)
        for y in range(132, 397, 22):
            draw.line((40, y, 460, y), fill="black")
        for x in (40, 180, 320, 460):
            draw.line((x, 132, x, 396), fill="black")
        raw = (
            "<text><loc_40><loc_10><loc_470><loc_60>Inicio</text>"
            "<otsl><loc_40><loc_100><loc_460><loc_300>"
            "<ched>Hora<ched>Sector<ched>Asistencia<nl>"
            + "<fcel>Historia<ecel><ecel><nl>" * 11
            + "</otsl><text><loc_40><loc_350><loc_470><loc_410>Fin</text>"
        )
        tags = DocTagsDocument.from_doctags_and_image_pairs([raw], [scan])
        doc = DoclingDocument.load_from_doctags(tags)
        original = doc.export_to_markdown()
        self.assertTrue(has_repeated_column(doc.tables[0]))
        default, backups = prepare_images(doc, {})
        self.assertEqual(default.export_to_markdown(), original)
        self.assertFalse(backups)

        checked, backups = prepare_images(doc, {}, check_columns=True)
        self.assertEqual(backups, {1: 1})
        text = checked.export_to_markdown(image_mode="embedded")
        self.assertEqual(text.count("data:image"), 1)
        self.assertEqual(text.count("Historia"), 11)
        self.assertLess(text.rindex("Historia"), text.index("data:image"))
        self.assertLess(text.index("data:image"), text.index("\n\nFin"))
        self.assertEqual(doc.export_to_markdown(), original)
        self.assertFalse(doc.pictures)

        again, backups = prepare_images(checked, {}, check_columns=True)
        self.assertFalse(backups)
        self.assertEqual(len(again.pictures), 1)
