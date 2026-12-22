"""Audit existing Markdown against physical PDF pages and optional transcripts."""

import html
import os
import re
import sys
from collections import Counter
from contextlib import closing
from dataclasses import dataclass, field
from hashlib import file_digest
from pathlib import Path
from urllib.parse import quote

import pypdfium2 as pdfium

from .confidence import AUDIT_LABELS, SEVERITY, confidence, notices
from .continuations import LABELS as TABLE_LINKS, boundary, continuation
from .critical import compare_page, visible
from .critical_tables import split_tables
from .critical_types import Difference
from .decisions import MARKER, SPLIT_MARKER
from .jobs import OUTPUT_DIRS, digest_path, selection_suffix
from .reports import PageReview, _write, load_review
from .routing import _page_engine, _selected_pages


_SOURCES = {
    "pdf": "Texto del PDF", "reference": "Otra lectura", "blank": "En blanco",
    "background": "Fondo decorativo", "missing": "Falta la página en el Markdown",
    "unavailable": "Sin referencia legible",
}


@dataclass
class AuditPage:
    number: int
    source: str
    tables: int
    crop: bool
    observations: int = 0
    cells: int = 0
    changes: list[Difference] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)
    warnings: list[tuple[str, str]] = field(default_factory=list)
    reference: str = field(default="", repr=False)
    continuation: str | None = None


def _sections(path: Path, count: int) -> dict[int, str]:
    """Never infer page numbers from position, even for a sparse selection."""
    parts = {}
    number = 0
    body = []
    with path.open(encoding="utf-8-sig") as source:
        for line in source:
            if SPLIT_MARKER.match(line):
                raise ValueError("El Markdown divide páginas en mitades. Usa la conversión con --split none.")
            marker = MARKER.fullmatch(line)
            if not marker:
                body.append(visible(line) if "![" in line else line)
                continue
            if number:
                parts[number] = "".join(body)
            elif "".join(body).strip():
                raise ValueError(f"Hay contenido antes de la primera marca de página en {path}.")
            n = int(marker[1])
            if not number < n <= count:
                raise ValueError(f"Página repetida, fuera de orden o fuera del PDF en {path}.")
            number, body = n, []
    if not number and count > 1:
        raise ValueError(f"Faltan marcas de página en {path}. Convierte con --page-markers.")
    parts[number or 1] = "".join(body)
    return parts


def _metadata(path: Path, pdf: Path) -> tuple[tuple[Path, bytes] | None, dict[int, PageReview]]:
    """Only use conversion metadata when it belongs to this PDF and format."""
    for parent in path.absolute().parents:
        if parent.name not in OUTPUT_DIRS.values():
            continue
        root = parent.parent
        digest = digest_path(root, path.absolute())
        if not digest.is_file():
            continue
        with pdf.open("rb") as source:
            expected = file_digest(source, "sha256").hexdigest()
        key = digest.read_bytes().strip()
        if key.splitlines()[:1] != [expected.encode("ascii")]:
            raise ValueError(f"La conversión de {path} no corresponde al PDF actual o quedó incompleta.")
        review = load_review(root, path.absolute())
        if review:
            return (root.resolve(), key), {p.number: p for p in review.pages}
        return (root.resolve(), key), {}
    return None, {}


def _pdf_reading(pdf, number):
    with closing(pdf[number - 1]) as page:
        method = _page_engine(page)
        if method in {"blank", "background"}:
            return method, ""
        if method == "vision":
            return "unavailable", ""
        with closing(page.get_textpage()) as text:
            return "pdf", text.get_text_bounded(errors="replace")


