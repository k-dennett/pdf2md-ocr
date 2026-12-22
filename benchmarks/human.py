"""Prepara el cotejo de referencias y un ensayo de revisión con y sin visor."""

import argparse
import csv
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

if __package__:
    from .evaluate import SPLITS, fixtures
    from .metrics import table_cells
else:
    from evaluate import SPLITS, fixtures
    from metrics import table_cells


LABELS = {
    "article": "Artículo", "deadline": "Plazo", "folio": "Folio", "date": "Fecha",
    "amount": "Importe", "name": "Nombre", "percent": "Porcentaje", "resolution": "Resolución",
}
PAGES = ("documento", "pagina", "cuerpo", "margenes", "datos", "celdas", "observacion")
FIELDS = ("grupo", "modo", "documento", "pagina", "campo", "respuesta")
GROUPS = {"A": ("agua", "archivo", "coro"), "B": ("radio", "bicicletas", "huerto")}
ORDERS = (
    (("A", "manual"), ("B", "asistida")),
    (("A", "asistida"), ("B", "manual")),
    (("B", "manual"), ("A", "asistida")),
    (("B", "asistida"), ("A", "manual")),
)
# Alter copies only. Keys for numbers in the table are exclusive to page 4.
EDITS = {
    "agua": {"deadline": "42", "54": "43", "43": "54"},
    "coro": {"article": "6", "8": "9"},
    "bicicletas": {"article": "5", "32": "28", "28": "32"},
    "huerto": {"deadline": "15", "51": "57"},
}

CHECK = """Cotejo independiente de las referencias
Abre cada PDF y el Markdown del mismo nombre en documentos/. Revisa una página por fila.
Compara el texto y el orden de lectura (cuerpo), el encabezado y el pie (margenes),
los valores de datos.md (datos) y cada cifra bajo su fila y columna (celdas).
Ignora diferencias de formato que conserven el contenido. Ante una duda, marca revisar.
En cotejo.csv anota ok o revisar en cada casilla vacía de esas cuatro columnas.
Deja los guiones tal como están. Si marcas revisar, explica en observacion dónde está
el problema y qué aparece en el PDF y en la transcripción. Mantén el orden.
Devuelve solo cotejo.csv en UTF-8. No incluyas nombres ni otros datos personales.
"""

TRIAL = """Comparación de dos formas de revisar documentos
Descomprime el ZIP completo y abre respuestas.csv como tabla UTF-8 separada por punto y coma.
Trabaja en orden, primero la carpeta 1 y después la 2. Usa solo lo que hay en cada carpeta.
En ambas tienes los PDF en pdf/ y el Markdown en lecturas/. Solo se revisan las páginas 1 y 4.
En la carpeta asistida abre también reports/critical/index.html en tu navegador.
La vista Todas incluye las páginas sin avisos. Comprueba cada valor en el PDF incluso
si hay una sugerencia. Basta con registrar tus decisiones en el CSV.

Usa un cronómetro externo igual en los dos bloques. En cada uno inicia el tiempo justo
antes de abrir el primer documento o el visor. Compara cada campo de la lista.
Para el plazo mira solo la cantidad. Para las celdas sigue la fila y la columna indicadas.
Escribe en respuesta "ok" si el Markdown coincide con el PDF. Si hay diferencia, escribe
solo el número entero correcto del PDF, sin unidades. Por ejemplo, si el PDF dice 96 horas
y la lectura dice 69 horas, escribe 96. Deja las otras columnas y el orden intactos.
Detén el cronómetro al completar el último campo del bloque. Registra los segundos
enteros en la fila Segundos y reinicia el cronómetro para el bloque siguiente.

Devuelve solo respuestas.csv en UTF-8. Avisa si hubo interrupciones o conocías la prueba.
Puedes contar qué te ayudó y qué te hizo perder tiempo. Omite datos personales.
"""


def write_sheet(path, header, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream, delimiter=";")
        writer.writerow(header)
        writer.writerows(rows)


def read_sheet(path, header):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        first = stream.readline()
        stream.seek(0)
        reader = csv.reader(stream, delimiter=";" if ";" in first else ",", strict=True)
        if tuple(next(reader, [])) != header:
            raise ValueError(f"Encabezado incorrecto en {path.name}.")
        return [[cell.strip() for cell in row] for row in reader]


def checklist(cases):
    for name, (case, _, _, _) in cases.items():
        for n, page in enumerate(case["pages"], 1):
            yield [name, str(n), "", "", "" if page["values"] else "-", "" if n == 4 else "-", ""]


