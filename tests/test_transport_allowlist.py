"""Every non-allowlisted request must raise before any socket (or session call) is used."""

from __future__ import annotations

from typing import Any

import pytest

from classroom_grading.transport import (
    AllowlistedTransport,
    RequestRejected,
    TransportError,
    validate_request,
)

IDS = frozenset({"123", "456"})


class SpySession:
    """Fails the test if the transport touches the network layer."""

    def get(self, *args: Any, **kwargs: Any) -> Any:
        raise AssertionError("the session must not be called for a rejected request")


class FakeResponse:
    def __init__(
        self, status: int, body: Any = None, headers: dict[str, str] | None = None
    ) -> None:
        self.status_code = status
        self._body = body if body is not None else {}
        self.headers = headers or {}

    def json(self) -> Any:
        return self._body


class ScriptedSession:
    def __init__(self, *responses: FakeResponse) -> None:
        self.responses = list(responses)
        self.calls: list[tuple[str, dict[str, Any] | None]] = []

    def get(
        self, url: str, *, params: dict[str, Any] | None = None, timeout: float = 0
    ) -> FakeResponse:
        self.calls.append((url, params))
        return self.responses.pop(0)


def transport(session: Any, **kw: Any) -> AllowlistedTransport:
    return AllowlistedTransport(session, course_ids=IDS, sleep=lambda s: None, **kw)


@pytest.mark.parametrize("method", ["POST", "PATCH", "DELETE", "PUT", "HEAD", "OPTIONS", "get"])
def test_non_get_methods_are_rejected(method: str) -> None:
    with pytest.raises(RequestRejected):
        transport(SpySession()).request(method, "/v1/courses/123")


@pytest.mark.parametrize(
    "path",
    [
        "/v1/courses",
        "/v1/courses/",
        "/v1/courses/123/",
        "/v1/courses/123/announcements",
        "/v1/courses/123/teachers",
        "/v1/courses/123/courseWork/9",
        "/v1/courses/123/courseWork/9/studentSubmissions/5",
        "/v1/courses/123/courseWork/-/studentSubmissions",
        "/v1/userProfiles/me",
        "/v1/invitations",
        "/v1/courses/%2e%2e/students",
        "/v1/courses/123/%2e%2e/456/students",
        "/v1/courses/123/../456/students",
        "/v1/courses/123/students/../../x",
        "//v1/courses/123",
        "/v1//courses/123",
        "/v1/courses/123?x=1",
        "/v1/courses/123#frag",
        "/v1/courses/123 /students",
        "/v1/courses/12\n3",
        "https://evil.example/v1/courses/123",
        "v1/courses/123",
        "/v1/courses/123\\students",
    ],
)
def test_unknown_or_tricky_paths_are_rejected(path: str) -> None:
    with pytest.raises(RequestRejected):
        transport(SpySession()).get(path)


@pytest.mark.parametrize(
    "params", [{"fields": "x"}, {"access_token": "t"}, {"key": "k"}, {"orderBy": "x"}]
)
def test_extra_query_keys_are_rejected(params: dict[str, Any]) -> None:
    with pytest.raises(RequestRejected):
        transport(SpySession()).get("/v1/courses/123/students", params)


def test_course_endpoint_takes_no_query() -> None:
    with pytest.raises(RequestRejected):
        transport(SpySession()).get("/v1/courses/123", {"pageSize": 10})


@pytest.mark.parametrize("states", ["DRAFT", "DELETED", ["PUBLISHED", "DRAFT"], ""])
def test_only_published_coursework_may_be_requested(states: Any) -> None:
    with pytest.raises(RequestRejected):
        transport(SpySession()).get("/v1/courses/123/courseWork", {"courseWorkStates": states})


@pytest.mark.parametrize("size", [0, -1, 1001, "10", 1.5, True])
def test_page_size_must_be_an_int_in_range(size: Any) -> None:
    with pytest.raises(RequestRejected):
        transport(SpySession()).get("/v1/courses/123/students", {"pageSize": size})


def test_page_token_charset_is_checked() -> None:
    with pytest.raises(RequestRejected):
        transport(SpySession()).get("/v1/courses/123/students", {"pageToken": "a b&c=d"})


def test_course_outside_the_allowlist_is_rejected() -> None:
    with pytest.raises(RequestRejected):
        transport(SpySession()).get("/v1/courses/999/students")


def test_all_five_shapes_are_accepted() -> None:
    for path in (
        "/v1/courses/123",
        "/v1/courses/123/topics",
        "/v1/courses/123/courseWork",
        "/v1/courses/123/students",
        "/v1/courses/123/courseWork/77/studentSubmissions",
    ):
        validate_request("GET", path, None, IDS)


def test_successful_get_builds_the_classroom_url() -> None:
    session = ScriptedSession(FakeResponse(200, {"id": "123"}))
    body = transport(session).get("/v1/courses/123")
    assert body == {"id": "123"}
    assert session.calls == [("https://classroom.googleapis.com/v1/courses/123", None)]


def test_pagination_follows_next_page_token() -> None:
    session = ScriptedSession(
        FakeResponse(200, {"students": [{"a": 1}], "nextPageToken": "t2"}),
        FakeResponse(200, {"students": [{"a": 2}]}),
    )
    items = list(
        transport(session).get_all("/v1/courses/123/students", "students", {"pageSize": 1})
    )
    assert items == [{"a": 1}, {"a": 2}]
    assert session.calls[1][1] == {"pageSize": 1, "pageToken": "t2"}


def test_pagination_stops_on_endless_tokens() -> None:
    class Endless:
        def get(self, url: str, **kw: Any) -> FakeResponse:
            return FakeResponse(200, {"students": [], "nextPageToken": "again"})

    with pytest.raises(TransportError, match="too many pages"):
        list(transport(Endless()).get_all("/v1/courses/123/students", "students"))


def test_retries_429_and_5xx_then_succeeds() -> None:
    sleeps: list[float] = []
    session = ScriptedSession(
        FakeResponse(429, headers={"Retry-After": "3"}),
        FakeResponse(503),
        FakeResponse(200, {"ok": 1}),
    )
    t = AllowlistedTransport(session, course_ids=IDS, sleep=sleeps.append)
    assert t.get("/v1/courses/123") == {"ok": 1}
    assert sleeps == [3.0, 2.0]


def test_retries_are_bounded_and_error_has_no_body() -> None:
    session = ScriptedSession(*[FakeResponse(500, {"secret": "student name"}) for _ in range(10)])
    with pytest.raises(TransportError) as info:
        transport(session, max_retries=2).get("/v1/courses/123")
    assert len(session.calls) == 3
    assert "student name" not in str(info.value)


def test_client_errors_are_not_retried() -> None:
    session = ScriptedSession(FakeResponse(403, {"error": "x"}))
    with pytest.raises(TransportError, match="HTTP 403"):
        transport(session).get("/v1/courses/123")
    assert len(session.calls) == 1


def test_non_object_json_is_rejected() -> None:
    with pytest.raises(TransportError):
        transport(ScriptedSession(FakeResponse(200, [1, 2]))).get("/v1/courses/123")
