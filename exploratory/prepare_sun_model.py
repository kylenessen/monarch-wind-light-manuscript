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
m["clock_hour"] = (m.current_timestamp_recorded.dt.hour
                   + m.current_timestamp_recorded.dt.minute / 60)
cols = ["deployment_id", "deployment_day_id", "observation_order",
        "current_timestamp_recorded", "clock_hour", "current_bi",
        "current_sun_exposed_bi", "maximum_wind_gust_m_s", "mean_temperature_c",
        "elevation", "hour_angle", "period"]
m[cols].to_csv(OUT_DIR / "sun_model_input.csv", index=False)

# Prediction grid: 2024-01-05, roughly mid-season, at the mean grove location.
times = pd.Series(pd.date_range("2024-01-05 07:00", "2024-01-05 17:30", freq="5min"))
lat, lon = m.latitude.mean(), m.longitude.mean()
elev, ha = solar_position(times, np.full(len(times), lat), np.full(len(times), lon))
grid = pd.DataFrame({
    "clock_hour": times.dt.hour + times.dt.minute / 60,
    "elevation": elev, "hour_angle": ha,
    "period": np.where(ha < 0, "morning", "afternoon"),
})
grid[grid.elevation > 0].to_csv(OUT_DIR / "sun_model_grid.csv", index=False)

print(len(m), "photos,", (m.current_sun_exposed_bi > 0).sum(), "with sun")
print(m.groupby("period").agg(n=("current_bi", "size"),
                              sun=("current_sun_exposed_bi", "mean"),
                              elev=("elevation", "mean")).round(2))
