"""Pydantic models for the rules YAML. Unknown keys are errors (``extra="forbid"``)."""

from __future__ import annotations

import hashlib
from datetime import date
from pathlib import Path
from typing import Literal, Self
from zoneinfo import ZoneInfo

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class Term(_Strict):
    from_: date = Field(alias="from")
    grades_deadline: date

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.grades_deadline < self.from_:
            raise ValueError("grades_deadline is before the term start")
        return self


class CategoryMatch(_Strict):
    title_contains: list[str] = Field(default_factory=list)
    topic_contains: list[str] = Field(default_factory=list)
    default: bool = False

    @model_validator(mode="after")
    def _one_kind(self) -> Self:
        has_terms = bool(self.title_contains or self.topic_contains)
        if self.default == has_terms:
            raise ValueError(
                "a match is either `default: true` or has title/topic terms, not both or neither"
            )
        return self


class Category(_Strict):
    match: CategoryMatch
    weight: float = Field(gt=0, le=1)


class CourseOverride(_Strict):
    mode: Literal["simple", "weighted"]


class Band(_Strict):
    label: str = Field(min_length=1)
    min: float | None = None
    below: float | None = None

    @model_validator(mode="after")
    def _one_bound(self) -> Self:
        if (self.min is None) == (self.below is None):
            raise ValueError("a band has exactly one of `min` or `below`")
        return self


class Grading(_Strict):
    include_drafts: bool = True
    cap: float = Field(default=10, gt=0)
    missing_overdue: Literal["exclude", "zero"] = "exclude"
    late_penalty: float = Field(default=0, ge=0)
    default_mode: Literal["simple", "weighted"] = "simple"
    categories: dict[str, Category] = Field(default_factory=dict)
    courses: dict[str, CourseOverride] = Field(default_factory=dict)
    bands: list[Band] = Field(min_length=2)
    flag_for_confirmation: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        first, *rest = self.bands
        if first.below is None or any(b.min is None for b in rest):
            raise ValueError("the first band uses `below`, every later band uses `min`")
        mins = [b.min for b in rest if b.min is not None]
        if mins != sorted(set(mins)):
            raise ValueError("band `min` values must be strictly increasing")
        if first.below != mins[0]:
            raise ValueError("the first band's `below` must equal the second band's `min`")
        labels = [b.label for b in self.bands]
        if len(set(labels)) != len(labels):
            raise ValueError("band labels must be unique")
        unknown = set(self.flag_for_confirmation) - set(labels)
        if unknown:
            raise ValueError(f"flag_for_confirmation names unknown bands: {sorted(unknown)}")
        if self.categories:
            defaults = [n for n, c in self.categories.items() if c.match.default]
            if len(defaults) != 1 or list(self.categories)[-1] != defaults[0]:
                raise ValueError(
                    "exactly one default category is required, and it must be the last one"
                )
            if abs(sum(c.weight for c in self.categories.values()) - 1.0) > 1e-9:
                raise ValueError("category weights must add up to 1")
        elif self.default_mode == "weighted" or any(
            c.mode == "weighted" for c in self.courses.values()
        ):
            raise ValueError("weighted mode needs `categories`")
        return self


class Due(_Strict):
    no_due_date_policy: Literal["class_threshold", "never"] = "class_threshold"
    class_threshold: float = Field(default=0.5, gt=0, le=1)


class Radar(_Strict):
    min_overdue_missing: int = Field(default=2, ge=1)
    mean_below: float = 5.0
    drop_vs_previous: float = Field(default=1.5, gt=0)
    days_without_activity: int = Field(default=14, ge=1)
    names_in_digest: Literal["initials", "full", "none"] = "initials"


class Export(_Strict):
    manual_columns: list[str] = Field(default_factory=lambda: ["Notes"])

    @field_validator("manual_columns")
    @classmethod
    def _unique(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value) or any(not v.strip() for v in value):
            raise ValueError("manual column names must be unique and non-empty")
        return value


class Rules(_Strict):
    version: Literal[1]
    timezone: str = "UTC"
    terms: dict[str, Term] = Field(default_factory=dict)
    grading: Grading
    due: Due = Field(default_factory=Due)
    radar: Radar = Field(default_factory=Radar)
    export: Export = Field(default_factory=Export)

    @field_validator("timezone")
    @classmethod
    def _known_zone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (KeyError, ValueError) as exc:
            raise ValueError(f"unknown timezone {value!r}") from exc
        return value

    def mode_for(self, course_name: str) -> Literal["simple", "weighted"]:
        override = self.grading.courses.get(course_name)
        return override.mode if override else self.grading.default_mode


def load_rules(path: Path) -> Rules:
    """Load and validate a rules file (``yaml.safe_load`` only)."""
    return Rules.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def rules_fingerprint(path: Path) -> str:
    """Short SHA-256 of the rules file, echoed into each output so a result can be traced to its rules."""
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12]
