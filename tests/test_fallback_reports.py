"""Check second readings in reports, including those saved for later reuse."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from pdf2md_ocr.jobs import digest_path
from pdf2md_ocr.reports import PageReview, Review, load_review, save_review


class FallbackReportTests(unittest.TestCase):
    def setUp(self):
        self.page = PageReview(28, 362, 362, 0, 140, 1, 0, [], issues=["repetition"])
        self.review = Review("Granite Docling", 95, [self.page], fallback_model="Unlimited-OCR 2")

    def test_success_is_separate_from_pending_warnings(self):
        self.page.retry = "Se recuperó texto que el primer modelo había repetido."
        report = self.review.markdown("registro.md")
        self.assertIn("1 segunda lectura · 0:01:35", report)
        self.assertIn("## Segunda lectura · Unlimited-OCR 2", report)
        self.assertIn(f"Página 28 · {self.page.retry}", report)
        self.assertIn("Comprueba el texto recuperado", report)
        self.assertIn("lectura principal", report)
        self.assertIn("resultado final", report)
        self.assertIn("| 28 | 362 | 362 | 0 | 140 | 1 | 0 | 0 |", report)
        self.assertNotIn("repetition", report)
        self.assertFalse(self.review.warnings())

    def test_no_attempts(self):
        self.page.issues.clear()
        report = self.review.markdown("registro.md")
        self.assertIn("0 segundas lecturas", report)
        self.assertIn("Unlimited-OCR 2", report)
        self.assertIn("No se seleccionaron páginas", report)
        self.assertNotIn("texto recuperado", report)

    def test_phase_durations_survive_reuse_and_omit_inactive_phases(self):
        self.assertEqual(self.review.durations(), "")
        self.review.reading_seconds = 65.1
        self.assertNotIn("Segunda lectura", self.review.durations())
        self.review.retry_seconds = 27.8
        with TemporaryDirectory() as folder:
            output = Path(folder)
            destination = output / "with-images/test.md"
            save_review(output, destination, self.review, requested=False)
            cached = load_review(output, destination)
        self.assertEqual(cached, self.review)
        self.assertIn(
            "Lectura principal 0:01:05 · Segunda lectura 0:00:27 · Revisión y guardado 0:00:02",
            cached.markdown("test.md"),
        )

    def test_cached_review_keeps_attempts_and_remaining_warnings(self):
        self.page.retry = "Se recuperaron párrafos."
        other = PageReview(31, 400, 387, 13, 387, 1, 0, ["Comprueba la firma."])
        other.retry = "Se conservó la primera lectura."
        self.review.pages.append(other)
        self.review.pages.append(PageReview(32, 100, 99, 1, 99, 0, 0, []))
        with TemporaryDirectory() as folder:
            output = Path(folder)
            destination = output / "with-images/registro.md"
            save_review(output, destination, self.review, requested=False)
            cached = load_review(output, destination)
        self.assertEqual(cached, self.review)
        report = cached.markdown(destination.name)
        self.assertIn("2 segundas lecturas", report)
        self.assertIn(f"Página 31 · {other.retry}", report)
        self.assertNotIn("Página 32 ·", report)
        self.assertEqual(cached.warnings(), ["Página 31 · Comprueba la firma."])

    def test_old_review_has_no_fallback(self):
        data = {
            "model": "Granite Docling",
            "seconds": 95,
            "pages": [
                dict(number=28, predicted=362, body=362, margins=0, exported=362,
                     images=1, tables=0, warnings=["Hay repeticiones."])
            ],
        }
        with TemporaryDirectory() as folder:
            output = Path(folder)
            destination = output / "with-images/registro.md"
            path = digest_path(output, destination).with_suffix(".review.json")
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(data), encoding="utf-8")
            cached = load_review(output, destination)
        self.assertEqual(cached.summary(), "1 página · 1 imagen · 0 tablas · 0:01:35")
        self.assertEqual(cached.durations(), "")
        self.assertNotIn("Segunda lectura", cached.markdown(destination.name))
        self.assertEqual(cached.warnings(), ["Página 28 · Hay repeticiones."])
        self.assertEqual(cached.pages[0].issues, [])
        self.assertIsNone(cached.pages[0].retry)
