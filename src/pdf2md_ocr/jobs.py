"""Plan per-PDF work without importing the OCR stack."""

from dataclasses import dataclass
from hashlib import file_digest
from pathlib import Path
from tempfile import TemporaryDirectory

from pdf2md_ocr import models
from pdf2md_ocr.native import has_native_text


OUTPUT_DIRS = {"text": "text", "images": "with-images"}
LEGACY_OUTPUT_DIRS = {
    "text": ("text_only", "markdown-text"),
    "images": ("rendered", "markdown-with-images"),
}


@dataclass
class Job:
    pdf: Path
    digest: str
    destinations: dict[str, Path]
    engine: str


def digest_path(output: Path, destination: Path) -> Path:
    # Each format can be regenerated independently, including after a partial run.
    relative = destination.relative_to(output).with_suffix(".sha256")
    return output / ".pdf2md-ocr" / relative


def record_digest(output: Path, destination: Path, digest: str) -> None:
    path = digest_path(output, destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as temp_dir:
        temp_file = Path(temp_dir) / path.name
        temp_file.write_text(digest + "\n", encoding="ascii")
        temp_file.replace(path)


def is_current(
    pdf: Path, digest: str, output: Path, destination: Path, fmt: str, *, allow_legacy: bool
) -> bool:
    if destination.is_file():
        try:
            previous = digest_path(output, destination).read_bytes().strip()
        except FileNotFoundError:
            # Outputs created before fingerprints were introduced have only dates.
            return allow_legacy and destination.stat().st_mtime_ns >= pdf.stat().st_mtime_ns
        if allow_legacy and previous == digest.splitlines()[0].encode("ascii"):
            return True
        return previous == digest.encode("ascii")

    if not allow_legacy:
        return False
    relative = destination.relative_to(output / OUTPUT_DIRS[fmt])
    for folder in LEGACY_OUTPUT_DIRS[fmt]:
        legacy = output / folder / relative
        if legacy.is_file() and legacy.stat().st_mtime_ns >= pdf.stat().st_mtime_ns:
            return True
    return False


def plan_job(
    pdf: Path,
    input_dir: Path,
    output: Path,
    output_format: str,
    pages: tuple[int, int] | None,
    force: bool,
    *,
    model: str = models.DEFAULT_MODEL,
    mode: str = "auto",
) -> Job:
    with pdf.open("rb") as source:
        digest = file_digest(source, "sha256").hexdigest()

    native = mode == "auto" and has_native_text(pdf, pages)
    engine = "native" if native else model
    # Store the actual conversion method per output. Changing the OCR model
    # should never rerun a document that was read directly from its text.
    key = "native-v1" if native else models.model_cache_key(model)
    digest = f"{digest}\n{key}"
    suffix = f".pages-{pages[0]}-{pages[1]}.md" if pages else ".md"
    relative = pdf.relative_to(input_dir).with_suffix(suffix)
    formats = OUTPUT_DIRS if output_format == "both" else (output_format,)
    destinations = {}
    for fmt in formats:
        destination = output / OUTPUT_DIRS[fmt] / relative
        if force or not is_current(
            pdf, digest, output, destination, fmt, allow_legacy=engine == models.DEFAULT_MODEL
        ):
            destinations[fmt] = destination
    return Job(pdf, digest, destinations, engine)
