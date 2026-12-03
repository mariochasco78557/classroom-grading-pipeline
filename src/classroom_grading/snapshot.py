"""Snapshots: one raw JSON file per course plus ``meta.json``, written with private permissions."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

from .models import Snapshot, parse_course_data
from .safety import assert_outside_worktree, ensure_private_dir, write_private
from .timeutil import parse_instant

SCHEMA = 1


def write_snapshot(
    directory: Path,
    fetched_at: datetime,
    blobs: Mapping[str, Mapping[str, Any]],
    *,
    synthetic: bool = False,
) -> None:
    """Write a snapshot. Real data must go outside any git worktree; ``synthetic=True`` skips that guard."""
    if not synthetic:
        assert_outside_worktree(directory)
    ensure_private_dir(directory)
    for course_id, blob in blobs.items():
        text = json.dumps(blob, indent=2, sort_keys=True, ensure_ascii=False)
        write_private(directory / f"{course_id}.json", text.encode("utf-8"))
    meta = {"schema": SCHEMA, "fetched_at": fetched_at.isoformat(), "courses": sorted(blobs)}
    write_private(directory / "meta.json", json.dumps(meta, indent=2).encode("utf-8"))


def load_snapshot(directory: Path) -> Snapshot:
    meta = json.loads((directory / "meta.json").read_text(encoding="utf-8"))
    if meta.get("schema") != SCHEMA:
        raise ValueError(f"unsupported snapshot schema: {meta.get('schema')!r}")
    ids: Sequence[str] = meta["courses"]
    courses = tuple(
        parse_course_data(json.loads((directory / f"{cid}.json").read_text(encoding="utf-8")))
        for cid in ids
    )
    return Snapshot(fetched_at=parse_instant(meta["fetched_at"]), courses=courses)
