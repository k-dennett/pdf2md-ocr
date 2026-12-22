import unittest

from pdf2md_ocr.quality import assess_text, plain_prediction


def assess(**kwargs):
    page = dict(
        raw=None,
        body="",
        markdown="",
        furniture="",
        has_visual=False,
        page_has_ink=None,
        stop_reason=None,
        num_tokens=None,
        token_limit=None,
    )
    return dict(assess_text(**(page | kwargs)))


class QualityTests(unittest.TestCase):
    def test_isolated_amounts_after_labels_are_a_reason_to_check_the_reading_order(self):
        labels = "Materiales\n\nTransporte\n\nSuma final"
        prices = "$ 15.500\n\n$4.500\n\n$20.000"
        self.assertIn("detached_amounts", assess(markdown=labels + "\n\n" + prices))
        self.assertNotIn("detached_amounts", assess(markdown=prices))
        table = "| Materiales | $15.500 |\n| Transporte | $4.500 |\n| Suma final | $20.000 |"
        self.assertNotIn("detached_amounts", assess(markdown=table))

    def test_clean_unlimited_and_doctags_without_removing_references(self):
        self.assertEqual(
            plain_prediction(
                "<PAGE><BLOCK>title<LEVEL1>[10, 20, 90, 99]<FORK>Registro"
                "<BLOCK>text[1， 2， 3， 4]<FORK>Ver [1] &amp; [2]."
                "<BLOCK>table[0,0,100,100]<FORK><table><tr><td>A</td><td>B</td></tr></table>"
            ),
            "Registro\nVer [1] & [2].\nA B",
        )
        self.assertEqual(
            plain_prediction(
                "<doctag><text><loc_1><loc_20><loc_250><loc_430>Inicio</text>"
                "<otsl><fcel>Fecha<fcel>Curso<nl><fcel>Hoy</otsl></doctag>"
            ),
            "Inicio\nFecha Curso\nHoy",
        )

    def test_repetition_counts_sequential_lines_without_quoting_content(self):
        text = "Inicio\n\n" + "28\n\n" * 362 + "Fin"
        result = assess(body=text, markdown=text)
        self.assertEqual(list(result), ["repetition"])
        self.assertIn("362", result["repetition"])
        self.assertNotIn("28", result["repetition"])
        self.assertFalse(assess(markdown="28\notra línea\n" * 362))

    def test_valid_repeated_forms_and_cells(self):
        raw = "<otsl>" + "<fcel>Curso<ecel><nl>" * 40 + "</otsl>"
        form = "| Curso |   |\n" * 40 + "Nombre ________\n" * 20
        self.assertFalse(assess(raw=raw, body="Curso", markdown=form, has_visual=True))
        html = "<table><tr><td>Curso<td>Hora</table>"
        self.assertFalse(assess(raw=html, body="Curso Hora", markdown="Curso Hora"))

    def test_deliberately_stopped_loop_has_one_warning_and_unknown_stop_is_reported(self):
        loop = "42\n\n" * 64
        response = "<doctag>" + "<text>42</text>" * 64
        result = assess(raw=response, markdown=loop, stop_reason="stop_sequence")
        self.assertEqual(list(result), ["repetition"])
        self.assertIn("64 veces", result["repetition"])
        self.assertIn("truncated", assess(markdown="Inicio", stop_reason="stop_sequence"))
        self.assertIn("truncated", assess(markdown=loop, raw=response, stop_reason="length"))

    def test_truncated_model_responses(self):
        for raw in [
            "<table><tr><td>Hola</td></tr>",
            "Texto <td",
            "<text>Hola",
            "<otsl><fcel>",
            "<PAGE><BLOCK>text[830,735,",
        ]:
            with self.subTest(raw=raw):
                self.assertIn("truncated", assess(raw=raw))
        self.assertIn("truncated", assess(stop_reason="length"))
        self.assertIn(
            "truncated",
            assess(stop_reason="unspecified", num_tokens=8000, token_limit=8000),
        )
        self.assertFalse(assess(stop_reason="end_of_sequence", num_tokens=8000, token_limit=8000))
        self.assertFalse(assess(stop_reason="unspecified", num_tokens=250, token_limit=8000))

    def test_sparse_requires_visible_page_without_a_recognized_figure(self):
        self.assertIn("sparse", assess(markdown="## 25", page_has_ink=True))
        self.assertFalse(assess(page_has_ink=False))
        self.assertFalse(assess(page_has_ink=None))
        self.assertFalse(assess(page_has_ink=True, has_visual=True))
        image = "![Image](data:image/png;base64," + "A" * 50000 + ")"
        self.assertEqual(plain_prediction(image), "")
        self.assertIn("sparse", assess(markdown=image, page_has_ink=True))

    def test_flags_loss_at_the_matching_stage_only(self):
        notice = "Circular modificada por resolución exenta de septiembre."
        raw = f"<page_header>{notice}</page_header><text>Inicio</text>"
        page = dict(raw=raw, body="Inicio", markdown="Inicio")
        self.assertEqual(list(assess(**page)), ["parse_loss"])
        self.assertEqual(list(assess(**page, furniture=notice)), ["excluded_header_footer"])
        page["body"] += " " + notice
        self.assertEqual(list(assess(**page)), ["export_loss"])
        page["markdown"] += "\n## " + notice.upper()
        self.assertFalse(assess(**page))
        self.assertFalse(assess(furniture="Página 12 de 30"))

    def test_markup_does_not_inflate_word_loss(self):
        raw = (
            "<PAGE><BLOCK>title<LEVEL1>[1,2,3,4]<FORK>Curso"
            "<BLOCK>page_number[5,6,7,8]<FORK>2"
            "<BLOCK>text[9,10,11,12]<FORK>Fecha"
            "<BLOCK>image_caption[12,13,14,15]<FORK>Acta"
        )
        self.assertFalse(
            assess(
                raw=raw,
                body="Curso Fecha Acta",
                furniture="2",
                markdown="## Curso\nFecha\n![Firma](data:image/png;base64,YWJj)\nActa",
            )
        )

    def test_suspect_characters_without_reporting_personal_data(self):
        text = "TestigoReservado enseæanza podrÆ"
        result = assess(body=text, markdown=text)
        self.assertIn("unusual_characters", result)
        self.assertNotIn("TestigoReservado", str(result))
        self.assertFalse(assess(markdown="El año de enseñanza terminó."))
