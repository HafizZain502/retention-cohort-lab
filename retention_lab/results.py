"""Run the pipeline, write sample results and the playground fixture.

Run:  python -m retention_lab.results
Writes data/sample/results/*.csv, data/sample/results/comparisons.json,
data/playground/retention.json and data/playground/manifest.json.
"""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

from . import metrics
from .generate import (ACTIVATION_DAYS, CUTOFF, SEED, WINDOW_END_DAYS, WINDOW_START_DAYS, iso)
from .pipeline import PAIRS, ROOT, run, segments_for, table

RESULTS_DIR = ROOT / "data" / "sample" / "results"
PLAYGROUND_DIR = ROOT / "data" / "playground"

SCENARIO_TEXT = {
    "channel_mix": {
        "title": "Channel mix",
        "question": "Return rate fell from 44% to 26%. Did the product get worse?",
        "baseline_label": "January 2026 signups (cohort A)",
        "comparison_label": "February 2026 signups (cohort B)",
        "explanation": ("Each channel returns at the same rate in both cohorts. February simply has "
                        "four times as many paid signups, and paid users return less often. Holding "
                        "January's mix fixed, February's rate is 44%: the whole drop is mix."),
    },
    "product_decline": {
        "title": "Product decline",
        "question": "Return rate fell from 44% to 35% with an unchanged channel mix. Is this mix again?",
        "baseline_label": "March 2026 signups",
        "comparison_label": "April 2026 signups (app 2.4 release month)",
        "explanation": ("The mix is 80% organic in both months, so standardization changes nothing. "
                        "Organic fell from 50% to 40% and paid from 20% to 15%: a decline inside "
                        "both channels. Timing points at the 2.4 release, but only a controlled test "
                        "or staged rollback can show that 2.4 caused it."),
    },
    "immature_data": {
        "title": "Immature data",
        "question": "The dashboard shows June return at 14%. Has retention collapsed?",
        "baseline_label": "April 2026 signups (mature)",
        "comparison_label": "June 2026 signups to date (immature)",
        "explanation": ("June users have not had 35 days since their first action, and some June "
                        "signups still have time to activate. Their return rate is unavailable, "
                        "not low. The 59 returns so far are a count, not a rate to compare."),
    },
}


def _round(x, nd=12):
    """Round floats so the fixture is stable across platforms; None stays None."""
    if x is None:
        return None
    if isinstance(x, float):
        r = round(x, nd)
        return 0.0 if r == 0 else r   # no negative zero in the fixture
    if isinstance(x, list):
        return [_round(v, nd) for v in x]
    if isinstance(x, dict):
        return {k: _round(v, nd) for k, v in x.items()}
    return x


def build(con=None) -> dict:
    con = con or run()
    retention = table(con, "cohort_channel_retention")
    heat = table(con, "weekly_heatmap")
    versions = table(con, "version_segments")
    status = {r["cohort_month"]: r for r in table(con, "cohort_status")}
    sql_std = {r["pair_id"]: r for r in table(con, "standardized_comparison")}

    comparisons = {}
    for pair_id, base, comp in PAIRS:
        res = metrics.compare(segments_for(con, base), segments_for(con, comp))
        so_far = {r["channel"]: r["returned_so_far"] for r in retention if r["cohort_month"] == comp}
        res.update(pair_id=pair_id, baseline_cohort=base, comparison_cohort=comp,
                   comparison_mature=bool(status[comp]["mature"]),
                   comparison_membership_final=bool(status[comp]["membership_final"]),
                   comparison_returned_so_far=so_far,
                   sql_standardized_rate=sql_std[pair_id]["standardized_rate"])
        comparisons[pair_id] = res
    return {"retention": retention, "heatmap": heat, "versions": versions,
            "status": list(status.values()), "comparisons": comparisons}


def _write_csv(path: Path, rows: list[dict]):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: ("" if v is None else (round(v, 6) if isinstance(v, float) else v))
                        for k, v in r.items()})


