"""Frozen dataclasses for the Classroom objects the pipeline uses, plus parsers for API JSON."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from .timeutil import parse_instant

HANDED_IN_STATES = frozenset({"TURNED_IN", "RETURNED"})


@dataclass(frozen=True)
class Course:
    id: str
    name: str
    section: str | None = None


@dataclass(frozen=True)
class Topic:
    id: str
    name: str


@dataclass(frozen=True)
class CourseWork:
    id: str
    title: str
    topic_id: str | None
    max_points: float | None
    due: datetime | None
    created: datetime | None
    state: str


@dataclass(frozen=True)
class Student:
    id: str
    name: str


@dataclass(frozen=True)
class Submission:
    id: str
    coursework_id: str
    student_id: str
    state: str
    assigned_grade: float | None
    draft_grade: float | None
    late: bool
    updated: datetime | None

    @property
    def handed_in(self) -> bool:
        return self.state in HANDED_IN_STATES


@dataclass(frozen=True)
class CourseData:
    course: Course
    topics: tuple[Topic, ...]
    coursework: tuple[CourseWork, ...]
    students: tuple[Student, ...]
    submissions: tuple[Submission, ...]


@dataclass(frozen=True)
class Snapshot:
    fetched_at: datetime
    courses: tuple[CourseData, ...]


def _number(value: Any) -> float | None:
    return None if value is None else float(value)


def _due(raw: Mapping[str, Any]) -> datetime | None:
    """Classroom due dates are UTC; a missing time of day means the end of that day."""
    day = raw.get("dueDate")
    if not day:
        return None
    clock = raw.get("dueTime") or {}
    if raw.get("dueTime") is None:
        return datetime(day["year"], day["month"], day["day"], 23, 59, 59, tzinfo=UTC)
    return datetime(
        day["year"],
        day["month"],
        day["day"],
        clock.get("hours", 0),
        clock.get("minutes", 0),
        tzinfo=UTC,
    )


def parse_course(raw: Mapping[str, Any]) -> Course:
    return Course(id=str(raw["id"]), name=str(raw["name"]), section=raw.get("section"))


def parse_topic(raw: Mapping[str, Any]) -> Topic:
    return Topic(id=str(raw["topicId"]), name=str(raw["name"]))


def parse_coursework(raw: Mapping[str, Any]) -> CourseWork:
    created = raw.get("creationTime")
    return CourseWork(
        id=str(raw["id"]),
        title=str(raw["title"]),
        topic_id=raw.get("topicId"),
        max_points=_number(raw.get("maxPoints")),
        due=_due(raw),
        created=parse_instant(created) if created else None,
        state=str(raw.get("state", "PUBLISHED")),
    )


def parse_student(raw: Mapping[str, Any]) -> Student:
    name = raw.get("profile", {}).get("name", {}).get("fullName") or str(raw["userId"])
    return Student(id=str(raw["userId"]), name=str(name))


def parse_submission(raw: Mapping[str, Any]) -> Submission:
    updated = raw.get("updateTime")
    return Submission(
        id=str(raw["id"]),
        coursework_id=str(raw["courseWorkId"]),
        student_id=str(raw["userId"]),
        state=str(raw.get("state", "NEW")),
        assigned_grade=_number(raw.get("assignedGrade")),
        draft_grade=_number(raw.get("draftGrade")),
        late=bool(raw.get("late", False)),
        updated=parse_instant(updated) if updated else None,
    )


def parse_course_data(blob: Mapping[str, Any]) -> CourseData:
    """Build a ``CourseData`` from one raw snapshot file (API-shaped JSON)."""
    coursework: Sequence[Mapping[str, Any]] = blob.get("courseWork", [])
    return CourseData(
        course=parse_course(blob["course"]),
        topics=tuple(parse_topic(t) for t in blob.get("topics", [])),
        coursework=tuple(
            cw for cw in (parse_coursework(c) for c in coursework) if cw.state == "PUBLISHED"
        ),
        students=tuple(parse_student(s) for s in blob.get("students", [])),
        submissions=tuple(parse_submission(s) for s in blob.get("studentSubmissions", [])),
    )
