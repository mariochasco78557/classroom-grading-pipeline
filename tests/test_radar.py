from __future__ import annotations

from datetime import timedelta

from classroom_grading.radar import (
    compute_radar,
    initials,
    label,
    means_by_student,
    render_markdown,
)
from classroom_grading.rules.engine import evaluate_course
from conftest import NOW, build_course, make_rules


def run(spec: dict, patch: dict | None = None, previous: dict | None = None):  # type: ignore[type-arg]
    rules = make_rules(patch)
    results = [evaluate_course(build_course(spec), rules, NOW)]
    return rules, results, compute_radar(results, rules, NOW, previous)


def two_overdue() -> dict:  # type: ignore[type-arg]
    work = [{"id": f"w{i}", "max": 10, "due": f"2026-10-0{i}T22:00:00Z"} for i in (1, 2, 3)]
    subs = [
        {
            "work": "w1",
            "student": "S",
            "state": "RETURNED",
            "grade": 9,
            "updated": "2026-11-09T10:00:00Z",
        }
    ]
    return {"students": ["S"], "work": work, "subs": subs}


def test_threshold_of_overdue_tasks_is_inclusive() -> None:
    _, _, entries = run(two_overdue())
    assert [e.reasons[0] for e in entries] == ["2 overdue tasks without a hand-in"]
    _, _, none = run(two_overdue(), {"radar": {"min_overdue_missing": 3}})
    assert none == []


def test_mean_below_is_strict() -> None:
    spec = {
        "students": ["A", "B"],
        "work": [{"id": "w", "max": 10, "due": "2026-10-01T22:00:00Z"}],
        "subs": [
            {
                "work": "w",
                "student": "A",
                "state": "RETURNED",
                "grade": 5,
                "updated": "2026-11-09T10:00:00Z",
            },
            {
                "work": "w",
                "student": "B",
                "state": "RETURNED",
                "grade": 4.9,
                "updated": "2026-11-09T10:00:00Z",
            },
        ],
    }
    _, _, entries = run(spec)
    assert [e.student_id for e in entries] == ["B"]


def test_drop_against_previous_is_inclusive() -> None:
    spec = {
        "students": ["A"],
        "work": [{"id": "w", "max": 10, "due": "2026-10-01T22:00:00Z"}],
        "subs": [
            {
                "work": "w",
                "student": "A",
                "state": "RETURNED",
                "grade": 6.5,
                "updated": "2026-11-09T10:00:00Z",
            }
        ],
    }
    _, _, hit = run(spec, previous={("c1", "A"): 8.0})
    assert any("dropped from 8.00 to 6.50" in r for e in hit for r in e.reasons)
    _, _, miss = run(spec, previous={("c1", "A"): 7.9})
    assert miss == []
    _, _, no_prev = run(spec)
    assert no_prev == []


def test_inactivity_needs_an_overdue_task_and_is_inclusive() -> None:
    def spec(updated: str) -> dict:  # type: ignore[type-arg]
        return {
            "students": ["A"],
            "work": [
                {"id": "w1", "max": 10, "due": "2026-10-01T22:00:00Z"},
                {"id": "w2", "max": 10, "due": "2026-10-02T22:00:00Z"},
            ],
            "subs": [
                {"work": "w1", "student": "A", "state": "RETURNED", "grade": 9, "updated": updated}
            ],
        }

    exactly = (NOW - timedelta(days=14)).isoformat()
    _, _, hit = run(spec(exactly))
    assert any("no hand-in for 14 days" in r for e in hit for r in e.reasons)
    _, _, miss = run(spec((NOW - timedelta(days=13)).isoformat()))
    assert miss == []


def test_nobody_flagged_when_everything_is_fine() -> None:
    spec = {
        "students": ["A"],
        "work": [{"id": "w", "max": 10, "due": "2026-10-01T22:00:00Z"}],
        "subs": [
            {
                "work": "w",
                "student": "A",
                "state": "RETURNED",
                "grade": 9,
                "updated": "2026-11-09T10:00:00Z",
            }
        ],
    }
    rules, results, entries = run(spec)
    assert entries == []
    assert "Nobody flagged." in render_markdown(entries, results, rules, NOW)


def test_initials_keep_digits_and_handle_multiple_parts() -> None:
    assert initials("Student A01") == "S.A01"
    assert initials("Élodie Ñandú Example") == "É.Ñ.E"
    assert initials("  ") == ""


def test_digest_uses_initials_by_default_and_never_the_full_name() -> None:
    rules, results, entries = run(two_overdue())
    text = render_markdown(entries, results, rules, NOW, "T1")
    assert "**S.S**" in text
    assert "Student S" not in text
    assert "Term T1: grades due 2026-11-20 (10 days left)." in text


def test_names_in_digest_modes() -> None:
    rules, results, entries = run(two_overdue(), {"radar": {"names_in_digest": "full"}})
    assert label(entries[0], "full", 1) == "Student S"
    assert "Student S" in render_markdown(entries, results, rules, NOW)
    none_rules, none_results, none_entries = run(
        two_overdue(), {"radar": {"names_in_digest": "none"}}
    )
    text = render_markdown(none_entries, none_results, none_rules, NOW)
    assert "student 1" in text and "Student S" not in text


def test_means_by_student_skips_students_without_a_mean() -> None:
    spec = {
        "students": ["A", "B"],
        "work": [{"id": "w", "max": 10, "due": "2026-10-01T22:00:00Z"}],
        "subs": [{"work": "w", "student": "A", "state": "RETURNED", "grade": 6}],
    }
    _, results, _ = run(spec)
    assert means_by_student(results) == {("c1", "A"): 6.0}


def test_entries_are_ordered_by_number_of_reasons() -> None:
    spec = {
        "students": ["A", "B"],
        "work": [{"id": f"w{i}", "max": 10, "due": f"2026-10-0{i}T22:00:00Z"} for i in (1, 2)],
        "subs": [
            {
                "work": "w1",
                "student": "B",
                "state": "RETURNED",
                "grade": 2,
                "updated": "2026-11-09T10:00:00Z",
            }
        ],
    }
    _, _, entries = run(spec)
    assert [e.student_id for e in entries] == [
        "A",
        "B",
    ]  # A: 2 overdue + never handed in; B: mean 2.0 + 1 overdue
    assert len(entries[0].reasons) > len(entries[1].reasons)
