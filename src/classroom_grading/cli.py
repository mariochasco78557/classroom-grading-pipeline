"""``cgp`` command line interface."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from rich.console import Console

from . import __version__, auth, pipeline
from .client import ClassroomReader
from .config import Settings
from .export.manual import UnreadableWorkbook
from .fixtures import FixtureTransport, RecordingTransport
from .report import render_radar, render_summary
from .safety import WorktreeError
from .snapshot import write_snapshot
from .timeutil import parse_cli_instant
from .token_store import TokenStoreError, make_store
from .transport import AllowlistedTransport, BaseTransport, RequestRejected, TransportError

EXIT_ERROR = 1
EXIT_UNREADABLE_XLSX = 3
DEFAULT_RULES = Path("rules.example.yaml")
DEMO_RULES = Path("examples/rules.weighted.yaml")
DEMO_NOTE = "Call parent after the exam"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cgp", description="Read-only Classroom grading pipeline."
    )
    parser.add_argument("--version", action="version", version=f"cgp {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    a = sub.add_parser("auth", help="manage the OAuth login").add_subparsers(
        dest="action", required=True
    )
    a.add_parser("login", help="consent with the exact four read-only scopes")
    a.add_parser("revoke", help="revoke at Google and delete the local token")
    a.add_parser("status", help="show the store and granted scopes (never the token)")

    fetch = sub.add_parser("fetch", help="snapshot the courses to JSON files")
    fetch.add_argument("--fixtures", type=Path, help="read synthetic fixtures instead of the API")
    fetch.add_argument("--out", type=Path, help="snapshot directory (default: private state dir)")
    fetch.add_argument(
        "--course-id", action="append", default=[], help="repeatable; required for live fetches"
    )
    fetch.add_argument(
        "--record-fixtures", type=Path, help="also record raw responses (outside any worktree)"
    )

    def common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--rules", type=Path, default=DEFAULT_RULES)
        p.add_argument("--snapshot", type=Path, required=True)
        p.add_argument("--term")
        p.add_argument("--now", help="override the evaluation time (default: snapshot time)")

    grade = sub.add_parser("grade", help="compute grades; write xlsx and csv")
    common(grade)
    grade.add_argument("--out", type=Path, default=Path("out"))
    radar = sub.add_parser("radar", help="print and write the falling-behind digest")
    common(radar)
    radar.add_argument("--previous", type=Path, help="older snapshot to detect drops in the mean")
    radar.add_argument("--out", type=Path, default=Path("out/radar.md"))
    track = sub.add_parser("track", help="append-only tracking CSV")
    common(track)
    track.add_argument("--csv", type=Path, default=Path("out/tracking.csv"))

    demo = sub.add_parser(
        "demo", help="run everything on the synthetic fixtures; no account needed"
    )
    demo.add_argument("--fixtures", type=Path)
    demo.add_argument("--rules", type=Path, default=DEMO_RULES)
    demo.add_argument("--out", type=Path, default=Path("out/demo"))
    return parser


def _now(args: argparse.Namespace, tz: str) -> datetime | None:
    return parse_cli_instant(args.now, tz) if getattr(args, "now", None) else None


def _fixture_course_ids(root: Path) -> list[str]:
    return sorted(p.name for p in root.iterdir() if (p / "course.json").exists())


def _fixtures_meta(root: Path) -> dict[str, object]:
    import json

    return dict(json.loads((root / "meta.json").read_text(encoding="utf-8")))


def cmd_auth(args: argparse.Namespace, settings: Settings, console: Console) -> int:
    store = make_store(settings.token_store, settings.age_file)
    if args.action == "login":
        if settings.client_secret is None:
            console.print(
                "Set CGP_CLIENT_SECRET to the path of your Desktop client JSON (outside the repo)."
            )
            return EXIT_ERROR
        granted = auth.login(settings.client_secret, store)
        console.print(
            f"Logged in. Granted scopes ({len(granted)}) match the requested set exactly."
        )
    elif args.action == "revoke":
        revoked = auth.revoke(store)
        console.print(
            f"Local token deleted. Revoked at Google: {'yes' if revoked else 'no (check the permissions page)'}."
        )
    else:
        info = auth.status(store)
        console.print(
            f"store={info['store']} logged_in={info['logged_in']} scopes_ok={info['scopes_ok']}"
        )
        for scope in info["scopes"]:
            console.print(f"  {scope}")
    return 0


def cmd_fetch(args: argparse.Namespace, settings: Settings, console: Console) -> int:
    transport: BaseTransport
    synthetic = False
    if args.fixtures:
        ids = args.course_id or _fixture_course_ids(args.fixtures)
        transport = FixtureTransport(args.fixtures, frozenset(ids))
        fetched_at = datetime.fromisoformat(str(_fixtures_meta(args.fixtures)["snapshot_at"]))
        synthetic = bool(_fixtures_meta(args.fixtures).get("synthetic", False))
    else:
        ids = args.course_id or sorted(settings.course_ids)
        if not ids:
            console.print(
                "Pass --course-id or set CGP_COURSE_IDS: live fetches need an explicit course allowlist."
            )
            return EXIT_ERROR
        session = auth.authorized_session(make_store(settings.token_store, settings.age_file))
        transport = AllowlistedTransport(session, course_ids=frozenset(ids))
        fetched_at = datetime.now(UTC)
    if args.record_fixtures:
        transport = RecordingTransport(transport, args.record_fixtures)
    out = args.out or (settings.state_dir / "snapshot")
    reader = ClassroomReader(transport)
    blobs = {cid: reader.fetch_course(cid) for cid in ids}
    write_snapshot(out, fetched_at, blobs, synthetic=synthetic)
    console.print(f"Snapshot of {len(blobs)} course(s) written to {out}")
    return 0


def cmd_grade(args: argparse.Namespace, settings: Settings, console: Console) -> int:
    ev = pipeline.evaluate(args.rules, args.snapshot, args.term, _now(args, settings.timezone))
    path = pipeline.write_grades(ev, args.out)
    render_summary(console, ev.results, ev.rules)
    console.print(f"Wrote {path} and {args.out / pipeline.SUMMARY_CSV}")
    return 0


def cmd_radar(args: argparse.Namespace, settings: Settings, console: Console) -> int:
    ev = pipeline.evaluate(args.rules, args.snapshot, args.term, _now(args, settings.timezone))
    before = (
        pipeline.previous_means(args.rules, args.previous, args.term) if args.previous else None
    )
    entries = pipeline.radar_for(ev, before)
    pipeline.write_radar(ev, entries, args.out)
    render_radar(console, entries, ev.results, ev.rules)
    console.print(f"Wrote {args.out}")
    return 0


def cmd_track(args: argparse.Namespace, settings: Settings, console: Console) -> int:
    if not args.term:
        console.print("--term is required for tracking")
        return EXIT_ERROR
    ev = pipeline.evaluate(args.rules, args.snapshot, args.term, _now(args, settings.timezone))
    total, added, updated = pipeline.write_tracking(ev, args.term, args.csv)
    console.print(f"Tracking CSV: {total} rows ({added} added, {updated} updated) at {args.csv}")
    return 0


def _add_manual_note(workbook: Path) -> None:
    """Simulate a teacher typing in the first manual column of the first course sheet."""
    from openpyxl import load_workbook

    wb = load_workbook(workbook)
    ws = wb.worksheets[2]
    column = [c.value for c in ws[1]].index("Notes") + 1
    ws.cell(row=2, column=column, value=DEMO_NOTE)
    wb.save(workbook)


def _note_survived(workbook: Path) -> bool:
    from openpyxl import load_workbook

    ws = load_workbook(workbook).worksheets[2]
    column = [c.value for c in ws[1]].index("Notes") + 1
    return bool(ws.cell(row=2, column=column).value == DEMO_NOTE)


def cmd_demo(args: argparse.Namespace, settings: Settings, console: Console) -> int:
    fixtures = args.fixtures or settings.fixtures
    out: Path = args.out
    snap = out / "snapshot"
    console.rule("1. fetch (fixtures, GET-only allowlisted transport)")
    fetch_args = argparse.Namespace(fixtures=fixtures, out=snap, course_id=[], record_fixtures=None)
    if cmd_fetch(fetch_args, settings, console):
        return EXIT_ERROR
    (out / pipeline.WORKBOOK).unlink(missing_ok=True)
    (out / pipeline.TRACKING_CSV).unlink(missing_ok=True)
    term = "T1"
    ev = pipeline.evaluate(args.rules, snap, term, None)
    console.rule("2. grade (rules from YAML)")
    workbook = pipeline.write_grades(ev, out)
    render_summary(console, ev.results, ev.rules)
    console.rule("3. radar")
    entries = pipeline.radar_for(ev, None)
    pipeline.write_radar(ev, entries, out / pipeline.RADAR_MD)
    render_radar(console, entries, ev.results, ev.rules)
    total, added, _ = pipeline.write_tracking(ev, term, out / pipeline.TRACKING_CSV)
    console.print(f"Tracking CSV: {total} rows ({added} added)")
    console.rule("4. regenerate with a manual edit in place")
    _add_manual_note(workbook)
    pipeline.write_grades(ev, out)
    kept = _note_survived(workbook)
    console.print(f"Manual column preserved after regeneration: {'yes' if kept else 'NO'}")
    console.print(f"Outputs in {out}")
    return 0 if kept else EXIT_ERROR


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    console = Console(stderr=False)
    settings = Settings.from_env()
    handlers = {
        "auth": cmd_auth,
        "fetch": cmd_fetch,
        "grade": cmd_grade,
        "radar": cmd_radar,
        "track": cmd_track,
        "demo": cmd_demo,
    }
    try:
        return handlers[args.command](args, settings, console)
    except UnreadableWorkbook as exc:
        print(f"error: {exc}. Nothing was written.", file=sys.stderr)
        return EXIT_UNREADABLE_XLSX
    except (
        RequestRejected,
        TransportError,
        auth.ScopeMismatch,
        auth.NotLoggedIn,
        WorktreeError,
        TokenStoreError,
        FileNotFoundError,
        KeyError,
        ValueError,
    ) as exc:
        print(f"error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
