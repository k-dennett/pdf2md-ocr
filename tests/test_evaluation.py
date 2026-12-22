"""Independent regression checks for the published Spanish evaluation."""

import json
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from benchmarks.evaluate import ROOT, evaluate
from benchmarks.known import verify
from benchmarks.metrics import score_page, text_score, words
from benchmarks.replay import replay
from pdf2md_ocr.critical_types import Difference


class ScoreTests(unittest.TestCase):
    def test_body_and_margins_are_distinct_even_when_a_header_is_removed(self):
        reference = "Título local\n\nEsta frase es breve.\n\nHoja 8"
        actual = "Esta **frase** es larga.\n\nHoja 8"
        self.assertEqual(text_score(reference, actual),
                         dict(body_words=4, body_errors=1, margin_words=4, margin_errors=2))
        self.assertEqual(text_score(reference, ""),
                         dict(body_words=4, body_errors=4, margin_words=4, margin_errors=4))

    def test_currency_decimal_names_and_image_data(self):
        self.assertEqual(words("**Peña**, PINO, 23,58 % ![nota](data:1234)"), ["peña", "pino", "23,58"])
        reference = "Aviso\n\nNombre: Inés Peña. Aporte: $750.000. Asistencia: 5 %.\n\nFin"
        values = {"name": "Inés Peña", "amount": "$750.000", "percent": "5 %"}
        same = reference.replace("5 %", "5%")
        self.assertFalse(score_page(reference, same, values, [])[1])
        changed = "Inés Pena. Aporte: -$750.000. Asistencia: 15%."
        score, errors = score_page(reference, changed, values, [])
        self.assertEqual(score["missed"], 3)
        self.assertEqual([e["kind"] for e in errors], list(values))

    def test_labelled_values_cannot_be_matched_by_another_number(self):
        reference = "Inicio\n\nArtículo 12. 14 días. Resolución exenta N° 598. Folio 0017-A.\n\nFin"
        values = {"article": "12", "deadline": "14 días", "resolution": "598", "folio": "0017-A"}
        actual = "Artículo 12 bis. 14 días corridos. Resolución exenta N° 88. Folio 0017-A-1.\n\n12 y 598"
        score, _ = score_page(reference, actual, values, [])
        self.assertEqual(score["field_errors"], 4)

    def test_only_a_specific_alert_with_the_correct_location_can_count_once(self):
        reference = "Informe\n\n| Zona | Sí | No |\n|---|---|---|\n| Este | 25 | 42 |\n\nFin"
        actual = reference.replace("25 | 42", "42 | 25")
        a = Difference("cell", "42", "25", "Tabla 1 · fila Este · columna Sí")
        b = Difference("cell", "25", "42", "Tabla 1 · fila Sur · columna No")
        score, errors = score_page(reference, actual, {}, [a, a, b], table=True)
        self.assertEqual((score["cells"], score["cell_errors"], score["unlocated"]), (2, 2, 0))
        self.assertEqual((score["matched"], score["missed"], score["other_alerts"]), (1, 1, 2))
        self.assertEqual([e["alert"] for e in errors], [True, False])
        missing, _ = score_page(reference, "25 42", {}, [], table=True)
        self.assertEqual((missing["unlocated"], missing["missed"]), (2, 2))

    def test_reordered_columns_and_rows_still_refer_to_the_same_cell(self):
        gold = "A\n\n| Zona | Sí | No |\n|---|---|---|\n| Este | 5 | 7 |\n| Sur | 2 | 1 |\n\nFin"
        actual = "A\n\n| Zona | No | Sí |\n|:---|---:|---|\n| Sur | 1 | 2 |\n| Este | 7 | 5 |\n\nFin"
        score, _ = score_page(gold, actual, {}, [], table=True)
        self.assertEqual(score["cell_errors"], 0)
        self.assertGreater(score["body_errors"], 0)

    def test_entire_control_set_and_known_problems(self):
        self.assertEqual(verify(), {"hits": 12, "missing": 0, "extras": 0, "controls": 60,
                                    "false_alarms": 0, "fields": 180, "cells": 72})

    def test_replay_checks_the_scores_and_ignores_conversion_only_metadata(self):
        base = Path(self.enterContext(TemporaryDirectory()))
        folder = base / "sample"
        folder.mkdir()
        for ref in (ROOT / "desarrollo/reference").glob("*.md"):
            (folder / ref.name).write_bytes(ref.read_bytes())
        args = SimpleNamespace(split="desarrollo", label="prueba", output=base / "run", baseline=None, markdown=folder)
        with redirect_stdout(StringIO()):
            self.assertEqual(evaluate(args), 0)
        recorded = json.loads((args.output / "summary.json").read_text())
        recorded["total"]["conversion_notices"] = 7
        recorded["conversion_seconds"] = 15
        (base / "sample.json").write_text(json.dumps(recorded))
        self.assertEqual(replay("desarrollo", "sample", base)["total"]["cell_errors"], 0)
        target = folder / "biblioteca.md"
        target.write_text(target.read_text().replace("Costa | 25 | 75", "Costa | 75 | 25"))
        with self.assertRaisesRegex(ValueError, "Cambió total"):
            replay("desarrollo", "sample", base)

    def test_score_existing_output_and_reject_incompatible_or_reused_results(self):
        base = Path(self.enterContext(TemporaryDirectory()))
        originals = ROOT / "desarrollo/reference"
        converted = base / "converted"
        converted.mkdir()
        for p in originals.glob("*.md"):
            (converted / p.name).write_bytes(p.read_bytes())
        args = SimpleNamespace(split="desarrollo", label="prueba", output=base / "first", baseline=None, markdown=converted)
        self.enterContext(redirect_stdout(StringIO()))
        self.assertEqual(evaluate(args), 0)
        with self.assertRaisesRegex(ValueError, "nueva"):
            evaluate(args)
        args.baseline = args.output / "summary.json"
        baseline = json.loads(args.baseline.read_text())
        self.assertEqual(baseline["pdf_table"]["checked"], 48)
        self.assertNotIn("pages", baseline["documents"][0])
        args.output = base / "next"
        target = converted / "biblioteca.md"
        target.write_text(target.read_text().replace("artículo 15", "artículo 16")
                          .replace("Costa | 25 | 75", "Costa | 75 | 25"))
        self.assertEqual(evaluate(args), 0)
        data = json.loads((args.output / "results.json").read_text())
        self.assertEqual(data["delta"]["field_errors"], 1)
        self.assertEqual(data["delta"]["matched"], 3)
        self.assertEqual(data["pdf_table"]["matched"], 2)
        self.assertEqual(data["pdf_table"]["other_alerts"], 0)
        self.assertNotIn("conversion_seconds", data)
        args.output = base / "different"
        args.split = "final"
        with self.assertRaisesRegex(ValueError, "misma muestra"):
            evaluate(args)
        self.assertFalse(args.output.exists())
        args.split = "desarrollo"
        args.markdown = originals
        with self.assertRaisesRegex(ValueError, "distintos"):
            evaluate(args)
