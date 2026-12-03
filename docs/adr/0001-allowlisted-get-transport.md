# 0001: Allowlisted GET-only transport

Status: accepted

## Decision
A small transport over `AuthorizedSession` accepts only GET and five exact path shapes (course, topics, courseWork, students, studentSubmissions), compared on the raw string. Query keys are allowlisted per shape, ids must start with an alphanumeric character, and live runs require a course-id allowlist. Validation happens before any socket is used.

## Rejected alternatives
- Trusting read-only scopes alone: a scope is not the barrier, the transport is.
- `google-api-python-client`: pulls discovery documents and makes every method reachable.
