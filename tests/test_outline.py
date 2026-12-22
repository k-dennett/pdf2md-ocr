"""Restore existing OCR section labels without filling gaps in a document."""

import unittest

from pdf2md_ocr.outline import format_outline


def section(label):
    return label + "\n\nEl texto del apartado queda intacto."


def page(*labels):
    return "\n\n".join(section(label) for label in labels)


class OutlineTests(unittest.TestCase):
    def setUp(self):
        self.pages = {
            7: page("- g. INFORMACIÓN GENERAL"),
            8: page("H. PROCESO DE INGRESO", "h.1. Requisitos.", "h.2. Inscripción."),
            9: page("- i. PLAZOS DE SOLICITUD", "## I.1. Duración.", "i.2. Calendario."),
        }

    def test_preserves_text_pages_and_existing_headings(self):
        original = self.pages.copy()
        result = format_outline(self.pages)
        self.assertEqual(self.pages, original)
        self.assertEqual(result, {
            7: page("## g. INFORMACIÓN GENERAL"),
            8: page("## H. PROCESO DE INGRESO", "## h.1. Requisitos.", "## h.2. Inscripción."),
            9: page("## i. PLAZOS DE SOLICITUD", "## I.1. Duración.", "## i.2. Calendario."),
        })
        self.assertEqual(format_outline(result), result)

    def test_introductory_list_and_unrelated_numbering_are_not_headings(self):
        for sep in ("\n", "\n\n"):
            intro = sep.join(("- g. INFORMACIÓN GENERAL", "- h. PROCESO DE INGRESO", "- i. PLAZOS"))
            intro += "\n\nEstos son los contenidos.\n\n"
            self.pages[7] = intro + section("- g. INFORMACIÓN GENERAL")
            self.pages[10] = "- i. Primer caso.\n- ii. Segundo caso.\n- iii. Tercero."
            result = format_outline(self.pages)
            self.assertEqual(result[7], intro + section("## g. INFORMACIÓN GENERAL"))
            self.assertEqual(result[10], self.pages[10])

    def test_final_bullet_is_separated_from_the_previous_list(self):
        self.pages[8] = "- Nombre\n- Dirección\n- " + self.pages[8]
        self.pages[8] = self.pages[8].replace("\n", "\r\n")
        result = format_outline(self.pages)
        self.assertTrue(result[8].startswith("- Nombre\r\n- Dirección\r\n\r\n## H. PROCESO DE INGRESO"))

    def test_never_invents_a_gap_or_combines_unrelated_sequences(self):
        for pages in (
            {7: self.pages[7], 8: self.pages[9]},
            {7: self.pages[7], 8: self.pages[8], 10: self.pages[9]},
            {**self.pages, 9: "## Otro capítulo\n\n" + self.pages[9]},
            {**self.pages, 8: self.pages[8].replace("h.2.", "h.3.")},
            {**self.pages, 8: self.pages[8].replace("h.2.", "g.2.")},
            {**self.pages, 8: self.pages[8].replace("h.2.", "h.1.")},
            {**self.pages, 7: page("- g. Es un párrafo con un marcador de lista.")},
            {7: page("- g. OPCIÓN PRIMERA", "- h. OPCIÓN SEGUNDA", "- i. OPCIÓN TERCERA")},
            {8: page("h.1. Elemento.", "h.2. Siguiente.", "h.3. Último.")},
        ):
            with self.subTest(pages=pages):
                self.assertEqual(format_outline(pages), pages)

    def test_leave_code_tables_and_links_alone(self):
        for first in (
            "~~~markdown\n" + self.pages[7] + "\n~~~",
            "<pre>\n" + self.pages[7] + "\n</pre>",
            section("> g. INFORMACIÓN GENERAL"),
            section("g. [INFORMACIÓN GENERAL](https://example.org)"),
            section("| g. INFORMACIÓN GENERAL |"),
        ):
            pages = {**self.pages, 7: first}
            self.assertEqual(format_outline(pages), pages)
