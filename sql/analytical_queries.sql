-- ============================================================================
-- Analytical queries - one per business question.
-- Each block starts with `-- name:` so src/analysis.py can run them all and
-- export the results.  Run any block by hand in a SQLite client as well.
-- ============================================================================

-- name: q01_overall_kpis
-- title: Network-wide headline KPIs
SELECT COUNT(*)                                                      AS total_flights,
       SUM(is_completed)                                             AS completed_flights,
       SUM(cancelled)                                                AS cancelled_flights,
       SUM(diverted)                                                 AS diverted_flights,
       ROUND(100.0 * SUM(is_on_time) / SUM(is_completed), 2)         AS on_time_pct,
       ROUND(100.0 * SUM(is_delayed) / SUM(is_completed), 2)         AS delay_rate_pct,
       ROUND(100.0 * SUM(cancelled) / COUNT(*), 2)                   AS cancel_rate_pct,
       ROUND(AVG(arr_delay_min), 2)                                  AS avg_arr_delay_min,
       ROUND(AVG(dep_delay_min), 2)                                  AS avg_dep_delay_min,
       ROUND(AVG(CASE WHEN is_delayed = 1 THEN arr_delay_min END), 1) AS avg_delay_when_delayed_min,
       ROUND(SUM(CASE WHEN arr_delay_min > 0 THEN arr_delay_min ELSE 0 END) / 60.0, 0) AS total_delay_hours,
       COUNT(DISTINCT route)                                         AS routes,
       COUNT(DISTINCT origin)                                        AS origin_airports
FROM fact_flights;

-- name: q02_airline_ranking
-- title: Which airlines experience the most delays? (rank 1 = worst)
WITH base AS (
    SELECT a.airline_code, a.airline_name, a.airline_type,
           COUNT(*)              AS total_flights,
           SUM(f.is_completed)   AS completed,
           SUM(f.is_delayed)     AS delayed,
           SUM(f.is_on_time)     AS on_time,
           SUM(f.cancelled)      AS cancelled,
           AVG(f.arr_delay_min)  AS avg_arr_delay,
           AVG(f.dep_delay_min)  AS avg_dep_delay
    FROM fact_flights f
    JOIN dim_airline a ON a.airline_code = f.airline_code
    GROUP BY a.airline_code, a.airline_name, a.airline_type
)
SELECT airline_code, airline_name, airline_type, total_flights,
       ROUND(100.0 * on_time   / completed, 2)      AS on_time_pct,
       ROUND(100.0 * delayed   / completed, 2)      AS delay_rate_pct,
       ROUND(100.0 * cancelled / total_flights, 2)  AS cancel_rate_pct,
       ROUND(avg_arr_delay, 2)                      AS avg_arr_delay_min,
       ROUND(avg_dep_delay, 2)                      AS avg_dep_delay_min,
       RANK() OVER (ORDER BY 1.0 * delayed / completed DESC) AS delay_rank
FROM base
ORDER BY delay_rank;

-- name: q02b_airline_type
-- title: Delay rate by airline business model
SELECT a.airline_type,
       COUNT(DISTINCT a.airline_code) AS airlines,
       COUNT(*) AS flights,
       ROUND(100.0 * SUM(f.is_delayed) / SUM(f.is_completed), 2) AS delay_rate_pct,
       ROUND(AVG(f.arr_delay_min), 2) AS avg_arr_delay_min
FROM fact_flights f
JOIN dim_airline a ON a.airline_code = f.airline_code
GROUP BY a.airline_type
ORDER BY delay_rate_pct DESC;

-- name: q03_origin_airport_delays
-- title: Which airports have the highest departure delay rates? (rank 1 = worst)
WITH base AS (
    SELECT o.airport_code, o.airport_name, o.city, o.state, o.latitude, o.longitude,
           COUNT(*)                 AS scheduled_departures,
           SUM(1 - f.cancelled)     AS departures,
           SUM(f.is_dep_delayed)    AS delayed_departures,
           SUM(f.cancelled)         AS cancelled_flights,
           AVG(f.dep_delay_min)     AS avg_dep_delay
    FROM fact_flights f
    JOIN dim_airport o ON o.airport_code = f.origin
    GROUP BY o.airport_code, o.airport_name, o.city, o.state, o.latitude, o.longitude
    HAVING COUNT(*) >= 1000
)
SELECT airport_code, airport_name, city, state, latitude, longitude, scheduled_departures,
       ROUND(100.0 * delayed_departures / departures, 2)        AS dep_delay_rate_pct,
       ROUND(100.0 * cancelled_flights / scheduled_departures, 2) AS cancel_rate_pct,
       ROUND(avg_dep_delay, 2)                                  AS avg_dep_delay_min,
       RANK() OVER (ORDER BY 1.0 * delayed_departures / departures DESC) AS delay_rank
