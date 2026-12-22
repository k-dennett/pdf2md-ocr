"""Mide la detección de discrepancias en lecturas ficticias, sin PDF ni modelos."""

from collections import Counter
from dataclasses import dataclass

from pdf2md_ocr.critical import LABELS, compare_readings
from pdf2md_ocr.critical_types import Difference


@dataclass(frozen=True)
class Expected:
    kind: str
    primary: str
    reference: str
    labels: tuple[str, ...] = ()

    def matches(self, item: Difference) -> bool:
        # A warning about the right kind but the wrong values or row is a miss.
        return (
            (self.kind, self.primary, self.reference) == (item.kind, item.primary, item.reference)
            and all(label in item.context for label in self.labels)
        )


@dataclass(frozen=True)
class Case:
    title: str
    primary: str
    reference: str
    expected: tuple[Expected, ...] = ()


def change(title: str, kind: str, template: str, primary: str, reference: str) -> Case:
    return Case(
        title, template.format(primary), template.format(reference),
        (Expected(kind, primary, reference),),
    )


TABLE = """| Sede | Mañana | Tarde |
|---|---:|---:|
| Norte | 25 | 75 |
| Sur | 75 | 60 |"""

MIXED = """Folio 1234-A

Según el artículo 15 del reglamento, el plazo es de 30 días.

El aporte asciende a $1.500.000 y cubre el 75 % del total."""

CASES = (
    change("Referencia a otro artículo", "article", "Se aplica el artículo {} del reglamento.", "16", "15"),
    change("Segundo artículo", "article", "Rigen el artículo 8 y el artículo {}.", "52", "25"),
    Case("Referencia omitida", "Rige el artículo 8.", "Rigen los artículos 8 y 15.",
         (Expected("article", "", "15"),)),
    change("Folio con dígitos transpuestos", "folio", "Folio {}", "00871-A", "00817-A"),
    change("Letra del folio", "folio", "Folio {}", "0012-B", "0012-D"),
    Case("Folio añadido", "Acta. Folio 840-C", "Acta.", (Expected("folio", "840-C", ""),)),
    change("Número junto a la fecha del sello", "resolution", "Resolución exenta N° {}*04.08.2025",
           "4726", "4728"),
    Case("Año ilegible en el sello", "06 OCT 202š", "06 OCT 2023", (Expected("date", "", "06 OCT 2023"),)),
    change("Día de la sesión", "date", "La sesión fue el {}.", "12/03/2026", "21/03/2026"),
    change("Mes en palabras", "date", "Se firmó el {}.", "6 de mayo de 2026", "6 de marzo de 2026"),
    Case(
        "Fechas de apertura y cierre invertidas",
        "Apertura: 04/06/2026\nCierre: 02/06/2026",
        "Apertura: 02/06/2026\nCierre: 04/06/2026",
        (Expected("date", "04/06/2026", "02/06/2026"), Expected("date", "02/06/2026", "04/06/2026")),
    ),
    change("Duración del plazo", "deadline", "El plazo es de {}.", "20 días", "30 días"),
    change("Unidad del plazo", "deadline", "El plazo es de {}.", "24 días", "24 horas"),
    change("Segundo apellido", "name", "Nombre: {}", "María Paz Soto Díaz", "María Paz Soto Ríos"),
    change("Nombre de pila", "name", "Nombre: {}", "Ana Torres", "Eva Torres"),
    change("Porcentaje de asistencia", "percent", "Asistencia del {}.", "85 %", "95 %"),
    change("Coma decimal", "percent", "Tasa del {}.", "75%", "7,5%"),
    change("Cero perdido", "amount", "Monto total de {}.", "$150.000", "$1.500.000"),
    change("Cero añadido", "amount", "El descuento es de {}.", "$12.500", "$1.250"),
    Case(
        "Intercambio entre filas",
        TABLE.replace("Norte | 25", "Norte | 75").replace("Sur | 75", "Sur | 25"),
        TABLE,
        (Expected("cell", "75", "25", ("Norte", "Mañana")), Expected("cell", "25", "75", ("Sur", "Mañana"))),
    ),
    Case(
        "Intercambio entre columnas",
        TABLE.replace("25 | 75", "75 | 25"),
        TABLE,
        (Expected("cell", "75", "25", ("Norte", "Mañana")), Expected("cell", "25", "75", ("Norte", "Tarde"))),
    ),
    Case(
        "Artículo, plazo y monto con folio y porcentaje correctos",
        MIXED.replace("artículo 15", "artículo 16").replace("30 días", "20 días").replace("$1.500.000", "$150.000"),
        MIXED,
        (Expected("article", "16", "15"), Expected("deadline", "20 días", "30 días"),
         Expected("amount", "$150.000", "$1.500.000")),
    ),
    Case("Párrafo omitido", "Folio 1234-A\n\n" + MIXED.split("\n\n")[-1], MIXED,
         (Expected("article", "", "15"), Expected("deadline", "", "30 días"))),
    Case("Texto sin cambios", MIXED, MIXED),
    Case("Resolución con miles", "Resolución exenta N° 2.632", "Resolución exenta N° 2632"),
    Case("Puntuación en sello", ".04 AGO 2020", "0 4 AGO 2020"),
    Case("Viñeta de formulario", "0 Hora de Salida", "- Hora de Salida"),
    Case("Abreviatura de artículo", "Rige el art. 15.", "Rige el artículo 15."),
    Case("Rótulo del folio", "Folio N° 00817-A", "Folio 00817-A"),
    Case("Fecha equivalente", "Se firmó el 06/03/2026.", "Se firmó el 6 de marzo de 2026."),
    Case("Salto de línea", "El plazo es de 30\ndías.", "El plazo es de 30 días."),
    Case("Plazo en palabras", "Son treinta días hábiles.", "Son 30 días hábiles."),
    Case("Mayúsculas en el nombre", "Nombre: MARÍA SOTO", "Nombre: María Soto"),
    Case("Espacio antes del signo", "Asistencia del 95%.", "Asistencia del 95 %."),
    Case("Separador de miles", "Monto de $1500000.", "Monto de $1.500.000."),
    Case("Tabla sin cambios", TABLE, TABLE),
    Case("Filas reordenadas", TABLE.replace("| Norte | 25 | 75 |\n| Sur | 75 | 60 |",
                                           "| Sur | 75 | 60 |\n| Norte | 25 | 75 |"), TABLE),
    Case("Columnas reordenadas", """| Sede | Tarde | Mañana |
|---|---:|---:|
| Norte | 75 | 25 |
| Sur | 60 | 75 |""", TABLE),
)


