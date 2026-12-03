"""File-system guards shared by the token store, snapshots and the fixture recorder."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path


class WorktreeError(RuntimeError):
    """Raised when a private file would be written inside a git worktree."""


def in_git_worktree(path: Path) -> bool:
    """True if ``path`` or any of its parents contains a ``.git`` entry."""
    current = path.expanduser().resolve()
    return any((candidate / ".git").exists() for candidate in (current, *current.parents))


def assert_outside_worktree(path: Path) -> None:
    """Refuse paths inside a git worktree (a file there could be committed by accident)."""
    if in_git_worktree(path):
        raise WorktreeError(
            "refusing to write private data inside a git worktree; choose a directory outside it"
        )


def ensure_private_dir(path: Path) -> None:
    """Create ``path`` with mode 0700 (parents are created with the default mode)."""
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.chmod(0o700)


def write_private(path: Path, data: bytes, mode: int = 0o600) -> None:
    """Atomically write ``data`` to ``path`` with restrictive permissions.

    The temporary file is created with ``O_EXCL`` and the final mode, then renamed over the target.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.chmod(tmp_name, mode)
        os.replace(tmp_name, path)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise
