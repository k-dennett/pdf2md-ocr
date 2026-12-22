"""Controles de los paquetes de revisión con respuestas simuladas."""

import csv
import json
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from benchmarks import human


class HumanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases, cls.samples = human.materials()

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.sheet = self.root / "hoja.csv"

    def test_portable_packages_keep_answers_and_manual_pages_separate(self):
        folder = self.root / "validación humana"
        with redirect_stdout(StringIO()):
            human.prepare(folder, self.cases, self.samples)
        with self.assertRaises(FileExistsError):
            human.prepare(folder, self.cases, self.samples)
        with ZipFile(folder / "referencias.zip") as archive:
            self.assertEqual(sum(p.endswith(".pdf") for p in archive.namelist()), 12)
            self.assertIn("datos.md", archive.namelist())
            archive.extract("cotejo.csv", self.root)
            self.assertEqual(human.read_sheet(self.root / "cotejo.csv", human.PAGES),
                             list(human.checklist(self.cases)))
        for turn, order in enumerate(human.ORDERS, 1):
            with self.subTest(turn=turn), ZipFile(folder / f"turno-{turn}.zip") as archive:
                names = archive.namelist()
                self.assertEqual(sum(n.endswith(".pdf") for n in names), 6)
                self.assertEqual(sum(n.endswith(".md") for n in names), 6)
                self.assertFalse(any("referenc" in n or "biblioteca" in n for n in names))
                html, = [n for n in names if n.endswith(".html")]
                self.assertIn("-asistida/", html)
                self.assertFalse(any("-manual/reports" in n for n in names))
                page = archive.read(html).decode()
                data = json.loads(page.split('id="review-data">')[1].split("</script>")[0])
                self.assertFalse(data["decisions"])
                self.assertEqual(len(data["docs"]), 3)
                reports = []
                for doc in data["docs"]:
                    self.assertEqual(doc["pdf"], "../../pdf/" + doc["name"])
                    self.assertIn(html.split("/")[0] + "/pdf/" + doc["name"], names)
                    self.assertEqual([p["number"] for p in doc["pages"]], [1, 4])
                    for p in doc["pages"]:
                        self.assertEqual(p["source"], "Texto del PDF")
                        self.assertIn(str(Path(html).parent / p["image"]), names)
                        reports.extend(item["code"] for item in p["items"])
                self.assertCountEqual(reports, ["article", "deadline", "cell", "cell", "cell", "manual", "manual"])
                archive.extract("respuestas.csv", self.root)
                sheet = self.root / "respuestas.csv"
                self.assertEqual(human.read_sheet(sheet, human.FIELDS),
                                 [row + [""] for row, _ in human.trial_rows(order, self.samples)])
                with self.assertRaisesRegex(ValueError, "Indica ok"):
                    human.score(sheet, self.samples)

    def test_reference_check_requires_all_pages_and_documented_disagreements(self):
        rows = list(human.checklist(self.cases))
        self.assertEqual(len(rows), 60)

        def check():
            human.write_sheet(self.sheet, human.PAGES, rows)
            with redirect_stdout(StringIO()):
                return human.check_references(self.sheet, self.cases)

        self.assertFalse(check())
        for row in rows:
            row[2:6] = [mark or "ok" for mark in row[2:6]]
        self.assertTrue(check())
        rows[3][5] = "revisar"
        with self.assertRaisesRegex(ValueError, "explicar"):
            check()
        rows[3][-1] = "Diferencia en la segunda columna"
        self.assertFalse(check())
        rows[1] = rows[0]
        with self.assertRaisesRegex(ValueError, "orden"):
            check()
        rows.pop()
        with self.assertRaisesRegex(ValueError, "60 páginas"):
            check()

    def filled(self, turn):
        return [row + [answer or ("60" if row[1] == "manual" else "35")]
                for row, answer in human.trial_rows(human.ORDERS[turn - 1], self.samples)]

    def test_counterbalanced_orders_and_paired_time(self):
        paths = []
        for turn in range(1, 5):
            path = self.root / f"{turn}.csv"
            paths.append(path)
            rows = self.filled(turn)
            self.assertEqual(len(rows), 50)
            human.write_sheet(path, human.FIELDS, rows)
            actual, pair = human.score(path, self.samples)
            self.assertEqual(actual, turn)
            for stats in pair.values():
                self.assertEqual((stats["fixed"], stats["controls"]), (5, 19))
        self.assertEqual(len({o[0] for o in human.ORDERS}), 4)
        with redirect_stdout(StringIO()) as stream:
            human.summarize(paths, self.samples)
        self.assertIn("4/4", stream.getvalue())
        self.assertIn("Resumen · manual · Mediana 60 s · Aciertos 20/20", stream.getvalue())
        self.assertIn("Resumen · asistida · Mediana 35 s · Aciertos 20/20", stream.getvalue())
        self.assertIn("25 s", stream.getvalue())
        with self.assertRaisesRegex(ValueError, "repetido"):
            human.summarize(paths * 2, self.samples)

    def test_wrong_correction_is_neither_hit_nor_false_alarm(self):
        rows = self.filled(1)
        self.assertEqual([r[-1] for r in rows[:4]], ["ok", "24", "ok", "54"])
        rows[0][-1], rows[1][-1], rows[3][-1] = "11", "ok", "999"
        with self.sheet.open("w", encoding="utf-8", newline="") as stream:
            csv.writer(stream).writerows([human.FIELDS, *rows])
        _, pair = human.score(self.sheet, self.samples)
        self.assertEqual(pair["manual"], dict(controls=19, fixed=3, false=1, wrong=1, missed=1, seconds=60))
        self.assertEqual(pair["asistida"]["fixed"], 5)

    def test_incomplete_or_modified_return_is_rejected(self):
        rows = self.filled(1)
        for invalid in ("", "-1", "0", "minuto"):
            rows[-1][-1] = invalid
            human.write_sheet(self.sheet, human.FIELDS, rows)
            with self.assertRaisesRegex(ValueError, "segundos"):
                human.score(self.sheet, self.samples)
        rows = self.filled(1)
        for bad in (rows[1:], [rows[1], *rows[1:]], rows + [rows[-1]]):
            human.write_sheet(self.sheet, human.FIELDS, bad)
            with self.assertRaisesRegex(ValueError, "Filas"):
                human.score(self.sheet, self.samples)
