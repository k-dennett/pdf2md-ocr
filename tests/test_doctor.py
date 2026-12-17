import json
import unittest
from contextlib import redirect_stdout
from importlib.metadata import PackageNotFoundError
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from pdf2md_ocr import doctor


class DoctorTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("platform.system", return_value="Darwin"))
        self.enterContext(patch("platform.machine", return_value="arm64"))
        self.enterContext(patch("platform.mac_ver", return_value=("14.0", (), "")))
        self.version = self.enterContext(patch("importlib.metadata.version", return_value="1"))
        self.metal = self.enterContext(patch.object(doctor, "_check_metal", return_value="M4"))
        self.cache = self.enterContext(patch.object(doctor, "_model_status", return_value=(True, True)))
        self.log = self.enterContext(redirect_stdout(StringIO()))

    def test_first_download_is_only_required_when_offline(self):
        self.cache.return_value = False, False
        self.assertEqual(doctor.run_doctor(), 0)
        self.assertIn("download", self.log.getvalue())
        self.cache.return_value = False, True
        self.assertEqual(doctor.run_doctor(), 1)
        self.assertIn("HF_HUB_OFFLINE", self.log.getvalue())

    def test_unavailable_gpu(self):
        self.metal.side_effect = ImportError("No Metal device available")
        self.assertEqual(doctor.run_doctor(), 1)
        self.assertIn("GPU access", self.log.getvalue())

    def test_missing_dependencies_skip_expensive_checks(self):
        self.version.side_effect = PackageNotFoundError("missing")
        self.assertEqual(doctor.run_doctor(), 1)
        self.metal.assert_not_called()
        self.cache.assert_not_called()

    def test_incompatible_platform_skips_metal(self):
        with patch("platform.machine", return_value="x86_64"):
            self.assertEqual(doctor.run_doctor(), 1)
        self.metal.assert_not_called()

    def test_index_requires_every_shard_and_expected_size(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.assertFalse(doctor._weights_present(folder))
        index = {"metadata": {"total_size": 4}, "weight_map": {"x": "a", "y": "b"}}
        (folder / "model.safetensors.index.json").write_text(json.dumps(index))
        (folder / "a").write_bytes(b"ab")
        self.assertFalse(doctor._weights_present(folder))
        (folder / "b").write_bytes(b"c")
        self.assertFalse(doctor._weights_present(folder))
        (folder / "b").write_bytes(b"cd")
        self.assertTrue(doctor._weights_present(folder))
