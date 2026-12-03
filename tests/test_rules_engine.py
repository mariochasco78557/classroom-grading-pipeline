"""Table-driven engine tests: every case lives in tests/cases/*.yaml."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

from classroom_grading.rules.engine import (
    assign_category,
    band_for,
    compute_mean,
    evaluate_course,
    normalise,
    round_half_up,
)
from conftest import NOW, build_course, make_rules

CASES_DIR = Path(__file__).parent / "cases"


def _load() -> list[Any]:
    params = []
    for path in sorted(CASES_DIR.glob("*.yaml")):
        for case in yaml.safe_load(path.read_text(encoding="utf-8")):
            params.append(pytest.param(case, id=f"{path.stem}: {case['name']}"))
    return params


@pytest.mark.parametrize("case", _load())
def test_case(case: dict[str, Any]) -> None:
    rules = make_rules(case.get("rules"))
    result = evaluate_course(build_course(case["course"]), rules, NOW, case.get("term"))
    by_id = {s.student_id: s for s in result.students}
    for student, expected in case["expect"].items():
        row = by_id[student]
        for key, want in expected.items():
            assert (
                getattr(row, key) == pytest.approx(want)
                if isinstance(want, float)
                else getattr(row, key) == want
            ), f"{student}.{key}"


def test_cases_exist() -> None:
    assert len(_load()) >= 25


def test_round_half_up_differs_from_bankers_rounding() -> None:
    assert round_half_up(4.995) == 5.0
    assert round_half_up(2.675) == 2.68
    assert round(2.675, 2) == 2.67  # the surprise this function avoids


def test_band_for_boundaries() -> None:
    bands = make_rules().grading.bands
    assert band_for(4.99, bands).label == "Fail"
    assert band_for(5.0, bands).label == "Pass"
    assert band_for(0.0, bands).label == "Fail"
    assert band_for(10.0, bands).label == "Excellent"


def test_normalise_scales_and_clamps() -> None:
    assert normalise(50, 100, 10) == 5.0
    assert normalise(15, 10, 10) == 10.0
    assert normalise(-3, 10, 10) == 0.0


def test_compute_mean_empty_and_simple() -> None:
    assert compute_mean([], "simple") == (None, "no grades yet")
    mean, method = compute_mean([(4.0, "a"), (6.0, "b")], "simple")
    assert mean == 5.0 and method == "simple mean of 2 grade(s)"


def test_assign_category_default_when_nothing_matches() -> None:
    assert assign_category("Homework", None, make_rules()) == "other"
    assert assign_category("Final EXAM", None, make_rules()) == "exam"


def test_results_are_sorted_by_name() -> None:
    case = {"students": ["B", "A"], "work": [{"id": "w1"}]}
    rows = evaluate_course(build_course(case), make_rules(), NOW).students
    assert [r.student_id for r in rows] == ["A", "B"]


def test_unknown_term_is_an_error() -> None:
    case = {"students": ["A"], "work": [{"id": "w1"}]}
    with pytest.raises(KeyError):
        evaluate_course(build_course(case), make_rules(), NOW, "T9")
