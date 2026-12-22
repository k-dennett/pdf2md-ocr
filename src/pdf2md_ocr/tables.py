"""Preserve a scan of tables that would otherwise lose their layout in Markdown."""

import re
from collections import defaultdict
from itertools import pairwise

from pdf2md_ocr.images import crop_region, padded_picture


def has_repeated_column(table) -> bool:
    """Flag a label repeated down nearly every row, counting each row only once."""
    data = getattr(table, "data", None)
    rows, cols = getattr(data, "num_rows", 0), getattr(data, "num_cols", 0)
    if rows < 10 or cols < 3:
        return False
    threshold = max(10, rows * 0.8)
    occurrences = defaultdict(set)
    for cell in getattr(data, "table_cells", ()):
        row = getattr(cell, "start_row_offset_idx", -1)
        col = getattr(cell, "start_col_offset_idx", -1)
        if not (0 <= row < rows and 0 <= col < cols):
            continue
        if (
            getattr(cell, "row_span", 1) != 1 or getattr(cell, "col_span", 1) != 1
            or getattr(cell, "end_row_offset_idx", row + 1) != row + 1
            or getattr(cell, "end_col_offset_idx", col + 1) != col + 1
        ):
            continue
        label = " ".join(getattr(cell, "text", "").casefold().split())
        if not re.search(r"[^\W\d_]{2,}", label):
            continue
        matches = occurrences[col, label]
        matches.add(row)
        if len(matches) >= threshold:
            return True
    return False


def numbered_form(table) -> bool:
    """Identify a run of empty form rows with only a printed row number."""
    data = table.data
    rows = getattr(data, "num_rows", 0)
    if rows < 6 or data.num_cols < 4:
        return False
    numbers = {}
    filled = set()
    for cell in data.table_cells:
        text = cell.text.strip()
        if not text and not hasattr(cell, "ref"):
            continue
        if cell.row_span != 1 or hasattr(cell, "ref"):
            return False
        row = cell.start_row_offset_idx
        if cell.start_col_offset_idx == 0 and cell.col_span == 1 and re.fullmatch(r"[0-9]{1,5}", text):
            numbers[row] = int(text)
        else:
            filled.add(row)
    run = 0
    for row in sorted(numbers.keys() - filled):
        consecutive = row - 1 not in filled and numbers.get(row - 1) == numbers[row] - 1
        run = run + 1 if consecutive else 1
        if run >= 5 and 2 * run >= rows:
            return True
    return False


def form_view(doc):
    """Keep a merged label in its first column, never collapse separate equal cells."""
    tables = list(doc.tables)
    changed = set()
    for i, table in enumerate(tables):
        if not numbered_form(table):
            continue
        cells = list(table.data.table_cells)
        for j, cell in enumerate(cells):
            if cell.col_span <= 1 or not any(c.isalpha() for c in cell.text):
                continue
            # Docling fills unused grid positions with empty cells. Do this on
            # an export copy so the source and the other format stay intact.
            cells[j] = cell.model_copy(update={
                "col_span": 1, "end_col_offset_idx": cell.start_col_offset_idx + 1,
            })
        if cells != table.data.table_cells:
            tables[i] = table.model_copy(update={"data": table.data.model_copy(update={"table_cells": cells})})
            if table.prov:
                changed.add(table.prov[0].page_no)
    return (doc.model_copy(update={"tables": tables}) if changed else doc), changed


def _bridge_gaps(ink):
    """Expand dark marks by one pixel, without wrapping opposite borders."""
    from PIL import ImageChops

    # A 3x3 maximum on a binary image is a horizontal maximum followed by
    # a vertical one. Padded crops keep the boundary pixels unchanged.
    w, h = ink.size
    for dx, dy in ((1, 0), (0, 1)):
        before = ink.crop((-dx, -dy, w - dx, h - dy))
        after = ink.crop((dx, dy, w + dx, h + dy))
        ink = ImageChops.lighter(ink, ImageChops.lighter(before, after))
    return ink


