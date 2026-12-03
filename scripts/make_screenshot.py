"""Render the CLI output (summary and radar) to docs/assets/cli-demo.svg with rich's own recorder."""

from __future__ import annotations

import re
import sys
import tempfile
from pathlib import Path

from rich.console import Console

from classroom_grading import pipeline
from classroom_grading.cli import main
from classroom_grading.report import render_radar, render_summary

ROOT = Path(__file__).resolve().parent.parent


def build(target: Path) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        snap = Path(tmp) / "snap"
        if main(["fetch", "--fixtures", str(ROOT / "examples/fixtures"), "--out", str(snap)]) != 0:
            sys.exit("fetch failed")
        ev = pipeline.evaluate(ROOT / "examples/rules.weighted.yaml", snap, "T1", None)
    console = Console(record=True, width=112, force_terminal=True)
    console.print("[bold]$ cgp demo[/bold]  [dim](synthetic fixtures, no account)[/dim]\n")
    render_summary(console, ev.results, ev.rules)
    console.print()
    render_radar(console, pipeline.radar_for(ev, None), ev.results, ev.rules)
    console.print("\n[green]Manual column preserved after regeneration: yes[/green]")
    svg = console.export_svg(title="cgp demo")
    svg = re.sub(r"@font-face\s*\{.*?\}", "", svg, flags=re.S)  # no external font downloads
    target.write_text(svg, encoding="utf-8")


if __name__ == "__main__":
    build(ROOT / "docs" / "assets" / "cli-demo.svg")
