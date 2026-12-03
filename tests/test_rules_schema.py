from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from classroom_grading.rules.schema import Rules, load_rules, rules_fingerprint
from conftest import BASE_RULES, ROOT, deep_merge


@pytest.mark.parametrize(
    "path", ["rules.example.yaml", "examples/rules.weighted.yaml", "examples/rules.simple.yaml"]
)
def test_shipped_rules_files_are_valid(path: str) -> None:
    rules = load_rules(ROOT / path)
    assert rules.version == 1
    assert len(rules_fingerprint(ROOT / path)) == 12


@pytest.mark.parametrize(
    ("patch", "message"),
    [
        ({"unknown_key": 1}, "Extra inputs"),
        ({"grading": {"surprise": True}}, "Extra inputs"),
        ({"version": 2}, "Input should be 1"),
        ({"timezone": "Mars/Base"}, "unknown timezone"),
        ({"grading": {"cap": 0}}, "greater than 0"),
        ({"grading": {"missing_overdue": "maybe"}}, "exclude"),
        (
            {
                "grading": {
                    "categories": {
                        "exam": {"match": {"title_contains": ["x"]}, "weight": 0.5},
                        "other": {"match": {"default": True}, "weight": 0.2},
                    }
                }
            },
            "add up to 1",
        ),
        (
            {
                "grading": {
                    "categories": {
                        "exam": {"match": {"title_contains": ["x"], "default": True}, "weight": 1}
                    }
                }
            },
            "not both",
        ),
        ({"grading": {"flag_for_confirmation": ["Nope"]}}, "unknown bands"),
        (
            {"grading": {"bands": [{"label": "A", "below": 5}, {"label": "B", "min": 6}]}},
            "must equal",
        ),
        (
            {
                "grading": {
                    "bands": [
                        {"label": "A", "below": 5},
                        {"label": "B", "min": 5},
                        {"label": "C", "min": 5},
                    ],
                    "flag_for_confirmation": [],
                }
            },
            "strictly increasing",
        ),
        (
            {"grading": {"bands": [{"label": "A", "min": 5}, {"label": "B", "min": 6}]}},
            "first band",
        ),
        (
            {
                "grading": {
                    "bands": [{"label": "A", "below": 5, "min": 1}, {"label": "B", "min": 5}]
                }
            },
            "exactly one",
        ),
        (
            {"terms": {"T1": {"from": "2026-12-01", "grades_deadline": "2026-11-01"}}},
            "before the term start",
        ),
        ({"radar": {"names_in_digest": "everyone"}}, "initials"),
        ({"export": {"manual_columns": ["A", "A"]}}, "unique"),
    ],
)
def test_invalid_rules_are_rejected(patch: dict[str, object], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        Rules.model_validate(deep_merge(BASE_RULES, patch))


def test_weighted_mode_requires_categories() -> None:
    patch = {"grading": {"default_mode": "weighted", "categories": {}}}
    base = deep_merge(BASE_RULES, patch)
    base["grading"]["categories"] = {}
    with pytest.raises(ValidationError, match="weighted mode needs"):
        Rules.model_validate(base)


def test_yaml_loading_uses_safe_load(tmp_path: Path) -> None:
    bad = tmp_path / "bad.yaml"
    bad.write_text("version: !!python/object/apply:os.system ['echo no']\n", encoding="utf-8")
    with pytest.raises(Exception):  # noqa: B017, PT011
        load_rules(bad)


def test_the_default_category_must_come_last() -> None:
    raw = deep_merge(BASE_RULES, {})
    raw["grading"]["categories"] = {
        "other": {"match": {"default": True}, "weight": 0.1},
        "exam": {"match": {"title_contains": ["x"]}, "weight": 0.9},
    }
    with pytest.raises(ValidationError, match="last one"):
        Rules.model_validate(raw)
