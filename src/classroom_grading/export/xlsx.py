"""Workbook writer: one sheet per course, Summary, Legend and Manual_orphans.

Regeneration works in place on the previous workbook: generated sheets are rebuilt, manual columns are
re-attached by student id, and any sheet this tool does not generate is left untouched.
"""

from __future__ import annotations

import os
import tempfile
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.formatting.rule import CellIsRule, ColorScaleRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from .. import __version__
from ..rules.engine import CourseResult, StudentResult, TaskCell
from ..rules.schema import Rules
from .manual import ORPHAN_HEADERS, ORPHANS, Harvest, harvest_sheet, read_orphans

SUMMARY = "Summary"
LEGEND = "Legend"
RESERVED = {SUMMARY, LEGEND, ORPHANS}
FIXED = ("ID", "Student", "Mean", "Band", "Flag")
STATS = (
    "Method",
    "Counted",
    "Handed in",
    "Overdue missing",
    "Late",
    "Drafts used",
    "Awaiting grade",
    "Last activity",
)
HEADER_FILL = PatternFill("solid", fgColor="1F2937")
MANUAL_FILL = PatternFill("solid", fgColor="1D4ED8")
HEADER_FONT = Font(bold=True, color="FFFFFF")
BAND_COLOURS = ("F8B4B4", "FDE68A", "D9F99D", "A7F3D0", "6EE7B7")
_FORBIDDEN = "[]:*?/\\"


def sheet_title(name: str, taken: set[str]) -> str:
    """Excel sheet name: no forbidden characters, at most 31 characters, unique, not reserved."""
    clean = "".join("-" if ch in _FORBIDDEN else ch for ch in name).strip() or "Course"
    clean = clean[:31]
    candidate, n = clean, 2
    while candidate in taken or candidate in RESERVED:
        suffix = f" ({n})"
        candidate, n = clean[: 31 - len(suffix)] + suffix, n + 1
    return candidate


def assignment_headers(course: CourseResult) -> list[str]:
    """Unique column headers for the course's assignments."""
    seen: dict[str, int] = {}
    out = []
    for work in course.coursework:
        seen[work.title] = seen.get(work.title, 0) + 1
        out.append(work.title if seen[work.title] == 1 else f"{work.title} ({seen[work.title]})")
    return out


def _cell_value(cell: TaskCell) -> Any:
    if cell.status in ("graded", "draft"):
        return round(cell.grade10 or 0.0, 2)
    return {
        "turned_in": "turned in",
        "missing": "MISSING (0)" if cell.grade10 == 0.0 else "MISSING",
        "no_points": "no points",
    }.get(cell.status)


def _write_course(
    ws: Worksheet, course: CourseResult, rules: Rules, harvest: Harvest | None
) -> list[tuple[Any, ...]]:
    manual = [*rules.export.manual_columns, *(harvest.extra_columns if harvest else [])]
    works = assignment_headers(course)
    headers = [*FIXED, *manual, *STATS, *works]
    ws.append(headers)
    for idx, header in enumerate(headers, start=1):
        head = ws.cell(row=1, column=idx)
        head.font = HEADER_FONT
        head.fill = MANUAL_FILL if header in manual else HEADER_FILL
        head.alignment = Alignment(wrap_text=True, vertical="top")
        if header in manual:
            head.comment = Comment(
                "Manual column: preserved when the workbook is regenerated.", "cgp"
            )
    first_work = len(FIXED) + len(manual) + len(STATS) + 1
    for offset, work in enumerate(course.coursework):
        due = work.due.date().isoformat() if work.due else "no due date"
        text = f"category: {course.categories[work.id] or '-'}; max points: {work.max_points}; due: {due}"
        ws.cell(row=1, column=first_work + offset).comment = Comment(text, "cgp")
    used: set[str] = set()
    for row in course.students:
        saved = harvest.values.get(row.student_id, {}) if harvest else {}
        used.add(row.student_id)
        ws.append(_row_values(row, manual, saved))
        for offset, cell in enumerate(row.cells):
            if cell.status == "draft":
                ws.cell(row=ws.max_row, column=first_work + offset).font = Font(
                    italic=True, color="6B7280"
                )
    _format_course(ws, course, rules, len(headers))
    orphans: list[tuple[Any, ...]] = []
    if harvest:
        for sid, cells in harvest.values.items():
            if sid not in used:
                for col, value in cells.items():
                    orphans.append(
                        (course.data.course.name, sid, harvest.names.get(sid, ""), col, value)
                    )
    return orphans


