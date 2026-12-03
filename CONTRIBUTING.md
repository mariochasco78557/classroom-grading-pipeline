# Contributing

Thanks for helping. The project is deliberately small and read-only.

## Setup

```bash
uv sync --locked --all-extras
make check        # ruff, mypy --strict, pytest with coverage, demo and golden diff
```

## Ground rules

- Synthetic data only. Never add real names, ids, tokens, spreadsheets or local paths.
- No write access to Classroom: no new scope, no new path shape, no non-GET method. A change there needs an ADR in `docs/adr/`.
- Output changes on purpose: run `make golden`, review the diff and explain it in the PR.
- Every rule or edge case gets a case in `tests/cases/*.yaml` or a test.
- Dependencies are pinned; run `make lock` and commit `uv.lock` and `requirements.lock.txt` together.

## Style

ruff (lint and format) and `mypy --strict` on `src/`. Plain English comments, no clever one-liners.
