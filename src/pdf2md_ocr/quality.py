"""Conservative page-level checks. Never edit OCR output or quote it in warnings."""

import re
import unicodedata
from collections import Counter
from html import unescape
from itertools import groupby


# Unlimited-OCR 2 introduces each block with its label, optional heading level
# and page coordinates. Only remove coordinates in this prefix, not citations.
_BLOCK = re.compile(
    r"<BLOCK>\s*[a-zA-Z_]+(?:\s*(?:</?LEVEL\d*[>}]?|\[[-\d\s,，]+\])){0,2}\s*(?:<FORK>)?"
)
_IMAGE = re.compile(r"(?:!\[[^\[\]\n]*\]\()?data:image/[^)\n]*\)?", re.IGNORECASE)
_TAG = re.compile(r"<[/!a-zA-Z|｜][^<>\n]*>")
_WORDS = re.compile(r"[^\W\d_]{2,}")
# HTML permits implicit closing tags on cells and rows. DocTags location
# tokens and Unlimited-OCR layout markers do not need a closing tag either.
_PAIRED = re.compile(
    r"<(/?)(table|otsl|text|picture|inline|caption|page_header|page_footer|"
    r"section_header_level_\d+|footnote|list_item|doctag)\b[^<>]*>",
    re.IGNORECASE,
)


def readable(text: str) -> str:
    return unescape(_TAG.sub(" ", _IMAGE.sub("", text)))


def plain_prediction(raw: str) -> str:
    """Expose readable prediction text, including text in unfinished blocks."""
    text = _BLOCK.sub("\n", raw)
    text = re.sub(r"</(?:text|caption|list_item|tr)>|<nl>", "\n", text)
    text = readable(text)
    return "\n".join(" ".join(line.split()) for line in text.splitlines() if line.strip())


def _unfinished(raw: str) -> bool:
    if re.search(r"</?[a-zA-Z][^<>\n]*$", raw.rstrip()):
        return True
    # A box cut short in an Unlimited-OCR block can lose the entire block.
    if re.search(r"<BLOCK>\w+(?:<LEVEL\d+>)?\[[-\d\s,，]*$", raw):
        return True
    balance = Counter()
    for closing, name in _PAIRED.findall(raw):
        balance[name.lower()] += -1 if closing else 1
    return any(count > 0 for count in balance.values())


def _repeated_lines(markdown: str) -> int:
    lines = (" ".join(line.split()) for line in markdown.splitlines() if line.strip())
    longest = 0
    for line, run in groupby(lines):
        # Blank form fields and repeated rows in a register are often intentional.
        if "|" in line or "___" in line or not any(c.isalnum() for c in line):
            continue
        longest = max(longest, sum(1 for _ in run))
    return longest


def _words(text: str) -> set[str]:
    # Count distinct words to ignore formatting, merged cells and repeated labels.
    return set(_WORDS.findall(unicodedata.normalize("NFC", text).casefold()))


def _lost_text(before: set[str], after: set[str]) -> bool:
    missing = len(before - after)
    return missing >= 12 or (missing >= 5 and missing >= len(before) / 2)


def _detached_amounts(text: str) -> bool:
    """Spot column-wise OCR: three short labels, then three isolated prices."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    amount = re.compile(r"(?:[$€£¥]|CLP|USD|EUR)\s*\d[\d.,]*")
    for i in range(3, len(lines) - 2):
        if not all(amount.fullmatch(line) for line in lines[i:i + 3]):
            continue
        labels = lines[i - 3:i]
        if all(len(line) <= 60 and line[0].isalpha() and not re.search(r"[\d|]", line) for line in labels):
            return True
    return False


def assess_text(
    *,
    raw: str | None,
    body: str,
    markdown: str,
    furniture: str,
    has_visual: bool,
    page_has_ink: bool | None,
    stop_reason: str | None,
    num_tokens: int | None,
    token_limit: int | None,
) -> list[tuple[str, str]]:
    """Compare the model response, Docling content and exported page, in order."""
    issues = []
    visible = readable(markdown)
    if _detached_amounts(visible):
        issues.append((
            "detached_amounts",
            "Los importes aparecen separados de sus rótulos. Comprueba cada fila en el PDF.",
        ))
    repeats = _repeated_lines(visible)
    stopped_loop = stop_reason == "stop_sequence" and repeats >= 12
    if stopped_loop:
        issues.append(("repetition", f"Se detuvo la lectura tras repetir una línea {repeats} veces."))
    elif repeats >= 12:
        issues.append(("repetition", f"Una línea se repite {repeats} veces seguidas."))

    # MLX may return an unspecified reason even when it reached the token limit.
    at_limit = (
        stop_reason in (None, "unspecified")
        and isinstance(token_limit, int)
        and token_limit > 0
        and num_tokens is not None
        and num_tokens >= token_limit
    )
    if stop_reason in ("length", "max_tokens", "content_filter", "inference_error") or at_limit:
        issues.append(("truncated", "La respuesta del modelo podría estar incompleta."))
    elif stop_reason == "stop_sequence" and not stopped_loop:
        issues.append(("truncated", "La lectura se detuvo antes de completar la página."))
    elif not stopped_loop and raw and _unfinished(raw):
        issues.append(
            ("truncated", "La respuesta del modelo contiene al menos una etiqueta sin cerrar.")
        )

    body_words = _words(readable(body))
    margins = _words(readable(furniture))
    final = _words(visible)
    if raw and _lost_text(_words(plain_prediction(raw)), body_words | margins):
        issues.append(("parse_loss", "Docling podría haber omitido parte del texto del modelo."))
    if _lost_text(body_words, final):
        issues.append(("export_loss", "El Markdown podría omitir parte del texto de Docling."))
    # A caption may contain only words already found elsewhere in the body.
    # Check the phrase as well, ignoring isolated page numbers.
    phrases = [" ".join(_WORDS.findall(line.casefold())) for line in furniture.splitlines()]
    final_phrase = " ".join(_WORDS.findall(visible.casefold()))
    if _lost_text(margins, final) or any(
        len(phrase.split()) >= 4 and phrase not in final_phrase for phrase in phrases
    ):
        issues.append(
            (
                "excluded_header_footer",
                "Posible encabezado o pie omitido. Revisa el PDF o prueba --include-margins.",
            )
        )

    if page_has_ink is True and not has_visual and sum(c.isalnum() for c in visible) < 20:
        issues.append(
            (
                "sparse",
                "La página tiene contenido visible y muy poco texto en el Markdown.",
            )
        )
    if "\ufffd" in visible or len(re.findall(r"(?<=[^\W\d_])[Ææœ]", visible)) >= 2:
        issues.append(
            (
                "unusual_characters",
                "Aparecen caracteres poco habituales. Revisa tildes y eñes.",
            )
        )
    return issues
