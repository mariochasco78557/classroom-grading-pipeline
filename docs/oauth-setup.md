# OAuth setup

1. In Google Cloud Console create a project, enable the Google Classroom API and configure the consent screen. Use an internal screen if your organisation allows it; otherwise an external screen in testing mode with yourself as a test user.
2. Create an OAuth client of type **Desktop app** and download the JSON **outside this repository**. Point `CGP_CLIENT_SECRET` at it.
3. Choose where the token lives.
   - macOS and desktop Linux: `CGP_TOKEN_STORE=keyring` (install the `keyring` extra).
   - Headless host: `CGP_TOKEN_STORE=age`, `CGP_AGE_FILE=/path/outside/the/repo/token.age`, and provide the age identity as a systemd credential named `cgp-age-identity`:

```ini
[Service]
LoadCredentialEncrypted=cgp-age-identity:/etc/credstore.encrypted/cgp-age-identity
NoNewPrivileges=yes
ProtectSystem=strict
PrivateTmp=yes
```

4. `cgp auth login` opens the loopback consent flow (PKCE). Only these four scopes are requested:

| Scope | Why |
|---|---|
| `classroom.courses.readonly` | course metadata |
| `classroom.rosters.readonly` | student list |
| `classroom.coursework.students.readonly` | coursework and submissions |
| `classroom.topics.readonly` | topics |

`classroom.profile.emails` is deliberately not requested. After consent the tool compares granted and requested scopes; if the token carries anything else it is not stored and a revoke request is sent.

5. `CGP_COURSE_IDS=...` is mandatory for live fetches, then `cgp fetch` and `cgp grade`.

Revoke: `cgp auth revoke`, or https://myaccount.google.com/permissions. A weekly timer running `cgp fetch` and `cgp radar` is a typical deployment.
