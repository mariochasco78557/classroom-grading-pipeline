"""Allowlisted, GET-only transport for the Classroom API.

Every request is checked by :func:`validate_request` before any socket is opened. The check compares the
raw path against five exact shapes, restricts query keys per shape and (optionally) restricts course ids.
A read-only OAuth scope is not the barrier here; this module is. There is no code path that builds a
POST, PATCH or DELETE request to Classroom.
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from typing import Any, Protocol

CLASSROOM_BASE = "https://classroom.googleapis.com"
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
MAX_PAGES = 1000

_ID = r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}"  # must not start with "-" (courseWork/- means "all")
_PAGING = frozenset({"pageSize", "pageToken"})


class RequestRejected(Exception):
    """The request is outside the allowlist. Raised before any network access."""


class TransportError(Exception):
    """The request was allowed but failed (HTTP error or retries exhausted)."""


@dataclass(frozen=True)
class Shape:
    name: str
    pattern: re.Pattern[str]
    query_keys: frozenset[str]


SHAPES: tuple[Shape, ...] = (
    Shape("course", re.compile(rf"/v1/courses/(?P<course>{_ID})"), frozenset()),
    Shape("topics", re.compile(rf"/v1/courses/(?P<course>{_ID})/topics"), _PAGING),
    Shape(
        "courseWork",
        re.compile(rf"/v1/courses/(?P<course>{_ID})/courseWork"),
        _PAGING | {"courseWorkStates"},
    ),
    Shape("students", re.compile(rf"/v1/courses/(?P<course>{_ID})/students"), _PAGING),
    Shape(
        "submissions",
        re.compile(rf"/v1/courses/(?P<course>{_ID})/courseWork/(?P<work>{_ID})/studentSubmissions"),
        _PAGING,
    ),
)


@dataclass(frozen=True)
class Matched:
    shape: Shape
    groups: Mapping[str, str]


def validate_request(
    method: str,
    path: str,
    params: Mapping[str, Any] | None = None,
    course_ids: frozenset[str] | None = None,
) -> Matched:
    """Return the matched shape or raise :class:`RequestRejected`. Pure: no I/O."""
    if method != "GET":
        raise RequestRejected("only GET is allowed")
    for shape in SHAPES:
        found = shape.pattern.fullmatch(path)
        if found:
            break
    else:
        raise RequestRejected("path is not in the allowlist")
    groups = found.groupdict()
    if course_ids is not None and groups["course"] not in course_ids:
        raise RequestRejected("course id is not in the allowlist")
    query = dict(params or {})
    extra = set(query) - shape.query_keys
    if extra:
        raise RequestRejected(f"query keys not allowed: {sorted(extra)}")
    if "courseWorkStates" in query and query["courseWorkStates"] != "PUBLISHED":
        raise RequestRejected("courseWorkStates must be PUBLISHED")
    size = query.get("pageSize")
    if "pageSize" in query and not (
        isinstance(size, int) and not isinstance(size, bool) and 1 <= size <= 1000
    ):
        raise RequestRejected("pageSize must be an integer between 1 and 1000")
    if "pageToken" in query and not re.fullmatch(
        r"[A-Za-z0-9_=.\-+/]{1,2048}", str(query["pageToken"])
    ):
        raise RequestRejected("pageToken has unexpected characters")
    return Matched(shape, groups)


class Response(Protocol):
    status_code: int
    headers: Mapping[str, str]

    def json(self) -> Any: ...


class HttpSession(Protocol):
    """The only session method the transport uses. ``AuthorizedSession`` satisfies it."""

    def get(
        self, url: str, *, params: Mapping[str, Any] | None = ..., timeout: float = ...
    ) -> Response: ...


class BaseTransport:
    """Common request entry point: validation first, then the backend-specific ``_send``."""

    def __init__(self, course_ids: frozenset[str] | None = None) -> None:
        self.course_ids = course_ids

    def request(
        self, method: str, path: str, params: Mapping[str, Any] | None = None
    ) -> dict[str, Any]:
        matched = validate_request(method, path, params, self.course_ids)
        return self._send(matched, path, dict(params or {}))

    def get(self, path: str, params: Mapping[str, Any] | None = None) -> dict[str, Any]:
        return self.request("GET", path, params)

    def get_all(
        self, path: str, items_key: str, params: Mapping[str, Any] | None = None
    ) -> Iterator[dict[str, Any]]:
        """Yield every item of a paginated list, following ``nextPageToken``."""
        query = dict(params or {})
        for _ in range(MAX_PAGES):
            page = self.get(path, query)
            yield from page.get(items_key, [])
            token = page.get("nextPageToken")
            if not token:
                return
            query["pageToken"] = token
        raise TransportError("too many pages")

    def _send(self, matched: Matched, path: str, params: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError


class AllowlistedTransport(BaseTransport):
    """Real HTTP backend. Retries 429 and 5xx with exponential backoff."""

    def __init__(
        self,
        session: HttpSession,
        *,
        course_ids: frozenset[str] | None,
        base_url: str = CLASSROOM_BASE,
        timeout: float = 30.0,
        max_retries: int = 4,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        super().__init__(course_ids)
        self._session = session
        self._base_url = base_url
        self._timeout = timeout
        self._max_retries = max_retries
        self._sleep = sleep

    def _send(self, matched: Matched, path: str, params: dict[str, Any]) -> dict[str, Any]:
        url = f"{self._base_url}{path}"
        for attempt in range(self._max_retries + 1):
            response = self._session.get(url, params=params or None, timeout=self._timeout)
            if response.status_code == 200:
                body = response.json()
                if not isinstance(body, dict):
                    raise TransportError("unexpected response shape")
                return body
            if response.status_code in RETRY_STATUSES and attempt < self._max_retries:
                self._sleep(_backoff(attempt, response.headers.get("Retry-After")))
                continue
            # The body is never included: it may contain personal data.
            raise TransportError(
                f"{matched.shape.name} request failed with HTTP {response.status_code}"
            )
        raise TransportError("retries exhausted")


def _backoff(attempt: int, retry_after: str | None) -> float:
    if retry_after and retry_after.isdigit():
        return float(min(int(retry_after), 60))
    return float(min(2**attempt, 30))
