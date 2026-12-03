"""Reader for the five Classroom resources the pipeline needs (raw API JSON in, raw JSON out)."""

from __future__ import annotations

from typing import Any

from .transport import BaseTransport

PAGE_SIZE = 100


class ClassroomReader:
    def __init__(self, transport: BaseTransport) -> None:
        self._t = transport

    def course(self, course_id: str) -> dict[str, Any]:
        return self._t.get(f"/v1/courses/{course_id}")

    def topics(self, course_id: str) -> list[dict[str, Any]]:
        return list(
            self._t.get_all(f"/v1/courses/{course_id}/topics", "topic", {"pageSize": PAGE_SIZE})
        )

    def coursework(self, course_id: str) -> list[dict[str, Any]]:
        """Published coursework only (the filter is sent to the API and re-checked locally)."""
        params = {"courseWorkStates": "PUBLISHED", "pageSize": PAGE_SIZE}
        items = self._t.get_all(f"/v1/courses/{course_id}/courseWork", "courseWork", params)
        return [item for item in items if item.get("state", "PUBLISHED") == "PUBLISHED"]

    def students(self, course_id: str) -> list[dict[str, Any]]:
        return list(
            self._t.get_all(
                f"/v1/courses/{course_id}/students", "students", {"pageSize": PAGE_SIZE}
            )
        )

    def submissions(self, course_id: str, coursework_id: str) -> list[dict[str, Any]]:
        path = f"/v1/courses/{course_id}/courseWork/{coursework_id}/studentSubmissions"
        return list(self._t.get_all(path, "studentSubmissions", {"pageSize": PAGE_SIZE}))

    def fetch_course(self, course_id: str) -> dict[str, Any]:
        """Everything for one course, in the raw shape stored by snapshots."""
        coursework = self.coursework(course_id)
        submissions: list[dict[str, Any]] = []
        for item in coursework:
            submissions.extend(self.submissions(course_id, str(item["id"])))
        return {
            "course": self.course(course_id),
            "topics": self.topics(course_id),
            "courseWork": coursework,
            "students": self.students(course_id),
            "studentSubmissions": submissions,
        }
