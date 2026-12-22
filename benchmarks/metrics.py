"""Metrics for the Spanish fixtures. Gold values never come from the detector."""

import re
import unicodedata
from collections import Counter, defaultdict

from pdf2md_ocr.critical import visible


def words(text):
    text = unicodedata.normalize("NFC", visible(text)).casefold()
    return re.findall(r"\d+(?:[.,]\d+)*|[^\W\d_]+", text)


def text_score(reference, actual):
    """One edit alignment per page. First and last reference blocks are margins."""
    blocks = re.split(r"\n\s*\n", reference.strip())
    header = words(blocks[0])
    body = words("\n".join(blocks[1:-1]))
    footer = words(blocks[-1])
    expected = header + body + footer
    candidate = words(actual)
    # Each state minimizes (all errors, body errors) in that order. Charge
    # insertions to the next word, or to the footer if past the end.
    prev = [(j, 0) for j in range(len(candidate) + 1)]
    for i, target in enumerate(expected):
        inside = int(len(header) <= i < len(header) + len(body))
        after = int(len(header) <= i + 1 < len(header) + len(body))
        row = [(i + 1, prev[0][1] + inside)]
        for j, token in enumerate(candidate, 1):
            change = int(token != target)
            row.append(min(
                (prev[j-1][0] + change, prev[j-1][1] + change * inside),
                (prev[j][0] + 1, prev[j][1] + inside),
                (row[-1][0] + 1, row[-1][1] + after),
            ))
        prev = row
    errors, body_errors = prev[-1]
    return {"body_words": len(body), "body_errors": body_errors,
            "margin_words": len(header) + len(footer), "margin_errors": errors - body_errors}


def _plain(value):
    return " ".join(unicodedata.normalize("NFC", value).casefold().split()).strip("*_")


def table_cells(text):
    """Independent parser for the simple, uniquely labeled fixture tables."""
    found = defaultdict(list)
    headers = []
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if "|" not in line:
            headers = []
            continue
        cells = [_plain(cell) for cell in line.strip().strip("|").split("|")]
        if all(re.fullmatch(r":?-+:?", c) for c in cells):
            if i and "|" in lines[i-1]:
                headers = [_plain(x) for x in lines[i-1].strip().strip("|").split("|")]
            continue
        if headers and len(cells) == len(headers):
            for col, value in zip(headers[1:], cells[1:]):
                found[cells[0], col].append(value)
    return found


def _literal(text, value, kind):
    # Preserve ñ, accents, leading zeroes, currency, signs and decimal separators.
    # A single 5 in 15 or 5,3 is not evidence for the value 5.
    pattern = re.escape(_plain(value)).replace(r"\ %", r"\s*%").replace(r"\ ", r"\s+")
    # The fixtures have one labelled article and one resolution on their
    # respective pages. A matching number in the date or footer is insufficient.
    if kind == "article":
        pattern = r"art[íi]culo\s+" + pattern + r"(?!\s+(?:bis|ter|qu[áa]ter)\b)"
    elif kind == "resolution":
        pattern = r"resoluci[óo]n\s+exenta\s+(?:n[º°o]\s*)?" + pattern
    elif kind == "deadline":
        pattern += r"(?!\s+(?:h[áa]biles|corridos|naturales|calendario)\b)"
    return bool(re.search(r"(?<![\w+-])(?<!\d[.,])" + pattern + r"(?!\w|[.,]\d|-\w)", text))


def score_page(reference, actual, values, changes, *, table=False):
    """Report literal transcription misses separately from unalignable quantities."""
    score = Counter(text_score(reference, actual))
    score.update(pages=1, fields=len(values), field_errors=0, cells=0, cell_errors=0, unlocated=0,
                 alerts=len(changes), matched=0, missed=0, other_alerts=0)
    unused = list(changes)
    errors = []

    def miss(kind, value, location=None):
        hit = next((d for d in unused if d.kind == kind and _plain(d.reference) == _plain(value)
                    and (not location or _plain(d.context).endswith(location))), None)
        if hit:
            unused.remove(hit)
            score["matched"] += 1
        else:
            score["missed"] += 1
        errors.append({"kind": kind, "value": value, "location": location, "alert": bool(hit)})

    text = _plain(visible(actual).replace("*", "").replace("_", ""))
    for kind, value in values.items():
        if not _literal(text, value, kind):
            score["field_errors"] += 1
            miss(kind, value)
    if table:
        gold = table_cells(reference)
        observed = table_cells(actual)
        for (row, col), expected in gold.items():
            score["cells"] += 1
            found = observed[row, col]
            if found != expected:
                score["cell_errors"] += 1
                score["unlocated"] += int(len(found) != 1)
                miss("cell", expected[0], f"fila {row} · columna {col}")
    score["other_alerts"] = len(unused)
    return score, errors
