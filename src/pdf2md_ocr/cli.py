import argparse
import gc
import logging
import platform
import re
import sys
import traceback
from contextlib import redirect_stdout
from importlib.metadata import PackageNotFoundError, version
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

from pdf2md_ocr import models
from pdf2md_ocr.fallback import apply_retry, needs_retry
from pdf2md_ocr.headings import recover_headings
from pdf2md_ocr.images import generate_picture_images
from pdf2md_ocr.jobs import OUTPUT_DIRS, plan_job, record_digest
from pdf2md_ocr.native import create_native_converter
from pdf2md_ocr.progress import Progress
from pdf2md_ocr.reports import Review, load_review, report_path, save_review, write_report
from pdf2md_ocr.review import render_document


TOKENIZER_NOTICES = (
    "Add pad token =",
    "Add image token =",
    "Added grounding-related tokens",
    "Added chat tokens",
)


def load_converter(include_images, model, *, stop_loops=False):
    """Keep model initialization diagnostics other than known startup notices."""
    logger = logging.getLogger("torch.distributed.elastic.multiprocessing.redirects")

    def keep_record(record):
        return record.getMessage() != "NOTE: Redirects are currently not supported in MacOs."

    captured = StringIO()
    logger.addFilter(keep_record)
    try:
        with redirect_stdout(captured):
            return create_converter(include_images, model, stop_loops=stop_loops)
    finally:
        logger.removeFilter(keep_record)
        for line in captured.getvalue().splitlines():
            if not line.startswith(TOKENIZER_NOTICES) and not re.fullmatch(r"<[^<>]+>:\d+", line):
                print(line, flush=True)


def create_converter(include_images, model, *, stop_loops=False):
    if model == "native":
        return create_native_converter(include_images)

    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import VlmPipelineOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption
    from docling.pipeline.vlm_pipeline import VlmPipeline

    options = VlmPipelineOptions(
        vlm_options=models.vlm_options(model, stop_loops=stop_loops),
        generate_picture_images=generate_picture_images(include_images, model),
        images_scale=2.0,
    )
    converter = DocumentConverter(
        format_options={
            InputFormat.PDF: PdfFormatOption(
                pipeline_cls=VlmPipeline, pipeline_options=options
            )
        }
    )
    converter.initialize_pipeline(InputFormat.PDF)
    return converter


def render_output(result, output_format, args, token_limit, *, for_retry=False):
    from docling_core.types.doc import ImageRefMode

    image_mode = (
        ImageRefMode.EMBEDDED if output_format == "images" else ImageRefMode.PLACEHOLDER
    )
    return render_document(
        result, image_mode, images=output_format == "images",
        markers=args.page_markers, token_limit=token_limit,
        include_margins=args.include_margins, for_retry=for_retry,
    )


def token_budget(converter):
    return converter.format_to_options["pdf"].pipeline_options.vlm_options.model_spec.max_new_tokens


def retry_failed(page, reason):
    page.retry = f"{reason} Se conservó la primera lectura."
    page.issues.append("retry_failed")
    page.warnings.append("Quedó pendiente la segunda lectura. Repite el comando para reintentar.")


def retry_page(converter, number, targets, documents, job, args):
    result = converter.convert(job.pdf, page_range=(number, number))
    if result.status != "success" or set(result.document.pages) != {number}:
        raise ValueError("El modelo no devolvió la página solicitada.")
    for fmt, page in targets:
        try:
            candidate = render_output(result, fmt, args, token_budget(converter), for_retry=True)
            apply_retry(documents[fmt], page, candidate)
        except Exception as error:
            # A problem in the image exporter must not invalidate a text recovery.
            report_error(f"No se pudo revisar la página {number} ({fmt})", error, args.verbose)
            retry_failed(page, "Falló la revisión de la segunda lectura.")


def retry_pages(documents, job, args, converters, progress) -> float | None:
    targets = {}
    for fmt, doc in documents.items():
        if doc.sections is not None:
            for page in doc.pages:
                if needs_retry(page, expanded=page.number in doc.expanded):
                    targets.setdefault(page.number, []).append((fmt, page))
    if not targets:
        return None

    start = monotonic()
    # The primary pages have already been rendered. Keep only one MLX
    # converter resident, even when processing a batch with both formats.
    del converters[job.engine]
    gc.collect()
    model = method_name(args.fallback_model)
    progress.hide_pages()
    unit = "página" if len(targets) == 1 else "páginas"
    progress.update(f"Cargando {model} para una segunda lectura de {len(targets)} {unit}")
    try:
        converter = load_converter("images" in documents, args.fallback_model)
    except Exception as error:
        report_error(f"No se pudo cargar {model}", error, args.verbose)
        for group in targets.values():
            for _, page in group:
                retry_failed(page, "No se pudo iniciar el segundo modelo.")
        return monotonic() - start

    for index, number in enumerate(sorted(targets), 1):
        progress.update(f"Segunda lectura · página {number} ({index}/{len(targets)})")
        try:
            retry_page(converter, number, targets[number], documents, job, args)
        except Exception as error:
            report_error(f"Falló la segunda lectura de la página {number}", error, args.verbose)
            for _, page in targets[number]:
                retry_failed(page, "Falló la segunda lectura.")
        for fmt, page in targets[number]:
            label = "con imágenes" if fmt == "images" else "solo texto"
            progress.console.print(f"  Página {number} ({label}) · {page.retry}")
    del converter
    gc.collect()
    return monotonic() - start


