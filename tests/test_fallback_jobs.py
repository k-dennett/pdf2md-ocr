"""Verify reuse of outputs when selecting a second OCR model."""

import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from pdf2md_ocr import models
from pdf2md_ocr.jobs import plan_job, record_digest


class FallbackJobTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.pdf = root / "sample.pdf"
        self.pdf.write_bytes(b"sample")
        self.output = root / "output"
        self.detect = self.enterContext(patch("pdf2md_ocr.jobs.has_native_text", return_value=False))

    def plan(self, fallback=None, **options):
        return plan_job(
            self.pdf, self.pdf.parent, self.output, "both", None, False,
            fallback_model=fallback, **options,
        )

    def save(self, job, fmt):
        destination = job.destinations[fmt]
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text("Markdown")
        record_digest(self.output, destination, job.digest)

    def test_each_format_tracks_its_own_fallback(self):
        original = self.plan()
        self.save(original, "text")
        self.save(original, "images")
        second = self.plan("granite_docling")
        self.assertEqual(second.destinations, original.destinations)
        self.save(second, "images")
        self.assertEqual(set(self.plan("granite_docling").current), {"images"})
        self.assertEqual(set(self.plan().current), {"text"})
        self.assertFalse(self.plan("smoldocling").current)

    def test_fallback_revision_change_requires_new_ocr(self):
        self.save(self.plan("smoldocling"), "text")
        updated = replace(models.MODELS["smoldocling"], revision="new-revision")
        with patch.dict(models.MODELS, smoldocling=updated):
            self.assertIn("text", self.plan("smoldocling").destinations)

    def test_native_text_ignores_fallback(self):
        self.detect.return_value = True
        self.save(self.plan(), "images")
        self.assertIn("images", self.plan("smoldocling").current)
        self.assertIn("images", self.plan("smoldocling", mode="ocr").destinations)

    def test_legacy_results_are_never_reused_for_a_second_read(self):
        original = self.plan()
        old = self.output / "text_only/sample.md"
        old.parent.mkdir(parents=True)
        old.write_text("legacy")
        self.save(original, "images")
        record_digest(self.output, original.destinations["images"], original.digest.splitlines()[0])
        self.assertFalse(self.plan().destinations)
        self.assertEqual(self.plan("granite_docling").destinations, original.destinations)
