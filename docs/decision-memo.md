# Decision memo: is retention falling, or is the signup mix changing?

*Fictional company, synthetic data. The numbers come from `python -m retention_lab` and are listed in
[`data/sample/results/`](../data/sample/results/). Definitions are in [rules.md](rules.md).*

## The question

The weekly dashboard reports that the share of new users who come back fell from 44% (January
signups) to 26% (February signups), then sat at 35% for April signups, and shows 14% for June. Product
wants to know whether to pause the roadmap and work on retention. Marketing wants to know whether the
February paid campaign brought in the wrong users.

Return here means a repeat of the product's core action 7 to 34 days after the user's first one. Only
external users who reached that first action within 7 days of signup are counted.

## What the data says

**1. January to February: the drop is channel mix, not product.**

| | January | February | February at January's mix |
|---|---|---|---|
| Organic users (return rate) | 800 (50.0%) | 200 (50.0%) | weight 80% |
| Paid users (return rate) | 200 (20.0%) | 800 (20.0%) | weight 20% |
| Overall return | 440 / 1,000 = 44.0% | 260 / 1,000 = 26.0% | 44.0% |

The 18-point fall is entirely mix: mix effect −18.0 points, within-channel effect 0.0 points
(95% interval −6.4 to +6.4). Paid users have returned at 20% in every mature month. February simply had
four times as many of them.

**2. March to April: a real decline inside both channels.**

The mix was 80% organic in both months, so standardizing changes nothing (35.0% observed and
standardized). Organic return fell from 50% to 40%, paid from 20% to 15%. The within-channel effect is
−9.0 points (95% interval −13.2 to −4.8). April is the month app version 2.4 shipped.

A tempting side argument is that the 24 organic April users still on version 2.3 returned at 45.8%,
so "2.4 is the problem". That segment's 95% interval is 27.9% to 64.9%. It cannot tell 40% from 46%, and
those users chose not to update, so they differ in other ways too.

**3. June: not measurable yet.**

The June figure of 14% is 59 returns among 436 users whose 35-day windows have mostly not closed.
Some June signups can also still activate. The June return rate is unavailable, not low. May is
also immature: only its first return week (26.5%) is complete.

## Recommendation

1. **Do not judge the paid campaign on blended retention.** Judge it on paid-channel return (20%,
   unchanged) against what a paid user is worth. Report standardized return next to observed return
   on the dashboard.
2. **Treat the April decline as real and investigate 2.4.** The drop appears in both channels and is
   clear of zero. Check what changed in the core action flow in 2.4.
3. **Run a controlled test before claiming cause.** Timing alone does not show that 2.4 caused the
   decline: seasonality, a change in the paid audience or a tracking change could do the same. A staged
   rollback or a randomized holdout on the changed flow would answer it. This data cannot.
4. **Hide immature cohorts from the trend line.** Show them as "open" with a date when they will
   mature (May on 13 July 2026, June on 12 August 2026, from the rule in rules.md).

## What would change this

- Channel rates that differ between cohorts in a way the two channels do not capture (for example a
  new campaign inside "paid" with very different users). Then a finer channel split is needed before
  standardizing.
- Evidence that event tracking changed with 2.4 (a renamed event or a dropped client call). A
  tracking loss looks exactly like a retention decline.
- A different definition of "meaningful action" or a different window. The decomposition method stays
  the same, but the numbers will move.