def audit_document(pdf, markdown, reference=None, ranges=None, *, check_paragraphs=False) -> list[AuditPage]:
    if reference and reference.samefile(markdown):
        raise ValueError("La referencia debe ser una lectura distinta del Markdown que se revisa.")
    key, metadata = _metadata(markdown, pdf)
    if reference:
        other_key, _ = _metadata(reference, pdf)
        if key and key == other_key:
            raise ValueError("Ambos archivos proceden de la misma lectura. Usa una referencia independiente.")
    results = []
    with pdfium.PdfDocument(pdf) as doc:
        primary = _sections(markdown, len(doc))
        refs = _sections(reference, len(doc)) if reference else {}
        for n in _selected_pages(ranges, len(doc)):
            if n not in primary:
                results.append(AuditPage(n, "missing", 0, False))
                continue
            if n in refs and visible(refs[n]).strip():
                source, text = "reference", refs[n]
            else:
                source, text = _pdf_reading(doc, n)
            current = AuditPage(n, source, 0, False, reference=text)
            if review := metadata.get(n):
                current.crop = "backup" in review.issues or any(
                    "recorte" in w for w in review.adjustments + review.warnings if "borde" not in w
                )
                current.warnings = [
                    (review.issues[i] if i < len(review.issues) else "other", message)
                    for i, message in enumerate(review.warnings)
                ]
            results.append(current)
            if source in {"pdf", "reference"}:
                comp = compare_page(primary[n], text)
                if source == "pdf" and comp.tables:
                    from .columns import compare_columns

                    with closing(doc[n-1]) as page:
                        compare_columns(page, primary[n], comp)
                current.tables, current.cells = comp.tables, comp.cells
                current.observations = comp.observations
                for item in comp.differences:
                    if item.kind == "table":
                        current.gaps.append(item.context)
                    else:
                        current.changes.append(item)
                if not visible(primary[n]).strip():
                    if source == "pdf" and text.strip() == str(n):
                        current.gaps.append("Solo se detectó el número de página en el original")
                    else:
                        current.gaps.append("Markdown sin texto legible")
            else:
                body = visible(primary[n])
                current.tables = split_tables(body)[1]
                if body.strip() and source in {"blank", "background"}:
                    current.gaps.append("Hay texto en el Markdown de una página sin texto en el PDF")
                if current.tables:
                    current.gaps.append("Sin referencia para contrastar las celdas")
    previous = None
    last = None
    for p in results:
        current = boundary(primary[p.number]) if p.tables else None
        if last == p.number - 1:
            p.continuation = continuation(previous, current)
            if p.continuation in {"changed_columns", "split_row"}:
                p.gaps.append(f"Tabla entre páginas {last} y {p.number} · {TABLE_LINKS[p.continuation]}")
        last, previous = p.number, current
    if check_paragraphs:
        from .passages import passage_gaps

        pages = {p.number: p for p in results if p.source != "missing"}
        readings = {n: primary[n] for n in pages}
        references = {n: p.reference for n, p in pages.items() if p.reference}
        for n, issue in passage_gaps(readings, references):
            pages[n].changes.append(issue)
    return results


def _counts(pages):
    counts = Counter(p.source for p in pages)
    counts["pages"] = len(pages)
    counts["changes"] = sum(len(p.changes) for p in pages)
    counts["flagged"] = sum(bool(p.changes) for p in pages)
    counts["observations"] = sum(p.observations for p in pages)
    counts["checked"] = sum(bool(p.observations or p.cells) for p in pages)
    counts["cells"] = sum(p.cells for p in pages)
    counts["tables"] = sum(p.tables for p in pages)
    counts["unverified"] = sum(p.tables for p in pages if not p.cells)
    counts["crops"] = sum(p.crop for p in pages)
    counts["one"] = sum(not (d.primary and d.reference) for p in pages for d in p.changes)
    return counts


def _summary(c):
    pages = "1 página" if c["pages"] == 1 else f"{c['pages']} páginas"
    alerts = "1 aviso" if c["changes"] == 1 else f"{c['changes']} avisos"
    flagged = "1 página" if c["flagged"] == 1 else f"{c['flagged']} páginas"
    return (
        f"{pages} · {c['pdf']} con texto del PDF · {c['reference']} con otra lectura · "
        f"{c['unavailable']} sin referencia legible · {c['blank'] + c['background']} en blanco o decorativas · "
        f"{c['missing']} sin página en el Markdown\n\n"
        f"**{alerts} en {flagged}** · {c['changes'] - c['one']} con valores distintos "
        f"y {c['one']} con contenido en una sola lectura.\n\n"
        f"Páginas con datos reconocidos para comparar · {c['checked']}  \n"
        f"Datos de texto revisados · {c['observations']}  \nCeldas contrastadas · {c['cells']}  \n"
        f"Tablas editables · {c['tables']}  \nTablas en páginas sin celdas contrastadas · {c['unverified']}  \n"
        f"Páginas con recortes de referencia · {c['crops']}"
    )


def _escape(text):
    value = html.escape(" ".join(text.split()))
    return re.sub(r"([\\|\[\]*_`])", r"\\\1", value)


