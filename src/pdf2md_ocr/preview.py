"""Render local evidence and locate unique matches without guessing a PDF region."""

import re
import sys
from contextlib import closing
from difflib import SequenceMatcher
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from .confidence import AUDIT_LABELS


def _digital_box(text, position, value):
    with closing(text.search(value, match_whole_word=True)) as search:
        result = search.get_next()
        if not result or search.get_next():
            return None
    points = []
    for i in range(text.count_rects(*result)):
        x0, y0, x1, y1 = text.get_rect(i)
        points.extend([position.to_bitmap(x0, y0), position.to_bitmap(x1, y1)])
    if points:
        xs, ys = zip(*points)
        return [min(xs), min(ys), max(xs), max(ys)]


def _vision_lines(image):
    if sys.platform != "darwin":
        return []
    # Only locate disputed values. Never use this auxiliary pass to change
    # what either reading says or to assign a confidence level.
    try:
        from ocrmac.ocrmac import OCR

        return OCR(image, language_preference=["es-ES", "en-US"]).recognize()
    except (ImportError, RuntimeError, ValueError, OSError, AttributeError):
        return []


def _scan_box(lines, values, width, height):
    def compact(value):
        return re.sub(r"\W", "", value.casefold())

    candidates = []
    for line, _, (x, y, w, h) in lines:
        line = compact(line)
        for value in values:
            part = compact(value)
            if not part:
                continue
            # A single damaged character is common on a stamped date.
            if (part in line and (len(part) >= 4 or part == line)) or (
                len(part) >= 8 and any(c.isalpha() for c in part)
                and SequenceMatcher(None, part, line).ratio() >= .83
            ):
                candidates.append([round(x * width), round((1-y-h) * height),
                                   round((x+w) * width), round((1-y) * height)])
                break
    return candidates[0] if len(candidates) == 1 else None


def _locate(page, bitmap, image, items):
    position = bitmap.get_posconv(page)
    lines = None
    with closing(page.get_textpage()) as text:
        for item in items:
            if item["code"] not in AUDIT_LABELS:
                continue
            values = [v for v in (item["reference"], item["primary"]) if v]
            box = None
            if text.count_chars():
                boxes = [coords for v in values if (coords := _digital_box(text, position, v))]
                if boxes and all(coords == boxes[0] for coords in boxes):
                    box = boxes[0]
            else:
                if lines is None:
                    lines = _vision_lines(image)
                box = _scan_box(lines, values, *image.size)
            if box and 0 <= box[0] < box[2] <= image.width and 0 <= box[1] < box[3] <= image.height:
                item["box"] = box


def render_page(doc, number, items, folder):
    """Keep only one bitmap in memory and share repeated page images on disk."""
    with closing(doc[number - 1]) as page:
        scale = min(2, 2048 / max(page.get_size()))
        with closing(page.render(scale=scale, draw_annots=True)) as bitmap:
            image = bitmap.to_pil().convert("RGB")
            _locate(page, bitmap, image, items)
            # Bind decisions to the visible source, even in scans without text.
            stamp = sha256(image.tobytes()).hexdigest()
            target = folder / f"{stamp}.jpg"
            if not target.is_file():
                folder.mkdir(parents=True, exist_ok=True)
                with TemporaryDirectory(dir=folder) as tmp:
                    temp = Path(tmp) / target.name
                    image.save(temp, quality=86)
                    temp.replace(target)
            return stamp, list(image.size)
