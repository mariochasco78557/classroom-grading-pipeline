# Threat model

| Threat | Impact | Mitigation | Residual risk |
|---|---|---|---|
| Token theft from disk | Read access to course data | Keyring or age; 0600; refuse files readable by others | Malware running as the user can use the unlocked keyring |
| Scope creep (incremental authorization) | Wider access than intended | `include_granted_scopes=false`; granted must equal requested; extra scopes revoke the token | Google account policy outside this code |
| Accidental write | Changed grades | GET-only transport, five path shapes, static test, readonly scopes | None in code; a fork could add writes |
| `courseWork/-` style wildcards | Reads outside the allowlist | Ids must start with an alphanumeric character | None known |
| PII in fixtures or repo | Student data leak | Seeded generator, `synthetic` flag, gitleaks, recorder and snapshots refuse worktrees | Human error when copying recordings |
| Manual-edit loss | Teacher notes destroyed | In-place update, harvest by student id, orphans sheet, exit 3 on unreadable | Edits made while a run is writing |
| Supply chain | Malicious dependency | Hashed lock, `pip-audit`, cooldown, pinned actions | Zero-days before an advisory exists |
| Names leak through the digest | Disclosure when shared | Initials by default; `none` available | Initials can still identify in a small class |

Out of scope: phishing of the Google account (use passkeys), compromised host.

Incident steps: revoke (`cgp auth revoke`), remove the app in the Google permissions page, delete snapshots, rotate the OAuth client secret, rebuild from a clean machine.