def _row_values(row: StudentResult, manual: Sequence[str], saved: dict[str, Any]) -> list[Any]:
    last = "" if row.last_activity is None else row.last_activity.date().isoformat()
    return [
        row.student_id,
        row.name,
        row.mean,
        row.band,
        row.flag,
        *(saved.get(col) for col in manual),
        row.method,
        row.counted,
        row.handed_in,
        row.overdue_missing,
        row.late,
        row.drafts_used,
        row.awaiting_grade,
        last,
        *(_cell_value(c) for c in row.cells),
    ]


def _format_course(ws: Worksheet, course: CourseResult, rules: Rules, ncols: int) -> None:
    last_row = max(ws.max_row, 2)
    ws.freeze_panes = "C2"
    ws.auto_filter.ref = f"A1:{get_column_letter(ncols)}{last_row}"
    ws.column_dimensions["A"].hidden = False
    ws.column_dimensions["A"].width = 8
    ws.column_dimensions["B"].width = 20
    for idx in range(3, len(FIXED) + 1):
        ws.column_dimensions[get_column_letter(idx)].width = 11
    mean_range, band_range = f"C2:C{last_row}", f"D2:D{last_row}"
    ws.conditional_formatting.add(
        mean_range,
        ColorScaleRule(
            start_type="num",
            start_value=0,
            start_color="F87171",
            mid_type="num",
            mid_value=5,
            mid_color="FDE68A",
            end_type="num",
            end_value=10,
            end_color="4ADE80",
        ),
    )
    bands = rules.grading.bands
    for position, band in enumerate(bands):
        colour = BAND_COLOURS[min(position, len(BAND_COLOURS) - 1)]
        ws.conditional_formatting.add(
            band_range,
            CellIsRule(
                operator="equal",
                formula=[f'"{band.label}"'],
                fill=PatternFill("solid", bgColor=colour),
            ),
        )
    ws.conditional_formatting.add(
        f"E2:E{last_row}",
        CellIsRule(operator="equal", formula=['"CONFIRM"'], font=Font(bold=True, color="B91C1C")),
    )
    ws.conditional_formatting.add(
        f"A2:{get_column_letter(ncols)}{last_row}",
        CellIsRule(operator="equal", formula=['"MISSING"'], font=Font(bold=True, color="B91C1C")),
    )


def _write_summary(ws: Worksheet, results: Sequence[CourseResult], rules: Rules) -> None:
    labels = [b.label for b in rules.grading.bands]
    ws.append(
        [
            "Course",
            "Mode",
            "Students",
            "With a mean",
            "Class mean",
            *labels,
            "CONFIRM",
            "Overdue missing",
        ]
    )
    for idx in range(1, 8 + len(labels)):
        cell = ws.cell(row=1, column=idx)
        cell.font, cell.fill = HEADER_FONT, HEADER_FILL
    for course in sorted(results, key=lambda r: r.data.course.name):
        means = [s.mean for s in course.students if s.mean is not None]
        class_mean = round(sum(means) / len(means), 2) if means else None
        counts = [sum(1 for s in course.students if s.band == lab) for lab in labels]
        ws.append(
            [
                course.data.course.name,
                course.mode,
                len(course.students),
                len(means),
                class_mean,
                *counts,
                sum(1 for s in course.students if s.flag),
                sum(s.overdue_missing for s in course.students),
            ]
        )
    ws.freeze_panes = "B2"
    ws.column_dimensions["A"].width = 16
    ws.conditional_formatting.add(
        f"E2:E{max(ws.max_row, 2)}",
        ColorScaleRule(
            start_type="num",
            start_value=0,
            start_color="F87171",
            mid_type="num",
            mid_value=5,
            mid_color="FDE68A",
            end_type="num",
            end_value=10,
            end_color="4ADE80",
        ),
    )


