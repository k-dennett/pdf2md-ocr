"""Compare only visible values on the same physical page, without choosing a winner."""

import re
from dataclasses import dataclass

from .critical_tables import compare_tables_with_count, split_tables
from .critical_text import compare_text_with_count
from .critical_types import Difference


LABELS = {
    "article": "Artículo", "folio": "Folio", "date": "Fecha", "deadline": "Plazo",
    "name": "Nombre", "percent": "Porcentaje", "amount": "Monto", "cell": "Celda",
    "table": "Tabla", "resolution": "Resolución",
}

_IMAGE = re.compile(r"!\[[^\]\n]*\]\([^\n)]*\)")
_LINK = re.compile(r"\[([^\]\n]*)\]\([^\n)]*\)")
_HIDDEN = re.compile(r"<!--.*?-->|<sup>\s*\d+\s*</sup>|</?[A-Za-z][^>\n]*>", re.S | re.I)


def visible(text: str) -> str:
    """Discard embedded pictures, destinations, markup and footnote callouts."""
    text = _LINK.sub(r"\1", _IMAGE.sub(" ", text))
    return _HIDDEN.sub(" ", text)


@dataclass
class Comparison:
    differences: list[Difference]
    observations: int
    tables: int
    cells: int


def compare_page(primary: str, reference: str) -> Comparison:
    """Compare Markdown or plain text. Missing table structure is a coverage gap."""
    first, second = visible(primary), visible(reference)
    a, count_a = split_tables(first)
    b, count_b = split_tables(second)
    table_issues, cells = [], 0
    if count_a or count_b:
        table_issues, cells = compare_tables_with_count(first, second)
    if bool(count_a) != bool(count_b):
        # The PDF text layer or plain OCR can contain the same values without
        # row/column information. Check typed values once, never infer a cell.
        a, b = first.replace("|", " "), second.replace("|", " ")
    changes, observations = compare_text_with_count(a, b)
    return Comparison(changes + table_issues, observations, count_a, cells)


def compare_readings(primary: str, reference: str) -> list[Difference]:
    return compare_page(primary, reference).differences


def keep_first(page, original: str, alternative: str, *, additions=True) -> bool:
    """Protect existing critical facts during recovery. Keep raw values out of logs."""
    if not visible(original).strip():
        return False
    if not visible(alternative).strip():
        page.issues.append("empty_retry")
        page.warnings.append("La segunda lectura no aportó texto. Se conservó la primera lectura.")
        return True
    kinds = dict.fromkeys(
        d.kind for d in compare_readings(original, alternative)
        if d.primary or (not additions and d.kind != "table")
    )
    if not kinds:
        return False
    if list(kinds) == ["table"]:
        page.issues.append("unmatched_table")
        page.warnings.append("No se pudieron cotejar las tablas. Se conservó la primera lectura.")
        return True
    labels = ", ".join(LABELS[k].lower() for k in kinds if k != "table")
    page.issues.append("critical")
    page.warnings.append(
        f"Las lecturas difieren en datos críticos ({labels}). "
        "Se conservó la primera lectura. Comprueba la página en el PDF."
    )
    return True
