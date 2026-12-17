"""Each rule checked on a handful of hand-written rows with hand-derived answers."""
import csv

import pytest

from retention_lab import reference
from retention_lab.pipeline import run, table

USERS = [
    # user_id, signup_at_utc, channel, app_version, is_internal
    ("u1", "2026-01-10T12:00:00Z", "organic", "2.3", 0),   # returns exactly at day 7 -> returned
    ("u2", "2026-01-31T23:59:59Z", "organic", "2.3", 0),   # January in UTC; action at day 35 -> not returned
    ("u3", "2026-01-05T00:00:00Z", "paid", "2.3", 0),      # only a session_start in window -> not returned
    ("u4", "2026-01-06T00:00:00Z", "paid", "2.3", 0),      # first core_action at day 7 exactly -> ineligible
    ("u5", "2026-01-08T00:00:00Z", "organic", "2.3", 1),   # internal -> excluded
    ("u6", "2026-01-07T00:00:00Z", "paid", "2.3", 0),      # one return, delivered three times -> returned
    ("u7", "2026-02-01T00:00:00Z", "paid", "2.3", 0),      # February cohort, no return
]
EVENTS = [
    # event_id, user_id, event_name, event_at_utc, received_at_utc
    ("e1", "u1", "core_action", "2026-01-10T13:00:00Z", "2026-01-10T13:00:05Z"),
    ("e2", "u1", "core_action", "2026-01-17T13:00:00Z", "2026-01-17T13:00:05Z"),
    ("e3", "u2", "core_action", "2026-02-01T00:30:00Z", "2026-02-01T00:30:01Z"),
    ("e4", "u2", "core_action", "2026-03-08T00:30:00Z", "2026-03-08T00:30:01Z"),
    ("e5", "u3", "core_action", "2026-01-05T01:00:00Z", "2026-01-05T01:00:01Z"),
    ("e5", "u3", "core_action", "2026-01-05T01:00:00Z", "2026-01-05T01:04:00Z"),
    ("e6", "u3", "session_start", "2026-01-20T09:00:00Z", "2026-01-20T09:00:01Z"),
    ("e7", "u4", "core_action", "2026-01-13T00:00:00Z", "2026-01-13T00:00:01Z"),
    ("e8", "u4", "core_action", "2026-01-25T00:00:00Z", "2026-01-25T00:00:01Z"),
    ("e9", "u5", "core_action", "2026-01-08T00:01:00Z", "2026-01-08T00:01:01Z"),
    ("e10", "u5", "core_action", "2026-01-20T00:01:00Z", "2026-01-20T00:01:01Z"),
    ("e11", "u6", "core_action", "2026-01-07T02:00:00Z", "2026-01-07T02:00:01Z"),
    ("e12", "u6", "core_action", "2026-01-27T02:00:00Z", "2026-01-27T02:00:09Z"),
    ("e12", "u6", "core_action", "2026-01-27T02:00:00Z", "2026-01-27T02:00:02Z"),
    ("e12", "u6", "core_action", "2026-01-27T02:00:00Z", "2026-01-27T02:05:00Z"),
    ("e13", "u7", "core_action", "2026-02-01T00:10:00Z", "2026-02-01T00:10:01Z"),
]


@pytest.fixture
def tiny(tmp_path):
    for name, header, rows in (
        ("users.csv", ["user_id", "signup_at_utc", "channel", "app_version", "is_internal"], USERS),
        ("events.csv", ["event_id", "user_id", "event_name", "event_at_utc", "received_at_utc"], EVENTS),
    ):
        with open(tmp_path / name, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(header)
            w.writerows(rows)
    return tmp_path


def test_dedup_keeps_earliest_copy(tiny):
    con = run(data_dir=tiny, cutoff_utc="2026-06-22T00:00:00Z")
    assert con.execute("SELECT COUNT(*) FROM raw_events").fetchone()[0] == 16
    assert con.execute("SELECT COUNT(*) FROM clean_events").fetchone()[0] == 13
    rec = con.execute("SELECT received_ts FROM clean_events WHERE event_id='e12'").fetchone()[0]
    assert rec == 1769479202   # 2026-01-27T02:00:02Z


def test_eligibility_and_return_rules(tiny):
    con = run(data_dir=tiny, cutoff_utc="2026-06-22T00:00:00Z")
    members = {r["user_id"]: r for r in table(con, "user_returns")}
    assert set(members) == {"u1", "u2", "u3", "u6", "u7"}       # u4 too late, u5 internal
    assert members["u2"]["cohort_month"] == "2026-01"
    assert members["u7"]["cohort_month"] == "2026-02"
    assert {u: members[u]["returned"] for u in members} == {"u1": 1, "u2": 0, "u3": 0, "u6": 1, "u7": 0}
    jan = {r["channel"]: (r["users"], r["returned"]) for r in table(con, "cohort_channel_retention")
           if r["cohort_month"] == "2026-01"}
    assert jan == {"all": (4, 2), "organic": (2, 1), "paid": (2, 1)}


def test_reference_implementation_agrees(tiny):
    ref = reference.compute(data_dir=tiny)
    assert ref["retention"][("2026-01", "organic")]["returned"] == 1
    assert ref["retention"][("2026-01", "paid")]["users"] == 2
    assert ref["unique_events"] == 13


def test_cohort_is_unavailable_before_windows_close(tiny):
    # January matures at 2026-02-01 + 42 days = 2026-03-15T00:00:00Z
    early = run(data_dir=tiny, cutoff_utc="2026-03-14T23:59:59Z")
    on_time = run(data_dir=tiny, cutoff_utc="2026-03-15T00:00:00Z")
    q = "SELECT return_rate, returned_so_far FROM cohort_channel_retention WHERE cohort_month='2026-01' AND channel='all'"
    rate_early, so_far = early.execute(q).fetchone()
    assert rate_early is None and so_far == 2
    assert on_time.execute(q).fetchone()[0] == pytest.approx(0.5)


def test_events_after_cutoff_are_ignored(tiny):
    # Cutoff before u1's day-7 return: the event is dropped and January is immature anyway.
    con = run(data_dir=tiny, cutoff_utc="2026-01-17T00:00:00Z")
    assert con.execute("SELECT COUNT(*) FROM clean_events WHERE event_id='e2'").fetchone()[0] == 0
