"""Export star-schema CSVs for Power BI (Get Data -> Text/CSV, or use the SQLite ODBC driver).

Files written to powerbi/exports/:
    fact_flights.csv      one row per flight (lean column set)
    dim_airline.csv, dim_airport.csv, dim_date.csv
    delay_causes_long.csv one row per flight x cause (for a cause breakdown visual)
    airport_summary.csv   pre-aggregated, includes lat/long for map visuals
"""
from __future__ import annotations

import sqlite3

import pandas as pd

from config import DB_PATH, POWERBI_DIR

FACT_COLUMNS = [
    "flight_id", "flight_date", "airline_code", "flight_number", "origin", "destination", "route",
    "distance_miles", "distance_band", "dep_hour", "time_of_day", "dep_delay_min", "arr_delay_min",
    "cancelled", "cancellation_reason", "diverted", "carrier_delay", "weather_delay", "nas_delay",
    "security_delay", "late_aircraft_delay", "flight_status", "is_completed", "is_delayed",
    "is_on_time", "is_dep_delayed", "delay_bucket", "primary_delay_cause",
]

CAUSES = {"carrier_delay": "Carrier", "weather_delay": "Weather", "nas_delay": "NAS / Air Traffic",
          "security_delay": "Security", "late_aircraft_delay": "Late Aircraft"}


def export() -> dict[str, int]:
    POWERBI_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    written: dict[str, int] = {}
    try:
        fact = pd.read_sql_query(f"SELECT {', '.join(FACT_COLUMNS)} FROM fact_flights", conn)
        tables = {
            "fact_flights": fact,
            "dim_airline": pd.read_sql_query("SELECT * FROM dim_airline", conn),
            "dim_airport": pd.read_sql_query("SELECT * FROM dim_airport", conn),
            "dim_date": pd.read_sql_query("SELECT * FROM dim_date", conn),
            "airport_summary": pd.read_sql_query("SELECT * FROM vw_origin_airport_kpis", conn),
        }
    finally:
        conn.close()

    long = (fact.loc[fact["is_delayed"] == 1, ["flight_id", "flight_date", "airline_code", "origin", *CAUSES]]
            .melt(id_vars=["flight_id", "flight_date", "airline_code", "origin"],
                  var_name="cause_col", value_name="delay_minutes"))
    long = long[long["delay_minutes"] > 0].copy()
    long["cause"] = long["cause_col"].map(CAUSES)
    tables["delay_causes_long"] = long.drop(columns="cause_col")

    for name, df in tables.items():
        df.to_csv(POWERBI_DIR / f"{name}.csv", index=False)
        written[name] = len(df)
    return written


if __name__ == "__main__":
    for k, v in export().items():
        print(f"{k:20s} {v:>9,} rows")
    print(f"Exports -> {POWERBI_DIR}")
