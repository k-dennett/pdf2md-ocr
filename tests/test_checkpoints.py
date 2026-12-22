"""Exercise interrupted and resumed blocks without reading PDFs or model weights."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from pdf2md_ocr.checkpoints import Checkpoints
from pdf2md_ocr.reports import PageReview
from pdf2md_ocr.review import RenderedDocument


BLOCK = [(2, "native"), (5, "blank"), (6, "vision")]
NEXT = [(8, "layout")]
PICTURE = "![Figura](data:image/png;base64,YWJj)"


def documents(block=BLOCK):
    result = {}
    for fmt in ("text", "images"):
        pages = [PageReview(n, None, 1, 0, 1, 0, 0, [], method=method) for n, method in block]
        sections = {n: f"Párrafo {n}" for n, engine in block if engine != "blank"}
        pages[-1].retry = "Se recuperó el texto."
        pages[-1].warnings.append("Revisa la lectura.")
        pages[-1].issues.append("uncovered")
        pages[-1].adjustments.append("Viñetas")
        if fmt == "images":
            pages[-1].images = 1
        doc = RenderedDocument("Borrador", pages, sections, "Aviso del documento")
        doc.recovered[pages[-1].number] = "Texto final.  " + (PICTURE if fmt == "images" else "")
        result[fmt] = doc
    return result


class CheckpointTests(unittest.TestCase):
    def setUp(self):
        self.output = Path(self.enterContext(TemporaryDirectory())) / "salida"

    def store(self, name="serie/ficha.md", digest="pdf\nmodelo", formats=("text", "images")):
        return Checkpoints(self.output, Path(name), digest, formats)

    def test_preview_never_creates_directories(self):
        self.assertIsNone(self.store().load(BLOCK))
        self.assertIsNone(self.store().load([]))
        self.assertFalse(self.output.exists())

    def test_reopen_after_interruption_preserves_reviews_and_final_markdown(self):
        docs = documents()
        with self.assertRaises(KeyboardInterrupt), self.store() as cache:
            cache.save(BLOCK, docs)
            raise KeyboardInterrupt
        with self.store() as cache:
            self.assertIsNone(cache.load(NEXT))
            restored = cache.load(BLOCK)
            for fmt, doc in docs.items():
                result = restored[fmt]
                self.assertEqual(result.notice, doc.notice)
                self.assertEqual(result.pages, doc.pages)
                self.assertEqual(result.sections[5], "")
                self.assertEqual(result.sections[6], doc.recovered[6])
                self.assertEqual(result.markdown(True), doc.markdown(True))
                self.assertEqual(result.markdown(False), doc.markdown(False))
                self.assertNotIn("Borrador", result.markdown(False))
            self.assertNotIn(PICTURE, restored["text"].markdown(True))

    def test_unlocated_material_keeps_original_without_inventing_page_markers(self):
        docs = documents()
        docs["images"].sections = None
        self.store().save(BLOCK, docs)
        doc = self.store().load(BLOCK)["images"]
        self.assertIsNone(doc.sections)
        self.assertEqual(doc.markdown(True), docs["images"].original)

    def test_changed_inputs_settings_pages_and_methods_are_not_reused(self):
        store = self.store()
        store.save(BLOCK, documents())
        for changed in ("otro-pdf\nmodelo", "pdf\notro-modelo", "pdf\nmodelo+margins"):
            self.assertIsNone(self.store(digest=changed).load(BLOCK))
        self.assertIsNone(self.store(name="otra/ficha.md").load(BLOCK))
        self.assertIsNone(store.load(BLOCK[:2]))
        self.assertIsNone(store.load(BLOCK[:2] + [(6, "layout")]))
        self.assertIsNone(store.load(BLOCK[:2] + [(7, "vision")]))

    def test_partial_publication_preserves_the_other_format(self):
        text = self.store(formats=["text"])
        images = self.store(formats=["images"])
        self.store().save(BLOCK, documents())
        self.assertEqual(set(text.load(BLOCK)), {"text"})
        text.clear()
        self.assertIsNone(self.store().load(BLOCK))
        self.assertIsNone(text.load(BLOCK))
        self.assertEqual(set(images.load(BLOCK)), {"images"})
        images.clear()
        self.assertFalse(list(images.directory.glob("*.block")))

    def test_invalid_pages_or_formats_do_not_replace_a_good_block(self):
        docs = documents()
        cache = self.store()
        cache.save(BLOCK, docs)
        with self.assertRaises(ValueError):
            cache.save(BLOCK, {"images": docs["images"]})
        docs["images"].pages.reverse()
        with self.assertRaises(ValueError):
            cache.save(BLOCK, docs)
        self.assertIsNotNone(cache.load(BLOCK))

    def test_broken_block_does_not_invalidate_its_neighbor(self):
        cache = self.store()
        cache.save(BLOCK, documents())
        cache.save(NEXT, documents(NEXT))
        path = next(cache.directory.glob("*-text-2.block"))
        raw = path.read_bytes()
        for invalid in (b"", raw[:-3], raw.replace(b"Texto final", b"Texto falso")):
            path.write_bytes(invalid)
            self.assertIsNone(cache.load(BLOCK))
            self.assertIsNotNone(cache.load(NEXT))

    def test_failed_optional_readings_are_retried(self):
        for issue in ("retry_failed", "heading_failed"):
            docs = documents()
            docs["images"].pages[0].issues.append(issue)
            self.store().save(BLOCK, docs)
            self.assertIsNone(self.store().load(BLOCK))

    def test_partial_replacement_does_not_mix_two_generations(self):
        cache = self.store()
        cache.save(BLOCK, documents())
        original_replace = Path.replace

        def interrupt(source, destination):
            if source.name == "images":
                raise KeyboardInterrupt
            return original_replace(source, destination)

        with patch.object(Path, "replace", interrupt), self.assertRaises(KeyboardInterrupt):
            cache.save(BLOCK, documents())
        self.assertIsNone(cache.load(BLOCK))
        cache.save(BLOCK, documents())
        self.assertIsNotNone(cache.load(BLOCK))

    def test_clear_leaves_unrelated_files_and_other_conversions_alone(self):
        store = self.store()
        other = self.store(digest="otro")
        store.save(BLOCK, documents())
        other.save(BLOCK, documents())
        unrelated = store.directory / "personal.block"
        unrelated.write_text("conservar")
        store.clear()
        self.assertIsNone(store.load(BLOCK))
        self.assertIsNotNone(other.load(BLOCK))
        self.assertEqual(unrelated.read_text(), "conservar")

    def test_different_settings_cannot_write_same_destination_concurrently(self):
        with self.store():
            with self.assertRaises(OSError), self.store(digest="otro"):
                self.fail("Bloqueo no adquirido")
            with self.store(name="otra/ficha.md") as other:
                other.save(BLOCK, documents())
        with self.store(digest="otro") as store:
            store.save(BLOCK, documents())

    def test_symlink_cannot_redirect_writes_or_cleanup(self):
        store = self.store()
        store.directory.parent.mkdir(parents=True)
        store.directory.symlink_to(self.output.parent, target_is_directory=True)
        with self.assertRaises(OSError):
            store.save(BLOCK, documents())
        with self.assertRaises(OSError):
            store.clear()
