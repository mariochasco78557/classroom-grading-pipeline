"""Deterministic grading engine: normalise, due/overdue, category weights, bands, flags.

No randomness, no clock access (``now`` is a parameter) and no model calls. Every result row carries a
``method`` string so a person can audit how its mean was obtained.
"""

from __future__ import annotations

import math
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from ..models import CourseData, CourseWork, Submission
from ..timeutil import end_of_day, start_of_day
from .schema import Band, Rules

CellStatus = Literal["graded", "draft", "turned_in", "missing", "pending", "no_points"]


@dataclass(frozen=True)
class TaskCell:
    coursework_id: str
    status: CellStatus
    grade10: float | None  # value used in the mean (0.0 for a counted missing task), else None
    late: bool = False


@dataclass(frozen=True)
class StudentResult:
    student_id: str
    name: str
    mean: float | None
    band: str
    flag: str
    method: str
    counted: int
    drafts_used: int
    handed_in: int
    overdue_missing: int
    late: int
    awaiting_grade: int
    last_activity: datetime | None
    cells: tuple[TaskCell, ...]


@dataclass(frozen=True)
class CourseResult:
    data: CourseData
    mode: Literal["simple", "weighted"]
    coursework: tuple[CourseWork, ...]
    categories: Mapping[str, str]  # coursework id -> category name
    due: Mapping[str, bool]  # coursework id -> counts as due
    students: tuple[StudentResult, ...]


