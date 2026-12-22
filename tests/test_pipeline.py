"""Verify page routing and escalation independently of model availability."""

import unittest
from unittest.mock import Mock, call

from pdf2md_ocr.jobs import method_name
from pdf2md_ocr.pipeline import read_block
from pdf2md_ocr.reports import PageReview
from pdf2md_ocr.review import RenderedDocument


MODEL = "granite_docling"
FORMATS = ("text", "images")


def render(engine, span, *, empty=(), ambiguous=False, issues=()):
    documents = {}
    for fmt in FORMATS:
        sections, pages = {}, []
        for number in range(span[0], span[1] + 1):
            count = int(number not in empty)
            sections[number] = f"{engine} {number} {fmt}" if count else ""
            pages.append(PageReview(
                number, None, count, 0, count, 0, 0, list(issues), issues=list(issues),
            ))
        original = "\n\n".join(sections.values())
        documents[fmt] = RenderedDocument(original, pages, None if ambiguous else sections)
    return documents


class PipelineTests(unittest.TestCase):
    def read(self, plan, callback):
        self.reader = Mock(side_effect=callback)
        return read_block(plan, FORMATS, self.reader, MODEL, Mock())

    def test_group_contiguous_pages_once_for_both_formats_and_keep_gaps(self):
        result = self.read([(1, "layout"), (2, "layout"), (6, "layout"), (7, "blank")], render)
        self.assertEqual(self.reader.call_args_list, [call("layout", (1, 2)), call("layout", (6, 6))])
        for fmt, doc in result.items():
            self.assertEqual(doc.original, f"layout 1 {fmt}\n\nlayout 2 {fmt}\n\nlayout 6 {fmt}")
            self.assertTrue(doc.markdown(True).endswith("<!-- Página 7 -->"))

    def test_only_weak_page_uses_vision_before_the_visual_model(self):
        def read(engine, span):
            return render(engine, span, empty=() if engine == MODEL else (2,))

        result = self.read([(n, "layout") for n in (1, 2, 3)], read)
        self.assertEqual(self.reader.call_args_list, [
            call("layout", (1, 3)), call("vision", (2, 2)), call(MODEL, (2, 2)),
        ])
        for fmt, doc in result.items():
            self.assertEqual(doc.sections[2], f"{MODEL} 2 {fmt}")
            self.assertEqual([p.method for p in doc.pages], [
                method_name("layout"), method_name(MODEL), method_name("layout"),
            ])

    def test_successful_vision_prevents_visual_model_loading(self):
        def read(engine, span):
            if engine == "layout":
                raise RuntimeError("Invalid layout")
            return render(engine, span, issues=["uncovered"])

        result = self.read([(8, "layout")], read)
        self.assertEqual(self.reader.call_args_list, [call("layout", (8, 8)), call("vision", (8, 8))])
        self.assertEqual(result["text"].pages[0].issues, ["uncovered"])

    def test_detached_prices_trigger_visual_read_and_keep_the_warning(self):
        def read(engine, span):
            return render(engine, span, issues=["detached_amounts"] if engine == "vision" else ())

        result = self.read([(9, "vision")], read)
        self.assertEqual(self.reader.call_args_list, [call("vision", (9, 9)), call(MODEL, (9, 9))])
        for doc in result.values():
            self.assertEqual(doc.pages[0].method, method_name(MODEL))
            self.assertIn("Comprueba cada fila", doc.pages[0].warnings[0])

    def test_ambiguous_group_falls_back_to_single_pages_without_losing_contents(self):
        result = self.read(
            [(5, "layout"), (6, "layout")],
            lambda engine, span: render(engine, span, ambiguous=True),
        )
        self.assertEqual(self.reader.call_args_list, [
            call("layout", (5, 6)), call("layout", (5, 5)), call("layout", (6, 6)),
        ])
        self.assertEqual(result["text"].markdown(True),
                         "<!-- Página 5 -->\n\nlayout 5 text\n\n<!-- Página 6 -->\n\nlayout 6 text")

    def test_invalid_last_method_does_not_publish_a_partial_block(self):
        with self.assertRaisesRegex(ValueError, "páginas solicitadas"):
            self.read([(3, "vision")], lambda engine, span: render(engine, (1, 1)))
        self.assertEqual(self.reader.call_args_list, [call("vision", (3, 3)), call(MODEL, (3, 3))])

    def test_cross_page_list_is_not_counted_twice_when_the_markers_look_correct(self):
        def read(engine, span):
            docs = render(engine, span)
            if span == (3, 4):
                for doc in docs.values():
                    doc.sections[3] += doc.sections[4]
                    doc.sections[4] = ""
                    doc.pages[1].exported = 0
                    doc.pages[1].issues.append("export_loss")
            return docs

        result = self.read([(3, "vision"), (4, "vision")], read)
        for fmt, doc in result.items():
            self.assertEqual(doc.sections, {3: f"vision 3 {fmt}", 4: f"vision 4 {fmt}"})
            self.assertEqual(doc.original.count("vision 4"), 1)

    def test_only_pages_joined_by_the_layout_model_need_isolation(self):
        def read(engine, span):
            docs = render(engine, span)
            if span == (1, 4):
                for doc in docs.values():
                    doc.joined_pages = {2, 3}
                    doc.sections[2] = "Content from two pages"
            return docs

        result = self.read([(i, "layout") for i in range(1, 5)], read)
        self.assertEqual(self.reader.call_args_list, [
            call("layout", (1, 4)), call("layout", (2, 2)), call("layout", (3, 3)),
        ])
        self.assertEqual(result["images"].sections[2], "layout 2 images")

    def test_recovered_text_and_notices_survive_block_assembly(self):
        def read(engine, span):
            docs = render(engine, span)
            for doc in docs.values():
                doc.recovered[span[0]] = "Resultado corregido"
                doc.notice = "Aviso"
            return docs

        result = self.read([(1, "layout"), (2, "vision")], read)
        for doc in result.values():
            self.assertEqual(doc.original, "Resultado corregido\n\nResultado corregido")
            self.assertEqual(doc.notice, "Aviso")
