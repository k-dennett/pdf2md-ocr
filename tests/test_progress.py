import unittest
from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch

from rich.console import Console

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

    def make_progress(self, interactive):
        self.output = StringIO()
        console = Console(
            file=self.output,
            width=80,
            force_interactive=interactive,
            force_terminal=False,
        )
        self.clock = self.enterContext(
            patch("pdf2md_ocr.progress.monotonic", return_value=100)
        )
        with patch("pdf2md_ocr.progress.Console", return_value=console):
            return Progress()

    def test_live_display_fits_80_columns_in_spanish(self):
        progress = self.make_progress(interactive=True)
        progress.on_event(SimpleNamespace(kind="phase_started", phase="build"))
        self.clock.return_value = 200
        progress.on_event(
            SimpleNamespace(
                kind="page_completed",
                completed_pages=12345,
                total_pages=78901,
                success=True,
            )
        )
        progress.update("Guardando Markdown (con imágenes)")
        self.clock.return_value = 100200
        progress.console.print(progress.render())
        status, bar = self.output.getvalue().splitlines()
        self.assertIn("Guardando Markdown (con imágenes)", status)
        self.assertIn("27:48:20 en total · 100000 s sin cambios", status)
        self.assertIn("12345/78901 páginas", bar)
        self.assertIn("15,6 % Restante 0:09:00", bar)
        self.assertLessEqual(max(len(status), len(bar)), 80)

    def test_spanish_log_progress_and_errors(self):
        progress = self.make_progress(interactive=False)
        progress.on_event(SimpleNamespace(kind="phase_started", phase="build"))
        progress.on_event(
            SimpleNamespace(
                kind="page_completed",
                completed_pages=1,
                total_pages=1,
                page_no=4,
                success=False,
            )
        )
        self.clock.return_value = 130
        with patch.object(progress.finished, "wait", side_effect=[False, True]):
            progress.report_wait()
        log = self.output.getvalue()
        self.assertIn("Procesando páginas", log)
        self.assertIn("Error en la página 4", log)
        self.assertIn("1/1 página (100,0 %) · 30 s en total · 30 s sin cambios", log)

    def test_overall_block_stays_visible_during_subranges_only(self):
        progress = self.make_progress(interactive=True)
        progress.start_block("Bloque 3/4 · páginas 17 a 24", "Apple Vision")
        progress.on_event(SimpleNamespace(kind="phase_started", phase="build"))
        progress.console.print(progress.render())
        self.assertIn("Bloque 3/4 · páginas 17 a 24", self.output.getvalue())
        self.assertIn("Procesando páginas", self.output.getvalue())
        progress.finish_blocks()
        progress.update("Guardando")
        progress.console.print(progress.render())
        self.assertEqual(self.output.getvalue().count("Bloque"), 1)
