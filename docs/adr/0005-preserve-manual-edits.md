# 0005: Preserve manual edits

Status: accepted

## Decision
Regeneration updates the previous workbook in place: generated sheets are rebuilt, manual columns are re-attached by student id, other sheets stay untouched, and manual cells of vanished students move to `Manual_orphans`. If the old workbook cannot be read, nothing is written and the exit code is 3.

## Rejected alternatives
- Overwrite: destroys the teacher's notes.
- Match by display name: names change and collide; ids do not.
