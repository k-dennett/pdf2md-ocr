"""Run the existing offline converter with private, session-scoped inputs and outputs."""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from .library import LibraryError


async def convert(library, document, pages=None):
    import anyio
    import pypdfium2 as pdfium

    from .cli import parse_pages
    from .decisions import read_markdown
    from .jobs import selection_suffix

    try:
        ranges = parse_pages(pages) if pages is not None else None
    except argparse.ArgumentTypeError:
        raise LibraryError("Usa páginas como 1,3,7-10.") from None

    with TemporaryDirectory(prefix="pdf2md-mcp-") as folder:
        root = Path(folder)
        pdf = root / "source.pdf"
        with library.open_pdf(document) as stream, pdf.open("xb") as out:
            shutil.copyfileobj(stream, out)
        try:
            with pdfium.PdfDocument(pdf) as doc:
                count = len(doc)
        except pdfium.PdfiumError:
            raise LibraryError("No se pudo abrir el PDF.") from None
        if ranges and ranges[-1][1] > count:
            raise LibraryError(f"El PDF tiene {count} páginas. Revisa la selección.")
        command = [sys.executable, "-P", "-m", "pdf2md_ocr.cli", "--input", str(pdf),
                   "--output", str(root / "out")]
        if ranges:
            command.extend(["--pages", pages])
        markdown = root / "out/text" / pdf.with_suffix(selection_suffix(ranges)).name
        # Docling and native libraries can write directly to fd 1. Keep their
        # output and stdin completely separate from the MCP transport.
        try:
            with anyio.fail_after(1800):
                for args in (["--format", "text", "--page-markers"],
                             ["--audit", str(markdown), "--export-json"]):
                    await anyio.run_process(
                        [*command, *args], cwd=root, env={**os.environ, "HF_HUB_OFFLINE": "1"},
                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    )
        except TimeoutError:
            raise LibraryError("Conversión demasiado larga. Solicita menos páginas.") from None
        except subprocess.CalledProcessError:
            raise LibraryError("Falló la conversión local. Comprueba los modelos instalados y prueba con la terminal.") from None

        result = json.loads((root / "out/reports/critical/collection.json").read_text())
        doc = result["documents"][0]
        blocks = read_markdown(markdown)[2]
        # Commit only a successful conversion of an unchanged document.
        with library.open_pdf(document):
            pass
        for page in doc["pages"]:
            number = page["number"]
            for element in page["elements"]:
                element["id"] = document + element["id"][len(pdf.name):]
            library.converted.setdefault(document, {})[number] = page
            library.markdown[document, number] = blocks[number]["text"]
        first = doc["pages"][0]["number"]
        return {"document": document, "total_pages": count, "summary": doc["summary"],
                "first_page": library.read_markdown(document, first)}
