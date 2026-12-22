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


class Outline:
    """Scan consecutive pages and remember only heading positions for a second pass."""

    def __init__(self):
        self._previous: int | None = None
        self._group: list[_Heading] = []
        self._promotions: dict[int, list[int]] = {}

    def add(self, n: int, text: str) -> None:
        """Scan a page in PDF order. Selection gaps break the sequence."""
        protected = _PROTECTED.search(text)
        if protected or self._previous != n - 1:
            self.finish()
        self._previous = n
        if protected:
            return
        lines = text.splitlines(keepends=True)
        for i, line in enumerate(lines):
            heading = _heading(lines, n, i)
            if not heading:
                if line.startswith("#"):
                    self.finish()
                continue
            last = self._group[-1] if self._group else None
            if heading.number:
                if not last or last.letter != heading.letter or last.number + 1 != heading.number:
                    self._group.clear()
                    continue
            elif last and ord(heading.letter) != ord(last.letter) + 1:
                self.finish()
            self._group.append(heading)

    def finish(self) -> None:
        """Decide which lines in the pending sequence qualify as headings."""
        group, self._group = self._group, []
        # An isolated letter or a numbered run alone could be a list or exercise.
        # Require consecutive parent headings and evidence from numbered siblings.
        parents = sum(not h.number for h in group)
        branches = {h.letter for h in group if h.number >= 2}
        if parents < 3 or not branches:
            return
        if len(branches) < 2 and not any(h.mark == "## " for h in group):
            return
        for h in group:
            if h.mark == "## " or (h.number and h.letter not in branches):
                continue
            self._promotions.setdefault(h.page, []).append(h.index)

    def apply(self, n: int, text: str) -> str:
        """Apply the saved changes to the same section passed to add()."""
        positions = self._promotions.get(n)
        if not positions:
            return text
        lines = text.splitlines(keepends=True)
        for i in positions:
            line = lines[i]
            # A heading can be the final bullet of an otherwise ordinary list.
            newline = "\r\n" if line.endswith("\r\n") else "\n"
            gap = newline if i and lines[i - 1].strip() else ""
            lines[i] = gap + "## " + line.removeprefix("- ")
        return "".join(lines)


def format_outline(sections: dict[int, str]) -> dict[int, str]:
    """Keep all pages and wording. Never supply missing letters or title text."""
    outline = Outline()
    for n in sorted(sections):
        outline.add(n, sections[n])
    outline.finish()
    return {n: outline.apply(n, text) for n, text in sections.items()}
