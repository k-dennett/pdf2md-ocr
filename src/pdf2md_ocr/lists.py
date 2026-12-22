"""Repair only repeated, unambiguous patterns in flat OCR lists."""

import re
from collections.abc import Iterator
from itertools import pairwise


def _blocks(lines: list[str]) -> Iterator[list[int]]:
    # Avoid interpreting examples in code or raw HTML as document lists.
    if any(re.match(r"\s*(?:```|~~~|<\w|<!--(?!.*-->))", line) for line in lines):
        return
    items = []
    flat = True
    for i, line in enumerate([*lines, "\0"]):
        if not line.strip():
            continue
        if line.startswith("- "):
            items.append(i)
        elif line[0].isspace():
            flat = False
        else:
            # Avoid a lazy continuation of the last item or a nested list.
            if (
                flat
                and len(items) >= 2
                and (i == len(lines) or not lines[i - 1].strip())
            ):
                yield items
            items = []
            flat = True


def _children(items: list[str], *, continuation: bool = False) -> list[int]:
    """Require repeated labels, each followed by two or more plain bullets."""
    if any(not s[:1].isalpha() or "|" in s or re.match(r"\w+[.)] ", s) for s in items):
        return []
    labels = [i for i, s in enumerate(items) if s.endswith(":")]
    if not labels or (not continuation and (labels[0] != 0 or len(labels) < 2)):
        return []
    ranges = list(pairwise([*labels, len(items)]))
    if any(end - start < 3 for start, end in ranges):
        return []
    return [i for start, end in ranges for i in range(start + 1, end)]


def _previous_groups(previous: str) -> bool:
    lines = previous.splitlines()
    blocks = list(_blocks(lines))
    if not blocks:
        return False
    last = blocks[-1]
    # A footnote and its URL can follow the final list, but not a new section.
    tail = [s for s in lines[last[-1] + 1 :] if s.strip()]
    if any(not re.match(r"(?:\d|\$\s*\^|https?://)", s) for s in tail):
        return False
    return bool(_children([lines[i][2:].rstrip() for i in last]))


def format_lists(markdown: str, *, previous: str = "") -> str:
    """Restore hierarchy without moving text across pages or renumbering items."""
    lines = markdown.splitlines(keepends=True)
    for block in _blocks(lines):
        # Remove doubled bullets only if the whole list has the same defect.
        marker = lines[block[0]][:4]
        if marker in ("- · ", "- • ", "- - ") and all(
            lines[i].startswith(marker) and lines[i][4:5].isalpha() for i in block
        ):
            for i in block:
                lines[i] = "- " + lines[i][4:]

        items = [lines[i][2:].rstrip() for i in block]
        # At a page break leave orphaned bullets at the top level. Indenting
        # those would create a code block without a parent on the same page.
        continuation = block[0] == 0 and _previous_groups(previous)
        for child in _children(items, continuation=continuation):
            i = block[child]
            lines[i] = "    " + lines[i]
    return "".join(lines)
