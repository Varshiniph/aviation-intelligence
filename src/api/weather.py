"""Historical + forecast weather from Open-Meteo (free, no API key).

Fills the `weather_hourly` table so delays can be joined to actual conditions at the
origin airport.  Usage:

    python -m src.api.weather --start 2025-01-01 --end 2025-12-31          # fetch + store
    python -m src.api.weather --start 2025-01-01 --end 2025-01-31 --airports ORD JFK

Requires outbound internet access.  Docs: https://open-meteo.com/en/docs/historical-weather-api
"""
from __future__ import annotations

import argparse
import sqlite3
import time

import pandas as pd
import requests

from config import DB_PATH, REF_DIR

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
HOURLY_VARS = ["temperature_2m", "precipitation", "snowfall", "wind_speed_10m", "wind_gusts_10m",
               "cloud_cover", "weather_code"]


def classify_weather(code: float, precip: float, snow: float, gust: float) -> str:
    """Collapse a WMO weather code (+ measurements) into a delay-relevant group."""
    if pd.isna(code):
        return "Unknown"
    code = int(code)
    if code in (95, 96, 99):
        return "Thunderstorm"
    if code in (71, 73, 75, 77, 85, 86) or (snow or 0) > 0.1:
        return "Snow"
    if code in (45, 48):
        return "Fog"
    if code in (51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82) or (precip or 0) > 0.5:
        return "Rain"
    if (gust or 0) >= 55:
        return "High wind"
    return "Clear / cloudy"


def fetch_airport(code: str, lat: float, lon: float, start: str, end: str, session=None) -> pd.DataFrame:
    """Hourly weather for one airport (timestamps in UTC)."""
    http = session or requests
    params = {"latitude": lat, "longitude": lon, "start_date": start, "end_date": end,
              "hourly": ",".join(HOURLY_VARS), "timezone": "UTC"}
    resp = http.get(ARCHIVE_URL, params=params, timeout=60)
    resp.raise_for_status()
    h = resp.json()["hourly"]
    df = pd.DataFrame({
        "airport_code": code,
        "obs_time": pd.to_datetime(h["time"]).strftime("%Y-%m-%d %H:%M:%S"),
        "temperature_c": h["temperature_2m"],
        "precipitation_mm": h["precipitation"],
        "snowfall_cm": h["snowfall"],
        "wind_speed_kmh": h["wind_speed_10m"],
        "wind_gust_kmh": h["wind_gusts_10m"],
        "cloud_cover_pct": h["cloud_cover"],
        "weather_code": h["weather_code"],
    })
    df["weather_group"] = [classify_weather(c, p, s, g) for c, p, s, g in
                           zip(df.weather_code, df.precipitation_mm, df.snowfall_cm, df.wind_gust_kmh)]
    return df


def store(df: pd.DataFrame, db_path=DB_PATH) -> int:
    conn = sqlite3.connect(db_path)
    try:
        conn.executemany("DELETE FROM weather_hourly WHERE airport_code = ? AND obs_time = ?",
                         df[["airport_code", "obs_time"]].itertuples(index=False, name=None))
        df.to_sql("weather_hourly", conn, if_exists="append", index=False)
        conn.commit()
    finally:
        conn.close()
    return len(df)


# SQL that links each flight to the weather at its origin during the scheduled departure hour.
# Local scheduled time -> UTC via dim_airport.utc_offset_hours (standard time).
JOIN_SQL = """
SELECT f.flight_id, f.origin, f.dep_delay_min, f.is_dep_delayed,
       w.weather_group, w.precipitation_mm, w.snowfall_cm, w.wind_gust_kmh
FROM fact_flights f
JOIN dim_airport a ON a.airport_code = f.origin
JOIN weather_hourly w
  ON w.airport_code = f.origin
 AND w.obs_time = strftime('%Y-%m-%d %H:00:00', datetime(f.scheduled_dep, printf('%+d hours', -a.utc_offset_hours)))
"""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--start", required=True)
    ap.add_argument("--end", required=True)
    ap.add_argument("--airports", nargs="*", help="airport codes (default: all in data/reference/airports.csv)")
    ap.add_argument("--pause", type=float, default=0.5, help="seconds between requests")
    args = ap.parse_args()

    airports = pd.read_csv(REF_DIR / "airports.csv")
    if args.airports:
        airports = airports[airports.airport_code.isin([a.upper() for a in args.airports])]
    session = requests.Session()
    total = 0
    for r in airports.itertuples():
        try:
            total += store(fetch_airport(r.airport_code, r.latitude, r.longitude, args.start, args.end, session))
            print(f"  {r.airport_code}: ok")
        except requests.RequestException as exc:
            print(f"  {r.airport_code}: FAILED ({exc})")
        time.sleep(args.pause)
    print(f"Stored {total:,} hourly rows in weather_hourly")


if __name__ == "__main__":
    main()