def score(case: Case, observations: list[Difference]) -> tuple[Counter, Counter, Counter]:
    """Match individual alerts one to one. A non-comparable table is not a changed cell."""
    remaining = list(case.expected)
    found, extra = Counter(), Counter()
    for item in observations:
        if item.kind == "table":
            continue
        match = next((e for e in remaining if e.matches(item)), None)
        if match is None:
            extra[item.kind] += 1
        else:
            found[match.kind] += 1
            remaining.remove(match)
    return found, Counter(e.kind for e in remaining), extra


def main() -> int:
    hits, missed, extra = Counter(), Counter(), Counter()
    passed = clean = clean_passed = 0
    for case in CASES:
        found, missing, unexpected = score(case, compare_readings(case.primary, case.reference))
        hits.update(found)
        missed.update(missing)
        extra.update(unexpected)
        passed += not (missing or unexpected)
        if not case.expected:
            clean += 1
            clean_passed += not unexpected
        print(
            f"{case.title} · Aciertos {found.total()} · Omisiones {missing.total()} · "
            f"Falsas alarmas {unexpected.total()}"
        )

    print(f"\nCasos correctos {passed}/{len(CASES)} · Controles sin falsas alarmas {clean_passed}/{clean}")
    print(f"{'Tipo':<14} {'Aciertos':>10} {'Omisiones':>10} {'Falsas alarmas':>16}")
    for kind in sorted(hits.keys() | missed.keys() | extra.keys(), key=lambda k: LABELS.get(k, k)):
        print(f"{LABELS.get(kind, kind):<14} {hits[kind]:>10} {missed[kind]:>10} {extra[kind]:>16}")
    print(f"{'Total':<14} {hits.total():>10} {missed.total():>10} {extra.total():>16}")
    return int(bool(missed or extra))


if __name__ == "__main__":
    raise SystemExit(main())
