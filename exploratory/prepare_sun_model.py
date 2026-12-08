"""Exploratory: build inputs for the sun-exposure model (sun_exposure_model.R).

Joins each current photo in the 30-minute analysis input to its sun-exposed BI
from the release classifications and adds solar elevation and hour angle.
Also writes a prediction grid for one mid-season day at the grove.
Not part of the manuscript analysis.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from sun_elevation import ROOT, solar_position  # noqa: E402

OUT_DIR = HERE / "outputs"


def clear_sky_dni(elevation):
    """Clear-sky direct beam irradiance on a surface facing the sun, W/m2.

    Meinel and Meinel (1976) attenuation with Kasten and Young (1989) air mass.
    A monotonic function of elevation. Zero when the sun is below the horizon.
    """
    e = np.asarray(elevation, dtype=float)
    out = np.zeros_like(e)
    up = e > 0
    am = 1 / (np.sin(np.radians(e[up])) + 0.50572 * (e[up] + 6.07995) ** -1.6364)
    out[up] = 1353 * 0.7 ** (am ** 0.678)
    return out


def clear_sky_ghi(elevation):
    """Clear-sky global horizontal irradiance, W/m2 (Haurwitz 1945)."""
    e = np.asarray(elevation, dtype=float)
    sin_e = np.sin(np.radians(np.clip(e, 0.01, 90)))
    return np.where(e > 0, 1098 * sin_e * np.exp(-0.057 / sin_e), 0.0)


def cumulative_energy(timestamps, lat, lon):
    """Clear-sky direct beam energy received since midnight (MJ/m2) and hours
    since sunrise, per timestamp."""
    ts = pd.Series(pd.to_datetime(timestamps)).reset_index(drop=True)
    out = np.empty(len(ts))
    hours = np.empty(len(ts))
    days = ts.dt.normalize()
    for day in days.unique():
        idx = np.where(days == day)[0]
        minutes = pd.Series(pd.date_range(day, periods=1440, freq="1min"))
        elev, _ = solar_position(minutes, np.full(1440, lat), np.full(1440, lon))
        cum = np.cumsum(clear_sky_dni(elev) * 60) / 1e6
        minute_of_day = (ts[idx].dt.hour * 60 + ts[idx].dt.minute).to_numpy()
        out[idx] = cum[minute_of_day]
        sunrise = np.argmax(elev > 0)
        hours[idx] = (minute_of_day - sunrise) / 60
    return out, hours
OUT_DIR.mkdir(exist_ok=True)

a = pd.read_csv(ROOT / "data/analysis_inputs/analysis_30_minute.csv",
                parse_dates=["current_timestamp_recorded"])
c = pd.read_csv(ROOT / "data/release/classifications.csv", na_values="NULL")
dep = pd.read_csv(ROOT / "data/release/deployments.csv", na_values="NULL")

m = a.merge(
    c[["image_filename", "sun_exposed_butterfly_index"]].rename(
        columns={"image_filename": "current_image_filename",
                 "sun_exposed_butterfly_index": "current_sun_exposed_bi"}),
    on="current_image_filename", how="left", validate="one_to_one",
).merge(dep[["deployment_id", "latitude", "longitude"]], on="deployment_id")
assert m.current_sun_exposed_bi.notna().all()
assert (m.current_sun_exposed_bi <= m.current_bi).all()

m["elevation"], m["hour_angle"] = solar_position(
    m.current_timestamp_recorded, m.latitude.to_numpy(), m.longitude.to_numpy())
m["period"] = np.where(m.hour_angle < 0, "morning", "afternoon")
m["dni"] = clear_sky_dni(m.elevation)
m["ghi"] = clear_sky_ghi(m.elevation)
m["cum_energy"] = np.nan
m["hours_since_sunrise"] = np.nan
for dep_id, idx in m.groupby("deployment_id").groups.items():
    r = m.loc[idx]
    m.loc[idx, "cum_energy"], m.loc[idx, "hours_since_sunrise"] = cumulative_energy(
        r.current_timestamp_recorded, r.latitude.iloc[0], r.longitude.iloc[0])
m["clock_hour"] = (m.current_timestamp_recorded.dt.hour
                   + m.current_timestamp_recorded.dt.minute / 60)
cols = ["deployment_id", "deployment_day_id", "observation_order",
        "current_timestamp_recorded", "clock_hour", "current_bi",
        "current_sun_exposed_bi", "maximum_wind_gust_m_s", "mean_temperature_c",
        "elevation", "hour_angle", "period", "dni", "ghi", "cum_energy", "hours_since_sunrise"]
m[cols].to_csv(OUT_DIR / "sun_model_input.csv", index=False)

# Prediction grid: 2024-01-05, roughly mid-season, at the mean grove location.
times = pd.Series(pd.date_range("2024-01-05 07:00", "2024-01-05 17:30", freq="5min"))
lat, lon = m.latitude.mean(), m.longitude.mean()
elev, ha = solar_position(times, np.full(len(times), lat), np.full(len(times), lon))
grid = pd.DataFrame({
    "clock_hour": times.dt.hour + times.dt.minute / 60,
    "elevation": elev, "hour_angle": ha,
    "period": np.where(ha < 0, "morning", "afternoon"),
    "dni": clear_sky_dni(elev), "ghi": clear_sky_ghi(elev),
})
grid["cum_energy"], grid["hours_since_sunrise"] = cumulative_energy(times, lat, lon)
grid[grid.elevation > 0].to_csv(OUT_DIR / "sun_model_grid.csv", index=False)

print(len(m), "photos,", (m.current_sun_exposed_bi > 0).sum(), "with sun")
print(m.groupby("period").agg(n=("current_bi", "size"),
                              sun=("current_sun_exposed_bi", "mean"),
                              elev=("elevation", "mean"), dni=("dni", "mean"),
                              cum_energy=("cum_energy", "mean")).round(2))
print(m[["elevation", "dni", "ghi", "cum_energy", "hours_since_sunrise"]].corr(method="spearman").round(2))
