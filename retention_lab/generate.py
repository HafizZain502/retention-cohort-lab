"""Deterministic generator for the synthetic signup and event data.

Run:  python -m retention_lab.generate

Writes data/sample/users.csv and data/sample/events.csv. The same seed always
produces byte-identical files. Every person, channel and number here is fictional.

What the generator plants on purpose:
- exact eligible-user and returner counts per cohort and channel (the demo numbers);
- duplicate event deliveries (same event_id, later received_at);
- users who never reach the first meaningful action, or reach it too late (ineligible);
- internal test accounts (excluded);
- session_start events inside the return window for non-returners (not a repeat action);
- events exactly on the window boundaries (day 7 counts, day 35 does not);
- signups one second either side of a UTC month boundary;
- a data cutoff that truncates the May and June cohorts (immature).
"""
from __future__ import annotations

import csv
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

SEED = 20260622
UTC = timezone.utc
# Data is a snapshot taken at this instant: nothing at or after it exists.
CUTOFF = datetime(2026, 6, 22, tzinfo=UTC)
ACTIVATION_DAYS = 7      # first meaningful action must happen within 7 days of signup
WINDOW_START_DAYS = 7    # repeat window opens 7 days after the first meaningful action
WINDOW_END_DAYS = 35     # ... and closes (exclusive) 35 days after it

ROOT = Path(__file__).resolve().parent.parent
SAMPLE_DIR = ROOT / "data" / "sample"

# Eligible users and planned returners per cohort and channel.
# Returners for May and June are what *would* return given time; the cutoff hides part of it.
PLAN = {
    "2026-01": {"organic": (800, 400), "paid": (200, 40)},    # cohort A
    "2026-02": {"organic": (200, 100), "paid": (800, 160)},   # cohort B: paid campaign, same channel rates
    "2026-03": {"organic": (800, 400), "paid": (200, 40)},    # campaign paused, mix back
    "2026-04": {"organic": (800, 320), "paid": (200, 30)},    # app 2.4 release month: rates fall within channel
    "2026-05": {"organic": (800, 320), "paid": (200, 30)},    # immature at cutoff
    "2026-06": {"organic": (400, 160), "paid": (100, 15)},    # immature, membership not final
}
VERSION = {"2026-01": "2.3", "2026-02": "2.3", "2026-03": "2.3",
           "2026-04": "2.4", "2026-05": "2.4", "2026-06": "2.4"}
OLD_VERSION = {"2.3": "2.2", "2.4": "2.3"}
# Users still on the previous app version. April's holdouts form a deliberately small segment.
HOLDOUTS = {"2026-04": {"organic": 24, "paid": 6}}
DEFAULT_HOLDOUT_SHARE = 0.03
INELIGIBLE_PER_COHORT = 50
INTERNAL_PER_COHORT = 3
DUPLICATE_SHARE = 0.04
WEEK_PROB = (0.75, 0.55, 0.45, 0.40)   # chance a returner is active in return weeks 1..4


