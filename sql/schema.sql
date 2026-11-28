-- ============================================================================
-- Aviation Intelligence - star schema (SQLite dialect, plain SQL otherwise)
--   dim_airline, dim_airport, dim_date  ->  fact_flights   (+ weather_hourly)
-- Port to PostgreSQL / SQL Server by swapping TEXT->VARCHAR/DATE and
-- INTEGER->INT/SMALLINT; nothing else is engine-specific.
-- ============================================================================
PRAGMA foreign_keys = ON;

DROP VIEW  IF EXISTS vw_flights_enriched;
DROP TABLE IF EXISTS weather_hourly;
DROP TABLE IF EXISTS fact_flights;
DROP TABLE IF EXISTS dim_date;
DROP TABLE IF EXISTS dim_airport;
DROP TABLE IF EXISTS dim_airline;

CREATE TABLE dim_airline (
    airline_code  TEXT PRIMARY KEY,
    airline_name  TEXT NOT NULL,
    airline_type  TEXT
);

CREATE TABLE dim_airport (
    airport_code      TEXT PRIMARY KEY,
    airport_name      TEXT NOT NULL,
    city              TEXT,
    state             TEXT,
    latitude          REAL,
    longitude         REAL,
    utc_offset_hours  INTEGER
);

CREATE TABLE dim_date (
    date_key      TEXT PRIMARY KEY,          -- 'YYYY-MM-DD'
    year          INTEGER NOT NULL,
    quarter       INTEGER NOT NULL,
    month         INTEGER NOT NULL,
    month_name    TEXT    NOT NULL,
    week_of_year  INTEGER,
    day_of_month  INTEGER NOT NULL,
    day_of_week   INTEGER NOT NULL,          -- 0 = Monday
    day_name      TEXT    NOT NULL,
    is_weekend    INTEGER NOT NULL CHECK (is_weekend IN (0, 1)),
    season        TEXT    NOT NULL
);

CREATE TABLE fact_flights (
    flight_id            INTEGER PRIMARY KEY,
    flight_date          TEXT    NOT NULL REFERENCES dim_date (date_key),
    airline_code         TEXT    NOT NULL REFERENCES dim_airline (airline_code),
    flight_number        INTEGER,
    tail_number          TEXT,
    origin               TEXT    NOT NULL REFERENCES dim_airport (airport_code),
    destination          TEXT    NOT NULL REFERENCES dim_airport (airport_code),
    route                TEXT    NOT NULL,
    distance_miles       INTEGER,
    distance_band        TEXT,
    scheduled_dep        TEXT,
    actual_dep           TEXT,
    scheduled_arr        TEXT,
    actual_arr           TEXT,
    dep_hour             INTEGER CHECK (dep_hour BETWEEN 0 AND 23),
    time_of_day          TEXT,
    dep_delay_min        REAL,
    arr_delay_min        REAL,
    air_time_min         REAL,
    cancelled            INTEGER NOT NULL CHECK (cancelled IN (0, 1)),
    cancellation_code    TEXT,
    cancellation_reason  TEXT,
    diverted             INTEGER NOT NULL CHECK (diverted IN (0, 1)),
    carrier_delay        INTEGER,
    weather_delay        INTEGER,
    nas_delay            INTEGER,
    security_delay       INTEGER,
    late_aircraft_delay  INTEGER,
    flight_status        TEXT,
    is_completed         INTEGER NOT NULL,
    is_delayed           INTEGER NOT NULL,    -- arrived 15+ min late
    is_on_time           INTEGER NOT NULL,    -- completed and arrived < 15 min late
    is_dep_delayed       INTEGER NOT NULL,    -- departed 15+ min late
    delay_bucket         TEXT,
    primary_delay_cause  TEXT
);

-- Filled by src/api/weather.py (optional advanced feature)
CREATE TABLE weather_hourly (
    airport_code    TEXT NOT NULL REFERENCES dim_airport (airport_code),
    obs_time        TEXT NOT NULL,            -- 'YYYY-MM-DD HH:00:00' UTC
    temperature_c   REAL,
    precipitation_mm REAL,
    snowfall_cm     REAL,
    wind_speed_kmh  REAL,
    wind_gust_kmh   REAL,
    cloud_cover_pct REAL,
    weather_code    INTEGER,
    weather_group   TEXT,
    PRIMARY KEY (airport_code, obs_time)
);
