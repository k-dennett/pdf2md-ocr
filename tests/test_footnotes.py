import unittest

from pdf2md_ocr.footnotes import format_footnotes


class FootnoteTests(unittest.TestCase):
    def test_decimal_and_multiple_calls_on_one_line(self):
        source = (
            "La nota mínima es un 4.0 23 , según este reglamento 24 .\n\n"
            "23 Artículo 8 del Decreto Nº 67, de 2018.\n\n"
            "24 Según el artículo 43, letra b).\n"
        )
        expected = (
            "La nota mínima es un 4.0²³, según este reglamento²⁴.\n\n"
            "²³ Artículo 8 del Decreto Nº 67, de 2018.\n\n"
            "²⁴ Según el artículo 43, letra b).\n"
        )
        self.assertEqual(format_footnotes(source), expected)
        self.assertEqual(format_footnotes(expected), expected)

    def test_paired_latex_with_url_and_windows_newlines(self):
        source = (
            "El registro PIE $ ^{26} $ , para el curso.\r\n\r\n"
            "$ ^{26} $  Disponible en:\r\n\r\nhttps://example.org/pie/26/"
        )
        self.assertEqual(
            format_footnotes(source),
            "El registro PIE²⁶, para el curso.\r\n\r\n"
            "²⁶ Disponible en:\r\n\r\nhttps://example.org/pie/26/",
        )

    def test_no_guessing_ambiguous_or_unpaired_numbers(self):
        for line in (
            "Calificación 4.023 .",
            "Ver artículo 23 .",
            "Ver leyes 23 .",
            "See section 23 .",
            "Ley 23 .",
            "Texto 23.",
            "Texto23.",
            "Texto 24 .",
            "Texto 23 . Texto 23 .",
            "Texto $ ^{23} $ .",
            "Texto 23 .\n\n23 Otra nota.",
            "Texto 23 .\n\n<!-- Página 5 -->",
        ):
            with self.subTest(line=line):
                source = line + "\n\n23 Nota de referencia."
                self.assertEqual(format_footnotes(source), source)

    def test_leave_existing_markup_alone(self):
        for line in (
            "| Texto 7 . |",
            "![Texto 7 .](data:image/png;base64,YWJj)",
            "[Texto 7 .](https://example.org/)",
            "    Texto 7 .",
            "`Texto 7 .`",
            "```\nTexto 7 .\n```",
            "~~~\nTexto 7 .\n~~~",
            "## Texto 7 .",
        ):
            with self.subTest(line=line):
                source = line + "\n\n7 Nota al pie."
                self.assertEqual(format_footnotes(source), source)

    def test_nonfinal_note_and_math_are_untouched(self):
        for source in (
            "Texto 3 .\n\n3 Nota en el cuerpo.\n\nOtro párrafo.",
            "Total 3 .\n\n3 Unidades.",
            "Total 3 .\n\n3 Unidades de medida",
            "Valor 2.5 $^{3}$ .\n\n$^{3}$ Nota al pie.",
            "Texto 3 .",
        ):
            with self.subTest(source=source):
                self.assertEqual(format_footnotes(source), source)