def fold(text: str) -> str:
    """Lower-case and strip accents, so ``Evaluación`` matches ``evaluacion``."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def round_half_up(value: float, places: int = 2) -> float:
    """Round halves upward (``round`` uses banker's rounding, which surprises teachers at a cut)."""
    exp = Decimal(1).scaleb(-places)
    return float(Decimal(repr(value)).quantize(exp, rounding=ROUND_HALF_UP))


def normalise(raw: float, max_points: float, cap: float) -> float:
    """Grade on a 0 to 10 scale, never below 0 and never above ``cap`` (extra credit is capped)."""
    return max(0.0, min(cap, raw / max_points * 10))


def band_for(mean: float, bands: Sequence[Band]) -> Band:
    """Band of an already rounded mean. A mean equal to a cut belongs to the upper band."""
    chosen = bands[0]
    for band in bands[1:]:
        if band.min is not None and mean >= band.min:
            chosen = band
    return chosen


def band_index(mean: float, bands: Sequence[Band]) -> int:
    return list(bands).index(band_for(mean, bands))


def assign_category(title: str, topic: str | None, rules: Rules) -> str:
    """First matching category wins; matching is accent and case insensitive."""
    title_f, topic_f = fold(title), fold(topic or "")
    for name, category in rules.grading.categories.items():
        match = category.match
        if match.default:
            return name
        if any(fold(t) in title_f for t in match.title_contains):
            return name
        if topic_f and any(fold(t) in topic_f for t in match.topic_contains):
            return name
    return ""


def _pct(weight: float) -> str:
    return f"{weight * 100:g}%"


def compute_mean(
    values: Iterable[tuple[float, str]],
    mode: Literal["simple", "weighted"],
    weights: Mapping[str, float] | None = None,
) -> tuple[float | None, str]:
    """Mean (unrounded) and a human readable method. ``values`` are (grade on 0-10, category)."""
    items = list(values)
    if not items:
        return None, "no grades yet"
    if mode == "simple" or not weights:
        return math.fsum(v for v, _ in items) / len(items), f"simple mean of {len(items)} grade(s)"
    by_cat: dict[str, list[float]] = {}
    for value, cat in items:
        by_cat.setdefault(cat, []).append(value)
    present = [c for c in weights if c in by_cat]
    empty = [c for c in weights if c not in by_cat]
    total = math.fsum(weights[c] for c in present)
    mean = math.fsum(weights[c] * (math.fsum(by_cat[c]) / len(by_cat[c])) for c in present) / total
    if not empty:
        parts = " + ".join(f"{c} {_pct(weights[c])} ({len(by_cat[c])})" for c in present)
        return mean, f"weighted: {parts}"
    only = ", ".join(f"{c} ({len(by_cat[c])})" for c in present)
    return mean, f"weighted fallback: only {only}; no grades in {', '.join(empty)}"


def _window(rules: Rules, term: str | None) -> tuple[datetime, datetime] | None:
    if term is None:
        return None
    if term not in rules.terms:
        raise KeyError(f"unknown term {term!r}; known: {sorted(rules.terms)}")
    window = rules.terms[term]
    return (
        start_of_day(window.from_, rules.timezone),
        end_of_day(window.grades_deadline, rules.timezone),
    )


def _in_window(work: CourseWork, window: tuple[datetime, datetime] | None) -> bool:
    if window is None:
        return True
    reference = work.due or work.created
    return reference is None or window[0] <= reference <= window[1]


def _is_due(
    work: CourseWork, subs: Sequence[Submission], roster: int, rules: Rules, now: datetime
) -> bool:
    if work.due is not None:
        return work.due < now
    if rules.due.no_due_date_policy == "never" or roster == 0:
        return False
    done = sum(1 for s in subs if s.handed_in or s.assigned_grade is not None)
    return done / roster >= rules.due.class_threshold


_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def _latest(subs: Iterable[Submission]) -> dict[tuple[str, str], Submission]:
    """One submission per (coursework, student): the most recently updated one wins."""
    best: dict[tuple[str, str], Submission] = {}
    for sub in subs:
        key = (sub.coursework_id, sub.student_id)
        old = best.get(key)
        if old is None or (sub.updated or _EPOCH) >= (old.updated or _EPOCH):
            best[key] = sub
    return best


def evaluate_course(
    data: CourseData, rules: Rules, now: datetime, term: str | None = None
) -> CourseResult:
    """Compute one result row per student of the course."""
    grading = rules.grading
    window = _window(rules, term)
    mode = rules.mode_for(data.course.name)
    weights = {n: c.weight for n, c in grading.categories.items()} if mode == "weighted" else None
    topics = {t.id: t.name for t in data.topics}
    work_list = tuple(
        sorted(
            (w for w in data.coursework if _in_window(w, window)),
            key=lambda w: (w.created or w.due or now, w.id),
        )
    )
    by_work: dict[str, list[Submission]] = {w.id: [] for w in work_list}
    for item in data.submissions:
        if item.coursework_id in by_work:
            by_work[item.coursework_id].append(item)
    latest = _latest(s for subs in by_work.values() for s in subs)
    roster = len(data.students)
    due = {w.id: _is_due(w, by_work[w.id], roster, rules, now) for w in work_list}
    categories = {
        w.id: assign_category(w.title, topics.get(w.topic_id or ""), rules) for w in work_list
    }

    rows: list[StudentResult] = []
    for student in sorted(data.students, key=lambda s: (s.name, s.id)):
        values: list[tuple[float, str]] = []
        cells: list[TaskCell] = []
        drafts = handed = missing = late = awaiting = 0
        last: datetime | None = None
        for work in work_list:
            sub = latest.get((work.id, student.id))
            raw = None if sub is None else sub.assigned_grade
            is_draft = False
            if raw is None and sub is not None and grading.include_drafts:
                raw, is_draft = sub.draft_grade, sub.draft_grade is not None
            is_late = bool(sub and sub.late)
            if sub is not None and sub.handed_in:
                handed += 1
                late += is_late
                if sub.updated and (last is None or sub.updated > last):
                    last = sub.updated
            if raw is not None and work.max_points:
                value = normalise(raw, work.max_points, grading.cap)
                if is_late and grading.late_penalty:
                    value = max(0.0, value - grading.late_penalty)
                values.append((value, categories[work.id]))
                drafts += is_draft
                cells.append(TaskCell(work.id, "draft" if is_draft else "graded", value, is_late))
            elif raw is not None:
                cells.append(TaskCell(work.id, "no_points", None, is_late))
            elif sub is not None and sub.handed_in:
                awaiting += 1
                cells.append(TaskCell(work.id, "turned_in", None, is_late))
            elif due[work.id]:
                missing += 1
                zero = grading.missing_overdue == "zero"
                if zero:
                    values.append((0.0, categories[work.id]))
                cells.append(TaskCell(work.id, "missing", 0.0 if zero else None))
            else:
                cells.append(TaskCell(work.id, "pending", None))
        raw_mean, method = compute_mean(values, mode, weights)
        mean = None if raw_mean is None else round_half_up(raw_mean)
        label = "" if mean is None else band_for(mean, grading.bands).label
        flag = "CONFIRM" if label in grading.flag_for_confirmation else ""
        rows.append(
            StudentResult(
                student_id=student.id,
                name=student.name,
                mean=mean,
                band=label,
                flag=flag,
                method=method,
                counted=len(values),
                drafts_used=drafts,
                handed_in=handed,
                overdue_missing=missing,
                late=late,
                awaiting_grade=awaiting,
                last_activity=last,
                cells=tuple(cells),
            )
        )
    return CourseResult(data, mode, work_list, categories, due, tuple(rows))
