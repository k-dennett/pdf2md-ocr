import argparse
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

from pdf2md_ocr import models
from pdf2md_ocr.jobs import OUTPUT_DIRS, plan_job, record_digest
from pdf2md_ocr.native import create_native_converter
from pdf2md_ocr.progress import Progress


TOKENIZER_NOTICES = (
    "Add pad token =",
    "Add image token =",
    "Added grounding-related tokens",
    "Added chat tokens",
)


def load_converter(include_images, model):
    """Keep model initialization diagnostics other than known startup notices."""
    logger = logging.getLogger("torch.distributed.elastic.multiprocessing.redirects")

    def keep_record(record):
        return record.getMessage() != "NOTE: Redirects are currently not supported in MacOs."

    captured = StringIO()
    logger.addFilter(keep_record)
    try:
        with redirect_stdout(captured):
            return create_converter(include_images, model)
    finally:
        logger.removeFilter(keep_record)
        for line in captured.getvalue().splitlines():
            if not line.startswith(TOKENIZER_NOTICES) and not re.fullmatch(r"<[^<>]+>:\d+", line):
                print(line, flush=True)


def create_converter(include_images, model):
    if model == "native":
        return create_native_converter(include_images)

    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import VlmPipelineOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption
    from docling.pipeline.vlm_pipeline import VlmPipeline

    options = VlmPipelineOptions(
        vlm_options=models.vlm_options(model),
        generate_picture_images=include_images,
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


def export_markdown(document, destination, output_format, output, digest):
    from docling_core.types.doc import ImageRefMode

    image_mode = (
        ImageRefMode.EMBEDDED if output_format == "images" else ImageRefMode.PLACEHOLDER
    )
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as temp_dir:
        temp_file = Path(temp_dir) / destination.name
        document.save_as_markdown(temp_file, image_mode=image_mode)
        # An interruption between the two replacements must not leave a new
        # document marked as the result of a previous model or input.
        record_digest(output, destination, "")
        temp_file.replace(destination)
        record_digest(output, destination, digest)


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
    if args.download_model:
        if args.download_model is not True:
            if args.model and args.model != args.download_model:
                parser.error("Elige un solo modelo para descargar.")
            model = args.download_model
        return models.download_model(model)
    if args.doctor:
        from pdf2md_ocr.doctor import run_doctor

        return run_doctor(model)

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
    pending = []
    for pdf in pdfs:
        try:
            job = plan_job(
                pdf, input_dir, args.output, args.format, args.pages, args.force,
                model=model, mode=args.mode,
            )
        except OSError as error:
            report_error(f"Error al preparar {pdf}", error, args.verbose)
            failed += 1
            continue
        if job.destinations:
            pending.append(job)
        elif args.verbose:
            print(f"Omitido (al día): {pdf}")

    print(f"PDF encontrados: {len(pdfs)} · Pendientes: {len(pending)}", flush=True)
    if args.dry_run:
        for job in pending:
            print(f"Se convertiría {job.pdf} ({method_name(job.engine)})")
            for destination in job.destinations.values():
                print(f"  -> {destination}")
        return int(bool(failed))
    if any(job.engine != "native" for job in pending) and (
        platform.system(), platform.machine()
    ) != ("Darwin", "arm64"):
        parser.error("El OCR requiere un Mac con Apple Silicon y Python nativo para arm64.")

    converters = {}
    images_needed = {job.engine for job in pending if "images" in job.destinations}
    options = {"page_range": args.pages} if args.pages else {}
    completed = 0
    for index, job in enumerate(pending, 1):
        engine = job.engine
        print(f"[{index}/{len(pending)}] {job.pdf} ({method_name(engine)})", flush=True)
        try:
            with Progress() as progress:
                if engine not in converters:
                    progress.update("Leyendo el texto del PDF" if engine == "native" else "Cargando el modelo")
                    converters[engine] = load_converter(engine in images_needed, engine)
                converter = converters[engine]
                result = converter.convert(job.pdf, progress_callback=progress.on_event, **options)
                if result.status != "success":
                    details = ", ".join(error.error_message for error in result.errors)
                    raise RuntimeError(f"{result.status.value} {details}".strip())
                if engine == "native" and not any(item.text.strip() for item in result.document.texts):
                    raise RuntimeError("No se extrajo texto del PDF. Vuelve a intentarlo con --mode ocr.")
                for output_format, destination in job.destinations.items():
                    label = "solo texto" if output_format == "text" else "con imágenes"
                    progress.update(f"Guardando Markdown ({label})")
                    export_markdown(result.document, destination, output_format, args.output, job.digest)
                    progress.console.print(f"  Archivo guardado en {destination}")
                del result
                completed += 1
        except Exception as error:
            if engine not in converters:
                report_error(f"Error al iniciar {method_name(engine)}", error, args.verbose)
                name = models.MODELS[model].cli_name
                print(f"Comprueba la instalación con pdf2md-ocr --doctor --model {name}.", file=sys.stderr)
                return 1
            failed += 1
            report_error(f"Error al procesar {job.pdf}", error, args.verbose)

    print(f"Completados: {completed} · Con errores: {failed}")
    return int(bool(failed))


def method_name(engine):
    return "texto del PDF" if engine == "native" else models.MODELS[engine].name
