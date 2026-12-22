"""Read one PDF using the standard Docling pipeline and preserve page numbers."""

import sys
from pathlib import Path


def convert(pdf, target):
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import OcrMacOptions, PdfPipelineOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption
    from docling_core.types.doc.document import ContentLayer

    # Docling's automatic OCR regions, a local Spanish/English recognizer and
    # both content layers. No heuristics, fixes or routing from pdf2md-ocr.
    options = PdfPipelineOptions(
        enable_remote_services=False,
        do_ocr=True,
        ocr_options=OcrMacOptions(lang=["es-ES", "en-US"], recognition="accurate"),
    )
    converter = DocumentConverter(
        allowed_formats=[InputFormat.PDF],
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)},
    )
    result = converter.convert(pdf)
    if result.status != "success":
        raise RuntimeError(f"Docling no pudo completar la conversión de {pdf.name}.")
    pages = []
    for n in sorted(result.document.pages):
        md = result.document.export_to_markdown(
            page_no=n, included_content_layers={ContentLayer.BODY, ContentLayer.FURNITURE},
        )
        pages.append(f"<!-- Página {n} -->\n\n{md}")
    target.write_text("\n\n".join(pages) + "\n", encoding="utf-8")


if __name__ == "__main__":
    convert(Path(sys.argv[1]), Path(sys.argv[2]))
