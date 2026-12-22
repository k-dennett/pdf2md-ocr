import unittest

from pdf2md_ocr.critical_tables import compare_tables, compare_tables_with_count, split_tables
from pdf2md_ocr.critical_types import Difference


TABLE = """| Sede | Mañana | Tarde |
| :--- | ---: | ---: |
| Norte | 25 | 75 |
| Sur | 75 | 60 |"""


def amount(value, label="Norte"):
    return f"| Sede | Monto |\n| --- | ---: |\n| {label} | {value} |"


class TableParsingTests(unittest.TestCase):
    def test_remove_only_tables_and_keep_prose_separate(self):
        prose, count = split_tables(f"Antes\n{TABLE}\nDespués\n{amount('12')}")
        self.assertEqual(count, 2)
        self.assertEqual(prose.split(), ["Antes", "Después"])

    def test_no_table_in_fenced_code_or_picture(self):
        text = f"~~~markdown\n{TABLE}\n~~~\n![Tabla](recorte.png)\nCantidad | nota"
        self.assertEqual(split_tables(text), (text, 0))

    def test_escaped_pipes_optional_edges_and_accents(self):
        text = "Sede | Monto\n:---|---:\n**Centro \\| Sur** | 25"
        ref = amount("75", r"céntro \| sur")
        self.assertEqual(compare_tables(text, ref), [
            Difference("cell", "25", "75", "Tabla 1 · fila Centro | Sur · columna Monto")
        ])

    def test_table_without_rows_is_not_plain_text(self):
        text = "| Sede | Monto |\n|---|---|"
        self.assertEqual(split_tables(text)[1], 1)
        self.assertEqual(compare_tables(text, amount("1"))[0].kind, "table")


