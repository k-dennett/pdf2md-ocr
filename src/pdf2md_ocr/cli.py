import argparse
import gc
import logging
import platform
import re
import sys
import traceback
from contextlib import ExitStack, redirect_stdout
from importlib.metadata import PackageNotFoundError, version
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory, TemporaryFile
from time import monotonic

from pdf2md_ocr import models
from pdf2md_ocr.assembly import Assembly
from pdf2md_ocr.fallback import apply_retry, needs_retry
from pdf2md_ocr.headings import recover_headings
from pdf2md_ocr.images import generate_picture_images
from pdf2md_ocr.jobs import OUTPUT_DIRS, method_name, plan_job, record_digest
from pdf2md_ocr.native import create_native_converter, read_linear_text
from pdf2md_ocr.pipeline import checkpoints, describe, iter_blocks, preview, weak_reading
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
    if model in {"vision", "layout"}:
        from pdf2md_ocr.standard import create_standard_converter

        return create_standard_converter(include_images, model)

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


def render_output(result, output_format, args, token_limit, *, for_retry=False, structured=False):
    from docling_core.types.doc import ImageRefMode

    image_mode = (
        ImageRefMode.EMBEDDED if output_format == "images" else ImageRefMode.PLACEHOLDER
    )
    return render_document(
        result, image_mode, images=output_format == "images",
        markers=args.page_markers, token_limit=token_limit,
        include_margins=args.include_margins, for_retry=for_retry, structured=structured,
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


def retry_pages(documents, job, args, converters, progress, engine) -> float | None:
    targets = {}
    # If the first method produced nothing usable, let the hybrid pipeline
    # try the next method before asking the optional model for a comparison.
    escalate = set()
    if engine in {"layout", "vision"}:
        for pages in zip(*(doc.pages for doc in documents.values()), strict=True):
            if all(weak_reading(page) for page in pages):
                escalate.add(pages[0].number)
    for fmt, doc in documents.items():
        if doc.sections is not None:
            for page in doc.pages:
                if page.number not in escalate and needs_retry(page, expanded=page.number in doc.expanded):
                    targets.setdefault(page.number, []).append((fmt, page))
    if not targets:
        return None

    start = monotonic()
    # The primary pages have already been rendered. Keep only one MLX
    # converter resident, even when processing a batch with both formats.
    for key in models.MODELS:
        converters.pop(key, None)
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


class ConverterError(RuntimeError):
    """Stop a batch when its required model cannot be loaded."""


def convert_job(job, args, converters, images_needed, model, progress):
    reading_seconds = 0.0
    retry_seconds = None
    resumed = 0

    def read(engine, span):
        nonlocal reading_seconds, retry_seconds
        start = monotonic()
        if engine == "native" and job.plan and span:
            simple = read_linear_text(job.pdf, span, job.destinations)
            if simple:
                reading_seconds += monotonic() - start
                return simple
        if engine not in converters:
            progress.update(f"Preparando {method_name(engine)}")
            options = {}
            if args.fallback_model and engine in {"granite_docling", "smoldocling"}:
                options["stop_loops"] = True
            try:
                converters[engine] = load_converter(engine in images_needed, engine, **options)
            except Exception as exc:
                if engine in models.MODELS:
                    # Preserve the original import failure (for example, unavailable Metal).
                    report_error(f"Error al iniciar {method_name(engine)}", exc, args.verbose)
                    raise ConverterError(models.MODELS[engine].cli_name) from exc
                raise
        converter = converters[engine]
        options = {"page_range": span} if span else {}
        result = converter.convert(job.pdf, progress_callback=progress.on_event, **options)
        reading_seconds += monotonic() - start
        if result.status != "success":
            details = ", ".join(error.error_message for error in result.errors)
            raise RuntimeError(f"{result.status.value} {details}".strip())
        if engine == "native" and not any(item.text.strip() for item in result.document.texts):
            raise RuntimeError("No se extrajo texto del PDF. Vuelve a intentarlo con --mode ocr.")
        visual = engine in models.MODELS
        token_limit = token_budget(converter) if visual else None
        structured = engine in {"layout", "vision"}
        fallback = args.fallback_model if visual or structured else None
        documents = {
            fmt: render_output(
                result, fmt, args, token_limit, for_retry=bool(fallback), structured=structured,
            )
            for fmt in job.destinations
        }
        if visual:
            recover_headings(result.document, documents, converter, progress)
        del result, converter
        if fallback:
            duration = retry_pages(documents, job, args, converters, progress, engine)
            if duration is not None:
                retry_seconds = (retry_seconds or 0) + duration
        for doc in documents.values():
            if engine != "native":
                doc.format_ocr(defer_structure=bool(job.plan))
            for page in doc.pages:
                page.method = method_name(engine)
        if engine == "layout":
            from .columns import realign_documents

            realign_documents(job.pdf, documents)
        return documents

    # Stream completed blocks into private temporary files. A partial conversion
    # never replaces the previous Markdown, even on an interrupted second reading.
    with checkpoints(job, args.output) as cache, TemporaryDirectory(dir=args.output) as tmp:
        job.check_source()
        job.check_destinations()
        if args.force:
            cache.clear()
            # A forced refresh may be interrupted even if an older result
            # still matches the input. Leave its Markdown readable but pending.
            for destination in job.destinations.values():
                if destination.is_file():
                    record_digest(args.output, destination, "")
        with ExitStack() as stack:
            outputs = {
                fmt: Assembly(stack.enter_context(TemporaryFile(dir=tmp)), args.page_markers)
                for fmt in job.destinations
            }
            for documents, reused in iter_blocks(job, args, cache, read, model, progress):
                resumed += reused
                for fmt, doc in documents.items():
                    if job.plan:
                        outputs[fmt].add(doc)
                    else:
                        # An uninspectable PDF has only one full export and may
                        # contain items with no reliable page assignment.
                        outputs[fmt].pages = doc.pages
                        if doc.notice:
                            outputs[fmt].notices.append(doc.notice)
                        (Path(tmp) / fmt).write_text(doc.markdown(args.page_markers), encoding="utf-8")
            if job.plan:
                expected = [n for n, _ in job.plan]
                for fmt, output in outputs.items():
                    if [p.number for p in output.pages] != expected:
                        raise ValueError("La conversión no contiene todas las páginas en orden.")
                    output.write(Path(tmp) / fmt)
        job.check_source()
        job.check_destinations()
        warnings = []
        for fmt, destination in job.destinations.items():
            review = publish(
                job, args, outputs[fmt], Path(tmp) / fmt, destination, progress, cache,
                reading_seconds, retry_seconds, resumed,
            )
            warnings.extend(review.warnings())
    return warnings


def publish(job, args, output, source, destination, progress, cache, reading_seconds, retry_seconds, resumed):
    """Install a complete Markdown and only then mark its review as current."""
    fmt = source.name
    progress.update("Guardando Markdown " + ("solo texto" if fmt == "text" else "con imágenes"))
    destination.parent.mkdir(parents=True, exist_ok=True)
    methods = {p.method for p in output.pages}
    actual = next(iter(methods)) if len(methods) == 1 else method_name("hybrid")
    used_models = job.uses_models or any(
        p.method != method_name(planned) for p, (_, planned) in zip(output.pages, job.plan)
    )
    fallback = args.fallback_model if used_models else None
    review = Review(
        actual, monotonic() - progress.started_at, output.pages,
        " ".join(output.notices) or None, method_name(fallback) if fallback else None,
        reading_seconds=reading_seconds, retry_seconds=retry_seconds, resumed_pages=resumed,
    )
    job.check_source()
    job.check_destination(destination)
    record_digest(args.output, destination, "")
    source.replace(destination)
    save_review(args.output, destination, review, args.quality_report)
    if not any({"retry_failed", "heading_failed"}.intersection(page.issues) for page in review.pages):
        record_digest(args.output, destination, job.model_digest if used_models else job.digest)
        cache.clear(fmt)
    progress.console.print(f"  Archivo guardado en {destination}")
    progress.console.print(f"  {review.summary()}")
    if args.verbose:
        progress.console.print(f"  {review.durations()}")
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
        print(
            "\nConversión interrumpida. Repite el comando sin --force para reutilizar los bloques completos.",
            file=sys.stderr,
        )
        return 130


def parse_pages(value: str) -> tuple[tuple[int, int], ...]:
    ranges = []
    for part in value.split(","):
        match = re.fullmatch(r"([0-9]{1,19})(?:\s*-\s*([0-9]{1,19}))?", part.strip())
        if not match:
            raise argparse.ArgumentTypeError("indica páginas o rangos, por ejemplo 1,3,7-10")
        start, end = int(match[1]), int(match[2] or match[1])
        if not 1 <= start <= end <= sys.maxsize:
            raise argparse.ArgumentTypeError("indica páginas a partir de 1 y rangos en orden ascendente")
        ranges.append((start, end))
    merged = []
    for start, end in sorted(ranges):
        if merged and start <= merged[-1][1] + 1:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return tuple(merged)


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
        help="Elige el método para cada página (auto) o usa siempre el modelo visual (ocr).",
    )
    conversion.add_argument(
        "--format", choices=[*OUTPUT_DIRS, "both"], default="both",
        help="Solo texto (text), con imágenes (images) o ambas versiones (both, por defecto).",
    )
    conversion.add_argument(
        "--pages", type=parse_pages, metavar="PÁGINAS",
        help="Páginas o rangos inclusivos, por ejemplo 1,3,7-10. Se conserva el orden del PDF.",
    )
    conversion.add_argument(
        "--block-size", type=int, default=8, metavar="N",
        help="Guarda el avance cada N páginas seleccionadas (8 por defecto).",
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
    audit = parser.add_argument_group("Revisar datos críticos sin volver a convertir")
    audit.add_argument(
        "--audit", type=Path, metavar="MARKDOWN",
        help="Contrasta un Markdown o carpeta con los PDF de --input. Solo escribe informes en --output.",
    )
    audit.add_argument(
        "--reference", type=Path, metavar="MARKDOWN",
        help="Añade a --audit otra lectura por página. Útil para escaneos y tablas editables.",
    )
    audit.add_argument(
        "--check-paragraphs", action="store_true",
        help="Busca fragmentos de prosa omitidos o desplazados entre las páginas de --audit.",
    )
    audit.add_argument(
        "--fail-on", choices=("critical", "important", "any"),
        help="Termina con código 3 si quedan avisos críticos, importantes o de cualquier gravedad.",
    )
    audit.add_argument(
        "--export-json", action="store_true",
        help="Añade a --audit la procedencia de párrafos, tablas, celdas y figuras en collection.json.",
    )
    audit.add_argument(
        "--visual-review", action="store_true",
        help="Añade a --audit un informe HTML local para confirmar y corregir las lecturas.",
    )
    audit.add_argument(
        "--apply-review", type=Path, metavar="JSON",
        help="Aplica las decisiones exportadas a copias en reviewed/ e incluye el informe visual.",
    )
    conversion.add_argument(
        "--force", action="store_true",
        help="Reinicia la conversión sin reutilizar bloques ni resultados de los formatos solicitados.",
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
    if args.apply_review:
        args.visual_review = True
    if (args.visual_review or args.export_json or args.check_paragraphs) and not args.audit:
        parser.error("Usa --audit con la carpeta o el archivo Markdown que quieres revisar.")
    if args.reference and not args.audit:
        parser.error("--reference requiere --audit con el Markdown que quieres comprobar.")
    if args.fail_on and (not args.audit or args.dry_run):
        parser.error("--fail-on requiere --audit sin --dry-run para comprobar los informes finales.")
    if args.audit and (args.doctor or args.list_models or args.download_model or args.force
                       or args.fallback_model or args.model or args.mode != "auto"):
        parser.error("--audit solo revisa archivos existentes. Omite las opciones de conversión.")
    if args.list_models:
        models.list_models()
        return 0
    model = args.model or models.DEFAULT_MODEL
    if args.fallback_model == model:
        parser.error("Elige un modelo distinto al principal para --fallback-model.")
    if args.download_model:
        if (platform.system(), platform.machine()) != ("Darwin", "arm64"):
            parser.error("Descarga los modelos en un Mac con Apple Silicon. La revisión con --audit no los requiere.")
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

    if not 1 <= args.block_size <= sys.maxsize:
        parser.error("El tamaño de bloque debe ser un entero positivo.")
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

    if args.audit:
        from pdf2md_ocr.audit import run_audit

        for path in (args.audit, args.reference):
            if path and not (path.is_dir() or (len(pdfs) == 1 and path.is_file())):
                parser.error(f"Indica una carpeta o un archivo para un único PDF. Revisa la ruta {path}")
        return run_audit(pdfs, input_dir, args)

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
        except (OSError, ValueError) as error:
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
        total = [page for job in pending for page in job.plan]
        if total:
            print(f"Páginas seleccionadas en PDF pendientes: {len(total)} · {describe(total)}")
        for job in pending:
            print(f"Se convertiría {job.pdf} ({method_name(job.engine)})")
            try:
                preview(job, args)
            except OSError as error:
                report_error("No se pudo consultar el avance", error, args.verbose)
                failed += 1
            if args.fallback_model and job.uses_models:
                print(f"  Segunda lectura si hace falta: {method_name(args.fallback_model)}")
            for destination in job.destinations.values():
                print(f"  -> {destination}")
                if args.quality_report:
                    print(f"  -> {report_path(args.output, destination)}")
        return int(bool(failed))
    if any(job.uses_models or job.engine == "native" or any(e == "native" for _, e in job.plan)
           for job in pending) and (
        platform.system(), platform.machine()
    ) != ("Darwin", "arm64"):
        parser.error("La conversión requiere un Mac con Apple Silicon y Python nativo para arm64. "
                     "Puedes revisar el Markdown existente con --audit.")

    converters = {}
    images_needed = set()
    for job in pending:
        if "images" in job.destinations:
            images_needed.add(job.engine)
            if job.plan:
                images_needed.update(e for _, e in job.plan)
                images_needed.update(("layout", "vision", model))
    completed = 0
    with_warnings = 0
    for index, job in enumerate(pending, 1):
        print(f"[{index}/{len(pending)}] {job.pdf} ({method_name(job.engine)})", flush=True)
        try:
            with Progress() as progress:
                warnings = convert_job(job, args, converters, images_needed, model, progress)
                if warnings:
                    with_warnings += 1
                    progress.console.print("  Conversión con advertencias. Compara con el PDF original.")
                    for warning in dict.fromkeys(warnings):
                        progress.console.print(f"    {warning}")
                completed += 1
        except ConverterError as error:
            print(f"Comprueba la instalación con pdf2md-ocr --doctor --model {error}.", file=sys.stderr)
            return 1
        except Exception as error:
            failed += 1
            report_error(f"Error al procesar {job.pdf}", error, args.verbose)

    if pending or failed:
        print(f"Completados: {completed} · Con advertencias: {with_warnings} · Con errores: {failed}")
    return int(bool(failed))


if __name__ == "__main__":
    sys.exit(main())
