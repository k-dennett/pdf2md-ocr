"""Compare quantities only where both Markdown tables identify the same cell."""

import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal

from .critical_text import cell_facts
from .critical_types import Difference


_PIPE = re.compile(r"(?<!\\)\|")
_SEPARATOR = re.compile(r":?-+:?")
_FENCE = re.compile(r"^\s*(\x60{3,}|~{3,})")
_FOLD = str.maketrans("áéíóúü–−", "aeiouu--")


def _key(text: str) -> str:
    return text.casefold().translate(_FOLD)


@dataclass
class _Table:
    number: int
    headers: list[str]
    rows: list[list[str]]
    regular: bool
    start: int
    end: int

    @property
    def schema(self) -> tuple[str, ...]:
        return tuple(sorted(map(_key, self.headers)))


def _cells(line: str) -> list[str]:
    parts = _PIPE.split(line.strip())
    if len(parts) < 2:
        return []
    if not parts[-1]:
        parts.pop()
    if not parts[0]:
        parts.pop(0)
    return [
        " ".join(unicodedata.normalize("NFC", cell).replace(r"\|", "|").split()).strip("*_\x60")
        for cell in parts
    ]


def _divider(line: str) -> int:
    cells = _cells(line)
    return len(cells) if all(_SEPARATOR.fullmatch(c) for c in cells) else 0


def _parse(markdown: str) -> tuple[str, list[_Table]]:
    lines = markdown.splitlines(keepends=True)
    prose, tables = [], []
    fence = ""
    i = 0
    while i < len(lines):
        line = lines[i]
        i += 1
        marker = _FENCE.match(line)
        if marker:
            if not fence:
                fence = marker[1]
            elif marker[1].startswith(fence):
                fence = ""
        if fence or marker or "|" not in line:
            prose.append(line)
            continue
        headers = _cells(line)
        width = _divider(lines[i]) if i < len(lines) else 0
        if not headers or not width:
            prose.append(line)
            continue
        start = i - 1
        i += 1
        rows = []
        while i < len(lines) and (row := _cells(lines[i])):
            if i + 1 < len(lines) and _divider(lines[i + 1]):
                break
            rows.append(row)
            i += 1
        regular = width == len(headers) and all(len(row) == width for row in rows)
        tables.append(_Table(len(tables) + 1, headers, rows, regular, start, i))
        prose.append("\n")
    return "".join(prose), tables


def split_tables(markdown: str) -> tuple[str, int]:
    """Keep running text apart from quantities checked within their tables."""
    prose, tables = _parse(markdown)
    return prose, len(tables)


_QUANTITY = re.compile(
    r"([+-]?) *(US\$|MM?\$|\$|€|CLP|USD|EUR|UF|UTM|UTA)? *([+-]?) *"
    r"(\d{1,3}(?: \d{3})+|\d{1,3}(?:\.\d{3})+|\d+)([,.]\d+)? *(%|[^\W\d_]{1,12})?",
    re.I,
)
_UNITS = {
    "$": "clp", "peso": "clp", "pesos": "clp", "€": "eur", "euro": "eur", "euros": "eur",
    "us$": "usd", "dolar": "usd", "dolares": "usd",
}


def _quantity(cell: str) -> tuple[Decimal, str] | None:
    value = _key(cell)
    negative = value.startswith("(") and value.endswith(")")
    match = _QUANTITY.fullmatch(value[1:-1] if negative else value)
    if not match:
        return None
    before, currency, after, amount, decimal, unit = match.groups()
    sign = "-" if negative else before or after
    digits = amount.replace(".", "").replace(" ", "") + (decimal or "").replace(",", ".")
    unit = _key(currency or unit or "")
    return Decimal(sign + digits), _UNITS.get(unit, unit)


def _short(value: str) -> str:
    return value if len(value) <= 40 else value[:39] + "…"


def _value(header: str, cell: str):
    if not cell:
        return None
    # Keep leading zeroes on identifiers and compare dates, deadlines and
    # explicitly labelled people using the same rules as in running text.
    facts = cell_facts(header, cell)
    return facts or _quantity(cell)


def _warning(left: _Table | None, right: _Table | None, reason: str) -> Difference:
    primary = f"Tabla {left.number}" if left else ""
    reference = f"Tabla {right.number}" if right else ""
    return Difference("table", primary, reference, f"{primary or reference} · {reason}")


def _row_key(row: list[str], columns: tuple[int, ...]) -> tuple[str, ...]:
    return tuple(_key(row[i]) for i in columns)


def _label_columns(table: _Table) -> tuple[int, ...]:
    # A quantity must not become the row identifier just because it is unique.
    candidates = []
    for i, header in enumerate(table.headers):
        if _key(header) in {"id", "codigo", "dia", "año", "rbd", "item", "fila"} and not candidates:
            return (i,)
        values = [row[i] for row in table.rows if row[i] not in {"", "-", "–", "—"}]
        if values and all(_quantity(value) is None for value in values):
            candidates.append(i)
    if not candidates:
        for i, header in enumerate(table.headers):
            if _key(header) in {"n°", "nº"}:
                return (i,)
        return ()
    first = candidates[0]
    if len(candidates) > 1 and len({_key(row[first]) for row in table.rows}) < len(table.rows):
        # Two short categorical labels (e.g. fluency and comprehension) may
        # identify a row together. Never use a paragraph to break a tie.
        pair = first, candidates[1]
        keys = {_row_key(row, pair) for row in table.rows}
        if len(keys) == len(table.rows) and all(0 < len(v) <= 40 for key in keys for v in key):
            return pair
    return (first,)


