# Retention cohort lab

**Did customers start coming back less, or did we just acquire different customers?** This project
answers that with event-level SQL. It separates a change in acquisition mix from a change in
within-channel retention, keeps immature cohorts out of the comparison, and checks every number
against known answers. All data is synthetic and comes from a deterministic generator.

**Try it in your browser:** [move the channel mix and retention sliders](https://hafizzain502.github.io/analytics-playground/retention/) (synthetic data, no install).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/mix-vs-retention-dark.svg">
  <img alt="Bar chart. January cohort observed return 44.0% (440 of 1,000). February cohort observed 26.0% (260 of 1,000). February reweighted to January's channel mix 44.0%. Channel rates are organic 50% and paid 20% in both months." src="assets/mix-vs-retention-light.svg" width="720">
</picture>

| Cohort (2026 signups) | Organic users, return | Paid users, return | Observed return | At January's mix |
|---|---|---|---|---|
| A: January | 800, 50.0% | 200, 20.0% | **440 / 1,000 = 44.0%** | 44.0% |
| B: February | 200, 50.0% | 800, 20.0% | **260 / 1,000 = 26.0%** | **44.0%** |

The headline fell 18.0 points. Neither channel changed: February had four times as many paid
signups, and paid users return less often. Reweighting February to January's mix
(0.8 × 50% + 0.2 × 20%) gives back 44.0%, so the share of the change due to mix is 100%. The
within-channel effect is 0.0 points, with a 95% interval of −6.4 to +6.4.

<details>
<summary><b>Make a prediction:</b> April return is 35% against March's 44%, and the mix did not move. How much of that is mix?</summary>

None of it. Both months are 800 organic and 200 paid. Organic fell from 50% to 40%, paid from 20% to
15%, and the standardized rate equals the observed 35.0%. The within-channel effect is −9.0 points
(95% interval −13.2 to −4.8). This is the second example: a genuine decline. It lines up with the app 2.4
release, but only a controlled test or staged rollback could show that 2.4 caused it.
</details>

The decision this supports is written up in [docs/decision-memo.md](docs/decision-memo.md).

## Three cases

| Case | Baseline → comparison | Observed | Standardized | Change | From mix |
|---|---|---|---|---|---|
| Channel mix | Jan 44.0% → Feb 26.0% | −18.0 pts | 44.0% | −18.0 pts | 100% |
| Product decline | Mar 44.0% → Apr 35.0% | −9.0 pts | 35.0% | −9.0 pts | 0% |
| Immature data | Apr 35.0% → Jun to date | unavailable | unavailable | unavailable | unavailable |

June shows 59 returns among 436 users so far. A dashboard that divides those two numbers reports
13.5% and a collapse. Most June users have not had 35 days since their first action, so the rate is
**unavailable**, not low. It is never treated as zero.

Small segments get intervals, not stories. In April, 24 organic users stayed on app 2.3 and 45.8% of
them returned (95% Wilson interval 27.9% to 64.9%). That cannot be told apart from the 39.8% of users on 2.4.

## Weekly return by cohort

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/cohort-heatmap-dark.svg">
  <img alt="Heatmap of the share of each 2026 signup cohort active in return weeks 1 to 4. January and March start near 35% in week 1. February starts at 18.6%. April starts at 26.0%. May has only week 1 (26.5%). Every June cell is open." src="assets/cohort-heatmap-light.svg" width="720">
</picture>

| Cohort | Users | Week 1 | Week 2 | Week 3 | Week 4 |
|---|---|---|---|---|---|
| Jan | 1,000 | 34.7% | 23.5% | 18.9% | 16.0% |
| Feb | 1,000 | 18.6% | 14.4% | 10.9% | 11.6% |
| Mar | 1,000 | 34.8% | 23.5% | 20.4% | 18.9% |
| Apr | 1,000 | 26.0% | 20.5% | 16.9% | 16.8% |
| May | 1,000 | 26.5% | open | open | open |
| Jun (to 21 Jun) | 436 | open | open | open | open |

February's low row is the mix effect from above. April's low row is the within-channel decline.
Source: [data/sample/results/weekly_heatmap.csv](data/sample/results/weekly_heatmap.csv).

## Definitions

| Term | Rule |
|---|---|
| Observation period | Signups from 1 January 2026; snapshot cutoff `2026-06-22T00:00:00Z`. All timestamps are UTC. |
| Cohort | Calendar month of signup, in UTC. |
| Eligible | External user whose first `core_action` falls within 7 days of signup. |
| First meaningful action | That first `core_action`. |
| Repeat event | Any `core_action` 7 to 34 days after the first one (`[+7d, +35d)`). Opening the app does not count. |
| Mature | Every possible member's window has closed: end of signup month + 42 days ≤ cutoff. |
| Standardized rate | The comparison cohort's channel rates applied to the baseline cohort's channel mix. |

The full rules, including the intervals and the order of status checks, are in
[docs/rules.md](docs/rules.md). The columns are described in
[docs/data-dictionary.md](docs/data-dictionary.md).

## How it runs

```mermaid
flowchart LR
  G[generate.py<br/>seeded generator] --> U[users.csv]
  G --> E[events.csv<br/>with duplicates]
  U --> S[(SQLite)]
  E --> S
  S --> C1[01 dedupe events]
  C1 --> C2[02 eligible members<br/>first action]
  C2 --> C3[03 return flag]
  C3 --> C4[04 maturity]
  C4 --> C5[05 cohort x channel<br/>06 weekly heatmap<br/>08 version segments]
  C5 --> C7[07 standardized<br/>comparison]
  C7 --> R[results/ + playground fixture]
  R --> T[pytest: known answers]
```

The SQL is plain SQLite (tested on 3.53 through Python's `sqlite3`). It uses `unixepoch()` and window
functions, so it needs SQLite 3.38 or later.

<details>
<summary><b>Reveal the SQL:</b> the standardization step</summary>

From [sql/07_standardized_comparison.sql](sql/07_standardized_comparison.sql):

```sql
base AS (
    SELECT p.pair_id, s.channel,
           1.0 * s.users / SUM(s.users) OVER (PARTITION BY p.pair_id) AS weight
    FROM comparison_pairs AS p
    JOIN seg AS s ON s.cohort_month = p.baseline_cohort
),
joined AS (
    SELECT b.pair_id, b.channel, b.weight, c.return_rate AS comparison_rate
    FROM base AS b
    JOIN comparison_pairs AS p USING (pair_id)
    LEFT JOIN seg AS c ON c.cohort_month = p.comparison_cohort AND c.channel = b.channel
),
std AS (
    SELECT pair_id,
           CASE WHEN COUNT(comparison_rate) = COUNT(*)
                THEN SUM(weight * comparison_rate) END AS standardized_rate
    FROM joined GROUP BY pair_id
)
```

`COUNT(comparison_rate) = COUNT(*)` makes the result NULL when the comparison cohort is immature
or a baseline channel is missing, instead of quietly averaging what is left.
</details>

## Run it

Python 3.11 or later. Tested with Python 3.14.6, SQLite 3.53, pytest 9.0.3 and matplotlib 3.11.0.

```bash
python -m venv .venv && source .venv/bin/activate
python -m pip install -r requirements.txt
python -m retention_lab            # regenerate data, run the SQL, print the three cases
python -m pytest -q                # 42 tests
python -m retention_lab --charts   # rebuild the charts in assets/
```

Expected output of `python -m retention_lab`:

```text
channel_mix      2026-01 44.0% -> 2026-02 26.0% | standardized 44.0% | change -18.0 pts | mix share 100% | available
product_decline  2026-03 44.0% -> 2026-04 35.0% | standardized 35.0% | change -9.0 pts | mix share 0% | available
immature_data    2026-04 35.0% -> 2026-06 unavailable | standardized unavailable | change unavailable | mix share n/a | unavailable
```

## What the tests check

- **Known answers, written out by hand:** 800/400 and 200/40 in January, 200/100 and 800/160 in
  February, 440 → 260, a standardized 44%, a 100% mix share, and the April decline at 35% with a 0% mix
  share. See [tests/test_demo_expectations.py](tests/test_demo_expectations.py).
- **Each rule on hand-written rows:** duplicate deliveries count once, day 7 counts and day 35 does
  not, a signup at 23:59:59 UTC on 31 January belongs to January, `session_start` is not a return,
  internal accounts are excluded, and a cohort becomes available exactly when its windows close. See
  [tests/test_rules_on_tiny_fixture.py](tests/test_rules_on_tiny_fixture.py).
- **Two implementations agree:** the SQL and an independent pure-Python version
  ([retention_lab/reference.py](retention_lab/reference.py)) give the same counts for every cohort and
  heatmap cell.
- **Reproducibility:** the generator rebuilds the checked-in CSVs byte for byte, and the playground
  fixture matches a fresh export and its manifest hashes.
- **Formulas:** the Wilson interval matches a textbook value, the decomposition adds up when mix and
  rates both move, and a missing channel gives "partial" rather than a zero rate.

The naive version is also measured. Counting any event in the window as a return would put January
at 59.3% (593 of 1,000) instead of 44.0%.

## Interactive companion

[data/playground/retention.json](data/playground/retention.json) holds the exact inputs and expected
outputs for the three cases. It also holds parity cases for the slider model in
[docs/rules.md](docs/rules.md#5-slider-model-playground-controls), where paid share and each channel's
rate move independently. The [browser companion](https://hafizzain502.github.io/analytics-playground/retention/) ([source](https://github.com/HafizZain502/analytics-playground)) reads
this file and its parity tests check every case.

## What I would check before using this at work

- **The event that defines "meaningful".** Agree it with product before running anything. A
  definition that is easy to trigger by accident inflates both activation and return.
- **Tracking changes around releases.** Compare event volumes per session before and after each app
  version. A dropped or renamed event looks exactly like a retention decline.
- **Duplicate and late events.** Confirm that `event_id` really identifies one event in the source
  system, and measure how late events arrive. Then set the cutoff margin from that measurement, not
  from an assumption.
- **Channel attribution.** Check how a user's channel is assigned (first touch, last touch, or
  self-reported) and whether that logic changed during the period. Mix analysis is only as good as
  the channel field.
- **Strata that are too coarse.** If "paid" hides campaigns with very different users, standardize on
  a finer split, and watch for strata that are empty in one cohort.
- **Time zones and calendar.** Cohort months here are UTC. If the business reports in local time,
  decide which one governs before comparing to finance or marketing numbers.
- **Cause.** Standardization explains the headline arithmetic. Whether a product change caused a
  within-channel decline needs an experiment, a staged rollout or at least a holdout.

## Repository layout

```text
retention_lab/   generator, SQLite runner, formulas, independent reference, results, charts
sql/             00_schema … 08_version_segments (SQLite)
tests/           pytest suite
data/sample/     users.csv, events.csv and results/ (generated, deterministic)
data/playground/ retention.json fixture and manifest.json
docs/            decision memo, rules, data dictionary
assets/          charts (light/dark SVG, PNG fallback) and social preview
```

## About this project

This is an independently built teaching example by [Zain Waheed](https://zainwaheed.com/) using
fictional data. It contains no real customers, companies or employer data. No licence file is
included yet; reuse terms are for the owner to set.
