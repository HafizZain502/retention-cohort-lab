"""The exported playground fixture is current, hashed and internally consistent."""
import hashlib
import json

import pytest

from retention_lab import results
from retention_lab.pipeline import ROOT

FX = ROOT / "data" / "playground" / "retention.json"
MANIFEST = ROOT / "data" / "playground" / "manifest.json"


@pytest.fixture(scope="module")
def fixture_json():
    return json.loads(FX.read_text(encoding="utf-8"))


def test_fixture_is_up_to_date(con):
    fresh = results.dumps(results.fixture(results.build(con)))
    assert fresh == FX.read_text(encoding="utf-8"), "run: python -m retention_lab.results"


def test_manifest_hashes_match():
    m = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert m["fixture_sha256"] == hashlib.sha256(FX.read_bytes()).hexdigest()
    for path, digest in m["source_sha256"].items():
        assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == digest, path


def test_three_scenarios_with_known_answers(fixture_json):
    sc = {s["id"]: s for s in fixture_json["scenarios"]}
    assert list(sc) == ["channel_mix", "product_decline", "immature_data"]
    mix = sc["channel_mix"]
    assert mix["inputs"]["baseline"]["segments"] == [
        {"channel": "organic", "users": 800, "returned": 400},
        {"channel": "paid", "users": 200, "returned": 40}]
    assert mix["inputs"]["comparison"]["segments"] == [
        {"channel": "organic", "users": 200, "returned": 100},
        {"channel": "paid", "users": 800, "returned": 160}]
    e = mix["expected"]
    assert (e["baseline_rate"], e["comparison_rate"], e["standardized_rate"]) == (0.44, 0.26, 0.44)
    assert (e["absolute_change"], e["mix_effect"], e["rate_effect"], e["mix_share"]) == (-0.18, -0.18, 0.0, 1.0)
    d = sc["product_decline"]["expected"]
    assert (d["comparison_rate"], d["standardized_rate"], d["mix_share"]) == (0.35, 0.35, 0.0)
    assert any(s["small_segment"] for s in sc["product_decline"]["small_segments"])
    im = sc["immature_data"]
    assert im["expected"]["status"] == "unavailable"
    assert im["expected"]["comparison_rate"] is None
    assert im["inputs"]["comparison"]["mature"] is False
    assert all(s["returned"] is None for s in im["inputs"]["comparison"]["segments"])


def test_parity_cases_follow_the_written_formulas(fixture_json):
    """Recompute each case with plain arithmetic from docs/rules.md (not via metrics.compare)."""
    for case in fixture_json["parity_cases"]:
        i = case["inputs"]
        paid = i["total_users"] * i["paid_share_pct"] // 100
        org = i["total_users"] - paid
        k_org = (org * i["organic_rate_pct"] + 50) // 100
        k_paid = (paid * i["paid_rate_pct"] + 50) // 100
        assert case["comparison_counts"] == {"organic": {"users": org, "returned": k_org},
                                             "paid": {"users": paid, "returned": k_paid}}
        e = case["expected"]
        assert e["comparison_rate"] == pytest.approx((k_org + k_paid) / 1000)
        if org == 0:
            assert e["status"] == "partial" and e["standardized_rate"] is None
            continue
        s = 0.8 * k_org / org + 0.2 * (k_paid / paid if paid else float("nan"))
        if paid == 0:
            assert e["status"] == "partial" and e["standardized_rate"] is None
            continue
        assert e["standardized_rate"] == pytest.approx(s, abs=1e-9)
        assert e["mix_effect"] == pytest.approx((k_org + k_paid) / 1000 - s, abs=1e-9)
        assert e["rate_effect"] == pytest.approx(s - 0.44, abs=1e-9)
