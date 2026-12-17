import unittest
from contextlib import redirect_stdout
from importlib.metadata import PackageNotFoundError
from io import StringIO
from unittest.mock import patch

from pdf2md_ocr import doctor


class DoctorTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("platform.system", return_value="Darwin"))
        self.enterContext(patch("platform.machine", return_value="arm64"))
        self.enterContext(patch("platform.mac_ver", return_value=("14.0", (), "")))
        self.version = self.enterContext(patch("importlib.metadata.version", return_value="1"))
        self.metal = self.enterContext(patch.object(doctor, "_check_metal", return_value=("M4", 16)))
        self.cache = self.enterContext(patch.object(doctor, "model_status", return_value=(True, True)))
        self.log = self.enterContext(redirect_stdout(StringIO()))

    def test_first_download_is_only_required_when_offline(self):
        self.cache.return_value = False, False
        self.assertEqual(doctor.run_doctor(), 0)
        self.assertIn("se descargará", self.log.getvalue())
        self.assertIn("6,85 GB", self.log.getvalue())
        self.cache.return_value = False, True
        self.assertEqual(doctor.run_doctor(), 1)
        self.assertIn("HF_HUB_OFFLINE", self.log.getvalue())

    def test_status_is_for_selected_model(self):
        self.assertEqual(doctor.run_doctor("granite_docling"), 0)
        self.cache.assert_called_once_with("granite_docling")
        self.assertIn("Granite Docling", self.log.getvalue())
        self.assertIn("sin conexión", self.log.getvalue())
        self.assertNotIn("Unlimited-OCR", self.log.getvalue())
        self.assertIn("pypdfium2", self.log.getvalue())

    def test_missing_model_shows_its_download_size(self):
        self.cache.return_value = False, False
        self.assertEqual(doctor.run_doctor("smoldocling"), 0)
        self.assertIn("SmolDocling", self.log.getvalue())
        self.assertIn("518 MB", self.log.getvalue())

    def test_unavailable_gpu(self):
        self.metal.side_effect = ImportError("No Metal device available")
        self.assertEqual(doctor.run_doctor(), 1)
        self.assertIn("acceso a la GPU", self.log.getvalue())
        self.assertIn("No Metal device available", self.log.getvalue())

    def test_small_mac_suggests_lighter_model_without_blocking(self):
        self.metal.return_value = "M1", 8
        self.assertEqual(doctor.run_doctor(), 0)
        self.assertIn("--model granite-docling", self.log.getvalue())
        self.log.truncate(0)
        self.assertEqual(doctor.run_doctor("granite_docling"), 0)
        self.assertNotIn("--model granite-docling", self.log.getvalue())

    def test_missing_dependencies_skip_expensive_checks(self):
        self.version.side_effect = PackageNotFoundError("missing")
        self.assertEqual(doctor.run_doctor(), 1)
        self.metal.assert_not_called()
        self.cache.assert_not_called()

    def test_incompatible_platform_skips_metal(self):
        with patch("platform.machine", return_value="x86_64"):
            self.assertEqual(doctor.run_doctor(), 1)
        self.metal.assert_not_called()
