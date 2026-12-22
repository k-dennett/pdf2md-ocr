"""Picture extraction and validation for the Markdown with embedded images."""

from math import ceil, floor, isfinite
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from PIL import Image


def generate_picture_images(include_images: bool, model: str) -> bool:
    """Ask the pipeline for a crop only if its parser hasn't made one."""
    # In Docling 2.150 DocTags already crops from the rendered page in pixels.
    # The optional second crop treats these as PDF points and scales them again.
    # Unlimited-OCR 2 does return PDF points and needs that pipeline step.
    return include_images and model not in {"granite_docling", "smoldocling"}


def _visible_rgb(image):
    # Inspect the visible crop on a white page. Transparent black pixels
    # around a signature must not cause a false all-black warning.
    if "A" in image.getbands() or "transparency" in image.info:
        from PIL import Image

        rgba = image.convert("RGBA")
        image = Image.new("RGB", rgba.size, "white")
        image.paste(rgba, mask=rgba.getchannel("A"))
    return image if image.mode == "RGB" else image.convert("RGB")


def _solid_background(visible) -> str | None:
    extrema = visible.getextrema()
    if extrema == ((0, 0),) * 3:
        return "black"
    if extrema == ((255, 255),) * 3:
        return "blank"
    return None


def _margin_to_trim(projection, margin: int) -> int:
    """Stop at a gap before a neighbouring label, keeping the entire original box."""
    # Look from just inside the figure outwards. Stray letters occasionally
    # reach a few pixels inside the box, so the gap can start on either side.
    gap = 0
    for i in reversed(range(min(len(projection), 2 * margin))):
        if not projection[i]:
            gap += 1
        elif gap >= 2:
            return min(i + 1, margin)
        else:
            gap = 0
    return 0