def _link(path, report):
    return quote(os.path.relpath(path, report.parent), safe="/")


def _report(pdf, markdown, reference, report, pages, counts):
    links = f"[PDF original]({_link(pdf, report)}) · [Markdown revisado]({_link(markdown, report)})"
    if reference:
        links += f" · [Otra lectura]({_link(reference, report)})"
    lines = [
        f"# Datos críticos · {_escape(pdf.name)}", "", links, "", _summary(counts), "",
        "Comprueba los avisos en el PDF antes de corregir. Un guion indica que solo se reconoció "
        "el dato en una lectura. Los datos que aparecen juntos pueden estar en lugares distintos de la página.",
    ]
    if counts["changes"]:
        lines.extend([
            "", "## Datos por comprobar", "",
            "| Página | Tipo | Markdown | Referencia | Fuente | Ubicación |",
            "|---:|---|---|---|---|---|",
        ])
        for p in pages:
            for d in p.changes:
                lines.append(
                    f"| [{p.number}]({_link(pdf, report)}#page={p.number}) | {AUDIT_LABELS[d.kind]} "
                    f"| {_escape(d.primary) or '—'} | {_escape(d.reference) or '—'} "
                    f"| {_SOURCES[p.source]} | {_escape(d.context)} |"
                )
    if any(p.continuation for p in pages):
        lines.extend([
            "", "## Posibles continuaciones de tabla", "",
            "Comprueba la última tabla de la primera página y la primera de la siguiente. "
            "Las filas se conservan en sus páginas originales.", "",
        ])
        for p in pages:
            if p.continuation:
                a, b = p.number - 1, p.number
                link = _link(pdf, report)
                lines.append(f"- [Página {a}]({link}#page={a}) y [página {b}]({link}#page={b}) "
                             f"· {TABLE_LINKS[p.continuation]}")
    lines.extend([
        "", "## Cobertura por página", "",
        "El texto del PDF permite revisar la exportación y puede compartir errores con el Markdown. "
        "Un cero en datos o celdas indica que no se contrastó ningún elemento de ese tipo. "
        "Revisa los recortes a mano.", "",
        "La confianza se refiere a los datos contrastados. La gravedad incluye las señales "
        "de la conversión original cuando están disponibles. Los recuentos de avisos de datos "
        "críticos se mantienen separados de las limitaciones de cobertura.", "",
        "| Página | Fuente | Datos | Celdas | Tablas editables | Avisos | Confianza | Gravedad | Motivo y revisión manual |",
        "|---:|---|---:|---:|---:|---:|---|---|---|",
    ])
    for p in pages:
        alerts = notices(p)
        trust, reason = confidence(p, alerts)
        level = SEVERITY[alerts[0].severity if alerts else 0]
        notes = [reason] + [a.reason for a in alerts if a.code not in AUDIT_LABELS]
        lines.append(
            f"| {p.number} | {_SOURCES[p.source]} | {p.observations} | {p.cells} | {p.tables} "
            f"| {len(p.changes)} | {trust} | {level} | {_escape(' '.join(notes))} |"
        )
    return "\n".join(lines) + "\n"


def _file(path, relative, ranges):
    if path is None or path.is_file():
        return path
    selected = path / relative.with_suffix(selection_suffix(ranges))
    if ranges and selected.exists():
        return selected
    return path / relative.with_suffix(".md")