def write_results(data: dict):
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    _write_csv(RESULTS_DIR / "cohort_retention.csv", data["retention"])
    _write_csv(RESULTS_DIR / "weekly_heatmap.csv", data["heatmap"])
    _write_csv(RESULTS_DIR / "version_segments.csv", data["versions"])
    (RESULTS_DIR / "comparisons.json").write_text(
        json.dumps(_round(data["comparisons"], 6), indent=2) + "\n", encoding="utf-8")


PARITY_INPUTS = [  # (paid_share_pct, organic_rate_pct, paid_rate_pct) against cohort A
    (80, 50, 20), (20, 50, 20), (20, 40, 15), (50, 50, 20), (35, 45, 18),
    (0, 50, 20), (100, 50, 20), (60, 30, 10), (33, 47, 13),
]


def fixture(data: dict) -> dict:
    comps = data["comparisons"]
    scenarios = []
    for pair_id, base, comp in PAIRS:
        c = comps[pair_id]
        segs = {(s["cohort"], s["channel"]): s for s in c["segments"]}
        def seg_inputs(label, cohort):
            return {"cohort": cohort,
                    "segments": [{"channel": ch, "users": segs[(label, ch)]["users"],
                                  "returned": segs[(label, ch)]["returned"]}
                                 for ch in metrics.CHANNEL_ORDER]}
        comp_in = seg_inputs("comparison", comp)
        comp_in["mature"] = c["comparison_mature"]
        comp_in["membership_final"] = c["comparison_membership_final"]
        if not c["comparison_mature"]:
            comp_in["returned_so_far"] = [{"channel": ch, "returned_so_far": c["comparison_returned_so_far"][ch]}
                                          for ch in metrics.CHANNEL_ORDER]
        expected = {k: c[k] for k in (
            "status", "reason", "baseline_users", "comparison_users", "baseline_mix", "comparison_mix",
            "baseline_rate", "comparison_rate", "standardized_rate", "standardized_ci95",
            "absolute_change", "absolute_change_ci95", "mix_effect", "rate_effect",
            "rate_effect_ci95", "mix_share")}
        expected["segments"] = [{k: s[k] for k in ("cohort", "channel", "users", "returned", "rate",
                                                   "ci95", "small_segment")} for s in c["segments"]]
        sc = {"id": pair_id, **SCENARIO_TEXT[pair_id],
              "inputs": {"baseline": seg_inputs("baseline", base), "comparison": comp_in},
              "expected": expected}
        if pair_id == "product_decline":
            sc["small_segments"] = [
                {**{k: v for k, v in r.items()},
                 "ci95": list(metrics.wilson(r["returned"], r["users"])),
                 "small_segment": r["users"] < metrics.SMALL_SEGMENT_USERS}
                for r in data["versions"] if r["cohort_month"] == comp]
        scenarios.append(sc)

    base_segments = {s["channel"]: (s["users"], s["returned"])
                     for s in scenarios[0]["inputs"]["baseline"]["segments"]}
    parity = []
    for share, ro, rp in PARITY_INPUTS:
        counts = metrics.slider_counts(1000, share, ro, rp)
        r = metrics.compare(base_segments, counts)
        parity.append({
            "inputs": {"total_users": 1000, "paid_share_pct": share,
                       "organic_rate_pct": ro, "paid_rate_pct": rp},
            "comparison_counts": {ch: {"users": counts[ch][0], "returned": counts[ch][1]}
                                  for ch in metrics.CHANNEL_ORDER},
            "expected": {k: r[k] for k in ("status", "comparison_rate", "standardized_rate",
                                           "standardized_ci95", "absolute_change", "mix_effect",
                                           "rate_effect", "rate_effect_ci95", "mix_share")},
        })

    return _round({
        "schema_version": 1,
        "project": "retention-cohort-lab",
        "note": ("Synthetic, fictional data from a deterministic generator. Counts were computed "
                 "offline with SQLite; the browser only applies the formulas in docs/rules.md."),
        "definitions": {
            "data_cutoff_utc": iso(CUTOFF),
            "cohort": "calendar month of signup in UTC",
            "eligibility": f"external user with a core_action in [signup, signup + {ACTIVATION_DAYS} days)",
            "first_meaningful_action": "first core_action in the activation window",
            "repeat_event": (f"any core_action in [first action + {WINDOW_START_DAYS} days, "
                             f"first action + {WINDOW_END_DAYS} days)"),
            "mature": (f"end of signup month + {ACTIVATION_DAYS + WINDOW_END_DAYS} days <= cutoff; "
                       "otherwise the rate is null (unavailable), never zero"),
            "z95": metrics.Z95,
            "small_segment_users": metrics.SMALL_SEGMENT_USERS,
            "min_change_for_mix_share": metrics.MIN_CHANGE_FOR_SHARE,
            "channels": list(metrics.CHANNEL_ORDER),
        },
        "controls": {
            "baseline": "channel_mix scenario baseline (cohort A) counts",
            "total_users": 1000,
            "paid_share_pct": {"min": 0, "max": 100, "step": 1, "default": 20},
            "organic_rate_pct": {"min": 0, "max": 100, "step": 1, "default": 50},
            "paid_rate_pct": {"min": 0, "max": 100, "step": 1, "default": 20},
        },
        "scenarios": scenarios,
        "heatmap": [{"cohort": r["cohort_month"], "return_week": r["return_week"],
                     "users": r["users"], "available": bool(r["available"]),
                     "active_users": r["active_users"], "active_rate": r["active_rate"]}
                    for r in data["heatmap"]],
        "parity_cases": parity,
    })


