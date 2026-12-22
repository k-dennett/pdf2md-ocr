"""Compara los modelos en macOS con tres PDF en español y sin conexión."""

import argparse
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path

from pdf2md_ocr.models import DEFAULT_MODEL, MODELS, parse_model


ROOT = Path(__file__).resolve().parents[1]
# Manually transcribed from the visible worksheet, including running text.
SAMPLE = """CIENCIAS NATURALES FICHA 01
¿Cuánto creció el poroto?
En el huerto del curso plantamos un poroto y medimos la altura del tallo cada tres días.
Para comparar las medidas, siempre usamos la misma regla y medimos desde la superficie
de la tierra hasta la punta del tallo.
Figura 1. Del primer brote a la aparición de las hojas.
Registro de observaciones
Día Altura del tallo Observación
1 1,5 cm Asoma el primer brote.
4 4,0 cm Se abren las dos primeras hojas.
7 8,5 cm Se observan seis hojas.
Para pensar
¿En qué intervalo creció más el tallo? Calcula cuánto creció del día 1 al día 4
y del día 4 al día 7. Compara ambos resultados y explica tu respuesta.
Ejemplo educativo con datos ficticios. 1 / 1"""

LETTER = """Visita a la biblioteca

Valparaíso, 18 de marzo de 2026

Estimadas familias del quinto año básico

El próximo miércoles 25 de marzo visitaremos la biblioteca
del barrio. Saldremos a las 09:15 y volveremos a las 12:30.
Cada estudiante podrá elegir dos libros para leer en casa.

La visita es gratuita. Los niños y niñas deben llevar una
botella de agua, una colación y su tarjeta de préstamo.
Quienes aún no tengan tarjeta podrán solicitarla ese día.

Por favor, envíen la autorización firmada antes del lunes.
Si necesitan más información, consulten en la secretaría
de la escuela entre las 08:30 y las 16:00.

Equipo de la biblioteca escolar"""

RECEIPT = """Comprobante de entrega

Folio 00831-B                 Fecha 14/08/2026
Sede Ñuñoa                   Sección 3

Artículos recibidos

12 cuadernos de 100 hojas a $1.250 cada uno
08 lápices de grafito a $350 cada uno
04 cajas de témpera a $2.490 cada una

Subtotal                     $27.760
Descuento                     $1.500
Total pagado                 $26.260

Revisó el pedido María José Muñoz.
Se entregaron 24 artículos en 2 bultos.
El código de retiro es Q7L-09A.

Conserve este comprobante durante 30 días."""

REFERENCES = {"sample": SAMPLE, "letter": LETTER, "receipt": RECEIPT}


def prepare_inputs(folder):
    from PIL import Image, ImageDraw, ImageFont

    shutil.copyfile(ROOT / "examples/sample.pdf", folder / "sample.pdf")
    for name, size, color in (("letter", 34, 25), ("receipt", 29, 120)):
        image = Image.new("L", (1240, 1754), 255)
        draw = ImageDraw.Draw(image)
        font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", size)
        box = draw.multiline_textbbox((90, 130), REFERENCES[name], font=font, spacing=23)
        assert box[2] < image.width and box[3] < image.height
        draw.multiline_text((90, 130), REFERENCES[name], fill=color, font=font, spacing=23)
        if name == "receipt":
            image = image.rotate(2, resample=Image.Resampling.BICUBIC, fillcolor=255)
        image.save(folder / f"{name}.pdf", resolution=150, quality=90)


def tokens(text):
    text = unicodedata.normalize("NFC", text.replace("<!-- image -->", "")).casefold()
    return re.findall(r"\d+(?:[.,]\d+)*|[^\W\d_]+", text)


def word_errors(expected, actual):
    """Minimum word insertions, deletions and substitutions."""
    previous = list(range(len(actual) + 1))
    for i, word in enumerate(expected, 1):
        row = [i]
        for j, candidate in enumerate(actual, 1):
            row.append(min(previous[j] + 1, row[-1] + 1, previous[j - 1] + (word != candidate)))
        previous = row
    return previous[-1]


def measure(model, folder, output, *, mode="ocr", include_margins=False):
    process = subprocess.run(
        [
            "/usr/bin/time", "-l", str(Path(sys.executable).with_name("pdf2md-ocr")),
            "--model", model, "--mode", mode, "--force",
            "--input", str(folder), "--output", str(output),
            *(["--include-margins"] if include_margins else []),
        ],
        env={**os.environ, "HF_HUB_OFFLINE": "1", "LC_ALL": "C"},
        stderr=subprocess.PIPE, text=True,
    )
    if process.returncode:
        raise SystemExit(process.stderr)
    seconds = float(re.search(r"([0-9.]+) real\b", process.stderr)[1])
    peak = int(re.search(r"(\d+)\s+peak memory footprint", process.stderr)[1])
    errors = {}
    for name, reference in REFERENCES.items():
        result = (output / "text" / f"{name}.md").read_text(encoding="utf-8")
        errors[name] = word_errors(tokens(reference), tokens(result))
    print(
        f"{MODELS[model].name} · {seconds:.2f} s · {peak / 1e9:.2f} GB · "
        f"Errores en ficha, carta y comprobante: {errors['sample']}, "
        f"{errors['letter']}, {errors['receipt']}",
        flush=True,
    )
    return seconds, peak, sum(errors.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=3, help="Número de rondas. Por defecto se hacen tres.")
    parser.add_argument("--model", action="append", type=parse_model, help="Elige un modelo. Puedes repetir esta opción.")
    parser.add_argument(
        "--mode", choices=("auto", "ocr"), default="ocr",
        help="Prueba la selección automática por página o fuerza el modelo visual (por defecto).",
    )
    parser.add_argument(
        "--include-margins", action="store_true",
        help="Incluye los encabezados y pies reconocidos para comparar con la página completa.",
    )
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("Indica al menos una ronda.")
    models = list(dict.fromkeys(args.model or ([DEFAULT_MODEL] if args.mode == "auto" else MODELS)))
    if args.mode == "auto":
        print("Modo automático. El modelo visual solo se usa si hace falta.", flush=True)
    results = {key: [] for key in models}
    words = sum(len(tokens(text)) for text in REFERENCES.values())
    if args.include_margins:
        print("Se incluyen encabezados y pies de página reconocidos.", flush=True)
    else:
        print("La referencia incluye los márgenes. Si se omiten, cuentan como diferencias.", flush=True)
    with tempfile.TemporaryDirectory() as temp:
        inputs = Path(temp) / "input"
        inputs.mkdir()
        prepare_inputs(inputs)
        for i in range(args.runs):
            offset = i % len(models)
            for key in models[offset:] + models[:offset]:
                results[key].append(
                    measure(key, inputs, Path(temp) / key, mode=args.mode, include_margins=args.include_margins)
                )

    for model, runs in results.items():
        times, peaks, counts = zip(*runs)
        print(
            f"{MODELS[model].name} · Mediana de tiempo {statistics.median(times):.1f} s · "
            f"Pico de memoria {max(peaks) / 1e9:.1f} GB · "
            f"Mediana de errores {statistics.median(counts)}/{words} "
            f"({statistics.median(counts) / words:.1%})"
        )


if __name__ == "__main__":
    main()
