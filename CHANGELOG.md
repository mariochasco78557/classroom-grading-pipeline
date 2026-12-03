# Changelog

All notable changes follow [Keep a Changelog](https://keepachangelog.com/) and [SemVer](https://semver.org/).

## [0.1.0] - 2026-12-03

### Added
- Read-only Classroom client: four `.readonly` scopes with exact-match verification, revoke helper.
- GET-only allowlisted transport (five path shapes, query and course allowlists, retries on 429 and 5xx).
- Token storage in the OS keyring or an age-encrypted file; worktree path guard.
- Synthetic fixtures (three courses) from a seeded generator, and a replayable fixture transport.
- Rules engine driven by YAML validated with pydantic: weights, bands, drafts, late penalty, due policy.
- Radar of students falling behind, tracking CSV, xlsx and csv exports that preserve manual columns and sheets.
- `cgp` CLI with `demo`, golden outputs, CI, CodeQL, Dependabot with cooldown and gitleaks.
