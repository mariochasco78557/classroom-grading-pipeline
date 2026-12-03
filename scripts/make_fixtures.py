"""Generate the synthetic Classroom fixtures in ``examples/fixtures`` (seeded, deterministic).

Everything here is invented: three fictional courses, named Student A01 ... A24
(B01 ... for the second course, C01 ... for the third). Run ``python scripts/make_fixtures.py`` and commit
the result; re-running must not change a single byte.
"""

from __future__ import annotations

import json
import random
import shutil
import sys
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

SEED = 20261203
SNAPSHOT_AT = datetime(2026, 11, 10, 9, 0, tzinfo=UTC)
FIRST_WORK_DAY = datetime(2026, 9, 14, 8, 0, tzinfo=UTC)
PAGE = 20
STUDENTS = 24


@dataclass(frozen=True)
class Work:
    title: str
    topic: int
    max_points: float | None
    dated: bool = True
    state: str = "PUBLISHED"
    exam: bool = False
    bonus: bool = False
    created: datetime | None = None


@dataclass(frozen=True)
class CourseSpec:
    cid: str
    name: str
    section: str
    letter: str
    topics: tuple[str, ...]
    works: tuple[Work, ...]


def w(title: str, topic: int, mx: float | None = 10, **kw: Any) -> Work:
    return Work(title, topic, mx, **kw)


COURSES = (
    CourseSpec(
        "9100000001",
        "TECH-1A",
        "Technology, year 1 (fictional)",
        "A",
        (
            "Unit 1: Design process",
            "Unit 2: Materials",
            "Unit 3: Structures and mechanisms",
            "Exams",
        ),
        (
            w(
                "Summer reading (previous term)",
                0,
                10,
                created=datetime(2026, 6, 10, 8, 0, tzinfo=UTC),
            ),
            w("Safety rules worksheet", 0),
            w("Design brief", 0),
            w("Exam 1: Design process", 3, 100, exam=True),
            w("Sketching homework", 0),
            w("Material samples report", 1, 20),
            w("Unit test 1: Materials", 3, 20, exam=True),
            w("Lab report: wood", 1),
            w("Lab report: plastics", 1),
            w("Exam 2: Structures", 3, 100, exam=True),
            w("Bridge model", 2),
            w("Peer review", 2),
            w("Bonus: recycling poster", 2, 10, bonus=True),
            w("Reflection journal", 2),
            w("Exam 3: Mechanisms", 3, 100, exam=True),
            w("Gear train sketch", 2),
        ),
    ),
    CourseSpec(
        "9100000002",
        "ROBOTICS-2",
        "Robotics, year 2 (fictional)",
        "B",
        ("Sensors", "Motors", "Projects"),
        tuple(
            w(t, topic, mx)
            for t, topic, mx in (
                ("Light sensor lab", 0, 10),
                ("Distance sensor lab", 0, 20),
                ("Sensor quiz", 0, 10),
                ("Line follower, part 1", 2, 100),
                ("Motor speed lab", 1, 10),
                ("Servo calibration", 1, 10),
                ("Motor quiz", 1, 20),
                ("Line follower, part 2", 2, 100),
                ("Obstacle avoidance", 2, 10),
                ("Code review", 2, 10),
                ("Maze planning", 2, 10),
                ("Maze robot demo", 2, 100),
                ("Lab notebook check", 2, 10),
                ("Showcase poster", 2, 10),
                ("Peer feedback", 2, 10),
            )
        ),
    ),
    CourseSpec(
        "9100000003",
        "DIGITAL-3",
        "Digital skills, year 3 (fictional)",
        "C",
        ("Spreadsheets", "Presentations", "Online safety"),
        (
            *(w(f"Spreadsheet task {n}", 0, dated=False) for n in (1, 2, 3, 4)),
            *(w(f"Presentation task {n}", 1, 20, dated=False) for n in (1, 2, 3)),
            w("Safe passwords activity", 2, dated=False),
            w("Phishing spot-the-signs", 2, dated=False),
            w("Class discussion (no points)", 2, None, dated=False),
            w("Extra credit: data chart", 0, 10, bonus=True, dated=False),
            w("Upcoming project (unpublished)", 1, 10, state="DRAFT", dated=False),
            w("Portfolio check 1", 1),
            w("Portfolio check 2", 1, dated=False),
            w("Portfolio check 3", 1, dated=False),
        ),
    ),
)
# Archetypes by student number (1-based); every other student is drawn from a seeded distribution.
ARCHETYPE = {
    1: "cut5",
    2: "cut65",
    3: "inactive",
    4: "drafts",
    5: "late",
    6: "stalled",
    7: "failing",
    8: "reclaimed",
    24: "newcomer",
}


