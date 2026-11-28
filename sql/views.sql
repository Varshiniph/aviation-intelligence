-- ============================================================================
-- Reporting views.  Power BI (or any BI tool) can connect straight to these.
--
-- KPI definitions (US DOT convention):
--   completed       = not cancelled and not diverted
--   delayed         = completed flight that arrived 15+ minutes late
--   on_time_pct     = on-time flights / completed flights
--   delay_rate_pct  = delayed flights  / completed flights
--   cancel_rate_pct = cancelled flights / all scheduled flights
-- ============================================================================
DROP VIEW IF EXISTS vw_flights_enriched;
DROP VIEW IF EXISTS vw_airline_kpis;
DROP VIEW IF EXISTS vw_origin_airport_kpis;
DROP VIEW IF EXISTS vw_route_kpis;
DROP VIEW IF EXISTS vw_hourly_kpis;
DROP VIEW IF EXISTS vw_monthly_kpis;
DROP VIEW IF EXISTS vw_delay_cause_summary;

CREATE VIEW vw_flights_enriched AS
SELECT f.*,
       a.airline_name, a.airline_type,
       o.airport_name AS origin_name, o.city AS origin_city, o.state AS origin_state,
       o.latitude AS origin_lat, o.longitude AS origin_lon,
       d.airport_name AS dest_name,   d.city AS dest_city,   d.state AS dest_state,
       dt.year, dt.quarter, dt.month, dt.month_name, dt.day_of_week, dt.day_name,
       dt.is_weekend, dt.season
FROM fact_flights f
JOIN dim_airline a ON a.airline_code = f.airline_code
JOIN dim_airport o ON o.airport_code = f.origin
JOIN dim_airport d ON d.airport_code = f.destination
JOIN dim_date   dt ON dt.date_key    = f.flight_date;

CREATE VIEW vw_airline_kpis AS
SELECT a.airline_code, a.airline_name, a.airline_type,
       COUNT(*)                                                         AS total_flights,
       SUM(f.is_completed)                                              AS completed_flights,
       SUM(f.is_delayed)                                                AS delayed_flights,
       SUM(f.cancelled)                                                 AS cancelled_flights,
       ROUND(100.0 * SUM(f.is_on_time) / NULLIF(SUM(f.is_completed), 0), 2) AS on_time_pct,
       ROUND(100.0 * SUM(f.is_delayed) / NULLIF(SUM(f.is_completed), 0), 2) AS delay_rate_pct,
       ROUND(100.0 * SUM(f.cancelled) / COUNT(*), 2)                    AS cancel_rate_pct,
       ROUND(AVG(f.arr_delay_min), 2)                                   AS avg_arr_delay_min,
       ROUND(AVG(f.dep_delay_min), 2)                                   AS avg_dep_delay_min
FROM fact_flights f
JOIN dim_airline a ON a.airline_code = f.airline_code
GROUP BY a.airline_code, a.airline_name, a.airline_type;

CREATE VIEW vw_origin_airport_kpis AS
SELECT o.airport_code, o.airport_name, o.city, o.state, o.latitude, o.longitude,
       COUNT(*)                                                              AS scheduled_departures,
       ROUND(100.0 * SUM(f.is_dep_delayed) / NULLIF(SUM(1 - f.cancelled), 0), 2) AS dep_delay_rate_pct,
       ROUND(100.0 * SUM(f.cancelled) / COUNT(*), 2)                         AS cancel_rate_pct,
       ROUND(AVG(f.dep_delay_min), 2)                                        AS avg_dep_delay_min
FROM fact_flights f
JOIN dim_airport o ON o.airport_code = f.origin
GROUP BY o.airport_code, o.airport_name, o.city, o.state, o.latitude, o.longitude;

CREATE VIEW vw_route_kpis AS
SELECT f.route, f.origin, f.destination, MAX(f.distance_miles) AS distance_miles,
       COUNT(*)                                                         AS flights,
       ROUND(100.0 * SUM(f.is_delayed) / NULLIF(SUM(f.is_completed), 0), 2) AS delay_rate_pct,
       ROUND(100.0 * SUM(f.cancelled) / COUNT(*), 2)                    AS cancel_rate_pct,
       ROUND(AVG(f.arr_delay_min), 2)                                   AS avg_arr_delay_min
FROM fact_flights f
GROUP BY f.route, f.origin, f.destination;

CREATE VIEW vw_hourly_kpis AS
SELECT f.dep_hour,
       COUNT(*)                                                         AS flights,
       ROUND(100.0 * SUM(f.is_delayed) / NULLIF(SUM(f.is_completed), 0), 2) AS delay_rate_pct,
       ROUND(AVG(f.dep_delay_min), 2)                                   AS avg_dep_delay_min,
       ROUND(100.0 * SUM(f.cancelled) / COUNT(*), 2)                    AS cancel_rate_pct
FROM fact_flights f
GROUP BY f.dep_hour;

CREATE VIEW vw_monthly_kpis AS
SELECT d.year, d.month, d.month_name, d.season,
       COUNT(*)                                                         AS flights,
       ROUND(100.0 * SUM(f.is_delayed) / NULLIF(SUM(f.is_completed), 0), 2) AS delay_rate_pct,
       ROUND(AVG(f.dep_delay_min), 2)                                   AS avg_dep_delay_min,
       ROUND(100.0 * SUM(f.cancelled) / COUNT(*), 2)                    AS cancel_rate_pct
FROM fact_flights f
JOIN dim_date d ON d.date_key = f.flight_date
GROUP BY d.year, d.month, d.month_name, d.season;

CREATE VIEW vw_delay_cause_summary AS
SELECT cause, delay_minutes, flights_affected,
       ROUND(100.0 * delay_minutes / SUM(delay_minutes) OVER (), 2) AS pct_of_delay_minutes
FROM (
    SELECT 'Carrier'           AS cause, SUM(carrier_delay)        AS delay_minutes, SUM(carrier_delay > 0)        AS flights_affected FROM fact_flights
    UNION ALL
    SELECT 'Weather',                    SUM(weather_delay),                         SUM(weather_delay > 0)          FROM fact_flights
    UNION ALL
    SELECT 'NAS / Air Traffic',          SUM(nas_delay),                             SUM(nas_delay > 0)              FROM fact_flights
    UNION ALL
    SELECT 'Security',                   SUM(security_delay),                        SUM(security_delay > 0)         FROM fact_flights
    UNION ALL
    SELECT 'Late Aircraft',              SUM(late_aircraft_delay),                   SUM(late_aircraft_delay > 0)    FROM fact_flights
);