def export_markdown(doc, output_format, job, args, started_at, reading_seconds, retry_seconds):
    if job.engine != "native":
        doc.format_ocr()
    markdown = doc.markdown(args.page_markers)
    destination = job.destinations[output_format]
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as temp_dir:
        temp_file = Path(temp_dir) / destination.name
        temp_file.write_text(markdown, encoding="utf-8")
        fallback = args.fallback_model if job.engine != "native" else None
        review = Review(
            method_name(job.engine), monotonic() - started_at, doc.pages, doc.notice,
            method_name(fallback) if fallback else None,
            reading_seconds=reading_seconds, retry_seconds=retry_seconds,
        )
        # An interruption between the two replacements must not leave a new
        # document marked as the result of a previous model or input.
        record_digest(args.output, destination, "")
        temp_file.replace(destination)
        save_review(args.output, destination, review, args.quality_report)
        if not any({"retry_failed", "heading_failed"}.intersection(page.issues) for page in doc.pages):
            record_digest(args.output, destination, job.digest)
    return review


def show_cached_reviews(job, args):
    warnings = []
    for destination in job.current.values():
        review = load_review(args.output, destination)
        if review is None:
            if args.quality_report or args.verbose:
                print(f"  Sin revisión previa para {destination}. Usa otra carpeta o --force para revisar.")
            continue
        warnings.extend(review.warnings())
        if args.quality_report and not report_path(args.output, destination).is_file():
            if args.dry_run:
                print(f"  Se guardaría el informe en {report_path(args.output, destination)}")
            else:
                write_report(args.output, destination, review)
    if warnings:
        print(f"  Avisos de la conversión anterior de {job.pdf}")
        for warning in dict.fromkeys(warnings):
            print(f"    {warning}")
    return bool(warnings)


def main():
    try:
        return run()
    except KeyboardInterrupt:
        print("\nConversión interrumpida.", file=sys.stderr)
        return 130


def parse_pages(value: str) -> tuple[int, int]:
    if re.fullmatch(r"[0-9]+-[0-9]+", value):
        start, end = map(int, value.split("-"))
        if 1 <= start <= end <= sys.maxsize:
            return start, end
    raise argparse.ArgumentTypeError("indica un rango válido a partir de la página 1, por ejemplo 1-10")


class SpanishHelp(argparse.HelpFormatter):
    def add_usage(self, usage, actions, groups, prefix=None):
        super().add_usage(usage, actions, groups, prefix or "Uso: ")


