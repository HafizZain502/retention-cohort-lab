# Metric rules and formulas

This file is the specification. The SQL in [`sql/`](../sql/), the Python in
[`retention_lab/metrics.py`](../retention_lab/metrics.py) and any JavaScript port should all follow it.
A port is correct when it reproduces every `expected` block and every entry in `parity_cases` in
[`data/playground/retention.json`](../data/playground/retention.json) to within `1e-9`.

## 1. Data and time

| Item | Rule |
|---|---|
| Timestamps | ISO-8601 UTC strings that end in `Z`, for example `2026-01-31T23:59:59Z`. No local time is used anywhere. |
| Data cutoff | `2026-06-22T00:00:00Z`. The snapshot holds nothing stamped or received at or after this instant. |
| Day | Exactly 86,400 seconds. UTC has no daylight saving, so "7 days" is always 604,800 seconds. |
| Intervals | Half-open: `[start, end)`. An event exactly at `end` is outside. |
| Duplicates | Rows that share an `event_id` are one event. Keep the copy with the earliest `received_at_utc` (ties: first row in file order). |

## 2. Population and outcome

| Term | Definition |
|---|---|
| Cohort | Calendar month of `signup_at_utc`, in UTC (`strftime('%Y-%m', signup_at_utc)`). A signup at `2026-01-31T23:59:59Z` is January. |
| Eligible user | `is_internal = 0` **and** at least one `core_action` in `[signup, signup + 7 days)`. |
| First meaningful action | The earliest `core_action` in that activation window. Call its time `fa`. |
| Repeat event (returned) | Any `core_action` in `[fa + 7 days, fa + 35 days)`, that is days 7 to 34 after the first action. `session_start` and other events do not count. |
| Return week k (heatmap) | Any `core_action` in `[fa + 7k days, fa + 7(k+1) days)`, for k = 1..4. |
| Return rate | `returned / eligible users` for a cohort, or for a cohort and channel. |

## 3. Maturity: when a rate is unavailable

Let `month_end` be the first instant of the month after the cohort month.

- **Membership is final** when `month_end + 7 days <= cutoff`. Before that, some signups can still
  activate, so the cohort size can still grow.
- **The cohort is mature** when `month_end + 7 days + 35 days <= cutoff`. Only then has every possible
  member's return window closed.
- **A heatmap cell (cohort, week k) is available** when `month_end + 7 days + 7(k+1) days <= cutoff`.

If a cohort is not mature, its return rate is `null` and is shown as "unavailable" (the heatmap says
"open"). It is never shown as 0 and never fed into a comparison. `returned_so_far` may be shown as a
count, labelled as not comparable.

At the cutoff `2026-06-22T00:00:00Z`: January to April are mature; May has final membership but is
immature (only return week 1 is available); June has neither.

## 4. Comparing a baseline cohort A with a comparison cohort B

Channels are `organic` and `paid`, in that order. For each channel c:

- `nA_c`, `kA_c`: users and returners in A; `nB_c`, `kB_c`: the same for B.
- `nA = Σ nA_c`, `nB = Σ nB_c`.
- Baseline mix (weights): `w_c = nA_c / nA`. Comparison mix: `nB_c / nB`.
- Channel rates: `pA_c = kA_c / nA_c`, `pB_c = kB_c / nB_c`.

| Output | Formula |
|---|---|
| Observed baseline rate | `rA = Σ kA_c / nA` |
| Observed comparison rate | `rB = Σ kB_c / nB` |
| Standardized comparison rate | `sB = Σ w_c · pB_c` (B's channel rates at A's channel mix) |
| Absolute change | `Δ = rB − rA` |
| Mix effect | `mix = rB − sB` |
| Rate effect (within-channel) | `rate = sB − rA` |
| Share of change from mix | `mix / Δ`, reported only when `|Δ| >= 0.005`; otherwise `null` |

`mix + rate = Δ` exactly. The split uses A as the reference. If both mix and rates change, using B
as the reference gives a different split; this project always uses the earlier cohort as baseline.
The share can fall outside 0 to 1 when the two effects have opposite signs; it is reported as computed.

### Status

Evaluate in this order:

1. If A is immature: `status = "unavailable"`, `reason = "baseline cohort is immature"`. All outputs
   from `rA` down are `null`.
2. If `nB = 0`: `status = "unavailable"`, `reason = "comparison cohort has no eligible users"`.
3. If B is immature: `status = "unavailable"`, `reason = "comparison cohort is immature"`. `rA` is
   reported; everything that needs B is `null`.
4. If a channel with `w_c > 0` has `nB_c = 0`: `status = "partial"`,
   `reason = "baseline channel missing from comparison: <channels>"`. `rB`, `Δ` and its interval are
   reported; `sB`, its interval, `mix`, `rate` and the share are `null`. A missing stratum is never
   treated as a zero rate.
5. Otherwise `status = "available"`.

### Uncertainty (95%)

`z = 1.959963984540054`. Cohorts are treated as independent samples and baseline weights as fixed.

| Interval | Formula |
|---|---|
| Segment rate (Wilson) | `p = k/n`; `d = 1 + z²/n`; `centre = (p + z²/(2n)) / d`; `half = z·sqrt(p(1−p)/n + z²/(4n²)) / d`; interval `[centre − half, centre + half]`. `null` when n = 0 or k is unknown. |
| Standardized rate | `se_s² = Σ w_c² · pB_c(1 − pB_c) / nB_c`; `sB ± z·se_s` |
| Absolute change | `Δ ± z·sqrt(rA(1−rA)/nA + rB(1−rB)/nB)` |
| Rate effect | `rate ± z·sqrt(se_s² + rA(1−rA)/nA)` |

A segment with fewer than 50 users is flagged `small_segment: true`. Its interval is shown, and the
segment is not used to explain the headline change on its own.

## 5. Slider model (playground controls)

The playground keeps cohort A fixed (800 organic with 400 returners, 200 paid with 40) and lets the
visitor set B with three integer controls: `paid_share_pct`, `organic_rate_pct` and `paid_rate_pct`
(each 0 to 100, step 1), with `total_users = 1000`. Convert them to counts with integer arithmetic only,
so JavaScript and Python agree:

```
paid_users       = floor(total_users * paid_share_pct / 100)
organic_users    = total_users - paid_users
organic_returned = floor((organic_users * organic_rate_pct + 50) / 100)
paid_returned    = floor((paid_users * paid_rate_pct + 50) / 100)
```

Then apply section 4 to those counts. In JavaScript, use `Math.floor` on the integer products shown;
every intermediate value is an exact integer below 2^53.

## 6. Display

- Rates: percent with one decimal (`44.0%`). Changes and effects: percentage points with one decimal
  and a sign (`−18.0 pts`). Mix share: whole percent.
- `null` renders as "unavailable", never as `0`, `0%` or a blank that could read as zero.
- Fixture floats are rounded to 12 decimal places, and negative zero is written as `0.0`.

## 7. What this does not establish

Standardization removes the effect of channel mix on the headline rate. It does not show why a
within-channel rate changed. A within-channel decline that lines up with a release is a reason to run a
controlled test or a staged rollback, not proof that the release caused it.
