"""Casos de contraste de datos críticos en una página de prosa."""

import unittest

from pdf2md_ocr.critical_text import compare_text, count_facts
from pdf2md_ocr.critical_types import Difference


class CriticalTextTests(unittest.TestCase):
    def test_percent_escapes_in_a_wrapped_url_are_not_attendance_figures(self):
        for part in ("ref%202006%20CB", "Ref%20 2006%20Bach", "Ref%20\n2006%20Bach", "/2006%20Bach"):
            self.assertEqual(count_facts(f"https://ejemplo.invalid/{part}/programa"), 0)
        self.assertEqual(count_facts("El 60% o 70% de la asistencia. Tasa de 80%de cobertura."), 3)

    def test_changes_keep_what_each_reading_said(self):
        cases = (
            ("article", "Rige el art. {} de la ley.", "15", "16"),
            ("article", "Ver artículo {}", "14 bis", "14 ter"),
            ("article", "Ver artículo {}", "3-A", "3-B"),
            ("folio", "Folio Nº {}", "AC-00781-B", "AC-00718-B"),
            ("folio", "Número de folio: {}", "0042", "042"),
            ("date", "Santiago, {}", "12 de mayo de 2026", "12 de marzo de 2026"),
            ("date", "Fecha de ingreso: {}", "10/12/2026", "12/10/2026"),
            ("deadline", "En el plazo de {}.", "30 días", "20 días"),
            ("deadline", "En el plazo de {}.", "15 días hábiles", "15 días corridos"),
            ("deadline", "Debe responder en {}.", "un día hábil", "un día"),
            ("deadline", "La duración será de {}.", "dos semanas", "dos meses"),
            ("name", "Nombre: {}", "María José Muñoz", "María José Munoz"),
            ("name", "Firmado por {}", "Juan Pérez", "Juan Pérez Soto"),
            ("name", "Responsable: {}", "Luis A. Pérez", "Luis A. Prado"),
            ("name", "Sra. {}", "Ana de la Cruz", "Ana de la Fuente"),
            ("amount", "Costo de {}.", "$1.500.000", "$150.000"),
            ("amount", "Ajuste de {}.", "-$22.000", "$22.000"),
            ("amount", "Costo de {}.", "12 UF", "12 UTM"),
            ("amount", "Costo de {}.", "1,250 UF", "1250 UF"),
            ("amount", "Honorarios de {}.", "US$125,50", "$125,50"),
            ("percent", "El aporte cubre {}.", "7,5 %", "75%"),
        )
        for kind, template, first, second in cases:
            with self.subTest(primary=first, reference=second):
                self.assertEqual(
                    compare_text(template.format(first), template.format(second)),
                    [Difference(kind, first, second)],
                )

    def test_formatting_variants_do_not_change_values(self):
        cases = (
            ("**Art. 015.º**", "ARTÍCULO N° 15"),
            ("Art. 1º", "Artícu-\nlo primero"),
            ("Arts. 14 quáter, 15 y 16", "artículos 16, 14 QUATER y 15"),
            ("Folio N.º 00015-A", "FOLIO: 00015-a"),
            ("3 de febrero del año 2026", "2026-02-03"),
            ("1° de setiembre de 2026", "01.09.2026"),
            ("06-ENE-2025", "6/1/2025"),
            ("30\ndías hábiles", "treinta dias habiles"),
            ("Plazo de seis ho\x02ras", "plazo de 6 hrs."),
            ("En cuarenta y cinco días", "en 45 días"),
            ("Directora: José Reyes\nValparaíso, 14 de marzo de 2026",
             "Directora: JOSE REYES\nViña del Mar, 14/03/2026"),
            ("**Nombre completo:** María José\nMuñoz", "Nombre: MARIA JOSE MUÑOZ"),
            ("Nombre: María José Muñoz", "Nombre: maria jose muñoz"),
            ("Nombre: María José Muñoz", "María José Muñoz"),
            ("Firmado digitalmente por José Ríos", "Firmado por JOSE RIOS"),
            ("Tasa: 75,50 %", "Tasa: 75.5 por ciento"),
            ("$1.500.000,00", "CLP 1 500 000"),
            ("$ 1.000.000", "1.000.000 de pesos"),
            ("US$1,200.50", "1200,5 dólares"),
        )
        for first, second in cases:
            with self.subTest(primary=first, reference=second):
                self.assertGreater(count_facts(first), 0)
                self.assertEqual(compare_text(first, second), [])

    def test_omissions_preserve_side_and_only_expose_values(self):
        first = "Referencia interna. Según los artículos 45, 46 y 47, hay un plazo de 30 días."
        second = "Según los artículos 45 y 47, hay un plazo."
        self.assertCountEqual(compare_text(first, second), [
            Difference("article", "46", ""), Difference("deadline", "30 días", ""),
        ])
        self.assertCountEqual(compare_text(second, first), [
            Difference("article", "", "46"), Difference("deadline", "", "30 días"),
        ])

    def test_reordered_and_repeated_facts_cancel_once(self):
        first = "Folios A-03 y A-07. Artículo 1. Art. 5. Según el artículo 5."
        second = "Artículo 5. Folios A-07 y A-03. Según el artículo 1. Art. 9."
        self.assertEqual(count_facts(first), 5)
        self.assertEqual(compare_text(first, second), [Difference("article", "5", "9")])

    def test_unique_labels_allow_swapped_values_but_not_reordering_alerts(self):
        first = "Aporte: 75 %. Saldo: 25 %."
        self.assertEqual(compare_text(first, "Saldo: 25 %. Aporte: 75 %."), [])
        self.assertCountEqual(compare_text(first, "Aporte: 25 %. Saldo: 75 %."), [
            Difference("percent", "75 %", "25 %", "aporte"), Difference("percent", "25 %", "75 %", "saldo"),
        ])

    def test_no_names_or_facts_in_unlabelled_text_or_page_numbers(self):
        text = "María José Muñoz\nMinisterio de Educación. 25 estudiantes de 7 años. Página 18 de 20."
        self.assertEqual(count_facts(text), 0)
        self.assertEqual(compare_text(text, "Juan Pérez. Página 20 de 20."), [])

    def test_name_is_missing_if_the_person_is_not_mentioned(self):
        self.assertEqual(
            compare_text("Firmado por María Pérez.", "Firmado por ________."),
            [Difference("name", "María Pérez", "")],
        )

    def test_resolution_and_stamp_date_are_separate_values(self):
        first = "RESOLUCIÓN EXENTA N°\n\n5728*03.08.2024"
        second = "RESOLUCIÓN EXENTA N°\nDOCUMENTO TOTALMENTE\n3728*03.08.2024\nTRAMITADO"
        self.assertEqual(count_facts(first), 2)
        self.assertEqual(count_facts(second), 2)
        self.assertEqual(compare_text(first, second), [Difference("resolution", "5728", "3728")])
        self.assertEqual(
            compare_text(first, first.replace("03.08", "04.08")),
            [Difference("date", "03.08.2024", "04.08.2024")],
        )

    def test_joined_resolution_does_not_hide_an_unreadable_date(self):
        first = "RESOLUCIÓN EXENTA N° 812 17.02.2023"
        second = "RESOLUCIÓN EXENTA N°\n81217.02.2023"
        self.assertEqual(compare_text(first, second), [Difference("date", "17.02.2023", "")])

    def test_ocr_spacing_and_position_of_stamps(self):
        for first, second in (
            ("REX Nº 3.728", "Resolución exenta N° 3728"),
            ("RESOLUCIÓN EXENTA N°\n0052", "0052\nRESOLUCIÓN EXENTA N°\nSANTIAGO,"),
            ("Resolución Exenta N° 471", "RESOLUCIÓN EXENTA NJ471"),
            ("0 3 AGO 2024", ".03 AGO 2024"),
            ("2 8 SEP 2023", "28 de septiembre de 2023"),
        ):
            with self.subTest(primary=first, reference=second):
                self.assertEqual(count_facts(first), 1)
                self.assertEqual(compare_text(first, second), [])

    def test_open_circle_bullet_is_not_a_deadline(self):
        self.assertEqual(count_facts("0\nHora de Salida\n0 Hora de Regreso"), 0)
        self.assertEqual(
            compare_text("Plazo de 0 horas", "Plazo de 8 horas"),
            [Difference("deadline", "0 horas", "8 horas")],
        )
