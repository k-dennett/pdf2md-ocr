"""Compare short, typed observations from two readings of a single page."""

import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import zip_longest

from .critical_types import Difference


_ACCENTS = str.maketrans("áéíóúü", "aeiouu")


def _fold(value: str) -> str:
    # An accent can disappear in OCR. An ñ and an n are different letters.
    return value.casefold().translate(_ACCENTS)


@dataclass(frozen=True)
class _Fact:
    raw: str
    key: str
    label: str


_LABEL = re.compile(r"([^\W\d_]+)\s*:\s*$")
_NUMBER_MARK = r"(?:(?:n(?:(?:[úu]m(?:ero)?|ro)s?\.?|\.?\s*[º°o]s?\.?)|#)\s*)?"
_ORDINAL = r"(?:\s*\.?[º°])?"
_ORDINALS = {
    word: str(i) for i, word in enumerate(
        "primero segundo tercero cuarto quinto sexto septimo octavo noveno decimo".split(), 1
    )
}
_ARTICLES = re.compile(rf"\bart(?:[íi]culo)?(s)?\b\.?\s*:?\s*{_NUMBER_MARK}", re.I)
_ARTICLE = re.compile(
    rf"(\d{{1,5}}|primero|segundo|tercero|cuarto|quinto|sexto|s[ée]ptimo|octavo|noveno|d[ée]cimo|[úu]nico){_ORDINAL}"
    r"(?:(?:\s*|-)(bis|ter|qu[áa]ter|quinquies|sexies|septies|octies|nonies|decies)\b|(-[a-z])\b)?(?!\w)",
    re.I,
)
_NEXT = re.compile(r"\s*(?:,|y|e|al?|[-–])\s*", re.I)
_FOLIOS = re.compile(rf"\bfolio(s)?\b\s*:?\s*{_NUMBER_MARK}:?\s*", re.I)
_FOLIO = re.compile(r"(?:[A-Z]{1,10}[-./]?)?\d[A-Z0-9]*(?:[-./][A-Z0-9]+)*(?!\w)", re.I)
# A filing stamp may interrupt the heading or run into its number. In the
# latter case do not count the undelimited date as independently readable.
_RESOLUTION = re.compile(
    rf"\b(?:resoluci[óo]n\s+exenta|res\.\s*ex(?:enta|\.)|rex)\s*:?\s*(?:nj(?=\d)|{_NUMBER_MARK})"
    r"(?:documento\s+totalmente\s+(?:tramitado\s+)?)?"
    r"(\d{1,8}?(?:\.\d{3})*)(?=\b|(?:0[1-9]|[12]\d|3[01])\.(?:0[1-9]|1[0-2])\.\d{4}\b)",
    re.I,
)
# Some OCR engines put the stamp's number on its own line before the label.
_STAMP_ABOVE = re.compile(r"^(\d{1,8})\nresoluci[óo]n exenta n[°º]$(?!\n\d)", re.I | re.M)

_MONTHS = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()
_MONTH = {alias: i for i, name in enumerate(_MONTHS, 1) for alias in (name, name[:3])}
_MONTH.update(setiembre=9, set=9, sept=9)
_DATE = re.compile(
    rf"(?<!\w)(?<!\d[./-])(?:"
    rf"(\d{{4}})\s*[-/]\s*(\d{{1,2}})\s*[-/]\s*(\d{{1,2}})|"
    rf"(\d{{1,2}})\s*[/.-]\s*(\d{{1,2}})\s*[/.-]\s*(\d{{4}}|\d{{2}})|"
    rf"([0-3] \d|\d{{1,2}}){_ORDINAL}(?:\s+(?:de\s+)?|-)"
    rf"({'|'.join(_MONTH)})\.?(?:\s+(?:del?\s+(?:año\s+)?)?|-)(\d{{4}})"
    rf")(?!\w)",
    re.I,
)

_SMALL = (
    "cero un dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince "
    "dieciséis diecisiete dieciocho diecinueve veinte veintiún veintidós veintitrés veinticuatro "
    "veinticinco veintiséis veintisiete veintiocho veintinueve"
).split()
_COUNTS = {_fold(word): i for i, word in enumerate(_SMALL)}
_COUNTS.update(una=1, uno=1, veintiuno=21, veintiuna=21, cien=100)
_TENS = "treinta cuarenta cincuenta sesenta setenta ochenta noventa".split()
for _i, _word in enumerate(_TENS, 3):
    _COUNTS[_word] = 10 * _i
    for _unit in range(1, 10):
        _COUNTS[f"{_word} y {_SMALL[_unit]}"] = 10 * _i + _unit

