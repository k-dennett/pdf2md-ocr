"""Exercise conservative recovery across real Markdown boundaries, without models."""

import unittest
from importlib.util import find_spec
from types import SimpleNamespace

from pdf2md_ocr.fallback import apply_retry, needs_retry
from pdf2md_ocr.reports import PageReview
from pdf2md_ocr.review import RenderedDocument, markdown_counts, render_document


PICTURE = "![Planilla](data:image/png;base64,YWJj)"
OTHER_PICTURE = "![Recorte](data:image/png;base64,ZGVm)"
TABLE = "| Nombre | Curso |\n|--------|-------|\n|        |       |"
LOOP = "28\n\n" * 18
PARAGRAPH = (
    "Cada grupo presentará los resultados de su investigación al resto del curso. "
    "El equipo docente registrará los comentarios y las preguntas durante la jornada."
)
EXTRA = (
    "## 3. Materiales\n\n"
    "La escuela prestará lápices, cuadernos y reglas para medir el crecimiento "
    "de las plantas durante dos semanas consecutivas."
)


def document(markdown, *codes, number=8):
    page = PageReview(
        number, 90, 85, 5, *markdown_counts(markdown),
        [f"aviso {code}" for code in codes], list(codes),
    )
    return RenderedDocument(markdown, [page], {number: markdown})


def recover(first, second):
    page = first.pages[0]
    apply_retry(first, page, second)
    return first.markdown(False)


