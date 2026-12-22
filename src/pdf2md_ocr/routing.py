"""Plan local PDF reads without importing Docling, MLX or the OCR engines."""

import re
from contextlib import closing
from pathlib import Path

from pdf2md_ocr.native import _simple_page


def _selected_pages(ranges, count):
    if ranges is None:
        return range(1, count + 1)
    if not ranges:
        raise ValueError("Selecciona al menos una página.")
    selected = set()
    for start, end in ranges:
        if not 1 <= start <= end <= count:
            raise ValueError(f"El rango {start}-{end} no es válido para un PDF de {count} páginas.")
        selected.update(range(start, end + 1))
    return sorted(selected)


def _repeating_background(rows, channels):
    # Require exact repetition in both directions. A single annotation,
    # signature or non-repeating pixel is enough to keep the page for OCR.
    if len(rows) < 128 or len(rows[0]) < 128 * channels:
        return False
    if all(row == rows[0] for row in rows) and set(rows[0][channels:-channels]) == {255}:
        return True  # A strip of the facing page just inside the trim edge.
    return any(rows[dy:] == rows[:-dy] for dy in range(1, 33)) and any(
        all(row[dx:] == row[:-dx] for row in rows)
        for dx in range(channels, 33 * channels, channels)
    )


def _without_text(page):
    from pypdfium2 import raw

    width, height = page.get_size()
    if min(width, height) <= 0:
        return "vision"
    scale = min(1.0, 1200 / max(width, height))
    with closing(page.render(scale=scale, draw_annots=True)) as bitmap:
        pixels = bytes(bitmap.buffer)
        channels = bitmap.n_channels
        rows = [
            pixels[i:i + channels * bitmap.width]
            for i in range(0, len(pixels), bitmap.stride)
        ]
    if rows and all(row.count(255) == len(row) for row in rows):
        return "blank"
    # Do not invent text on a solid or tiled vector fill. Scans and complex
    # vector drawing (including outlined letters) still need recognition.
    objects = page.get_objects()
    first = next(objects, None)
    if (
        first is not None and first.type == raw.FPDF_PAGEOBJ_PATH
        and raw.FPDFPath_CountSegments(first) == 5 and next(objects, None) is None
        and _repeating_background(rows, channels)
    ):
        return "background"
    return "vision"


def _page_engine(page):
    from pypdfium2 import raw

    with closing(page.get_textpage()) as text_page:
        text = text_page.get_text_bounded(errors="replace")
    visible = "".join(text.split())
    if not visible:
        return _without_text(page)

    # A few unmapped word separators can coexist with useful digital text.
    # Never send these to the simple reader, and reject broken font mappings.
    invalid = 0 if visible.isprintable() else sum(not c.isprintable() for c in visible)
    alphanumeric = sum(c.isalnum() for c in visible)
    if (
        "\ufffd" in visible or invalid > len(visible) * 0.03
        or alphanumeric < len(visible) * 0.4
        or re.search(r"[<(]cid:\s*\d+", text, re.IGNORECASE)
    ):
        return "vision"
    if not invalid and _simple_page(page):
        return "native"

    # A page number over a large scan, or an invisible OCR layer, does not
    # make a scan a digital page. Include image tiles inside form objects.
    area = page.get_width() * page.get_height()
    image_area = 0
    visible_text = False
    for obj in page.get_objects():
        if obj.type == raw.FPDF_PAGEOBJ_IMAGE:
            left, bottom, right, top = obj.get_bounds()
            image_area += max(0, right - left) * max(0, top - bottom)
        elif obj.type == raw.FPDF_PAGEOBJ_TEXT:
            if raw.FPDFTextObj_GetTextRenderMode(obj) in (
                raw.FPDF_TEXTRENDERMODE_FILL,
                raw.FPDF_TEXTRENDERMODE_STROKE,
                raw.FPDF_TEXTRENDERMODE_FILL_STROKE,
            ):
                visible_text = True
    if not visible_text or image_area >= area * 0.5:
        return "vision"
    if alphanumeric < 40 and image_area > area * 0.05:
        return "vision"
    # Retain short digital headings and complex layouts with usable text.
    return "layout"


def inspect_pdf(
    path: Path,
    ranges: tuple[tuple[int, int], ...] | None,
    mode: str,
    model: str,
) -> list[tuple[int, str]]:
    """Return a unique, ordered plan using the original PDF page numbers."""
    try:
        import pypdfium2 as pdfium
    except ImportError:
        return []
    try:
        source = pdfium.PdfDocument(path)
    except (OSError, ValueError, pdfium.PdfiumError):
        # Let the converter diagnose encrypted, unreadable or malformed files.
        return []
    with source:
        numbers = _selected_pages(ranges, len(source))
        if mode == "ocr":
            return [(n, model) for n in numbers]
        plan = []
        for number in numbers:
            try:
                with closing(source[number - 1]) as page:
                    engine = _page_engine(page)
            except (OSError, ValueError, pdfium.PdfiumError):
                # An inspection failure is never evidence of a blank page.
                engine = "vision"
            plan.append((number, engine))
        return plan


def make_blocks(plan: list[tuple[int, str]], size: int = 8) -> list[list[tuple[int, str]]]:
    """Chunk selected pages without including physical pages between ranges."""
    if size < 1:
        raise ValueError("El bloque debe incluir al menos una página.")
    return [plan[start:start + size] for start in range(0, len(plan), size)]
