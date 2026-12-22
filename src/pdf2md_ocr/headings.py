"""Read isolated lines missed between a form and the following paragraph."""

import re
from collections import defaultdict
from io import BytesIO

from pdf2md_ocr.tables import _grids


_TITLE = re.compile(r"(?:[A-Z]|[0-9]{1,2}(?:\.[0-9]{1,2})*)\.\s+[^\W\d_][\w .,()¿?¡!/-]{4,150}")
_BAND = re.compile(rb"[\x04-\xff]+")


def _anchor(text):
    return re.findall(r"[^\W_]+", text.casefold())[:10]


def _line_above(coverage, top, width):
    """Find a single band of text with clear space above and below it."""
    stop = top - round(width * 0.008)
    start = max(0, top - round(width * 0.15))
    if stop <= start:
        return None
    bands = list(_BAND.finditer(coverage, start, stop))
    if not bands:
        return None
    a, b = bands[-1].span()
    before = bands[-2].end() if len(bands) > 1 else start
    if (
        width * 0.006 <= b - a <= width * 0.034
        and min(a - before, top - b) >= width * 0.018
        and top - b < width * 0.08
        and max(coverage[a:b]) < 175
    ):
        return a, b, before
    return None


def _candidate(page, items):
    if page.image is None or not page.size.height:
        return None
    from PIL import Image

    scan = page.image.pil_image
    if scan is None:
        return None
    width, height = scan.size
    if width < 200:
        return None
    ink = scan.convert("L").point(lambda p: 255 if p < 177 else 0)
    coverage = ink.resize((1, height), Image.Resampling.BOX).tobytes()
    boxes = []
    scale = height / page.size.height
    for item in items:
        box = item.prov[0].bbox.to_top_left_origin(page_height=page.size.height)
        boxes.append((round(box.t * scale), round(box.b * scale), item))
    for top, bottom, item in boxes:
        if item.label != "text" or len(_anchor(item.text)) < 8 or not 0 < top < bottom <= height:
            continue
        line = _line_above(coverage, top, width)
        if line is None:
            continue
        a, b, before = line
        # Skip running headers and lines already assigned to any block.
        if a < height * 0.10 or any(y0 < b and y1 > a for y0, y1, _ in boxes):
            continue
        # Include the paragraph for context and to verify the insertion point.
        y0 = max(before + 1, a - int(width * 0.03))
        y1 = min(height, bottom + round(width * 0.014), top + round(width * 0.18))
        return item.text, scan.crop((0, y0, width, y1))
    return None


def _read(converter, crop):
    from docling.datamodel.base_models import DocumentStream

    # Use the same local PDF converter and model. No temporary input files.
    with BytesIO() as stream:
        crop.convert("RGB").save(stream, format="PDF", resolution=144, quality=96)
        stream.seek(0)
        result = converter.convert(DocumentStream(name="heading.pdf", stream=stream))
        if result.status != "success":
            raise ValueError("Lectura incompleta de la franja de texto.")
        return [item.text.strip() for item in result.document.texts if item.text.strip()]


def _confirmed_title(lines, paragraph):
    if len(lines) < 2 or len(_anchor(paragraph)) < 8 or _anchor(lines[1]) != _anchor(paragraph):
        return None
    title = lines[0]
    if not _TITLE.fullmatch(title) or not title.isupper() or len(title.split()) < 3:
        return None
    return title


def insert_heading(section, title, paragraph):
    """Preserve the original paragraph verbatim, even on a second OCR pass."""
    if "```" in section or "~~~" in section or title.casefold() in section.casefold():
        return section
    parts = section.split("\n\n")
    anchor = _anchor(paragraph)
    positions = [
        i for i, block in enumerate(parts)
        if block[:1].isalpha() and _anchor(block) == anchor
    ]
    if len(positions) != 1 or len(anchor) < 8:
        return section
    position = positions[0]
    # A second model may already have supplied this title with different
    # punctuation, or recognized another heading for the same paragraph.
    if position and parts[position - 1].lstrip().startswith("#"):
        return section
    words = re.findall(r"[^\W_]+", title.casefold())
    if any(
        len(line) <= 200 and re.findall(r"[^\W_]+", line.casefold()) == words
        for line in section.splitlines()
    ):
        return section
    parts.insert(position, "## " + title)
    return "\n\n".join(parts)


def recover_headings(doc, documents, converter, progress):
    """Check at most one gap per page. Share the reading across output formats."""
    by_page = defaultdict(list)
    for output in documents.values():
        if output.sections is not None:
            for page in output.pages:
                by_page[page.number].append((output, page))
    items = defaultdict(list)
    for group in (doc.texts, doc.tables, doc.pictures):
        for item in group:
            if len(item.prov) == 1:
                items[item.prov[0].page_no].append(item)
    for n, targets in by_page.items():
        visual = any("backup" in p.issues or p.tables or p.images for _, p in targets)
        if not visual and "images" in documents:
            continue
        try:
            candidate = _candidate(doc.pages[n], items[n])
            if candidate is None:
                continue
            # A text-only run has no image backups to mark a lost form.
            if not visual and not (
                any(item.label in ("table", "picture") for item in items[n])
                or next(_grids(doc.pages[n]), None) is not None
            ):
                continue
            paragraph, crop = candidate
            progress.update(f"Comprobando un posible título en la página {n}")
            title = _confirmed_title(_read(converter, crop), paragraph)
        except Exception:
            # A failed local reading must not discard the full-page conversion.
            for _, page in targets:
                page.issues.append("heading_failed")
                page.warnings.append("No se pudo comprobar un posible título. Se conservó el texto original.")
            continue
        if title:
            for output, _ in targets:
                output.headings[n] = title, paragraph
