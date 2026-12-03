from __future__ import annotations

from pathlib import Path

from classroom_grading.rules.engine import evaluate_course
from classroom_grading.tracking import (
    COMPUTED,
    merge_tracking,
    read_tracking,
    update_tracking,
    write_tracking,
)
from conftest import NOW, build_course, make_rules


def results(grade: float, students: tuple[str, ...] = ("A", "B")):  # type: ignore[no-untyped-def]
    spec = {
        "students": list(students),
        "work": [{"id": "w", "max": 10, "due": "2026-10-01T22:00:00Z"}],
        "subs": [
            {"work": "w", "student": s, "state": "RETURNED", "grade": grade} for s in students
        ],
    }
    return [evaluate_course(build_course(spec), make_rules(), NOW)]


def test_first_run_creates_one_row_per_student(tmp_path: Path) -> None:
    total, added, updated = update_tracking(tmp_path / "t.csv", results(7), "T1", NOW)
    assert (total, added, updated) == (2, 2, 0)
    manual, rows = read_tracking(tmp_path / "t.csv")
    assert manual == ["notes"]
    assert {r["student_id"] for r in rows} == {"A", "B"}


def test_second_run_updates_computed_fields_and_keeps_manual_ones(tmp_path: Path) -> None:
    path = tmp_path / "t.csv"
    update_tracking(path, results(7), "T1", NOW)
    manual, rows = read_tracking(path)
    rows[0]["notes"] = "talked to the family"
    write_tracking(path, manual, rows)
    total, added, updated = update_tracking(path, results(4), "T1", NOW)
    assert (total, added, updated) == (2, 0, 2)
    _, after = read_tracking(path)
    assert after[0]["notes"] == "talked to the family"
    assert after[0]["mean"] == "4.00" and after[0]["band"] == "Fail"


def test_rows_are_never_deleted_when_a_student_disappears(tmp_path: Path) -> None:
    path = tmp_path / "t.csv"
    update_tracking(path, results(7), "T1", NOW)
    total, _, _ = update_tracking(path, results(7, ("A",)), "T1", NOW)
    assert total == 2


def test_row_count_never_decreases_over_many_runs(tmp_path: Path) -> None:
    path = tmp_path / "t.csv"
    counts = []
    for students in [("A", "B"), ("A",), ("C",), ("A", "B", "C"), ()]:
        counts.append(update_tracking(path, results(6, students) if students else [], "T1", NOW)[0])
    assert counts == sorted(counts)


def test_terms_are_kept_apart() -> None:
    first, _, _ = merge_tracking([], [{**dict.fromkeys(COMPUTED, "x"), "term": "T1"}])
    merged, added, _ = merge_tracking(first, [{**dict.fromkeys(COMPUTED, "x"), "term": "T2"}])
    assert len(merged) == 2 and added == 1


def test_extra_manual_columns_survive(tmp_path: Path) -> None:
    path = tmp_path / "t.csv"
    update_tracking(path, results(7), "T1", NOW)
    manual, rows = read_tracking(path)
    for r in rows:
        r["follow_up"] = "yes"
    write_tracking(path, [*manual, "follow_up"], rows)
    update_tracking(path, results(8), "T1", NOW)
    manual_after, rows_after = read_tracking(path)
    assert "follow_up" in manual_after and rows_after[0]["follow_up"] == "yes"