def run_audit(pdfs, input_dir, args):
    from .collection import Collection

    if not pdfs:
        print("No hay PDF para revisar en la carpeta seleccionada.", file=sys.stderr)
        return 1
    folder = args.output / "reports" / "critical"
    collection = Collection(folder, args.export_json)
    index = folder / "RESUMEN.md"
    jobs = []
    inputs = set()
    for pdf in pdfs:
        relative = pdf.relative_to(input_dir)
        markdown = _file(args.audit, relative, args.pages)
        reference = _file(args.reference, relative, args.pages)
        if reference and not reference.exists():
            reference = None
        target = folder / relative.with_suffix(selection_suffix(args.pages)).with_suffix(".critical.md")
        jobs.append((pdf, markdown, reference, target))
        inputs.update(path.resolve() for path in (markdown, reference) if path)
    outputs = [index, collection.report, *(job[3] for job in jobs)]
    if args.export_json:
        outputs.append(collection.path)
    if any(path.resolve() in inputs for path in outputs):
        print("El informe sobrescribiría una lectura. Elige otro --output.", file=sys.stderr)
        return 1
    visual = None
    if args.visual_review and jobs:
        from .visual import VisualReview

        try:
            visual = VisualReview(args, folder)
            protected = inputs | {p.resolve() for p in pdfs}
            if args.apply_review:
                protected.add(args.apply_review.resolve())
            targets = [visual.path, *outputs]
            if args.apply_review:
                targets.extend(visual.output / pdf.relative_to(input_dir).with_suffix(selection_suffix(args.pages))
                               for pdf in pdfs)
            if any(p.resolve() in protected for p in targets):
                raise ValueError("La revisión sobrescribiría un archivo de entrada. Elige otro --output.")
        except (OSError, ValueError) as exc:
            print(f"No se pudo preparar la revisión visual. {exc}", file=sys.stderr)
            return 1

    totals = Counter()
    rows = []
    flagged = []
    failures = []
    for pdf, markdown, reference, target in jobs:
        try:
            pages = audit_document(pdf, markdown, reference, args.pages, check_paragraphs=args.check_paragraphs)
            counts = _counts(pages)
            if not args.dry_run:
                relative = pdf.relative_to(input_dir)
                reviewed = None
                if visual:
                    reviewed = visual.add(pdf, markdown, relative, pages, relative.with_suffix(selection_suffix(args.pages)))
                _write(target, _report(pdf, markdown, reference, target, pages, counts))
                collection.add(pdf, relative, markdown, target, pages, visual, reviewed)
            totals.update(counts)
            name = _escape(str(pdf.relative_to(input_dir)))
            for p in pages:
                if p.changes:
                    kinds = ", ".join(dict.fromkeys(AUDIT_LABELS[d.kind].lower() for d in p.changes))
                    flagged.append(
                        f"- [{name}]({_link(target, index)}) · [página {p.number} del PDF]"
                        f"({_link(pdf, index)}#page={p.number}) · {kinds}"
                    )
            rows.append(
                f"| [{name}]({_link(target, index)}) | {counts['pages']} | {counts['changes']} "
                f"| {counts['flagged']} | {counts['unavailable']} | {counts['missing']} |"
            )
            unit = "página" if counts["pages"] == 1 else "páginas"
            alert = "aviso" if counts["changes"] == 1 else "avisos"
            print(f"{pdf} · {counts['pages']} {unit} · {counts['changes']} {alert}")
        except (OSError, ValueError, pdfium.PdfiumError) as exc:
            collection.failed.append(pdf.relative_to(input_dir).as_posix())
            print(f"Error al revisar {pdf}. {exc}", file=sys.stderr)
            failures.append(f"- {_escape(str(pdf))} · {_escape(str(exc))}")

    print(f"PDF revisados: {len(rows)} de {len(pdfs)} · Avisos: {totals['changes']}")
    if not args.dry_run and jobs:
        contents = [
            "# Revisión de datos críticos", "", _summary(totals), "",
            "Abre el informe de cada documento para ver ambas lecturas y las tablas pendientes. "
            "Los avisos indican diferencias que debes comprobar en el original. Una página sin "
            "avisos puede contener errores.", "",
            *(["## Páginas con discrepancias", "", *flagged, ""] if flagged else []),
            "## Informes por documento", "",
            "| Informe | Páginas | Avisos | Páginas con avisos | Sin referencia | Sin página en Markdown |",
            "|---|---:|---:|---:|---:|---:|", *rows,
        ]
        if failures:
            contents.extend(["", "## Archivos sin revisar", "", *failures])
        try:
            if visual:
                visual.write(failures)
                contents[2:2] = ["[Abrir la revisión visual](index.html)", ""]
            collection.write(visual)
            contents[2:2] = ["[Revisión de la colección](REVISIONES.md)", ""]
            _write(index, "\n".join(contents) + "\n")
            print(f"Resumen en {index}")
        except OSError as exc:
            print(f"Error al guardar el resumen. {exc}", file=sys.stderr)
            return 1
    if failures or totals["missing"]:
        return 1
    if args.fail_on:
        threshold = {"critical": 3, "important": 2, "any": 1}[args.fail_on]
        pending = sum(
            page["review"]["priority"] >= threshold
            for doc in collection.documents for page in doc["pages"]
        )
        if pending:
            print(f"Revisión pendiente · páginas que alcanzan el umbral: {pending}. Consulta {collection.report}.")
            return 3
    return 0
