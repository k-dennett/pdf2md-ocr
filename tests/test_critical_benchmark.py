"""Check the known discrepancies and their scoring independently of any OCR engine."""

import unittest
from collections import Counter
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

from benchmarks.critical import CASES, Case, Expected, main, score
from pdf2md_ocr.critical import LABELS, compare_readings
from pdf2md_ocr.critical_types import Difference


class ScoreTests(unittest.TestCase):
    def test_duplicate_alert_counts_only_once(self):
        case = Case("Folio", "Folio 12", "Folio 21", (Expected("folio", "12", "21"),))
        alert = Difference("folio", "12", "21")
        self.assertEqual(score(case, [alert, alert]), ({"folio": 1}, {}, {"folio": 1}))

    def test_right_type_with_reversed_values_is_a_miss_and_a_false_alarm(self):
        case = Case("Plazo", "20 días", "30 días", (Expected("deadline", "20 días", "30 días"),))
        alert = Difference("deadline", "30 días", "20 días")
        self.assertEqual(score(case, [alert]), ({}, {"deadline": 1}, {"deadline": 1}))

    def test_cell_requires_both_labels(self):
        case = Case("Celda", "", "", (Expected("cell", "75", "25", ("Norte", "Mañana")),))
        for location in ("fila Sur · columna Mañana", "fila Norte · columna Tarde"):
            with self.subTest(location=location):
                alert = Difference("cell", "75", "25", location)
                self.assertEqual(score(case, [alert]), ({}, {"cell": 1}, {"cell": 1}))

    def test_unverifiable_table_does_not_count_as_a_detected_cell(self):
        case = Case("Celda", "", "", (Expected("cell", "75", "25"),))
        alert = Difference("table", "", "", "Tabla sin referencia")
        self.assertEqual(score(case, [alert]), ({}, {"cell": 1}, {}))


class CriticalBenchmarkTests(unittest.TestCase):
    def test_expected_alerts_and_controls(self):
        self.assertEqual({e.kind for case in CASES for e in case.expected}, set(LABELS) - {"table"})
        self.assertTrue(any(not case.expected for case in CASES))
        for case in CASES:
            with self.subTest(case=case.title):
                observed = compare_readings(case.primary, case.reference)
                expected = Counter(e.kind for e in case.expected)
                self.assertFalse(any(item.kind == "table" for item in observed), observed)
                self.assertEqual(score(case, observed), (expected, {}, {}), observed)

    def test_benchmark_fails_if_detector_is_silent(self):
        with patch("benchmarks.critical.compare_readings", return_value=[]), redirect_stdout(StringIO()):
            self.assertEqual(main(), 1)