def build_parser():
    parser = argparse.ArgumentParser(
        description="Convierte archivos PDF a Markdown en tu Mac.",
        formatter_class=SpanishHelp,
        add_help=False,
        epilog="Prueba con pdf2md-ocr --input examples/sample.pdf --model granite-docling",
    )
    try:
        release = version("pdf2md-ocr")
    except PackageNotFoundError:
        release = "desarrollo"

    info = parser.add_argument_group("Ayuda y preparación")
    info.add_argument("-h", "--help", action="help", help="Muestra esta guía y termina.")
    info.add_argument(
        "--version", action="version", version=f"%(prog)s {release}",
        help="Muestra la versión instalada.",
    )
    action = info.add_mutually_exclusive_group()
    action.add_argument(
        "--doctor", action="store_true",
        help="Comprueba el Mac, las dependencias y el modelo seleccionado.",
    )
    action.add_argument(
        "--list-models", action="store_true", help="Muestra los modelos y el tamaño de cada descarga.",
    )
    action.add_argument(
        "--download-model", type=models.parse_model, nargs="?", const=True, metavar="NOMBRE",
        help="Descarga el modelo para usarlo sin conexión. Si omites el nombre, usa el de --model.",
    )
    action.add_argument(
        "--dry-run", action="store_true",
        help="Muestra el trabajo pendiente sin cargar modelos ni escribir archivos.",
    )
    conversion = parser.add_argument_group("Conversión")
    conversion.add_argument(
        "--input", type=Path, default=Path("input_pdfs"), metavar="RUTA",
        help="PDF o carpeta con subcarpetas. Por defecto se usa input_pdfs/.",
    )
    conversion.add_argument(
        "--output", type=Path, default=Path("output_markdown"), metavar="CARPETA",
        help="Guarda los resultados aquí. Por defecto se usa output_markdown/.",
    )
    conversion.add_argument(
        "--model", type=models.parse_model, metavar="NOMBRE",
        help="Modelo de OCR. Por defecto se usa unlimited-ocr-2.",
    )
    conversion.add_argument(
        "--fallback-model", type=models.parse_model, metavar="NOMBRE",
        help="Reintenta con otro modelo solo las páginas con señales de pérdida de texto.",
    )
    conversion.add_argument(
        "--mode", choices=("auto", "ocr"), default="auto",
        help="Lee el texto de los PDF sencillos (auto) o usa siempre el modelo (ocr).",
    )
    conversion.add_argument(
        "--format", choices=[*OUTPUT_DIRS, "both"], default="both",
        help="Solo texto (text), con imágenes (images) o ambas versiones (both, por defecto).",
    )
    conversion.add_argument(
        "--pages", type=parse_pages, metavar="INICIO-FIN",
        help="Convierte un rango de páginas, incluidos los extremos. Usa 3-3 para la página 3.",
    )
    conversion.add_argument(
        "--page-markers", action="store_true",
        help="Marca cada página del PDF en el Markdown con un comentario invisible.",
    )
    conversion.add_argument(
        "--include-margins", action="store_true",
        help="Incluye los encabezados y pies de página reconocidos por Docling.",
    )
    conversion.add_argument(
        "--quality-report", action="store_true",
        help="Guarda un informe por formato en reports/ con los avisos de cada página.",
    )
    conversion.add_argument(
        "--force", action="store_true",
        help="Reemplaza los resultados solicitados aunque el PDF no haya cambiado.",
    )
    conversion.add_argument(
        "--verbose", action="store_true",
        help="Muestra los PDF omitidos y los detalles de los errores.",
    )
    return parser


def report_error(context, error, verbose):
    # Docling wraps MLX import failures (including a missing Metal device) in a
    # generic "mlx-vlm is not installed" error. Surface the original diagnosis.
    reason = error
    if isinstance(error, ImportError) and "mlx-vlm" in str(error).lower():
        reason = error.__cause__ or error.__context__ or error
    print(f"{context}: {reason}", file=sys.stderr, flush=True)
    if "metal" in str(reason).lower():
        print("Usa una terminal nativa de macOS con acceso a la GPU.", file=sys.stderr)
    if verbose:
        traceback.print_exception(error)


