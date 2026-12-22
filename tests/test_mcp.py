"""Check authorized folders, citations and the real stdio protocol, without model downloads."""

import asyncio
import io
import json
import os
import sys
import unittest
from contextlib import asynccontextmanager, closing, redirect_stdout
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pypdfium2 as pdfium

from pdf2md_ocr import cli
from pdf2md_ocr.library import Library, LibraryError

if __package__:
    from .test_native import add_text
else:
    from test_native import add_text


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.root = self.tmp / "inputs"
        self.name = "grupo A/Acta #1.pdf"
        self.pdf = self.root / self.name
        self.pdf.parent.mkdir(parents=True)
        with pdfium.PdfDocument.new() as doc:
            with closing(doc.new_page(500, 700)) as page:
                add_text(page, "El plazo consta en el articulo 15.", y=600)
                add_text(page, "Zona Abril Julio", y=525)
                add_text(page, "Sur 5 8", y=490)
                page.gen_content()
            with closing(doc.new_page(500, 700)) as page:
                page.gen_content()
            doc.save(self.pdf)
        self.other = self.tmp / "private.pdf"
        self.other.write_bytes(self.pdf.read_bytes())
        self.markdown = self.tmp / "entrada.md"
        self.markdown.write_text("<!-- Página 1 -->\n\nEl plazo consta en el artículo 16.\n\n"
                                 "| Zona | Abril | Julio |\n|---|---|---|\n| Sur | 5 | 8 |\n\n<!-- Página 2 -->\n")
        args = ["cmd", "--input", str(self.root), "--audit", str(self.markdown),
                "--export-json", "--output", str(self.tmp / "out")]
        with patch("sys.argv", args), redirect_stdout(io.StringIO()):
            self.assertEqual(cli.run(), 0)
        self.collection = self.tmp / "out/reports/critical/collection.json"

    def library(self):
        library = Library(self.root, self.collection)
        self.addCleanup(library.close)
        return library


class LibraryTests(Fixture):
    def test_reject_paths_outside_inventory_and_symlinks(self):
        (self.root / "external.pdf").symlink_to(self.other)
        (self.root / "folder").symlink_to(self.tmp, target_is_directory=True)
        lib = self.library()
        self.assertEqual(lib.list_documents()["total"], 1)
        for name in (str(self.other), "../private.pdf", "grupo A/../../private.pdf", "external.pdf",
                     "folder/private.pdf", "file:///etc/passwd", "grupo A\\Acta #1.pdf", "%2e%2e/private.pdf"):
            with self.subTest(name=name), self.assertRaises(LibraryError):
                lib.fragments(document=name)

    def test_block_link_substitution_after_startup(self):
        lib = self.library()
        self.pdf.unlink()
        self.pdf.symlink_to(self.other)
        with self.assertRaises(LibraryError):
            lib.fragments(document=self.name, page=1)

    def test_block_directory_substitution_after_startup(self):
        lib = self.library()
        moved = self.tmp / "moved"
        self.pdf.parent.rename(moved)
        self.pdf.parent.symlink_to(moved, target_is_directory=True)
        with self.assertRaises(LibraryError):
            lib.pending()

    def test_snapshot_must_belong_to_the_authorized_folder(self):
        original = json.loads(self.collection.read_text())
        for key, value in (("pdf", "../private.pdf"), ("href", "../private.pdf"), ("pdf", str(self.pdf))):
            data = json.loads(self.collection.read_text())
            data["documents"][0][key] = value
            self.collection.write_text(json.dumps(data))
            with self.assertRaises(LibraryError):
                Library(self.root, self.collection)
            self.collection.write_text(json.dumps(original))

    def test_stale_and_invalid_collections(self):
        lib = self.library()
        future = self.collection.stat().st_mtime + 5
        os.utime(self.pdf, (future, future))
        with self.assertRaises(LibraryError):
            lib.fragments(query="plazo")
        with self.assertRaises(LibraryError):
            Library(self.root, self.collection)
        self.collection.write_text('{"schema_version":2}')
        with self.assertRaises(LibraryError):
            Library(self.root, self.collection)

    def test_citation_review_and_search_filters(self):
        lib = self.library()
        hit, = lib.fragments(query="EL   PLAZO")["results"]
        self.assertEqual(hit["document"], self.name)
        self.assertEqual(hit["href"], "grupo%20A/Acta%20%231.pdf#page=1")
        self.assertEqual(hit["page"], 1)
        self.assertEqual(hit["review"]["priority"], 3)
        self.assertEqual(hit["review"]["pending"][0]["code"], "article")
        self.assertIsNone(hit["bbox"])
        self.assertEqual(lib.fragments(query="plazo", kind="cell")["total"], 0)
        self.assertEqual(lib.fragments(query="ARTI\u0301CULO", page=1)["total"], 1)
        self.assertEqual(lib.fragments(query="plazo", page=2)["total"], 0)
        with self.assertRaises(LibraryError):
            lib.fragments(query="  ")

    def test_recover_long_text_without_truncating_the_match(self):
        lib = self.library()
        text = "Línea " * 1600 + "objetivo"
        lib.index[self.name][1]["elements"][0]["text"] = text
        hits = lib.fragments(query="objetivo")
        self.assertIn("objetivo", hits["results"][0]["text"])
        self.assertTrue(hits["results"][0]["excerpt"])
        chunks = lib.fragments(document=self.name, page=1, kind="paragraph")["results"]
        self.assertEqual("".join(c["text"] for c in chunks), text)

    def test_table_and_blank_page(self):
        lib = self.library()
        c = lib.cell(self.name, 1, 1, 1, 3)
        self.assertEqual((c["text"], c["header"], c["row_label"]), ("8", "Julio", "Sur"))
        self.assertEqual(c["location"], "pdf_text")
        self.assertTrue(c["bbox"])
        with self.assertRaises(LibraryError):
            lib.cell(self.name, 1, 2, 1, 3)
        page = lib.fragments(self.name, 2)
        self.assertEqual(page["total"], 0)
        self.assertEqual(page["page_reference"]["page"], 2)

    def test_pagination_and_pending_details(self):
        lib = self.library()
        first = lib.fragments(self.name, 1, limit=1)
        rest = lib.fragments(self.name, 1, offset=first["next_offset"])
        self.assertEqual(first["total"], len(rest["results"])+1)
        self.assertIsNone(rest["next_offset"])
        pending = lib.pending(min_priority=3)["results"]
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["review"]["pending"][0]["reference"], "15")
        self.assertEqual(lib.pending(page=2)["total"], 0)

    def test_without_collection_never_reads_a_neighboring_markdown(self):
        self.pdf.with_suffix(".md").write_text("fuera de la colección")
        lib = Library(self.root)
        self.addCleanup(lib.close)
        self.assertEqual(lib.fragments(query="fuera")["documents_searched"], 0)
        with self.assertRaises(LibraryError):
            lib.fragments(document=self.name, page=1)


