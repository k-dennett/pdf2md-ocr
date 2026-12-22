import sys
from math import ceil
from threading import Event, Thread
from time import monotonic

from rich.console import Console, Group
from rich.live import Live
from rich.progress import (
    BarColumn,
    Progress as PageProgress,
    TextColumn,
)
from rich.text import Text


PHASE_LABELS = {
    "build": "Procesando páginas",
    "assemble": "Uniendo páginas",
    "enrich": "Finalizando el documento",
}


def format_duration(seconds):
    """Keep long conversions in hours, even after the first day."""
    hours, remainder = divmod(int(seconds), 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours}:{minutes:02d}:{seconds:02d}"


class Progress:
    """Render a live display in a terminal and plain updates in logs."""

    def __init__(self):
        self.started_at = monotonic()
        self.processing_started_at = None
        self.phase = "Preparando PDF"
        self.block = None
        self.last_update = (self.started_at, self.phase)
        self.console = Console(file=sys.stdout, markup=False, highlight=False)
        self.pages = PageProgress(
            BarColumn(
                bar_width=None,
                style="bright_black",
                complete_style="cyan",
                finished_style="green",
            ),
            TextColumn("{task.fields[counter]}"),
            TextColumn("{task.fields[percentage]:>7}", style="bold"),
            TextColumn("Restante", style="dim"),
            TextColumn("{task.fields[eta]}", style="cyan"),
            console=self.console,
            expand=True,
        )
        self.page_task = self.pages.add_task("", total=None, visible=False)
        self.live = (
            Live(console=self.console, get_renderable=self.render, transient=True)
            if self.console.is_interactive
            else None
        )
        self.finished = Event()
        self.heartbeat = Thread(target=self.report_wait, daemon=True)

    def render(self):
        now = monotonic()
        elapsed = format_duration(now - self.started_at)
        status = Text.assemble((self.phase, "bold"), (f" · {elapsed} en total", "dim"))
        idle = int(now - self.last_update[0])
        if idle >= 30:
            status.append(f" · {idle} s sin cambios", style="dim")
        lines = [Text(self.block, style="cyan")] if self.block else []
        lines.append(status)
        if self.pages.tasks[0].visible:
            lines.append(self.pages.get_renderable())
        return Group(*lines)

    def start_block(self, label, detail):
        """Keep the overall position visible while Docling reports a subrange."""
        self.hide_pages()
        self.block = label
        self.update(detail if self.live is not None else f"{label} · {detail}")

    def finish_blocks(self):
        self.block = None
        self.hide_pages()

    def report_wait(self):
        while not self.finished.wait(30):
            updated_at, message = self.last_update
            now = monotonic()
            self.console.print(
                f"  {message} · {now - self.started_at:.0f} s en total · "
                f"{now - updated_at:.0f} s sin cambios"
            )

    def update(self, phase):
        self.phase = phase
        self.last_update = (monotonic(), phase)
        if self.live is None:
            self.console.print(f"  {phase}")

    def hide_pages(self):
        """The primary page count and ETA no longer apply during selective OCR."""
        self.pages.update(self.page_task, visible=False)

    def estimate_remaining(self, now, completed, total):
        if completed >= total:
            return "0:00:00"
        if self.processing_started_at is None:
            return "--:--:--"
        processing_time = now - self.processing_started_at
        if completed < 5 or processing_time < 30:
            return "--:--:--"
        seconds = ceil(processing_time * (total - completed) / completed)
        return format_duration(seconds)

    def on_event(self, event):
        if event.kind == "phase_started":
            if event.phase == "build":
                self.processing_started_at = monotonic()
            phase = PHASE_LABELS.get(event.phase)
            if phase is not None:
                self.update(phase)
        elif event.kind == "page_completed":
            completed, total = event.completed_pages, event.total_pages
            percentage = f"{100 * completed / total:.1f} %".replace(".", ",")
            unit = "página" if total == 1 else "páginas"
            counter = f"{completed}/{total} {unit}"
            summary = f"{counter} ({percentage})"
            now = monotonic()
            self.last_update = (now, summary)
            if self.live is None:
                self.console.print(f"  {summary}")
            else:
                self.pages.update(
                    self.page_task,
                    completed=completed,
                    total=total,
                    visible=True,
                    counter=counter,
                    percentage=percentage,
                    eta=self.estimate_remaining(now, completed, total),
                )
            if not event.success:
                self.console.print(
                    f"  Error en la página {event.page_no}", style="yellow"
                )

    def __enter__(self):
        if self.live is None:
            self.update(self.phase)
            self.heartbeat.start()
        else:
            self.live.start(refresh=True)
        return self

    def __exit__(self, *args):
        if self.live is None:
            self.finished.set()
            self.heartbeat.join()
        else:
            self.live.stop()
