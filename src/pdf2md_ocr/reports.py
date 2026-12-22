"""Save review counts and warnings alongside each independent output, never raw OCR."""

import json
from dataclasses import asdict, dataclass, field
from math import isfinite
from pathlib import Path
from tempfile import TemporaryDirectory

from pdf2md_ocr.confidence import SEVERITY, conversion_status
from pdf2md_ocr.jobs import digest_path
from pdf2md_ocr.progress import format_duration


@dataclass
class PageReview:
    number: int
    predicted: int | None
    body: int
    margins: int
    exported: int
    images: int
    tables: int
    warnings: list[str]
    issues: list[str] = field(default_factory=list)
    retry: str | None = None
    adjustments: list[str] = field(default_factory=list)
    method: str | None = None

    def resolve(self, code: str) -> None:
        index = self.issues.index(code)
        self.issues.pop(index)
        self.warnings.pop(index)


@dataclass
class Review:
    model: str
    seconds: float
    pages: list[PageReview]
    notice: str | None = None
    fallback_model: str | None = None
    reading_seconds: float | None = None
    retry_seconds: float | None = None
    resumed_pages: int = 0

    def warnings(self) -> list[str]:
        return ([self.notice] if self.notice else []) + [
            f"Página {page.number} · {message}" for page in self.pages for message in page.warnings
        ]

    def summary(self) -> str:
        pages = len(self.pages)
        images = sum(p.images for p in self.pages)
        tables = sum(p.tables for p in self.pages)
        extra = ""
        if self.resumed_pages == 1:
            extra = " · 1 página reutilizada"
        elif self.resumed_pages:
            extra += f" · {self.resumed_pages} páginas reutilizadas"
        if self.fallback_model:
            retries = sum(p.retry is not None for p in self.pages)
            extra += f" · {retries} {'segunda lectura' if retries == 1 else 'segundas lecturas'}"
        return (
            f"{pages} {'página' if pages == 1 else 'páginas'} · "
            f"{images} {'imagen' if images == 1 else 'imágenes'} · "
            f"{tables} {'tabla' if tables == 1 else 'tablas'}{extra} · {format_duration(self.seconds)}"
        )

    def durations(self) -> str:
        if self.reading_seconds is None:
            return ""
        parts = [f"Lectura principal {format_duration(self.reading_seconds)}"]
        if self.retry_seconds is not None:
            parts.append(f"Segunda lectura {format_duration(self.retry_seconds)}")
        other = max(0, self.seconds - self.reading_seconds - (self.retry_seconds or 0))
        parts.append(f"Revisión y guardado {format_duration(other)}")
        return " · ".join(parts)

    def markdown(self, name: str) -> str:
        warnings = self.warnings()
        lines = [
            "# Revisión de la conversión",
            "",
            f"`{name}` · {self.model}",
            "",
            self.summary(),
            "",
        ]
        if timings := self.durations():
            lines.extend([timings, ""])
        if self.fallback_model:
            lines.extend([f"## Segunda lectura · {self.fallback_model}", ""])
            attempts = [f"- Página {p.number} · {p.retry}" for p in self.pages if p.retry is not None]
            if attempts:
                lines.extend(attempts)
                lines.extend(["", "Comprueba el texto recuperado con el PDF original antes de usarlo."])
            else:
                lines.append("No se seleccionaron páginas para una segunda lectura.")
            lines.append("")
        adjustments = [
            f"- Página {p.number} · {' · '.join(p.adjustments)}"
            for p in self.pages if p.adjustments
        ]
        if adjustments:
            lines.extend(["## Cambios de formato", "", *adjustments, ""])
        lines.extend(["## Páginas que conviene revisar", ""])
        lines.extend(f"- {warning}" for warning in warnings)
        if not warnings:
            lines.append("No quedan avisos pendientes.")
        lines.extend(
            [
                "",
                "Compara las cifras, notas, imágenes y tablas con el PDF original. "
                "El OCR puede omitir texto o cambiar palabras sin que estos controles lo detecten.",
                "",
                "## Comparación por página",
                "",
                "Las cuatro columnas de texto cuentan palabras y números. "
                "«Modelo», «Cuerpo» y «Encabezado y pie» corresponden a la lectura principal. "
                "«Markdown», «Imágenes» y «Tablas» reflejan el resultado final. "
                "El formato de las tablas también puede cambiar los recuentos. "
                "El guion indica que no hay predicción del modelo visual. "
                "Las imágenes corresponden a las incrustadas en esta versión.",
                "",
                "Una señal grave de pérdida o discrepancia reduce la confianza. Para contrastar "
                "los datos de cada página, revisa el Markdown con `--audit`. La gravedad corresponde "
                "al aviso más urgente.",
                "",
                "| Página del PDF | Modelo | Cuerpo | Encabezado y pie | Markdown | Imágenes | Tablas | Avisos | Gravedad | Confianza | Método |",
                "|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|",
            ]
        )
        for p in self.pages:
            predicted = p.predicted if p.predicted is not None else "—"
            trust, level = conversion_status(p)
            lines.append(
                f"| {p.number} | {predicted} | {p.body} | {p.margins} | {p.exported} "
                f"| {p.images} | {p.tables} | {len(p.warnings)} | {SEVERITY[level]} | {trust} | {p.method or self.model} |"
            )
        return "\n".join(lines) + "\n"


