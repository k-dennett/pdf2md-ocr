"""Link possible continuations. Never concatenate rows or change page ownership."""

import re

from .critical import visible
from .critical_tables import _key, _parse
from .decisions import TOKEN


LABELS = {
    "repeated_header": "Encabezados repetidos junto al salto de página",
    "split_row": "Posible fila partida entre las dos páginas",
    "changed_columns": "Cambió el orden o la composición de las columnas",
}
_CONTINUE = re.compile(r"(?:continúa|continua|continuación|continuacion|viene de la página)(?:\s+\d+)?", re.I)


def _edge(lines):
    """Accept empty margins, an explicit continuation, or a short page label."""
    label = " ".join(" ".join(lines).split())
    if not label:
        return "empty"
    clean = label.strip(" #*()[]:.-…")
    if _CONTINUE.fullmatch(clean):
        return "explicit"
    if (len(label) <= 78 and re.search(r"(?:^\d{1,4}\b|\b\d{1,4}$)", label)
            and not re.search(r"#|[.?!:]|\b(?:tabla|cuadro|grupo|anexo|capítulo)\b", label, re.I)):
        return "number"
    return None


def boundary(body):
    text = visible(TOKEN.sub("", body))
    tables = _parse(text)[1]
    if not tables:
        return None
    lines = text.splitlines()
    first, last = tables[0], tables[-1]
    return first, _edge(lines[:first.start]), last, _edge(lines[last.end:])


def continuation(previous, current):
    """Compare only the last and first tables of consecutive physical pages."""
    if not previous or not current:
        return None
    left, tail = previous[2:]
    right, head = current[:2]
    if (not head or not tail or not left.rows or not right.rows or not left.regular or not right.regular):
        return None
    before, after = (list(map(_key, t.headers)) for t in (left, right))
    if any(len(keys) < 2 or len(set(keys)) != len(keys) or not all(keys) for keys in (before, after)):
        return None
    explicit = "explicit" in {head, tail}
    if before != after:
        if (explicit and set(before) & set(after)) or (
            len(before) >= 3 and len(set(before) & set(after)) >= 2 and before[0] == after[0]
        ):
            return "changed_columns"
        return None
    if not any(any(c.isalpha() for c in key) for key in before):
        return None
    a, b = left.rows[-1], right.rows[0]
    if a[0] and not b[0] and any(x and not y for x, y in zip(b[1:], a[1:])):
        return "split_row"
    # Do not link the same rows printed a second time as a separate table.
    if not explicit and left.rows == right.rows:
        return None
    return "repeated_header"