def run():
    parser = build_parser()
    args = parser.parse_args()
    if args.list_models:
        models.list_models()
        return 0
    model = args.model or models.DEFAULT_MODEL
    if args.fallback_model == model:
        parser.error("Elige un modelo distinto al principal para --fallback-model.")
    if args.download_model:
        if args.download_model is not True:
            if args.model and args.model != args.download_model:
                parser.error("Elige un solo modelo para descargar.")
            model = args.download_model
        return models.download_model(model)
    if args.doctor:
        from pdf2md_ocr.doctor import run_doctor

        status = run_doctor(model)
        if args.fallback_model:
            status |= run_doctor(args.fallback_model)
        return status

    if args.output.exists() and not args.output.is_dir():
        parser.error(f"La salida debe ser una carpeta. Revisa la ruta {args.output}")
    if args.input.is_dir():
        input_dir = args.input
        pdfs = sorted(
            path for path in input_dir.rglob("*.pdf", case_sensitive=False) if path.is_file()
        )
        # On a case-sensitive volume, a.pdf and a.PDF can both exist but would
        # silently overwrite one another's Markdown and fingerprint.
        sources = {}
        for pdf in pdfs:
            stem = pdf.with_suffix("")
            if stem in sources:
                parser.error(
                    f"{sources[stem]} y {pdf} producirían el mismo archivo. Cambia un nombre "
                    "o convierte los PDF por separado en carpetas distintas."
                )
            sources[stem] = pdf
    elif args.input.is_file() and args.input.suffix.lower() == ".pdf":
        input_dir = args.input.parent
        pdfs = [args.input]
    else:
        parser.error(f"Indica un PDF o una carpeta existente. Revisa la ruta {args.input}")

    failed = 0
    cached_warnings = 0
    pending = []
    for pdf in pdfs:
        try:
            job = plan_job(
                pdf, input_dir, args.output, args.format, args.pages, args.force,
                model=model, mode=args.mode, page_markers=args.page_markers,
                include_margins=args.include_margins, fallback_model=args.fallback_model,
            )
            cached_warnings += show_cached_reviews(job, args)
        except OSError as error:
            report_error(f"Error al preparar {pdf}", error, args.verbose)
            failed += 1
            continue
        if job.destinations:
            pending.append(job)
        elif args.verbose:
            print(f"Omitido (al día): {pdf}")

    print(f"PDF encontrados: {len(pdfs)} · Pendientes: {len(pending)}", flush=True)
    if cached_warnings:
        print(f"PDF con avisos de conversiones anteriores: {cached_warnings}")
    if args.dry_run:
        for job in pending:
            print(f"Se convertiría {job.pdf} ({method_name(job.engine)})")
            if args.fallback_model and job.engine != "native":
                print(f"  Segunda lectura si hace falta: {method_name(args.fallback_model)}")
            for destination in job.destinations.values():
                print(f"  -> {destination}")
                if args.quality_report:
                    print(f"  -> {report_path(args.output, destination)}")
        return int(bool(failed))
    if any(job.engine != "native" for job in pending) and (
        platform.system(), platform.machine()
    ) != ("Darwin", "arm64"):
        parser.error("El OCR requiere un Mac con Apple Silicon y Python nativo para arm64.")

    converters = {}
    images_needed = {job.engine for job in pending if "images" in job.destinations}
    options = {"page_range": args.pages} if args.pages else {}
    completed = 0
    with_warnings = 0
    for index, job in enumerate(pending, 1):
        engine = job.engine
        initialized = engine in converters
        print(f"[{index}/{len(pending)}] {job.pdf} ({method_name(engine)})", flush=True)
        try:
            with Progress() as progress:
                if engine not in converters:
                    progress.update("Leyendo el texto del PDF" if engine == "native" else "Cargando el modelo")
                    if args.fallback_model and engine in {"granite_docling", "smoldocling"}:
                        converters[engine] = load_converter(engine in images_needed, engine, stop_loops=True)
                    else:
                        converters[engine] = load_converter(engine in images_needed, engine)
                    initialized = True
                converter = converters[engine]
                result = converter.convert(job.pdf, progress_callback=progress.on_event, **options)
                reading_seconds = monotonic() - progress.started_at
                if result.status != "success":
                    details = ", ".join(error.error_message for error in result.errors)
                    raise RuntimeError(f"{result.status.value} {details}".strip())
                if engine == "native" and not any(item.text.strip() for item in result.document.texts):
                    raise RuntimeError("No se extrajo texto del PDF. Vuelve a intentarlo con --mode ocr.")
                token_limit = None if engine == "native" else token_budget(converter)
                fallback = args.fallback_model if engine != "native" else None
                progress.update("Revisando las páginas")
                documents = {
                    fmt: render_output(result, fmt, args, token_limit, for_retry=bool(fallback))
                    for fmt in job.destinations
                }
                if engine != "native":
                    recover_headings(result.document, documents, converter, progress)
                del result, converter
                retry_seconds = None
                if fallback:
                    retry_seconds = retry_pages(documents, job, args, converters, progress)
                warnings = []
                for output_format, destination in job.destinations.items():
                    label = "solo texto" if output_format == "text" else "con imágenes"
                    progress.update(f"Guardando Markdown ({label})")
                    review = export_markdown(
                        documents[output_format], output_format, job, args, progress.started_at,
                        reading_seconds, retry_seconds,
                    )
                    progress.console.print(f"  Archivo guardado en {destination}")
                    progress.console.print(f"  {review.summary()}")
                    if args.verbose:
                        progress.console.print(f"  {review.durations()}")
                    warnings.extend(review.warnings())
                del documents
                if warnings:
                    with_warnings += 1
                    progress.console.print("  Conversión con advertencias. Compara con el PDF original.")
                    for warning in dict.fromkeys(warnings):
                        progress.console.print(f"    {warning}")
                completed += 1
        except Exception as error:
            if not initialized:
                report_error(f"Error al iniciar {method_name(engine)}", error, args.verbose)
                name = models.MODELS[model].cli_name
                print(f"Comprueba la instalación con pdf2md-ocr --doctor --model {name}.", file=sys.stderr)
                return 1
            failed += 1
            report_error(f"Error al procesar {job.pdf}", error, args.verbose)

    if pending or failed:
        print(f"Completados: {completed} · Con advertencias: {with_warnings} · Con errores: {failed}")
    return int(bool(failed))


def method_name(engine):
    return "texto del PDF" if engine == "native" else models.MODELS[engine].name
