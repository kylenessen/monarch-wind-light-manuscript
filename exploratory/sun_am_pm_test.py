"""Exploratory: are monarchs in sun more in the morning than sun angle predicts?

Null hypothesis: sun-exposed BI depends on sun elevation alone, so morning and
afternoon photos at the same elevation have the same expected value.

The sun's path is symmetric around solar noon, so a time x minutes before
solar noon has the same elevation as x minutes after it on the same day. For
each deployment-day, photos are binned by absolute hour angle (30-minute
bins). Only bins with both a morning and an afternoon photo are kept. The
day's morning and afternoon means are taken over those matched bins, so both
halves see the same set of sun elevations. The paired difference (morning
minus afternoon) is tested across deployment-days, and again with one value
per deployment to avoid treating consecutive days as independent.

Run with: uv run --with scipy python exploratory/sun_am_pm_test.py
Not part of the manuscript analysis.
"""

import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from sun_elevation import ROOT, solar_position  # noqa: E402

OUT = HERE / "sun_am_pm_test.png"
HA_BIN_DEG = 7.5  # 30 minutes of hour angle
MIN_MATCHED_BINS = 3

d = pd.read_csv(ROOT / "data/release/classifications.csv", na_values="NULL",
                parse_dates=["timestamp"])
dep = pd.read_csv(ROOT / "data/release/deployments.csv", na_values="NULL")
d = d.merge(dep[["deployment_id", "latitude", "longitude"]], on="deployment_id")
d["elevation"], d["hour_angle"] = solar_position(
    d.timestamp, d.latitude.to_numpy(), d.longitude.to_numpy())
d = d[d.elevation > 0].copy()
d["day"] = d.timestamp.dt.date
d["half"] = np.where(d.hour_angle < 0, "am", "pm")
d["ha_bin"] = (d.hour_angle.abs() // HA_BIN_DEG).astype(int)

# Mean per deployment-day, half and mirrored hour-angle bin.
b = (d.groupby(["deployment_id", "day", "ha_bin", "half"])
     .agg(sun_bi=("sun_exposed_butterfly_index", "mean"),
          elev=("elevation", "mean"))
     .unstack("half")
     .dropna())
b.columns = [f"{v}_{h}" for v, h in b.columns]

days = (b.groupby(["deployment_id", "day"])
        .agg(n_bins=("sun_bi_am", "size"),
             am=("sun_bi_am", "mean"), pm=("sun_bi_pm", "mean"),
             elev_am=("elev_am", "mean"), elev_pm=("elev_pm", "mean"))
        .reset_index())
days = days[days.n_bins >= MIN_MATCHED_BINS].copy()
days["diff"] = days.am - days.pm
informative = days[(days.am > 0) | (days.pm > 0)]

print(f"Deployment-days with >= {MIN_MATCHED_BINS} matched bins: {len(days)}")
print(f"  with any sun-exposed BI: {len(informative)}")
print(f"  mean elevation of matched photos, am {days.elev_am.mean():.2f} deg, "
      f"pm {days.elev_pm.mean():.2f} deg")
n_am = (informative["diff"] > 0).sum()
n_pm = (informative["diff"] < 0).sum()
n_tie = (informative["diff"] == 0).sum()
print(f"  morning higher {n_am}, afternoon higher {n_pm}, tied {n_tie}")
print(f"  mean am {days.am.mean():.2f}, mean pm {days.pm.mean():.2f}, "
      f"median diff (informative days) {informative['diff'].median():.2f}")

w = stats.wilcoxon(informative.am, informative.pm)
s = stats.binomtest(n_am, n_am + n_pm)
print(f"Day level Wilcoxon signed-rank: W = {w.statistic:.0f}, p = {w.pvalue:.2g}")
print(f"Day level sign test: p = {s.pvalue:.2g}")

dep_level = (informative.groupby("deployment_id")
             .agg(days=("diff", "size"), am=("am", "mean"), pm=("pm", "mean"))
             .reset_index())
dep_level["diff"] = dep_level.am - dep_level.pm
print(dep_level.round(2).to_string(index=False))
k_am = (dep_level["diff"] > 0).sum()
k_pm = (dep_level["diff"] < 0).sum()
wd = stats.wilcoxon(dep_level.am, dep_level.pm)
sd = stats.binomtest(k_am, k_am + k_pm)
print(f"Deployment level: morning higher {k_am} of {k_am + k_pm}, "
      f"Wilcoxon p = {wd.pvalue:.2g}, sign test p = {sd.pvalue:.2g}")

# Figure: morning and afternoon means per deployment, at matched sun elevations.
dl = dep_level.sort_values("am").reset_index(drop=True)
fig, ax = plt.subplots(figsize=(6, 4))
am_c, pm_c = "#d98a1c", "#3a6ea5"
for i, r in dl.iterrows():
    ax.plot([r.pm, r.am], [i, i], color="#bbbbbb", lw=2, zorder=1)
ax.scatter(dl.am, dl.index, color=am_c, s=45, zorder=2, label="Morning")
ax.scatter(dl.pm, dl.index, color=pm_c, s=45, zorder=2, label="Afternoon")
ax.set_yticks(dl.index)
ax.set_yticklabels([f"{r.deployment_id} ({r.days} d)" for r in dl.itertuples()])
ax.set_xscale("symlog", linthresh=1)
ax.set_xlim(-0.1, 40)
ax.set_xticks([0, 1, 3, 10, 30])
ax.set_xticklabels(["0", "1", "3", "10", "30"])
ax.set_xlabel("Sun-exposed BI per photo, same sun elevations both halves")
ax.legend(frameon=False, loc="lower right")
ax.set_title(
    f"Morning higher at {k_am} of {k_am + k_pm} deployments (Wilcoxon p = {wd.pvalue:.2f})\n"
    f"and on {n_am} of {n_am + n_pm} deployment-days (Wilcoxon p = {w.pvalue:.4f})",
    fontsize=9, loc="left",
)
ax.spines[["top", "right", "left"]].set_visible(False)
ax.tick_params(axis="y", length=0)
fig.tight_layout()
fig.savefig(OUT, dpi=200)
