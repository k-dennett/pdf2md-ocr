"""Recover missing text without replacing readable paragraphs or embedded pictures."""

import re
import unicodedata

from pdf2md_ocr.critical import keep_first
from pdf2md_ocr.quality import readable
from pdf2md_ocr.reports import PageReview
from pdf2md_ocr.review import RenderedDocument, markdown_counts


_TEXT_LOSS = {
    "sparse", "repetition", "truncated", "uncovered", "parse_loss", "export_loss",
}
_UNRELIABLE = _TEXT_LOSS | {
    "unusual_characters", "black", "blank", "missing", "invalid", "image_count", "column",
}
_IMAGE = re.compile(r"!\[[^\]\n]*\]\(data:image/[^)\n]+\)|<!-- image -->")
_TABLE = re.compile(r"(?m)^\s*\|(?:[ \t:]*-+[ \t:]*\|)+[ \t]*$")
_REASONS = {
    "repetition": "Texto repetido",
    "truncated": "Lectura interrumpida",
    "sparse": "Texto escaso",
    "uncovered": "Zona sin reconocer",
    "parse_loss": "Posible pérdida de texto",
    "export_loss": "Posible pérdida de texto",
    "excluded_header_footer": "Posible texto omitido junto a una imagen",
}


def needs_retry(page: PageReview, *, expanded=False) -> bool:
    # A successfully rescued grid or an omitted running header alone is not
    # evidence that a second model will improve the body of the page.
    return bool(_TEXT_LOSS.intersection(page.issues)) or (
        (expanded or "edges" in page.issues) and "excluded_header_footer" in page.issues
    )


def _tokens(text):
    return re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", readable(text)).casefold())


def _words(text):
    return {word for word in _tokens(text) if len(word) > 1 and word.isalpha()}


def _blocks(text):
    return re.split(r"\n[ \t]*\n+", text.strip())


def _visual(block):
    return bool(_IMAGE.search(block) or _TABLE.search(block))


def _additions(original, other, matching_form):
    """Align complete paragraph boundaries, never splice fragments of sentences."""
    before = _blocks(original)
    after = _blocks(other)
    anchors = [_tokens(block) for block in before if not _visual(block)]
    tokens = [_tokens(block) if not _visual(block) else [] for block in after]
    prefix, suffix = [], []
    if anchors:
        # Match several words at a unique boundary in the second reading.
        start = anchors[0][:10]
        end = anchors[-1][-10:]
        starts = [i for i, t in enumerate(tokens) if t[:len(start)] == start]
        ends = [i for i, t in enumerate(tokens) if t[-len(end):] == end]
        if len(start) >= 6 and len(starts) == 1:
            prefix = after[:starts[0]]
        if len(end) >= 6 and len(ends) == 1:
            suffix = after[ends[0] + 1:]
            # If the original ends in an image, skip the matching image in
            # the second reading. Only prose after it is new.
            if _visual(before[-1]) and suffix and _visual(suffix[0]):
                suffix = suffix[1:]
    # A broken table can leave just its labels and a crop. Never import
    # the second model's table or a second copy of that image.
    if matching_form and _visual(before[-1]) and len(_words(original)) < 16:
        visuals = [i for i, block in enumerate(after) if _visual(block)]
        if len(visuals) == 1:
            suffix = after[visuals[0] + 1:]

    prior = _words(original)

    def new_text(blocks):
        if any(_visual(block) for block in blocks):
            return ""
        fresh = [block for block in blocks if _tokens(block) not in anchors]
        extra = "\n\n".join(fresh)
        if len(_words(extra) - prior) < 12:
            return ""
        # Paragraph breaks may change between models. Avoid copying a
        # passage that is already present as part of another paragraph.
        previous = " ".join(_tokens(original))
        words = _tokens(extra)
        if any(" ".join(words[i:i + 10]) in previous for i in range(len(words) - 9)):
            return ""
        return extra

    return new_text(prefix), new_text(suffix)


