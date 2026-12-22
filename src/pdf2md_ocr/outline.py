"""Restore heading marks only where an existing lettered outline is consistent."""

import re
from dataclasses import dataclass


_LABEL = re.compile(
    r"(?P<mark>## |- )?(?P<letter>[a-zA-Z])\.(?:(?P<number>[1-9]\d?)\.)? "
    r"(?P<title>[^|`\[\]<>*#\r\n]{4,150})"
)
_PROTECTED = re.compile(r"(?m)^[ \t]*(?:`{3}|~~~|<\w|<!--(?!.*-->))")


@dataclass(frozen=True)
class _Heading:
    page: int
    index: int
    letter: str
    number: int
    mark: str


def _heading(lines, page, i):
    match = _LABEL.fullmatch(lines[i].rstrip("\r\n"))
    if not match or i + 2 >= len(lines):
        return None
    # Require a separate paragraph. An introductory list of the very same
    # titles (even a loose list with blank lines) must remain a list.
    if lines[i + 1].strip() or not lines[i + 2][:1].isalpha():
        return None
    mark = match["mark"] or ""
    if i and lines[i - 1].strip():
        if mark != "- " or not lines[i - 1].startswith("- ") or _LABEL.match(lines[i - 1]):
            return None
    title = match["title"]
    if not title[0].isupper():
        return None
    number = int(match["number"] or 0)
    if not number:
        letters = [c for c in title if c.isalpha()]
        if len(letters) < 6 or sum(c.isupper() for c in letters) < 0.8 * len(letters):
            return None
    return _Heading(page, i, match["letter"].lower(), number, mark)


def _promote(pages, group):
    # An isolated letter or a numbered run alone could be a list or exercise.
    # Require consecutive parent headings and evidence from numbered siblings.
    parents = [h for h in group if not h.number]
    branches = {h.letter for h in group if h.number >= 2}
    if len(parents) < 3 or not branches:
        return
    if len(branches) < 2 and not any(h.mark == "## " for h in group):
        return
    for h in group:
        if h.mark == "## " or (h.number and h.letter not in branches):
            continue
        lines = pages[h.page]
        line = lines[h.index]
        # A heading can be the final bullet of an otherwise ordinary list.
        newline = "\r\n" if line.endswith("\r\n") else "\n"
        gap = newline if h.index and lines[h.index - 1].strip() else ""
        lines[h.index] = gap + "## " + line.removeprefix("- ")


def format_outline(sections: dict[int, str]) -> dict[int, str]:
    """Keep all pages and wording. Never supply missing letters or title text."""
    pages = {n: text.splitlines(keepends=True) for n, text in sections.items()}
    group = []
    previous = None
    for n in sorted(pages):
        protected = _PROTECTED.search(sections[n])
        if protected or previous != n - 1:
            _promote(pages, group)
            group = []
        previous = n
        if protected:
            continue
        for i, line in enumerate(pages[n]):
            heading = _heading(pages[n], n, i)
            if not heading:
                if line.startswith("#"):
                    _promote(pages, group)
                    group = []
                continue
            if heading.number:
                if not group or group[-1].letter != heading.letter or group[-1].number + 1 != heading.number:
                    group = []
                    continue
            elif group and ord(heading.letter) != ord(group[-1].letter) + 1:
                _promote(pages, group)
                group = []
            group.append(heading)
    _promote(pages, group)
    return {n: "".join(lines) for n, lines in pages.items()}
