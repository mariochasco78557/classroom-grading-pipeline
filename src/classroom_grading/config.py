"""Application settings read from environment variables (see ``.env.example``)."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


def default_state_dir(env: Mapping[str, str]) -> Path:
    base = env.get("XDG_STATE_HOME")
    return (Path(base) if base else Path.home() / ".local" / "state") / "cgp"


@dataclass(frozen=True)
class Settings:
    fixtures: Path
    token_store: str
    timezone: str
    state_dir: Path
    client_secret: Path | None
    age_file: Path | None
    course_ids: frozenset[str]

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Settings:
        source = os.environ if env is None else env
        secret = source.get("CGP_CLIENT_SECRET")
        age = source.get("CGP_AGE_FILE")
        ids = [part.strip() for part in source.get("CGP_COURSE_IDS", "").split(",") if part.strip()]
        return cls(
            fixtures=Path(source.get("CGP_FIXTURES", "examples/fixtures")),
            token_store=source.get("CGP_TOKEN_STORE", "keyring"),
            timezone=source.get("CGP_TZ", "Europe/Madrid"),
            state_dir=Path(source["CGP_STATE_DIR"])
            if "CGP_STATE_DIR" in source
            else default_state_dir(source),
            client_secret=Path(secret) if secret else None,
            age_file=Path(age) if age else None,
            course_ids=frozenset(ids),
        )
