"""Read back what a person typed into a previous workbook so regeneration never destroys it."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.worksheet.worksheet import Worksheet

ID_HEADER = "ID"
NAME_HEADER = "Student"
ORPHANS = "Manual_orphans"
ORPHAN_HEADERS = ("Course", "ID", "Student", "Column", "Value")


class UnreadableWorkbook(Exception):
    """The existing workbook cannot be read, so nothing may be written over it (exit code 3)."""


@dataclass
class Harvest:
    """Manual cells of one course sheet."""

    values: dict[str, dict[str, Any]] = field(default_factory=dict)  # student id -> column -> value
    names: dict[str, str] = field(default_factory=dict)  # student id -> last known name
    extra_columns: list[str] = field(default_factory=list)  # columns the person added by hand


def load_existing(path: Path) -> Workbook | None:
    """Open the previous workbook for in-place update. ``None`` when there is none yet."""
    if not path.exists():
        return None
    try:
        return load_workbook(path)
    except Exception as exc:
        raise UnreadableWorkbook(f"cannot read {path.name}: {type(exc).__name__}") from exc


def harvest_sheet(
    ws: Worksheet, manual_columns: Sequence[str], generated: Sequence[str]
) -> Harvest:
    """Collect manual columns (configured ones plus any extra header) keyed by student id."""
    headers = [c.value for c in ws[1]] if ws.max_row >= 1 else []
    if ID_HEADER not in headers:
        raise UnreadableWorkbook(f"sheet {ws.title!r} has no {ID_HEADER!r} column")
    id_col = headers.index(ID_HEADER)
    name_col = headers.index(NAME_HEADER) if NAME_HEADER in headers else None
    known = set(generated) | set(manual_columns)
    wanted = {
        i: str(h)
        for i, h in enumerate(headers)
        if h is not None and (str(h) in manual_columns or str(h) not in known)
    }
    harvest = Harvest(extra_columns=[h for h in wanted.values() if h not in manual_columns])
    for row in ws.iter_rows(min_row=2, values_only=True):
        sid = row[id_col] if id_col < len(row) else None
        if sid is None:
            continue
        key = str(sid)
        if name_col is not None and name_col < len(row) and row[name_col] is not None:
            harvest.names[key] = str(row[name_col])
        cells = {h: row[i] for i, h in wanted.items() if i < len(row) and row[i] not in (None, "")}
        if cells:
            harvest.values[key] = cells
    return harvest


def read_orphans(ws: Worksheet) -> list[tuple[Any, ...]]:
    """Rows of a previous ``Manual_orphans`` sheet (without its header)."""
    return [
        tuple(r) for r in ws.iter_rows(min_row=2, values_only=True) if any(v is not None for v in r)
    ]
