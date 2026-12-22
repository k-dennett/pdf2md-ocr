"""Compara el arranque y la conversión de una a cinco páginas digitales en macOS."""

import argparse
import json
import os
import platform
import re
import subprocess
import sys
from pathlib import Path
from time import perf_counter

import pypdfium2 as pdfium

from pdf2md_ocr.audit import _sections

if __package__:
    from .evaluate import fixtures
    from .metrics import text_score
else:
    from evaluate import fixtures
    from metrics import text_score


def measure(command, pdf, folder):
    env = {**os.environ, "HF_HUB_OFFLINE": "1", "PYTHONUNBUFFERED": "1"}
    args = ["/usr/bin/time", "-l", command, "--input", pdf, "--page-markers", "--include-margins",
            "--output", folder, "--quality-report", "--model", "granite-docling"]
    start = perf_counter()
    ready = None
    log = folder.with_suffix(".log")
    with log.open("w", encoding="utf-8") as stream, subprocess.Popen(
        args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env,
    ) as process:
        for line in process.stdout:
            if ready is None and "PDF encontrados:" in line:
                ready = perf_counter() - start
            stream.write(line)
        status = process.wait()
    elapsed = perf_counter() - start
    peak = re.search(r"(\d+)\s+peak memory footprint", log.read_text(encoding="utf-8"))
    if status or not peak or not ready:
        raise ValueError(f"No se completó la medición. Consulta {log}.")
    return {"startup_seconds": round(ready, 3), "seconds": round(elapsed, 3), "peak_bytes": int(peak[1])}


def compare(args):
    if platform.system() != "Darwin":
        raise ValueError("La medición del máximo de memoria requiere macOS.")
    folder = args.output
    folder.mkdir(parents=True, exist_ok=False)
    executables = {"before": args.before, "after": args.after}
    versions = {k: subprocess.check_output([v, "--version"], text=True).strip() for k, v in executables.items()}
    samples = list(fixtures("desarrollo"))[:5]
    measurements = []
    for n in range(1, 6):
        path = folder / f"digital-{n}.pdf"
        with pdfium.PdfDocument.new() as doc:
            for _, pdf, _, _ in samples[:n]:
                with pdfium.PdfDocument(pdf) as source:
                    doc.import_pages(source, pages=[0])
            doc.save(path)
        row = {"pages": n}
        outputs = {}
        keys = list(executables)
        for key in (keys if n % 2 else reversed(keys)):
            root = folder / f"{key}-{n}"
            row[key] = measure(executables[key], path, root)
            outputs[key] = []
            for fmt in ("text", "with-images"):
                md = root / fmt / path.with_suffix(".md").name
                outputs[key].append(md.read_bytes())
                sections = _sections(md, n)
                if len(sections) != n:
                    raise ValueError(f"Faltan páginas en {md}.")
                for i, text in sections.items():
                    gold = samples[i-1][3][1]
                    score = text_score(gold, text)
                    if score["body_errors"] or score["margin_errors"]:
                        raise ValueError(f"Se alteró el texto en {md}, página {i}.")
        row["identical"] = outputs["before"] == outputs["after"]
        measurements.append(row)
        print(json.dumps(row), flush=True)
    report = {"versions": versions, "measurements": measurements,
              "system": [platform.system(), platform.mac_ver()[0], platform.machine()]}
    (folder / "results.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return int(not all(m["identical"] for m in measurements))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", required=True, help="Ejecutable de la versión anterior.")
    parser.add_argument("--after", default="pdf2md-ocr", help="Ejecutable de la versión actual.")
    parser.add_argument("--output", type=Path, required=True, help="Carpeta nueva.")
    try:
        return compare(parser.parse_args())
    except (OSError, ValueError, subprocess.CalledProcessError, pdfium.PdfiumError) as exc:
        print(f"Comparación incompleta. {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
