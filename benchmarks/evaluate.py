"""Evalúa un conversor o una carpeta de Markdown con la muestra en español."""

import argparse
import json
import os
import platform
import re
import subprocess
import sys
from collections import Counter, defaultdict
from dataclasses import asdict
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from time import perf_counter

import pypdfium2 as pdfium

from pdf2md_ocr.audit import _sections, audit_document
from pdf2md_ocr.confidence import notices

if __package__:
    from .metrics import score_page, table_cells
else:
    from metrics import score_page, table_cells


ROOT = Path(__file__).resolve().parent / "es"
KINDS = ["digital", "scan", "form", "table", "notes"]
SPLITS = {"desarrollo": 8, "final": 2, "confirmacion": 2}
METRICS_VERSION = 1


def fixtures(split):
    cases = json.loads((ROOT / "cases.json").read_text(encoding="utf-8"))
    selected = [case for case in cases if case["split"] == split]
    if len(selected) != SPLITS[split] or len({c["name"] for c in selected}) != len(selected):
        raise ValueError(f"Selección incompleta o repetida en {split}.")
    for case in selected:
        name = case["name"]
        pdf = ROOT / split / "pdf" / f"{name}.pdf"
        ref = ROOT / split / "reference" / f"{name}.md"
        for key, path in (("pdf", pdf), ("reference", ref)):
            if sha256(path.read_bytes()).hexdigest() != case[key]:
                raise ValueError(f"Cambió el archivo de evaluación {path}.")
        with pdfium.PdfDocument(pdf) as doc:
            if len(doc) != 5 or [p["kind"] for p in case["pages"]] != KINDS:
                raise ValueError(f"Faltan páginas o cambió el orden en {name}.")
        gold = _sections(ref, 5)
        cells = table_cells(gold.get(4, ""))
        if (list(gold) != [1, 2, 3, 4, 5] or len(cells) != 6
                or any(len(c) != 1 or not c[0].isdecimal() for c in cells.values())):
            raise ValueError(f"Referencia incompleta en {name}.")
        for n, page in enumerate(case["pages"], 1):
            if any(value not in gold[n] for value in page["values"].values()):
                raise ValueError(f"Revisa los valores de {name}, página {n}.")
        yield case, pdf, ref, gold


def convert(args, pdf):
    root = args.output / "converted"
    root.mkdir(exist_ok=True)
    if args.engine == "docling":
        target = root / pdf.with_suffix(".md").name
        cmd = [args.command or sys.executable, ROOT.parent / "docling_reference.py", pdf, target]
    elif args.engine in {"maehr", "maehr-best"}:
        target = root / pdf.with_suffix(".md").name
        quality = "best" if args.engine == "maehr-best" else "fast"
        cmd = [args.command or "pdf2md", pdf, "--quality", quality, "--preserve-pages",
               "--report", "--output", target]
    else:
        target = root / "text" / pdf.with_suffix(".md").name
        cmd = [args.command or "pdf2md-ocr", "--input", pdf, "--format", "text", "--page-markers",
               "--include-margins", "--quality-report", "--model", "granite-docling", "--output", root]
    log = args.output / f"{pdf.stem}.log"
    timed = sys.platform == "darwin"
    with log.open("w", encoding="utf-8") as stream:
        start = perf_counter()
        result = subprocess.run(
            [*(["/usr/bin/time", "-l"] if timed else []), *cmd],
            env={**os.environ, "HF_HUB_OFFLINE": "1"}, stdout=stream, stderr=subprocess.STDOUT,
        )
        elapsed = perf_counter() - start
    if result.returncode or not target.is_file():
        raise ValueError(f"Falló la conversión de {pdf.name}. Consulta {log}.")
    peak = re.search(r"(\d+)\s+peak memory footprint", log.read_text(encoding="utf-8", errors="replace"))
    return target, {"seconds": round(elapsed, 3), "peak_bytes": int(peak[1]) if peak else None}


def check_pdf_table(pdf, target, reference, actual):
    """Never send gold data to the PDF-only auditor. Score its alerts afterwards."""
    page, = audit_document(pdf, target, ranges=((4, 4),))
    changes = [change for change in page.changes if change.kind == "cell"]
    score, _ = score_page(reference, actual, {}, changes, table=True)
    return {**{k: score[k] for k in ("cells", "cell_errors", "matched", "missed", "other_alerts")},
            "checked": page.cells}


def summary(report):
    """A baseline without source text, file paths or the content of individual alerts."""
    result = {k: v for k, v in report.items() if k != "documents"}
    result["documents"] = [
        {"name": d["name"], "conversion": d["conversion"], "audit_seconds": d["audit_seconds"],
         "pdf_table": d["pdf_table"]} for d in report["documents"]
    ]
    return result


