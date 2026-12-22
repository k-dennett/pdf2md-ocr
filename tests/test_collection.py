"""Trace Markdown back to PDF pages and reconcile review decisions without OCR."""

import base64
import io
import json
import unittest
from contextlib import closing, redirect_stderr, redirect_stdout
from importlib.resources import files
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import unquote

from jsonschema import Draft202012Validator
from PIL import Image

from examples import locate
from pdf2md_ocr import cli
from pdf2md_ocr.locations import PageLocator
from pdf2md_ocr.provenance import trace_page

if __package__:
    from .test_native import add_text, pdfium
    from .test_visual_review import correction, section
else:
    from test_native import add_text, pdfium
    from test_visual_review import correction, section


def embedded(image):
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return "![Mapa](data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode() + ")"


class CollectionTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.pdf = self.root / "pdf/grupo A/Acta #1.pdf"
        self.pdf.parent.mkdir(parents=True)
        self.md = self.root / "md/grupo A/Acta #1.md"
        self.md.parent.mkdir(parents=True)
        self.output = self.root / "out"
        self.folder = self.output / "reports/critical"
        self.path = self.folder / "collection.json"
        self.decisions = self.root / "decisions.json"
        with pdfium.PdfDocument.new() as doc:
            for rows in [
                ["Texto de la primera pagina.", "Un titulo", "Un titulo", "Zona Abril Julio",
                 "Norte 8 4", "Sur 4 8", "Rige el articulo 15."],
                ["Otra pagina. Una cita unica.", "Folio 12345."],
            ]:
                with closing(doc.new_page(500, 700)) as page:
                    for i, row in enumerate(rows):
                        add_text(page, row, y=650-60*i)
                    page.gen_content()
            doc.save(self.pdf)
        self.md.write_text(section(1, "Texto de la primera pagina.\n\nUn titulo\n\n"
                                   "| Zona | Abril | Julio |\n|---|---|---|\n| Norte | 8 | 4 |\n| Sur | 4 | 8 |\n\n"
                                   "<!-- image -->\n\nRige el artículo 16.") +
                           section(2, "Otra pagina. Una cita unica.\n\nFolio 12345."))

    def invoke(self, *options, status=0, export=True):
        args = ["cmd", "--input", str(self.root / "pdf"), "--output", str(self.output),
                "--audit", str(self.root / "md"), *map(str, options)]
        if export:
            args.append("--export-json")
        output = io.StringIO()
        with patch("sys.argv", args), redirect_stdout(output), redirect_stderr(output), \
                patch.object(cli, "load_converter", side_effect=AssertionError):
            self.assertEqual(cli.run(), status, output.getvalue())
        if self.path.exists():
            return json.loads(self.path.read_text())

    def test_viewer_is_optional_and_links_are_relative(self):
        data = self.invoke()
        self.assertFalse((self.folder / "index.html").exists())
        schema = json.loads(files("pdf2md_ocr").joinpath("collection.schema.json").read_text())
        Draft202012Validator.check_schema(schema)
        Draft202012Validator(schema).validate(data)
        doc, = data["documents"]
        self.assertEqual(doc["pdf"], "grupo A/Acta #1.pdf")
        self.assertEqual((self.folder/unquote(doc["href"])).resolve(), self.pdf.resolve())
        self.assertNotIn(str(self.root), self.path.read_text())
        self.assertTrue(doc["pages"][1]["href"].endswith("Acta%20%231.pdf#page=2"))
        self.assertEqual(data["summary"]["pages"], 2)
        self.assertEqual(data["summary"]["pending"], 1)
        self.assertEqual(data["summary"]["critical"], 1)
        self.assertIn("Acta%20%231.pdf#page=1", (self.folder/"REVISIONES.md").read_text())

    def test_context_locates_repeated_cells_but_ambiguous_title_has_no_box(self):
        page = self.invoke()["documents"][0]["pages"][0]
        first, repeated, table, figure, _ = page["elements"]
        self.assertEqual(first["type"], "paragraph")
        self.assertEqual(first["location"], "pdf_text")
        self.assertAlmostEqual(first["bbox"][0], .08, delta=.01)
        self.assertLess(first["bbox"][1], .09)
        self.assertEqual((repeated["location"], repeated["bbox"]), ("ambiguous", None))
        self.assertEqual(table["type"], "table")
        self.assertEqual(table["location"], "pdf_text")
        self.assertTrue(table["regular"])
        a, b = [c for c in table["cells"] if c["text"] == "8"]
        self.assertEqual([(c["row"], c["column"]) for c in (a, b)], [(1, 2), (2, 3)])
        self.assertLess(a["bbox"][1], b["bbox"][1])
        self.assertEqual(figure["type"], "figure")
        self.assertIsNone(figure["bbox"])

    def test_sparse_selection_keeps_ids_and_numbers(self):
        all_pages = self.invoke()["documents"][0]["pages"]
        just_second = self.invoke("--pages", "2")["documents"][0]["pages"]
        self.assertEqual(just_second, all_pages[1:])
        self.assertEqual(just_second[0]["number"], 2)

    def test_continuation_is_a_link_not_a_merge(self):
        head = "| Zona | Abril | Julio |\n|---|---|---|\n"
        left = head + "| Norte | 8 | 4 |\n| Sur | 4 |  |"
        for body, kind in [
            (head + "| | | 8 |", "split_row"),
            (head + "| Centro | 9 | 3 |", "repeated_header"),
            (head.replace("Julio", "Junio") + "| Centro | 9 | 3 |", "changed_columns"),
        ]:
            with self.subTest(kind=kind):
                text = section(1, left) + section(2, body)
                self.md.write_text(text)
                data = self.invoke()
                schema = json.loads(files("pdf2md_ocr").joinpath("collection.schema.json").read_text())
                Draft202012Validator(schema).validate(data)
                doc, = data["documents"]
                first, second = doc["pages"]
                table, = second["elements"]
                self.assertEqual(table["possible_continuation"],
                                 {"previous_id": first["elements"][0]["id"], "kind": kind})
                self.assertEqual(len(first["elements"][0]["cells"]), 9)
                self.assertEqual(len(table["cells"]), 6)
                self.assertIn("Posibles continuaciones", (self.folder / unquote(doc["report"])).read_text())
                self.assertEqual(self.md.read_text(), text)
                if kind != "repeated_header":
                    self.assertTrue(any("entre páginas 1 y 2" in i["reason"] for i in second["review"]["items"]))
                page, = self.invoke("--pages", "2")["documents"][0]["pages"]
                self.assertNotIn("possible_continuation", page["elements"][0])

    def test_similar_but_unrelated_tables_keep_their_own_context(self):
        head = "| Zona | Abril | Julio |\n|---|---|---|\n"
        left = head + "| Norte | 8 | 4 |"
        right = head + "| Sur | 4 | 8 |"
        for pair in [(left, "## Grupo 2\n\n" + right), (left + "\n\nFin del registro.", right),
                     (left, left), (left, right.replace("Zona", "Categoría")),
                     (left, right.replace("Abril", "Julio"))]:
            self.md.write_text(section(1, pair[0]) + section(2, pair[1]))
            doc, = self.invoke()["documents"]
            self.assertNotIn("possible_continuation", doc["pages"][-1]["elements"][-1])
            self.assertNotIn("Posibles continuaciones", (self.folder / unquote(doc["report"])).read_text())

    def test_lookup_example_extracts_one_cell_and_refuses_ambiguous_crops(self):
        table = self.invoke()["documents"][0]["pages"][0]["elements"][2]
        crop = self.root / "value.png"
        base = ["locate", str(self.path), "--input", str(self.root / "pdf"), "--crop", str(crop)]
        stream = io.StringIO()
        with patch("sys.argv", base + ["--id", table["id"], "--cell", "1", "2"]), redirect_stdout(stream):
            locate.main()
        self.assertIn("fila 1 · columna 2", stream.getvalue())
        with Image.open(crop) as image:
            self.assertLess(image.width, 200)
            self.assertLess(image.height, 200)
            image.verify()
        for term in ("Un titulo", "8"):
            destination = self.root / (term + ".png")
            args = [*base[:-1], str(destination), "--find", term]
            with patch("sys.argv", args), redirect_stdout(stream), redirect_stderr(stream), self.assertRaises(SystemExit):
                locate.main()
            self.assertFalse(destination.exists())

    def test_summary_without_export_and_dry_run(self):
        self.invoke("--dry-run")
        self.assertFalse(self.output.exists())
        self.invoke(export=False)
        self.assertFalse(self.path.exists())
        self.assertTrue((self.folder/"REVISIONES.md").is_file())

    def test_unknown_pdf_and_missing_page_are_not_successes(self):
        self.md.write_text(section(2, "Folio 12345."))
        (self.pdf.parent / "another.pdf").write_bytes(self.pdf.read_bytes())
        data = self.invoke(status=1)
        self.assertEqual(data["failed"], ["grupo A/another.pdf"])
        self.assertEqual(data["summary"]["failed"], 1)
        page = data["documents"][0]["pages"][0]
        self.assertEqual(page["review"]["source"], "missing")
        self.assertEqual(page["elements"], [])
        self.assertEqual(page["review"]["status"], "pending")

    def test_replayed_corrections_and_confirmations_are_distinct_from_stale(self):
        self.invoke("--visual-review")
        html = (self.folder / "index.html").read_text()
        doc = json.loads(html.split('id="review-data">')[1].split("</script>")[0])["docs"][0]
        first, second = doc["pages"]
        other = second["items"][0]
        records = {**correction(first, "16", "15"),
                   other["id"]: {"action": "confirm", "revision": other["revision"]}}
        self.decisions.write_text(json.dumps({"version": 1, "decisions": records}))
        original = self.md.read_bytes()
        data = self.invoke("--apply-review", self.decisions)
        summary = data["summary"]
        self.assertEqual((summary["corrected"], summary["confirmed"], summary["reviewed"]), (1, 1, 1))
        # The discrepancy is resolved, but the table still lacks a comparable reference.
        self.assertEqual((summary["pending"], summary["important"], summary["critical"]), (1, 1, 0))
        reviewed = data["documents"][0]
        self.assertTrue((self.folder / unquote(reviewed["reviewed"])).is_file())
        self.assertEqual(reviewed["pages"][0]["elements"][-1]["text"], "Rige el artículo 15.")
        self.assertEqual(self.md.read_bytes(), original)
        self.md.write_bytes(original.replace(b"16", b"18"))
        changed = self.invoke("--apply-review", self.decisions)["summary"]
        self.assertEqual((changed["corrected"], changed["confirmed"], changed["stale"]), (0, 1, 1))
        self.assertEqual(changed["pending"], 1)

    def test_actual_picture_and_no_leaked_base64(self):
        with pdfium.PdfDocument(self.pdf) as doc, closing(doc[0]) as page, closing(page.render(scale=2)) as bitmap:
            img = bitmap.to_pil().crop((50, 55, 485, 128))
            markup = embedded(img)
        self.md.write_text(section(1, "Antes " + markup + " después") + section(2, ""))
        elements = self.invoke()["documents"][0]["pages"][0]["elements"]
        self.assertEqual([e["type"] for e in elements], ["paragraph", "figure", "paragraph"])
        self.assertEqual(elements[1]["alt"], "Mapa")
        self.assertEqual(elements[1]["location"], "crop")
        self.assertAlmostEqual(elements[1]["bbox"][0], .05, places=4)
        self.assertNotIn("base64", self.path.read_text())

    def test_repeated_crops_and_empty_images_remain_uncertain(self):
        with pdfium.PdfDocument(self.pdf) as doc, closing(doc[0]) as page, \
                closing(page.get_textpage()) as text, closing(page.render(scale=2)) as bitmap:
            locator = PageLocator(page, text)
            repeated = bitmap.to_pil().crop((65, 175, 210, 244))
            self.assertEqual(locator.figure(embedded(repeated))["location"], "ambiguous")
            for image in (embedded(Image.new("RGB", (32, 30))), "![X](data:image/png;base64,@@)", "![X](https://example.org)"):
                self.assertIsNone(locator.figure(image)["bbox"])

    def test_rotated_page_and_nonzero_crop_origin(self):
        with pdfium.PdfDocument(self.pdf) as doc:
            with closing(doc[0]) as page:
                page.set_cropbox(20, 20, 480, 680)
                page.set_rotation(90)
            box = trace_page(doc, 1, "Texto de la primera pagina.", [])[0]["bbox"]
            self.assertTrue(.90 < box[0] < .98)
            self.assertAlmostEqual(box[1], 20/460, delta=.01)

    def test_ignore_fenced_tables_and_handle_escaped_pipes(self):
        text = "~~~\n| A | B |\n| - | - |\n~~~\n\nA | B\n---|---\nNorte\\|Sur | 18\n"
        with pdfium.PdfDocument(self.pdf) as doc:
            table, = trace_page(doc, 1, text, [])
            self.assertEqual(table["cells"][2]["text"], "Norte|Sur")
            self.assertEqual(table["line"], 6)

    def test_export_guard(self):
        with patch("sys.argv", ["cmd", "--export-json"]), redirect_stderr(io.StringIO()), \
                self.assertRaises(SystemExit):
            cli.run()
        self.folder.mkdir(parents=True)
        self.path.write_bytes(self.md.read_bytes())
        args = ["cmd", "--input", str(self.pdf), "--audit", str(self.path),
                "--output", str(self.output), "--export-json"]
        with patch("sys.argv", args), redirect_stderr(io.StringIO()):
            self.assertEqual(cli.run(), 1)
        self.assertEqual(self.path.read_bytes(), self.md.read_bytes())
