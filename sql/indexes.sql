-- Indexes for the analytical access paths (created after the bulk load).
CREATE INDEX idx_fact_date          ON fact_flights (flight_date);
CREATE INDEX idx_fact_airline       ON fact_flights (airline_code);
CREATE INDEX idx_fact_origin        ON fact_flights (origin);
CREATE INDEX idx_fact_destination   ON fact_flights (destination);
CREATE INDEX idx_fact_route         ON fact_flights (route);
CREATE INDEX idx_fact_hour          ON fact_flights (dep_hour);
CREATE INDEX idx_fact_airline_origin ON fact_flights (airline_code, origin);
CREATE INDEX idx_fact_origin_date   ON fact_flights (origin, flight_date);
