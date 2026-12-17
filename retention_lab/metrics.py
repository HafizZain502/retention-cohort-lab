"""Formulas for comparing two cohorts. Documented line by line in docs/rules.md.

Inputs are plain counts so the same arithmetic can be ported to JavaScript:
    segments = {"organic": (users, returned), "paid": (users, returned)}
`returned` is None when the cohort is immature: the rate is unavailable, never zero.
"""
from __future__ import annotations

import math

Z95 = 1.959963984540054          # two-sided 95% normal quantile
SMALL_SEGMENT_USERS = 50         # below this a segment is flagged as small
MIN_CHANGE_FOR_SHARE = 0.005     # |change| below 0.5 points: no mix share is reported
CHANNEL_ORDER = ("organic", "paid")


def rate(returned: int | None, users: int) -> float | None:
    if returned is None or users == 0:
        return None
    return returned / users


def wilson(returned: int | None, users: int, z: float = Z95) -> tuple[float, float] | None:
    """Wilson score interval for a binomial proportion."""
    if returned is None or users == 0:
        return None
    p = returned / users
    denom = 1 + z * z / users
    centre = (p + z * z / (2 * users)) / denom
    half = z * math.sqrt(p * (1 - p) / users + z * z / (4 * users * users)) / denom
    return (centre - half, centre + half)


def _variance(p: float, n: int) -> float:
    return p * (1 - p) / n


def compare(baseline: dict, comparison: dict, channels=CHANNEL_ORDER) -> dict:
    """Observed rates, rate standardized to the baseline mix, decomposition and intervals."""
    nA = sum(baseline[c][0] for c in channels)
    nB = sum(comparison.get(c, (0, None))[0] for c in channels)
    weights = {c: baseline[c][0] / nA for c in channels}
    mixB = {c: (comparison.get(c, (0, None))[0] / nB if nB else None) for c in channels}

    segments = []
    for label, seg in (("baseline", baseline), ("comparison", comparison)):
        for c in channels:
            users, returned = seg.get(c, (0, None))
            r = rate(returned, users)
            ci = wilson(returned, users)
            segments.append({
                "cohort": label, "channel": c, "users": users, "returned": returned,
                "rate": r, "ci95": list(ci) if ci else None,
                "small_segment": users < SMALL_SEGMENT_USERS,
            })

    def overall(seg, n):
        vals = [seg.get(c, (0, None))[1] for c in channels]
        if n == 0 or any(v is None for v in vals):
            return None
        return sum(vals) / n

    rA, rB = overall(baseline, nA), overall(comparison, nB)
    out = {
        "baseline_users": nA, "comparison_users": nB,
        "baseline_mix": weights, "comparison_mix": mixB,
        "baseline_rate": rA, "comparison_rate": rB,
        "standardized_rate": None, "standardized_ci95": None,
        "absolute_change": None, "absolute_change_ci95": None,
        "mix_effect": None, "rate_effect": None, "rate_effect_ci95": None,
        "mix_share": None, "segments": segments,
        "status": "available", "reason": None,
    }
    if rA is None:
        out.update(status="unavailable", reason="baseline cohort is immature")
        return out
    if nB == 0:
        out.update(status="unavailable", reason="comparison cohort has no eligible users")
        return out
    if rB is None:
        out.update(status="unavailable", reason="comparison cohort is immature")
        return out
    missing = [c for c in channels if weights[c] > 0 and comparison.get(c, (0, None))[0] == 0]
    out["absolute_change"] = rB - rA
    seA2 = _variance(rA, nA)
    seB2 = _variance(rB, nB)
    d = out["absolute_change"]
    h = Z95 * math.sqrt(seA2 + seB2)
    out["absolute_change_ci95"] = [d - h, d + h]
    if missing:
        out.update(status="partial", reason="baseline channel missing from comparison: " + ", ".join(missing))
        return out

    std = sum(weights[c] * comparison[c][1] / comparison[c][0] for c in channels)
    se_std2 = sum(weights[c] ** 2 * _variance(comparison[c][1] / comparison[c][0], comparison[c][0])
                  for c in channels)
    hs = Z95 * math.sqrt(se_std2)
    out["standardized_rate"] = std
    out["standardized_ci95"] = [std - hs, std + hs]
    out["mix_effect"] = rB - std
    out["rate_effect"] = std - rA
    hr = Z95 * math.sqrt(se_std2 + seA2)
    out["rate_effect_ci95"] = [out["rate_effect"] - hr, out["rate_effect"] + hr]
    if abs(d) >= MIN_CHANGE_FOR_SHARE:
        out["mix_share"] = out["mix_effect"] / d
    return out


def slider_counts(total_users: int, paid_share_pct: int, organic_rate_pct: int, paid_rate_pct: int) -> dict:
    """Integer-only conversion used by the playground controls (see docs/rules.md, 'Slider model')."""
    paid = total_users * paid_share_pct // 100
    organic = total_users - paid
    return {
        "organic": (organic, (organic * organic_rate_pct + 50) // 100),
        "paid": (paid, (paid * paid_rate_pct + 50) // 100),
    }
