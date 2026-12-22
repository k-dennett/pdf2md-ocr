"""Collection review state shared by the Markdown summary and the JSON export."""

import json
from collections import Counter
from contextlib import nullcontext
from dataclasses import asdict

import pypdfium2 as pdfium

from .audit import _escape, _link
from .confidence import SEVERITY, confidence, notices
from .continuations import boundary, continuation
from .decisions import read_markdown, resolve
from .reports import _write


def _review(audit, visual_page, visual):
    alerts = notices(audit)
    trust, reason = confidence(audit, alerts)
    items = []
    stale = 0
    if visual_page:
        prefix = visual_page["id"] + "."
        stale = sum(k.startswith(prefix) for k in visual.outdated)
    for item in visual_page["items"] if visual_page else map(asdict, alerts):
        decision = visual.applied.get(item["id"]) if visual_page else None
        if not decision and not item["severity"]:
            continue
        entry = {k: item[k] for k in ("code", "severity", "title", "reason", "primary", "reference", "context")}
        entry["status"] = decision["action"] if decision else "pending"
        if decision and decision["action"] == "correct":
            entry.update(old=decision["old"], value=decision["value"])
        items.append(entry)
    priority = max([2 if stale else 0] + [x["severity"] for x in items if x["status"] == "pending"])
    return {
        "confidence": trust, "reason": reason, "source": audit.source,
        "observations": audit.observations, "cells_checked": audit.cells,
        "status": "pending" if priority else "reviewed" if items else "clear",
        "priority": priority, "stale": stale, "items": items,
    }


def _summary(pages):
    counts = Counter(dict.fromkeys((
        "pages", "pending", "reviewed", "clear", "critical", "important", "minor",
        "confirmed", "corrected", "stale", "pending_items",
    ), 0))
    trust = Counter()
    elements = {kind: {"total": 0, "located": 0} for kind in ("paragraph", "table", "cell", "figure")}

    def count(kind, element):
        elements[kind]["total"] += 1
        elements[kind]["located"] += int(element["bbox"] is not None)

    for page in pages:
        review = page["review"]
        counts["pages"] += 1
        counts[review["status"]] += 1
        if review["priority"]:
            counts[("", "minor", "important", "critical")[review["priority"]]] += 1
        trust[review["confidence"]] += 1
        counts["stale"] += review["stale"]
        for item in review["items"]:
            counts[{"confirm": "confirmed", "correct": "corrected", "pending": "pending_items"}[item["status"]]] += 1
        for element in page.get("elements", []):
            count(element["type"], element)
            for cell in element.get("cells", []):
                count("cell", cell)
    return {**counts, "confidence": trust, "elements": elements}