def references(folder, cases):
    docs = folder / "documentos"
    docs.mkdir(parents=True)
    notes = ["# Datos por comprobar"]
    for name, (case, pdf, ref, _) in cases.items():
        shutil.copyfile(pdf, docs / pdf.name)
        shutil.copyfile(ref, docs / ref.name)
        notes.extend(["", f"## {name}", ""])
        for n, page in enumerate(case["pages"], 1):
            values = [f"{LABELS[k]} {v}" for k, v in page["values"].items()]
            notes.append(f"- Página {n} · " + (" · ".join(values) or "Ver tabla en el Markdown."))
    (folder / "datos.md").write_text("\n".join(notes) + "\n", encoding="utf-8")
    (folder / "LEEME.txt").write_text(CHECK, encoding="utf-8")
    write_sheet(folder / "cotejo.csv", PAGES, checklist(cases))


def sample(name, case, gold):
    """Return the reading and a separate answer key. Never give the key to the auditor."""
    edits = EDITS.get(name, {})
    text, table = gold[1], gold[4]
    key = {}
    for kind in ("article", "deadline"):
        phrase = case["pages"][0]["values"][kind]
        number = phrase.split()[0]
        key["1", LABELS[kind]] = number if kind in edits else "ok"
        if kind in edits:
            original = "artículo " + phrase if kind == "article" else phrase
            if text.count(original) != 1:
                raise ValueError(f"Campo ambiguo en {name}.")
            text = text.replace(original, original.replace(number, edits[kind], 1))
    # Substitute both sides of a swap in a single pass.
    lines = []
    for line in table.splitlines(keepends=True):
        if line.startswith("|"):
            line = "|".join(f" {edits[v.strip()]} " if v.strip() in edits else v for v in line.split("|"))
        lines.append(line)
    changed = "".join(lines)
    readings = table_cells(changed)
    for (row, column), (number,) in table_cells(table).items():
        key["4", f"{row} / {column}"] = "ok" if readings[row, column] == [number] else number
    return f"<!-- Página 1 -->\n{text}<!-- Página 4 -->\n{changed}", key


def trial_rows(order, samples):
    for group, mode in order:
        for name in GROUPS[group]:
            for (page, field), answer in samples[name][1].items():
                yield [group, mode, name, page, field], answer
        yield [group, mode, "-", "-", "Segundos"], None


def make_report(folder):
    subprocess.run([
        sys.executable, "-m", "pdf2md_ocr.cli", "--input", folder / "pdf",
        "--audit", folder / "lecturas", "--pages", "1,4", "--visual-review", "--output", folder,
    ], check=True, stdout=subprocess.DEVNULL)


def add_block(archive, folder, prefix, assisted):
    files = [*folder.glob("pdf/*.pdf"), *folder.glob("lecturas/*.md")]
    if assisted:
        report = folder / "reports" / "critical"
        files.extend([report / "index.html", *report.glob("pages/*.jpg")])
    for item in sorted(files):
        archive.write(item, f"{prefix}/{item.relative_to(folder)}")


def prepare(output, cases, samples):
    if output.exists():
        raise FileExistsError(output)
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        references(root / "referencias", cases)
        for group, names in GROUPS.items():
            folder = root / group
            (folder / "pdf").mkdir(parents=True)
            (folder / "lecturas").mkdir()
            for name in names:
                pdf = cases[name][1]
                shutil.copyfile(pdf, folder / "pdf" / pdf.name)
                (folder / f"lecturas/{name}.md").write_text(samples[name][0], encoding="utf-8")
            make_report(folder)
        output.mkdir(parents=True, exist_ok=False)
        shutil.make_archive(str(output / "referencias"), "zip", root / "referencias")
        for i, order in enumerate(ORDERS, 1):
            sheet = root / "respuestas.csv"
            write_sheet(sheet, FIELDS, (row + [""] for row, _ in trial_rows(order, samples)))
            with ZipFile(output / f"turno-{i}.zip", "x", ZIP_DEFLATED) as archive:
                archive.writestr("LEEME.txt", TRIAL)
                archive.write(sheet, sheet.name)
                for number, (group, mode) in enumerate(order, 1):
                    add_block(archive, root / group, f"{number}-{mode}", mode == "asistida")
    print(f"Listos el cotejo y los cuatro turnos en {output}. Las hojas están en blanco.")


