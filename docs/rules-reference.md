# Rules reference

All keys are validated by pydantic with `extra="forbid"`: a typo is an error, not a silent default.

| Key | Values | Meaning |
|---|---|---|
| `version` | `1` | Schema version |
| `timezone` | IANA name | Term windows and digest times |
| `terms.<id>.from`, `grades_deadline` | dates | Coursework is in a term if its due date (or creation time) falls inside |
| `grading.include_drafts` | bool | A draft grade counts when there is no assigned grade |
| `grading.cap` | number > 0 | Upper bound on the 0-10 scale; extra credit is capped |
| `grading.missing_overdue` | `exclude`, `zero` | Overdue and not handed in: ignored or counted as 0 |
| `grading.late_penalty` | points >= 0 | Subtracted from a late hand-in after the cap, floored at 0 |
| `grading.default_mode` | `simple`, `weighted` | Mean of all grades, or per-category means with weights |
| `grading.categories.<name>.match` | `title_contains`, `topic_contains`, or `default: true` | First match wins; accent and case insensitive substrings. The last category must be the default |
| `grading.categories.<name>.weight` | 0 to 1 | Weights must add up to 1. Empty categories are dropped and the rest renormalised, and `method` says so |
| `grading.courses.<course name>.mode` | `simple`, `weighted` | Per-course override |
| `grading.bands` | list | First has `below`, the rest `min`, strictly increasing; a mean equal to a `min` is in the upper band |
| `grading.flag_for_confirmation` | band labels | Rows get `CONFIRM` |
| `due.no_due_date_policy` | `class_threshold`, `never` | An undated task is due once the threshold share of the class handed in or was graded |
| `radar.*` | thresholds | `min_overdue_missing`, `mean_below` (strict), `drop_vs_previous`, `days_without_activity` (inclusive), `names_in_digest` |
| `export.manual_columns` | names | Columns people fill in; preserved on regeneration |

Substring matching caveat: `test` also matches `latest` or `contest`; prefer specific words such as `unit test`.

States: `TURNED_IN` and `RETURNED` count as handed in; `RECLAIMED_BY_STUDENT`, `NEW` and `CREATED` do not. Only PUBLISHED coursework is read.
