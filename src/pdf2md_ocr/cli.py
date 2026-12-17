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

from pdf2md_ocr.jobs import OUTPUT_DIRS, plan_job, record_digest
from pdf2md_ocr.progress import Progress


TOKENIZER_NOTICES = (
    "Add pad token =",
    "Add image token =",
    "Added grounding-related tokens",
    "Added chat tokens",
)


def load_converter(include_images):
    """Keep model initialization diagnostics other than known startup notices."""
    logger = logging.getLogger("torch.distributed.elastic.multiprocessing.redirects")

    def keep_record(record):
        return record.getMessage() != "NOTE: Redirects are currently not supported in MacOs."

    captured = StringIO()
    logger.addFilter(keep_record)
    try:
        with redirect_stdout(captured):
            return create_converter(include_images)
    finally:
        logger.removeFilter(keep_record)
        for line in captured.getvalue().splitlines():
            if not line.startswith(TOKENIZER_NOTICES) and not re.fullmatch(r"<[^<>]+>:\d+", line):
                print(line, flush=True)


def create_converter(include_images):
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import VlmConvertOptions, VlmPipelineOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption
    from docling.pipeline.vlm_pipeline import VlmPipeline

    options = VlmPipelineOptions(
        vlm_options=VlmConvertOptions.from_preset("unlimited_ocr2_mlx"),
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


def export_markdown(document, destination, output_format):
    from docling_core.types.doc import ImageRefMode

    image_mode = (
        ImageRefMode.EMBEDDED if output_format == "images" else ImageRefMode.PLACEHOLDER
    )
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as temp_dir:
        temp_file = Path(temp_dir) / destination.name
        document.save_as_markdown(temp_file, image_mode=image_mode)
        temp_file.replace(destination)


def main():
    try:
        return run()
    except KeyboardInterrupt:
        print("\nConversion interrupted.", file=sys.stderr)
        return 130


def parse_pages(value: str) -> tuple[int, int]:
    if re.fullmatch(r"[0-9]+-[0-9]+", value):
        start, end = map(int, value.split("-"))
        if 1 <= start <= end <= sys.maxsize:
            return start, end
    raise argparse.ArgumentTypeError("use START-END with 1 <= START <= END, e.g. 1-10")


def build_parser():
    parser = argparse.ArgumentParser(description="Convert PDFs to Markdown with local OCR.")
    try:
        release = version("pdf2md-ocr")
    except PackageNotFoundError:
        release = "development"
    parser.add_argument("--version", action="version", version=f"%(prog)s {release}")
    parser.add_argument(
        "--doctor", action="store_true",
        help="Check the local OCR environment and exit",
    )
    parser.add_argument(
        "--format", choices=[*OUTPUT_DIRS, "both"], default="both",
        help="Markdown output format (default: both)",
    )
    parser.add_argument(
        "--input", type=Path, default=Path("input_pdfs"),
        help="PDF file or directory to scan recursively (default: input_pdfs)",
    )
    parser.add_argument(
        "--output", type=Path, default=Path("output_markdown"),
        help="Base output directory (default: output_markdown)",
    )
    parser.add_argument(
        "--pages", type=parse_pages, metavar="START-END",
        help="Convert this inclusive page range, counting from 1, to separate files",
    )
    parser.add_argument(
        "--force", action="store_true",
        help="Regenerate requested formats even when the PDF is unchanged",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Show pending conversions without loading the model or writing files",
    )
    parser.add_argument(
        "--verbose", action="store_true",
        help="Show skipped PDFs and full error tracebacks",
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
        print("Run in a native macOS session with access to the GPU.", file=sys.stderr)
    if verbose:
        traceback.print_exception(error)


def run():
    parser = build_parser()
    args = parser.parse_args()
    if args.doctor:
        from pdf2md_ocr.doctor import run_doctor

        return run_doctor()

    if args.output.exists() and not args.output.is_dir():
        parser.error(f"Output must be a directory: {args.output}")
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
                    f"{sources[stem]} and {pdf} share an output name. Rename one PDF "
                    "or convert them individually into separate output directories."
                )
            sources[stem] = pdf
    elif args.input.is_file() and args.input.suffix.lower() == ".pdf":
        input_dir = args.input.parent
        pdfs = [args.input]
    else:
        parser.error(f"Input must be an existing PDF file or directory: {args.input}")

    failed = 0
    pending = []
    for pdf in pdfs:
        try:
            job = plan_job(pdf, input_dir, args.output, args.format, args.pages, args.force)
        except OSError as error:
            report_error(f"Error planning {pdf}", error, args.verbose)
            failed += 1
            continue
        if job.destinations:
            pending.append(job)
        elif args.verbose:
            print(f"Skipped (up to date): {pdf}")

    print(f"{len(pdfs)} PDFs found · {len(pending)} pending", flush=True)
    if args.dry_run:
        for job in pending:
            print(f"Would convert {job.pdf}")
            for destination in job.destinations.values():
                print(f"  -> {destination}")
        return int(bool(failed))
    if pending and (platform.system(), platform.machine()) != ("Darwin", "arm64"):
        parser.error("OCR requires macOS on Apple Silicon and a native arm64 Python.")

    converter = None
    include_images = any("images" in job.destinations for job in pending)
    options = {"page_range": args.pages} if args.pages else {}
    completed = 0
    for index, job in enumerate(pending, 1):
        print(f"[{index}/{len(pending)}] {job.pdf}", flush=True)
        try:
            with Progress() as progress:
                if converter is None:
                    progress.update("Loading model")
                    converter = load_converter(include_images)
                result = converter.convert(job.pdf, progress_callback=progress.on_event, **options)
                if result.status != "success":
                    details = ", ".join(error.error_message for error in result.errors)
                    raise RuntimeError(f"{result.status.value} {details}".strip())
                for output_format, destination in job.destinations.items():
                    label = "text" if output_format == "text" else "with images"
                    progress.update(f"Saving Markdown ({label})")
                    export_markdown(result.document, destination, output_format)
                    record_digest(args.output, destination, job.digest)
                    progress.console.print(f"  Saved {destination}")
                del result
                completed += 1
        except Exception as error:
            if converter is None:
                report_error("Error loading model", error, args.verbose)
                print("Run pdf2md-ocr --doctor to check your environment.", file=sys.stderr)
                return 1
            failed += 1
            report_error(f"Error processing {job.pdf}", error, args.verbose)

    print(f"Completed: {completed}. Failed: {failed}.")
    return int(bool(failed))