def iso(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def month_bounds(month: str) -> tuple[datetime, datetime]:
    y, m = map(int, month.split("-"))
    start = datetime(y, m, 1, tzinfo=UTC)
    end = datetime(y + (m == 12), m % 12 + 1, 1, tzinfo=UTC)
    return start, min(end, CUTOFF)


def rand_between(rng: random.Random, start: datetime, end: datetime) -> datetime:
    span = int((end - start).total_seconds())
    return start + timedelta(seconds=rng.randrange(span))


def generate(seed: int = SEED):
    rng = random.Random(seed)
    users = []    # dicts without user_id; ids assigned after sorting
    events = []   # (user_key, event_name, event_at)

    for month, channels in PLAN.items():
        start, end = month_bounds(month)
        version = VERSION[month]
        for channel, (n_users, n_returners) in channels.items():
            n_hold = HOLDOUTS.get(month, {}).get(channel, round(n_users * DEFAULT_HOLDOUT_SHARE))
            order = list(range(n_users))
            rng.shuffle(order)
            returners = set(order[:n_returners])
            holdouts = set(rng.sample(range(n_users), n_hold))
            for i in range(n_users):
                signup = rand_between(rng, start, end)
                if month == "2026-01" and channel == "organic" and i == 0:
                    signup = datetime(2026, 1, 31, 23, 59, 59, tzinfo=UTC)   # still January in UTC
                if month == "2026-02" and channel == "organic" and i == 0:
                    signup = datetime(2026, 2, 1, 0, 0, 0, tzinfo=UTC)       # first second of February
                key = len(users)
                users.append({"key": key, "signup": signup, "channel": channel,
                              "app_version": OLD_VERSION[version] if i in holdouts else version,
                              "is_internal": 0})
                # first meaningful action, skewed early in the 7-day activation window
                fa = signup + timedelta(seconds=int((rng.random() ** 2) * (ACTIVATION_DAYS * 86400 - 1)))
                events.append((key, "core_action", fa))
                if rng.random() < 0.5:   # more use in week 0 (does not count as a return)
                    events.append((key, "core_action", fa + timedelta(seconds=rng.randrange(1, 7 * 86400))))
                if i in returners:
                    weeks = [k for k, p in enumerate(WEEK_PROB, start=1) if rng.random() < p]
                    if not weeks:
                        weeks = [1]
                    for k in weeks:
                        offset = 7 * k * 86400 + rng.randrange(7 * 86400)
                        events.append((key, "core_action", fa + timedelta(seconds=offset)))
                    if i == order[0]:   # boundary: exactly day 7 counts
                        events.append((key, "core_action", fa + timedelta(days=WINDOW_START_DAYS)))
                else:
                    if rng.random() < 0.25:   # opened the app but did not repeat the action
                        offset = 7 * 86400 + rng.randrange(28 * 86400)
                        events.append((key, "session_start", fa + timedelta(seconds=offset)))
                    if rng.random() < 0.3:    # came back after the window closed
                        offset = WINDOW_END_DAYS * 86400 + rng.randrange(1, 20 * 86400)
                        events.append((key, "core_action", fa + timedelta(seconds=offset)))
                    if i == order[-1]:        # boundary: exactly day 35 does not count
                        events.append((key, "core_action", fa + timedelta(days=WINDOW_END_DAYS)))

        # Ineligible: no first meaningful action, or one that arrives after day 7.
        for j in range(INELIGIBLE_PER_COHORT):
            signup = rand_between(rng, start, end)
            key = len(users)
            users.append({"key": key, "signup": signup, "channel": rng.choice(["organic", "paid"]),
                          "app_version": version, "is_internal": 0})
            events.append((key, "session_start", signup + timedelta(seconds=rng.randrange(1, 3600))))
            if j % 2 == 0:
                late = signup + timedelta(days=ACTIVATION_DAYS, seconds=rng.randrange(0, 3 * 86400))
                events.append((key, "core_action", late))
                events.append((key, "core_action", late + timedelta(days=10)))
        # Internal test accounts: very active, always excluded.
        for _ in range(INTERNAL_PER_COHORT):
            signup = rand_between(rng, start, end)
            key = len(users)
            users.append({"key": key, "signup": signup, "channel": "organic",
                          "app_version": version, "is_internal": 1})
            for d in (0, 8, 15, 22):
                events.append((key, "core_action", signup + timedelta(days=d, seconds=60)))

    # Stable ids in signup order.
    users.sort(key=lambda u: (u["signup"], u["key"]))
    uid = {u["key"]: f"u{n:05d}" for n, u in enumerate(users, start=1)}

    rows = []
    for key, name, at in events:
        received = at + timedelta(seconds=rng.randrange(0, 121))
        if rng.random() < 0.01:   # late-arriving delivery
            received += timedelta(hours=rng.randrange(1, 48))
        rows.append([uid[key], name, at, received])
    rows.sort(key=lambda r: (r[2], r[0], r[1]))

    event_rows = []
    for n, (user_id, name, at, received) in enumerate(rows, start=1):
        eid = f"e{n:06d}"
        event_rows.append([eid, user_id, name, at, received])
        if rng.random() < DUPLICATE_SHARE:   # retried delivery of the same event
            event_rows.append([eid, user_id, name, at, received + timedelta(seconds=rng.randrange(1, 601))])

    # The snapshot only contains what had arrived before the cutoff.
    event_rows = [r for r in event_rows if r[3] < CUTOFF and r[4] < CUTOFF]
    user_rows = [[uid[u["key"]], iso(u["signup"]), u["channel"], u["app_version"], u["is_internal"]]
                 for u in users if u["signup"] < CUTOFF]
    event_rows = [[e, u, n, iso(a), iso(r)] for e, u, n, a, r in event_rows]
    return user_rows, event_rows


def write(out_dir: Path = SAMPLE_DIR, seed: int = SEED) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    user_rows, event_rows = generate(seed)
    users_path, events_path = out_dir / "users.csv", out_dir / "events.csv"
    with open(users_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["user_id", "signup_at_utc", "channel", "app_version", "is_internal"])
        w.writerows(user_rows)
    with open(events_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["event_id", "user_id", "event_name", "event_at_utc", "received_at_utc"])
        w.writerows(event_rows)
    return users_path, events_path


if __name__ == "__main__":
    u, e = write()
    print(f"wrote {u.relative_to(ROOT)} and {e.relative_to(ROOT)}")
