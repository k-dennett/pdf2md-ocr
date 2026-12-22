"""Comprueba una colección mediante un cliente MCP real, sin enviar datos a un asistente."""

import argparse
import asyncio
import json
import sys
from datetime import timedelta
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def call(client, tool, **arguments):
    result = await client.call_tool(tool, arguments)
    if result.isError or result.structuredContent is None:
        raise RuntimeError(f"Falló la herramienta {tool}.")
    return result.structuredContent


async def collect(client, tool, *, first=None, **arguments):
    rows = []
    while True:
        data = first if first is not None else await call(client, tool, limit=25, offset=len(rows), **arguments)
        first = None
        rows.extend(data["results"])
        if data["next_offset"] is None:
            assert len(rows) == data["total"]
            return rows
        assert data["results"] and data["next_offset"] == len(rows)


async def check(client, collection, convert):
    docs = collection["documents"]
    listing = await collect(client, "list_documents")
    inventory = {d["document"]: d["collection_pages"] for d in listing}
    pending = await collect(client, "list_pending")
    expected_pending = set()
    counts = dict(pages=0, fragments=0, cells=0, empty=0, quotes=0, cell_lookups=0, conversions=0)
    for index, doc in enumerate(docs, 1):
        name = doc["pdf"]
        assert inventory[name] == len(doc["pages"])
        checked_quote = checked_cell = False
        for page in doc["pages"]:
            number = page["number"]
            fields = dict(document=name, page=number)
            first = await call(client, "read_page", **fields, limit=25)
            ref = first["page_reference"]
            assert (ref["document"], ref["page"], ref["source"]) == (name, number, "collection")
            for key in ("status", "confidence", "priority", "stale"):
                assert ref["review"][key] == page["review"][key]
            rows = await collect(client, "read_page", first=first, **fields)
            expected = []
            for item in page["elements"]:
                for fragment in item.get("cells", [item]):
                    text = fragment.get("text", fragment.get("alt", ""))
                    for start in range(0, max(1, len(text)), 4000):
                        expected.append((item["id"], text[start:start+4000], fragment))
            assert len(rows) == len(expected)
            for row, (identifier, text, fragment) in zip(rows, expected):
                assert row["id"] == identifier and row["document"] == name and row["page"] == number
                assert row["text"] == text and row["bbox"] == fragment["bbox"]
                assert row["location"] == fragment["location"] and row["source"] == "collection"
                assert row["review"]["status"] == page["review"]["status"]
                if not checked_quote and row["type"] == "paragraph" and len(text.strip()) >= 20:
                    matches = await collect(client, "search", **fields, query=text.strip()[:40])
                    assert any(hit["id"] == identifier for hit in matches)
                    checked_quote = True
                    counts["quotes"] += 1
                if "row" in fragment:
                    assert (row["row"], row["column"]) == (fragment["row"], fragment["column"])
                    counts["cells"] += 1
                    if not checked_cell and row["row"] > 0:
                        cell = await call(client, "get_cell", **fields, table=row["table"],
                                          row=row["row"], column=row["column"])
                        assert cell["text"] == fragment["text"] and cell["id"] == identifier
                        checked_cell = True
                        counts["cell_lookups"] += 1
            if page["review"]["status"] == "pending":
                expected_pending.add((name, number, page["review"]["priority"]))
            counts["pages"] += 1
            counts["empty"] += not rows
            counts["fragments"] += len(rows)
        if convert and doc["pages"]:
            number = doc["pages"][0]["number"]
            result = await call(client, "convert_pdf", document=name, pages=str(number))
            args = dict(document=name, page=number)
            assert result["summary"]["pages"] == 1
            assert result["first_page"] == await call(client, "read_markdown", **args)
            for source in ("auto", "conversion"):
                data = await call(client, "read_page", source=source, **args)
                assert data["page_reference"]["source"] == ("collection" if source == "auto" else source)
            counts["conversions"] += 1
        unit = "página" if counts["pages"] == 1 else "páginas"
        print(f"PDF comprobados · {index} de {len(docs)} · {counts['pages']} {unit}", flush=True)
    assert len(pending) == len(expected_pending)
    assert {(r["document"], r["page"], r["review"]["priority"]) for r in pending} == expected_pending
    print(json.dumps({"documents": len(docs), "pending": len(pending), **counts}, ensure_ascii=False))


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--collection", type=Path, required=True)
    parser.add_argument("--convert", action="store_true", help="Convierte la primera página seleccionada de cada PDF.")
    args = parser.parse_args()
    command = ["-P", "-m", "pdf2md_ocr.mcp_server", "--root", str(args.root.resolve()),
               "--collection", str(args.collection.resolve())]
    if not args.convert:
        command.append("--read-only")
    params = StdioServerParameters(command=sys.executable, args=command)
    async with stdio_client(params) as streams, ClientSession(*streams, read_timeout_seconds=timedelta(minutes=31)) as client:
        await client.initialize()
        await check(client, json.loads(args.collection.read_text(encoding="utf-8")), args.convert)


if __name__ == "__main__":
    asyncio.run(main())
