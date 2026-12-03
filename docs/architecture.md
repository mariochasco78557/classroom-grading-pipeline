# Architecture

```mermaid
flowchart TD
  subgraph Access
    A[auth.py<br/>InstalledAppFlow, 4 scopes] --> V{granted == requested?}
    V -- no --> X[refuse to store, revoke]
    V -- yes --> K[(token_store.py<br/>keyring or age)]
  end
  K --> S[AuthorizedSession]
  S --> T[transport.py<br/>AllowlistedTransport]
  F[(examples/fixtures)] --> FT[fixtures.py<br/>FixtureTransport]
  T --> C[client.py ClassroomReader]
  FT --> C
  C --> SN[(snapshot.py<br/>JSON, 0600)]
  SN --> E[rules/engine.py<br/>rules.yaml via pydantic]
  E --> XL[export/xlsx.py]
  E --> CS[export/csv_out.py]
  E --> RD[radar.py]
  E --> TR[tracking.py]
  XL <--> M[export/manual.py<br/>manual columns and sheets]
```

## Modules

| Module | Responsibility |
|---|---|
| `transport.py` | `validate_request` (pure), `AllowlistedTransport` (HTTP, retries), shared pagination |
| `fixtures.py` | `FixtureTransport` with the same validation; `RecordingTransport` for private recordings |
| `client.py` | five resources, raw JSON; filters coursework to PUBLISHED |
| `snapshot.py`, `models.py` | storage and frozen dataclasses |
| `rules/schema.py`, `rules/engine.py` | YAML contract; normalise, due, categories, bands, flags |
| `radar.py`, `tracking.py` | at-risk reasons and digest; append-only CSV |
| `export/` | workbook per run, csv, manual-edit harvesting |
| `safety.py` | worktree guard, private atomic writes |

## Data flow rules

- The engine receives `now` as a parameter (default: the snapshot time), so results are reproducible.
- Regeneration reads the previous workbook first. If it cannot be read, nothing is written and the exit code is 3.
- Exit codes: 0 ok, 1 error, 2 usage, 3 unreadable workbook.
