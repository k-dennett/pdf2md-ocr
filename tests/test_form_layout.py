"""Exercise layout decisions with real Docling tables and small synthetic scans."""

import base64
import re
import unittest
from importlib.util import find_spec
from io import BytesIO
from types import SimpleNamespace as Item

from pdf2md_ocr.review import render_document
from pdf2md_ocr.tables import _excess_rows, numbered_form


FORM = (
    "<ched>Número<ched>Evaluaciones<lcel><lcel><nl>"
    "<ecel><ched>Nota<ched>Nota<ched>Final<nl>"
    + "".join(f"<fcel>{n}<ecel><ecel><ecel><nl>" for n in range(1, 6))
    + "<fcel>Observaciones<lcel><lcel><lcel><nl>"
)
HEADER = "<ched>Hora<ched>Sector<ched>Control<nl>"
REPEATED = "<fcel>Historia<ecel><ecel><nl>"


@unittest.skipUnless(find_spec("docling_core"), "Docling Core required")
class FormLayoutTests(unittest.TestCase):
    def document(self, rows, *, grid=True, caption=False):
        from docling_core.types.doc import DoclingDocument
        from docling_core.types.doc.doctags import DocTagsDocument
        from PIL import Image, ImageDraw

        scan = Image.new("RGB", (500, 500), "white")
        draw = ImageDraw.Draw(scan)
        # A nonblank crop alone must not justify replacing an editable table.
        draw.rectangle((75, 110, 95, 115), fill="black")
        if grid:
            for y in range(100, 301, 20):
                draw.line((40, y, 460, y), fill="black")
            for x in (40, 180, 320, 460):
                draw.line((x, 100, x, 300), fill="black")
        label = ""
        if caption:
            label = "<caption><loc_40><loc_60><loc_460><loc_74>Figura 2</caption>"
            # A field between the caption and the first rule of the form.
            draw.rectangle((84, 85, 94, 92), fill="red")
        raw = (
            "<text><loc_40><loc_10><loc_470><loc_50>Inicio</text>"
            f"<otsl><loc_40><loc_100><loc_460><loc_300>{label}{rows}</otsl>"
            "<text><loc_40><loc_350><loc_470><loc_410>Fin</text>"
        )
        tags = DocTagsDocument.from_doctags_and_image_pairs([raw], [scan])
        return DoclingDocument.load_from_doctags(tags)

    def render(self, doc, *, images=True, ocr=True):
        page = Item(page_no=1, predictions=Item(vlm_response=None))
        return render_document(
            Item(document=doc, pages=[page]),
            "embedded" if images else "placeholder",
            images=images,
            markers=False,
            token_limit=8000 if ocr else None,
        )

    def test_numbered_form_keeps_columns_distinct_labels_and_field_above_grid(self):
        from PIL import Image

        doc = self.document(FORM, caption=True)
        baseline = doc.export_to_markdown()
        self.assertEqual(baseline.count("Evaluaciones"), 3)
        self.assertEqual(baseline.count("Observaciones"), 4)
        for images in (True, False):
            with self.subTest(images=images):
                rendered = self.render(doc, images=images)
                rendered.format_ocr()
                text = rendered.markdown(False)
                self.assertEqual(text.count("Evaluaciones"), 1)
                self.assertEqual(text.count("Observaciones"), 1)
                self.assertEqual(text.count("Nota"), 2)
                self.assertEqual(text.count("Figura 2"), 1)
                rows = [line for line in text.splitlines() if line.startswith("|")]
                self.assertEqual([line.count("|") for line in rows], [5] * 9)
                self.assertEqual(
                    [line.split("|")[1].strip() for line in rows[3:8]], list("12345")
                )
                page = rendered.pages[0]
                self.assertEqual((page.tables, page.images), (1, int(images)))
                self.assertTrue(page.adjustments)
                if images:
                    self.assertNotIn("backup", page.issues)
                    self.assertTrue(any("referencia" in label for label in page.adjustments))
                    encoded = re.search(r"data:image/png;base64,([^)]+)", text)[1]
                    with Image.open(BytesIO(base64.b64decode(encoded))) as crop:
                        self.assertIn(
                            (255, 0, 0), [color for _, color in crop.getcolors()]
                        )
                self.assertEqual(doc.export_to_markdown(), baseline)
                self.assertFalse(doc.pictures)
        self.assertEqual(
            self.render(doc, images=False, ocr=False).markdown(False), baseline
        )

    def test_short_interrupted_or_filled_number_runs_do_not_collapse_spans(self):
        for rows in (
            FORM.replace("<fcel>3<ecel>", "<fcel>3<fcel>Aprobado"),
            FORM.replace("<fcel>3", "<fcel>8"),
            FORM.replace("<fcel>5<ecel><ecel><ecel><nl>", ""),
        ):
            with self.subTest(rows=rows):
                doc = self.document(rows)
                self.assertFalse(numbered_form(doc.tables[0]))
                baseline = doc.export_to_markdown()
                rendered = self.render(doc)
                rendered.format_ocr()
                self.assertEqual(rendered.markdown(False), baseline)
                self.assertFalse(rendered.pages[0].adjustments)

    def test_excess_empty_repeated_rows_yield_to_verified_scan_only_after_formatting(
        self,
    ):
        doc = self.document(HEADER + REPEATED * 15)
        baseline = doc.export_to_markdown()
        rendered = self.render(doc)
        original = rendered.markdown(False)
        self.assertEqual(original.count("Historia"), 15)
        self.assertEqual(rendered.pages[0].tables, 1)
        rendered.format_ocr()
        scan = re.search(r"!\[.*?\]\(data:image/[^)]+\)", original)[0]
        self.assertEqual(rendered.markdown(False), f"Inicio\n\n{scan}\n\nFin")
        self.assertEqual(rendered.original, original)
        page = rendered.pages[0]
        self.assertEqual((page.tables, page.images, page.exported), (0, 1, 2))
        self.assertNotIn("column", page.issues)
        self.assertIn("filas repetidas", page.warnings[page.issues.index("backup")])
        self.assertEqual(len(page.issues), len(page.warnings))
        self.assertTrue(page.adjustments)
        self.assertEqual(doc.export_to_markdown(), baseline)
        self.assertFalse(doc.pictures)
        plain = self.render(doc, images=False)
        plain.format_ocr()
        self.assertEqual(plain.markdown(False), baseline)

    def test_scan_alone_matching_row_counts_or_real_data_are_insufficient(self):
        for grid, row, count in (
            (False, REPEATED, 15),
            (True, REPEATED, 10),
            (True, REPEATED, 11),
            (True, "<fcel>Historia<fcel>Presente<ecel><nl>", 15),
        ):
            with self.subTest(grid=grid, row=row, count=count):
                rendered = self.render(self.document(HEADER + row * count, grid=grid))
                rendered.format_ocr()
                text = rendered.markdown(False)
                self.assertEqual(text.count("Historia"), count)
                self.assertIn("column", rendered.pages[0].issues)
                self.assertEqual(
                    (rendered.pages[0].tables, rendered.pages[0].images), (1, 1)
                )
                self.assertEqual(text, rendered.original)

    def test_faint_or_missing_rules_do_not_trigger_replacement(self):
        from PIL import Image, ImageDraw

        for shade in (208, 245):
            crop = Image.new("L", (420, 280), 255)
            draw = ImageDraw.Draw(crop)
            for y in range(10, 271, 20):
                draw.line((5, y, 415, y), fill=shade if y in (70, 130, 190) else 0)
            self.assertFalse(_excess_rows(crop, 13))

    def test_missing_scan_keeps_all_recognized_rows(self):
        doc = self.document(HEADER + REPEATED * 15)
        doc.pages[1].image = None
        rendered = self.render(doc)
        rendered.format_ocr()
        self.assertEqual(rendered.markdown(False), doc.export_to_markdown())
        self.assertEqual((rendered.pages[0].tables, rendered.pages[0].images), (1, 0))

    def test_scan_decision_does_not_override_a_recovered_table(self):
        rendered = self.render(self.document(HEADER + REPEATED * 15))
        self.assertIn(1, rendered.scan_only)
        improved = rendered.original.replace("Historia", "Ciencias", 1)
        rendered.recovered[1] = improved
        rendered.format_ocr()
        self.assertEqual(rendered.markdown(False), improved)
