"""Assemble a document in page order without retaining all its images in RAM."""

from pdf2md_ocr.jobs import MODEL_FREE, method_name
from pdf2md_ocr.lists import format_lists
from pdf2md_ocr.outline import Outline
from pdf2md_ocr.review import markdown_counts


_PLAIN = {method_name(engine) for engine in MODEL_FREE}


class Assembly:
    """Apply cross-page formatting identically to fresh and resumed sections."""

    def __init__(self, stream, markers):
        self.stream = stream
        self.markers = markers
        self.outline = Outline()
        self.pages = []
        self.lengths = []
        self.previous = ""
        self.notices = []

    def add(self, doc):
        if doc.notice and doc.notice not in self.notices:
            self.notices.append(doc.notice)
        for page in doc.pages:
            n = page.number
            text = doc.sections[n].strip("\n")
            if page.method not in _PLAIN:
                previous = self.previous if self.pages and self.pages[-1].number == n - 1 else ""
                self.previous = text
                text = format_lists(text, previous=previous)
                if text != self.previous:
                    page.adjustments.append("Viñetas y niveles de lista")
                self.outline.add(n, text)
            else:
                self.previous = ""
            self.pages.append(page)
            self.lengths.append(self.stream.write(text.encode("utf-8")))

    def write(self, path):
        self.outline.finish()
        self.stream.seek(0)
        with path.open("w", encoding="utf-8") as output:
            for page, length in zip(self.pages, self.lengths, strict=True):
                text = self.stream.read(length).decode("utf-8")
                section = self.outline.apply(page.number, text)
                if section != text:
                    page.adjustments.append("Apartados reconocidos como títulos en el índice")
                    page.exported, page.images, page.tables = markdown_counts(section)
                if self.markers:
                    marker = f"<!-- Página {page.number} -->"
                    section = f"{marker}\n\n{section}" if section else marker
                if section:
                    if output.tell():
                        output.write("\n\n")
                    output.write(section)