FROM base
ORDER BY delay_rank;

-- name: q04_destination_airport_delays
-- title: Arrival delay rate by destination airport
SELECT d.airport_code, d.city,
       COUNT(*)                                                         AS scheduled_arrivals,
       ROUND(100.0 * SUM(f.is_delayed) / NULLIF(SUM(f.is_completed), 0), 2) AS arr_delay_rate_pct,
       ROUND(AVG(f.arr_delay_min), 2)                                   AS avg_arr_delay_min,
       RANK() OVER (ORDER BY 1.0 * SUM(f.is_delayed) / SUM(f.is_completed) DESC) AS delay_rank
FROM fact_flights f
JOIN dim_airport d ON d.airport_code = f.destination
GROUP BY d.airport_code, d.city
HAVING COUNT(*) >= 1000
ORDER BY delay_rank;

-- name: q05_worst_routes_by_rate
-- title: Which routes are most frequently affected by delays? (min 150 flights)
SELECT f.route, f.origin, f.destination, MAX(f.distance_miles) AS distance_miles,
       COUNT(*)                                                         AS flights,
       ROUND(100.0 * SUM(f.is_delayed) / NULLIF(SUM(f.is_completed), 0), 2) AS delay_rate_pct,
       ROUND(AVG(f.arr_delay_min), 2)                                   AS avg_arr_delay_min,
       ROUND(100.0 * SUM(f.cancelled) / COUNT(*), 2)                    AS cancel_rate_pct,
       RANK() OVER (ORDER BY 1.0 * SUM(f.is_delayed) / SUM(f.is_completed) DESC) AS delay_rank
FROM fact_flights f
GROUP BY f.route, f.origin, f.destination
HAVING COUNT(*) >= 150
ORDER BY delay_rank
LIMIT 25;

-- name: q05b_routes_by_delay_hours
-- title: Routes that cost the most total delay hours (volume x delay)
SELECT f.route, COUNT(*) AS flights,
       ROUND(SUM(CASE WHEN f.arr_delay_min > 0 THEN f.arr_delay_min ELSE 0 END) / 60.0, 0) AS total_delay_hours,
       ROUND(100.0 * SUM(f.is_delayed) / NULLIF(SUM(f.is_completed), 0), 2) AS delay_rate_pct
FROM fact_flights f
GROUP BY f.route
ORDER BY total_delay_hours DESC
LIMIT 15;

-- name: q06_delays_by_hour
-- title: During which hours do delays increase?
SELECT dep_hour,
       COUNT(*)                                                         AS flights,
       ROUND(100.0 * SUM(is_delayed) / NULLIF(SUM(is_completed), 0), 2) AS delay_rate_pct,
       ROUND(100.0 * SUM(is_dep_delayed) / NULLIF(SUM(1 - cancelled), 0), 2) AS dep_delay_rate_pct,
       ROUND(AVG(dep_delay_min), 2)                                     AS avg_dep_delay_min,
       ROUND(AVG(arr_delay_min), 2)                                     AS avg_arr_delay_min,
       ROUND(100.0 * SUM(cancelled) / COUNT(*), 2)                      AS cancel_rate_pct
FROM fact_flights
GROUP BY dep_hour
ORDER BY dep_hour;

-- name: q06b_delays_by_time_of_day
-- title: Delay rate by part of day
SELECT time_of_day,
       COUNT(*) AS flights,
       ROUND(100.0 * SUM(is_delayed) / NULLIF(SUM(is_completed), 0), 2) AS delay_rate_pct,
       ROUND(AVG(dep_delay_min), 2) AS avg_dep_delay_min
