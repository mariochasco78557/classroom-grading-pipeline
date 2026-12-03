"""End to end on the synthetic fixtures; outputs must equal the committed golden files byte for byte."""

from __future__ import annotations

import filecmp
import importlib.util
import sys
from pathlib import Path

import pytest

from classroom_grading.cli import main
from conftest import EXPECTED, FIXTURES, ROOT

GOLDEN = ("summary.csv", "radar.md", "tracking.csv")


def run_demo(out: Path) -> int:
    return main(
        [
            "demo",
            "--fixtures",
            str(FIXTURES),
            "--rules",
            str(ROOT / "examples" / "rules.weighted.yaml"),
            "--out",
            str(out),
        ]
    )


def test_demo_outputs_match_the_golden_files(tmp_path: Path) -> None:
    out = tmp_path / "demo"
    assert run_demo(out) == 0
    for name in GOLDEN:
        assert (out / name).read_bytes() == (EXPECTED / name).read_bytes(), (
            f"{name} differs from examples/expected; run `make golden` and review the diff"
        )
    assert (out / "grades.xlsx").exists()


def test_demo_is_repeatable(tmp_path: Path) -> None:
    out = tmp_path / "demo"
    assert run_demo(out) == 0
    first = (out / "summary.csv").read_bytes()
    assert run_demo(out) == 0
    assert (out / "summary.csv").read_bytes() == first


def test_golden_outputs_contain_only_synthetic_people() -> None:
    names = {line.split(",")[2] for line in (EXPECTED / "summary.csv").read_text().splitlines()[1:]}
    assert len(names) == 72
    assert all(n.startswith("Student ") for n in names)
    assert "Student A01" in names


def test_edge_students_land_where_the_fixtures_intend() -> None:
    rows = {}
    for line in (EXPECTED / "summary.csv").read_text().splitlines()[1:]:
        f = line.split(",")
        rows[(f[0], f[2])] = f
    cut = rows[("ROBOTICS-2", "Student B01")]
    assert cut[3] == "5.00" and cut[4] == "Pass" and cut[5] == ""
    good = rows[("ROBOTICS-2", "Student B02")]
    assert good[3] == "6.50" and good[4] == "Good"
    idle = rows[("DIGITAL-3", "Student C03")]
    assert idle[3] == "" and idle[4] == "" and int(idle[10]) >= 5


def test_fixture_generator_is_deterministic(tmp_path: Path) -> None:
    spec = importlib.util.spec_from_file_location(
        "make_fixtures", ROOT / "scripts" / "make_fixtures.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    target = tmp_path / "regenerated"
    module.main(target)
    cmp = filecmp.dircmp(FIXTURES, target)

    def same(c: filecmp.dircmp[str]) -> bool:
        return not (c.left_only or c.right_only or c.diff_files or c.funny_files) and all(
            same(sub) for sub in c.subdirs.values()
        )

    assert same(cmp)


def test_fetch_then_grade_then_radar_through_the_cli(tmp_path: Path) -> None:
    snap, out = tmp_path / "snap", tmp_path / "out"
    rules = str(ROOT / "examples" / "rules.simple.yaml")
    assert main(["fetch", "--fixtures", str(FIXTURES), "--out", str(snap)]) == 0
    assert (
        main(
            ["grade", "--rules", rules, "--snapshot", str(snap), "--out", str(out), "--term", "T1"]
        )
        == 0
    )
    assert (
        main(
            [
                "radar",
                "--rules",
                rules,
                "--snapshot",
                str(snap),
                "--out",
                str(out / "radar.md"),
                "--previous",
                str(snap),
            ]
        )
        == 0
    )
    assert (
        main(
            [
                "track",
                "--rules",
                rules,
                "--snapshot",
                str(snap),
                "--term",
                "T1",
                "--csv",
                str(out / "t.csv"),
            ]
        )
        == 0
    )
    assert (out / "grades.xlsx").exists() and (out / "radar.md").exists()


def test_track_requires_a_term(tmp_path: Path) -> None:
    snap = tmp_path / "snap"
    assert main(["fetch", "--fixtures", str(FIXTURES), "--out", str(snap)]) == 0
    assert (
        main(
            ["track", "--rules", str(ROOT / "examples/rules.simple.yaml"), "--snapshot", str(snap)]
        )
        == 1
    )


def test_live_fetch_without_course_ids_is_refused(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["fetch"]) == 1
    assert "allowlist" in capsys.readouterr().out
