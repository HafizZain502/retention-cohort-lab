"""Formula checks against hand-worked values."""
import pytest

from retention_lab import metrics

A = {"organic": (800, 400), "paid": (200, 40)}


def test_wilson_textbook_value():
    lo, hi = metrics.wilson(40, 200)          # p = 0.2, n = 200
    assert lo == pytest.approx(0.15045, abs=1e-4)
    assert hi == pytest.approx(0.26086, abs=1e-4)
    assert metrics.wilson(None, 200) is None and metrics.wilson(0, 0) is None


def test_small_segment_interval_is_wide():
    lo, hi = metrics.wilson(11, 24)
    assert hi - lo > 0.35                     # a 24-user segment cannot separate 40% from 46%


def test_decomposition_adds_up_when_both_change():
    B = {"organic": (500, 225), "paid": (500, 90)}     # mix shift and rate decline together
    c = metrics.compare(A, B)
    assert c["comparison_rate"] == pytest.approx(0.315)
    assert c["standardized_rate"] == pytest.approx(0.8 * 0.45 + 0.2 * 0.18)  # 0.396
    assert c["mix_effect"] + c["rate_effect"] == pytest.approx(c["absolute_change"])
    assert c["mix_effect"] == pytest.approx(0.315 - 0.396)
    assert c["mix_share"] == pytest.approx((0.315 - 0.396) / (0.315 - 0.44))


def test_standardized_interval_by_hand():
    B = {"organic": (200, 100), "paid": (800, 160)}
    c = metrics.compare(A, B)
    se = (0.8 ** 2 * 0.25 / 200 + 0.2 ** 2 * 0.16 / 800) ** 0.5
    assert c["standardized_ci95"][0] == pytest.approx(0.44 - metrics.Z95 * se)


def test_missing_stratum_is_not_zero():
    c = metrics.compare(A, {"organic": (0, 0), "paid": (1000, 200)})
    assert c["status"] == "partial"
    assert c["comparison_rate"] == pytest.approx(0.2)
    assert c["standardized_rate"] is None and c["mix_share"] is None


def test_immature_comparison():
    c = metrics.compare(A, {"organic": (343, None), "paid": (93, None)})
    assert c["status"] == "unavailable" and c["reason"] == "comparison cohort is immature"
    assert c["baseline_rate"] == pytest.approx(0.44)
    assert c["comparison_rate"] is None and c["absolute_change"] is None


def test_no_mix_share_for_tiny_change():
    c = metrics.compare(A, {"organic": (800, 402), "paid": (200, 40)})   # +0.2 points
    assert c["mix_share"] is None


def test_slider_counts_integer_rounding():
    assert metrics.slider_counts(1000, 20, 50, 20) == {"organic": (800, 400), "paid": (200, 40)}
    assert metrics.slider_counts(1000, 80, 50, 20) == {"organic": (200, 100), "paid": (800, 160)}
    # 670 * 47 / 100 = 314.9 -> 315; 330 * 13 / 100 = 42.9 -> 43; .5 rounds up
    assert metrics.slider_counts(1000, 33, 47, 13) == {"organic": (670, 315), "paid": (330, 43)}
    assert metrics.slider_counts(1000, 50, 1, 1)["paid"] == (500, 5)
    assert metrics.slider_counts(1000, 10, 15, 5)["paid"] == (100, 5)    # 5.0 exactly
    assert metrics.slider_counts(1000, 30, 15, 15)["paid"] == (300, 45)  # 45.0
    assert metrics.slider_counts(1000, 90, 50, 25)["organic"] == (100, 50)