class TableAlignmentTests(unittest.TestCase):
    def test_typed_cells_aligned_by_location_even_when_values_are_not_numbers(self):
        header = "| Sede | Vencimiento | Referencia | Folio | Nombre |\n|---|---|---|---|---|\n"
        a = header + "| Norte | 02/03/2026 | Artículo 16 | 00123-A | María Pérez |"
        b = header + "| Norte | 03/03/2026 | Artículo 15 | 123-A | María Gómez |"
        differences, checked = compare_tables_with_count(a, b)
        self.assertEqual(checked, 4)
        self.assertEqual([d.primary for d in differences], ["02/03/2026", "Artículo 16", "00123-A", "María Pérez"])
        self.assertTrue(all("fila Norte" in d.context for d in differences))
        self.assertEqual(compare_tables(a, a.replace("02/03/2026", "2 de marzo de 2026")), [])

    def test_row_and_column_reordering_does_not_change_cell_ownership(self):
        other = """| Tarde | Sede | Mañana |
|---|---|---|
| 60 | SUR | 75 |
| 75 | Norte | 25 |"""
        self.assertEqual(compare_tables_with_count(TABLE, other), ([], 4))
        self.assertEqual(compare_tables_with_count(other, TABLE), ([], 4))

    def test_values_swapped_across_rows(self):
        other = TABLE.replace("Norte | 25", "Norte | 75").replace("Sur | 75", "Sur | 25")
        self.assertEqual(compare_tables(TABLE, other), [
            Difference("cell", "25", "75", "Tabla 1 · fila Norte · columna Mañana"),
            Difference("cell", "75", "25", "Tabla 1 · fila Sur · columna Mañana"),
        ])

    def test_values_swapped_across_columns(self):
        other = TABLE.replace("25 | 75", "75 | 25")
        self.assertEqual(compare_tables(TABLE, other), [
            Difference("cell", "25", "75", "Tabla 1 · fila Norte · columna Mañana"),
            Difference("cell", "75", "25", "Tabla 1 · fila Norte · columna Tarde"),
        ])

    def test_two_categorical_labels_can_identify_a_row_together(self):
        text = """| Fluidez | Comprensión | N° | Notas |
|---|---|---|---|
| Alta | Alta | 20 | Evaluar |
| Alta | Baja | 4 | Sin indicación |
| Baja | Alta | 6 | Sin indicación |
| Baja | Baja | 3 | Evaluar |"""
        other = text.replace("4", "7").replace("Evaluar", "Observar")
        self.assertEqual(compare_tables_with_count(text, other), ([
            Difference("cell", "4", "7", "Tabla 1 · fila Alta / Baja · columna N°")
        ], 4))

    def test_numbered_rows_and_text_observations(self):
        text = "| Día | Altura | Observación |\n|---|---|---|\n| 1 | 5 cm | Igual |\n| 4 | 7 cm | Igual |"
        self.assertEqual(compare_tables_with_count(text, text.replace("7 cm", "8 cm")), ([
            Difference("cell", "7 cm", "8 cm", "Tabla 1 · fila 4 · columna Altura")
        ], 2))

    def test_purely_numeric_rows_without_an_identifier_are_ambiguous(self):
        text = "| Norte | Sur |\n|---|---|\n| 25 | 75 |"
        self.assertEqual(compare_tables_with_count(text, text), ([], 2))
        other = text + "\n| 75 | 25 |"
        items, count = compare_tables_with_count(other, other)
        self.assertEqual(count, 0)
        self.assertEqual([d.kind for d in items], ["table"])

    def test_repeated_table_headers_disambiguated_by_labels(self):
        left = "\n\n".join([amount("25"), TABLE, amount("75", "Sur")])
        right = "\n\n".join([amount("7", "Sur"), amount("25"), TABLE])
        self.assertEqual(compare_tables_with_count(left, right), ([
            Difference("cell", "75", "7", "Tabla 3 · fila Sur · columna Monto")
        ], 6))

    def test_indistinguishable_tables_are_not_paired_by_position(self):
        left = f"{amount('25')}\n\n{amount('75')}"
        right = f"{amount('75')}\n\n{amount('25')}"
        items, compared = compare_tables_with_count(left, right)
        self.assertEqual({d.kind for d in items}, {"table"})
        self.assertEqual(compared, 0)

    def test_duplicate_headers_do_not_hide_unambiguous_column(self):
        text = "| Sede | A | A | B |\n|---|---|---|---|\n| Norte | 25 | 75 | 10 |"
        items, compared = compare_tables_with_count(text, text.replace("25 | 75 | 10", "75 | 25 | 20"))
        self.assertEqual(compared, 1)
        self.assertEqual([d.kind for d in items], ["table", "cell"])
        self.assertIn("columna B", items[-1].context)

    def test_ambiguous_or_missing_rows_do_not_cause_spurious_cell_alerts(self):
        for other in [
            TABLE.replace("Sur", "Norte"),
            TABLE.replace("Sur", ""),
            TABLE.replace("75 | 60 |", "70 |"),
            TABLE.replace("| ---: | ---: |", "| ---: |"),
            TABLE.replace("Sur", "Este"),
        ]:
            with self.subTest(other=other):
                self.assertEqual({d.kind for d in compare_tables(TABLE, other)}, {"table"})

    def test_no_table_on_one_side(self):
        for other in ["Sede Norte 25", "![Tabla](tabla.png)", ""]:
            self.assertEqual(compare_tables(TABLE, other)[0].reference, "")
            self.assertEqual(compare_tables(other, TABLE)[0].primary, "")
            self.assertEqual(compare_tables_with_count(TABLE, other)[1], 0)
            self.assertEqual(compare_tables(other, other), [])


class TableQuantityTests(unittest.TestCase):
    def test_equivalent_chilean_formats(self):
        for left, right in [
            ("$1.500.000", "CLP 1 500 000"),
            ("$ −1.500,50", "-$1500,5"),
            ("1.500", "1500"),
            ("(1.500,5)", "–1500,50"),
            ("+25,50 %", "25.5%"),
            ("2,50 cm", "2.5 cm"),
        ]:
            with self.subTest(left=left, right=right):
                self.assertEqual(compare_tables_with_count(
                    amount(left, "Media (64 – 73)"), amount(right, "Media (64 - 73)")
                ), ([], 1))

    def test_value_unit_sign_and_empty_cell(self):
        for a, b in [
            ("$150.000", "$1.500.000"), ("7,5 %", "75%"), ("25%", "25"),
            ("−4", "+4"), ("15 días", "15 horas"), ("0", ""), ("", "30"),
            ("1.001", "1,001"), ("$220", "US$220"),
        ]:
            with self.subTest(a=a, b=b):
                self.assertEqual(compare_tables_with_count(amount(a), amount(b)), ([
                    Difference("cell", a, b, "Tabla 1 · fila Norte · columna Monto")
                ], 1))

    def test_do_not_count_prose_or_two_empty_cells(self):
        self.assertEqual(compare_tables_with_count(amount(""), amount("")), ([], 0))
        self.assertEqual(compare_tables_with_count(amount("Sin dato"), amount("Sin registro")), ([], 0))

    def test_keep_long_cell_content_out_of_warning(self):
        label = "Nombre muy largo " * 20
        item, = compare_tables(amount("9", label), amount("8", label))
        self.assertLess(len(item.context), 100)
