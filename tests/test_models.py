"""Model selection, offline checks and downloads without the MLX stack."""

import argparse
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from pdf2md_ocr import models


class ModelTests(unittest.TestCase):
    def test_model_selection(self):
        for key in models.MODELS:
            self.assertEqual(models.parse_model(key), key)
        self.assertEqual(models.parse_model("unlimited-ocr-2"), models.DEFAULT_MODEL)
        self.assertEqual(models.parse_model("granite-docling"), "granite_docling")
        with self.assertRaisesRegex(argparse.ArgumentTypeError, "--list-models"):
            models.parse_model("other/checkpoint")

    def test_cache_key_tracks_model_and_revision(self):
        for key, spec in models.MODELS.items():
            self.assertIn(key, models.model_cache_key(key))
            self.assertIn(spec.revision, models.model_cache_key(key))

    def test_list_models_needs_no_external_dependencies(self):
        with patch.dict(sys.modules, {"huggingface_hub": None, "docling": None}):
            with redirect_stdout(StringIO()) as out:
                models.list_models()
        self.assertIn("Descarga", out.getvalue())
        self.assertIn("predeterminado", out.getvalue())
        for key, spec in models.MODELS.items():
            if key != spec.cli_name:
                self.assertNotIn(key, out.getvalue())
            self.assertIn(spec.cli_name, out.getvalue())
            self.assertIn(spec.name, out.getvalue())
            self.assertIn(spec.size, out.getvalue())
            self.assertNotIn(spec.revision, out.getvalue())


class ModelCacheTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.constants = SimpleNamespace(HF_HUB_CACHE=self.root, HF_HUB_OFFLINE=False)
        self.download = Mock()
        modules = {
            "huggingface_hub.constants": self.constants,
            "huggingface_hub": SimpleNamespace(snapshot_download=self.download),
        }
        self.enterContext(patch.dict(sys.modules, modules))
        self.out = self.enterContext(redirect_stdout(StringIO()))
        self.err = self.enterContext(redirect_stderr(StringIO()))

    def snapshot(self, key):
        model = models.MODELS[key]
        folder = "models--" + model.repo_id.replace("/", "--")
        snapshot = self.root / folder / "snapshots" / model.revision
        snapshot.mkdir(parents=True)
        index = {"metadata": {"total_size": 4}, "weight_map": {"x": "model.safetensors"}}
        (snapshot / "model.safetensors.index.json").write_text(json.dumps(index))
        (snapshot / "model.safetensors").write_bytes(b"abcd")
        for name in ("config", "processor_config", "tokenizer", "tokenizer_config"):
            (snapshot / f"{name}.json").write_text("{}")
        if key != models.DEFAULT_MODEL:
            (snapshot / "preprocessor_config.json").write_text("{}")
        template = "chat_template.json" if key == "smoldocling" else "chat_template.jinja"
        (snapshot / template).write_text("template")
        return snapshot

    def test_index_requires_every_shard_and_expected_size(self):
        folder = self.root
        self.assertFalse(models._weights_present(folder))
        index = {"metadata": {"total_size": 4}, "weight_map": {"x": "a", "y": "b"}}
        (folder / "model.safetensors.index.json").write_text(json.dumps(index))
        (folder / "a").write_bytes(b"ab")
        self.assertFalse(models._weights_present(folder))
        (folder / "b").write_bytes(b"c")
        self.assertFalse(models._weights_present(folder))
        (folder / "b").write_bytes(b"cd")
        self.assertTrue(models._weights_present(folder))

    def test_complete_snapshots_work_offline_without_contacting_hub(self):
        self.constants.HF_HUB_OFFLINE = True
        for key in models.MODELS:
            self.snapshot(key)
            self.assertEqual(models.model_status(key), (True, True))
            self.assertEqual(models.download_model(key), 0)
        self.assertIn("sin conexión", self.out.getvalue())
        self.download.assert_not_called()

    def test_missing_tokenizer_rejects_partial_download_offline(self):
        self.constants.HF_HUB_OFFLINE = True
        (self.snapshot("smoldocling") / "tokenizer.json").unlink()
        self.assertEqual(models.download_model("smoldocling"), 1)
        self.download.assert_not_called()
        self.assertIn("HF_HUB_OFFLINE", self.err.getvalue())

    def test_download_uses_selected_mlx_repo_and_revision(self):
        self.download.side_effect = lambda **kwargs: str(self.snapshot("granite_docling"))
        self.assertEqual(models.download_model("granite_docling"), 0)
        self.assertIn("Descargando Granite Docling", self.out.getvalue())
        self.download.assert_called_once_with(
            repo_id="ibm-granite/granite-docling-258M-mlx",
            revision=models.MODELS["granite_docling"].revision,
        )
        self.assertEqual(models.model_status("granite_docling"), (True, False))
        self.assertEqual(models.model_status(models.DEFAULT_MODEL), (False, False))

    def test_failed_download_does_not_report_success(self):
        self.download.return_value = str(self.root)
        self.assertEqual(models.download_model(models.DEFAULT_MODEL), 1)
        self.assertIn("incompleta", self.err.getvalue())
        self.download.side_effect = OSError("network unavailable")
        self.assertEqual(models.download_model(models.DEFAULT_MODEL), 1)
        self.assertIn("network unavailable", self.err.getvalue())
        self.assertNotIn("listo", self.out.getvalue())
