import sys
from datetime import timedelta
from math import ceil
from threading import Event, Thread
from time import monotonic

from rich.console import Console, Group
from rich.live import Live
from rich.progress import (
    BarColumn,
    Progress as PageProgress,
    TaskProgressColumn,
    TextColumn,
)
from rich.text import Text


PHASE_LABELS = {
    "build": "Processing pages",
    "assemble": "Assembling document",
    "enrich": "Finalizing document",
}


class Progress:
    """Render a live display in a terminal and plain updates in logs."""

    def __init__(self):
        self.started_at = monotonic()
        self.processing_started_at = None
        self.phase = "Preparing PDF"
        self.last_update = (self.started_at, self.phase)
        self.console = Console(file=sys.stdout, markup=False, highlight=False)
        self.pages = PageProgress(
            BarColumn(
                bar_width=None, style="bright_black",
                complete_style="cyan", finished_style="green",
            ),
            TextColumn("{task.completed:.0f}/{task.total:.0f} pages"),
            TaskProgressColumn(text_format="{task.percentage:>5.1f}%", style="bold"),
            TextColumn("ETA", style="dim"),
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
        elapsed = timedelta(seconds=int(now - self.started_at))
        status = Text.assemble(
            (self.phase, "bold"), ("  ·  ", "dim"), (f"Elapsed {elapsed}", "dim")
        )
        idle = int(now - self.last_update[0])
        if idle >= 30:
            status.append(f"  ·  Last update {idle}s ago", style="dim")
        if not self.pages.tasks[0].visible:
            return status
        return Group(status, self.pages.get_renderable())

    def report_wait(self):
        while not self.finished.wait(30):
            updated_at, message = self.last_update
            now = monotonic()
            self.console.print(
                f"  {message} · {now - self.started_at:.0f}s elapsed · "
                f"{now - updated_at:.0f}s since last update"
            )

    def update(self, phase):
        self.phase = phase
        self.last_update = (monotonic(), phase)
        if self.live is None:
            self.console.print(f"  {phase}")

    def estimate_remaining(self, now, completed, total):
        if completed >= total:
            return "0:00:00"
        if self.processing_started_at is None:
            return "--:--:--"
        processing_time = now - self.processing_started_at
        if completed < 5 or processing_time < 30:
            return "--:--:--"
        seconds = ceil(processing_time * (total - completed) / completed)
        return str(timedelta(seconds=seconds))

    def on_event(self, event):
        if event.kind == "phase_started":
            if event.phase == "build":
                self.processing_started_at = monotonic()
            phase = PHASE_LABELS.get(event.phase)
            if phase is not None:
                self.update(phase)
        elif event.kind == "page_completed":
            completed, total = event.completed_pages, event.total_pages
            counter = f"{completed}/{total} pages processed ({completed / total:.1%})"
            now = monotonic()
            self.last_update = (now, counter)
            if self.live is None:
                self.console.print(f"  {counter}")
            else:
                self.pages.update(
                    self.page_task,
                    completed=completed,
                    total=total,
                    visible=True,
                    eta=self.estimate_remaining(now, completed, total),
                )
            if not event.success:
                self.console.print(f"  Error on page {event.page_no}", style="yellow")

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
