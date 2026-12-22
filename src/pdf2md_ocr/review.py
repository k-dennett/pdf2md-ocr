"""Compare page predictions, Docling items and the actual Markdown before saving."""

import re
from dataclasses import dataclass, field
from uuid import uuid4

from pdf2md_ocr.captions import restore_caption
from pdf2md_ocr.footnotes import format_footnotes
from pdf2md_ocr.headings import insert_heading
from pdf2md_ocr.images import inspect_picture, page_coverage
from pdf2md_ocr.lists import format_lists
from pdf2md_ocr.outline import format_outline
from pdf2md_ocr.quality import assess_text, plain_prediction, readable
from pdf2md_ocr.reports import PageReview
from pdf2md_ocr.tables import form_view, has_repeated_column, numbered_form, prefer_scan, prepare_images


@dataclass
class PageContent:
    body: list[str] = field(default_factory=list)
    margins: list[str] = field(default_factory=list)
    pictures: list = field(default_factory=list)
    boxes: list = field(default_factory=list)
    tables: int = 0
    repeated_table: object | None = None
    form: object | None = None
    first_text: str = ""
    top: float = float("inf")


@dataclass
class RenderedDocument:
    original: str
    pages: list[PageReview]
    sections: dict[int, str] | None
    notice: str | None = None
    recovered: dict[int, str] = field(default_factory=dict)
    picture_boxes: dict = field(default_factory=dict)
    backups: dict[int, int] = field(default_factory=dict)
    scan_only: set[int] = field(default_factory=set)
    expanded: set[int] = field(default_factory=set)
    headings: dict[int, tuple[str, str]] = field(default_factory=dict)
    # Needed only to verify a recovery. Source text stays out of the report.
    omitted_margins: dict[int, list[str]] = field(default_factory=dict)
    joined_pages: set[int] = field(default_factory=set)

    def format_ocr(self, *, defer_structure=False) -> None:
        """Apply presentation changes after comparing the two unformatted readings."""
        if self.sections is None:
            return
        previous = ""
        last = None
        sections = {}
        for page in self.pages:
            n = page.number
            original = self.recovered.get(n, self.sections.get(n, "")).strip("\n")
            text = original if defer_structure else format_lists(original, previous=previous if last == n - 1 else "")
            previous, last = original, n
            if text != original:
                page.adjustments.append("Viñetas y niveles de lista")
            notes = format_footnotes(text)
            if notes != text:
                page.adjustments.append("Llamadas y notas al pie en superíndice")
            text = notes
            if n in self.scan_only and n not in self.recovered:
                text = _use_scan(text)
                if text != notes:
                    page.resolve("column")
                    page.warnings[page.issues.index("backup")] = (
                        "La tabla tenía filas repetidas y quedó como imagen. Revisa el formulario."
                    )
                    page.adjustments.append(
                        "Se muestra el formulario original en lugar de la tabla con filas repetidas. "
                        "La transcripción sigue disponible con --format text."
                    )
            if n in self.headings:
                updated = insert_heading(text, *self.headings[n])
                if updated != text:
                    page.adjustments.append("Título recuperado con una lectura de la zona omitida")
                text = updated
            sections[n] = text
        formatted = sections if defer_structure else format_outline(sections)
        for page in self.pages:
            n = page.number
            if formatted[n] != sections[n]:
                page.adjustments.append("Apartados reconocidos como títulos en el índice")
            if formatted[n] != self.recovered.get(n, self.sections.get(n, "")).strip("\n"):
                self.recovered[n] = formatted[n]
                page.exported, page.images, page.tables = markdown_counts(formatted[n])
            # Text recovery needs the backup flag to match forms across models.
            # Combine its warning with a failed table only after recovery.
            if n in self.backups and "table" in page.issues and "backup" in page.issues:
                page.resolve("backup")
                count = self.backups[n]
                page.warnings[page.issues.index("table")] = (
                    "Falta al menos una tabla editable. Revisa el recorte incluido."
                    if count == 1 else f"Faltan tablas editables. Revisa los {count} recortes incluidos."
                )
            elif (
                self.backups.get(n) == 1 and "backup" in page.issues
                and not page.tables and n not in self.scan_only
            ):
                page.warnings[page.issues.index("backup")] = (
                    "La posible tabla quedó como imagen. Comprueba las filas en el recorte."
                )

    def markdown(self, markers: bool) -> str:
        if self.sections is None or not (markers or self.recovered):
            return self.original
        parts = []
        for page in self.pages:
            n = page.number
            section = self.recovered.get(n, self.sections.get(n, "")).strip("\n")
            if markers:
                # Leading spaces can mark code and trailing spaces a hard line break.
                marker = f"<!-- Página {n} -->"
                section = f"{marker}\n\n{section}" if section else marker
            if section:
                parts.append(section)
        return "\n\n".join(parts)


