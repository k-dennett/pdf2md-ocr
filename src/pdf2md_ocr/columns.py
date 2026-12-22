"""Use visible PDF coordinates as evidence for simple, single-line numeric rows."""

import ctypes
import re
from collections import Counter
from contextlib import closing
from itertools import pairwise

import pypdfium2 as pdfium

from .critical_tables import _parse
from .critical_types import Difference


def _painted(obj):
    raw = pdfium.raw
    if raw.FPDFTextObj_GetTextRenderMode(obj) not in (
        raw.FPDF_TEXTRENDERMODE_FILL, raw.FPDF_TEXTRENDERMODE_FILL_STROKE,
    ):
        return False
    rgba = [ctypes.c_uint() for _ in range(4)]
    return raw.FPDFPageObj_GetFillColor(obj, *rgba) and rgba[-1].value == 255


def _lines(page):
    """Keep only horizontal, visible text objects. Never split one object by spaces."""
    if page.get_rotation():
        return []
    cells = []
    raw = pdfium.raw
    with closing(page.get_textpage()) as layer:
        for obj in page.get_objects(filter=[raw.FPDF_PAGEOBJ_TEXT], textpage=layer):
            m = obj.get_matrix()
            if m.b or m.c or m.a <= 0 or m.d <= 0 or obj.level:
                return []
            if not _painted(obj):
                return []
            value = " ".join(obj.extract().split())
            if value:
                left, _, right, _ = obj.get_bounds()
                cells.append((m.f, left, right, value))
    lines = []
    for cell in sorted(cells, key=lambda c: (-c[0], c[1])):
        if not lines or abs(lines[-1][0][0] - cell[0]) > 1.5:
            lines.append([])
        lines[-1].append(cell)
    return [sorted(line, key=lambda c: c[1]) for line in lines]


def _candidate(table):
    return (table.regular and len(table.rows) >= 2 and len(table.headers) >= 3
            and len(set(table.schema)) == len(table.headers)
            and all(any(c.isalpha() for c in header) for header in table.headers))


def _correspond(header, cell):
    # Left, right or centered alignment with the corresponding printed heading.
    _, l1, r1, _ = header
    _, l2, r2, _ = cell
    return min(abs(l1 - l2), abs(r1 - r2), abs((l1+r1-l2-r2)/2)) <= 6


def _rows(table, lines):
    starts = [i for i, line in enumerate(lines) if [c[3] for c in line] == table.headers]
    if len(starts) != 1:
        return
    start = starts[0]
    grid = lines[start:start+len(table.rows)+1]
    if len(grid) != len(table.rows)+1:
        return
    if any(len(line) != len(table.headers) for line in grid):
        return
    if any(not 4 < a[0][0] - b[0][0] < 70 for a, b in pairwise(grid)):
        return
    columns = list(zip(*grid))
    if any(max(c[2] for c in a) + 4 >= min(c[1] for c in b) for a, b in pairwise(columns)):
        return
    if any(not _correspond(col[0], cell) for col in columns for cell in col[1:]):
        return
    rows = [[c[3] for c in line] for line in grid[1:]]
    if len({r[0].casefold() for r in rows}) != len(rows):
        return
    for row, observed in zip(rows, table.rows):
        label = " ".join(word for cell in observed for word in cell.split()
                         if not re.fullmatch(r"[+-]?\d+(?:[.,]\d+)*", word))
        if not re.fullmatch(r"[^\W\d_]+(?: [^\W\d_]+)*", row[0]) or label != row[0]:
            return
        if not all(re.fullmatch(r"[+-]?\d+(?:[.,]\d+)*", value) for value in row[1:]):
            return
    return rows


def verified_tables(page, text):
    parsed = _parse(text)[1]
    counts = Counter(t.schema for t in parsed)
    tables = [t for t in parsed if counts[t.schema] == 1 and _candidate(t)]
    if not tables:
        return []
    try:
        lines = _lines(page)
    except (AttributeError, TypeError, ValueError, RuntimeError, pdfium.PdfiumError):
        # A PDF without usable positions keeps its original table and coverage gap.
        return []
    return [(table, rows) for table in tables if (rows := _rows(table, lines))]


def compare_columns(page, text, comparison):
    """Only replace the matching coverage gap. Preserve every other table warning."""
    for table, rows in verified_tables(page, text):
        name = f"Tabla {table.number}"
        if not any(d.kind == "table" and d.primary == name and not d.reference
                   for d in comparison.differences):
            continue
        comparison.differences = [
            d for d in comparison.differences if not (d.kind == "table" and d.primary == name)
        ]
        for original, row in zip(table.rows, rows):
            for header, a, b in zip(table.headers[1:], original[1:], row[1:]):
                comparison.cells += 1
                if a != b:
                    comparison.differences.append(Difference(
                        "cell", a, b, f"{name} · fila {row[0]} · columna {header}",
                    ))


def realign(page, text):
    """Move existing tokens only when the entire table can be accounted for."""
    lines = text.splitlines(keepends=True)
    for table, rows in verified_tables(page, text):
        # A changed quantity or an otherwise well-formed conflict belongs in review.
        if any(Counter(" ".join(a).split()) != Counter(" ".join(b).split())
               for a, b in zip(table.rows, rows)):
            continue
        start = table.start + 2
        if any(re.search(r"[*_\x60<>\[\]\\]", line) for line in lines[start:table.end]):
            continue
        for i, (original, row) in enumerate(zip(table.rows, rows), start):
            # A conflicting but well-formed row in the same table must stay intact.
            if original[0] == row[0] and all(original):
                continue
            ending = lines[i][len(lines[i].rstrip("\r\n")):]
            lines[i] = "| " + " | ".join(row) + " |" + ending
    return "".join(lines)


def realign_documents(path, documents):
    """Check both exports against the same PDF, before saving a completed block."""
    from .review import markdown_counts

    if not any(p.tables for doc in documents.values() for p in doc.pages):
        return
    try:
        source_pdf = pdfium.PdfDocument(path)
    except (OSError, pdfium.PdfiumError):
        return
    with source_pdf as pdf:
        for doc in documents.values():
            if doc.sections is None:
                continue
            for page in doc.pages:
                if not page.tables:
                    continue
                number = page.number
                original = doc.recovered.get(number, doc.sections.get(number, ""))
                try:
                    with closing(pdf[number-1]) as source:
                        adjusted = realign(source, original)
                except (IndexError, OSError, pdfium.PdfiumError):
                    continue
                if original != adjusted:
                    doc.recovered[number] = adjusted
                    page.exported, page.images, page.tables = markdown_counts(adjusted)
                    page.adjustments.append("Columnas numéricas alineadas con el texto visible del PDF")
                    page.issues.append("aligned_columns")
                    page.warnings.append("Se realinearon columnas según el PDF. Comprueba las cifras por fila.")
