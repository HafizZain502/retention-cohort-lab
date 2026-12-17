"""Known answers for the demonstration, written out by hand rather than derived from the code."""
import pytest

from retention_lab import metrics
from retention_lab.pipeline import segments_for


def row(con, cohort, channel):
    return dict(con.execute("SELECT * FROM cohort_channel_retention WHERE cohort_month=? AND channel=?",
                            (cohort, channel)).fetchone())


def std(con, pair):
    return dict(con.execute("SELECT * FROM standardized_comparison WHERE pair_id=?", (pair,)).fetchone())


@pytest.mark.parametrize("cohort,channel,users,returned", [
    ("2026-01", "organic", 800, 400), ("2026-01", "paid", 200, 40), ("2026-01", "all", 1000, 440),
    ("2026-02", "organic", 200, 100), ("2026-02", "paid", 800, 160), ("2026-02", "all", 1000, 260),
    ("2026-03", "organic", 800, 400), ("2026-03", "paid", 200, 40), ("2026-03", "all", 1000, 440),
    ("2026-04", "organic", 800, 320), ("2026-04", "paid", 200, 30), ("2026-04", "all", 1000, 350),
])
def test_mature_cohort_counts(con, cohort, channel, users, returned):
    r = row(con, cohort, channel)
    assert (r["users"], r["returned"], r["mature"]) == (users, returned, 1)


def test_channel_mix_sql(con):
    s = std(con, "channel_mix")
    assert s["baseline_rate"] == pytest.approx(0.44)
    assert s["comparison_rate"] == pytest.approx(0.26)
    assert s["standardized_rate"] == pytest.approx(0.44)     # 0.8 * 0.5 + 0.2 * 0.2
    assert s["absolute_change"] == pytest.approx(-0.18)
    assert s["mix_effect"] == pytest.approx(-0.18)
    assert s["rate_effect"] == pytest.approx(0.0, abs=1e-12)


def test_channel_mix_python(con):
    c = metrics.compare(segments_for(con, "2026-01"), segments_for(con, "2026-02"))
    assert c["status"] == "available"
    assert c["baseline_mix"] == pytest.approx({"organic": 0.8, "paid": 0.2})
    assert c["comparison_mix"] == pytest.approx({"organic": 0.2, "paid": 0.8})
    assert c["standardized_rate"] == pytest.approx(0.44)
    assert c["mix_share"] == pytest.approx(1.0)
    # rate effect is zero and its 95% interval straddles zero
    lo, hi = c["rate_effect_ci95"]
    assert lo < 0 < hi


def test_product_decline_is_within_channel(con):
    s = std(con, "product_decline")
    assert s["baseline_rate"] == pytest.approx(0.44)
    assert s["comparison_rate"] == pytest.approx(0.35)      # 0.8 * 0.40 + 0.2 * 0.15
    assert s["standardized_rate"] == pytest.approx(0.35)
    assert s["mix_effect"] == pytest.approx(0.0, abs=1e-12)
    assert s["rate_effect"] == pytest.approx(-0.09)
    c = metrics.compare(segments_for(con, "2026-03"), segments_for(con, "2026-04"))
    assert c["mix_share"] == pytest.approx(0.0, abs=1e-12)
    assert c["rate_effect_ci95"][1] < 0                     # decline is clear of zero


def test_immature_cohorts_are_unavailable_not_zero(con):
    for cohort in ("2026-05", "2026-06"):
        for channel in ("all", "organic", "paid"):
            r = row(con, cohort, channel)
            assert r["mature"] == 0
            assert r["return_rate"] is None and r["returned"] is None
            assert r["returned_so_far"] > 0          # data exists; it is just not comparable yet
    assert row(con, "2026-05", "all")["membership_final"] == 1
    assert row(con, "2026-06", "all")["membership_final"] == 0
    s = std(con, "immature_data")
    assert s["baseline_rate"] == pytest.approx(0.35)
    assert s["comparison_rate"] is None and s["standardized_rate"] is None
    assert s["absolute_change"] is None
    c = metrics.compare(segments_for(con, "2026-04"), segments_for(con, "2026-06"))
    assert c["status"] == "unavailable" and c["comparison_rate"] is None and c["mix_share"] is None


def test_heatmap_availability(con):
    cells = {(r[0], r[1]): r[2] for r in con.execute(
        "SELECT cohort_month, return_week, active_rate FROM weekly_heatmap")}
    for m in ("2026-01", "2026-02", "2026-03", "2026-04"):
        assert all(cells[(m, k)] is not None for k in range(1, 5))
    assert cells[("2026-05", 1)] is not None
    assert all(cells[("2026-05", k)] is None for k in (2, 3, 4))
    assert all(cells[("2026-06", k)] is None for k in range(1, 5))


def test_small_version_segments_flagged(con):
    rows = con.execute("SELECT app_version, channel, users FROM version_segments "
                       "WHERE cohort_month='2026-04' AND app_version='2.3'").fetchall()
    assert sorted((r[1], r[2]) for r in rows) == [("organic", 24), ("paid", 6)]
    assert all(r[2] < metrics.SMALL_SEGMENT_USERS for r in rows)