def _matching_label(row, names):
    """Match words against all reference rows, including a wrap at the table edge."""
    parts = [" ".join(word for word in cell.split() if not re.fullmatch(r"[+-]?\d+(?:[.,]\d+)*", word))
             for cell in row]
    fragments = [part for part in parts if part]
    candidates = {" ".join(fragments)}
    # A split label can start in the last cell and end in the first. Keep
    # words inside each cell intact. A second possible reading is ambiguous.
    if parts[0] and parts[-1]:
        candidates.add(" ".join(fragments[-1:] + fragments[:-1]))
    matches = [name for name in candidates if name in names]
    return matches[0] if len(matches) == 1 else None


def _displaced_rows(left, right):
    """Identify a displaced text label only when it accounts for every row uniquely."""
    if (len(left.rows) != len(right.rows) or len(left.rows) < 2 or len(left.headers) < 3
            or len(set(right.schema)) != len(right.headers) or not all(right.headers)):
        return None
    labels = _label_columns(right)
    if len(labels) != 1:
        return None
    j = labels[0]
    i = [_key(s) for s in left.headers].index(_key(right.headers[j]))
    names = {}
    for row in right.rows:
        name = _key(row[j])
        if not re.fullmatch(r"[^\W\d_]+(?: [^\W\d_]+)*", name) or name in names:
            return None
        if not all(_quantity(value) is not None for k, value in enumerate(row) if k != j):
            return None
        names[name] = row
    pairs, used = [], set()
    for row in left.rows:
        # A label can share its cell with a quantity. Never infer the row
        # from position or from the quantities we are trying to verify.
        label = _matching_label(list(map(_key, row)), names)
        if label is None or label in used:
            return None
        used.add(label)
        pairs.append((row, names[label]))
    return (i,), (j,), pairs


def _compare(left: _Table, right: _Table) -> tuple[list[Difference], int]:
    if not left.regular or not right.regular:
        return [_warning(left, right, "filas con distinto número de celdas")], 0
    if not left.rows or not right.rows:
        return [_warning(left, right, "faltan filas para comparar")], 0
    headers = list(map(_key, left.headers))
    counts = Counter(headers)
    other = {_key(name): i for i, name in enumerate(right.headers)}
    labels = _label_columns(left)
    if any(counts[headers[i]] != 1 for i in labels):
        return [_warning(left, right, "encabezado de fila repetido")], 0
    indices = tuple(other[headers[i]] for i in labels)
    names = Counter(_row_key(row, labels) for row in left.rows)
    rows = defaultdict(list)
    for row in right.rows:
        rows[_row_key(row, indices)].append(row)
    pairs = []
    for row in left.rows:
        key = _row_key(row, labels)
        if all(key) and names[key] == len(rows[key]) == 1:
            pairs.append((row, rows[key][0]))

    differences = []
    displaced = None
    if not len(pairs) == len(left.rows) == len(right.rows):
        displaced = _displaced_rows(left, right)
        if displaced:
            labels, indices, pairs = displaced
        elif not labels:
            return [_warning(left, right, "faltan rótulos de fila")], 0
        else:
            differences.append(_warning(left, right, "filas sin correspondencia única"))
    elif not labels and _label_columns(right):
        return [_warning(left, right, "faltan rótulos de fila")], 0
    columns = [
        (i, other[name]) for i, name in enumerate(headers)
        if i not in labels and name and counts[name] == 1
    ]
    if len(columns) + len(labels) < len(headers):
        differences.append(_warning(left, right, "encabezados ausentes o repetidos"))
    checked = 0
    for row, ref in pairs:
        for i, j in columns:
            a, b = _value(left.headers[i], row[i]), _value(right.headers[j], ref[j])
            if a is None and b is None:
                continue
            checked += 1
            if a != b:
                name = ref[indices[0]] if displaced else " / ".join(row[k] for k in labels) or "1"
                context = f"Tabla {left.number} · fila {_short(name)} · columna {_short(left.headers[i])}"
                differences.append(Difference("cell", _short(row[i]), _short(ref[j]), context))
    return differences, checked


def _signature(table: _Table) -> tuple:
    if not table.regular:
        return ()
    labels = _label_columns(table)
    if not labels:
        return ()
    indices = tuple(sorted(labels, key=lambda i: _key(table.headers[i])))
    return _row_key(table.headers, indices), tuple(sorted(_row_key(row, indices) for row in table.rows))


def compare_tables_with_count(primary: str, reference: str) -> tuple[list[Difference], int]:
    """Count aligned cells with a quantity in at least one of the two readings."""
    _, left = _parse(primary)
    _, right = _parse(reference)
    # If the same headers recur within one page, use row labels as well.
    frequency = Counter(t.schema for t in left + right)

    def group(t: _Table):
        return t.schema, _signature(t) if frequency[t.schema] > 2 else ()

    counts = Counter(group(t) for t in left)
    candidates = defaultdict(list)
    for t in right:
        candidates[group(t)].append(t)
    differences = []
    checked = 0
    for t in left:
        key = group(t)
        matches = candidates[key]
        if counts[key] == len(matches) == 1:
            items, count = _compare(t, matches[0])
            differences.extend(items)
            checked += count
        elif matches:
            differences.append(_warning(t, None, "varias tablas con los mismos rótulos"))
        else:
            differences.append(_warning(t, None, "sin tabla equivalente en la segunda lectura"))
    for key, matches in candidates.items():
        if not counts[key]:
            for t in matches:
                differences.append(_warning(None, t, "sin tabla equivalente en la primera lectura"))
    return differences, checked


def compare_tables(primary: str, reference: str) -> list[Difference]:
    return compare_tables_with_count(primary, reference)[0]
