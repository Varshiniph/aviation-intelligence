# Aviation Intelligence — Flight Operations & Delay Analytics Platform

An end-to-end analytics project that turns raw flight records into answers about **why flights are delayed, which airlines, airports and routes are hit hardest, and what airlines can do about it.**

![Power BI Dashboard](docs/dashboard.png)

```
raw flights ──► Python (clean) ──► SQL database (star schema) ──► SQL analysis ──► charts + findings
                                         │                                             
                                         ├──► Power BI exports + DAX + dashboard guide
                                         └──► Weather / live-flight APIs (optional)
```

> ## ⚠️ About the data
> No real flight records could be bundled, so `src/generate_data.py` builds a **synthetic** US-domestic dataset (≈120 k flights, 25 airports, 10 airlines, 2025) in the same shape as the US DOT / BTS *On-Time Performance* files. Delay behaviour follows explicit rules (airline quality, airport congestion, time of day, season, regional weather events, late-aircraft propagation) and the raw file is deliberately messy (duplicates, mixed date formats, bad codes, sentinel values).
> **The pipeline, SQL, notebook and dashboard are real and work on any data in this format. The *findings* in `reports/` describe the synthetic data and show the method — they are not statements about real airlines or airports.** To use real data, see [Using real data](#using-real-data).

## Quick start

```bash
pip install -r requirements.txt
python run_pipeline.py          # generate → clean → SQL → analyse → Power BI exports  (~30 s)
python -m pytest -q             # 11 tests
jupyter notebook notebooks/01_exploratory_analysis.ipynb
```

Then open `reports/key_findings.md`, browse `reports/figures/`, and follow `powerbi/DASHBOARD_GUIDE.md` to build the dashboard.

## What's in the box

| Path | Purpose |
|---|---|
| `run_pipeline.py` | One command for the whole pipeline |
| `config.py` | Paths and settings (delay threshold = 15 min, seed, row count) |
| `src/generate_data.py` | Synthetic BTS-style flight data + injected data-quality problems |
| `src/clean_data.py` | Cleaning pipeline; logs every fix to `reports/data_quality_report.json`; 9 integrity checks |
| `src/load_db.py` | Builds the SQLite star schema (`data/aviation.db`) |
| `sql/schema.sql` | Tables, keys, constraints (portable to PostgreSQL / SQL Server) |
| `sql/indexes.sql`, `sql/views.sql` | Indexes; reporting views (KPIs by airline, airport, route, hour, month, cause) |
| `sql/analytical_queries.sql` | 25 named queries, one or more per business question |
| `src/analysis.py` | Runs the queries, exports tables, draws charts, writes findings |
| `notebooks/01_exploratory_analysis.ipynb` | Guided EDA, incl. a significance test on the airline gap |
| `src/powerbi_export.py` + `powerbi/` | Star-schema CSVs, **DAX measures**, **dashboard build guide**, **theme** |
| `src/api/weather.py` | Open-Meteo historical weather → `weather_hourly`, joined to flights |
| `src/api/flight_status.py` | Live flight status (OpenSky / AviationStack) |
| `tests/` | Cleaning, database, SQL and API-parsing tests |

## Data model

```
dim_airline ─┐
dim_airport ─┼──►  fact_flights  (1 row per flight, 35 columns)   ◄── weather_hourly (optional)
dim_date    ─┘
```

Key columns: `flight_status` (On-time / Delayed / Cancelled / Diverted), `arr_delay_min`, `dep_delay_min`, the five BTS delay-cause minutes (`carrier`, `weather`, `nas`, `security`, `late_aircraft`), and 0/1 flags (`is_completed`, `is_delayed`, `is_on_time`, `is_dep_delayed`, `cancelled`) so any KPI is a sum or ratio.

### KPI definitions (US DOT convention)

| KPI | Definition |
|---|---|
| Completed flight | not cancelled and not diverted |
| Delayed flight | completed flight arriving **15+ minutes** after schedule |
| On-time % | on-time completed flights ÷ completed flights |
| Delay rate % | delayed flights ÷ completed flights |
| Cancellation rate % | cancelled flights ÷ all scheduled flights |
| Departure delay rate | departures leaving 15+ min late ÷ flights that departed |

## How the six questions are answered

| Question | Where |
|---|---|
| Which airlines have the most delays? | `q02_airline_ranking`, `q02b_airline_type`, `q15_airline_vs_network` · chart 01 |
| Which airports have the highest delay rates? | `q03`, `q04`, `q14`, `q21` · chart 02, heat-map 08 |
| Which routes are most affected? | `q05` (by rate), `q05b` (by total delay hours), `q20` (airline-at-airport) · chart 03 |
| Which hours and seasons are worst? | `q06`–`q08`, `q16` · charts 04, 05 |
| What are the major reasons? | `q09`–`q13`, `q17` · charts 06, 07, 09 |
| How can airlines improve? | `reports/key_findings.md` §6, tied to the numbers above |

## What the (synthetic) data shows

*Headline results from the bundled run — regenerate with `python run_pipeline.py`; full text in `reports/key_findings.md`.*

- **22.8 %** of completed flights arrive 15+ min late; 0.93 % are cancelled; on-time performance is 77.2 %.
- Ultra-low-cost and low-cost carriers run ~25 % delayed vs ~21 % for network carriers; the best-to-worst airline gap is ~7 points (statistically significant, z ≈ 8.9).
- Congested Northeast and Chicago airports (PHL, EWR, MDW, ORD, JFK) lead on departure delays.
- Delay rate climbs from ~15 % at 05:00 to ~30 % at 20:00; summer is the worst season.
- **Late-arriving aircraft are the largest cause (~37 % of delay minutes)**, followed by carrier (25 %), air-traffic/NAS (24 %) and weather (14 %).

## Power BI

Power BI Desktop is a Windows app, so the `.pbix` is built on your machine from the prepared pieces: `powerbi/exports/*.csv` (star schema), `powerbi/DAX_measures.md` (≈30 measures), `powerbi/theme.json`, and `powerbi/DASHBOARD_GUIDE.md` (4 report pages with exact fields for every visual, ~45–60 min to build).

## Weather and live-status APIs (advanced)

```bash
python -m src.api.weather --start 2025-01-01 --end 2025-12-31       # Open-Meteo, no key
python -m src.api.flight_status --provider opensky --airport KORD   # no key
AVIATIONSTACK_KEY=… python -m src.api.flight_status --provider aviationstack --airport ORD
```

These need outbound internet and could not be exercised against the live services in the build environment; the parsing and classification logic is unit-tested with a mocked response. The notebook's weather section activates automatically once `weather_hourly` is populated. Because the bundled flights are synthetic, joining them to *real* 2025 weather will not show a causal link — that analysis becomes meaningful with real flight data.

## Using real data

1. Download BTS *Reporting Carrier On-Time Performance* data (transtats.bts.gov) and map it to the columns in `RAW_COLUMNS` in `src/generate_data.py` (date, carrier, flight number, tail number, origin, destination, scheduled/actual dep & arr as `YYYY-MM-DD HH:MM`, delays, `cancelled`, `cancellation_code`, `diverted`, distance, air time, five cause columns).
2. Save it as `data/raw/flights_raw.csv`; add your carriers/airports to `data/reference/airlines.csv` and `airports.csv` (airport coordinates are needed for maps and distance recovery).
3. `python run_pipeline.py --skip-generate`

Everything downstream — database, queries, charts, notebook, Power BI exports — runs unchanged. If you need more than the 25 airports, also adjust the `HAVING` thresholds in `sql/analytical_queries.sql` for your volumes.

## Method notes and limitations

- **Cause attribution** follows BTS: causes are only recorded for flights arriving 15+ min late and sum to the arrival delay. "Late aircraft" is a downstream effect of earlier delays, not a root cause; the recommendations treat it that way.
- **Rates are shown with minimum-volume filters** (e.g. ≥150 flights per route) so small samples don't top the rankings.
- **Times are local airport time** and daylight-saving transitions are ignored (the weather join uses standard-time offsets).
- **Correlation, not causation:** airline and airport rankings don't separate operator quality from route mix, hub congestion or weather exposure. The notebook flags this where it matters; a regression or matched comparison is the natural next step.
- **Next steps:** delay-prediction model (gradient boosting on schedule + weather features), passenger-impact weighting, and a live Power BI page fed by the status API.