FROM fact_flights
GROUP BY time_of_day
ORDER BY CASE time_of_day WHEN 'Early morning (5-8)' THEN 1 WHEN 'Morning (9-11)' THEN 2
                          WHEN 'Afternoon (12-16)' THEN 3 WHEN 'Evening (17-20)' THEN 4 ELSE 5 END;

-- name: q07_delays_by_month
-- title: Monthly trend
SELECT d.month, d.month_name, d.season,
       COUNT(*)                                                         AS flights,
       ROUND(100.0 * SUM(f.is_delayed) / NULLIF(SUM(f.is_completed), 0), 2) AS delay_rate_pct,
       ROUND(AVG(f.dep_delay_min), 2)                                   AS avg_dep_delay_min,
       ROUND(100.0 * SUM(f.cancelled) / COUNT(*), 2)                    AS cancel_rate_pct
FROM fact_flights f
JOIN dim_date d ON d.date_key = f.flight_date
GROUP BY d.month, d.month_name, d.season
ORDER BY d.month;

-- name: q07b_delays_by_season
-- title: Seasonal comparison
SELECT d.season,
       COUNT(*)                                                         AS flights,
       ROUND(100.0 * SUM(f.is_delayed) / NULLIF(SUM(f.is_completed), 0), 2) AS delay_rate_pct,
       ROUND(AVG(f.dep_delay_min), 2)                                   AS avg_dep_delay_min,
       ROUND(100.0 * SUM(f.cancelled) / COUNT(*), 2)                    AS cancel_rate_pct
FROM fact_flights f
JOIN dim_date d ON d.date_key = f.flight_date
GROUP BY d.season
ORDER BY CASE d.season WHEN 'Winter' THEN 1 WHEN 'Spring' THEN 2 WHEN 'Summer' THEN 3 ELSE 4 END;

-- name: q08_delays_by_weekday
-- title: Day-of-week pattern
SELECT d.day_of_week, d.day_name,
       COUNT(*)                                                         AS flights,
       ROUND(100.0 * SUM(f.is_delayed) / NULLIF(SUM(f.is_completed), 0), 2) AS delay_rate_pct,
       ROUND(AVG(f.dep_delay_min), 2)                                   AS avg_dep_delay_min,
       ROUND(100.0 * SUM(f.cancelled) / COUNT(*), 2)                    AS cancel_rate_pct
FROM fact_flights f
JOIN dim_date d ON d.date_key = f.flight_date
GROUP BY d.day_of_week, d.day_name
ORDER BY d.day_of_week;

-- name: q09_delay_causes
-- title: What are the major reasons behind delays? (share of delay minutes)
SELECT cause, delay_minutes, flights_affected,
       ROUND(100.0 * delay_minutes / SUM(delay_minutes) OVER (), 2) AS pct_of_delay_minutes
FROM (
    SELECT 'Carrier' AS cause, SUM(carrier_delay) AS delay_minutes, SUM(carrier_delay > 0) AS flights_affected FROM fact_flights
    UNION ALL
    SELECT 'Weather', SUM(weather_delay), SUM(weather_delay > 0) FROM fact_flights
    UNION ALL
    SELECT 'NAS / Air Traffic', SUM(nas_delay), SUM(nas_delay > 0) FROM fact_flights
    UNION ALL
    SELECT 'Security', SUM(security_delay), SUM(security_delay > 0) FROM fact_flights
    UNION ALL
    SELECT 'Late Aircraft', SUM(late_aircraft_delay), SUM(late_aircraft_delay > 0) FROM fact_flights
)
ORDER BY delay_minutes DESC;

-- name: q10_primary_cause_of_delayed_flights
-- title: Primary (largest) cause of each delayed flight
SELECT primary_delay_cause AS cause,
       COUNT(*) AS delayed_flights,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS pct_of_delayed_flights,
       ROUND(AVG(arr_delay_min), 1) AS avg_arr_delay_min
FROM fact_flights
WHERE is_delayed = 1
GROUP BY primary_delay_cause
ORDER BY delayed_flights DESC;

