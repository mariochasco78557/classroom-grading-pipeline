# 0002: Token storage

Status: accepted

## Decision
OS keyring by default. Headless fallback: an age-encrypted file whose identity comes from a systemd credential. The file is 0600 and refused inside a git worktree.

## Rejected alternatives
- Plain JSON token file (the default of Google quickstarts): readable by any process of the user.
- Environment variable: leaks to child processes and logs.
