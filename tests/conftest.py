from __future__ import annotations

import copy
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from classroom_grading.models import (
    Course,
    CourseData,
    CourseWork,
    Student,
    Submission,
    Topic,
)
from classroom_grading.rules.schema import Rules

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "examples" / "fixtures"
EXPECTED = ROOT / "examples" / "expected"
NOW = datetime(2026, 11, 10, 9, 0, tzinfo=UTC)

BASE_RULES: dict[str, Any] = {
    "version": 1,
    "timezone": "UTC",
    "terms": {"T1": {"from": "2026-09-08", "grades_deadline": "2026-11-20"}},
    "grading": {
        "include_drafts": True,
        "cap": 10,
        "missing_overdue": "exclude",
        "late_penalty": 0,
        "default_mode": "simple",
        "categories": {
            "exam": {
                "match": {"title_contains": ["exam", "examen"], "topic_contains": ["exams"]},
                "weight": 0.9,
            },
            "other": {"match": {"default": True}, "weight": 0.1},
        },
        "courses": {},
        "bands": [
            {"label": "Fail", "below": 5.0},
            {"label": "Pass", "min": 5.0},
            {"label": "Good", "min": 6.5},
            {"label": "Very good", "min": 8.0},
            {"label": "Excellent", "min": 9.0},
        ],
        "flag_for_confirmation": ["Fail"],
    },
    "due": {"no_due_date_policy": "class_threshold", "class_threshold": 0.5},
    "radar": {
        "min_overdue_missing": 2,
        "mean_below": 5.0,
        "drop_vs_previous": 1.5,
        "days_without_activity": 14,
        "names_in_digest": "initials",
    },
}


def deep_merge(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for key, value in patch.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def make_rules(patch: dict[str, Any] | None = None) -> Rules:
    return Rules.model_validate(deep_merge(BASE_RULES, patch or {}))


def instant(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def build_course(spec: dict[str, Any]) -> CourseData:
    """Build a CourseData from the compact dict used by tests and ``tests/cases/*.yaml``."""
    topics = tuple(Topic(k, v) for k, v in spec.get("topics", {}).items())
    work = tuple(
        CourseWork(
            id=w["id"],
            title=w.get("title", w["id"]),
            topic_id=w.get("topic"),
            max_points=w.get("max", 10),
            due=instant(w["due"]) if w.get("due") else None,
            created=instant(w["created"]) if w.get("created") else instant("2026-09-20T08:00:00Z"),
            state="PUBLISHED",
        )
        for w in spec["work"]
    )
    students = tuple(Student(s, f"Student {s}") for s in spec["students"])
    subs = tuple(
        Submission(
            id=f"{s['work']}-{s['student']}",
            coursework_id=s["work"],
            student_id=s["student"],
            state=s.get("state", "NEW"),
            assigned_grade=s.get("grade"),
            draft_grade=s.get("draft"),
            late=s.get("late", False),
            updated=instant(s["updated"]) if s.get("updated") else instant("2026-10-01T10:00:00Z"),
        )
        for s in spec.get("subs", [])
    )
    return CourseData(Course("c1", spec.get("name", "TEST-1"), None), topics, work, students, subs)


@pytest.fixture
def rules() -> Rules:
    return make_rules()
