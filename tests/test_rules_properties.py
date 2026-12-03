"""Property tests (Hypothesis) for the invariants the README promises."""

from __future__ import annotations

import random

from hypothesis import given, settings
from hypothesis import strategies as st

from classroom_grading.rules.engine import band_index, compute_mean, evaluate_course, round_half_up
from conftest import NOW, build_course, make_rules

RULES = make_rules()
grades = st.lists(st.floats(min_value=0, max_value=10, allow_nan=False), min_size=1, max_size=40)
cats = st.sampled_from(["exam", "other"])
valued = st.lists(
    st.tuples(st.floats(min_value=0, max_value=10, allow_nan=False), cats), min_size=1, max_size=40
)
WEIGHTS = {"exam": 0.9, "other": 0.1}


@given(valued, st.sampled_from(["simple", "weighted"]))
def test_mean_stays_within_zero_and_cap(values: list[tuple[float, str]], mode: str) -> None:
    mean, _ = compute_mean(values, mode, WEIGHTS)  # type: ignore[arg-type]
    assert mean is not None
    assert -1e-9 <= mean <= 10 + 1e-9


@given(st.floats(0, 10), st.floats(0, 10))
def test_bands_are_monotonic_in_the_mean(a: float, b: float) -> None:
    low, high = sorted((round_half_up(a), round_half_up(b)))
    assert band_index(low, RULES.grading.bands) <= band_index(high, RULES.grading.bands)


@given(grades, st.floats(0, 10))
def test_adding_a_grade_at_or_above_the_mean_never_lowers_it(
    values: list[float], extra_over: float
) -> None:
    before, _ = compute_mean([(v, "other") for v in values], "simple")
    assert before is not None
    new = max(before, extra_over)
    after, _ = compute_mean([(v, "other") for v in [*values, new]], "simple")
    assert after is not None
    assert after >= before - 1e-9


@given(valued, st.integers(0, 10_000), st.sampled_from(["simple", "weighted"]))
def test_result_is_independent_of_input_order(
    values: list[tuple[float, str]], seed: int, mode: str
) -> None:
    shuffled = list(values)
    random.Random(seed).shuffle(shuffled)
    first, _ = compute_mean(values, mode, WEIGHTS)  # type: ignore[arg-type]
    second, _ = compute_mean(shuffled, mode, WEIGHTS)  # type: ignore[arg-type]
    assert first == second


@settings(max_examples=60)
@given(st.lists(st.integers(0, 15), min_size=1, max_size=12), st.integers(0, 1000))
def test_engine_rows_do_not_depend_on_submission_order(points: list[int], seed: int) -> None:
    work = [{"id": f"w{i}", "max": 10, "due": "2026-10-01T22:00:00Z"} for i in range(len(points))]
    subs = [
        {"work": f"w{i}", "student": "S", "state": "RETURNED", "grade": p}
        for i, p in enumerate(points)
    ]
    shuffled = list(subs)
    random.Random(seed).shuffle(shuffled)
    a = evaluate_course(build_course({"students": ["S"], "work": work, "subs": subs}), RULES, NOW)
    b = evaluate_course(
        build_course({"students": ["S"], "work": work, "subs": shuffled}), RULES, NOW
    )
    assert a.students[0].mean == b.students[0].mean
    mean = a.students[0].mean
    assert mean is not None and 0 <= mean <= 10
