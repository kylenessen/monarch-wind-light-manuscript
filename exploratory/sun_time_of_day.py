"""Exploratory: when during the day are monarchs observed in direct sun?

Uses the first-season image classifications in data/release/classifications.csv.
Not part of the manuscript analysis.
"""

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(__file__).resolve().parent / "sun_time_of_day.png"

d = pd.read_csv(
    ROOT / "data/release/classifications.csv",
    na_values="NULL",
    parse_dates=["timestamp"],
)
# Drop the lone midnight record and keep daytime photos.
d = d[d.timestamp.dt.hour.between(6, 17)].copy()
d["tod"] = d.timestamp.dt.hour + (d.timestamp.dt.minute // 30) * 0.5

g = d.groupby("tod").agg(
    photos=("image_filename", "size"),
    sun_bi=("sun_exposed_butterfly_index", "sum"),
    total_bi=("butterfly_index", "sum"),
    sun_photos=("sun_exposed_butterfly_index", lambda s: (s > 0).sum()),
)
g["sun_bi_per_photo"] = g.sun_bi / g.photos
g["pct_bi_in_sun"] = 100 * g.sun_bi / g.total_bi
g["pct_photos_with_sun"] = 100 * g.sun_photos / g.photos

# Cumulative share of all sun-exposed BI by time of day.
cum = 100 * g.sun_bi.cumsum() / g.sun_bi.sum()
half = cum[cum >= 50].index[0]

ink, accent, muted = "#2b2b2b", "#d98a1c", "#8a8a8a"
fig, axes = plt.subplots(3, 1, figsize=(7, 8.5), sharex=True)
w = 0.45

ax = axes[0]
ax.bar(g.index + 0.25, g.sun_bi_per_photo, width=w, color=accent)
ax.set_ylabel("Sun-exposed BI\nper photo")
ax.set_title(
    "A. Monarchs in direct sun, mean sun-exposed BI per classified photo",
    loc="left", fontsize=10, color=ink,
)
ax2 = ax.twinx()
ax2.step(g.index, g.photos, where="post", color=muted, lw=1)
ax2.set_ylabel("Photos classified", color=muted)
ax2.tick_params(axis="y", colors=muted)
ax2.set_ylim(0, g.photos.max() * 1.6)
for s in ("top",):
    ax.spines[s].set_visible(False)
    ax2.spines[s].set_visible(False)

ax = axes[1]
ax.bar(g.index + 0.25, g.pct_bi_in_sun, width=w, color=accent)
ax.plot(g.index + 0.25, g.pct_photos_with_sun, "o-", color=ink, ms=3, lw=1,
        label="% of photos with any sun-exposed cell")
ax.set_ylabel("Percent")
ax.set_title("B. Share of total BI in sun (bars) and of photos with any sun",
             loc="left", fontsize=10, color=ink)
ax.legend(frameon=False, fontsize=8, loc="upper right")
ax.set_ylim(0, 50)
ax.spines[["top", "right"]].set_visible(False)

ax = axes[2]
ax.plot(g.index + 0.5, cum, color=accent, lw=2, drawstyle="default")
ax.axhline(50, color=muted, lw=0.8, ls="--")
ax.axvline(half + 0.5, color=muted, lw=0.8, ls="--")
ax.text(half + 0.6, 8, f"Half of all sun-exposed BI\nrecorded by {int(half + 0.5):02d}:{int((half + 0.5) % 1 * 60):02d}",
        fontsize=8, color=ink)
ax.set_ylabel("Cumulative %\nof sun-exposed BI")
ax.set_ylim(0, 102)
ax.set_title("C. Cumulative distribution through the day", loc="left",
             fontsize=10, color=ink)
ax.spines[["top", "right"]].set_visible(False)
ax.set_xticks(range(6, 19))
ax.set_xticklabels([f"{h:02d}:00" for h in range(6, 19)], rotation=45)
ax.set_xlim(6, 18)
ax.set_xlabel("Time of day (camera clock, PST, 30-minute bins)")

n_dep = d.loc[d.sun_exposed_butterfly_index > 0, "deployment_id"].nunique()
fig.suptitle(
    f"When are monarchs in direct sunlight? {len(d):,} classified photos, "
    f"{(d.sun_exposed_butterfly_index > 0).sum():,} with sun, {n_dep} deployments",
    fontsize=10.5, x=0.01, ha="left",
)
fig.tight_layout()
fig.savefig(OUT, dpi=200)
print(g.round(2).to_string())
print(f"50% of sun-exposed BI by bin starting {half}")
