"""Flat CSV summary, one row per student per course. Deterministic bytes (golden-tested)."""

from __future__ import annotations

import csv
import io
from collections.abc import Sequence
from pathlib import Path

from ..rules.engine import CourseResult
from ..safety import write_private

FIELDS = (
    "course",
    "student_id",
    "student",
    "mean",
    "band",
    "flag",
    "method",
    "counted",
    "drafts_used",
    "handed_in",
    "overdue_missing",
    "late",
    "awaiting_grade",
    "last_activity",
)


def summary_text(results: Sequence[CourseResult]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(FIELDS)
    for course in sorted(results, key=lambda r: r.data.course.name):
        for s in course.students:
            writer.writerow(
                [
                    course.data.course.name,
                    s.student_id,
                    s.name,
                    "" if s.mean is None else f"{s.mean:.2f}",
                    s.band,
                    s.flag,
                    s.method,
                    s.counted,
                    s.drafts_used,
                    s.handed_in,
                    s.overdue_missing,
                    s.late,
                    s.awaiting_grade,
                    "" if s.last_activity is None else s.last_activity.date().isoformat(),
                ]
            )
    return buffer.getvalue()


def write_summary_csv(path: Path, results: Sequence[CourseResult]) -> None:
    write_private(path, summary_text(results).encode("utf-8"))