-- name: q11_causes_by_airline
-- title: Delay-cause mix by airline (% of that airline's delay minutes)
WITH t AS (
    SELECT a.airline_code, a.airline_name,
           SUM(f.carrier_delay) AS carrier_min, SUM(f.weather_delay) AS weather_min,
           SUM(f.nas_delay) AS nas_min, SUM(f.security_delay) AS security_min,
           SUM(f.late_aircraft_delay) AS late_aircraft_min,
           SUM(f.carrier_delay + f.weather_delay + f.nas_delay + f.security_delay + f.late_aircraft_delay) AS total_min
    FROM fact_flights f
    JOIN dim_airline a ON a.airline_code = f.airline_code
    GROUP BY a.airline_code, a.airline_name
)
SELECT airline_code, airline_name, total_min,
       ROUND(100.0 * carrier_min / total_min, 1)       AS carrier_pct,
       ROUND(100.0 * weather_min / total_min, 1)       AS weather_pct,
       ROUND(100.0 * nas_min / total_min, 1)           AS nas_pct,
       ROUND(100.0 * security_min / total_min, 1)      AS security_pct,
       ROUND(100.0 * late_aircraft_min / total_min, 1) AS late_aircraft_pct
FROM t
ORDER BY carrier_pct DESC;

-- name: q12_causes_by_month
-- title: Delay minutes by cause and month (weather seasonality)
SELECT d.month, d.month_name,
       SUM(f.carrier_delay) AS carrier_min, SUM(f.weather_delay) AS weather_min,
       SUM(f.nas_delay) AS nas_min, SUM(f.security_delay) AS security_min,
       SUM(f.late_aircraft_delay) AS late_aircraft_min
FROM fact_flights f
JOIN dim_date d ON d.date_key = f.flight_date
GROUP BY d.month, d.month_name
ORDER BY d.month;

-- name: q13_cancellation_reasons
-- title: Why are flights cancelled?
SELECT COALESCE(cancellation_reason, 'Unknown') AS reason,
       COUNT(*) AS cancelled_flights,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS pct_of_cancellations
FROM fact_flights
WHERE cancelled = 1
GROUP BY COALESCE(cancellation_reason, 'Unknown')
ORDER BY cancelled_flights DESC;

-- name: q14_cancellations_by_airport
-- title: Airports with the highest cancellation rates
SELECT f.origin AS airport_code, o.city,
       COUNT(*) AS scheduled_departures,
       SUM(f.cancelled) AS cancelled_flights,
       ROUND(100.0 * SUM(f.cancelled) / COUNT(*), 2) AS cancel_rate_pct,
       ROUND(100.0 * SUM(CASE WHEN f.cancellation_code = 'B' THEN 1 ELSE 0 END) / NULLIF(SUM(f.cancelled), 0), 1) AS pct_weather
FROM fact_flights f
JOIN dim_airport o ON o.airport_code = f.origin
GROUP BY f.origin, o.city
HAVING COUNT(*) >= 1000
ORDER BY cancel_rate_pct DESC;

-- name: q15_airline_vs_network
-- title: Airline delay rate relative to the network average (percentage points)
WITH net AS (
    SELECT 100.0 * SUM(is_delayed) / SUM(is_completed) AS network_rate FROM fact_flights
), a AS (
    SELECT airline_code,
           100.0 * SUM(is_delayed) / SUM(is_completed) AS airline_rate,
           COUNT(*) AS flights
    FROM fact_flights
    GROUP BY airline_code
)
SELECT a.airline_code, a.flights,
       ROUND(a.airline_rate, 2)                  AS delay_rate_pct,
       ROUND(net.network_rate, 2)                AS network_delay_rate_pct,
       ROUND(a.airline_rate - net.network_rate, 2) AS vs_network_pp
FROM a CROSS JOIN net
ORDER BY vs_network_pp DESC;

-- name: q16_worst_days
-- title: The 10 worst days network-wide (weather events show up here)
SELECT f.flight_date, d.day_name,
       COUNT(*) AS flights,
       ROUND(100.0 * SUM(f.is_delayed) / NULLIF(SUM(f.is_completed), 0), 1) AS delay_rate_pct,
       ROUND(100.0 * SUM(f.cancelled) / COUNT(*), 1)                        AS cancel_rate_pct,
       ROUND(AVG(f.arr_delay_min), 1)                                       AS avg_arr_delay_min
FROM fact_flights f
JOIN dim_date d ON d.date_key = f.flight_date
GROUP BY f.flight_date, d.day_name
ORDER BY delay_rate_pct DESC
LIMIT 10;

-- name: q17_causes_by_hour
-- title: Cause mix by departure hour (late-aircraft snowball through the day)
SELECT dep_hour,
       ROUND(100.0 * SUM(carrier_delay) / NULLIF(SUM(carrier_delay + weather_delay + nas_delay + security_delay + late_aircraft_delay), 0), 1) AS carrier_pct,
       ROUND(100.0 * SUM(weather_delay) / NULLIF(SUM(carrier_delay + weather_delay + nas_delay + security_delay + late_aircraft_delay), 0), 1) AS weather_pct,
       ROUND(100.0 * SUM(nas_delay)     / NULLIF(SUM(carrier_delay + weather_delay + nas_delay + security_delay + late_aircraft_delay), 0), 1) AS nas_pct,
       ROUND(100.0 * SUM(late_aircraft_delay) / NULLIF(SUM(carrier_delay + weather_delay + nas_delay + security_delay + late_aircraft_delay), 0), 1) AS late_aircraft_pct
FROM fact_flights
GROUP BY dep_hour
ORDER BY dep_hour;

-- name: q18_airport_by_month
-- title: Departure delay rate by airport and month (heat-map data)
SELECT f.origin AS airport_code, d.month, d.month_name,
       COUNT(*) AS flights,
       ROUND(100.0 * SUM(f.is_dep_delayed) / NULLIF(SUM(1 - f.cancelled), 0), 2) AS dep_delay_rate_pct
FROM fact_flights f
JOIN dim_date d ON d.date_key = f.flight_date
GROUP BY f.origin, d.month, d.month_name
ORDER BY f.origin, d.month;

-- name: q19_distance_bands
-- title: Do longer flights recover time in the air?
SELECT distance_band,
       COUNT(*) AS flights,
       ROUND(100.0 * SUM(is_dep_delayed) / NULLIF(SUM(1 - cancelled), 0), 2) AS dep_delay_rate_pct,
       ROUND(100.0 * SUM(is_delayed) / NULLIF(SUM(is_completed), 0), 2)       AS arr_delay_rate_pct,
       ROUND(AVG(CASE WHEN is_completed = 1 THEN dep_delay_min - arr_delay_min END), 2) AS avg_minutes_recovered_in_air
FROM fact_flights
GROUP BY distance_band
ORDER BY MIN(distance_miles);

-- name: q20_airline_airport_hotspots
-- title: Worst airline-at-airport combinations (min 300 departures)
SELECT f.airline_code, f.origin AS airport_code,
       COUNT(*) AS departures,
       ROUND(100.0 * SUM(f.is_dep_delayed) / NULLIF(SUM(1 - f.cancelled), 0), 2) AS dep_delay_rate_pct,
       ROUND(AVG(f.dep_delay_min), 2) AS avg_dep_delay_min,
       ROUND(100.0 * SUM(f.cancelled) / COUNT(*), 2) AS cancel_rate_pct
FROM fact_flights f
GROUP BY f.airline_code, f.origin
HAVING COUNT(*) >= 300
ORDER BY dep_delay_rate_pct DESC
LIMIT 15;

-- name: q21_airport_cause_profile
-- title: Delay minutes per departing flight by cause and airport
SELECT f.origin AS airport_code, o.city,
       COUNT(*) AS flights,
       ROUND(1.0 * SUM(f.carrier_delay) / COUNT(*), 2)        AS carrier_min_per_flight,
       ROUND(1.0 * SUM(f.weather_delay) / COUNT(*), 2)        AS weather_min_per_flight,
       ROUND(1.0 * SUM(f.nas_delay) / COUNT(*), 2)            AS nas_min_per_flight,
       ROUND(1.0 * SUM(f.late_aircraft_delay) / COUNT(*), 2)  AS late_aircraft_min_per_flight,
       ROUND(1.0 * SUM(f.carrier_delay + f.weather_delay + f.nas_delay + f.security_delay + f.late_aircraft_delay) / COUNT(*), 2) AS total_min_per_flight
FROM fact_flights f
JOIN dim_airport o ON o.airport_code = f.origin
GROUP BY f.origin, o.city
HAVING COUNT(*) >= 1000
ORDER BY total_min_per_flight DESC;