_DEADLINE = re.compile(
    rf"\b(\d+|(?:(?:{'|'.join(_TENS)})\s+y\s+)?[a-záéíóú]{{2,12}})\s*"
    r"(d[ií]as?|horas?|hrs?\.?|semanas?|mes(?:es)?|años?)\b"
    r"(?:\s+(h[áa]bil(?:es)?|corrid[ao]s?|natural(?:es)?|calendario|h[áa]b\.?)(?!\w))?",
    re.I,
)
_NUMBER = r"(?:\d{1,3}(?:\s\d{3})+(?!\d)|\d+)(?:[.,]\d+)*"
_PERCENT = re.compile(rf"(?<![\w.,])([+-]?{_NUMBER})\s*(?:%|por\s+ciento\b)", re.I)
_CURRENCY = r"(?:US\$|M{0,2}\$|€|CLP|USD|EUR|UF|UTM|UTA)"
_AMOUNT = re.compile(
    rf"(?<!\w)([+-]?)({_CURRENCY})\s*([+-]?{_NUMBER})"
    rf"|(?<![\w.,])([+-]?{_NUMBER})\s*(?:de\s+)?({_CURRENCY}|pesos?|d[óo]lares?|euros?)\b",
    re.I,
)
_MONEY = {
    "$": "clp", "peso": "clp", "pesos": "clp", "€": "eur", "euros": "eur", "euro": "eur",
    "us$": "usd", "dolar": "usd", "dolares": "usd",
}


def _number(raw: str, currency: str = "") -> str:
    value = "".join(raw.split()).lstrip("+-")
    parts = re.split(r"[.,]", value)
    fraction = ""
    # UF and UTM in Chile can have three or more decimal places.
    grouped = (
        currency and parts[0] != "0" and all(len(part) == 3 for part in parts[1:])
        and ("." not in value or "," not in value)
        and (currency not in {"uf", "utm", "uta"} or len(parts) > 2)
    )
    if len(parts) > 1 and not grouped:
        fraction = parts.pop().rstrip("0")
    integer = "".join(parts).lstrip("0") or "0"
    return ("-" if raw.startswith("-") else "") + integer + "." + fraction


_PERSON = re.compile(
    r"\b(?:nombre(?:\s+(?:completo|y\s+apellidos?|del?\s+(?:solicitante|titular|alumno|apoderado)))?"
    r"|titular|solicitante|responsable|representante(?:\s+legal)?|director[ao]?|firma)\s*:\s*"
    r"|\b(?:firmad[ao](?:\s+(?:digitalmente|electr[óo]nicamente))?\s+por|don|doña|sra?\.|dr[ao]?\.)\s*:?\s+",
    re.I,
)
_NAME_WORD = re.compile(r"(?:[a-z]\.|[a-záéíóúüñ]+(?:[-'’][a-záéíóúüñ]+)*)(?![\w:])", re.I)
_FIELD = re.compile(r"(?:fecha|folio|plazo|art[íi]culo|rut|nombre|apellido|firma|cargo|correo)\b", re.I)
_CITY_DATE = re.compile(r"[^,\n]{1,50},\s*\d")


def _names(text: str):
    for match in _PERSON.finditer(text):
        pos = match.end()
        # Lower-case lines have no capitalization cues. Require a short, isolated field.
        line = text[pos:pos + 100].partition("\n")[0].rstrip(".")
        if ":" in match[0] and line.islower() and 2 <= len(line.split()) <= 4:
            if all(_NAME_WORD.fullmatch(part) for part in line.split()):
                yield pos, pos + len(line)
                continue
        words = 0
        end = pos
        for _ in range(8):
            if words and text[pos - 1:pos] == "\n" and _CITY_DATE.match(text, pos):
                break
            part = _NAME_WORD.match(text, pos)
            if not part or _PERSON.match(text, pos) or _FIELD.match(text, pos):
                break
            word = part[0]
            if _fold(word) not in {"de", "del", "la", "las", "los", "y"}:
                if not word[0].isupper():
                    break
                words += 1
                end = part.end()
            if not text[part.end():part.end() + 1].isspace():
                break
            pos = part.end() + 1
        if words >= 2:
            yield match.end(), end


def _clean(source: str) -> str:
    text = unicodedata.normalize("NFC", source).replace("−", "-")
    # Between digits an asterisk can separate the resolution number and date.
    text = re.sub(r"(?<=\d)\*(?=\d)", " ", text)
    # PDF text layers can retain invisible hyphenation marks inside words.
    text = re.sub(r"[\x02\xad\u200b\ufeff*_\x60]", "", text)
    text = re.sub(r"(?<=[^\W\d_])-\s*\n\s*(?=[a-záéíóúñ])", "", text)
    return "\n".join(" ".join(line.split()) for line in text.splitlines() if line.strip())


