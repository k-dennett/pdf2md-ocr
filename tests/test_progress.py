import unittest

from pdf2md_ocr.progress import Progress


class ProgressTests(unittest.TestCase):
    def test_eta_needs_both_five_pages_and_thirty_seconds(self):
        progress = Progress()
        progress.processing_started_at = 100
        self.assertEqual(progress.estimate_remaining(130, 4, 15), "--:--:--")
        self.assertEqual(progress.estimate_remaining(129, 5, 15), "--:--:--")
        self.assertEqual(progress.estimate_remaining(130, 5, 15), "0:01:00")

    def test_completed_short_document_always_shows_zero(self):
        progress = Progress()
        self.assertEqual(progress.estimate_remaining(10, 3, 3), "0:00:00")
