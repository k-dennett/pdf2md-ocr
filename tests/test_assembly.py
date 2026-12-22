"""Page boundaries and restarts cannot change the document's list and heading hierarchy."""

import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from pdf2md_ocr.assembly import Assembly
from pdf2md_ocr.checkpoints import Checkpoints
from pdf2md_ocr.jobs import method_name
from pdf2md_ocr.reports import PageReview
from pdf2md_ocr.review import RenderedDocument
from pdf2md_ocr.routing import make_blocks

if __package__:
    from .test_lists import GROUPS, NESTED
    from .test_outline import page
else:
    from test_lists import GROUPS, NESTED
    from test_outline import page


class AssemblyTests(unittest.TestCase):
    def render(self, sections, size, *, restart=False):
        root = Path(self.enterContext(TemporaryDirectory()))
        assembly = Assembly(BytesIO(), markers=True)
        plan = [(n, "layout" if n < 9 else "vision") for n in sections]
        with Checkpoints(root, Path("a.md"), "pdf", ["text"]) as cache:
            for i, block in enumerate(make_blocks(plan, size)):
                pages = [
                    PageReview(n, None, 0, 0, 0, 0, 0, [], method=method_name(engine))
                    for n, engine in block
                ]
                text = {n: sections[n] for n, _ in block}
                doc = RenderedDocument("\n\n".join(text.values()), pages, text)
                doc.format_ocr(defer_structure=True)
                if restart and i == 0:
                    cache.save(block, {"text": doc})
                    doc = cache.load(block)["text"]
                assembly.add(doc)
        assembly.write(root / "a.md")
        return (root / "a.md").read_text(), [p.adjustments for p in assembly.pages]

    def test_outline_is_independent_of_methods_block_sizes_and_restarts(self):
        sections = {
            **{n: "Primeras páginas" for n in range(1, 7)},
            7: page("- g. INFORMACIÓN GENERAL"),
            8: page("H. PROCESO DE INGRESO", "h.1. Requisitos.", "h.2. Inscripción."),
            9: page("- i. PLAZOS DE SOLICITUD", "## I.1. Duración.", "i.2. Calendario."),
        }
        baseline = self.render(sections, 9)
        self.assertEqual(baseline[0].count("## "), 7)
        for size in (1, 7, 8):
            self.assertEqual(self.render(sections, size, restart=True), baseline)

    def test_lists_continue_across_recovered_pages_but_not_selection_gaps(self):
        after = "- Fin del grupo anterior.\n- Comunidad:\n- Uno.\n- Dos."
        output, adjustments = self.render({8: GROUPS, 9: after}, 1, restart=True)
        self.assertIn(NESTED, output)
        self.assertTrue(output.endswith("- Comunidad:\n    - Uno.\n    - Dos."))
        self.assertTrue(all(adjustments))
        output, _ = self.render({8: GROUPS, 10: after}, 1, restart=True)
        self.assertTrue(output.endswith(after))
