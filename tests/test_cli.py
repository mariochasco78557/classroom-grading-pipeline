from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest

from classroom_grading import auth, cli
from classroom_grading.config import Settings
from classroom_grading.timeutil import days_between, end_of_day, parse_cli_instant, parse_instant


class MemoryStore:
    kind = "memory"

    def __init__(self, value: str | None = None) -> None:
        self.value = value

    def save(self, token_json: str) -> None:
        self.value = token_json

    def load(self) -> str | None:
        return self.value

    def delete(self) -> None:
        self.value = None


def test_version_and_missing_command(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as info:
        cli.main(["--version"])
    assert info.value.code == 0
    assert capsys.readouterr().out.startswith("cgp ")
    with pytest.raises(SystemExit) as missing:
        cli.main([])
    assert missing.value.code == 2


def test_auth_status_reports_without_leaking(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    token = json.dumps(
        {"token": "SECRET-A", "refresh_token": "SECRET-R", "scopes": list(auth.SCOPES)}
    )
    monkeypatch.setattr(cli, "make_store", lambda kind, path: MemoryStore(token))
    assert cli.main(["auth", "status"]) == 0
    out = capsys.readouterr().out
    assert "logged_in=True" in out and "scopes_ok=True" in out
    assert "SECRET" not in out


def test_auth_login_needs_a_client_secret_path(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("CGP_CLIENT_SECRET", raising=False)
    monkeypatch.setattr(cli, "make_store", lambda kind, path: MemoryStore())
    assert cli.main(["auth", "login"]) == 1
    assert "CGP_CLIENT_SECRET" in capsys.readouterr().out


def test_auth_revoke_deletes_the_local_token(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    store = MemoryStore(json.dumps({"token": "t", "refresh_token": "r", "scopes": []}))
    monkeypatch.setattr(cli, "make_store", lambda kind, path: store)
    monkeypatch.setattr(auth, "revoke_token", lambda raw, post=None: False)
    assert cli.main(["auth", "revoke"]) == 0
    assert store.value is None
    assert "Local token deleted" in capsys.readouterr().out


def test_errors_are_reported_with_exit_code_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = cli.main(
        ["grade", "--snapshot", str(tmp_path / "missing"), "--rules", str(tmp_path / "none.yaml")]
    )
    assert code == 1
    assert "error:" in capsys.readouterr().err


def test_settings_defaults_and_overrides(tmp_path: Path) -> None:
    default = Settings.from_env({})
    assert default.token_store == "keyring" and default.timezone == "Europe/Madrid"
    assert default.course_ids == frozenset() and default.client_secret is None
    custom = Settings.from_env(
        {
            "CGP_TOKEN_STORE": "age",
            "CGP_COURSE_IDS": " 1, 2 ,",
            "CGP_STATE_DIR": str(tmp_path),
            "CGP_AGE_FILE": str(tmp_path / "t.age"),
            "CGP_CLIENT_SECRET": "c.json",
            "CGP_TZ": "UTC",
        }
    )
    assert custom.course_ids == frozenset({"1", "2"}) and custom.state_dir == tmp_path
    assert Settings.from_env({"XDG_STATE_HOME": str(tmp_path)}).state_dir == tmp_path / "cgp"


def test_time_helpers() -> None:
    assert parse_instant("2026-09-20T08:15:00.123Z") == datetime(
        2026, 9, 20, 8, 15, 0, 123000, tzinfo=UTC
    )
    assert parse_instant("2026-09-20T08:15:00").tzinfo is not None
    assert (
        parse_cli_instant("2026-11-10T09:00:00", "Europe/Madrid").utcoffset().total_seconds()
        == 3600
    )  # type: ignore[union-attr]
    assert end_of_day(date(2026, 11, 20), "UTC").isoformat() == "2026-11-20T23:59:59.999999+00:00"
    assert (
        days_between(datetime(2026, 1, 1, tzinfo=UTC), datetime(2026, 1, 15, 23, tzinfo=UTC)) == 14
    )


def test_now_override_changes_the_overdue_count(tmp_path: Path) -> None:
    from conftest import FIXTURES, ROOT

    snap = tmp_path / "s"
    assert cli.main(["fetch", "--fixtures", str(FIXTURES), "--out", str(snap)]) == 0
    rules = str(ROOT / "examples" / "rules.simple.yaml")
    base: list[Any] = ["grade", "--rules", rules, "--snapshot", str(snap)]
    assert cli.main([*base, "--out", str(tmp_path / "a")]) == 0
    assert (
        cli.main([*base, "--out", str(tmp_path / "b"), "--now", "2026-09-20T00:00:00+00:00"]) == 0
    )
    a = (tmp_path / "a" / "summary.csv").read_text()
    b = (tmp_path / "b" / "summary.csv").read_text()
    assert a != b