def _use_scan(text: str) -> str:
    """Only remove an isolated pipe table immediately followed by its verified scan."""
    if "```" in text or "~~~" in text:
        return text
    blocks = text.split("\n\n")
    for i, block in enumerate(blocks[:-1]):
        if not re.fullmatch(r"!\[[^\]\n]*\]\(data:image/[^)\n]+\)", blocks[i + 1]):
            continue
        lines = block.splitlines()
        if (
            len(lines) >= 3
            and re.fullmatch(r"\|(?:[ \t:]*-+[ \t:]*\|)+[ \t]*", lines[1])
            and all(line.startswith("|") and line.rstrip().endswith("|") for line in lines)
        ):
            del blocks[i]
            return "\n\n".join(blocks)
    return text


def _page_content(doc, check_columns) -> tuple[dict[int, PageContent], bool]:
    content = {number: PageContent() for number in sorted(doc.pages)}
    unlocated = False
    for items, kind in ((doc.texts, "text"), (doc.tables, "table"), (doc.pictures, "picture")):
        for item in items:
            if not item.prov or item.prov[0].page_no not in content:
                unlocated = True
                continue  # Still exported as part of the full document.
            page = content[item.prov[0].page_no]
            if (box := getattr(item.prov[0], "bbox", None)) is not None:
                page.boxes.append(box)
                height = doc.pages[item.prov[0].page_no].size.height
                top = box.to_top_left_origin(page_height=height).t
                if top <= page.top:
                    page.first_text = item.text if kind == "text" and top < page.top else ""
                    page.top = top
            if kind == "text":
                target = page.margins if item.content_layer == "furniture" else page.body
                target.append(item.text)
            elif kind == "table":
                page.tables += 1
                if check_columns and has_repeated_column(item):
                    page.repeated_table = item
                elif check_columns and numbered_form(item):
                    page.form = item
                page.body.extend(cell.text for cell in item.data.table_cells)
            else:
                page.pictures.append(item)
    return content, unlocated


def _count(text: str) -> int:
    return len(re.findall(r"[^\W_]+", text))


def markdown_counts(markdown: str) -> tuple[int, int, int]:
    tables = len(re.findall(r"(?m)^\s*\|(?:[ \t:]*-+[ \t:]*\|)+[ \t]*$", markdown))
    return _count(readable(markdown)), markdown.count("](data:image/"), tables


def _table_count(raw: str) -> int:
    # An Unlimited block can wrap the same HTML table. Do not count it twice.
    return max(
        len(re.findall(pattern, raw, re.I))
        for pattern in (r"<table\b", r"<otsl>", r"<BLOCK>\s*(?:cross_|append_)?table\b")
    )


_PICTURE_MESSAGES = {
    "missing": "Falta la imagen de una figura detectada.",
    "black": "Una imagen está completamente negra.",
    "blank": "Una imagen está completamente en blanco.",
    "invalid": "No se pudo leer una de las imágenes.",
    "edges": "Hay trazos en bordes opuestos de una imagen. Revisa si el recorte está completo.",
}