@unittest.skipUnless(find_spec("mcp"), "Optional MCP SDK is not installed")
class ProtocolTests(Fixture):
    @asynccontextmanager
    async def client(self, *flags, collection=True):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        snapshot = ["--collection", str(self.collection)] if collection else []
        params = StdioServerParameters(
            command=sys.executable,
            args=["-P", "-m", "pdf2md_ocr.mcp_server", "--root", str(self.root), *snapshot, *flags],
            env={"PYTHONPATH": os.environ.get("PYTHONPATH", "")},
        )
        async with stdio_client(params) as (reader, writer), ClientSession(reader, writer) as session:
            init = await session.initialize()
            self.assertEqual(init.serverInfo.name, "pdf2md-ocr")
            yield session

    def test_read_only_protocol_and_validation(self):
        async def exercise():
            async with self.client("--read-only") as client:
                names = {tool.name for tool in (await client.list_tools()).tools}
                self.assertEqual(names, {"list_documents", "search", "read_page", "get_cell", "list_pending"})
                for tool, request in (
                    ("convert_pdf", {"document": self.name}),
                    ("search", {"query": "plazo", "limit": 1000}),
                    ("read_page", {"document": "../private.pdf", "page": 1}),
                    ("list_documents", {"root": str(self.tmp)}),
                    ("search", {"query": "plazo", "source": "other"}),
                ):
                    self.assertTrue((await client.call_tool(tool, request)).isError)
                hit = await client.call_tool("search", {"query": "plazo", "limit": 1.0})
                self.assertEqual(hit.structuredContent["results"][0]["page"], 1)
                self.assertNotIn(str(self.tmp), str(hit.content))
                self.assertEqual(json.loads(hit.content[0].text), hit.structuredContent)
        asyncio.run(exercise())

    def test_convert_selection_without_collection(self):
        with pdfium.PdfDocument.new() as doc:
            for _ in range(3):
                with closing(doc.new_page(500, 700)) as page:
                    page.gen_content()
            doc.save(self.pdf)

        async def exercise():
            async with self.client(collection=False) as client:
                before = await client.call_tool("list_pending", {})
                self.assertIn("notice", before.structuredContent)
                args = {"document": self.name}
                result = await client.call_tool("convert_pdf", {**args, "pages": "1,3"})
                self.assertFalse(result.isError, result.content)
                self.assertEqual(result.structuredContent["summary"]["pages"], 2)
                page = await client.call_tool("read_page", {**args, "page": 3})
                self.assertEqual(page.structuredContent["page_reference"]["source"], "conversion")
                self.assertTrue((await client.call_tool("read_page", {**args, "page": 2})).isError)
            async with self.client(collection=False) as client:
                self.assertTrue((await client.call_tool("read_markdown", {**args, "page": 3})).isError)
        asyncio.run(exercise())

    def test_conversion_is_isolated_and_keeps_collection(self):
        async def exercise():
            async with self.client() as client:
                for request in ({"document": "../private.pdf"}, {"document": self.name, "pages": "3"},
                                {"document": self.name, "pages": "--force"},
                                {"document": self.name, "output": str(self.tmp)}):
                    self.assertTrue((await client.call_tool("convert_pdf", request)).isError)
                result = await client.call_tool("convert_pdf", {"document": self.name, "pages": "2"})
                self.assertFalse(result.isError, result.content)
                self.assertEqual(result.structuredContent["first_page"]["page"], 2)
                args = {"document": self.name, "page": 2}
                for source in ("collection", "conversion", "auto"):
                    r = await client.call_tool("read_page", {**args, "source": source})
                    self.assertEqual(r.structuredContent["page_reference"]["source"],
                                     "conversion" if source == "conversion" else "collection")
                md = await client.call_tool("read_markdown", args)
                self.assertEqual(md.structuredContent["markdown"].strip(), "")
                self.assertTrue((await client.call_tool("read_markdown", dict(args, page=1))).isError)
        snapshot = {p: p.read_bytes() for p in self.tmp.rglob("*") if p.is_file()}
        asyncio.run(exercise())
        self.assertEqual(snapshot, {p: p.read_bytes() for p in self.tmp.rglob("*") if p.is_file()})
