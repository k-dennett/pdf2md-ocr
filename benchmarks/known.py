"""Comprueba las páginas anotadas y los errores sembrados sin ejecutar el OCR."""

import sys
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from pdf2md_ocr.audit import audit_document

if __package__:
    from .evaluate import ROOT, SPLITS, fixtures
    from .metrics import score_page
else:
    from evaluate import ROOT, SPLITS, fixtures
    from metrics import score_page


# Page, kind, Markdown, reference and (where necessary) row, column or destination.
EXPECTED = (
    (1, "article", "16", "15", ""),
    (1, "folio", "0071-A", "0017-A", ""),
    (1, "deadline", "20 días hábiles", "30 días hábiles", ""),
    (1, "omitted", "", "Invitamos a las escuelas del valle a preparar una caja de libros "
     "para el recorrido de otoño.", ""),
    (1, "moved", "", "Cada caja debe llevar una ficha con los títulos y una cinta azul para "
     "reconocerla en la estación de destino.", "página 2 del Markdown"),
    (2, "resolution", "421", "412", ""),
    (2, "date", "08/03/2025", "06/03/2025", ""),
    (2, "amount", "$150.000", "$1.500.000", ""),
    (3, "percent", "57 %", "75 %", ""),
    (3, "name", "Inés Rosas", "Inés Rojas", ""),
    (4, "cell", "75", "25", "fila Costa · columna Préstamos"),
    (4, "cell", "25", "75", "fila Costa · columna Reservas"),
)


def verify():
    base = ROOT / "desarrollo"
    pages = audit_document(base / "pdf/biblioteca.pdf", ROOT / "errores/biblioteca.md",
                           base / "reference/biblioteca.md", check_paragraphs=True)
    remaining = list(EXPECTED)
    stats = Counter(hits=0, missing=0, extras=0, controls=0, false_alarms=0, fields=0, cells=0)
    for page in pages:
        for change in page.changes:
            key = (page.number, change.kind, change.primary, change.reference)
            match = next((row for row in remaining if row[:4] == key and change.context.endswith(row[4])), None)
            if match:
                remaining.remove(match)
                stats["hits"] += 1
            else:
                print("Aviso inesperado", key)
                stats["extras"] += 1
    for row in remaining:
        print("Sin aviso", row)
    stats["missing"] = len(remaining)
    # A clean transcription must retain every annotated value without a warning.
    with TemporaryDirectory() as tmp:
        for split in SPLITS:
            for case, pdf, ref, gold in fixtures(split):
                copy = Path(tmp) / ref.name
                copy.write_bytes(ref.read_bytes())
                for page in audit_document(pdf, copy, ref, check_paragraphs=True):
                    n = page.number
                    data = case["pages"][n-1]
                    score, errors = score_page(gold[n], gold[n], data["values"], page.changes,
                                               table=data["kind"] == "table")
                    if errors or score["body_errors"] or score["margin_errors"]:
                        raise ValueError(f"No se reconoce la referencia de {pdf.name}, página {n}.")
                    stats["controls"] += 1
                    stats["fields"] += score["fields"]
                    stats["cells"] += score["cells"]
                    stats["false_alarms"] += len(page.changes) + len(page.gaps)
    return stats


def main():
    s = verify()
    print(f"Errores detectados {s['hits']}/{len(EXPECTED)} · Omisiones {s['missing']} · Avisos extra {s['extras']}")
    print(f"Controles · {s['controls']} páginas · {s['fields']} datos · {s['cells']} celdas numéricas "
          f"· Falsas alarmas {s['false_alarms']}")
    return int(bool(s["missing"] or s["extras"] or s["false_alarms"]))


if __name__ == "__main__":
    sys.exit(main())