def _review_page(number, page, source, prediction, markdown, images, token_limit, backups):
    raw = prediction.text if prediction else None
    body = "\n".join(source.body)
    margins = "\n".join(source.margins)
    has_visual = bool(source.pictures or source.tables)
    ink, uncovered = page_coverage(page, source.boxes) if page is not None else (None, False)
    issues = assess_text(
        raw=raw,
        body=body,
        markdown=markdown,
        furniture=margins,
        has_visual=has_visual,
        page_has_ink=ink,
        stop_reason=prediction.stop_reason if prediction else None,
        num_tokens=prediction.num_tokens if prediction else None,
        token_limit=token_limit,
    )
    if uncovered and not any(code == "sparse" for code, _ in issues):
        issues.append((
            "uncovered", "Hay zonas visibles fuera de los bloques reconocidos. Comprueba si falta contenido."
        ))
    exported, embedded, tables = markdown_counts(markdown)
    if source.tables > tables:
        issues.append(("table", "Una o más tablas detectadas no aparecen como tablas en el Markdown."))
    elif raw and _table_count(raw) > tables:
        issues.append(("table", "El modelo indicó al menos una tabla que Docling no pudo reconstruir."))
    if source.repeated_table is not None:
        issues.append((
            "column", "Una columna repite el mismo texto en casi todas las filas. Comprueba la tabla original."
        ))
    if images:
        for item in source.pictures:
            problem = inspect_picture(item)
            if problem:
                issues.append((problem, _PICTURE_MESSAGES[problem]))
        if embedded < len(source.pictures):
            issues.append(("image_count", "Hay menos imágenes incrustadas que figuras detectadas."))
        elif backups:
            issues.append((
                "backup",
                "Se incluyó un recorte de una posible tabla incompleta. Compáralo con el original."
                if backups == 1
                else f"Se incluyeron {backups} recortes de posibles tablas incompletas. Compáralos con el original."
            ))
    issues = dict(issues)
    review = PageReview(
        number,
        _count(plain_prediction(raw)) if raw is not None else None,
        _count(body),
        _count(margins),
        exported,
        embedded if images else 0,
        tables,
        list(issues.values()),
        issues=list(issues),
    )
    if (
        set(issues) == {"backup"} and source.form is not None
        and source.tables == tables == backups == embedded == len(source.pictures) == 1
        and len(source.form.prov) == 1
    ):
        box = source.form.prov[0].bbox.to_top_left_origin(page_height=page.size.height)
        if box.intersection_over_union(source.pictures[0].prov[0].bbox) >= 0.8:
            review.resolve("backup")
            review.adjustments.append("Formulario editable con recorte de referencia para cotejar los rótulos")
    return review


def render_linear(lines):
    """Apply the usual text checks even when no layout engine was needed."""
    sections = {n: "\n\n".join(rows) for n, rows in lines.items()}
    pages = [
        _review_page(n, None, PageContent(body=rows), None, sections[n], False, None, 0)
        for n, rows in lines.items()
    ]
    return RenderedDocument("\n\n".join(sections.values()), pages, sections)


def _check_pages(result):
    """Check the source range before publishing a conversion reported as successful."""
    numbers = sorted(result.document.pages)
    if not numbers:
        raise ValueError("Docling no devolvió ninguna página. Revisa el PDF y el rango solicitado.")
    if result.pages and sorted(p.page_no for p in result.pages) != numbers:
        raise ValueError("Las páginas procesadas no coinciden con las del documento convertido.")
    source = getattr(result, "input", None)
    if source is not None:
        start, end = source.limits.page_range
        end = min(end, source.page_count)
        if len(numbers) != end - start + 1 or numbers[0] != start or numbers[-1] != end:
            raise ValueError(f"Docling no devolvió todas las páginas solicitadas ({start}-{end}).")


