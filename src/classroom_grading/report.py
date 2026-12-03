"""Terminal rendering with ``rich``. The same functions produce the screenshot in ``docs/assets``."""

from __future__ import annotations

from collections.abc import Sequence

from rich.console import Console
from rich.table import Table

from .radar import RadarEntry, label
from .rules.engine import CourseResult
from .rules.schema import Rules


def render_summary(console: Console, results: Sequence[CourseResult], rules: Rules) -> None:
    labels = [b.label for b in rules.grading.bands]
    table = Table(title="Grading summary (synthetic data)", title_justify="left")
    table.add_column("Course", style="bold", no_wrap=True)
    table.add_column("Mode")
    table.add_column("Students", justify="right")
    table.add_column("Class mean", justify="right")
    for name in labels:
        table.add_column(name, justify="right")
    table.add_column("CONFIRM", justify="right", style="red")
    table.add_column("Overdue", justify="right")
    for course in sorted(results, key=lambda r: r.data.course.name):
        means = [s.mean for s in course.students if s.mean is not None]
        mean = f"{sum(means) / len(means):.2f}" if means else "-"
        counts = [str(sum(1 for s in course.students if s.band == lab)) for lab in labels]
        table.add_row(
            course.data.course.name,
            course.mode,
            str(len(course.students)),
            mean,
            *counts,
            str(sum(1 for s in course.students if s.flag)),
            str(sum(s.overdue_missing for s in course.students)),
        )
    console.print(table)


def render_radar(
    console: Console,
    entries: Sequence[RadarEntry],
    results: Sequence[CourseResult],
    rules: Rules,
    limit: int = 6,
) -> None:
    total = sum(len(r.students) for r in results)
    table = Table(
        title=f"Radar: {len(entries)} of {total} students to look at", title_justify="left"
    )
    table.add_column("Course", style="bold", no_wrap=True)
    table.add_column("Student")
    table.add_column("Why")
    shown = 0
    for course in sorted(results, key=lambda r: r.data.course.name):
        mine = [e for e in entries if e.course_id == course.data.course.id]
        for position, entry in enumerate(mine, start=1):
            if shown >= limit:
                break
            who = label(entry, rules.radar.names_in_digest, position)
            table.add_row(entry.course, who, "; ".join(entry.reasons))
            shown += 1
    console.print(table)
    if len(entries) > shown:
        console.print(f"... and {len(entries) - shown} more in radar.md")
