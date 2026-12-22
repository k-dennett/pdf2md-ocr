import unittest

from pdf2md_ocr.passages import passage_gaps


SENTENCE = "Necesitamos preparar las autorizaciones de ingreso para los estudiantes que viajarán durante las vacaciones."


class PassageTests(unittest.TestCase):
    def test_ignore_punctuation_line_wrapping_and_minor_recognition_errors(self):
        for actual in (SENTENCE.lower().rstrip("."), SENTENCE.replace("autorizaciones", "autori-\nzaciones"),
                       SENTENCE.replace("ingreso", "lngreso"), SENTENCE.replace(" ", "\n\n")):
            self.assertEqual(list(passage_gaps({1: actual}, {1: SENTENCE})), [])

    def test_short_labels_repeated_headers_and_tables_are_not_missing_paragraphs(self):
        table = f"| Clase | Nota |\n|---|---|\n| A | {SENTENCE} |"
        references = {1: SENTENCE, 2: SENTENCE, 3: table, 4: "Anexo de gastos del curso."}
        self.assertEqual(list(passage_gaps(dict.fromkeys(references, ""), references)), [])

    def test_do_not_name_a_target_for_a_non_unique_passage(self):
        for readings in ({1: "", 2: SENTENCE, 3: SENTENCE}, {1: ""}):
            (n, change), = passage_gaps(readings, {1: SENTENCE})
            self.assertEqual((n, change.kind, change.reference), (1, "omitted", SENTENCE))

    def test_move_requires_exact_evidence_including_original_accents_normalized(self):
        (n, change), = passage_gaps({4: "", 10: SENTENCE.replace("viajarán", "viajaran")}, {4: SENTENCE})
        self.assertEqual((n, change.kind), (4, "moved"))
        self.assertIn("página 10", change.context)
        (n, change), = passage_gaps({4: "", 10: f"![{SENTENCE}](image)"}, {4: SENTENCE})
        self.assertEqual(change.kind, "omitted")
