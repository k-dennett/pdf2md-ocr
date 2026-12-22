"""Read selected pages once per method, then join the Markdown in physical order."""

from collections import Counter
from itertools import groupby

from pdf2md_ocr.checkpoints import Checkpoints
from pdf2md_ocr.critical import keep_first
from pdf2md_ocr.jobs import OUTPUT_DIRS, method_name
from pdf2md_ocr.reports import PageReview
from pdf2md_ocr.review import RenderedDocument
from pdf2md_ocr.routing import make_blocks


def checkpoints(job, output):
    fmt, dest = next(iter(job.destinations.items()))
    relative = dest.relative_to(output / OUTPUT_DIRS[fmt])
    return Checkpoints(output, relative, job.model_digest, job.destinations)


def describe(plan):
    counts = Counter(engine for _, engine in plan)
    return " · ".join(f"{method_name(e)}: {n}" for e, n in counts.items())


def preview(job, args):
    if not job.plan:
        return
    unit = "página" if len(job.plan) == 1 else "páginas"
    print(f"  {len(job.plan)} {unit} · {describe(job.plan)}")
    if args.force:
        return
    cache = checkpoints(job, args.output)
    blocks = make_blocks(job.plan, args.block_size)
    resumed = sum(len(block) for block in blocks if cache.load(block) is not None)
    if resumed == 1:
        print("  Se reutilizaría 1 página de un bloque completo.")
    elif resumed:
        print(f"  Se reutilizarían {resumed} páginas de bloques completos.")


def _extract_page(doc, number):
    if doc.sections is None:
        if len(doc.pages) != 1:
            raise ValueError("No se puede separar el contenido del bloque por página.")
        return doc.original
    return doc.recovered.get(number, doc.sections.get(number, ""))


def weak_reading(page):
    # Do not mistake a decorative border or a short title for failed OCR.
    return (
        bool({"truncated", "repetition", "unusual_characters", "detached_amounts"}.intersection(page.issues))
        or (page.body > 0 and not page.exported and "export_loss" in page.issues)
        or (not page.body and not page.margins and not page.tables and not page.images)
    )


def _lost_boundary(doc):
    if doc.sections is None:
        return True
    # A nested list can absorb the *next* page into its parent's Markdown.
    # The page numbers still match, but moving just the empty page would
    # leave its text duplicated on the preceding one.
    return any(
        page.body and not page.exported and "export_loss" in page.issues
        for page in doc.pages
    )


def _group(read, engine, start, end, model, progress):
    """Escalate only failed pages, retaining usable neighbours and both formats."""
    next_method = {"native": "layout", "layout": "vision", "vision": model}.get(engine)
    try:
        docs = read(engine, (start, end))
        numbers = list(range(start, end + 1))
        if not docs or any([p.number for p in doc.pages] != numbers for doc in docs.values()):
            raise ValueError("La lectura no coincide con las páginas solicitadas.")
    except Exception as exc:
        if not next_method:
            raise
        progress.update(
            f"Falló {method_name(engine)} en {start}-{end}. Se probará {method_name(next_method)}. {exc}"
        )
        yield from _group(read, next_method, start, end, model, progress)
        return

    separate = set()
    if start != end:
        for doc in docs.values():
            separate.update(doc.joined_pages)
        if any(_lost_boundary(doc) for doc in docs.values()):
            separate.update(numbers)
    if separate:
        # Group-level exports may lose page boundaries in nested Docling items.
        progress.update(f"Separando contenido unido entre páginas del PDF ({start} a {end}).")

    for i, number in enumerate(numbers):
        if number in separate:
            yield from _group(read, engine, number, number, model, progress)
            continue
        pages = {fmt: doc.pages[i] for fmt, doc in docs.items()}
        if next_method and all(weak_reading(p) for p in pages.values()):
            progress.update(f"Página {number} con lectura insuficiente. Se probará {method_name(next_method)}.")
            for n, results in _group(read, next_method, number, number, model, progress):
                for fmt, (alternative, recovered, _) in results.items():
                    original = _extract_page(docs[fmt], number)
                    if keep_first(pages[fmt], original, alternative):
                        pages[fmt].method = method_name(engine)
                        results[fmt] = original, pages[fmt], docs[fmt].notice
                        continue
                    if "detached_amounts" in pages[fmt].issues and "detached_amounts" not in recovered.issues:
                        recovered.issues.append("detached_amounts")
                        recovered.warnings.append(
                            "Se repitió la lectura porque los importes aparecían separados de sus rótulos. "
                            "Comprueba cada fila en el PDF."
                        )
                yield n, results
            continue
        for page in pages.values():
            page.method = method_name(engine)
        yield number, {
            fmt: (_extract_page(doc, number), pages[fmt], doc.notice)
            for fmt, doc in docs.items()
        }


def read_block(block, formats, read, model, progress):
    grouped = groupby(enumerate(block), key=lambda item: (item[1][1], item[1][0] - item[0]))
    sections = {fmt: {} for fmt in formats}
    pages = {fmt: [] for fmt in formats}
    notices = {fmt: [] for fmt in formats}
    for (engine, _), group in grouped:
        numbers = [number for _, (number, _) in group]
        if engine in {"blank", "background"}:
            for n in numbers:
                for fmt in formats:
                    sections[fmt][n] = ""
                    pages[fmt].append(PageReview(n, None, 0, 0, 0, 0, 0, [], method=method_name(engine)))
            continue
        for n, results in _group(read, engine, numbers[0], numbers[-1], model, progress):
            for fmt, (section, page, notice) in results.items():
                sections[fmt][n] = section
                pages[fmt].append(page)
                if notice and notice not in notices[fmt]:
                    notices[fmt].append(notice)
    documents = {}
    for fmt in formats:
        if list(sections[fmt]) != [n for n, _ in block]:
            raise ValueError("El bloque no conserva el orden de las páginas seleccionadas.")
        content = "\n\n".join(text for section in sections[fmt].values() if (text := section.strip("\n")))
        documents[fmt] = RenderedDocument(content, pages[fmt], sections[fmt], " ".join(notices[fmt]) or None)
    return documents


def iter_blocks(job, args, cache, read, model, progress):
    if not job.plan:
        yield read(job.engine, args.pages[0] if args.pages else None), 0
        return

    blocks = make_blocks(job.plan, args.block_size)
    for i, block in enumerate(blocks, 1):
        span = f"página {block[0][0]}" if len(block) == 1 else f"páginas {block[0][0]} a {block[-1][0]}"
        if block[-1][0] - block[0][0] + 1 != len(block):
            span = "páginas " + ", ".join(str(n) for n, _ in block)
        label = f"Bloque {i}/{len(blocks)} · {span}"
        docs = cache.load(block)
        if docs is not None:
            progress.start_block(label, "reutilizado")
            yield docs, len(block)
        else:
            progress.start_block(label, describe(block))
            docs = read_block(block, job.destinations, read, model, progress)
            # A multi-page read may span several opens of a file being replaced.
            job.check_source()
            cache.save(block, docs)
            yield docs, 0
    progress.finish_blocks()