def _facts(source: str) -> dict[str, list[_Fact]]:
    text = _clean(source)
    facts = defaultdict(list)

    def add(kind: str, start: int, end: int, key: str) -> None:
        label = _LABEL.search(text, max(0, start - 35), start)
        raw = text[start:end].replace("\n", " ")
        facts[kind].append(_Fact(raw, key.replace("\n", " "), _fold(label[1]) if label else ""))

    for kind, headings, pattern in (("article", _ARTICLES, _ARTICLE), ("folio", _FOLIOS, _FOLIO)):
        for heading in headings.finditer(text):
            pos = heading.end()
            while value := pattern.match(text, pos):
                key = value[0].casefold()
                if kind == "article":
                    number = _fold(value[1]).lstrip("0")
                    key = _ORDINALS.get(number, number) + _fold(value[2] or value[3] or "")
                add(kind, *value.span(), key)
                if not heading[1] or not (sep := _NEXT.match(text, value.end())):
                    break
                pos = sep.end()
    for pattern in (_RESOLUTION, _STAMP_ABOVE):
        for resolution in pattern.finditer(text):
            add("resolution", *resolution.span(1), resolution[1].replace(".", ""))
    for date in _DATE.finditer(text):
        if date[1]:
            year, month, day = date.group(1, 2, 3)
        elif date[4]:
            day, month, year = date.group(4, 5, 6)
        else:
            day, year = date.group(7, 9)
            month = _MONTH.get(date[8].casefold())
            if month is None:
                continue
        day = day.replace(" ", "")
        add("date", *date.span(), f"{year}-{int(month)}-{int(day)}")
    for deadline in _DEADLINE.finditer(text):
        count = _fold(deadline[1]).replace("\n", " ")
        unit = _fold(deadline[2])
        if count.isdigit():
            count = count.lstrip("0") or "0"
        elif count not in _COUNTS:
            continue
        before = text[max(0, deadline.start() - 30):deadline.start()]
        if unit.startswith("año") and not re.search(r"\bplazo\b", before, re.I):
            continue
        # OCR can read an open circle bullet as zero in lists of form fields.
        if count == "0" and unit == "hora" and re.match(r"\s+de\b", text[deadline.end():], re.I):
            continue
        period = _fold(deadline[3] or "")
        add("deadline", *deadline.span(), f"{_COUNTS.get(count, count)}-{unit[0]}-{period[:3]}")
    for percent in _PERCENT.finditer(text):
        # Escaped spaces around a year in a URL can look like "202006%".
        # PDF line wrapping may introduce whitespace after the first %20.
        prefix = text[max(0, percent.start() - 40):percent.start()]
        following = text[percent.end():percent.end()+2]
        if (percent[0].endswith("%") and re.fullmatch(r"[\da-fA-F]{2}", following)
                and re.search(r"(?:%|%[\da-fA-F]{2}\s*|/[\w.-]*)$", prefix)):
            continue
        add("percent", *percent.span(), _number(percent[1]))
    for price in _AMOUNT.finditer(text):
        unit = _fold(price[2] or price[5])
        unit = _MONEY.get(unit, unit)
        value = (price[1] or "") + (price[3] or price[4])
        add("amount", *price.span(), unit + _number(value, unit))
    for start, end in _names(text):
        add("name", start, end, _fold(text[start:end]).replace(".", ""))
    return facts


def count_facts(source: str) -> int:
    """Count occurrences, including repeated values, on one page of prose."""
    return sum(map(len, _facts(source).values()))


def cell_facts(header: str, text: str) -> tuple[tuple[str, str], ...]:
    """Supply labels such as Folio or Nombre that are outside the cell itself."""
    facts = _facts(f"{header}: {text}")
    return tuple(sorted((kind, fact.key) for kind, values in facts.items() for fact in values))


def _unmatched(left: list[_Fact], right: list[_Fact]) -> list[str]:
    remaining = Counter(fact.key for fact in right)
    unmatched = []
    for fact in left:
        if remaining[fact.key]:
            remaining[fact.key] -= 1
        else:
            unmatched.append(fact.raw)
    return unmatched


def _unique_labels(facts: list[_Fact]) -> dict[str, _Fact]:
    counts = Counter(f.label for f in facts)
    return {f.label: f for f in facts if f.label and counts[f.label] == 1}


def _has_name(source: str, name: str) -> bool:
    text = _fold(_clean(source)).replace("\n", " ")
    return bool(re.search(rf"(?<!\w){re.escape(_fold(name))}(?!\w)", text))


def compare_text_with_count(primary: str, reference: str) -> tuple[list[Difference], int]:
    """Match each occurrence once, independent of paragraph order."""
    first, second = _facts(primary), _facts(reference)
    result = []
    for kind in dict.fromkeys([*first, *second]):
        a, b = first.get(kind, []), second.get(kind, [])
        # Stable labels can disambiguate swapped values. Other facts can move freely.
        left, right = _unique_labels(a), _unique_labels(b)
        labels = left.keys() & right.keys()
        for label, x in left.items():
            if label in labels and x.key != right[label].key:
                context = label if len(a) > 1 or len(b) > 1 else ""
                result.append(Difference(kind, x.raw, right[label].raw, context))
        a = [f for f in a if f.label not in labels]
        b = [f for f in b if f.label not in labels]
        for x, y in zip_longest(_unmatched(a, b), _unmatched(b, a), fillvalue=""):
            # If only the field label disappeared, the name itself was not omitted.
            if kind == "name" and (
                not first.get(kind) and _has_name(primary, y)
                or not second.get(kind) and _has_name(reference, x)
            ):
                continue
            result.append(Difference(kind, x, y))
    return result, sum(map(len, first.values())) + sum(not d.primary for d in result)


def compare_text(primary: str, reference: str) -> list[Difference]:
    return compare_text_with_count(primary, reference)[0]
