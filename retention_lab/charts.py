"""Build the README charts in the shared palette.

Run:  python -m retention_lab.charts
Writes assets/mix-vs-retention-{light,dark}.svg + .png, assets/cohort-heatmap-{light,dark}.svg + .png
and assets/social-preview.png (1280 x 640). Numbers come from the SQL pipeline, not hard-coded.
"""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

from .pipeline import ROOT  # noqa: E402
from .results import build  # noqa: E402

ASSETS = ROOT / "assets"
PALETTE = {
    "light": dict(surface="#FBFAF7", ink="#1B1F24", muted="#5B636D", grid="#E4E1DA",
                  accent="#0F766E", exception="#B4532A", neutral="#8A939C"),
    "dark": dict(surface="#1C2025", ink="#E9ECEF", muted="#A3ACB6", grid="#30363D",
                 accent="#2DD4BF", exception="#F08A5D", neutral="#7D8792"),
}
plt.rcParams.update({"svg.fonttype": "path", "svg.hashsalt": "retention-cohort-lab",
                     "font.family": "DejaVu Sans"})
MONTH = {"2026-01": "Jan", "2026-02": "Feb", "2026-03": "Mar",
         "2026-04": "Apr", "2026-05": "May", "2026-06": "Jun"}


def _save(fig, name: str, mode: str):
    fig.savefig(ASSETS / f"{name}-{mode}.svg", facecolor=fig.get_facecolor(), metadata={"Date": None})
    if mode == "light":
        fig.savefig(ASSETS / f"{name}.png", dpi=200, facecolor=fig.get_facecolor(),
                    metadata={"Software": None})
    plt.close(fig)


def mix_chart(c: dict, mode: str, size=(7.2, 4.3), k: float = 1.0, layout=None, save=True):
    """k scales every font size; layout overrides subplot margins (used for the social preview)."""
    p = PALETTE[mode]
    fig, ax = plt.subplots(figsize=size, dpi=100)
    fig.patch.set_facecolor(p["surface"])
    ax.set_facecolor(p["surface"])
    nA, nB = c["baseline_users"], c["comparison_users"]
    bars = [
        ("January cohort, observed", c["baseline_rate"], p["neutral"],
         f"{100 * c['baseline_rate']:.1f}%  ({round(c['baseline_rate'] * nA):,} of {nA:,})"),
        ("February cohort, observed", c["comparison_rate"], p["exception"],
         f"{100 * c['comparison_rate']:.1f}%  ({round(c['comparison_rate'] * nB):,} of {nB:,})"),
        ("February at January's channel mix", c["standardized_rate"], p["accent"],
         f"{100 * c['standardized_rate']:.1f}%  (standardized)"),
    ]
    for y, (label, val, color, text) in zip([2.0, 1.0, 0.0], bars):
        ax.barh(y, 100 * val, height=0.42, color=color, zorder=2)
        ax.text(0, y + 0.36, label, color=p["ink"], fontsize=12.5 * k, va="bottom", ha="left")
        ax.text(100 * val + 1.2, y, text, color=p["ink"], fontsize=12.5 * k, va="center", ha="left")
    ax.set_xlim(0, 75)
    ax.set_ylim(-0.45, 2.85)
    ax.set_yticks([])
    ax.set_xticks([0, 10, 20, 30, 40, 50])
    ax.tick_params(colors=p["muted"], labelsize=11.5 * k, length=0)
    ax.set_xlabel("Users with a repeat core action, days 7–34 (%)", color=p["muted"], fontsize=11.5 * k)
    ax.grid(axis="x", color=p["grid"], linewidth=0.8, zorder=0)
    for s in ax.spines.values():
        s.set_visible(False)
    lay = layout or {"title_y": 0.97, "sub_y": 0.885, "top": 0.8, "bottom": 0.15}
    fig.text(0.03, lay["title_y"], "Return fell 18 points; channel mix explains all of it",
             ha="left", va="top", color=p["ink"], fontsize=15.5 * k, fontweight="bold")
    fig.text(0.03, lay["sub_y"], "Same channel rates both months: organic 50%, paid 20%. Synthetic data.",
             color=p["muted"], fontsize=11.5 * k, ha="left")
    fig.subplots_adjust(left=0.03, right=0.98, top=lay["top"], bottom=lay["bottom"])
    if save:
        _save(fig, "mix-vs-retention", mode)
    return fig