class RecoveryTests(unittest.TestCase):
    def test_confirm_only_the_complete_margin_after_a_successful_second_read(self):
        note = "15 Consulte el anexo en www.ejemplo.cl/actas."
        original = PARAGRAPH + "\n\n" + PICTURE
        for actual, recovered in (
            (note, True),
            (note.replace("el anexo", "el   anexo"), True),
            (note.replace("15", "16"), False),
            (note.replace("/actas", "/datos"), False),
            ("", False),
        ):
            with self.subTest(actual=actual):
                first = document(original, "edges", "excluded_header_footer")
                first.omitted_margins[8] = [note, "8"]
                second = document(PARAGRAPH + "\n\n" + OTHER_PICTURE + "\n\n" + EXTRA + "\n\n" + actual)
                text = recover(first, second)
                page = first.pages[0]
                self.assertIn(EXTRA, text)
                self.assertEqual("excluded_header_footer" not in page.issues, recovered)
                self.assertEqual("Se confirmó" in page.retry, recovered)
                self.assertIn("edges", page.issues)
                self.assertEqual(len(page.issues), len(page.warnings))
                self.assertNotIn(note, str(page))

    def test_unconfirmed_margin_is_kept_when_the_second_read_is_rejected(self):
        original = document(PARAGRAPH + "\n\n" + PICTURE, "excluded_header_footer")
        original.omitted_margins[8] = ["Texto omitido al margen"]
        self.assertEqual(recover(original, document("Texto omitido al margen")), original.original)
        self.assertIn("excluded_header_footer", original.pages[0].issues)

    def test_extending_a_signature_does_not_cancel_the_text_recovery(self):
        original = document(PARAGRAPH + "\n\n" + PICTURE, "excluded_header_footer")
        page = original.pages[0]
        self.assertFalse(needs_retry(page))
        self.assertTrue(needs_retry(page, expanded=True))
        self.assertFalse(needs_retry(document(PICTURE).pages[0], expanded=True))
        alternative = document(PARAGRAPH + "\n\n" + OTHER_PICTURE + "\n\n" + EXTRA)
        self.assertEqual(recover(original, alternative), original.original + "\n\n" + EXTRA)
        self.assertNotIn("edges", page.issues)

    def test_visual_warnings_alone_do_not_justify_repeating_ocr(self):
        for code in ("edges", "backup", "table", "column", "excluded_header_footer"):
            self.assertFalse(needs_retry(document(PICTURE, code).pages[0]))
        for code in ("repetition", "uncovered", "sparse", "truncated", "parse_loss", "export_loss"):
            self.assertTrue(needs_retry(document(PARAGRAPH, code).pages[0]))

    def test_recover_a_missing_start_without_touching_an_existing_number(self):
        original = PARAGRAPH + " Asistieron 25 estudiantes."
        first = document(original, "uncovered")
        other = document(EXTRA + "\n\n" + original.replace("25", "75"))
        text = recover(first, other)
        self.assertEqual(text, EXTRA + "\n\n" + original)
        self.assertIn("inicio", first.pages[0].retry)
        self.assertEqual(first.pages[0].exported, markdown_counts(text)[0])
        self.assertEqual(first.pages[0].predicted, 90)
        self.assertFalse(first.pages[0].warnings)

    def test_recover_a_missing_end_without_replacing_a_signature(self):
        original = PARAGRAPH + "\n\n" + PICTURE
        first = document(original, "edges", "excluded_header_footer")
        self.assertTrue(needs_retry(first.pages[0]))
        other = document(PARAGRAPH + "\n\n" + OTHER_PICTURE + "\n\n" + EXTRA)
        text = recover(first, other)
        self.assertEqual(text, original + "\n\n" + EXTRA)
        self.assertIn("edges", first.pages[0].issues)
        self.assertIn("final", first.pages[0].retry)

    def test_recover_after_a_single_matching_form_only(self):
        original = "Nombre y curso\n\n" + PICTURE
        first = document(original, "truncated", "backup", "uncovered")
        other = document(OTHER_PICTURE + "\n\n" + EXTRA)
        first.picture_boxes[8] = SimpleNamespace(intersection_over_union=lambda box: box)
        other.picture_boxes[8] = 0.2
        self.assertEqual(recover(first, other), original)
        other.picture_boxes[8] = 0.95
        self.assertEqual(recover(first, other), original + "\n\n" + EXTRA)
        self.assertIn("backup", first.pages[0].issues)
        self.assertIn("truncated", first.pages[0].issues)

    def test_retain_the_scan_at_the_table_location_when_replacing_a_loop(self):
        first = document(LOOP + PICTURE + "\n\n" + LOOP, "repetition", "uncovered", "backup")
        other = document("Figura 9\n\n" + TABLE + "\n\n" + PARAGRAPH)
        self.assertEqual(recover(first, other), "Figura 9\n\n" + PICTURE + "\n\n" + PARAGRAPH)
        page = first.pages[0]
        self.assertEqual((page.images, page.tables), (1, 0))
        self.assertEqual(page.warnings, ["aviso backup"])
        self.assertEqual(first.markdown(True).count("<!-- Página 8 -->"), 1)

    def test_reject_changed_or_ambiguous_table_boundaries(self):
        original = LOOP + PICTURE
        for alternate in (
            TABLE + "\n\n" + TABLE, "Figura real\n" + TABLE, TABLE + "\nTexto posterior",
            OTHER_PICTURE + "\n\n" + OTHER_PICTURE,
        ):
            with self.subTest(alternate=alternate):
                first = document(original, "repetition", "backup")
                self.assertEqual(recover(first, document(alternate + "\n\n" + EXTRA)), original)

    def test_readable_text_cannot_be_replaced_just_because_candidate_is_longer(self):
        for original in (PARAGRAPH, "## 43", "Dirección", LOOP + "Dato importante"):
            first = document(original, "uncovered")
            self.assertEqual(recover(first, document(EXTRA)), original)
            self.assertTrue(first.pages[0].warnings)
            self.assertFalse(first.recovered)

    def test_unsafe_or_insufficient_candidates_leave_repetitions_and_warnings(self):
        for other in (
            document(PARAGRAPH, number=9), document("Texto muy breve"), document(TABLE),
            document(PARAGRAPH, "repetition"), document(PARAGRAPH, "truncated"),
            document(PARAGRAPH + "\n\n" + PICTURE, "black"),
            document(PARAGRAPH, "unusual_characters"),
            RenderedDocument(PARAGRAPH, document(PARAGRAPH).pages, None),
        ):
            with self.subTest(other=other):
                first = document(LOOP, "repetition")
                self.assertEqual(recover(first, other), LOOP)
                self.assertEqual(first.pages[0].warnings, ["aviso repetition"])

    def test_partial_addition_keeps_unresolved_warnings(self):
        first = document(PARAGRAPH, "truncated", "uncovered")
        self.assertEqual(recover(first, document(EXTRA + "\n\n" + PARAGRAPH)), EXTRA + "\n\n" + PARAGRAPH)
        self.assertEqual(first.pages[0].warnings, ["aviso truncated"])

    def test_empty_page_and_indentation_on_neighbouring_page(self):
        first = document("", "sparse")
        code = "    código con sangría  "
        first.sections[9] = code
        first.pages.append(document(code, number=9).pages[0])
        self.assertEqual(recover(first, document(PARAGRAPH)), PARAGRAPH + "\n\n" + code)

    def test_ambiguous_anchors_and_reflowed_duplicates_are_not_added(self):
        for candidate in (
            EXTRA + "\n\n" + PARAGRAPH + "\n\n" + PARAGRAPH,
            EXTRA + " " + PARAGRAPH + "\n\n" + PARAGRAPH,
        ):
            first = document(PARAGRAPH, "uncovered")
            self.assertEqual(recover(first, document(candidate)), PARAGRAPH)

    @unittest.skipUnless(find_spec("docling"), "Full installation required")
    def test_match_truncated_table_to_another_model_in_different_coordinate_units(self):
        from docling.utils.unlimited_ocr2_utils import parse_unlimited_ocr2
        from docling_core.types.doc import DoclingDocument, Size
        from docling_core.types.doc.doctags import DocTagsDocument
        from PIL import Image

        scan = Image.new("RGB", (400, 600), "white")
        scan.paste("blue", (90, 160, 310, 185))
        scan.paste("black", (110, 320, 330, 340))
        raw = (
            "<PAGE><BLOCK>table[100,200,850,400]<FORK><table><tr><td>Día 31</td>"
            + "<td/>" * 1001
        )
        with self.assertLogs("docling.utils.unlimited_ocr2_utils", level="WARNING"):
            first = parse_unlimited_ocr2(
                raw, Size(width=200, height=300), page_no=1, page_image=scan
            )
        reply = (
            "<picture><loc_50><loc_100><loc_425><loc_200></picture>"
            "<text><loc_40><loc_245><loc_450><loc_350>" + PARAGRAPH + "</text>"
        )
        tags = DocTagsDocument.from_doctags_and_image_pairs([reply], [scan])
        second = DoclingDocument.load_from_doctags(tags)

        def render(doc, prediction):
            response = SimpleNamespace(text=prediction, num_tokens=10, stop_reason=None)
            page = SimpleNamespace(page_no=1, predictions=SimpleNamespace(vlm_response=response))
            result = SimpleNamespace(document=doc, pages=[page])
            return render_document(
                result, "embedded", images=True, markers=True, for_retry=True, token_limit=8000,
            )

        initial = render(first, raw)
        alternative = render(second, reply)
        self.assertTrue(needs_retry(initial.pages[0]))
        self.assertIn("Día 31", initial.original)
        text = recover(initial, alternative)
        self.assertEqual(text.count("data:image/"), 1)
        self.assertIn(initial.original.strip(), text)
        self.assertTrue(text.endswith(PARAGRAPH))
