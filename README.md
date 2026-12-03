<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/banner-light.svg">
  <img alt="classroom-grading-pipeline: read-only Classroom, grading rules in YAML, a falling-behind radar" src="docs/assets/banner-light.svg" width="100%">
</picture>

**Read-only Google Classroom to configurable grading rules, a falling-behind radar and spreadsheets. No model involved.**

[![CI][ci-badge]][ci-url]
[![CodeQL][codeql-badge]][codeql-url]
[![Python][py-badge]][py-url]
[![License: MIT][license-badge]](LICENSE)
[![Scopes][scopes-badge]](docs/oauth-setup.md)

[Quickstart](#quickstart) · [How it works](#how-it-works) · [Rules](#rules-in-yaml) · [Security](#security-controls) · [Docs](docs/architecture.md) · [FAQ](#faq)

</div>

<p align="center">
  <img src="docs/assets/cli-demo.svg" alt="Output of cgp demo: a grading summary per course and the radar of students to look at, all synthetic" width="92%">
</p>

## Why

Teachers already grade inside Classroom. At the end of a term they still rebuild the picture by hand: who is below the cut, who has not handed in, which draft grades were never returned. This repository is the pattern I used for the quarterly evaluation in a public secondary school in Navarra, Spain, rebuilt from scratch with fictional data.

- **Minimal access**: four `.readonly` scopes, checked for an exact match after consent.
- **A transport that cannot write**: GET only, five exact path shapes, an allowlist of query keys and course ids.
- **Rules a teacher can audit**: weights, cuts, drafts and late penalties live in YAML and are echoed into every workbook.
- **Respect for manual work**: regenerating the spreadsheet keeps the notes people typed into it.

> [!NOTE]
> Everything runs locally. The demo needs no keys and no network.

## Quickstart

```bash
git clone https://github.com/mariochasco78557/classroom-grading-pipeline.git && cd classroom-grading-pipeline
uv sync --locked --all-extras
uv run cgp demo        # or: make demo
```

The demo fetches the synthetic fixtures through the same allowlisted transport, grades three fictional courses, writes `out/demo/grades.xlsx`, `summary.csv`, `radar.md` and `tracking.csv`, then types a note into the workbook and regenerates it to show the note survives.

<details>
<summary>Other install options</summary>

```bash
pip install --require-hashes -r requirements.lock.txt   # hashed runtime dependencies
pip install -e .                                        # then: cgp demo
```
</details>

## Commands

| Command | What it does |
|---|---|
| `cgp auth login / status / revoke` | Consent with the exact scopes, show granted scopes (never the token), revoke and delete |
| `cgp fetch [--fixtures DIR] --out DIR` | Snapshot courses to private JSON files (0600) |
| `cgp grade --rules R --snapshot DIR --out out/` | Workbook and CSV. Keeps manual edits, and exits with 3 if the old workbook is unreadable |
| `cgp radar --rules R --snapshot DIR [--previous DIR]` | Markdown digest, initials by default |
| `cgp track --term T1 --rules R --snapshot DIR` | Append-only tracking CSV |
| `cgp demo` | All of the above on the fixtures |

## How it works

```mermaid
flowchart LR
  OA[OAuth: 4 read-only scopes<br/>exact-match check] --> TS[(Token: OS keyring<br/>or age file)]
  TS --> T[AllowlistedTransport<br/>GET only, 5 path shapes]
  T --> S[Snapshot JSON<br/>0600, private dir]
  S --> R[Rules engine<br/>rules.yaml]
  R --> X[xlsx + csv]
  R --> RD[Radar digest<br/>initials]
  RD -. optional .-> D[Owner notification]
```

1. **Transport**: every request is validated before any socket is opened. See [ADR 0001](docs/adr/0001-allowlisted-get-transport.md).
2. **Snapshot**: raw API-shaped JSON in a private directory; the recorder and snapshot writer refuse git worktrees.
3. **Rules engine**: normalise to 0-10, cap, drafts, due and overdue, categories, bands. Every row carries a `method` string.
4. **Outputs**: a workbook per run with Summary, Legend and one sheet per course; blue headers are manual columns.

## Rules in YAML

```yaml
grading:
  include_drafts: true          # draft grade counts when no assigned grade exists
  cap: 10                       # extra credit capped after normalising
  missing_overdue: exclude      # exclude | zero
  default_mode: simple          # simple | weighted
  categories:
    exam:  {match: {title_contains: [exam, unit test]}, weight: 0.9}
    other: {match: {default: true}, weight: 0.1}
  bands: [{label: Fail, below: 5.0}, {label: Pass, min: 5.0}, {label: Good, min: 6.5}]
  flag_for_confirmation: [Fail]   # proposed for a human, never final
```

A mean exactly on a cut belongs to the upper band. The mean is rounded half up to two decimals first. Full reference: [docs/rules-reference.md](docs/rules-reference.md).

## Security controls

| Control | Where |
|---|---|
| Four `.readonly` scopes; the granted scopes must equal the requested ones, otherwise the token is not stored | `auth.py`, `tests/test_auth_scopes.py` |
| GET-only allowlisted transport, spy session proves no socket use on rejection | `transport.py`, `tests/test_transport_allowlist.py` |
| Static test: no write verb to Classroom anywhere in `src/` | `tests/test_no_write_path.py` |
| Token in OS keyring or age file, 0600, never inside a git worktree | `token_store.py`, `safety.py` |
| Synthetic fixtures only; recorder refuses worktrees | `fixtures.py`, `scripts/make_fixtures.py` |
| Digest shows initials by default | `radar.py` |
| Hashed lockfile, `pip-audit`, Dependabot with cooldown, actions pinned by SHA, CodeQL, gitleaks | `.github/`, `.gitleaks.toml` |

Details and revocation steps: [SECURITY.md](SECURITY.md), [docs/threat-model.md](docs/threat-model.md).

## What is measured / what is not

- Tests cover the rules engine (table-driven cases, Hypothesis properties), the transport, scopes, token stores, the radar, tracking and manual-edit preservation. Fixture output is compared byte for byte with `examples/expected/`.
- Those golden files are a regression gate for the rules, not a claim about real classrooms.
- The live OAuth flow and the real Classroom API are covered by unit tests with fakes. They are not exercised against a real account in CI.

## Limitations

- It does not read or grade the content of submissions, with AI or otherwise. It computes from the grades the teacher enters in Classroom.
- Last activity uses the submission update time, which also moves when a grade is returned, so it is approximate.
- Undated tasks count as due by a class-threshold heuristic; check `due.no_due_date_policy`.
- Cells in manual sheets are preserved by value. Elaborate formatting of sheets this tool does not generate is kept by openpyxl but not guaranteed.
- Tested on macOS and Linux with Python 3.11 to 3.13 targets.

## FAQ

<details>
<summary><b>Does it send data anywhere?</b></summary>

Only to the Classroom API on live runs (read-only) and to Google's revoke endpoint when you run `cgp auth revoke`. No model, no telemetry.
</details>

<details>
<summary><b>Can it change grades in Classroom?</b></summary>

No. There is no write path and the scopes forbid it. Failing results are flagged `CONFIRM` for a person to decide.
</details>

## Ecosystem

```mermaid
flowchart LR
  CR[classroom-grading-pipeline<br/>read-only API, rules, radar] -- radar_latest.md<br/>initials only --> TG[telegram-agent-human-approval<br/>owner bot, proposal cards]
  TG -- optional: redact before LLM,<br/>restore after --> PII[llm-pii-pseudonymizer<br/>local, deterministic]
  PII -. same pattern .-> LLM[(LLM: claude -p / Anthropic SDK)]
  TG -- read-only tools --> LLM
```

## Contributing

Issues and PRs are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md) and run `make check` first.

## License

[MIT](LICENSE) © 2026 Mario Chasco

[ci-badge]: https://img.shields.io/github/actions/workflow/status/mariochasco78557/classroom-grading-pipeline/ci.yml?branch=main&style=flat-square&label=CI
[ci-url]: https://github.com/mariochasco78557/classroom-grading-pipeline/actions/workflows/ci.yml
[codeql-badge]: https://img.shields.io/github/actions/workflow/status/mariochasco78557/classroom-grading-pipeline/codeql.yml?branch=main&style=flat-square&label=CodeQL
[codeql-url]: https://github.com/mariochasco78557/classroom-grading-pipeline/actions/workflows/codeql.yml
[py-badge]: https://img.shields.io/badge/python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white
[py-url]: https://www.python.org/
[license-badge]: https://img.shields.io/badge/license-MIT-blue?style=flat-square
[scopes-badge]: https://img.shields.io/badge/OAuth%20scopes-4%20read--only-0f766e?style=flat-square
