"""Anchor edits to the reviewed evidence and export a separate Markdown copy."""

import json
import re
from hashlib import sha256

from .critical import _IMAGE


TOKEN = re.compile(r"⟦Imagen ([1-9][0-9]*)⟧")
# Accept the whole-page markers of maehr/pdf2md without rewriting a user's Markdown.
MARKER = re.compile(
    r"(?m)^[^\S\n]*<!--[^\S\n]*(?:Página[^\S\n]+|pdf-page:[^\S\n]*)"
    r"([0-9]+)[^\S\n]*-->[^\S\n]*(?:\n|$)"
)
SPLIT_MARKER = re.compile(r"^\s*<!--\s*pdf-page:\s*\d+\s*;\s*half:", re.M)


def identity(*parts):
    raw = json.dumps(parts, ensure_ascii=False, separators=(",", ":"))
    return sha256(raw.encode()).hexdigest()


def read_markdown(path):
    """Retain original page markers and pictures, keeping base64 out of the editor."""
    raw = path.read_bytes().decode("utf-8")
    bom = "\ufeff" if raw.startswith("\ufeff") else ""
    line_end = "\r\n" if "\r\n" in raw else "\n"
    raw = raw.removeprefix(bom).replace("\r\n", "\n")
    if SPLIT_MARKER.search(raw):
        raise ValueError("El Markdown divide páginas en mitades. Usa la conversión con --split none.")
    markers = list(MARKER.finditer(raw))
    blocks = {}
    for i, m in enumerate(markers or [None]):
        number = int(m[1]) if m else 1
        header = m[0] if m else ""
        if m and i == 0:
            header = raw[:m.end()]
        start = m.end() if m else 0
        end = markers[i + 1].start() if i + 1 < len(markers) else len(raw)
        body = raw[start:end]
        images = []

        def protect(match):
            images.append(match[0])
            return f"⟦Imagen {len(images)}⟧"

        if TOKEN.search(body):
            raise ValueError("El Markdown ya contiene un marcador reservado de imagen.")
        text = _IMAGE.sub(protect, body)
        blocks[number] = {"header": header, "text": text, "images": images}
    return bom, line_end, blocks


def _fragment(text, value):
    """Allow unrelated lines to change only when this evidence is unambiguous."""
    if value and text.count(value) == 1:
        start = text.index(value)
        left = text.rfind("\n", 0, start) + 1
        right = text.find("\n", start + len(value))
        return text[left:right if right != -1 else None]
    return text


def anchor(page_id, stamp, reading, source, reference, item, index):
    key = identity(item["code"], item["context"], item["primary"], item["reference"])
    item["id"] = f"{page_id}.{key}.{index}"
    item["revision"] = identity(
        stamp, source, _fragment(reading, item["primary"]),
        _fragment(reference, item["reference"]), item["reason"],
    )


def load_decisions(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(data, dict) or data.get("version") != 1
            or not isinstance(data.get("decisions"), dict)):
        raise ValueError("Usa el archivo de decisiones exportado desde la revisión visual.")
    for key, record in data["decisions"].items():
        if not (re.fullmatch(r"[0-9a-f]{64}\.[0-9a-f]{64}\.\d+", key)
                and isinstance(record, dict) and isinstance(record.get("revision"), str)
                and re.fullmatch(r"[0-9a-f]{64}", record["revision"])
                and record.get("action") in ("confirm", "correct")):
            raise ValueError("El archivo contiene una decisión inválida.")
        if record["action"] == "correct" and (
            type(record.get("start")) is not int or record["start"] < 0
            or not isinstance(record.get("old"), str) or not isinstance(record.get("value"), str)
        ):
            raise ValueError("El archivo contiene una corrección incompleta.")
    return data["decisions"]


def _edit(text, record, primary):
    """Never apply an ambiguous offset, edit an image, or introduce a page marker."""
    old, value, offset = (record.get(k) for k in ("old", "value", "start"))
    if (not isinstance(old, str) or not isinstance(value, str) or type(offset) is not int
            or offset < 0 or value == old or not value.strip() or "\r" in value
            or "\x00" in value or TOKEN.search(old) or TOKEN.search(value)
            or re.search(r"<!--\s*(?:Página|pdf-page:)", value, re.I) or (not old and text.strip())):
        return None
    if text[offset:offset + len(old)] != old or offset > len(text):
        if not old or old != primary or text.count(old) != 1:
            return None
        offset = text.index(old)
    end = offset + len(old)
    if any(offset < m.end() and end > m.start() for m in TOKEN.finditer(text)):
        return None
    return offset, end, value


def resolve(page, records):
    """Apply compatible non-overlapping changes to the original page, never to prior edits."""
    text = page["text"]
    edits = []
    applied = {}
    if page["missing"]:
        return text, applied
    for item in page["items"]:
        key = item["id"]
        record = records.get(key)
        if not record or record["revision"] != item["revision"]:
            continue
        if record["action"] == "correct":
            edit = _edit(text, record, item["primary"])
            if edit is None:
                continue
            if any(edit[0] < b and edit[1] > a or edit[0] == a for a, b, _ in edits):
                raise ValueError("Dos correcciones afectan al mismo fragmento. Revísalas antes de exportar.")
            edits.append(edit)
            record = {**record, "start": edit[0]}
        applied[key] = record
    for start, end, value in sorted(edits, reverse=True):
        text = text[:start] + value + text[end:]
    if MARKER.search(text) or TOKEN.findall(text) != TOKEN.findall(page["text"]):
        raise ValueError("La corrección cambia las marcas de página o de imagen.")
    return text, applied


def corrected_markdown(document, records):
    parts = []
    for page in document["pages"]:
        if page["missing"]:
            continue
        text, _ = resolve(page, records)
        text = TOKEN.sub(lambda m: page["images"][int(m[1]) - 1], text)
        header = page["header"]
        if parts and not parts[-1].endswith("\n"):
            parts.append("\n")
        if header and text and not header.endswith("\n"):
            header += "\n"
        parts.append(header + text)
    return document["bom"] + "".join(parts).replace("\n", document["newline"])
