import unittest

from pdf2md_ocr.lists import format_lists


GROUPS = "- Equipo:\n- Uno.\n- Dos.\n- Tareas:\n- Tres.\n- Cuatro."
NESTED = "- Equipo:\n    - Uno.\n    - Dos.\n- Tareas:\n    - Tres.\n    - Cuatro."


class ListTests(unittest.TestCase):
    def test_repeated_groups_preserve_breaks_and_surrounding_content(self):
        before = "![Image](data:image/png;base64,abcd)\n\n## Plan\n\n"
        after = "\n\nVer el [sitio](https://example.org).\n"
        for separator in ("\n", "\n\n", "\r\n"):
            source = before + GROUPS.replace("\n", separator) + after
            result = format_lists(source)
            self.assertEqual(result, before + NESTED.replace("\n", separator) + after)
            self.assertEqual(format_lists(result), result)

    def test_following_page_requires_evidence_of_continued_groups(self):
        start = "- Fin del grupo anterior.\n- Comunidad:\n- Uno.\n- Dos."
        previous = GROUPS + "\n\n$ ^{3} $  Disponible en:\n\nhttps://example.org"
        expected = "- Fin del grupo anterior.\n- Comunidad:\n    - Uno.\n    - Dos."
        self.assertEqual(format_lists(start, previous=previous), expected)
        self.assertEqual(format_lists(start), start)
        self.assertEqual(
            format_lists(start, previous=previous + "\n\n## Sección"), start
        )
        later = "## Sección\n\n" + start
        self.assertEqual(format_lists(later, previous=previous), later)

    def test_remove_uniform_double_bullets_only(self):
        for symbol in ("·", "•", "-"):
            repeated = f"- {symbol} Árbol\n- {symbol} Fruto\n"
            result = format_lists(repeated)
            self.assertEqual(result, "- Árbol\n- Fruto\n")
            self.assertEqual(format_lists(result), result)

    def test_ambiguous_or_structured_lists_remain_unchanged(self):
        for source in (
            "- Anterior.\n" + GROUPS,
            "- Contacto:\n- Nombre\n- Dirección\n- Otro campo",
            GROUPS + "\n- Incompleto:",
            GROUPS.replace("Uno.", "i. Uno."),
            GROUPS.replace("Uno.", "1. Uno."),
            GROUPS.replace("Uno.", "A | B"),
            GROUPS + "\ncontinúa aquí",
            GROUPS + "\n    - Anidado",
            "- · Uno",
            "- - Uno\n- · Dos",
            "- - Uno\n- Otro",
            "- - 1\n- - 2",
            "```md\n\n" + GROUPS + "\n\n```",
            "~~~\n\n" + GROUPS + "\n\n~~~",
            "<pre>\n\n" + GROUPS + "\n\n</pre>",
        ):
            with self.subTest(source=source):
                self.assertEqual(format_lists(source), source)
