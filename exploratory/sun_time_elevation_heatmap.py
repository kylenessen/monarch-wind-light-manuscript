"""Exploratory: sun-exposed BI by time of day and solar elevation together.

Each cell is a 30-minute by 3-degree bin. Color is mean sun-exposed BI per
photo. Cells with fewer than MIN_PHOTOS photos are left blank. Reuses the
solar position code in sun_elevation.py. Not part of the manuscript analysis.
"""

import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from sun_elevation import ROOT, solar_position  # noqa: E402

OUT = HERE / "sun_time_elevation_heatmap.png"
MIN_PHOTOS = 10
T_STEP, E_STEP = 0.5, 3

d = pd.read_csv(ROOT / "data/release/classifications.csv", na_values="NULL",
                parse_dates=["timestamp"])
dep = pd.read_csv(ROOT / "data/release/deployments.csv", na_values="NULL")
d = d.merge(dep[["deployment_id", "latitude", "longitude"]], on="deployment_id")
d["elevation"], d["hour_angle"] = solar_position(
    d.timestamp, d.latitude.to_numpy(), d.longitude.to_numpy())
d = d[d.elevation > 0].copy()
d["tod"] = d.timestamp.dt.hour + d.timestamp.dt.minute / 60
d["t_bin"] = (d.tod // T_STEP) * T_STEP
d["e_bin"] = (d.elevation // E_STEP) * E_STEP

g = d.groupby(["e_bin", "t_bin"]).agg(
    n=("image_filename", "size"), bi=("sun_exposed_butterfly_index", "mean"))
g.loc[g.n < MIN_PHOTOS, "bi"] = np.nan
t_edges = np.arange(6.5, 18.0 + T_STEP, T_STEP)
e_edges = np.arange(0, 42 + E_STEP, E_STEP)
grid = (g.bi.unstack("t_bin")
        .reindex(index=e_edges[:-1], columns=t_edges[:-1]))

fig, ax = plt.subplots(figsize=(7.5, 4.2))
cmap = plt.get_cmap("YlOrRd").copy()
cmap.set_bad("#f2f2f2")
mesh = ax.pcolormesh(t_edges, e_edges, np.ma.masked_invalid(grid.to_numpy()),
                     cmap=cmap, vmin=0, edgecolors="white", linewidth=0.3)
cb = fig.colorbar(mesh, ax=ax, pad=0.02)
cb.set_label("Sun-exposed BI per photo")
cb.outline.set_visible(False)

ax.axvline(12, color="#555555", lw=0.8, ls="--")
ax.text(12.1, 40.5, "≈ solar noon", fontsize=8, color="#555555", va="top")
ax.set_xticks(range(7, 19))
ax.set_xticklabels([f"{h:02d}:00" for h in range(7, 19)], rotation=45)
ax.set_xlim(6.5, 18)
ax.set_ylim(0, 42)
ax.set_xlabel("Time of day")
ax.set_ylabel("Sun elevation (degrees)")
for s in ax.spines.values():
    s.set_visible(False)
fig.tight_layout()
fig.savefig(OUT, dpi=200)
print(grid.round(1).to_string())
