"""Glue between snapshot, rules, exporters and the radar. Used by the CLI and by tests."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .export.csv_out import write_summary_csv
from .export.manual import load_existing
from .export.xlsx import build_workbook, save_atomic
from .models import Snapshot
from .radar import RadarEntry, compute_radar, means_by_student, render_markdown
from .rules.engine import CourseResult, evaluate_course
from .rules.schema import Rules, load_rules, rules_fingerprint
from .safety import write_private
from .snapshot import load_snapshot
from .tracking import update_tracking

WORKBOOK = "grades.xlsx"
SUMMARY_CSV = "summary.csv"
RADAR_MD = "radar.md"
TRACKING_CSV = "tracking.csv"


@dataclass(frozen=True)
class Evaluated:
    rules: Rules
    fingerprint: str
    snapshot: Snapshot
    now: datetime
    term: str | None
    results: tuple[CourseResult, ...]


def evaluate(
    rules_path: Path, snapshot_dir: Path, term: str | None, now: datetime | None
) -> Evaluated:
    rules = load_rules(rules_path)
    snap = load_snapshot(snapshot_dir)
    at = now or snap.fetched_at
    results = tuple(evaluate_course(c, rules, at, term) for c in snap.courses)
    return Evaluated(rules, rules_fingerprint(rules_path), snap, at, term, results)


def previous_means(
    rules_path: Path, previous_dir: Path, term: str | None
) -> dict[tuple[str, str], float]:
    return means_by_student(evaluate(rules_path, previous_dir, term, None).results)


def radar_for(ev: Evaluated, previous: dict[tuple[str, str], float] | None) -> list[RadarEntry]:
    return compute_radar(ev.results, ev.rules, ev.now, previous)


def write_grades(ev: Evaluated, out_dir: Path) -> Path:
    """Write grades.xlsx and summary.csv. The old workbook is read first: if it is unreadable this
    raises ``UnreadableWorkbook`` before anything is written."""
    target = out_dir / WORKBOOK
    existing = load_existing(target)
    workbook = build_workbook(
        ev.results, ev.rules, existing, ev.snapshot.fetched_at, ev.fingerprint, ev.term
    )
    save_atomic(workbook, target)
    write_summary_csv(out_dir / SUMMARY_CSV, ev.results)
    return target


def write_radar(ev: Evaluated, entries: list[RadarEntry], path: Path) -> None:
    write_private(
        path, render_markdown(entries, ev.results, ev.rules, ev.now, ev.term).encode("utf-8")
    )


def write_tracking(ev: Evaluated, term: str, path: Path) -> tuple[int, int, int]:
    return update_tracking(path, ev.results, term, ev.snapshot.fetched_at)