SOURCE_FILES = ["retention_lab/generate.py", "retention_lab/metrics.py", "retention_lab/results.py",
                "retention_lab/pipeline.py", "docs/rules.md", "data/sample/users.csv",
                "data/sample/events.csv"] + [f"sql/{p.name}" for p in sorted((ROOT / "sql").glob("*.sql"))]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest(fixture_path: Path) -> dict:
    return {
        "project": "retention-cohort-lab",
        "fixture": "retention.json",
        "fixture_sha256": sha256(fixture_path),
        "schema_version": 1,
        "generator_seed": SEED,
        "data_cutoff_utc": iso(CUTOFF),
        "sql_dialect": "SQLite",
        "refresh_command": "python -m retention_lab.generate && python -m retention_lab.results",
        "parity_test": "tests/test_playground_fixture.py",
        "source_sha256": {p: sha256(ROOT / p) for p in SOURCE_FILES if (ROOT / p).exists()},
        "scenarios": ["channel_mix", "product_decline", "immature_data"],
    }


def dumps(obj) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


def write_playground(data: dict):
    PLAYGROUND_DIR.mkdir(parents=True, exist_ok=True)
    fx = PLAYGROUND_DIR / "retention.json"
    fx.write_text(dumps(fixture(data)), encoding="utf-8")
    (PLAYGROUND_DIR / "manifest.json").write_text(dumps(manifest(fx)), encoding="utf-8")


def pct(x):
    return "unavailable" if x is None else f"{100 * x:.1f}%"


def pts(x):
    return "unavailable" if x is None else f"{100 * x:+.1f} pts"


def main():
    data = build()
    write_results(data)
    write_playground(data)
    for pid, c in data["comparisons"].items():
        share = "n/a" if c["mix_share"] is None else f"{round(100 * c['mix_share'])}%"
        print(f"{pid:16s} {c['baseline_cohort']} {pct(c['baseline_rate'])} -> {c['comparison_cohort']} "
              f"{pct(c['comparison_rate'])} | standardized {pct(c['standardized_rate'])} | "
              f"change {pts(c['absolute_change'])} | mix share {share} | {c['status']}")
    print(f"wrote {RESULTS_DIR.relative_to(ROOT)}/ and {PLAYGROUND_DIR.relative_to(ROOT)}/")


if __name__ == "__main__":
    main()
