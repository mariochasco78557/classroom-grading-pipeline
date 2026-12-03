from __future__ import annotations

import stat
from pathlib import Path
from typing import Any

import pytest

from classroom_grading.client import ClassroomReader
from classroom_grading.fixtures import FixtureTransport, RecordingTransport
from classroom_grading.safety import WorktreeError
from conftest import FIXTURES

TECH = "9100000001"


def test_recorder_refuses_a_git_worktree(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    inner = FixtureTransport(FIXTURES, frozenset({TECH}))
    with pytest.raises(WorktreeError):
        RecordingTransport(inner, tmp_path / "rec")


def test_recording_is_private_and_replayable(tmp_path: Path) -> None:
    out = tmp_path / "rec"
    live = RecordingTransport(FixtureTransport(FIXTURES, frozenset({TECH})), out)
    original = ClassroomReader(live).fetch_course(TECH)
    files = list(out.rglob("*.json"))
    assert files and all(stat.S_IMODE(p.stat().st_mode) == 0o600 for p in files)
    replay: dict[str, Any] = ClassroomReader(FixtureTransport(out, frozenset({TECH}))).fetch_course(
        TECH
    )
    assert replay == original


def test_recorder_still_enforces_the_allowlist(tmp_path: Path) -> None:
    live = RecordingTransport(FixtureTransport(FIXTURES, frozenset({TECH})), tmp_path / "rec")
    with pytest.raises(Exception, match="allowlist"):
        live.get("/v1/courses/123/students")


def test_snapshot_of_real_data_refuses_a_worktree(tmp_path: Path) -> None:
    from datetime import UTC, datetime

    from classroom_grading.snapshot import write_snapshot

    (tmp_path / ".git").mkdir()
    with pytest.raises(WorktreeError):
        write_snapshot(tmp_path / "snap", datetime.now(UTC), {})
    write_snapshot(
        tmp_path / "snap", datetime.now(UTC), {}, synthetic=True
    )  # synthetic fixtures may
