from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest

from classroom_grading import auth
from classroom_grading.auth import ScopeMismatch, check_scopes, granted_scopes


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


def fake_flow(scopes: list[str], token: str = "TOKEN-VALUE") -> Any:  # noqa: S107
    creds = SimpleNamespace(
        to_json=lambda: json.dumps({"token": token, "refresh_token": "R", "scopes": scopes})
    )
    return SimpleNamespace(
        run_local_server=lambda **kw: creds,
        oauth2session=SimpleNamespace(token={"scope": scopes}),
    )


def test_the_requested_scopes_are_exactly_four_readonly_ones() -> None:
    assert len(auth.SCOPES) == 4
    assert all(s.endswith(".readonly") for s in auth.SCOPES)
    assert all("classroom" in s for s in auth.SCOPES)
    assert not any("profile.emails" in s for s in auth.SCOPES)


def test_check_scopes_accepts_the_exact_set_in_any_order() -> None:
    check_scopes(reversed(auth.SCOPES))


def test_check_scopes_rejects_extra_and_missing() -> None:
    with pytest.raises(ScopeMismatch, match="unexpected"):
        check_scopes([*auth.SCOPES, "https://www.googleapis.com/auth/classroom.profile.emails"])
    with pytest.raises(ScopeMismatch, match="missing"):
        check_scopes(auth.SCOPES[:3])
    with pytest.raises(ScopeMismatch):
        check_scopes([])


def test_granted_scopes_accepts_string_or_list_and_refuses_unknown() -> None:
    assert granted_scopes({"scope": "a b"}) == ["a", "b"]
    assert granted_scopes({"scope": ["a"]}) == ["a"]
    with pytest.raises(ScopeMismatch):
        granted_scopes({})
    with pytest.raises(ScopeMismatch):
        granted_scopes(None)


def test_login_stores_the_token_when_scopes_match(tmp_path: Any) -> None:
    store = MemoryStore()
    granted = auth.login(tmp_path / "unused.json", store, flow=fake_flow(list(auth.SCOPES)))
    assert sorted(granted) == sorted(auth.SCOPES)
    assert store.value is not None


def test_login_refuses_to_store_when_granted_differs(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    revoked: list[str] = []
    monkeypatch.setattr(
        auth, "revoke_token", lambda token_json, post=None: revoked.append(token_json) or True
    )
    store = MemoryStore()
    extra = [*auth.SCOPES, "https://www.googleapis.com/auth/drive"]
    with pytest.raises(ScopeMismatch) as info:
        auth.login(tmp_path / "unused.json", store, flow=fake_flow(extra))
    assert store.value is None
    assert len(revoked) == 1
    assert "myaccount.google.com/permissions" in str(info.value)
    assert "TOKEN-VALUE" not in str(info.value)


def test_status_never_returns_the_token() -> None:
    store = MemoryStore(
        json.dumps({"token": "SECRET", "refresh_token": "SECRET2", "scopes": list(auth.SCOPES)})
    )
    info = auth.status(store)
    assert info["logged_in"] and info["scopes_ok"]
    assert "SECRET" not in json.dumps(info)


def test_status_flags_wrong_scopes_and_empty_store() -> None:
    assert auth.status(MemoryStore())["logged_in"] is False
    bad = MemoryStore(json.dumps({"token": "t", "scopes": ["x"]}))
    assert auth.status(bad)["scopes_ok"] is False


def test_authorized_session_requires_login_and_exact_scopes() -> None:
    with pytest.raises(auth.NotLoggedIn):
        auth.authorized_session(MemoryStore())
    with pytest.raises(ScopeMismatch):
        auth.authorized_session(MemoryStore(json.dumps({"token": "t", "scopes": ["x"]})))


def test_revoke_posts_to_google_and_always_deletes_locally() -> None:
    calls: list[tuple[str, dict[str, str]]] = []

    def post(url: str, data: dict[str, str], timeout: int) -> Any:
        calls.append((url, data))
        return SimpleNamespace(status_code=400)

    store = MemoryStore(json.dumps({"token": "A", "refresh_token": "R", "scopes": []}))
    assert auth.revoke(store, post) is False
    assert calls == [(auth.REVOKE_URL, {"token": "R"})]
    assert store.value is None


def test_revoke_without_a_token_only_clears_the_store() -> None:
    store = MemoryStore()
    assert auth.revoke(store, lambda *a, **k: pytest.fail("no request expected")) is False
