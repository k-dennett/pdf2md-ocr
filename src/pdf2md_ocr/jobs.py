"""Plan per-PDF work without importing the OCR stack."""

from dataclasses import dataclass
from hashlib import file_digest, sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from pdf2md_ocr import models
from pdf2md_ocr.native import has_native_text
from pdf2md_ocr.routing import inspect_pdf


OUTPUT_DIRS = {"text": "text", "images": "with-images"}
MODEL_FREE = {"native", "blank", "background"}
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
    current: dict[str, Path]
    plan: list[tuple[int, str]]
    uses_models: bool
    model_digest: str


def method_name(engine):
    names = {
        "native": "texto del PDF", "layout": "Docling sin OCR", "vision": "Apple Vision",
        "blank": "en blanco", "background": "fondo decorativo", "hybrid": "lectura híbrida",
    }
    return names[engine] if engine in names else models.MODELS[engine].name


def selection_suffix(ranges):
    if not ranges:
        return ".md"
    label = ",".join(
        str(a) if a == b and len(ranges) > 1 else f"{a}-{b}" for a, b in ranges
    )
    if len(label) > 90:
        label = sha256(label.encode("ascii")).hexdigest()[:20]
    return f".pages-{label}.md"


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
    pdf: Path, digest: str, output: Path, destination: Path, fmt: str, *, allow_legacy: bool, model_digest: str
) -> bool:
    if destination.is_file():
        try:
            previous = digest_path(output, destination).read_bytes().strip()
        except FileNotFoundError:
            # Outputs created before fingerprints were introduced have only dates.
            return allow_legacy and destination.stat().st_mtime_ns >= pdf.stat().st_mtime_ns
        if allow_legacy and previous == digest.splitlines()[0].encode("ascii"):
            return True
        return previous in (digest.encode("ascii"), model_digest.encode("ascii"))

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
    pages: tuple[tuple[int, int], ...] | None,
    force: bool,
    *,
    model: str = models.DEFAULT_MODEL,
    fallback_model: str | None = None,
    mode: str = "auto",
    page_markers: bool = False,
    include_margins: bool = False,
) -> Job:
    with pdf.open("rb") as source:
        digest = file_digest(source, "sha256").hexdigest()

    plan = inspect_pdf(pdf, pages, mode, model)
    if plan:
        engines = {e for _, e in plan}
        engine = plan[0][1] if len(engines) == 1 else "hybrid"
        uses_models = bool(engines - MODEL_FREE)
    else:
        # Docling can sometimes open documents that PDFium cannot inspect.
        if pages and len(pages) > 1:
            raise ValueError("No se pudo comprobar la selección de páginas del PDF.")
        native = mode == "auto" and has_native_text(pdf, pages[0] if pages else None)
        engine = "native" if native else model
        uses_models = not native
    # Store the actual conversion method per output. Changing the OCR model
    # should never rerun a document that was read directly from its text.
    if not uses_models:
        key = f"{engine}-v1"
    else:
        key = models.model_cache_key(model)
        if plan and mode == "auto":
            key = "hybrid-v2+" + key
    if uses_models and fallback_model is not None:
        key += f"+fallback-v2={models.model_cache_key(fallback_model)}"
    if page_markers:
        key += "+page-markers"
    if include_margins:
        key += "+margins"
    digest = f"{digest}\n{key}"
    model_digest = digest
    if not uses_models and any(e == "native" for _, e in plan):
        # A nominally native page can still need another method at run time.
        # Bind such outputs and in-progress blocks to the selected models.
        model_digest += f"+recovery-v2={models.model_cache_key(model)}"
        if fallback_model:
            model_digest += f"+fallback={models.model_cache_key(fallback_model)}"
    suffix = selection_suffix(pages)
    relative = pdf.relative_to(input_dir).with_suffix(suffix)
    formats = OUTPUT_DIRS if output_format == "both" else (output_format,)
    destinations = {}
    current = {}
    allow_legacy = (
        engine == models.DEFAULT_MODEL
        and fallback_model is None
        and not page_markers
        and not include_margins
    )
    for fmt in formats:
        destination = output / OUTPUT_DIRS[fmt] / relative
        if force or not is_current(
            pdf, digest, output, destination, fmt, allow_legacy=allow_legacy, model_digest=model_digest
        ):
            destinations[fmt] = destination
        else:
            current[fmt] = destination
    return Job(pdf, digest, destinations, engine, current, plan, uses_models, model_digest)
