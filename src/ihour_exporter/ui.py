from __future__ import annotations

from pathlib import Path
from typing import Any

from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text


def make_console() -> Console:
    return Console(force_terminal=True, soft_wrap=True)


def print_menu(console: Console) -> None:
    title = Text("iHour Exporter", style="bold cyan")
    subtitle = Text("Your own time data, back in your hands", style="white")
    header = Text.assemble(title, "\n", subtitle)

    table = Table.grid(padding=(0, 2))
    table.add_column(justify="right", style="bold cyan", no_wrap=True)
    table.add_column(style="white")
    table.add_row("1", "Fresh cloud sync export")
    table.add_row("2", "Reprocess sync_pages_raw.json")
    table.add_row("3", "Decode Android .ihbak backup")
    table.add_row("4", "Analyze an export folder")
    table.add_row("5", "Run self-test")
    table.add_row("6", "Save/check/delete login")
    table.add_row("q", "Quit")

    body = Table.grid()
    body.add_row(header)
    body.add_row("")
    body.add_row(table)
    body.add_row("")
    body.add_row(Text("Local-first. Tokens stay in memory. Export folders stay yours.", style="dim"))

    console.print(Panel(body, border_style="cyan", box=box.ROUNDED, padding=(1, 2)))


def print_export_summary_panel(console: Console, out_dir: Path, summary: dict[str, Any]) -> None:
    table = Table.grid(padding=(0, 2))
    table.add_column(style="bold")
    table.add_column()
    table.add_row("Export folder", str(out_dir))
    table.add_row("Records", str(summary["record_count"]))
    table.add_row("Total hours", str(summary["total_hours"]))
    table.add_row("Date range", f"{summary['first_record_date']} -> {summary['last_record_date']}")
    console.print(Panel(table, title="Export complete", border_style="green", box=box.ROUNDED))


def print_error_panel(console: Console, error: Exception) -> None:
    console.print(Panel(str(error), title="Error", border_style="red", box=box.ROUNDED))


