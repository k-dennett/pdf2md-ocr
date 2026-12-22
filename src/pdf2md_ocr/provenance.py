"""Describe the blocks actually exported to Markdown, in physical page order."""

import re
from contextlib import closing

import pypdfium2 as pdfium

from .critical import visible
from .critical_tables import _FENCE, _parse
from .decisions import TOKEN
from .locations import PageLocator, location, union


_FIGURE = re.compile(TOKEN.pattern + r"|<!--\s*image\s*-->")
_PREFIX = re.compile(r"^\s*(?:#{1,6}\s+|[-*+]\s+|>\s*)")
_BLOCK = re.compile(r"^\s*(?:#{1,6}|[-*+]|\d+[.)])\s+")


def _plain(body):
    return " ".join(visible(_FIGURE.sub(" ", body)).replace("**", "").split())


def _table(table, locator):
    cells = []
    for row, values in enumerate([table.headers, *table.rows]):
        values = list(map(_plain, values))
        for column, (value, where) in enumerate(zip(values, locator.row(values)), 1):
            cells.append({"row": row, "column": column, "text": value, **where})
    filled = [c for c in cells if c["text"]]
    boxes = [c["bbox"] for c in filled if c["bbox"]]
    if boxes and len(boxes) == len(filled):
        where = location("pdf_text", union(boxes))
    elif boxes:
        where = location("partial")
    else:
        where = location("ambiguous" if any(c["location"] == "ambiguous" for c in filled) else "unlocated")
    return {"type": "table", "regular": table.regular, "cells": cells, **where}


def _elements(text, images, locator):
    lines = text.splitlines()
    tables = {table.start: table for table in _parse(text)[1]}
    items, paragraph = [], []
    figure_number = 0

    def flush():
        if paragraph:
            value = _plain(" ".join(s for _, s in paragraph))
            if value:
                items.append({"type": "paragraph", "line": paragraph[0][0], "text": value,
                              **locator.locate(value)})
            paragraph.clear()

    def figure(match, number):
        nonlocal figure_number
        figure_number += 1
        markup = images[int(match[1])-1] if match[1] else ""
        alt = markup[2:markup.index("]")] if markup else ""
        try:
            where = locator.figure(markup)
        except pdfium.PdfiumError:
            where = location()
        items.append({"type": "figure", "line": number, "figure": figure_number, "alt": alt, **where})

    i, fence = 0, ""
    while i < len(lines):
        line = lines[i]
        if table := tables.get(i):
            flush()
            items.append({"line": i+1, **_table(table, locator)})
            for j in range(i, table.end):
                for match in _FIGURE.finditer(lines[j]):
                    figure(match, j+1)
            i = table.end
            continue
        i += 1
        marker = _FENCE.match(line)
        if marker:
            flush()
            if not fence:
                fence = marker[1]
            elif marker[1].startswith(fence):
                fence = ""
            continue
        if fence:
            continue
        if not line.strip() or _BLOCK.match(line):
            flush()
        line = _PREFIX.sub("", line)
        pos = 0
        for match in _FIGURE.finditer(line):
            paragraph.append((i, line[pos:match.start()]))
            flush()
            figure(match, i)
            pos = match.end()
        if line[pos:].strip():
            paragraph.append((i, line[pos:]))
    flush()
    return items


def trace_page(doc, number, text, images):
    if not text.strip():
        return []
    with closing(doc[number-1]) as page, closing(page.get_textpage()) as layer:
        return _elements(text, images, PageLocator(page, layer))
