"""Recalcula los resultados publicados a partir del Markdown, sin convertir los PDF."""

import argparse
import json
import sys
from collections import Counter
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

if __package__:
    from .evaluate import ROOT, SPLITS, evaluate
else:
    from evaluate import ROOT, SPLITS, evaluate


ENGINES = {"local": "pdf2md-ocr 1.0.0", "v07": "pdf2md-ocr 0.7.0", "maehr": "maehr fast",
           "best": "maehr best", "docling": "Docling"}


def _scores(report):
    # Only the converter has its own warnings, elapsed time and memory usage.
    def counts(group):
        return {k: v for k, v in group.items() if k != "conversion_notices"}

    return {
        "total": counts(report["total"]),
        "by_kind": {k: counts(group) for k, group in report["by_kind"].items()},
        "pdf_table": report["pdf_table"],
        "documents": [(doc["name"], doc["pdf_table"]) for doc in report["documents"]],
    }


def replay(split, engine, folder):
    baseline = folder / f"{engine}.json"
    expected = json.loads(baseline.read_text(encoding="utf-8"))
    with TemporaryDirectory() as tmp:
        args = SimpleNamespace(split=split, label=engine, output=Path(tmp) / "resultados",
                               baseline=baseline, markdown=folder / engine)
        with redirect_stdout(StringIO()):
            if evaluate(args):
                raise ValueError(f"Faltan páginas en {split}/{engine}.")
        actual = json.loads((args.output / "summary.json").read_text(encoding="utf-8"))
    recorded = _scores(expected)
    for key, value in _scores(actual).items():
        if value != recorded[key]:
            raise ValueError(f"Cambió {key} en {split}/{engine}. Usa evaluate.py --markdown para ver el detalle.")
    return actual


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=SPLITS, help="Limita la verificación a un grupo de páginas.")
    args = parser.parse_args()
    totals = {key: Counter() for key in ENGINES}
    tables = {key: Counter() for key in ENGINES}
    for split in ([args.split] if args.split else SPLITS):
        for key in ENGINES:
            try:
                report = replay(split, key, ROOT / "resultados" / split)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                print(f"No se pudo reproducir {split}/{key}. {exc}", file=sys.stderr)
                return 1
            totals[key].update(report["total"])
            tables[key].update(report["pdf_table"])
        print(f"{split} · {report['total']['pages']} páginas · {len(ENGINES)} resultados verificados")

    print("\nConversor           Errores de cuerpo y margen   Datos OK   Celdas OK   Sin aviso   Solo PDF")
    for key, label in ENGINES.items():
        s = totals[key]
        p = tables[key]
        body = f"{s['body_errors']}/{s['body_words']}"
        margin = f"{s['margin_errors']}/{s['margin_words']}"
        fields = f"{s['fields'] - s['field_errors']}/{s['fields']}"
        cells = f"{s['cells'] - s['cell_errors']}/{s['cells']}"
        direct = f"{p['matched']}/{p['cell_errors']}" if p["cell_errors"] else "—"
        print(f"{label:<19} {body:>11} {margin:>12} {fields:>12} {cells:>11} {s['missed']:>11} {direct:>10}")
    print("Sin aviso cuenta los errores de datos y celdas sin alerta específica al usar la referencia.")
    print("Solo PDF indica cuántos errores de celda localizó el auditor sin esa referencia.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
