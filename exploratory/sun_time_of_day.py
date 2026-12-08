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
)
g["sun_bi_per_photo"] = g.sun_bi / g.photos

fig, ax = plt.subplots(figsize=(7, 3.5))
ax.bar(g.index + 0.25, g.sun_bi_per_photo, width=0.45, color="#d98a1c")
ax.set_ylabel("Sun-exposed BI per photo")
ax.set_xlabel("Time of day")
ax.set_xticks(range(6, 19))
ax.set_xticklabels([f"{h:02d}:00" for h in range(6, 19)], rotation=45)
ax.set_xlim(6, 18)
ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout()
fig.savefig(OUT, dpi=200)
print(g.round(2).to_string())