def report_path(output: Path, destination: Path) -> Path:
    return output / "reports" / destination.relative_to(output).with_suffix(".revision.md")


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as folder:
        temp = Path(folder) / path.name
        temp.write_text(text, encoding="utf-8")
        temp.replace(path)


def write_report(output: Path, destination: Path, review: Review) -> None:
    path = report_path(output, destination)
    _write(path, review.markdown(destination.name))
    print(f"  Informe de revisión en {path}")


def save_review(output: Path, destination: Path, review: Review, requested: bool) -> None:
    path = digest_path(output, destination).with_suffix(".review.json")
    _write(path, json.dumps(asdict(review), ensure_ascii=False))
    # An existing report must not describe the previous conversion after a rerun.
    if requested or report_path(output, destination).is_file():
        write_report(output, destination, review)


def _valid_review(review: Review) -> bool:
    """A damaged optional review must not interrupt a batch or imply a clean result."""
    if not review.pages or not isinstance(review.model, str):
        return False
    if type(review.resumed_pages) is not int or not 0 <= review.resumed_pages <= len(review.pages):
        return False
    for label in (review.notice, review.fallback_model):
        if label is not None and not isinstance(label, str):
            return False
    for seconds in (review.seconds, review.reading_seconds, review.retry_seconds):
        if seconds is not None and (
            type(seconds) not in (int, float) or not isfinite(seconds) or seconds < 0
        ):
            return False
    for page in review.pages:
        counts = (page.number, page.body, page.margins, page.exported, page.images, page.tables)
        if any(type(n) is not int or n < 0 for n in counts) or not page.number:
            return False
        if page.predicted is not None and (type(page.predicted) is not int or page.predicted < 0):
            return False
        if page.retry is not None and not isinstance(page.retry, str):
            return False
        if page.method is not None and not isinstance(page.method, str):
            return False
        for messages in (page.warnings, page.issues, page.adjustments):
            if not isinstance(messages, list) or not all(isinstance(m, str) for m in messages):
                return False
    return review.seconds is not None


def load_review(output: Path, destination: Path) -> Review | None:
    path = digest_path(output, destination).with_suffix(".review.json")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        review = Review(
            model=data["model"],
            seconds=data["seconds"],
            notice=data.get("notice"),
            pages=[PageReview(**p) for p in data["pages"]],
            fallback_model=data.get("fallback_model"),
            reading_seconds=data.get("reading_seconds"),
            retry_seconds=data.get("retry_seconds"),
            resumed_pages=data.get("resumed_pages", 0),
        )
        return review if _valid_review(review) else None
    except (FileNotFoundError, KeyError, TypeError, ValueError, OverflowError):
        return None
