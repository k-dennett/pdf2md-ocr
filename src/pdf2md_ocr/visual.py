"""Build an offline HTML review and optionally replay explicit decisions."""

import json
from collections import Counter
from dataclasses import asdict
from importlib.resources import files

import pypdfium2 as pdfium

from .audit import _SOURCES, _link
from .confidence import SEVERITY, Notice, confidence, notices
from .decisions import anchor, corrected_markdown, identity, load_decisions, read_markdown, resolve
from .preview import render_page
from .reports import _write


def _page(doc, pdf_name, audit, block, folder):
    alerts = notices(audit)
    trust, reason = confidence(audit, alerts)
    if not alerts:
        alerts = [Notice("manual", 0, "Revisión manual", "Puedes revisar esta página aunque no tenga avisos.")]
    items = [asdict(item) for item in alerts]
    stamp, size = render_page(doc, audit.number, items, folder / "pages")
    page_id = identity(pdf_name, audit.number)
    seen = Counter()
    for item in items:
        signature = (item["code"], item["context"], item["primary"], item["reference"])
        anchor(page_id, stamp, block["text"], audit.source, audit.reference, item, seen[signature])
        seen[signature] += 1
    return {
        **block, "id": page_id, "number": audit.number, "size": size, "image": f"pages/{stamp}.jpg",
        "source": _SOURCES[audit.source], "missing": audit.source == "missing",
        "reference": audit.reference, "items": items, "confidence": trust, "reason": reason,
        "observations": audit.observations, "cells": audit.cells, "tables": audit.tables,
    }


class VisualReview:
    def __init__(self, args, folder):
        self.path = folder / "index.html"
        self.output = args.output / "reviewed"
        self.input = args.apply_review
        self.records = load_decisions(self.input) if self.input else {}
        self.documents = []
        self.applied = {}
        self.outdated = []

    def add(self, pdf, markdown, relative, pages, destination):
        bom, newline, blocks = read_markdown(markdown)
        document = {
            "name": relative.as_posix(), "pdf": _link(pdf, self.path), "filename": destination.name,
            "bom": bom, "newline": newline, "pages": [],
        }
        applied = {}
        outdated = []
        with pdfium.PdfDocument(pdf) as doc:
            for audit in pages:
                if audit.source == "missing":
                    block = {"header": "", "images": [], "text": ""}
                else:
                    if audit.number not in blocks:
                        raise ValueError(f"No se encontró la marca de la página {audit.number} en {markdown}.")
                    block = blocks[audit.number]
                page = _page(doc, document["name"], audit, block, self.path.parent)
                document["pages"].append(page)
                if self.records:
                    _, active = resolve(page, self.records)
                    applied.update(active)
                    outdated.extend(key for key in self.records
                                    if key.startswith(page["id"] + ".") and key not in active)
        if self.input and (applied or outdated) and not any(p["missing"] for p in document["pages"]):
            copy = self.output / destination
            _write(copy, corrected_markdown(document, applied))
            document["copy"] = _link(copy, self.path)
            print(f"  Copia revisada en {copy}")
        self.applied.update(applied)
        self.outdated.extend(outdated)
        self.documents.append(document)
        return document

    def write(self, failures):
        model = {
            "version": 1, "docs": self.documents, "severity": SEVERITY,
            "decisions": self.applied, "stale": self.outdated, "failures": len(failures),
            "seed": identity(self.records) if self.records else "",
        }
        # Untrusted PDF text, filenames and edits must never end the JSON script.
        data = json.dumps(model, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
        web = files("pdf2md_ocr").joinpath("web")
        template = web.joinpath("review.html").read_text(encoding="utf-8")
        html = (template.replace("/* STYLE */", web.joinpath("review.css").read_text(encoding="utf-8"))
                .replace("/* SCRIPT */", web.joinpath("review.js").read_text(encoding="utf-8"))
                .replace("<!-- DATA -->", data))
        _write(self.path, html)
        print(f"Revisión visual en {self.path}")
        if self.input:
            unknown = len(self.records) - len(self.applied) - len(self.outdated)
            print(f"Decisiones vigentes: {len(self.applied)} · Por revisar: {len(self.outdated)} "
                  f"· Fuera de la selección: {unknown}")
            if not self.applied and not self.outdated:
                print("Ninguna decisión corresponde a estas páginas. No se generaron copias revisadas.")
