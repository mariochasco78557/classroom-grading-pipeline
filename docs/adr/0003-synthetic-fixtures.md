# 0003: Synthetic fixtures

Status: accepted

## Decision
Fixtures come from a seeded generator and the CI regenerates them byte for byte. The recorder writes only outside a worktree with private permissions.

## Rejected alternatives
- Recording real responses into the repo: a direct path for personal data to leak.