def evaluate(args):
    cases = list(fixtures(args.split))
    corpus = sha256(json.dumps([c[0] for c in cases], sort_keys=True).encode()).hexdigest()
    previous = None
    if args.baseline:
        previous = json.loads(args.baseline.read_text(encoding="utf-8"))
        if (not isinstance(previous, dict) or previous.get("corpus") != corpus
                or previous.get("metrics_version") != METRICS_VERSION or previous.get("split") != args.split
                or not isinstance(previous.get("total"), dict)):
            raise ValueError("La comparación requiere la misma muestra, selección y versión de métricas.")
    if args.output.exists():
        raise ValueError("Elige una carpeta nueva para evitar resultados anteriores.")
    args.output.mkdir(parents=True)
    records = []
    groups = defaultdict(Counter)
    totals = Counter()
    direct = Counter()
    for case, pdf, ref, gold in cases:
        name = case["name"]
        conversion = None
        if args.markdown:
            target = args.markdown / f"{name}.md"
        else:
            target, conversion = convert(args, pdf)
        if target.samefile(ref):
            raise ValueError("Elige resultados de conversión distintos de la referencia.")
        actual = _sections(target, 5)
        start = perf_counter()
        audit = audit_document(pdf, target, ref, check_paragraphs=True)
        elapsed = perf_counter() - start
        rows = []
        for page in audit:
            n = page.number
            data = case["pages"][n-1]
            kind = data["kind"]
            score, errors = score_page(gold[n], actual.get(n, ""), data["values"], page.changes, table=kind == "table")
            score["missing_pages"] = int(n not in actual)
            score["gaps"] = len(page.gaps)
            # Advisory messages from the converter do not count as hits on
            # specific values. Third-party Markdown has no internal review data.
            advisory = [a for a in notices(page) if a.code == "crop" or a.code.startswith("conversion-")]
            score["conversion_notices"] = len(advisory)
            groups[kind].update(score)
            totals.update(score)
            rows.append({"page": n, "kind": kind, "metrics": score, "errors": errors,
                         "changes": [asdict(d) for d in page.changes], "gaps": page.gaps,
                         "conversion_notices": [a.code for a in advisory]})
        check = check_pdf_table(pdf, target, gold[4], actual.get(4, ""))
        direct.update(check)
        records.append({"name": name, "conversion": conversion, "audit_seconds": round(elapsed, 4),
                        "pdf_table": check, "pages": rows})
        print(f"{name} · {len(actual)} de 5 páginas disponibles", flush=True)
    report = {
        "metrics_version": METRICS_VERSION, "split": args.split, "label": args.label,
        "corpus": corpus,
        "engine": "existing" if args.markdown else args.engine,
        "system": [platform.system(), platform.mac_ver()[0] or platform.release(), platform.machine()],
        "python": platform.python_version(), "auditor": version("pdf2md-ocr"),
        "total": totals, "by_kind": dict(groups), "pdf_table": direct, "documents": records,
        "audit_seconds": round(sum(d["audit_seconds"] for d in records), 4),
    }
    if not args.markdown:
        report["conversion_seconds"] = round(sum(d["conversion"]["seconds"] for d in records), 3)
        peaks = [d["conversion"]["peak_bytes"] for d in records]
        report["peak_bytes"] = max(peaks) if all(peaks) else None
    if previous is not None:
        if any(type(previous["total"].get(k)) is not int for k in totals):
            raise ValueError("La evaluación de referencia no contiene todos los recuentos.")
        report["baseline"] = previous.get("label")
        report["delta"] = {k: v - previous["total"][k] for k, v in totals.items()}
    path = args.output / "results.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    short = args.output / "summary.json"
    short.write_text(json.dumps(summary(report), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Resultados en {path}")
    print(json.dumps(totals, ensure_ascii=False))
    if "delta" in report:
        print("Diferencia con la ejecución anterior", json.dumps(report["delta"]))
    return int(bool(totals["missing_pages"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=SPLITS, default="desarrollo")
    parser.add_argument("--output", type=Path, required=True, help="Carpeta nueva para resultados y registros.")
    parser.add_argument("--label", required=True, help="Conversor y versión utilizados.")
    parser.add_argument("--baseline", type=Path, help="results.json para comparar recuentos.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--markdown", type=Path, help="Puntúa una carpeta ya convertida sin ejecutar motores.")
    group.add_argument("--engine", choices=("pdf2md-ocr", "maehr", "maehr-best", "docling"), default="pdf2md-ocr")
    parser.add_argument("--command", help="Ruta del conversor o del intérprete Python si eliges docling.")
    args = parser.parse_args()
    if args.command and args.markdown:
        parser.error("--command no se aplica a una conversión existente.")
    try:
        return evaluate(args)
    except (ValueError, OSError, pdfium.PdfiumError) as exc:
        print(f"Evaluación incompleta. {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
