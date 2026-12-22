"""Use Docling's model-free PDF reader only for uncomplicated text pages."""

from collections import defaultdict
from contextlib import closing
from itertools import pairwise
from pathlib import Path


def _simple_page(page) -> bool:
    from pypdfium2 import raw

    if page.get_rotation():
        return False
    with closing(page.get_textpage()) as text_page:
        text = text_page.get_text_bounded(errors="replace")
    # A page number or a short header is not evidence of a complete text layer.
    visible = "".join(text.split())
    alphanumeric = sum(char.isalnum() for char in visible)
    if alphanumeric < 40 or alphanumeric < 0.6 * len(visible):
        return False
    if not visible.isprintable() or "\ufffd" in visible:
        return False

    width, height = page.get_size()
    image_area = 0
    rows = defaultdict(list)
    for item in page.get_objects(max_depth=1):
        if item.type == raw.FPDF_PAGEOBJ_IMAGE:
            # Keep small logos. Scans may be split into many image tiles.
            left, bottom, right, top = item.get_bounds()
            image_area += (right - left) * (top - bottom)
            if image_area > 0.05 * width * height:
                return False
        elif item.type == raw.FPDF_PAGEOBJ_TEXT:
            if raw.FPDFTextObj_GetTextRenderMode(item) not in (
                raw.FPDF_TEXTRENDERMODE_FILL,
                raw.FPDF_TEXTRENDERMODE_STROKE,
                raw.FPDF_TEXTRENDERMODE_FILL_STROKE,
            ):
                return False
            matrix = item.get_matrix()
            if matrix.b:  # The text baseline is rotated within the page.
                return False
            left, _, right, _ = item.get_bounds()
            baseline = round(matrix.f)
            rows[baseline].append((left, right))
        elif item.type == raw.FPDF_PAGEOBJ_PATH:
            # Tolerate a horizontal rule in the header or footer, not a
            # grid or artwork in the body of an otherwise digital page.
            left, bottom, right, top = item.get_bounds()
            if not (
                right - left >= width * 0.5 and top - bottom <= height * 0.01
                and (top < height * 0.1 or bottom > height * 0.9)
            ):
                return False
        else:
            # Table rules, vector graphics and nested forms need layout analysis.
            return False

    # Wide gaps on a shared baseline often signal columns or a borderless table.
    for row in rows.values():
        if any(left - end > 24 for (_, end), (left, _) in pairwise(sorted(row))):
            return False
    return bool(rows)


def has_native_text(path: Path, pages: tuple[int, int] | None = None) -> bool:
    """Check all selected pages without rendering or loading Docling."""
    try:
        import pypdfium2 as pdfium
    except ImportError:
        return False

    try:
        with pdfium.PdfDocument(path) as pdf:
            start, end = pages or (1, len(pdf))
            end = min(end, len(pdf))  # Match Docling's inclusive page range.
            if not 1 <= start <= end:
                return False
            for index in range(start - 1, end):
                with closing(pdf[index]) as page:
                    if not _simple_page(page):
                        return False
            return True
    except (OSError, ValueError, pdfium.PdfiumError):
        # Leave reporting of malformed and encrypted PDFs to the converter.
        return False


def create_native_converter(include_images: bool):
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import NativePdfPipelineOptions
    from docling.document_converter import DocumentConverter, NativePdfFormatOption

    options = NativePdfPipelineOptions(
        generate_page_images=False,
        generate_picture_images=include_images,
    )
    converter = DocumentConverter(
        allowed_formats=[InputFormat.PDF],
        format_options={
            InputFormat.PDF: NativePdfFormatOption(pipeline_options=options)
        },
    )
    converter.initialize_pipeline(InputFormat.PDF)
    return converter
