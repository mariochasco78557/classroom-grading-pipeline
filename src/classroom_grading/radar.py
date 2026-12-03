"""At-risk detection ("who is falling behind") and the markdown digest."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from .rules.engine import CourseResult
from .rules.schema import Rules
from .timeutil import days_between

PreviousMeans = Mapping[tuple[str, str], float]


@dataclass(frozen=True)
class RadarEntry:
    course_id: str
    course: str
    student_id: str
    name: str
    reasons: tuple[str, ...]


def initials(name: str) -> str:
    """``Alex Example Tester`` -> ``A.E.T``. Digits are kept so synthetic ids stay distinguishable."""
    tokens = []
    for part in name.split():
        digits = "".join(ch for ch in part if ch.isdigit())
        tokens.append(part[0].upper() + digits)
    return ".".join(tokens)


def means_by_student(results: Sequence[CourseResult]) -> dict[tuple[str, str], float]:
    """(course id, student id) -> mean, for ``--previous`` comparisons."""
    return {
        (r.data.course.id, s.student_id): s.mean
        for r in results
        for s in r.students
        if s.mean is not None
    }


def compute_radar(
    results: Sequence[CourseResult],
    rules: Rules,
    now: datetime,
    previous: PreviousMeans | None = None,
) -> list[RadarEntry]:
    cfg = rules.radar
    entries: list[RadarEntry] = []
    for course in results:
        for row in course.students:
            reasons: list[str] = []
            if row.overdue_missing >= cfg.min_overdue_missing:
                reasons.append(f"{row.overdue_missing} overdue tasks without a hand-in")
            if row.mean is not None and row.mean < cfg.mean_below:
                reasons.append(f"mean {row.mean:.2f} is below {cfg.mean_below:g}")
            before = (previous or {}).get((course.data.course.id, row.student_id))
            if (
                before is not None
                and row.mean is not None
                and before - row.mean >= cfg.drop_vs_previous
            ):
                reasons.append(f"mean dropped from {before:.2f} to {row.mean:.2f}")
            if row.overdue_missing >= 1:
                if row.last_activity is None:
                    reasons.append("no hand-in at all yet")
                elif days_between(row.last_activity, now) >= cfg.days_without_activity:
                    days = days_between(row.last_activity, now)
                    reasons.append(f"no hand-in for {days} days")
            if reasons:
                entries.append(
                    RadarEntry(
                        course.data.course.id,
                        course.data.course.name,
                        row.student_id,
                        row.name,
                        tuple(reasons),
                    )
                )
    entries.sort(key=lambda e: (e.course, -len(e.reasons), e.name))
    return entries


def label(entry: RadarEntry, mode: str, position: int) -> str:
    if mode == "full":
        return entry.name
    if mode == "initials":
        return initials(entry.name)
    return f"student {position}"


def render_markdown(
    entries: Sequence[RadarEntry],
    results: Sequence[CourseResult],
    rules: Rules,
    now: datetime,
    term: str | None = None,
) -> str:
    """Deterministic digest. Names are shown as initials unless the rules say otherwise."""
    local = now.astimezone(ZoneInfo(rules.timezone))
    lines = ["# Radar: who is falling behind", ""]
    lines.append(
        f"Snapshot taken {local:%Y-%m-%d %H:%M} ({rules.timezone}). Names shown as: {rules.radar.names_in_digest}."
    )
    if term and term in rules.terms:
        deadline = rules.terms[term].grades_deadline
        left = (deadline - local.date()).days
        lines.append(f"Term {term}: grades due {deadline.isoformat()} ({left} days left).")
    lines.append("")
    for course in sorted(results, key=lambda r: r.data.course.name):
        mine = [e for e in entries if e.course_id == course.data.course.id]
        total = len(course.students)
        lines.append(f"## {course.data.course.name}: {len(mine)} of {total} students flagged")
        lines.append("")
        if not mine:
            lines.append("Nobody flagged.")
        for position, entry in enumerate(mine, start=1):
            who = label(entry, rules.radar.names_in_digest, position)
            lines.append(f"- **{who}**: " + "; ".join(entry.reasons))
        lines.append("")
    lines.append(
        "Deterministic output of the rules file. It proposes who to look at; a person decides."
    )
    return "\n".join(lines) + "\n"
