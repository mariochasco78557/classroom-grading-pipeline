# AGENTS.md

Instructions for coding agents working in this repository.

## What this is
A deterministic, read-only pipeline: Classroom API (or fixtures) to snapshot, rules engine, xlsx/csv/radar. No LLM anywhere.

## Commands
- `uv sync --locked --all-extras` then `make check` (ruff, mypy --strict, pytest, demo, golden diff).
- `make golden` only when output changes on purpose; show the diff.
- `make fixtures` must produce zero diff; fixtures are generated, never hand-edited.

## Hard rules
- Read-only: never add a Classroom scope without `.readonly`, a non-GET method, or a new path shape without an ADR and a test in `tests/test_transport_allowlist.py`.
- Synthetic data only; no real names, ids, tokens, hostnames or absolute local paths in code, tests, fixtures or docs.
- Never read or print `.env`, token files or client secrets. Never print an age identity (its `str()` is the secret key).
- Private outputs (tokens, snapshots of real data) must go outside any git worktree: use `safety.write_private`.
- Do not commit, push or change CI permissions unless the owner asks.

## Layout
`src/classroom_grading/` (transport, fixtures, client, auth, token_store, rules/, radar, tracking, export/, cli), `tests/` (cases in `tests/cases/*.yaml`), `examples/` (fixtures, rules, expected), `docs/`.
