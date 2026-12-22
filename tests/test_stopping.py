"""Exercise the Docling stop hook without starting MLX or downloading models."""

import unittest
from importlib.util import find_spec

from pdf2md_ocr import models


def block(y, text="12"):
    return f"<text><loc_25><loc_{y}><loc_70><loc_{y + 5}>{text}</text>\n"


@unittest.skipUnless(find_spec("docling"), "Docling required")
class RepetitionStopTests(unittest.TestCase):
    def setUp(self):
        from pdf2md_ocr.stopping import RepeatedTextStopper

        self.stop = RepeatedTextStopper().should_stop

    def test_stop_on_a_closed_text_block_only_after_a_stalled_position(self):
        prefix = "<doctag>" + "".join(block(y) for y in range(0, 470, 10))
        loop = prefix + block(480) * 16
        self.assertTrue(self.stop(loop.rstrip()))
        self.assertFalse(self.stop(prefix + (block(480) * 15).rstrip()))
        self.assertFalse(self.stop(loop.rstrip()[:-1]))
        self.assertFalse(self.stop(prefix.rstrip()))

    def test_leave_real_content_moving_labels_and_tables_untouched(self):
        for raw in (
            block(10, "Primer párrafo") + block(25) * 60,
            block(10) * 16 + block(20),
            (block(10) + block(20)) * 40,
            block(10, "") * 30,
            "<otsl>" + "<fcel>Curso<ecel><nl>" * 60 + "</otsl>",
            "<page_header>Título</page_header>" + block(10) * 20,
            block(10) * 15 + block(10, "13"),
        ):
            with self.subTest(raw=raw[:80]):
                self.assertFalse(self.stop(raw.rstrip()))

    def test_only_the_requested_doctags_converter_receives_the_stop_hook(self):
        from docling.datamodel.vlm_engine_options import VlmEngineType
        from docling.models.inference_engines.vlm._utils import extract_generation_stoppers

        from pdf2md_ocr.stopping import RepeatedTextStopper

        def configured(model, enabled):
            spec = models.vlm_options(model, stop_loops=enabled).model_spec
            config = spec.get_runtime_input_extra_config(VlmEngineType.MLX)
            return any(isinstance(s, RepeatedTextStopper) for s in extract_generation_stoppers(config))

        for model in ("granite_docling", "smoldocling"):
            self.assertTrue(configured(model, True))
            self.assertFalse(configured(model, False))
        self.assertFalse(configured(models.DEFAULT_MODEL, True))
