"""Independent pure-Python implementation of the SQL rules, used only to cross-check the SQL.

It shares no code with sql/ and reads the CSVs directly with datetime arithmetic.
"""
from __future__ import annotations

import csv
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .generate import SAMPLE_DIR

UTC = timezone.utc


def parse(ts: str) -> datetime:
    assert ts.endswith("Z"), f"expected explicit UTC timestamp, got {ts!r}"
    return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)


def next_month(month: str) -> datetime:
    y, m = map(int, month.split("-"))
    return datetime(y + (m == 12), m % 12 + 1, 1, tzinfo=UTC)


def compute(data_dir: Path = SAMPLE_DIR, cutoff: datetime = datetime(2026, 6, 22, tzinfo=UTC),
            activation=7, w_start=7, w_end=35):
    with open(data_dir / "users.csv", newline="", encoding="utf-8") as f:
        users = list(csv.DictReader(f))
    with open(data_dir / "events.csv", newline="", encoding="utf-8") as f:
        raw = list(csv.DictReader(f))

    best = {}
    for e in raw:   # keep earliest received copy per event_id
        cur = best.get(e["event_id"])
        if cur is None or parse(e["received_at_utc"]) < parse(cur["received_at_utc"]):
            best[e["event_id"]] = e
    core = defaultdict(list)
    for e in best.values():
        at = parse(e["event_at_utc"])
        if e["event_name"] == "core_action" and at < cutoff:
            core[e["user_id"]].append(at)

    seg = defaultdict(lambda: [0, 0])
    weekly = defaultdict(lambda: [0, 0, 0, 0, 0])   # users, week1..4 actives
    for u in users:
        if u["is_internal"] == "1":
            continue
        signup = parse(u["signup_at_utc"])
        acts = sorted(t for t in core[u["user_id"]] if signup <= t < signup + timedelta(days=activation))
        if not acts:
            continue
        fa = acts[0]
        month = signup.strftime("%Y-%m")
        times = core[u["user_id"]]
        returned = any(fa + timedelta(days=w_start) <= t < fa + timedelta(days=w_end) for t in times)
        for key in ((month, u["channel"]), (month, "all")):
            seg[key][0] += 1
            seg[key][1] += int(returned)
        weekly[month][0] += 1
        for k in range(1, 5):
            if any(fa + timedelta(days=7 * k) <= t < fa + timedelta(days=7 * (k + 1)) for t in times):
                weekly[month][k] += 1

    mature = {m: next_month(m) + timedelta(days=activation + w_end) <= cutoff for m in weekly}
    retention = {}
    for (month, ch), (n, r) in seg.items():
        retention[(month, ch)] = {"users": n, "returned_so_far": r,
                                  "returned": r if mature[month] else None}
    heat = {}
    for month, vals in weekly.items():
        for k in range(1, 5):
            ok = next_month(month) + timedelta(days=activation + 7 * (k + 1)) <= cutoff
            heat[(month, k)] = vals[k] / vals[0] if ok else None
    return {"retention": retention, "heatmap": heat, "mature": mature,
            "raw_event_rows": len(raw), "unique_events": len(best)}