def heatmap(rows: list[dict], mode: str):
    p = PALETTE[mode]
    cohorts = sorted({r["cohort_month"] for r in rows})
    cmap = LinearSegmentedColormap.from_list("seq", [p["surface"], p["accent"]])
    vmax = 0.36
    fig, ax = plt.subplots(figsize=(7.2, 5.0), dpi=100)
    fig.patch.set_facecolor(p["surface"])
    ax.set_facecolor(p["surface"])
    for r in rows:
        x, y = r["return_week"] - 1, cohorts.index(r["cohort_month"])
        if r["active_rate"] is None:
            ax.add_patch(plt.Rectangle((x - 0.47, y - 0.45), 0.94, 0.9, facecolor=p["surface"],
                                       edgecolor=p["grid"], hatch="///", linewidth=1.0))
            ax.text(x, y, "open", ha="center", va="center", color=p["muted"], fontsize=12.5,
                    bbox=dict(facecolor=p["surface"], edgecolor="none", pad=1.5))
            continue
        t = min(r["active_rate"] / vmax, 1.0)
        ax.add_patch(plt.Rectangle((x - 0.47, y - 0.45), 0.94, 0.9, facecolor=cmap(t), edgecolor="none"))
        strong = t > 0.8
        txt = (p["surface"] if strong else p["ink"])
        ax.text(x, y, f"{100 * r['active_rate']:.1f}%", ha="center", va="center",
                color=txt, fontsize=13, fontweight="bold" if strong else "normal")
    ax.set_xlim(-0.5, 3.5)
    ax.set_ylim(len(cohorts) - 0.5, -0.5)
    ax.set_xticks(range(4), [f"Week {k}" for k in range(1, 5)])
    labels = []
    for c in cohorts:
        n = next(r["users"] for r in rows if r["cohort_month"] == c)
        labels.append(f"{MONTH[c]}  n={n:,}")
    ax.set_yticks(range(len(cohorts)), labels)
    ax.tick_params(colors=p["ink"], labelsize=12, length=0)
    ax.xaxis.tick_top()
    for s in ax.spines.values():
        s.set_visible(False)
    fig.suptitle("April returns less in every week; newer weeks are still open",
                 x=0.03, y=0.975, ha="left", color=p["ink"], fontsize=13.5, fontweight="bold")
    fig.text(0.03, 0.905, "Share of each 2026 signup cohort active in return week k (%). "
             "Open = week not yet over.", color=p["muted"], fontsize=10.5, ha="left")
    fig.subplots_adjust(left=0.2, right=0.98, top=0.8, bottom=0.03)
    _save(fig, "cohort-heatmap", mode)


def social(c: dict):
    p = PALETTE["light"]
    fig = mix_chart(c, "light", size=(12.8, 6.4), k=1.45, save=False,
                    layout={"title_y": 0.95, "sub_y": 0.84, "top": 0.74, "bottom": 0.2})
    fig.text(0.97, 0.04, "retention-cohort-lab  ·  SQLite + Python  ·  synthetic data",
             ha="right", color=p["muted"], fontsize=15)
    fig.savefig(ASSETS / "social-preview.png", dpi=100, facecolor=p["surface"], metadata={"Software": None})
    plt.close(fig)


def main():
    ASSETS.mkdir(exist_ok=True)
    data = build()
    c = data["comparisons"]["channel_mix"]
    for mode in ("light", "dark"):
        mix_chart(c, mode)
        heatmap(data["heatmap"], mode)
    social(c)
    print("wrote", ", ".join(sorted(p.name for p in ASSETS.iterdir())))


if __name__ == "__main__":
    main()
