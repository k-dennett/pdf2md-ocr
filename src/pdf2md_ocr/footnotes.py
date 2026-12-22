"""Restore paired OCR footnotes within one page of Markdown."""

import re
from collections import defaultdict


_SUPERSCRIPT = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
_LABEL = r"(?P<plain>[1-9][0-9]{0,2})|\$ *\^\{(?P<math>[1-9][0-9]{0,2})\} *\$"
_NOTE = re.compile(rf"^(?:{_LABEL}) +(?=[A-ZÁÉÍÓÚÜÑ][^\W\d_])")
# Plain OCR labels must be separated from both the text and punctuation.
# A LaTeX superscript carries its own signal, so allow tighter spacing.
_CALL = re.compile(
    rf"\b(?P<word>[^\W\d_]{{3,}}|\d+[.,]\d+)(?P<marker> +(?:{_LABEL})(?(plain) +| *))"
    r"(?=[.,;:!?](?:\s|$))"
)
_REFERENCE = re.compile(
    r"(?:art|art[ií]culo|ley|decreto|resoluci[oó]n|circular|numeral|inciso|"
    r"secci[oó]n|apartado|n[uú]mero|cap[ií]tulo|p[aá]gina|anexo|tabla|figura|"
    r"law|article|section|chapter|page|table|annex|figure)(?:e?s)?",
    re.IGNORECASE,
)
_PROTECTED = re.compile(r"^(?:\s|#|>)|[|`<>\[\]]|://")


def format_footnotes(markdown: str) -> str:
    """Only style unique call/note pairs. Leave missing or ambiguous numbers intact."""
    if re.search(r"(?m)^ *(```|~~~|<!-- Página )", markdown):
        return markdown
    lines = markdown.splitlines(keepends=True)
    notes = {}
    # Docling emits notes in a trailing block, sometimes with a URL on its own line.
    for index in reversed(range(len(lines))):
        line = lines[index]
        if not line.strip() or line.startswith(("https://", "http://")):
            continue
        note = _NOTE.match(line)
        if not note or "|" in line or not line.rstrip().endswith((".", ":", "?", "!")):
            break
        if len(line[note.end() :].split(maxsplit=1)) < 2:
            break
        number = note["plain"] or note["math"]
        if number in notes:
            return markdown
        notes[number] = (index, note)
    if not notes:
        return markdown

    calls = defaultdict(list)
    first_note = min(index for index, _ in notes.values())
    for index in range(first_note):
        line = lines[index]
        if _PROTECTED.search(line):
            continue
        for call in _CALL.finditer(line):
            number = call["plain"] or call["math"]
            if number not in notes:
                continue
            if _REFERENCE.fullmatch(call["word"]):
                continue
            if call["math"] and call["word"][0].isdigit():
                continue  # Possible exponent.
            calls[number].append((index, call))

    edits = defaultdict(list)
    for number, matches in calls.items():
        note_line, note = notes[number]
        if len(matches) != 1 or matches[0][1]["math"] != note["math"]:
            continue
        line, call = matches[0]
        label = number.translate(_SUPERSCRIPT)
        edits[line].append((call.start("marker"), call.end(), label))
        edits[note_line].append((0, note.end(), label + " "))
    for index, changes in edits.items():
        for start, end, label in sorted(changes, reverse=True):
            lines[index] = lines[index][:start] + label + lines[index][end:]
    return "".join(lines)
