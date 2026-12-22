"""Session-scoped PDF inventory and bounded, cited results for local assistants."""

import json
import os
import stat
import unicodedata
from contextlib import contextmanager
from importlib.resources import files
from pathlib import Path
from urllib.parse import quote, unquote


class LibraryError(ValueError):
    """Safe message for the assistant. Never include local system paths."""


def _stamp(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _key(text):
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def _window(rows, offset=0, limit=10):
    result = rows[offset:offset+limit]
    end = offset + len(result)
    return {"results": result, "total": len(rows), "next_offset": end if end < len(rows) else None}


def _query_result(rows, coverage, offset, limit):
    result = _window(rows, offset, limit)
    result["documents_searched"] = len(coverage)
    if not coverage:
        result["notice"] = "Sin páginas disponibles. Consulta list_documents para comprobar la cobertura."
    return result


def _review(page, details=False):
    review = page["review"]
    pending = [item for item in review["items"] if item["status"] == "pending"]
    return {
        "status": review["status"], "priority": review["priority"],
        "confidence": review["confidence"], "reason": review["reason"],
        "stale": review["stale"], "pending_count": len(pending),
        "pending": pending if details else [
            {"code": item["code"], "severity": item["severity"], "reason": item["reason"][:300]}
            for item in pending[:5]
        ],
    }


def _reference(pdf, page, source, details=False):
    return {"document": pdf, "page": page["number"], "source": source,
            "href": f"{quote(pdf)}#page={page['number']}", "review": _review(page, details)}


def _fragments(page):
    table = 0
    for item in page["elements"]:
        if item["type"] == "table":
            table += 1
            headers = {c["column"]: c["text"] for c in item["cells"] if c["row"] == 0}
            labels = {c["row"]: c["text"] for c in item["cells"] if c["column"] == 1}
            for cell in item["cells"]:
                yield {"id": item["id"], "type": "cell", "table": table, **cell,
                       "header": headers.get(cell["column"], "")[:250],
                       "row_label": labels.get(cell["row"], "")[:250]}
        elif item["type"] == "figure":
            yield {key: item[key] for key in ("id", "type", "location", "bbox", "figure")} | {"text": item["alt"]}
        else:
            yield dict(item)


class Library:
    """The operator chooses the root and optional snapshot. Tool arguments are never paths to open."""

    def __init__(self, root, collection=None):
        self.root = Path(root).resolve(strict=True)
        self.catalog = {}
        self.index = {}
        self.converted = {}
        self.markdown = {}
        self._fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            for base, _, names, directory in os.fwalk(".", dir_fd=self._fd, follow_symlinks=False):
                for name in names:
                    if not name.lower().endswith(".pdf") or "\\" in name:
                        continue
                    info = os.stat(name, dir_fd=directory, follow_symlinks=False)
                    if stat.S_ISREG(info.st_mode):
                        self.catalog[(Path(base)/name).as_posix()] = _stamp(info)
            if collection:
                self._load(Path(collection).resolve(strict=True))
        except BaseException:
            self.close()
            raise

    def close(self):
        os.close(self._fd)

    @contextmanager
    def open_pdf(self, document):
        if document not in self.catalog:
            raise LibraryError("PDF fuera de la carpeta autorizada o no disponible. Consulta list_documents.")
        # Resolve every component relative to an already opened directory. A replaced
        # directory or final symlink must never redirect the read outside the root.
        directory = os.dup(self._fd)
        try:
            *parts, name = document.split("/")
            for part in parts:
                child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory)
                os.close(directory)
                directory = child
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
            with os.fdopen(fd, "rb") as stream:
                if _stamp(os.fstat(fd)) != self.catalog[document]:
                    raise LibraryError("El documento cambió. Actualiza la exportación y reinicia el servidor.")
                yield stream
        except OSError:
            raise LibraryError("No se puede acceder al PDF autorizado. Revisa la carpeta y reinicia el servidor.") from None
        finally:
            os.close(directory)

    def _load(self, path):
        from jsonschema import Draft202012Validator

        data = json.loads(path.read_text(encoding="utf-8"))
        schema = files("pdf2md_ocr").joinpath("collection.schema.json").read_text(encoding="utf-8")
        if not Draft202012Validator(json.loads(schema)).is_valid(data):
            raise LibraryError("Usa un collection.json válido de la versión 1.")
        for doc in data["documents"]:
            pdf = doc["pdf"]
            if pdf not in self.catalog or pdf in self.index:
                raise LibraryError("La colección incluye un PDF no autorizado o repetido.")
            # Never dereference any path supplied in the JSON.
            href = os.path.normpath(path.parent / unquote(doc["href"]))
            if href != str(self.root / pdf):
                raise LibraryError("La colección no corresponde a esta carpeta de PDF.")
            if self.catalog[pdf][3] > path.stat().st_mtime_ns:
                raise LibraryError("Hay un PDF más reciente que la colección. Repite la exportación.")
            pages = {p["number"]: p for p in doc["pages"]}
            if len(pages) != len(doc["pages"]):
                raise LibraryError("La colección contiene páginas repetidas.")
            self.index[pdf] = pages

    def _documents(self, document=None):
        for pdf in ([document] if document is not None else sorted(self.catalog)):
            with self.open_pdf(pdf):
                pass
            yield pdf

    def list_documents(self, offset=0, limit=10):
        result = []
        for pdf in self._documents():
            result.append({"document": pdf, "collection_pages": len(self.index.get(pdf, {})),
                           "converted_pages": len(self.converted.get(pdf, {}))})
        return _window(result, offset, limit)

    def _pages(self, document=None, page=None, source="auto"):
        for pdf in self._documents(document):
            indexed = self.index.get(pdf, {}) if source != "conversion" else {}
            converted = self.converted.get(pdf, {}) if source != "collection" else {}
            numbers = indexed.keys() | converted.keys()
            if document is not None and (not numbers or page is not None and page not in numbers):
                raise LibraryError("Página sin datos en esta fuente. Consulta list_documents o convierte el PDF.")
            for number in sorted(numbers):
                if page is not None and page != number:
                    continue
                if number in indexed:
                    yield pdf, indexed[number], "collection"
                else:
                    yield pdf, converted[number], "conversion"

    def fragments(self, document=None, page=None, source="auto", query=None, kind=None, offset=0, limit=10):
        needle = _key(query) if query is not None else ""
        if query is not None and not needle:
            raise LibraryError("Escribe un texto de búsqueda.")
        rows = []
        coverage = set()
        for pdf, current, origin in self._pages(document, page, source):
            coverage.add(pdf)
            ref = _reference(pdf, current, origin)
            for fragment in _fragments(current):
                if kind and kind != fragment["type"]:
                    continue
                text = fragment["text"]
                if needle and needle not in _key(text):
                    continue
                if len(text) <= 4000:
                    rows.append({**ref, **fragment})
                elif needle:
                    # A search returns an excerpt. read_page returns all parts, without gaps.
                    normalized = " ".join(unicodedata.normalize("NFC", text).split())
                    pos = _key(text).find(needle)
                    start = 0
                    for i, char in enumerate(normalized):
                        pos -= len(char.casefold())
                        if pos < 0:
                            start = max(0, i - 300)
                            break
                    rows.append({**ref, **fragment, "text": normalized[start:start+4000], "excerpt": True})
                else:
                    for start in range(0, len(text), 4000):
                        rows.append({**ref, **fragment, "text": text[start:start+4000], "start": start})
        result = _query_result(rows, coverage, offset, limit)
        if document and page:
            result["page_reference"] = ref
        return result

    def cell(self, document, page, table, row, column, source="auto"):
        pdf, current, origin = next(self._pages(document, page, source))
        for fragment in _fragments(current):
            if (fragment.get("table"), fragment.get("row"), fragment.get("column")) == (table, row, column):
                return {**_reference(pdf, current, origin), **fragment}
        raise LibraryError("Esa celda no existe en la página indicada.")

    def pending(self, document=None, page=None, source="auto", min_priority=1, offset=0, limit=10):
        rows = []
        coverage = set()
        for pdf, current, origin in self._pages(document, page, source):
            coverage.add(pdf)
            if current["review"]["priority"] >= min_priority:
                rows.append(_reference(pdf, current, origin, details=True))
        rows.sort(key=lambda ref: -ref["review"]["priority"])
        return _query_result(rows, coverage, offset, limit)

    def read_markdown(self, document, page, offset=0):
        pdf, current, origin = next(self._pages(document, page, "conversion"))
        text = self.markdown[pdf, page]
        end = offset + 8000
        return {**_reference(pdf, current, origin), "markdown": text[offset:end],
                "next_offset": end if end < len(text) else None}
