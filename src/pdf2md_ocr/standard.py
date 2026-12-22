"""Local Docling layout analysis with optional full-page Apple Vision OCR."""


def create_standard_converter(include_images: bool, engine: str):
    """Build a reusable PDF converter without loading a vision-language model."""
    if engine not in {"layout", "vision"}:
        raise ValueError(f"Método de lectura desconocido: {engine}")

    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import OcrMacOptions, OcrMode, PdfPipelineOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption

    vision = engine == "vision"
    options = PdfPipelineOptions(
        enable_remote_services=False,
        do_ocr=vision,
        # Scans may carry a partial or broken text layer. Read the full page
        # instead of mixing those fragments with the recognized text.
        ocr_options=OcrMacOptions(
            mode=OcrMode.FULL_PAGE if vision else OcrMode.DEFAULT,
            lang=["es-ES", "en-US"],
            recognition="accurate",
        ),
        # Retain the page for coverage checks, even in a text-only run.
        generate_page_images=True,
        generate_picture_images=include_images,
        images_scale=2.0 if include_images else 1.0,
        ocr_batch_size=1,
        batch_polling_interval_seconds=0.05,
    )
    converter = DocumentConverter(
        allowed_formats=[InputFormat.PDF],
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)},
    )
    converter.initialize_pipeline(InputFormat.PDF)
    return converter
