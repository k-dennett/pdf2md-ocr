"""Keep numbered captions that the OCR misplaced or assigned to page margins."""

import re


_LABEL = r"(?:figura|figure|tabla|table)[ \t]+(?:n(?:o\.?|\.?[°º]?)[ \t]*)?\d{1,4}\b"
_CAPTION = re.compile(rf"{_LABEL}[.:—-][ \t]+[^<>\[\]|*`_\n]{{3,180}}", re.I)
_EXISTING = re.compile(rf"^[ \t#*_]*{_LABEL}", re.I | re.M)
_PICTURE = re.compile(r"!\[[^\]\n]*\]\(data:image/[^)\n]+\)|<!-- image -->")
_TABLE = re.compile(r"\|[^\n]*\|[ \t]*\n\|(?:[ \t:]*-+[ \t:]*\|)+[ \t]*(?:\n|$)")


def restore_caption(
    markdown: str, margins: list[str], *, backups: int = 0, first_text: str = ""
) -> str:
    """Restore only a single plain caption with an unambiguous visual on this page."""
    captions = [line.strip() for line in margins if _CAPTION.fullmatch(line.strip())]
    first_text = first_text.strip()
    first_is_caption = bool(_CAPTION.fullmatch(first_text))
    if not first_is_caption and not captions:
        return markdown
    if len(captions) > 1 or "```" in markdown or "~~~" in markdown:
        return markdown
    blocks = markdown.split("\n\n")
    pictures = [i for i, block in enumerate(blocks) if _PICTURE.fullmatch(block.strip())]
    tables = [i for i, block in enumerate(blocks) if _TABLE.match(block.strip())]
    # A table and its adjacent backup scan represent the same visual.
    if backups == 1 and len(tables) == len(pictures) == 1 and abs(tables[0] - pictures[0]) == 1:
        target = min(tables[0], pictures[0])
    elif len(pictures) + len(tables) == 1:
        target = (pictures or tables)[0]
    else:
        return markdown
    existing = _EXISTING.findall(markdown)
    if first_is_caption:
        # Only the position on the page establishes that the caption precedes
        # the form's labels, which are sometimes separate text blocks.
        if captions and captions[0] != first_text:
            return markdown
        occupied = [i for i, block in enumerate(blocks) if block.strip()]
        target = occupied[0]
        if existing:
            if len(existing) != 1 or blocks[occupied[-1]].strip() != first_text:
                return markdown
            blocks.insert(target, blocks.pop(occupied[-1]))
            return "\n\n".join(blocks)
    if existing or not captions:
        return markdown
    blocks.insert(target, captions[0])
    return "\n\n".join(blocks)