def _stroke_crop(scan, crop, left, top, pad):
    """Follow thin strokes crossing the top and bottom of a small picture."""
    from PIL import Image

    w, h = crop.size
    if min(w, h) < 64 or h > scan.height * 0.3 or w > scan.width * 0.75:
        return None
    ink = crop.convert("L").point(lambda p: 255 if p < 170 else 0)
    # Avoid photographs, borders and ruled forms. Both cut edges must show
    # sparse ink, with a stroke away from the side margins.
    if ink.histogram()[255] > w * h * 0.22:
        return None
    if ink.resize((1, h), Image.Resampling.BOX).getextrema()[1] > 180:
        return None
    seeds = []
    for y in (0, h - 1):
        xs = {x for x in range(w) if ink.getpixel((x, y))}
        if not 3 <= len(xs) <= w * 0.15:
            return None
        seeds.append({left + x for x in xs if w * 0.1 < x < w * 0.9})

    # Stay connected to pixels at the original boundary. Nearby letters or
    # dust beyond a white gap are not evidence that a stroke was clipped.
    pixels = _visible_rgb(scan).convert("L").load()
    limit = min(h, scan.height // 8)
    ends = []
    for active, edge, step in ((seeds[0], top, -1), (seeds[1], top + h - 1, 1)):
        for distance in range(1, limit + 1):
            y = edge + step * distance
            if not 0 <= y < scan.height:
                return None
            active = {
                x + dx for x in active for dx in (-1, 0, 1)
                if left <= x + dx < left + w and pixels[x + dx, y] < 185
            }
            if not active:
                if distance <= max(3, pad // 2):
                    return None
                ends.append(y)
                break
        else:
            return None

    # The signature may cross printed lines. Keep the original pixels,
    # including intersected text, and end the crop in a clear gutter.
    start = max(0, ends[0] - 3 * pad)
    stop = min(scan.height, ends[1] + 3 * pad + 1)
    band = _visible_rgb(scan.crop((0, start, scan.width, stop)))
    mask = band.convert("L").point(lambda p: 255 if p < 185 else 0)
    _, rows = mask.getprojection()
    bounds = []
    for end, step in zip(ends, (-1, 1)):
        gap = 0
        for y in range(end - start, -1 if step < 0 else len(rows), step):
            gap = 0 if rows[y] else gap + 1
            if gap == 3:
                bounds.append(y)
                break
        else:
            return None
    first, last = bounds
    columns, _ = mask.crop((0, first, scan.width, last + 1)).getprojection()
    x0, x1 = left, left + w
    while x0 > 0 and any(columns[x0:x0 + pad]):
        x0 -= 1
    while x1 < scan.width and any(columns[x1 - pad:x1]):
        x1 += 1
    if x1 - x0 > 2 * w:
        return None
    return scan.crop((x0, start + first, x1, start + last + 1))


def crop_region(page, box, *, follow_strokes=False, expanded=None) -> "Image.Image | None":
    """Crop at native resolution, following clipped strokes only for pictures."""
    if box is None or getattr(page, "image", None) is None:
        return None

    from PIL import Image

    try:
        scan = page.image.pil_image
        width, height = page.size.width, page.size.height
        if scan is None or not all(isfinite(v) and v > 0 for v in (width, height)):
            return None
        rect = box.to_top_left_origin(page_height=height)
        if not (rect.l < rect.r and rect.t < rect.b):
            return None
        # DocTags boxes use pixels and Unlimited-OCR 2 boxes use PDF points.
        # Scale once, round outwards and clip before adding the safety margin.
        sx, sy = scan.width / width, scan.height / height
        left, top = max(0, floor(rect.l * sx)), max(0, floor(rect.t * sy))
        right, bottom = min(scan.width, ceil(rect.r * sx)), min(scan.height, ceil(rect.b * sy))
        if left >= right or top >= bottom:
            return None
        pad = min(24, max(1, round(min(scan.size) / 100)))
        x, y = max(0, left - pad), max(0, top - pad)
        crop = scan.crop((x, y, min(scan.width, right + pad), min(scan.height, bottom + pad)))
        visible = _visible_rgb(crop)
        columns, rows = visible.convert("L").point(lambda p: int(p < 200)).getprojection()
        bounds = (
            _margin_to_trim(columns, left - x),
            _margin_to_trim(rows, top - y),
            crop.width - _margin_to_trim(columns[::-1], x + crop.width - right),
            crop.height - _margin_to_trim(rows[::-1], y + crop.height - bottom),
        )
        if bounds != (0, 0, crop.width, crop.height):
            crop = crop.crop(bounds)
            visible = _visible_rgb(crop)
        if _solid_background(visible):
            return None
        if follow_strokes:
            extended = _stroke_crop(scan, visible, x + bounds[0], y + bounds[1], pad)
            if extended is not None:
                if expanded is not None:
                    expanded.add(page.page_no)
                return extended
        return crop
    except (
        AttributeError, IndexError, OSError, OverflowError, TypeError, ValueError,
        SyntaxError, Image.DecompressionBombError,
    ):
        return None


def padded_picture(page, item, *, expanded=None):
    """Return an export-only copy, preserving existing images if no scan is available."""
    if len(item.prov) != 1 or getattr(page, "page_no", None) != item.prov[0].page_no:
        return item
    crop = crop_region(page, item.prov[0].bbox, follow_strokes=True, expanded=expanded)
    if crop is None:
        return item

    from docling_core.types.doc import ImageRef

    image = ImageRef.from_pil(crop, dpi=page.image.dpi)
    return item.model_copy(update={"image": image})


def inspect_picture(item) -> str | None:
    """Report unusable embedded pictures without rejecting sparse forms or stamps."""
    ref = getattr(item, "image", None)
    if ref is None:
        return "missing"

    from PIL import Image

    try:
        image = ref.pil_image
        if image is None:
            return "missing"
        if image.width < 1 or image.height < 1:
            return "invalid"
        visible = _visible_rgb(image)
        problem = _solid_background(visible)
        if problem or min(image.size) < 64:
            return problem
        # Sparse strokes across opposite edges can indicate a signature
        # crossing other text. Ignore isolated dust and solid photo borders.
        def strokes(edge):
            dark = sum(visible.crop(edge).convert("L").histogram()[:170])
            length = max(edge[2] - edge[0], edge[3] - edge[1])
            return 3 <= dark <= length * 0.15

        w, h = visible.size
        if (strokes((0, 0, w, 1)) and strokes((0, h - 1, w, h))) or (
            strokes((0, 0, 1, h)) and strokes((w - 1, 0, w, h))
        ):
            return "edges"
        return None
    except (AttributeError, OSError, ValueError, IndexError, SyntaxError, Image.DecompressionBombError):
        return "invalid"


def page_coverage(page, boxes) -> tuple[bool | None, bool]:
    """Estimate ink and significant unaccounted areas on a small copy of the scan.

    Use the document's own page dimensions: DocTags gives pixel coordinates,
    whereas Unlimited-OCR 2 uses points. Neither requires rendering the PDF again.
    """
    if page.image is None:
        return None, False

    from PIL import Image, ImageDraw

    try:
        original = page.image.pil_image
        if original is None or min(page.size.width, page.size.height) <= 0:
            return None, False
        scan = original.convert("L")
        scan.thumbnail((480, 640))
    except (OSError, ValueError, Image.DecompressionBombError):
        return None, False
    area = scan.width * scan.height
    ink = sum(scan.histogram()[:200])
    if ink <= 0.002 * area:
        return False, False
    sx, sy = scan.width / page.size.width, scan.height / page.size.height
    draw = ImageDraw.Draw(scan)
    for box in boxes:
        rect = box.to_top_left_origin(page_height=page.size.height)
        if rect.l < rect.r and rect.t < rect.b:
            # Pad the recognized area slightly to tolerate rounded coordinates.
            draw.rectangle(
                (rect.l * sx - 3, rect.t * sy - 3, rect.r * sx + 3, rect.b * sy + 3),
                fill=255,
            )
    # Ignore isolated smudges and small residual edges on dense pages.
    missed = sum(scan.histogram()[:200])
    return True, missed > max(0.005 * area, 0.12 * ink)