def render_document(
    result, image_mode, *, images, markers, token_limit, include_margins=False, for_retry=False,
    structured=False,
):
    """Render once, retaining unlocated items that page_no filtering would drop."""
    _check_pages(result)
    doc = result.document
    predictions = {p.page_no: p.predictions.vlm_response for p in result.pages}
    backups = {}
    expanded = set()
    ocr = token_limit is not None or for_retry or structured
    if images:
        doc, backups = prepare_images(doc, predictions, check_columns=ocr, expanded=expanded)
    content, unlocated = _page_content(doc, ocr)
    merged = set()
    if ocr:
        doc, merged = form_view(doc)
    separator = f"<!-- {uuid4().hex} -->"
    # Docling humanizes model predictions such as <bar_chart> into visible text.
    # Suppress only those classifications, keeping descriptions and captions.
    options = {"image_mode": image_mode, "include_picture_classification": False}
    if structured:
        # The layout model can place a diagram's labels, or even an entire
        # scanned page's OCR text, inside a picture instead of the page body.
        options["traverse_pictures"] = True
    if include_margins:
        from docling_core.types.doc.document import ContentLayer

        options["included_content_layers"] = {ContentLayer.BODY, ContentLayer.FURNITURE}
    rendered = doc.export_to_markdown(page_break_placeholder=separator, **options)
    parts = rendered.split(separator)
    populated = [
        n
        for n, p in content.items()
        if p.body or p.pictures or p.tables or (include_margins and p.margins)
    ]
    if len(parts) == len(content):
        populated = list(content)
    ambiguous = (unlocated or len(parts) != len(populated)) and bool(rendered.strip())
    original = rendered.replace("\n\n" + separator + "\n\n", "\n\n").replace(separator, "")
    if ambiguous:
        # Some nested groups suppress page breaks. Keep the full export if
        # filtering by page would discard items lacking provenance.
        by_page = {n: doc.export_to_markdown(page_no=n, **options) for n in content}
        ambiguous = " ".join(by_page.values()).split() != original.split()
    else:
        by_page = dict(zip(populated, parts))

    pages = []
    scan_only = set()
    captions = set()
    for number, source in content.items():
        if ocr and not ambiguous and not include_margins and number in by_page:
            section = by_page[number]
            by_page[number] = restore_caption(
                section, source.margins, backups=backups.get(number, 0), first_text=source.first_text
            )
            if by_page[number] != section:
                captions.add(number)
        page = _review_page(
            number,
            doc.pages[number],
            source,
            predictions.get(number),
            by_page.get(number, ""),
            images,
            token_limit,
            backups.get(number, 0),
        )
        if number in captions:
            page.adjustments.append("Leyenda junto a la figura o tabla")
        if number in merged:
            page.adjustments.append("Rótulos de celdas combinadas sin duplicar")
        if number in expanded:
            page.adjustments.append("Recorte ampliado para conservar trazos que cruzan los bordes")
        if (
            not ambiguous and source.repeated_table is not None
            and source.tables == page.tables == 1
            and page.images == len(source.pictures) == backups.get(number) == 1
            and "backup" in page.issues
            and not {"edges", "black", "blank", "missing", "invalid"}.intersection(page.issues)
            and prefer_scan(doc.pages[number], source.repeated_table, source.pictures[0])
        ):
            scan_only.add(number)
        pages.append(page)
    if ambiguous:
        warning = "No se pudo ubicar todo el contenido por página. Se conservó el Markdown completo."
        if markers:
            warning += " Se omitieron las marcas de página."
        return RenderedDocument(original, pages, None, warning)
    if captions:
        original = "\n\n".join(s.strip("\n") for s in by_page.values() if s.strip())
    rendered = RenderedDocument(
        original, pages, by_page, scan_only=scan_only, expanded=expanded, backups=backups,
    )
    if structured and len(pages) > 1:
        # Some paragraphs are joined across sheets before Markdown export,
        # even when both sheets have other text and valid page separators.
        for item in doc.texts:
            if item.prov and len(item.prov) > 1:
                numbers = {origin.page_no for origin in item.prov}
                if len(numbers) > 1:
                    rendered.joined_pages.update(numbers)
    if for_retry:
        for n, source in content.items():
            if len(source.pictures) == 1:
                box = getattr(source.pictures[0].prov[0], "bbox", None)
                size = getattr(doc.pages[n], "size", None)
                if box and size and size.width > 0 and size.height > 0:
                    rendered.picture_boxes[n] = box.to_top_left_origin(
                        page_height=size.height
                    ).normalized(size)
        rendered.omitted_margins = {
            page.number: content[page.number].margins for page in pages
            if "excluded_header_footer" in page.issues
        }
    return rendered


def render_and_review(result, image_mode, *, markers, **options):
    doc = render_document(result, image_mode, markers=markers, **options)
    return doc.markdown(markers), doc.pages, doc.notice
