"""Build the SQLite database: schema -> dimensions -> fact table -> indexes -> views."""
from __future__ import annotations

import sqlite3

import pandas as pd

from config import CLEAN_FILE, DB_PATH, REF_DIR, SQL_DIR
from src.utils import SEASON_BY_MONTH


def build_dim_date(start: str, end: str) -> pd.DataFrame:
    days = pd.date_range(start, end, freq="D")
    return pd.DataFrame({
        "date_key": days.strftime("%Y-%m-%d"),
        "year": days.year,
        "quarter": days.quarter,
        "month": days.month,
        "month_name": days.month_name(),
        "week_of_year": days.isocalendar().week.astype(int).to_numpy(),
        "day_of_month": days.day,
        "day_of_week": days.dayofweek,
        "day_name": days.day_name(),
        "is_weekend": (days.dayofweek >= 5).astype(int),
        "season": [SEASON_BY_MONTH[m] for m in days.month],
    })


def build_db(db_path=DB_PATH, clean_path=CLEAN_FILE) -> dict[str, int]:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()

    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript((SQL_DIR / "schema.sql").read_text(encoding="utf-8"))

        pd.read_csv(REF_DIR / "airlines.csv").to_sql("dim_airline", conn, if_exists="append", index=False)
        pd.read_csv(REF_DIR / "airports.csv").to_sql("dim_airport", conn, if_exists="append", index=False)

        fact = pd.read_csv(clean_path)
        build_dim_date(fact["flight_date"].min(), fact["flight_date"].max()) \
            .to_sql("dim_date", conn, if_exists="append", index=False)
        fact.to_sql("fact_flights", conn, if_exists="append", index=False, chunksize=20_000)

        conn.executescript((SQL_DIR / "indexes.sql").read_text(encoding="utf-8"))
        conn.executescript((SQL_DIR / "views.sql").read_text(encoding="utf-8"))
        conn.execute("ANALYZE")
        conn.commit()

        violations = conn.execute("PRAGMA foreign_key_check").fetchall()
        if violations:
            raise RuntimeError(f"{len(violations)} foreign-key violations, e.g. {violations[:3]}")

        counts = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                  for t in ["dim_airline", "dim_airport", "dim_date", "fact_flights", "weather_hourly"]}
    finally:
        conn.close()
    return counts


if __name__ == "__main__":
    for table, n in build_db().items():
        print(f"{table:15s} {n:>9,}")
    print(f"Database written to {DB_PATH}")
