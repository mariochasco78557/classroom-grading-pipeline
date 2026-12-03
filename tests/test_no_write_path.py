"""Static guard: nothing in src/ can issue a write request to Classroom."""

from __future__ import annotations

import re
from pathlib import Path

from conftest import ROOT

SRC = ROOT / "src" / "classroom_grading"
WRITE_CALL = re.compile(
    r"\b(?:requests|session|self\._session|client|http)\.(?:post|put|patch|delete)\b", re.I
)
WRITE_VERB = re.compile(r"""["'](?:POST|PUT|PATCH|DELETE)["']""")
CLASSROOM_HOST = "classroom.googleapis.com"


def sources() -> list[Path]:
    return sorted(SRC.rglob("*.py"))


def test_no_write_http_calls_outside_the_revoke_helper() -> None:
    offenders = []
    for path in sources():
        text = path.read_text(encoding="utf-8")
        if path.name == "auth.py":
            continue
        if WRITE_CALL.search(text) or WRITE_VERB.search(text):
            offenders.append(path.name)
    assert offenders == []


def test_the_only_post_lives_in_auth_and_targets_the_revoke_endpoint() -> None:
    text = (SRC / "auth.py").read_text(encoding="utf-8")
    assert CLASSROOM_HOST not in text
    assert (
        len(re.findall(r"requests\.post", text)) == 2
    )  # default argument of the two revoke helpers
    assert 'REVOKE_URL = "https://oauth2.googleapis.com/revoke"' in text
    assert "post(REVOKE_URL" in text


def test_only_the_transport_module_knows_the_classroom_host() -> None:
    holders = [p.name for p in sources() if CLASSROOM_HOST in p.read_text(encoding="utf-8")]
    assert holders == ["transport.py"]


def test_transport_exposes_no_write_helpers() -> None:
    from classroom_grading.transport import AllowlistedTransport, BaseTransport

    public = {n for n in dir(AllowlistedTransport) + dir(BaseTransport) if not n.startswith("_")}
    assert not {"post", "put", "patch", "delete"} & public


def test_oauth_scopes_in_source_are_all_readonly() -> None:
    scopes = set()
    for path in sources():
        scopes |= set(
            re.findall(
                r"https://www\.googleapis\.com/auth/[A-Za-z.]+", path.read_text(encoding="utf-8")
            )
        )
    assert scopes and all(s.endswith(".readonly") for s in scopes)
