"""OAuth for an installed app: four read-only scopes, exact-match verification, revoke helper."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any

import requests

from .token_store import TokenStore

SCOPES: tuple[str, ...] = (
    "https://www.googleapis.com/auth/classroom.courses.readonly",
    "https://www.googleapis.com/auth/classroom.rosters.readonly",
    "https://www.googleapis.com/auth/classroom.coursework.students.readonly",
    "https://www.googleapis.com/auth/classroom.topics.readonly",
)
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
PERMISSIONS_URL = "https://myaccount.google.com/permissions"


class ScopeMismatch(Exception):
    """The granted scopes are not exactly the requested ones."""


class NotLoggedIn(Exception):
    pass


def check_scopes(granted: Iterable[str], requested: Iterable[str] = SCOPES) -> None:
    """Raise unless ``granted`` equals ``requested`` as sets (extra scopes are as bad as missing ones)."""
    got, want = set(granted), set(requested)
    if got == want:
        return
    parts = []
    if got - want:
        parts.append(f"unexpected: {sorted(got - want)}")
    if want - got:
        parts.append(f"missing: {sorted(want - got)}")
    raise ScopeMismatch("; ".join(parts))


def granted_scopes(token: Mapping[str, Any] | None) -> list[str]:
    """Scopes reported by the token endpoint (a list or a space separated string)."""
    raw = (token or {}).get("scope")
    if raw is None:
        raise ScopeMismatch("the token response did not report its scopes; cannot verify")
    return list(raw) if isinstance(raw, list | tuple | set) else str(raw).split()


def revoke_token(token_json: str, post: Callable[..., Any] = requests.post) -> bool:
    """Ask Google to revoke the token (refresh token preferred). Returns True on HTTP 200."""
    info = json.loads(token_json)
    token = info.get("refresh_token") or info.get("token")
    if not token:
        return False
    response = post(REVOKE_URL, data={"token": token}, timeout=30)
    return bool(response.status_code == 200)


def login(client_secret: Path, store: TokenStore, flow: Any | None = None) -> list[str]:
    """Run the loopback consent flow. The token is stored only if the granted scopes match exactly."""
    if flow is None:
        from google_auth_oauthlib.flow import InstalledAppFlow

        flow = InstalledAppFlow.from_client_secrets_file(str(client_secret), scopes=list(SCOPES))
    credentials = flow.run_local_server(port=0, include_granted_scopes="false", prompt="consent")
    granted = granted_scopes(getattr(flow.oauth2session, "token", None))
    try:
        check_scopes(granted)
    except ScopeMismatch as exc:
        revoke_token(credentials.to_json())
        raise ScopeMismatch(
            f"{exc}. The token was not stored and a revoke request was sent. "
            f"You can also remove the app at {PERMISSIONS_URL}"
        ) from exc
    store.save(credentials.to_json())
    return granted


def status(store: TokenStore) -> dict[str, Any]:
    """Describe the stored login without ever returning the token itself."""
    raw = store.load()
    if raw is None:
        return {"store": store.kind, "logged_in": False, "scopes": [], "scopes_ok": False}
    scopes = sorted(json.loads(raw).get("scopes") or [])
    try:
        check_scopes(scopes)
        ok = True
    except ScopeMismatch:
        ok = False
    return {"store": store.kind, "logged_in": True, "scopes": scopes, "scopes_ok": ok}


def revoke(store: TokenStore, post: Callable[..., Any] = requests.post) -> bool:
    """Revoke at Google, then delete the local copy regardless of the outcome."""
    raw = store.load()
    revoked = revoke_token(raw, post) if raw else False
    store.delete()
    return revoked


def authorized_session(store: TokenStore) -> Any:
    """Build an ``AuthorizedSession`` from the stored token, after re-checking its scopes."""
    raw = store.load()
    if raw is None:
        raise NotLoggedIn("no stored token; run `cgp auth login`")
    info = json.loads(raw)
    check_scopes(info.get("scopes") or [])
    from google.auth.transport.requests import AuthorizedSession
    from google.oauth2.credentials import Credentials

    credentials = Credentials.from_authorized_user_info(info, scopes=list(SCOPES))  # type: ignore[no-untyped-call]
    return AuthorizedSession(credentials)  # type: ignore[no-untyped-call]
