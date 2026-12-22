"""Localiza un fragmento del JSON y, si su zona es única, muestra un recorte del PDF."""

import argparse
import json
from contextlib import closing
from pathlib import Path

import pypdfium2 as pdfium


def find(collection, query, identifier, cell):
    """Busca en el texto exportado y conserva el documento y la página de cada resultado."""
    for doc in collection["documents"]:
        for page in doc["pages"]:
            for item in page["elements"]:
                if identifier and item["id"] != identifier:
                    continue
                targets = item["cells"] if item["type"] == "table" else [item]
                for target in targets:
                    if cell and [target.get("row"), target.get("column")] != cell:
                        continue
                    text = target.get("text", target.get("alt", ""))
                    if query and query.casefold() not in text.casefold():
                        continue
                    yield doc["pdf"], page["number"], item["id"], target


def crop(pdf, page_number, box, destination):
    with pdfium.PdfDocument(pdf) as doc, closing(doc[page_number - 1]) as page:
        w, h = page.get_size()
        left, top, right, bottom = box
        if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1):
            raise ValueError("Coordenadas fuera de la página.")
        # PDFium aplica los márgenes en el orden izquierda, abajo, derecha, arriba.
        margins = (left*w, (1-bottom)*h, (1-right)*w, top*h)
        with closing(page.render(scale=3, crop=tuple(max(0, m-12) for m in margins))) as bitmap:
            with destination.open("xb") as stream:
                bitmap.to_pil().save(stream, format="PNG")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("collection", type=Path)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--find", help="Texto de la cita, la celda o la figura")
    group.add_argument("--id", help="Identificador del elemento en el JSON")
    parser.add_argument("--cell", type=int, nargs=2, metavar=("FILA", "COLUMNA"))
    parser.add_argument("--input", type=Path, default=Path("input_pdfs"), help="Carpeta de los PDF originales")
    parser.add_argument("--crop", type=Path, help="Guarda una única coincidencia en un PNG nuevo")
    args = parser.parse_args()
    collection = json.loads(args.collection.read_text(encoding="utf-8"))
    if collection.get("schema_version") != 1:
        parser.error("Se necesita una exportación de la versión 1 del formato.")
    matches = list(find(collection, args.find, args.id, args.cell))
    if not matches:
        parser.error("Sin coincidencias.")
    for name, number, identifier, target in matches:
        label = f" · fila {target['row']} · columna {target['column']}" if "row" in target else ""
        print(f"{identifier} · página {number}{label} · {target['location']}")
        print(target.get("text", target.get("alt", "")))
    if args.crop:
        if len(matches) != 1 or not matches[0][3]["bbox"]:
            parser.error("El recorte requiere una coincidencia con zona conocida. Comprueba la página original.")
        name, number, _, target = matches[0]
        path = (args.input / name).resolve()
        if not path.is_relative_to(args.input.resolve()) or path.suffix.lower() != ".pdf":
            parser.error("El PDF debe estar en la carpeta de entrada.")
        try:
            crop(path, number, target["bbox"], args.crop)
        except (ValueError, OSError, pdfium.PdfiumError) as exc:
            parser.error(str(exc))


if __name__ == "__main__":
    main()
