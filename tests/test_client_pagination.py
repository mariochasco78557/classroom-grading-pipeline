from __future__ import annotations

from typing import Any

import pytest

from classroom_grading.client import ClassroomReader
from classroom_grading.fixtures import FixtureTransport
from classroom_grading.transport import BaseTransport, Matched, RequestRejected, TransportError
from conftest import FIXTURES

TECH = "9100000001"


def reader(*ids: str) -> ClassroomReader:
    return ClassroomReader(FixtureTransport(FIXTURES, frozenset(ids or (TECH,))))


def test_students_span_two_pages_and_all_are_returned() -> None:
    students = reader().students(TECH)
    assert len(students) == 24
    assert len({s["userId"] for s in students}) == 24
    assert (FIXTURES / TECH / "students.2.json").exists()


def test_submissions_are_paginated_too() -> None:
    subs = reader().submissions(TECH, "4101")
    assert 20 < len(subs) <= 24


def test_fetch_course_returns_every_resource() -> None:
    blob = reader().fetch_course(TECH)
    assert set(blob) == {"course", "topics", "courseWork", "students", "studentSubmissions"}
    assert blob["course"]["name"] == "TECH-1A"
    assert len(blob["courseWork"]) == 16
    assert len(blob["studentSubmissions"]) > 24 * 10


def test_fixture_transport_applies_the_same_allowlist() -> None:
    with pytest.raises(RequestRejected):
        reader().students("9100000002")
    with pytest.raises(RequestRejected):
        FixtureTransport(FIXTURES).request("POST", f"/v1/courses/{TECH}")


def test_missing_fixture_is_a_transport_error() -> None:
    with pytest.raises(TransportError, match="no fixture"):
        reader().submissions(TECH, "nope")


def test_fixture_page_tokens_must_look_like_ours() -> None:
    t = FixtureTransport(FIXTURES, frozenset({TECH}))
    with pytest.raises(TransportError):
        t.get(f"/v1/courses/{TECH}/students", {"pageToken": "../../etc"})


class Stub(BaseTransport):
    def __init__(self, items: list[dict[str, Any]]) -> None:
        super().__init__(None)
        self.items = items

    def _send(self, matched: Matched, path: str, params: dict[str, Any]) -> dict[str, Any]:
        return {"courseWork": self.items}


def test_client_drops_coursework_that_is_not_published() -> None:
    items = [
        {"id": "1", "state": "PUBLISHED"},
        {"id": "2", "state": "DRAFT"},
        {"id": "3", "state": "DELETED"},
    ]
    assert [c["id"] for c in ClassroomReader(Stub(items)).coursework("5")] == ["1"]