def _restore_visuals(original, candidate, page):
    """Only a blank page or a page consisting of a single loop reaches here."""
    pictures = _IMAGE.findall(original)
    if not pictures:
        return candidate
    if len(pictures) != 1:
        return None
    if len(_IMAGE.findall(candidate)) == 1:
        return _IMAGE.sub(lambda match: pictures[0], candidate)
    if _IMAGE.search(candidate):
        return None
    blocks = _blocks(candidate)
    tables = [i for i, block in enumerate(blocks) if _TABLE.search(block)]
    if len(tables) == 1 and "backup" in page.issues:
        # The first OCR missed a form. Keep the actual scan in its place.
        lines = blocks[tables[0]].splitlines()
        if not all(line.strip().startswith("|") for line in lines):
            return None
        blocks[tables[0]] = pictures[0]
    elif not tables:
        blocks.insert(0, pictures[0])
    else:
        return None
    return "\n\n".join(blocks)


def recover_text(
    original: str, page: PageReview, candidate: str, other: PageReview, *, matching_form=False
):
    """Return an improvement and its description, or leave the page untouched."""
    if other.number != page.number or _UNRELIABLE.intersection(other.issues):
        return None
    # Counts alone can favour hallucinated tables, long loops or boilerplate.
    # Require new vocabulary in paragraphs outside tables and figures.
    prose = "\n".join(b for b in _blocks(candidate) if not _visual(b))
    if len(_words(prose) - _words(original)) < 12:
        return None
    visible = [s.strip() for s in readable(original).splitlines() if s.strip()]
    loop = "repetition" in page.issues and len(set(visible)) == 1
    if not visible or loop:
        restored = _restore_visuals(original, candidate, page)
        if restored:
            return restored, "Se recuperó el texto con la segunda lectura.", _TEXT_LOSS
        return None
    prefix, suffix = _additions(original, candidate, matching_form)
    if not prefix and not suffix:
        return None
    if prefix and suffix:
        return None  # The ordering of multiple gaps is uncertain.
    location = "al inicio" if prefix else "al final"
    return (
        "\n\n".join(s for s in (prefix, original.strip("\n"), suffix) if s),
        f"Se recuperó texto {location} de la página.",
        {"uncovered"},
    )


def _margins_recovered(margins, number, section):
    """Require every non-pagination line, including numbers and URLs, in full."""
    def normalized(line):
        return " ".join(unicodedata.normalize("NFC", line).split())

    expected = {
        normalized(line) for block in margins for line in block.splitlines()
        if line.strip() and line.strip() != str(number)
    }
    return bool(expected) and expected.issubset(normalized(line) for line in section.splitlines())


def apply_retry(doc: RenderedDocument, page: PageReview, candidate: RenderedDocument):
    reason = next(label for code, label in _REASONS.items() if code in page.issues)
    page.retry = f"{reason}. Se conservó la primera lectura por falta de una mejora clara."
    if doc.sections is None or candidate.sections is None or len(candidate.pages) != 1:
        return
    original = doc.sections.get(page.number, "")
    other = candidate.pages[0]
    alternative = candidate.sections.get(page.number, "").strip("\n")
    if other.number != page.number:
        return
    # If the OCR stopped at a grid, compare the locations of the two crops
    # in page coordinates. There may be no matching paragraphs to align.
    a = doc.picture_boxes.get(page.number)
    b = candidate.picture_boxes.get(page.number)
    matching_form = (
        "truncated" in page.issues and "backup" in page.issues and a is not None
        and b is not None and a.intersection_over_union(b) >= 0.8
    )
    change = recover_text(original, page, alternative, other, matching_form=matching_form)
    if keep_first(page, original, alternative, additions=bool(change)):
        page.retry = f"{reason}. {page.warnings[-1]}"
        return
    if not change:
        return
    section, description, resolved = change
    if _IMAGE.findall(original) != _IMAGE.findall(section) and page.images:
        return
    pending = {
        code: message for code, message in zip(page.issues, page.warnings)
        if code not in resolved
    }
    if "excluded_header_footer" in pending and _margins_recovered(
        doc.omitted_margins.get(page.number, ()), page.number, section
    ):
        del pending["excluded_header_footer"]
        description += " Se confirmó el texto del margen en el Markdown."
    if not page.images:
        pending.update(zip(other.issues, other.warnings))
    page.exported, page.images, page.tables = markdown_counts(section)
    doc.recovered[page.number] = section
    page.retry = f"{reason}. {description}"
    page.issues, page.warnings = list(pending), list(pending.values())
