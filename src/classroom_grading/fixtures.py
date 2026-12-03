"""Fixture backend (same interface as the real transport) and a recorder for private use."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .safety import assert_outside_worktree, ensure_private_dir, write_private
from .transport import BaseTransport, Matched, TransportError

_PAGE_TOKEN = re.compile(r"p(\d{1,4})")


def fixture_relpath(matched: Matched, params: Mapping[str, Any]) -> Path:
    """Map an allowlisted request to ``<course>/<file>.json`` (``.N.json`` for page N)."""
    name = matched.shape.name
    base = {
        "course": Path("course"),
        "topics": Path("topics"),
        "courseWork": Path("courseWork"),
        "students": Path("students"),
        "submissions": Path("submissions") / matched.groups.get("work", ""),
    }[name]
    page = 1
    token = params.get("pageToken")
    if token is not None:
        found = _PAGE_TOKEN.fullmatch(str(token))
        if not found:
            raise TransportError("fixture page token must look like p2, p3, ...")
        page = int(found.group(1))
    suffix = ".json" if page == 1 else f".{page}.json"
    return Path(matched.groups["course"]) / base.with_name(base.name + suffix)


class FixtureTransport(BaseTransport):
    """Serves API-shaped JSON files from a directory. Requests are validated like real ones."""

    def __init__(self, root: Path, course_ids: frozenset[str] | None = None) -> None:
        super().__init__(course_ids)
        self._root = root

    def _send(self, matched: Matched, path: str, params: dict[str, Any]) -> dict[str, Any]:
        target = self._root / fixture_relpath(matched, params)
        try:
            loaded = json.loads(target.read_text(encoding="utf-8"))
        except FileNotFoundError:
            raise TransportError(f"no fixture for {matched.shape.name}") from None
        if not isinstance(loaded, dict):
            raise TransportError("fixture must be a JSON object")
        return loaded


class RecordingTransport(BaseTransport):
    """Wraps a real transport and stores each response as a fixture file.

    Recordings contain real personal data when taken from a real course. The recorder therefore only
    writes outside any git worktree, with private permissions. Never copy recordings into this repo.
    """

    def __init__(self, inner: BaseTransport, out_dir: Path) -> None:
        super().__init__(inner.course_ids)
        assert_outside_worktree(out_dir)
        ensure_private_dir(out_dir)
        self._inner = inner
        self._out = out_dir

    def _send(self, matched: Matched, path: str, params: dict[str, Any]) -> dict[str, Any]:
        body = self._inner.request("GET", path, params)
        target = self._out / fixture_relpath(matched, params)
        ensure_private_dir(target.parent)
        write_private(target, json.dumps(body, indent=2, sort_keys=True).encode("utf-8"))
        return body
