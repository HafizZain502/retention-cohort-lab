"""The generated sample: deterministic, explicit UTC, planted traps present, SQL == pure Python."""
import csv

from retention_lab import generate, reference
from retention_lab.pipeline import table


def test_generator_is_deterministic_and_matches_checked_in_files(tmp_path):
    generate.write(tmp_path)
    for name in ("users.csv", "events.csv"):
        assert (tmp_path / name).read_bytes() == (generate.SAMPLE_DIR / name).read_bytes(), name


def test_timestamps_are_explicit_utc():
    with open(generate.SAMPLE_DIR / "events.csv", newline="") as f:
        for r in csv.DictReader(f):
            assert r["event_at_utc"].endswith("Z") and r["received_at_utc"].endswith("Z")
            assert r["event_at_utc"] < "2026-06-22T00:00:00Z"
            assert r["received_at_utc"] < "2026-06-22T00:00:00Z"


def test_duplicates_present_and_removed(con):
    raw = con.execute("SELECT COUNT(*) FROM raw_events").fetchone()[0]
    clean = con.execute("SELECT COUNT(*) FROM clean_events").fetchone()[0]
    distinct = con.execute("SELECT COUNT(DISTINCT event_id) FROM raw_events").fetchone()[0]
    assert raw > clean == distinct
    assert raw - clean > 300


def test_month_boundary_signups(con):
    q = "SELECT cohort_month FROM cohort_members m JOIN raw_users u USING (user_id) WHERE u.signup_at_utc=?"
    assert con.execute(q, ("2026-01-31T23:59:59Z",)).fetchone()[0] == "2026-01"
    assert con.execute(q, ("2026-02-01T00:00:00Z",)).fetchone()[0] == "2026-02"


def test_exclusions_apply(con):
    internal = con.execute("SELECT COUNT(*) FROM raw_users WHERE is_internal=1").fetchone()[0]
    assert internal == 18
    assert con.execute("SELECT COUNT(*) FROM cohort_members m JOIN raw_users u USING (user_id) "
                       "WHERE u.is_internal=1").fetchone()[0] == 0
    ineligible = con.execute("SELECT COUNT(*) FROM raw_users WHERE is_internal=0 AND user_id NOT IN "
                             "(SELECT user_id FROM cohort_members)").fetchone()[0]
    assert ineligible >= 250


def test_session_start_would_overstate_returns(con):
    naive = con.execute("""
        SELECT COUNT(DISTINCT m.user_id) FROM cohort_members m JOIN clean_events e USING (user_id)
        WHERE m.cohort_month='2026-01' AND e.event_ts >= m.first_action_ts + 7*86400
          AND e.event_ts < m.first_action_ts + 35*86400""").fetchone()[0]
    assert naive > 440


def test_sql_matches_independent_python(con):
    ref = reference.compute()
    for r in table(con, "cohort_channel_retention"):
        x = ref["retention"][(r["cohort_month"], r["channel"])]
        assert (r["users"], r["returned_so_far"], r["returned"]) == \
               (x["users"], x["returned_so_far"], x["returned"])
    for r in table(con, "weekly_heatmap"):
        assert r["active_rate"] == ref["heatmap"][(r["cohort_month"], r["return_week"])]