def check_references(path, cases):
    rows = read_sheet(path, PAGES)
    expected = list(checklist(cases))
    if len(rows) != len(expected):
        raise ValueError("El cotejo debe tener una fila por cada una de las 60 páginas.")
    counts = Counter()
    for n, (row, template) in enumerate(zip(rows, expected), 2):
        if len(row) != len(PAGES) or row[:2] != template[:2]:
            raise ValueError(f"Documento o página fuera de orden en la fila {n}.")
        marks = []
        for value, fixed in zip(row[2:-1], template[2:-1]):
            allowed = (fixed,) if fixed else ("", "ok", "revisar")
            if value.lower() not in allowed:
                raise ValueError(f"Marca incorrecta en la fila {n}. Usa ok, revisar o deja el guion original.")
            marks.append(value.lower())
        if "revisar" in marks:
            if not row[-1]:
                raise ValueError(f"Falta explicar la diferencia en la fila {n}.")
            print(f"Revisar {row[0]}, página {row[1]} · fila {n}")
            counts["disputed"] += 1
        elif "" in marks:
            counts["blank"] += 1
        else:
            counts["ok"] += 1
    print(f"Páginas conformes {counts['ok']} · Con dudas {counts['disputed']} · Incompletas {counts['blank']}")
    return counts["ok"] == len(expected)


def score(path, samples):
    rows = read_sheet(path, FIELDS)
    for turn, order in enumerate(ORDERS, 1):
        key = list(trial_rows(order, samples))
        if [row[:-1] for row in rows] == [row for row, _ in key]:
            break
    else:
        raise ValueError(f"Filas alteradas, repetidas o ausentes en {path.name}. Usa el orden original.")
    result = {"manual": Counter(), "asistida": Counter()}
    for n, (row, (_, expected)) in enumerate(zip(rows, key), 2):
        stats = result[row[1]]
        value = row[-1].lower()
        integer = value.isascii() and value.isdecimal()
        if expected is None:
            if not integer or not int(value):
                raise ValueError(f"Faltan segundos enteros positivos en {path.name}, fila {n}.")
            stats["seconds"] = int(value)
        elif value != "ok" and not integer:
            raise ValueError(f"Indica ok o el número correcto en {path.name}, fila {n}.")
        elif expected == "ok":
            stats["controls"] += 1
            stats["false"] += value != "ok"
        elif value == "ok":
            stats["missed"] += 1
        elif int(value) == int(expected):
            stats["fixed"] += 1
        else:
            stats["wrong"] += 1
    return turn, result


def quality(s):
    changes = s["missed"] + s["fixed"] + s["wrong"]
    return (f"Aciertos {s['fixed']}/{changes} · Omisiones {s['missed']} · "
            f"Correcciones erróneas {s['wrong']} · Falsas alarmas {s['false']}/{s['controls']}")


def summarize(paths, samples):
    results = {}
    for path in paths:
        turn, pair = score(path, samples)
        if turn in results:
            raise ValueError(f"Turno {turn} repetido. Resume cada ronda de cuatro personas por separado.")
        results[turn] = pair
    deltas = []
    for turn, pair in sorted(results.items()):
        for mode, s in pair.items():
            print(f"Turno {turn} · {mode} · {s['seconds']} s · {quality(s)}")
        deltas.append(pair["manual"]["seconds"] - pair["asistida"]["seconds"])
    for mode in ("manual", "asistida"):
        stats = [pair[mode] for pair in results.values()]
        seconds = median(s["seconds"] for s in stats)
        print(f"Resumen · {mode} · Mediana {seconds:g} s · {quality(sum(stats, Counter()))}")
    print(f"Turnos {len(results)}/{len(ORDERS)} · Mediana de las diferencias "
          f"(manual menos asistida) {median(deltas):g} s")
    if len(results) < len(ORDERS):
        print("Ronda incompleta. Faltan turnos para equilibrar los métodos y el orden de lectura.")


def materials():
    cases = {item[0]["name"]: item for split in SPLITS for item in fixtures(split)}
    samples = {}
    for names in GROUPS.values():
        for name in names:
            case, _, _, gold = cases[name]
            samples[name] = sample(name, case, gold)
    return cases, samples


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    build = commands.add_parser("preparar", help="Generar cinco ZIP independientes en una carpeta nueva.")
    build.add_argument("--output", type=Path, default=Path("output_markdown/validacion"))
    commands.add_parser("cotejar", help="Comprobar las 60 páginas.").add_argument("hoja", type=Path)
    commands.add_parser("resumir", help="Comparar uno a cuatro turnos.").add_argument("hojas", nargs="+", type=Path)
    args = parser.parse_args()
    try:
        cases, samples = materials()
        if args.action == "preparar":
            prepare(args.output, cases, samples)
        elif args.action == "cotejar":
            return int(not check_references(args.hoja, cases))
        else:
            summarize(args.hojas, samples)
    except FileExistsError:
        parser.error("La carpeta ya existe. Usa --output con una carpeta nueva para conservar las respuestas.")
    except (ValueError, OSError, csv.Error, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    sys.exit(main())