def _write_legend(
    ws: Worksheet, rules: Rules, snapshot_at: datetime, fingerprint: str, term: str | None
) -> None:
    g = rules.grading
    rows: list[tuple[str, str]] = [
        ("Generated by", f"classroom-grading-pipeline {__version__}"),
        ("Snapshot taken", snapshot_at.isoformat()),
        ("Rules file sha256 (first 12)", fingerprint),
        ("Rules version / timezone", f"{rules.version} / {rules.timezone}"),
        ("Term", term or "all coursework"),
        ("Default mode", g.default_mode),
        ("Course overrides", ", ".join(f"{k}: {v.mode}" for k, v in g.courses.items()) or "none"),
        ("Drafts count", "yes, when no assigned grade exists" if g.include_drafts else "no"),
        ("Cap (0-10 scale)", f"{g.cap:g}"),
        ("Late penalty (points)", f"{g.late_penalty:g}"),
        ("Overdue and missing", g.missing_overdue),
        ("Categories", "; ".join(f"{n} {c.weight:g}" for n, c in g.categories.items()) or "none"),
        ("Bands", "; ".join(_band_text(i, g.bands) for i in range(len(g.bands)))),
        ("Flagged for confirmation", ", ".join(g.flag_for_confirmation) or "none"),
        (
            "Undated task counts as due",
            f"{rules.due.no_due_date_policy} (threshold {rules.due.class_threshold:g})",
        ),
        (
            "Cells",
            "italic grey = draft grade; MISSING = overdue without hand-in; blank = not due yet",
        ),
        (
            "Manual columns",
            "blue headers, preserved on regeneration; other sheets are left untouched",
        ),
        (
            "Decisions",
            "CONFIRM rows are proposals. A person sets final grades. No model is involved.",
        ),
    ]
    ws.append(["Item", "Value"])
    for key, value in rows:
        ws.append([key, value])
    for cell in ws[1]:
        cell.font, cell.fill = HEADER_FONT, HEADER_FILL
    ws.column_dimensions["A"].width = 30
    ws.column_dimensions["B"].width = 100


def _band_text(index: int, bands: Sequence[Any]) -> str:
    band = bands[index]
    return (
        f"{band.label} (below {band.below:g})"
        if band.below is not None
        else f"{band.label} (from {band.min:g})"
    )


def build_workbook(
    results: Sequence[CourseResult],
    rules: Rules,
    existing: Workbook | None,
    snapshot_at: datetime,
    fingerprint: str,
    term: str | None = None,
) -> Workbook:
    wb = existing if existing is not None else Workbook()
    if existing is None:
        wb.remove(wb.active)  # type: ignore[arg-type]
    old_orphans = read_orphans(wb[ORPHANS]) if ORPHANS in wb.sheetnames else []
    titles: dict[str, str] = {}
    taken: set[str] = set()
    for course in sorted(results, key=lambda r: r.data.course.name):
        title = sheet_title(course.data.course.name, taken)
        taken.add(title)
        titles[course.data.course.id] = title
    harvests: dict[str, Harvest | None] = {}
    for course in results:
        title = titles[course.data.course.id]
        harvests[course.data.course.id] = (
            harvest_sheet(
                wb[title],
                rules.export.manual_columns,
                [*FIXED, *STATS, *assignment_headers(course)],
            )
            if title in wb.sheetnames
            else None
        )
    for name in [SUMMARY, LEGEND, ORPHANS, *titles.values()]:
        if name in wb.sheetnames:
            del wb[name]
    summary = wb.create_sheet(SUMMARY, 0)
    _write_summary(summary, results, rules)
    legend = wb.create_sheet(LEGEND, 1)
    _write_legend(legend, rules, snapshot_at, fingerprint, term)
    new_orphans: list[tuple[Any, ...]] = []
    for position, course in enumerate(sorted(results, key=lambda r: r.data.course.name), start=2):
        ws = wb.create_sheet(titles[course.data.course.id], position)
        new_orphans.extend(_write_course(ws, course, rules, harvests[course.data.course.id]))
    merged = list(dict.fromkeys([*old_orphans, *new_orphans]))
    if merged:
        ws = wb.create_sheet(ORPHANS)
        ws.append(list(ORPHAN_HEADERS))
        for cell in ws[1]:
            cell.font, cell.fill = HEADER_FONT, HEADER_FILL
        for row in merged:
            ws.append(list(row))
    wb.properties.creator = "classroom-grading-pipeline"
    return wb


def save_atomic(wb: Workbook, path: Path) -> None:
    """Save to a temporary file in the same directory, then rename over the target."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(suffix=".xlsx", dir=path.parent)
    os.close(fd)
    try:
        wb.save(tmp)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