class Collection:
    def __init__(self, folder, export):
        self.path = folder / "collection.json"
        self.report = folder / "REVISIONES.md"
        self.export = export
        self.documents = []
        self.failed = []

    def add(self, pdf, relative, markdown, target, pages, visual, reviewed):
        source = _link(pdf, self.path)
        document = {
            "pdf": relative.as_posix(), "href": source, "markdown": _link(markdown, self.path),
            "report": _link(target, self.path), "reviewed": None, "pages": [],
        }
        if visual:
            document["reviewed"] = reviewed.get("copy")
        elif self.export:
            blocks = read_markdown(markdown)[2]
        with pdfium.PdfDocument(pdf) if self.export else nullcontext() as doc:
            previous_table = None
            for i, audit in enumerate(pages):
                number = audit.number
                view = reviewed["pages"][i] if visual else None
                page = {"number": number, "href": f"{source}#page={number}",
                        "review": _review(audit, view, visual)}
                if self.export:
                    from .provenance import trace_page

                    page["elements"] = []
                    if audit.source != "missing":
                        block = view or blocks[number]
                        text = resolve(view, visual.applied)[0] if view else block["text"]
                        page["elements"] = trace_page(doc, number, text, block["images"])
                        for j, element in enumerate(page["elements"], 1):
                            element["id"] = f"{document['pdf']}#p{number}-{j}"
                        # Re-evaluate the boundary on the actual exported text.
                        # A reviewer can add a heading, fix columns or remove a table.
                        tables = [e for e in page["elements"] if e["type"] == "table"]
                        if tables:
                            current = boundary(text)
                            if previous_table and previous_table[0] == number - 1:
                                _, before, table_id = previous_table
                                if kind := continuation(before, current):
                                    tables[0]["possible_continuation"] = {"previous_id": table_id, "kind": kind}
                            previous_table = number, current, tables[-1]["id"]
                document["pages"].append(page)
        document["summary"] = _summary(document["pages"])
        self.documents.append(document)

    def write(self, visual):
        summary = _summary(p for doc in self.documents for p in doc["pages"])
        summary.update(documents=len(self.documents), failed=len(self.failed))
        if self.export:
            data = {"schema_version": 1, "summary": summary, "documents": self.documents, "failed": self.failed}
            _write(self.path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
            print(f"Exportación JSON en {self.path}")
        links = ["[Datos críticos](RESUMEN.md)"]
        if self.export:
            links.append("[Descargar JSON](collection.json)")
        if visual:
            links.append("[Revisión visual](index.html)")
        lines = [
            "# Revisión de la colección", "", " · ".join(links), "",
            f"**{summary['pending']} de {summary['pages']} páginas pendientes** en la selección de "
            f"{summary['documents']} PDF procesados. {summary['reviewed']} revisadas y {summary['clear']} sin avisos.",
            "",
            f"Prioridad crítica · {summary['critical']} · Importante · {summary['important']} · Leve · {summary['minor']}",
            "",
            f"Confirmaciones · {summary['confirmed']} · Correcciones · {summary['corrected']} · "
            f"Decisiones que requieren otra revisión · {summary['stale']}",
            "",
            "Cada página se cuenta una vez, por su aviso pendiente más grave. La confianza y las discrepancias "
            "corresponden a la lectura inicial. Una página sin avisos puede contener errores.",
            "",
            "Para contar cambios del navegador, exporta las decisiones y repite la revisión con "
            "`--apply-review decisiones.json`.", "",
            "## Documentos", "",
            "| Informe | Páginas | Pendientes | Críticas | Revisadas | Sin avisos | Confirmaciones | Correcciones |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
        queue = []
        for doc in self.documents:
            name, s = _escape(doc["pdf"]), doc["summary"]
            lines.append(f"| [{name}]({doc['report']}) | {s['pages']} | {s['pending']} | {s['critical']} "
                         f"| {s['reviewed']} | {s['clear']} | {s['confirmed']} | {s['corrected']} |")
            for p in doc["pages"]:
                review = p["review"]
                priority = review["priority"]
                if priority:
                    labels = list(dict.fromkeys(item["title"] for item in review["items"] if item["status"] == "pending"))
                    if review["stale"]:
                        labels.insert(0, "Cambió la evidencia")
                    queue.append((priority, f"- [{name} · pág. {p['number']}]({p['href']}) · "
                                  f"{SEVERITY[priority]} · {_escape(', '.join(labels))}"))
        lines.extend(["", "## Confianza por página", "",
                      " · ".join(f"{key} · {n}" for key, n in summary["confidence"].items())])
        if self.export:
            lines.extend(["", "## Procedencia", "", "Las celdas incluyen los encabezados. Una tabla con solo "
                          "algunas celdas localizadas conserva esas zonas por separado.", "",
                          "| Elemento | Total | Con zona | Solo página |", "|---|---:|---:|---:|"])
            for key, label in (("paragraph", "Párrafos"), ("table", "Tablas"), ("cell", "Celdas"), ("figure", "Figuras")):
                c = summary["elements"][key]
                lines.append(f"| {label} | {c['total']} | {c['located']} | {c['total']-c['located']} |")
        if self.failed:
            lines.extend(["", "## PDF sin procesar", "", *("- " + _escape(name) for name in self.failed)])
        if queue:
            lines.extend(["", "## Páginas pendientes", "",
                          *(entry for _, entry in sorted(queue, key=lambda pair: -pair[0]))])
        _write(self.report, "\n".join(lines) + "\n")
        print(f"Revisión de la colección en {self.report}")