def _grids(page):
    """Find large ruled forms even if the model returned only their labels."""
    from docling_core.types.doc import BoundingBox
    from PIL import Image

    try:
        scan = page.image.pil_image.convert("L")
    except (OSError, ValueError, AttributeError, Image.DecompressionBombError):
        return
    scan.thumbnail((840, 1280))
    w, h = scan.size
    if min(w, h) < 100:
        return
    # Bridge two-pixel breaks in scanned rules. Work at thumbnail resolution
    # only for detection, always crop the original scan.
    ink = _bridge_gaps(scan.point(lambda p: 255 if p < 194 else 0))
    pixels = ink.tobytes()
    rule = re.compile(rb"\xff{%d,}" % (w // 3))
    groups = []
    for y in range(h):
        for run in rule.finditer(pixels, y * w, (y + 1) * w):
            left, right = run.start() - w * y, run.end() - w * y
            # Group consecutive horizontal rules whose endpoints line up.
            for group in reversed(groups):
                x0, x1, prev = group[-1]
                if y - prev < w * 0.06 and abs(x0 - left) + abs(x1 - right) < w * 0.035:
                    if y - prev > 4:
                        group.append((left, right, y))
                    break
            else:
                groups.append([(left, right, y)])

    for group in groups:
        if len(group) < 6:
            continue
        left = min(line[0] for line in group)
        right = max(line[1] for line in group)
        top, bottom = group[0][2], min(h, group[-1][2] + 4)
        if bottom - top < 0.06 * h:
            continue
        # Require both side borders and at least one internal column divider
        # across most of the height. Underlined paragraphs do not qualify.
        band = ink.crop((left, top, right, bottom))
        projection = band.resize((band.width, 1), Image.Resampling.BOX).tobytes()
        verticals = list(re.finditer(rb"[\xc0-\xff]+", projection))
        if (
            len(verticals) >= 3
            and verticals[0].start() < band.width * 0.03
            and verticals[-1].end() > band.width * 0.97
        ):
            yield BoundingBox(
                l=left * page.size.width / w,
                t=top * page.size.height / h,
                r=right * page.size.width / w,
                b=bottom * page.size.height / h,
            ), len(group) - 1


def _unlimited_boxes(page, raw):
    """Recover coordinates of blocks Docling downgraded to plain text."""
    if "<BLOCK>" not in raw or "table" not in raw.lower():
        return
    # Reuse the same coordinate parsing as the pinned Docling pipeline,
    # including its handling of malformed and continued blocks.
    from docling.utils.unlimited_ocr2_utils import _page_segment, _parse_blocks, _provenance

    for block in _parse_blocks(_page_segment(raw)):
        if block.label == "table" and block.box:
            prov = _provenance(block, page.size, page.page_no)
            yield prov.bbox


def _overlaps(a, b):
    """Also match fragments lying entirely inside a previously captured area."""
    smaller = min(a.area(), b.area())
    return smaller > 0 and a.intersection_area_with(b) >= 0.75 * smaller


def _regions(page, tables, pictures, raw, *, check_columns=False):
    """Prefer the model's boxes, using ruled forms to fill gaps in recognition."""
    from docling_core.types.doc import BoundingBox

    def box(item):
        return item.prov[0].bbox.to_top_left_origin(page_height=page.size.height)

    covered = [box(pic) for pic in pictures if pic.image is not None]
    valid, missing = [], []
    for table in tables:
        data = table.data
        if check_columns and (has_repeated_column(table) or numbered_form(table)):
            missing.append(box(table))
        elif data.num_rows and data.num_cols and any(
            cell.text.strip() or hasattr(cell, "ref") for cell in data.table_cells
        ):
            valid.append((box(table), data.num_rows))
        else:
            missing.append(box(table))
    grids = list(_grids(page))
    missing.extend(_unlimited_boxes(page, raw))
    for rect in missing:
        if any(_overlaps(rect, other) for other, _ in valid):
            continue
        # A heading recognized as separate text can still be inside the
        # border. Keep the whole grid when the two locations agree.
        matches = [grid for grid, _ in grids if rect.intersection_over_union(grid) >= 0.6]
        if matches:
            rect = BoundingBox.enclosing_bbox([rect, *matches])
        if not any(_overlaps(rect, other) for other in covered):
            covered.append(rect)
            yield rect

    for rect, rows in grids:
        if any(_overlaps(rect, other) for other in covered):
            continue
        # Keep real Markdown tables. Add a visual reference only if a large
        # form has lost most rows, e.g. only the three heading rows survived.
        if any(_overlaps(rect, other) and rows <= max(8, 2 * count) for other, count in valid):
            continue
        covered.append(rect)
        yield rect


def _form_header(doc, page, rect, forms):
    """Include space for fields such as date between the caption and a blank form."""
    for table in forms:
        box = table.prov[0].bbox.to_top_left_origin(page_height=page.size.height)
        if rect.intersection_over_union(box) < 0.8 or len(table.captions) != 1:
            continue
        caption = table.captions[0].resolve(doc)
        if len(caption.prov) == 1 and caption.prov[0].page_no == page.page_no:
            bottom = caption.prov[0].bbox.to_top_left_origin(page_height=page.size.height).b
            if 0 < rect.t - bottom < 0.06 * page.size.width:
                return rect.model_copy(update={"t": min(rect.t, bottom + 0.012 * page.size.width)})
    return rect


def _excess_rows(crop, predicted: int) -> bool:
    """Confirm the mismatch on the full crop, including faint row dividers."""
    from PIL import Image

    ink = crop.convert("L").point(lambda p: 255 if p < 225 else 0)
    coverage = ink.resize((1, crop.height), Image.Resampling.BOX).tobytes()
    rules = [m.start() for m in re.finditer(rb"[\xcc-\xff]+", coverage)]
    rows = len(rules) - 1
    if rows < 6 or predicted - rows < max(3, predicted * 0.2):
        return False
    if rules[0] > crop.height * 0.1 or rules[-1] < crop.height * 0.9:
        return False
    # A gap twice as high as its neighbours can indicate a missed rule.
    # Allow a taller heading but require regular spacing in the body.
    heights = [b - a for a, b in pairwise(rules[1:])]
    return max(heights) <= min(heights) * 1.5 and rules[1] - rules[0] <= max(heights) * 1.8


def prefer_scan(page, table, picture) -> bool:
    """Require a visibly different ruled grid and a run of otherwise empty OCR rows."""
    if len(table.prov) != 1 or len(picture.prov) != 1 or page.image is None:
        return False
    data = table.data
    cells = defaultdict(list)
    for cell in data.table_cells:
        if hasattr(cell, "ref") or cell.row_span != 1 or cell.col_span != 1:
            return False
        if cell.text.strip():
            cells[cell.start_row_offset_idx].append((cell.start_col_offset_idx, cell.text.strip()))
    single = defaultdict(int)
    for row in cells.values():
        if len(row) == 1 and any(c.isalpha() for c in row[0][1]):
            single[row[0]] += 1
    if max(single.values(), default=0) < max(8, data.num_rows * 0.6):
        return False
    box = table.prov[0].bbox.to_top_left_origin(page_height=page.size.height)
    scan = picture.prov[0].bbox.to_top_left_origin(page_height=page.size.height)
    if scan.intersection_over_union(box) < 0.9:
        return False
    if not any(grid.intersection_over_union(scan) >= 0.9 for grid, _ in _grids(page)):
        return False
    return _excess_rows(picture.image.pil_image, data.num_rows)


def _insert_crop(doc, page, box, image):
    """Insert in reading order without discarding any OCR text or changing groups."""
    from docling_core.types.doc import ContentLayer, ImageRef, ProvenanceItem

    children = doc.body.children
    layers = {ContentLayer.BODY, ContentLayer.FURNITURE}
    index = len(children)
    for i, ref in enumerate(children):
        # A list or other group has no position of its own. Use its first
        # located descendant so the crop never slips behind the next page.
        subtree = doc.iterate_items(root=ref.resolve(doc), included_content_layers=layers)
        positions = (item.prov[0] for item, _ in subtree if item.prov)
        pos = next(positions, None)
        if pos is None:
            continue
        if pos.page_no > page.page_no or (
            pos.page_no == page.page_no
            and (
                pos.bbox.to_top_left_origin(page_height=page.size.height).t >= box.b
                or any(other.page_no > page.page_no for other in positions)
            )
        ):
            index = i
            break
    doc.add_picture(
        image=ImageRef.from_pil(image, dpi=page.image.dpi),
        prov=ProvenanceItem(page_no=page.page_no, charspan=(0, 0), bbox=box),
    )
    children.insert(index, children.pop())


def prepare_images(doc, predictions, *, check_columns=False, expanded=None):
    """Prepare an export-only view. The original remains available for text export."""
    if not any(page.image is not None for page in doc.pages.values()):
        return doc, {}
    pictures = [
        padded_picture(doc.pages.get(item.prov[0].page_no), item, expanded=expanded) if item.prov else item
        for item in doc.pictures
    ]
    # Only the picture list and the root's reading order change. Share the
    # original page scans instead of allocating a second copy of the PDF.
    doc = doc.model_copy(
        update={
            "pictures": pictures,
            "body": doc.body.model_copy(update={"children": list(doc.body.children)}),
        }
    )
    tables = defaultdict(list)
    figures = defaultdict(list)
    for items, target in ((doc.tables, tables), (pictures, figures)):
        for item in items:
            if item.prov:
                target[item.prov[0].page_no].append(item)
    backups = defaultdict(int)
    for number, page in sorted(doc.pages.items()):
        if page.image is None:
            continue
        raw = getattr(predictions.get(number), "text", "") or ""
        forms = [t for t in tables[number] if check_columns and numbered_form(t)]
        for rect in _regions(page, tables[number], figures[number], raw, check_columns=check_columns):
            rect = _form_header(doc, page, rect, forms)
            image = crop_region(page, rect)
            if image is not None:
                _insert_crop(doc, page, rect, image)
                backups[number] += 1
    return doc, backups
