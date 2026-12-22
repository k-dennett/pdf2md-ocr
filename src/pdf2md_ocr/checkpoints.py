"""Keep completed blocks local to one output, without loading Docling or any model."""

import json
import os
from collections.abc import Iterable
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from pdf2md_ocr.reports import PageReview, Review, _valid_review
from pdf2md_ocr.review import RenderedDocument


Block = list[tuple[int, str]]


def _snapshot(doc: RenderedDocument, numbers: list[int]) -> dict:
    if [p.number for p in doc.pages] != numbers:
        raise ValueError("Faltan páginas o están fuera de orden en el bloque.")
    # Keep the final sections, not the model response or pre-recovery text.
    sections = None
    original = doc.markdown(False)
    if doc.sections is not None:
        sections = [doc.recovered.get(n, doc.sections.get(n, "")) for n in numbers]
        if original == _assemble(sections):
            original = None  # Do not store embedded images twice.
    return {
        "original": original,
        "sections": sections,
        "pages": [asdict(p) for p in doc.pages],
        "notice": doc.notice,
    }


def _assemble(sections: list[str]) -> str:
    return "\n\n".join(s for text in sections if (s := text.strip("\n")))


def _restore(data: dict, numbers: list[int]) -> RenderedDocument:
    pages = [PageReview(**page) for page in data["pages"]]
    notice = data["notice"]
    if [p.number for p in pages] != numbers or not _valid_review(Review("", 0, pages, notice)):
        raise ValueError("Revisión de bloque inválida.")
    original = data["original"]
    sections = data["sections"]
    if sections is not None:
        if not isinstance(sections, list) or not all(isinstance(s, str) for s in sections):
            raise ValueError("Secciones de bloque inválidas.")
        if original is None:
            original = _assemble(sections)
        sections = dict(zip(numbers, sections, strict=True))
    if not isinstance(original, str):
        raise ValueError("Contenido de bloque inválido.")
    return RenderedDocument(original, pages, sections, notice)


class Checkpoints:
    """One writer per relative destination. Preview reads never create files."""

    def __init__(self, output: Path, relative: Path, digest: str, formats: Iterable[str]):
        self.formats = tuple(formats)
        if not self.formats or not set(self.formats) <= {"text", "images"}:
            raise ValueError("Formatos de salida inválidos.")
        self._root = output / ".pdf2md-ocr"
        slot = sha256(relative.as_posix().encode()).hexdigest()
        self.directory = self._root / "checkpoints" / slot
        self._key = sha256(f"v2:{slot}:{digest}".encode()).hexdigest()
        self._lock = None

    def _check_directory(self):
        for path in (self._root, self.directory.parent, self.directory):
            if path.is_symlink():
                raise OSError(f"El directorio de reanudación es un enlace simbólico: {path}")

    def __enter__(self):
        import fcntl

        self._check_directory()
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        # Lock a stable directory shared by all versions and formats of this PDF.
        fd = os.open(self.directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            os.close(fd)
            raise OSError("Otra conversión está usando la misma salida.") from exc
        self._lock = fd
        return self

    def __exit__(self, *exc):
        os.close(self._lock)
        self._lock = None

    def _path(self, block: Block, fmt: str) -> Path:
        return self.directory / f"{self._key}-{fmt}-{block[0][0]}.block"

    def _checksum(self, block: Block, fmt: str, data: bytes) -> bytes:
        # Bind content to the original page numbers and planned methods as well
        # as to the PDF, settings and requested output. Never unpickle a block.
        checksum = sha256(json.dumps([self._key, fmt, block]).encode())
        checksum.update(data)
        return checksum.digest()

    def load(self, block: Block) -> dict[str, RenderedDocument] | None:
        self._check_directory()
        numbers = [n for n, _ in block]
        if not numbers or numbers != sorted(set(numbers)):
            return None
        documents = {}
        generations = set()
        try:
            for fmt in self.formats:
                path = self._path(block, fmt)
                if path.is_symlink() or not path.is_file():
                    return None
                with path.open("rb") as stream:
                    expected = stream.read(32)
                    data = stream.read()
                if self._checksum(block, fmt, data) != expected:
                    return None
                record = json.loads(data)
                generations.add(record["generation"])
                documents[fmt] = _restore(record, numbers)
        except (OSError, KeyError, TypeError, ValueError, OverflowError):
            return None
        # A stop between the two replacements must never combine different runs.
        return documents if len(generations) == 1 else None

    def save(self, block: Block, documents: dict[str, RenderedDocument]) -> None:
        numbers = [n for n, _ in block]
        if documents.keys() != set(self.formats) or not numbers or numbers != sorted(set(numbers)):
            raise ValueError("El bloque no contiene las páginas y formatos esperados.")
        if any(
            "retry_failed" in p.issues or "heading_failed" in p.issues
            for doc in documents.values() for p in doc.pages
        ):
            return  # A requested recovery must be retried on the next run.
        self._check_directory()
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        generation = uuid4().hex
        with TemporaryDirectory(dir=self.directory) as tmp:
            for fmt, doc in documents.items():
                record = _snapshot(doc, numbers)
                record["generation"] = generation
                data = json.dumps(record, ensure_ascii=False).encode()
                with (Path(tmp) / fmt).open("wb") as stream:
                    stream.write(self._checksum(block, fmt, data))
                    stream.write(data)
            for fmt in self.formats:
                (Path(tmp) / fmt).replace(self._path(block, fmt))

    def clear(self, completed_format: str | None = None) -> None:
        """Remove only this conversion's block files, never the lock or other outputs."""
        self._check_directory()
        for fmt in self.formats:
            if completed_format is not None and fmt != completed_format:
                continue
            prefix = f"{self._key}-{fmt}-"
            for path in self.directory.glob(f"{prefix}*.block"):
                if path.stem.removeprefix(prefix).isdecimal() and not path.is_symlink() and path.is_file():
                    path.unlink(missing_ok=True)
