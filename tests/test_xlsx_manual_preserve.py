from __future__ import annotations

import os
from pathlib import Path

import pytest
from openpyxl import Workbook, load_workbook

from classroom_grading import pipeline
from classroom_grading.cli import main
from classroom_grading.export.manual import UnreadableWorkbook, load_existing
from classroom_grading.export.xlsx import sheet_title
from conftest import FIXTURES, ROOT

RULES = ROOT / "examples" / "rules.weighted.yaml"


@pytest.fixture
def snapshot(tmp_path: Path) -> Path:
    snap = tmp_path / "snap"
    assert main(["fetch", "--fixtures", str(FIXTURES), "--out", str(snap)]) == 0
    return snap


def evaluate(snapshot: Path):  # type: ignore[no-untyped-def]
    return pipeline.evaluate(RULES, snapshot, "T1", None)


def col(ws, header: str) -> int:  # type: ignore[no-untyped-def]
    return [c.value for c in ws[1]].index(header) + 1


def test_generated_workbook_has_the_expected_sheets(snapshot: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    pipeline.write_grades(evaluate(snapshot), out)
    wb = load_workbook(out / "grades.xlsx")
    assert wb.sheetnames == ["Summary", "Legend", "DIGITAL-3", "ROBOTICS-2", "TECH-1A"]
    legend = {r[0]: r[1] for r in wb["Legend"].iter_rows(min_row=2, values_only=True)}
    assert "sha256" in " ".join(legend)
    assert "No model is involved" in legend["Decisions"]
    tech = wb["TECH-1A"]
    assert tech.max_row == 25 and tech.freeze_panes == "C2" and tech.auto_filter.ref
    assert "Notes" in [c.value for c in tech[1]]


def test_manual_columns_extra_columns_and_sheets_survive_two_regenerations(
    snapshot: Path, tmp_path: Path
) -> None:
    out = tmp_path / "out"
    ev = evaluate(snapshot)
    pipeline.write_grades(ev, out)
    path = out / "grades.xlsx"
    wb = load_workbook(path)
    ws = wb["TECH-1A"]
    ws.cell(row=2, column=col(ws, "Notes"), value="call home")
    extra = ws.max_column + 1
    ws.cell(row=1, column=extra, value="Parents called")
    ws.cell(row=3, column=extra, value="yes")
    mine = wb.create_sheet("My plan")
    mine["A1"] = "keep me"
    wb.save(path)
    for _ in range(2):
        pipeline.write_grades(ev, out)
        again = load_workbook(path)
        sheet = again["TECH-1A"]
        assert sheet.cell(row=2, column=col(sheet, "Notes")).value == "call home"
        assert sheet.cell(row=3, column=col(sheet, "Parents called")).value == "yes"
        assert again["My plan"]["A1"].value == "keep me"
    assert "Manual_orphans" not in again.sheetnames


def test_manual_cells_of_a_vanished_student_move_to_orphans(snapshot: Path, tmp_path: Path) -> None:
    import json

    out = tmp_path / "out"
    pipeline.write_grades(evaluate(snapshot), out)
    path = out / "grades.xlsx"
    wb = load_workbook(path)
    ws = wb["TECH-1A"]
    gone_id, gone_name = ws.cell(row=2, column=1).value, ws.cell(row=2, column=2).value
    ws.cell(row=2, column=col(ws, "Notes"), value="important note")
    wb.save(path)
    blob = json.loads((snapshot / "9100000001.json").read_text(encoding="utf-8"))
    blob["students"] = [s for s in blob["students"] if s["userId"] != gone_id]
    (snapshot / "9100000001.json").write_text(json.dumps(blob), encoding="utf-8")
    for _ in range(2):  # the orphan must survive a second regeneration too
        pipeline.write_grades(evaluate(snapshot), out)
        orphans = list(load_workbook(path)["Manual_orphans"].iter_rows(min_row=2, values_only=True))
        assert orphans == [("TECH-1A", gone_id, gone_name, "Notes", "important note")]


def test_unreadable_workbook_aborts_without_touching_the_file(
    snapshot: Path, tmp_path: Path
) -> None:
    out = tmp_path / "out"
    out.mkdir()
    path = out / "grades.xlsx"
    path.write_bytes(b"this is not a zip file")
    os.utime(path, (1_000_000, 1_000_000))
    before = path.stat()
    with pytest.raises(UnreadableWorkbook):
        pipeline.write_grades(evaluate(snapshot), out)
    after = path.stat()
    assert path.read_bytes() == b"this is not a zip file"
    assert after.st_mtime == before.st_mtime
    assert not (out / "summary.csv").exists()


def test_cli_exits_with_code_3_on_an_unreadable_workbook(
    snapshot: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"
    out.mkdir()
    (out / "grades.xlsx").write_bytes(b"garbage")
    code = main(
        [
            "grade",
            "--rules",
            str(RULES),
            "--snapshot",
            str(snapshot),
            "--out",
            str(out),
            "--term",
            "T1",
        ]
    )
    assert code == 3
    assert "Nothing was written" in capsys.readouterr().err


def test_a_course_sheet_without_an_id_column_is_treated_as_unreadable(
    snapshot: Path, tmp_path: Path
) -> None:
    out = tmp_path / "out"
    out.mkdir()
    wb = Workbook()
    wb.active.title = "TECH-1A"
    wb.active.append(["Name only", "Notes"])
    wb.save(out / "grades.xlsx")
    with pytest.raises(UnreadableWorkbook, match="no 'ID' column"):
        pipeline.write_grades(evaluate(snapshot), out)


def test_missing_workbook_means_a_fresh_start(tmp_path: Path) -> None:
    assert load_existing(tmp_path / "nothing.xlsx") is None


def test_sheet_titles_are_valid_and_unique() -> None:
    taken: set[str] = set()
    names = ["A/B:C", "x" * 40, "x" * 40, "Summary", "Legend"]
    titles = []
    for name in names:
        title = sheet_title(name, taken)
        taken.add(title)
        titles.append(title)
    assert len(set(titles)) == len(titles)
    assert all(len(t) <= 31 and not set("[]:*?/\\") & set(t) for t in titles)
    assert "Summary" not in titles and "Legend" not in titles
