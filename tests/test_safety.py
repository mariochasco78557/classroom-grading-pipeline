from __future__ import annotations

import stat
from pathlib import Path

import pytest

from classroom_grading.safety import (
    WorktreeError,
    assert_outside_worktree,
    ensure_private_dir,
    in_git_worktree,
    write_private,
)


def test_worktree_detection_walks_up(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    deep = tmp_path / "a" / "b"
    assert in_git_worktree(deep)
    with pytest.raises(WorktreeError):
        assert_outside_worktree(deep / "file")


def test_outside_a_worktree_is_fine(tmp_path: Path) -> None:
    assert_outside_worktree(tmp_path / "x")


def test_git_file_marks_a_worktree_too(tmp_path: Path) -> None:
    (tmp_path / ".git").write_text("gitdir: elsewhere", encoding="utf-8")
    assert in_git_worktree(tmp_path / "x")


def test_write_private_is_atomic_and_0600(tmp_path: Path) -> None:
    target = tmp_path / "d" / "f.json"
    write_private(target, b"one")
    write_private(target, b"two")
    assert target.read_bytes() == b"two"
    assert stat.S_IMODE(target.stat().st_mode) == 0o600
    assert [p.name for p in target.parent.iterdir()] == ["f.json"]


def test_private_dir_is_0700(tmp_path: Path) -> None:
    ensure_private_dir(tmp_path / "p")
    assert stat.S_IMODE((tmp_path / "p").stat().st_mode) == 0o700
