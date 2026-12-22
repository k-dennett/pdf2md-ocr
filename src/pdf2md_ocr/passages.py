"""Flag missing prose conservatively, without treating a reflow as a loss."""

import re
import unicodedata
from collections import Counter
from itertools import pairwise

from .critical import visible
from .critical_tables import split_tables
from .critical_types import Difference


def _words(text):
    text = unicodedata.normalize("NFC", text).casefold().translate(str.maketrans("áéíóúü", "aeiouu"))
    text = re.sub(r"(?<=\w)-\s*\n\s*(?=\w)", "", text.replace("\xad", ""))
    return re.findall(r"[^\W_]+", text)


def _passages(text):
    # PDF text often has line breaks but no paragraph boundaries. Keep a
    # sentence intact across wraps. Ignore short labels, lists and tables.
    prose, _ = split_tables(visible(text))
    for part in re.split(r"\n\s*\n|(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÑ¿¡])", prose):
        words = _words(part)
        if len(words) >= 12 and sum(w.isalpha() and len(w) >= 4 for w in set(words)) >= 5:
            yield words, " ".join(part.split())


def passage_gaps(primary, references):
    """Yield page and evidence for omissions or unique moves within the selection."""
    readings = {n: _words(visible(text)) for n, text in primary.items()}
    haystacks = {n: " " + " ".join(words) + " " for n, words in readings.items()}
    candidates = {n: list(_passages(text)) for n, text in references.items()}
    occurrences = Counter(tuple(words) for parts in candidates.values() for words, _ in parts)
    for n, parts in candidates.items():
        present = set(readings[n])
        pairs = set(pairwise(readings[n]))
        for words, raw in parts:
            if occurrences[tuple(words)] > 1:
                continue
            # Prefer silence over false positives due to OCR spelling errors,
            # layout changes or altered punctuation.
            if sum(pair in pairs for pair in pairwise(words)) >= (len(words) - 1) * .3:
                continue
            terms = {w for w in words if len(w) >= 4}
            if len(terms & present) >= len(terms) * .6:
                continue
            needle = " " + " ".join(words) + " "
            matches = [p for p, text in haystacks.items() if p != n and needle in text]
            excerpt = raw if len(raw) <= 350 else raw[:349] + "…"
            if len(matches) == 1 and needle not in " " + " ".join(_words(references.get(matches[0], ""))) + " ":
                yield n, Difference("moved", "", excerpt, f"Encontrado en la página {matches[0]} del Markdown")
            else:
                yield n, Difference("omitted", "", excerpt, "Sin coincidencia en la página de origen")
