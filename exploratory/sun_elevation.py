"""Exploratory: sun-exposed monarch counts against solar elevation.

Splits photos into morning and afternoon (before and after local solar noon)
so the two halves of the day can be compared at the same sun height.
Solar position follows the NOAA solar calculator equations. Camera clocks
are treated as PST (UTC-8). All deployments began after DST ended on
2023-11-05. Not part of the manuscript analysis.
"""

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(__file__).resolve().parent / "sun_elevation.png"
UTC_OFFSET_H = -8


def solar_position(ts_local, lat, lon):
    """Return solar elevation (deg) and hour angle (deg, negative before noon)."""
    ts_utc = ts_local - pd.Timedelta(hours=UTC_OFFSET_H)
    jd = ts_utc.map(pd.Timestamp.to_julian_date).to_numpy()
    jc = (jd - 2451545.0) / 36525.0

    l0 = np.mod(280.46646 + jc * (36000.76983 + jc * 0.0003032), 360)
    m = 357.52911 + jc * (35999.05029 - 0.0001537 * jc)
    e = 0.016708634 - jc * (0.000042037 + 0.0000001267 * jc)
    mr = np.radians(m)
    c = (np.sin(mr) * (1.914602 - jc * (0.004817 + 0.000014 * jc))
         + np.sin(2 * mr) * (0.019993 - 0.000101 * jc)
         + np.sin(3 * mr) * 0.000289)
    true_long = l0 + c
    omega = 125.04 - 1934.136 * jc
    app_long = true_long - 0.00569 - 0.00478 * np.sin(np.radians(omega))
    obliq0 = 23 + (26 + (21.448 - jc * (46.815 + jc * (0.00059 - jc * 0.001813))) / 60) / 60
    obliq = obliq0 + 0.00256 * np.cos(np.radians(omega))
    decl = np.degrees(np.arcsin(np.sin(np.radians(obliq)) * np.sin(np.radians(app_long))))

    y = np.tan(np.radians(obliq / 2)) ** 2
    l0r = np.radians(l0)
    eot = 4 * np.degrees(
        y * np.sin(2 * l0r) - 2 * e * np.sin(mr)
        + 4 * e * y * np.sin(mr) * np.cos(2 * l0r)
        - 0.5 * y * y * np.sin(4 * l0r) - 1.25 * e * e * np.sin(2 * mr)
    )  # minutes

    minutes_utc = (ts_utc.dt.hour * 60 + ts_utc.dt.minute + ts_utc.dt.second / 60).to_numpy()
    true_solar_min = np.mod(minutes_utc + eot + 4 * lon, 1440)
    hour_angle = true_solar_min / 4 - 180

    latr, declr, har = np.radians(lat), np.radians(decl), np.radians(hour_angle)
    cos_zen = np.sin(latr) * np.sin(declr) + np.cos(latr) * np.cos(declr) * np.cos(har)
    elevation = 90 - np.degrees(np.arccos(np.clip(cos_zen, -1, 1)))
    return elevation, hour_angle



def main():
    d = pd.read_csv(
        ROOT / "data/release/classifications.csv",
        na_values="NULL",
        parse_dates=["timestamp"],
    )
    dep = pd.read_csv(ROOT / "data/release/deployments.csv", na_values="NULL")
    d = d.merge(dep[["deployment_id", "latitude", "longitude"]], on="deployment_id")

    d["elevation"], d["hour_angle"] = solar_position(
        d.timestamp, d.latitude.to_numpy(), d.longitude.to_numpy()
    )
    d = d[d.elevation > 0].copy()
    d["half"] = np.where(d.hour_angle < 0, "Morning", "Afternoon")

    step = 5
    d["elev_bin"] = (d.elevation // step) * step
    g = (
        d.groupby(["half", "elev_bin"])
        .agg(photos=("image_filename", "size"),
             sun_bi_per_photo=("sun_exposed_butterfly_index", "mean"))
        .reset_index()
    )
    g = g[g.photos >= 20]

    colors = {"Morning": "#d98a1c", "Afternoon": "#3a6ea5"}
    fig, ax = plt.subplots(figsize=(7, 3.8))
    for half in ("Morning", "Afternoon"):
        s = g[g.half == half]
        x = s.elev_bin + step / 2
        ax.plot(x, s.sun_bi_per_photo, "o-", color=colors[half], lw=2, ms=5)
        last = s.iloc[s.elev_bin.argmax()]
        ax.text(last.elev_bin + step / 2 + 0.6, last.sun_bi_per_photo, half,
                color=colors[half], va="center", fontsize=10)
    ax.set_xlabel("Sun elevation (degrees above horizon)")
    ax.set_ylabel("Sun-exposed BI per photo")
    ax.set_xlim(0, 42)
    ax.set_ylim(bottom=0)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(OUT, dpi=200)

    print(g.pivot(index="elev_bin", columns="half", values=["photos", "sun_bi_per_photo"]).round(2))
    print("max elevation", d.elevation.max().round(1))
    noon = d.loc[d.hour_angle.abs().idxmin()]
    print("example near solar noon:", noon.timestamp, round(noon.hour_angle, 2))


if __name__ == "__main__":
    main()
