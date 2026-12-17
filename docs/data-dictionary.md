# Data dictionary

All data is synthetic and fictional. It comes from
[`retention_lab/generate.py`](../retention_lab/generate.py) with seed `20260622`. The snapshot cutoff
is `2026-06-22T00:00:00Z`.

## `data/sample/users.csv` (one row per signup)

| Column | Type | Meaning |
|---|---|---|
| `user_id` | text | `u` + 5 digits, in signup order. Keep it as text. |
| `signup_at_utc` | ISO-8601 UTC text | Signup instant, for example `2026-01-31T23:59:59Z`. |
| `channel` | text | `organic` or `paid`: the acquisition channel at signup. |
| `app_version` | text | App version at signup (`2.2`, `2.3`, `2.4`). |
| `is_internal` | 0/1 | 1 = internal test account. These are always excluded. |

## `data/sample/events.csv` (one row per delivery)

| Column | Type | Meaning |
|---|---|---|
| `event_id` | text | Event identifier. **Not unique:** about 4% of events were delivered twice. |
| `user_id` | text | Joins to `users.csv`. |
| `event_name` | text | `core_action` (the meaningful action) or `session_start` (app opened). |
| `event_at_utc` | ISO-8601 UTC text | When the event happened on the device. |
| `received_at_utc` | ISO-8601 UTC text | When the pipeline received it; usually seconds later, sometimes hours later. |

## Derived tables (SQLite, built by `sql/01`–`08`)

| Table | Grain | Key columns |
|---|---|---|
| `clean_events` | event_id | `event_ts`, `received_ts` (Unix seconds), one row per event |
| `cohort_members` | eligible user | `cohort_month`, `channel`, `app_version`, `first_action_ts` |
| `user_returns` | eligible user | `returned` (0/1) |
| `cohort_status` | cohort month | `membership_final`, `mature` |
| `cohort_channel_retention` | cohort × channel (+ `all`) | `users`, `returned_so_far`, `returned`, `return_rate` (NULL if immature) |
| `weekly_heatmap` | cohort × return week 1–4 | `available`, `active_users`, `active_rate` |
| `version_segments` | cohort × channel × version | `users`, `returned`, `return_rate` |
| `standardized_comparison` | comparison pair | `baseline_rate`, `comparison_rate`, `standardized_rate`, `mix_effect`, `rate_effect` |

## Outputs

- [`data/sample/results/`](../data/sample/results/): CSV copies of the derived tables, plus
  `comparisons.json` with intervals.
- [`data/playground/retention.json`](../data/playground/retention.json): exact inputs and expected
  outputs for the three scenarios, plus parity cases for a JavaScript port.
  [`manifest.json`](../data/playground/manifest.json) records its SHA-256 and the hashes of the files it was
  built from.

## Planted cases

| Case | Where | Expected handling |
|---|---|---|
| Duplicate deliveries | about 4% of events | counted once (earliest `received_at_utc`) |
| No first action, or first action after day 7 | 50 signups per month | not eligible |
| Internal accounts | 3 per month | excluded |
| `session_start` inside the return window | about 25% of non-returners | not a return |
| `core_action` exactly at day 7 / day 35 | one returner and one non-returner per cohort and channel | day 7 counts, day 35 does not |
| Signup at `2026-01-31T23:59:59Z` and `2026-02-01T00:00:00Z` | one user each | January and February cohorts |
| Version 2.3 holdouts in April | 24 organic, 6 paid | small segments with wide intervals |
| Data cutoff | May and June cohorts | rates unavailable |
