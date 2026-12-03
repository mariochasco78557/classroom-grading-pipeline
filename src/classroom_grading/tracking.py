"""Append-only tracking CSV keyed by (term, course, student)."""

from __future__ import annotations

import csv
import io
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from .rules.engine import CourseResult
from .safety import write_private

COMPUTED = (
    "term",
    "course_id",
    "course",
    "student_id",
    "student",
    "mean",
    "band",
    "handed_in",
    "overdue_missing",
    "snapshot_at",
)
KEY = ("term", "course_id", "student_id")
DEFAULT_MANUAL = ("notes",)

Row = dict[str, str]


def rows_from_results(
    results: Sequence[CourseResult], term: str, snapshot_at: datetime
) -> list[Row]:
    out: list[Row] = []
    for course in results:
        for s in course.students:
            out.append(
                {
                    "term": term,
                    "course_id": course.data.course.id,
                    "course": course.data.course.name,
                    "student_id": s.student_id,
                    "student": s.name,
                    "mean": "" if s.mean is None else f"{s.mean:.2f}",
                    "band": s.band,
                    "handed_in": str(s.handed_in),
                    "overdue_missing": str(s.overdue_missing),
                    "snapshot_at": snapshot_at.isoformat(),
                }
            )
    return out


def _key(row: Row) -> tuple[str, str, str]:
    return (row["term"], row["course_id"], row["student_id"])


def merge_tracking(existing: Sequence[Row], new: Sequence[Row]) -> tuple[list[Row], int, int]:
    """Upsert ``new`` into ``existing``. Returns (rows, added, updated).

    Rows are never deleted. For a known key only the computed columns change; any other column
    (manual notes) is kept as is.
    """
    merged: dict[tuple[str, str, str], Row] = {_key(r): dict(r) for r in existing}
    added = updated = 0
    for row in new:
        key = _key(row)
        if key in merged:
            merged[key].update({k: row[k] for k in COMPUTED})
            updated += 1
        else:
            merged[key] = dict(row)
            added += 1
    return list(merged.values()), added, updated


def read_tracking(path: Path) -> tuple[list[str], list[Row]]:
    """Return (manual column names, rows). A missing file means no history yet."""
    if not path.exists():
        return list(DEFAULT_MANUAL), []
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        fields = list(reader.fieldnames or [])
        rows = [{k: (v or "") for k, v in r.items() if k is not None} for r in reader]
    manual = [f for f in fields if f not in COMPUTED] or list(DEFAULT_MANUAL)
    return manual, rows


def write_tracking(path: Path, manual: Sequence[str], rows: Sequence[Row]) -> None:
    buffer = io.StringIO()
    writer = csv.DictWriter(
        buffer, fieldnames=[*COMPUTED, *manual], lineterminator="\n", restval=""
    )
    writer.writeheader()
    writer.writerows(rows)
    write_private(path, buffer.getvalue().encode("utf-8"))


def update_tracking(
    path: Path, results: Sequence[CourseResult], term: str, snapshot_at: datetime
) -> tuple[int, int, int]:
    """Merge the current results into the CSV at ``path``. Returns (total rows, added, updated)."""
    manual, existing = read_tracking(path)
    merged, added, updated = merge_tracking(existing, rows_from_results(results, term, snapshot_at))
    if len(merged) < len(existing):  # pragma: no cover - guarded by construction
        raise RuntimeError("tracking rows must never decrease")
    write_tracking(path, manual, merged)
    return len(merged), added, updated
