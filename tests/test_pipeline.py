"""Tests for the pipeline.  Run from the project root:  python -m pytest -q

The module-level fixtures build everything in a temp directory from a small
synthetic sample, so the tests do not depend on (or touch) the real data files.
"""
import sqlite3
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src import clean_data, generate_data, load_db  # noqa: E402
from src.api import weather  # noqa: E402
from src.utils import haversine_miles, load_named_queries  # noqa: E402
from config import SQL_DIR  # noqa: E402


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    d = tmp_path_factory.mktemp("avi")
    # large enough that the queries' minimum-volume filters (e.g. 1,000 departures per airport) are met
    truth = generate_data.generate_truth(n=45000, seed=7)
    raw = generate_data.make_raw(truth, seed=7)
    raw_path, clean_path, rep = d / "raw.csv", d / "clean.csv", d / "dq.json"
    raw.to_csv(raw_path, index=False)
    log = clean_data.clean(raw_path, clean_path, rep)
    clean = pd.read_csv(clean_path)
    db = d / "t.db"
    load_db.build_db(db, clean_path)
    return {"raw": raw, "log": log, "clean": clean, "db": db}


def test_cleaning_removes_problems(built):
    log, raw, clean = built["log"], built["raw"], built["clean"]
    assert log["rows_clean"] < log["rows_raw"] == len(raw)
    assert log["duplicate_rows_removed"] > 0
    assert log["airline_names_standardised"] > 0
    assert clean["airline_code"].str.fullmatch(r"[A-Z0-9]{2}").all()
    assert clean["origin"].str.fullmatch(r"[A-Z]{3}").all()


def test_validation_checks_all_pass(built):
    assert all(built["log"]["validation"].values()), built["log"]["validation"]


def test_cancelled_flights_have_no_delays(built):
    c = built["clean"]
    cancelled = c[c.cancelled == 1]
    assert cancelled["arr_delay_min"].isna().all()
    assert (cancelled["is_delayed"] == 0).all()


def test_delay_flag_matches_threshold(built):
    c = built["clean"]
    done = c[c.is_completed == 1]
    assert ((done.arr_delay_min >= 15).astype(int) == done.is_delayed).all()


def test_causes_sum_to_arrival_delay(built):
    c = built["clean"]
    d = c[c.is_delayed == 1]
    cols = ["carrier_delay", "weather_delay", "nas_delay", "security_delay", "late_aircraft_delay"]
    assert (d[cols].sum(axis=1) == d["arr_delay_min"]).all()


def test_database_integrity(built):
    conn = sqlite3.connect(built["db"])
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    n_db = conn.execute("SELECT COUNT(*) FROM fact_flights").fetchone()[0]
    assert n_db == len(built["clean"])
    for view in ("vw_airline_kpis", "vw_origin_airport_kpis", "vw_route_kpis", "vw_hourly_kpis",
                 "vw_monthly_kpis", "vw_delay_cause_summary", "vw_flights_enriched"):
        assert conn.execute(f"SELECT COUNT(*) FROM {view}").fetchone()[0] > 0
    conn.close()


def test_every_analytical_query_runs_and_returns_rows(built):
    conn = sqlite3.connect(built["db"])
    queries = load_named_queries(SQL_DIR / "analytical_queries.sql")
    assert len(queries) >= 20
    for name, q in queries.items():
        df = pd.read_sql_query(q["sql"], conn)
        assert len(df) > 0, name
    conn.close()


def test_sql_kpis_match_pandas(built):
    conn = sqlite3.connect(built["db"])
    sql_rate = conn.execute(
        "SELECT 100.0*SUM(is_delayed)/SUM(is_completed) FROM fact_flights").fetchone()[0]
    c = built["clean"]
    pandas_rate = 100 * c.is_delayed.sum() / c.is_completed.sum()
    assert sql_rate == pytest.approx(pandas_rate)
    conn.close()


def test_haversine_known_distance():
    # Chicago O'Hare -> Los Angeles is about 1,745 statute miles
    d = float(haversine_miles(41.9742, -87.9073, 33.9416, -118.4085))
    assert 1700 < d < 1790


def test_weather_classification():
    assert weather.classify_weather(95, 0, 0, 0) == "Thunderstorm"
    assert weather.classify_weather(73, 0, 1.0, 0) == "Snow"
    assert weather.classify_weather(45, 0, 0, 0) == "Fog"
    assert weather.classify_weather(61, 2.0, 0, 0) == "Rain"
    assert weather.classify_weather(0, 0, 0, 70) == "High wind"
    assert weather.classify_weather(1, 0, 0, 10) == "Clear / cloudy"


def test_weather_fetch_parses_response():
    class FakeResp:
        def raise_for_status(self): pass
        def json(self):
            return {"hourly": {"time": ["2025-01-01T00:00", "2025-01-01T01:00"],
                               "temperature_2m": [1.0, 0.5], "precipitation": [0.0, 1.2],
                               "snowfall": [0.0, 0.0], "wind_speed_10m": [10, 12],
                               "wind_gusts_10m": [20, 25], "cloud_cover": [50, 90],
                               "weather_code": [1, 61]}}

    class FakeSession:
        def get(self, *a, **k): return FakeResp()

    df = weather.fetch_airport("ORD", 41.97, -87.9, "2025-01-01", "2025-01-01", FakeSession())
    assert list(df.weather_group) == ["Clear / cloudy", "Rain"]
    assert df.obs_time.iloc[0] == "2025-01-01 00:00:00"
