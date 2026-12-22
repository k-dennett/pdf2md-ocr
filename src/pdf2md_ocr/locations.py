"""Locate evidence on the visible, rotated PDF page. Never choose the first of several matches."""

import base64
import io
import re
import unicodedata
from contextlib import closing

import pypdfium2 as pdfium
from PIL import Image, ImageChops, ImageStat

from .images import _visible_rgb


def location(method="unlocated", box=None):
    return {"location": method, "bbox": box}


def union(boxes):
    return [fn(coords) for fn, coords in zip((min, min, max, max), zip(*boxes))]


def _normalized(page, rect):
    left, bottom, right, top = page.get_bbox()
    if right <= left or top <= bottom:
        return None
    x0, y0, x1, y1 = rect
    a, b = (x0-left)/(right-left), (top-y1)/(top-bottom)
    c, d = (x1-left)/(right-left), (top-y0)/(top-bottom)
    for _ in range(page.get_rotation() // 90):
        a, b, c, d = 1-d, a, 1-b, c
    box = [round(max(0., min(1., v)), 6) for v in (a, b, c, d)]
    if box[0] < box[2] and box[1] < box[3]:
        return box


def _fold(chars):
    """Keep PDFium character indices even for ligatures and generated line breaks."""
    text, indices = [], []
    for i, ch in enumerate(chars):
        if ch in ("\u00ad", "\u200b", "\x00"):
            continue
        if ch.isspace():
            if text and text[-1] != " ":
                text.append(" ")
                indices.append(i)
            continue
        if ch in "−–‐‑":
            ch = "-"
        for letter in unicodedata.normalize("NFKC", ch).casefold():
            text.append(letter)
            indices.append(i)
    return "".join(text).rstrip(), indices


class PageLocator:
    def __init__(self, page, text):
        self.page = page
        self.text = text
        self.string, self.indices = _fold(
            chr(pdfium.raw.FPDFText_GetUnicode(text, i)) for i in range(text.count_chars())
        )
        self.scan = None

    def _matches(self, needle):
        if not needle:
            return
        pos = self.string.find(needle)
        while pos >= 0:
            end = pos + len(needle)
            left, right = self.string[max(0, pos-2):pos], self.string[end:end+2]
            # A quantity inside a longer number, date or identifier is not a cell.
            if not ((needle[0].isalnum() and left[-1:].isalnum())
                    or (needle[-1].isalnum() and right[:1].isalnum())
                    or (needle[0].isdigit() and re.fullmatch(r"\d[.,:/-]", left))
                    or (needle[-1].isdigit() and re.fullmatch(r"[.,:/-]\d", right))):
                yield pos
            pos = self.string.find(needle, pos+1)

    def _region(self, pos, length):
        first = self.indices[pos]
        count = self.indices[pos + length - 1] - first + 1
        boxes = []
        for i in range(self.text.count_rects(first, count)):
            box = _normalized(self.page, self.text.get_rect(i))
            if box:
                boxes.append(box)
        return location("pdf_text", union(boxes)) if boxes else location()

    def locate(self, value):
        needle = _fold(value.strip())[0]
        matches = self._matches(needle)
        start = next(matches, None)
        if start is None:
            return location()
        if next(matches, None) is not None:
            return location("ambiguous")
        return self._region(start, len(needle))

    def row(self, values):
        """Repeated numbers can be disambiguated only by a unique complete row."""
        terms = [_fold(value.strip())[0] for value in values]
        matches = self._matches(" ".join(terms))
        start = next(matches, None)
        if all(terms) and start is not None and next(matches, None) is None:
            result = []
            for term in terms:
                result.append(self._region(start, len(term)))
                start += len(term) + 1
        else:
            result = [self.locate(v) for v in values]
        # Reading order in a PDF can run down columns. Avoid attributing a
        # page number, or an isolated occurrence in prose, to a numeric cell.
        boxes = [item["bbox"] for item in result]
        for i, box in enumerate(boxes):
            if not box or len(terms) == 1:
                continue
            peers = [other for j, other in enumerate(boxes) if j != i and other and other != box]
            if not peers and len(terms[i]) > 4 and any(c.isalpha() for c in terms[i]):
                continue
            if not any(max(box[1], peer[1]) <= min(box[3], peer[3]) + .005 for peer in peers):
                result[i] = location("ambiguous")
        return result

    def figure(self, markup):
        prefix = re.search(r"\]\(data:image/(?:png|jpeg);base64,", markup, re.I)
        if not prefix:
            return location()
        try:
            payload = markup[prefix.end():-1]
            with Image.open(io.BytesIO(base64.b64decode(payload, validate=True)), formats=("PNG", "JPEG")) as source:
                if source.width * source.height > 16_000_000:
                    return location()
                image = _visible_rgb(source).copy()
        except (ValueError, OSError, Image.DecompressionBombError):
            return location()
        if min(image.size) < 8 or max(ImageStat.Stat(image).stddev) < 5:
            return location()
        matches = []
        for obj in self.page.get_objects(filter=[pdfium.raw.FPDF_PAGEOBJ_IMAGE]):
            if obj.get_px_size() != image.size:
                continue
            native = obj.get_bitmap()
            diff = ImageChops.difference(_visible_rgb(native.to_pil()), image)
            if max(ImageStat.Stat(diff).rms) <= 10:
                box = _normalized(self.page, obj.get_bounds())
                if box:
                    matches.append(box)
        if len(matches) > 1:
            return location("ambiguous")
        if matches:
            return location("pdf_image", matches[0])
        return self._crop(image)

    def _crop(self, image):
        # The converter renders crops at two pixels per PDF point.
        import cv2
        import numpy as np

        if max(self.page.get_size()) > 2048:
            return location()
        if self.scan is None:
            with closing(self.page.render(scale=2)) as bitmap:
                self.scan = np.array(bitmap.to_pil().convert("L"))
        h, w = self.scan.shape
        iw, ih = image.size
        if iw > w or ih > h:
            return location()
        part = np.array(image.convert("L"))
        if part.std() < 5:
            return location()
        scores = cv2.matchTemplate(self.scan, part, cv2.TM_CCOEFF_NORMED)
        _, score, _, (x, y) = cv2.minMaxLoc(scores)
        if score < .94:
            return location()
        # Suppress only nearby offsets belonging to the same peak.
        scores[max(0, y-ih//4):y+ih//4+1, max(0, x-iw//4):x+iw//4+1] = -1
        if scores.max() > score - .06:
            return location("ambiguous")
        return location("crop", [round(n, 6) for n in (x/w, y/h, (x+iw)/w, (y+ih)/h)])
