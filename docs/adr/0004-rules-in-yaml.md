# 0004: Rules in YAML

Status: accepted

## Decision
Rules are YAML validated by pydantic (`extra="forbid"`), versioned, and echoed with a short hash into each workbook's Legend sheet.

## Rejected alternatives
- Rules in code: teachers cannot audit them.
- Free-form dicts without validation: typos become silent defaults.