def iso(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def pages(items: list[dict[str, Any]], key: str) -> list[dict[str, Any]]:
    chunks = [items[i : i + PAGE] for i in range(0, max(len(items), 1), PAGE)]
    out = []
    for number, chunk in enumerate(chunks, start=1):
        page: dict[str, Any] = {key: chunk}
        if number < len(chunks):
            page["nextPageToken"] = f"p{number + 1}"
        out.append(page)
    return out


def dump(path: Path, page_list: list[dict[str, Any]]) -> None:
    for number, page in enumerate(page_list, start=1):
        name = path.name if number == 1 else path.with_suffix(f".{number}.json").name
        path.parent.mkdir(parents=True, exist_ok=True)
        (path.parent / name).write_text(
            json.dumps(page, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )


def work_dict(spec: CourseSpec, index: int, work: Work, ci: int) -> dict[str, Any]:
    created = work.created or FIRST_WORK_DAY + timedelta(days=int(3.3 * index))
    item: dict[str, Any] = {
        "courseId": spec.cid,
        "id": str(4000 + ci * 100 + index),
        "title": work.title,
        "state": work.state,
        "workType": "ASSIGNMENT",
        "creationTime": iso(created),
        "topicId": f"{ci}{work.topic + 1}",
    }
    if work.max_points is not None:
        item["maxPoints"] = work.max_points
    if work.dated:
        due = created + timedelta(days=7)
        item["dueDate"] = {"year": due.year, "month": due.month, "day": due.day}
        item["dueTime"] = {"hours": 22, "minutes": 0}
    return item


def make_submission(
    spec: CourseSpec,
    ci: int,
    student: int,
    k: int,
    item: dict[str, Any],
    work: Work,
    ability: float,
) -> dict[str, Any] | None:
    kind = ARCHETYPE.get(student, "regular")
    rng = random.Random(f"{SEED}-{spec.cid}-{student}-{k}")
    created = datetime.strptime(item["creationTime"], "%Y-%m-%dT%H:%M:%S.000Z").replace(tzinfo=UTC)
    if kind == "newcomer" and k < 6 and work.created is None:
        return None
    due = None
    if "dueDate" in item:
        d = item["dueDate"]
        due = datetime(d["year"], d["month"], d["day"], 22, 0, tzinfo=UTC)
    age = (SNAPSHOT_AT - created).days
    recent = age < 10
    base = {
        "courseId": spec.cid,
        "courseWorkId": item["id"],
        "id": f"{item['id']}-{student:02d}",
        "userId": f"{ci}{student:04d}1",
        "creationTime": item["creationTime"],
        "state": "NEW",
        "updateTime": item["creationTime"],
    }
    handed = {"inactive": 0.0, "stalled": 1.0 if k <= 3 else 0.0, "failing": 0.8}.get(kind, 0.97)
    if recent:
        handed = min(handed, 0.9)
    if spec.letter == "C" and k >= 12:
        handed = min(handed, 0.4)
    if kind in ("drafts", "cut5", "cut65") and not recent:
        handed = 1.0
    if rng.random() > handed:
        return {**base, "state": rng.choice(["NEW", "CREATED"]), "late": False}
    skill = {"cut5": 5.0, "cut65": 6.5, "failing": 3.4}.get(kind, ability)
    grade10 = (
        skill
        if kind in ("cut5", "cut65")
        else min(10.0, max(0.0, skill + rng.gauss(0, 1.0) - (0.6 if work.exam else 0)))
    )
    if work.bonus and student in (10, 11):
        grade10 = 12.0
    when = (due or created + timedelta(days=9)) - timedelta(hours=rng.randint(2, 70))
    late = False
    if kind == "late" and rng.random() < 0.6 and due:
        when, late = due + timedelta(hours=rng.randint(3, 40)), True
    when = max(
        created + timedelta(hours=1), min(when, SNAPSHOT_AT - timedelta(hours=rng.randint(1, 30)))
    )
    if due and when > due:
        late = True
    out = {**base, "state": "TURNED_IN", "late": late, "updateTime": iso(when)}
    if kind == "reclaimed" and k % 4 == 0:
        return {**out, "state": "RECLAIMED_BY_STUDENT", "late": False}
    if work.max_points:
        points = (
            round(grade10 * work.max_points / 10 * 2) / 2
            if kind not in ("cut5", "cut65")
            else grade10 * work.max_points / 10
        )
    else:
        return out
    if kind == "drafts" or (recent and rng.random() < 0.6):
        out["draftGrade"] = points
    elif not recent:
        out.update(
            state="RETURNED",
            assignedGrade=points,
            draftGrade=points,
            updateTime=iso(when + timedelta(days=2)),
        )
    return out


def main(root: Path) -> None:
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    meta = {
        "generator": "scripts/make_fixtures.py",
        "seed": SEED,
        "snapshot_at": SNAPSHOT_AT.isoformat(),
        "synthetic": True,
    }
    (root / "meta.json").write_text(
        json.dumps(meta, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    for ci, spec in enumerate(COURSES, start=1):
        base = root / spec.cid
        dump(
            base / "course.json",
            [{"id": spec.cid, "name": spec.name, "section": spec.section, "courseState": "ACTIVE"}],
        )
        topics = [
            {"courseId": spec.cid, "topicId": f"{ci}{i + 1}", "name": n}
            for i, n in enumerate(spec.topics)
        ]
        dump(base / "topics.json", pages(topics, "topic"))
        rng = random.Random(f"{SEED}-{spec.cid}-roster")
        students = [
            {
                "courseId": spec.cid,
                "userId": f"{ci}{n:04d}1",
                "profile": {
                    "id": f"{ci}{n:04d}1",
                    "name": {
                        "givenName": "Student",
                        "familyName": f"{spec.letter}{n:02d}",
                        "fullName": f"Student {spec.letter}{n:02d}",
                    },
                },
            }
            for n in range(1, STUDENTS + 1)
        ]
        dump(base / "students.json", pages(students, "students"))
        abilities = {n: min(9.8, max(4.5, rng.gauss(7.2, 1.4))) for n in range(1, STUDENTS + 1)}
        items = [work_dict(spec, i, wk, ci) for i, wk in enumerate(spec.works, start=1)]
        published = [it for it in items if it["state"] == "PUBLISHED"]
        dump(base / "courseWork.json", pages(published, "courseWork"))
        for k, (item, wk) in enumerate(zip(items, spec.works, strict=True), start=1):
            if item["state"] != "PUBLISHED":
                continue
            subs = [
                s
                for n in range(1, STUDENTS + 1)
                if (s := make_submission(spec, ci, n, k, item, wk, abilities[n]))
            ]
            dump(base / "submissions" / f"{item['id']}.json", pages(subs, "studentSubmissions"))
    print(f"fixtures written to {root}")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("examples/fixtures"))
