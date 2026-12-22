"""Restore existing OCR section labels without filling gaps in a document."""

import gc
import unittest
import weakref

from pdf2md_ocr.outline import Outline, format_outline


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

    def test_incremental_outline_remembers_positions_without_retaining_page_text(self):
        references = []

        class TrackedText(str):
            def splitlines(self, keepends=False):
                lines = [TrackedText(line) for line in super().splitlines(keepends)]
                references.extend(weakref.ref(line) for line in lines)
                return lines

        outline = Outline()
        for n, section_text in self.pages.items():
            text = TrackedText(section_text)
            references.append(weakref.ref(text))
            outline.add(n, text)
            del text
        gc.collect()
        self.assertTrue(all(ref() is None for ref in references))
        outline.finish()
        self.assertEqual(outline.apply(7, self.pages[7]), page("## g. INFORMACIÓN GENERAL"))
        self.assertEqual(outline.apply(9, self.pages[9]).count("## "), 3)

    def test_intervening_paragraphs_keep_the_sequence_but_a_page_gap_breaks_it(self):
        outline = Outline()
        outline.add(7, self.pages[7])
        for n in range(8, 100):
            outline.add(n, "Continúa el apartado.")
        outline.add(100, self.pages[8])
        outline.add(101, self.pages[9])
        outline.add(102, self.pages[7])
        outline.add(103, self.pages[8])
        outline.add(105, self.pages[9])
        outline.finish()
        self.assertEqual(outline.apply(7, self.pages[7]), page("## g. INFORMACIÓN GENERAL"))
        self.assertEqual(outline.apply(99, "Continúa el apartado."), "Continúa el apartado.")
        self.assertEqual(outline.apply(102, self.pages[7]), self.pages[7])
        self.assertEqual(outline.apply(105, self.pages[9]), self.pages[9])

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
