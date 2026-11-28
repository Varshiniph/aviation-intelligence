# Building the Power BI dashboard

Power BI Desktop is a Windows application, so the `.pbix` file itself has to be built on your machine. Everything it needs is prepared: the data model (`exports/`), the measures (`DAX_measures.md`) and a theme (`theme.json`). Building the four pages below takes roughly 45–60 minutes.

## 1. Load the data

1. **Home → Get data → Text/CSV**, load all six files from `powerbi/exports/`:
   `fact_flights`, `dim_airline`, `dim_airport`, `dim_date`, `airport_summary`, `delay_causes_long`.
2. In **Transform data** check types: `dim_date[date_key]` and `fact_flights[flight_date]` → *Date*; the 0/1 flags → *Whole number*; `dep_hour` → *Whole number*; latitude/longitude → *Decimal*.
3. **Model view** – create the relationships listed in `DAX_measures.md` (the `destination` one inactive). Mark `dim_date` as a date table.
4. In `dim_date`, set *Sort by column*: `month_name` by `month`, `day_name` by `day_of_week`. In `fact_flights`, sort `time_of_day` by `dep_hour` (or use `dep_hour` directly on axes).
5. **View → Themes → Browse for themes** → `theme.json`.

*Alternative (live SQL):* install the SQLite ODBC driver and connect to `data/aviation.db`, or point Power BI at the same tables in SQL Server/PostgreSQL – `sql/schema.sql` ports with only type-name changes. The reporting views (`vw_airline_kpis`, `vw_hourly_kpis`, …) are ready-made aggregates.

## 2. Add the measures

Create a blank table `_Measures` and paste each measure from `DAX_measures.md`.

## 3. Page layouts

A global **slicer bar** along the top of every page: `dim_date` (Between slider), `dim_airline[airline_name]`, `dim_airport[airport_name]` (origin), `fact_flights[distance_band]`. Sync slicers across pages (View → Sync slicers).

### Page 1 — Executive Overview
| Visual | Fields |
|---|---|
| 5 KPI cards (one row) | `Total Flights`, `On-Time %`, `Avg Arrival Delay (min)`, `Cancellation Rate %`, `Total Delay Hours` |
| Line chart (monthly) | X `dim_date[month_name]`, Y `Delay Rate %`; add `Network Delay Rate %` as a constant line |
| Clustered bar | Y `dim_airline[airline_name]`, X `Delay Rate %`, sorted descending — *"Which airlines are worst?"* |
| Donut → use a 100 % stacked bar | `delay_causes_long[cause]` × `SUM(delay_minutes)` — *"Why are flights delayed?"* |

### Page 2 — Airline Performance
| Visual | Fields |
|---|---|
| Table | airline, `Total Flights`, `On-Time %`, `Delay Rate %`, `Delay Rate vs Network (pp)`, `Cancellation Rate %`, `Avg Departure Delay (min)`; conditional-format `Delay Rate vs Network` with `Delay Status Color` |
| 100 % stacked bar | Y airline, X `SUM(delay_minutes)` by `cause` (from `delay_causes_long`) |
| Scatter | X `Total Flights`, Y `Delay Rate %`, details = airline, legend = `airline_type` |
| Slicer | `airline_type` |

### Page 3 — Airports & Routes
| Visual | Fields |
|---|---|
| Filled/bubble map | location = `airport_summary[latitude/longitude]`, size = `scheduled_departures`, colour = `dep_delay_rate_pct` (single-hue blue gradient) |
| Bar (top 10) | `dim_airport[airport_code]`, `Departure Delay Rate %` — Top N filter = 10 |
| Table (top 15 routes) | `fact_flights[route]`, `Total Flights`, `Delay Rate %`, `Avg Arrival Delay (min)`; filter: `Total Flights` ≥ 150 |
| Matrix heat-map | rows `origin`, columns `month_name`, values `Departure Delay Rate %`, background colour scale (white → dark blue) |

### Page 4 — Time Patterns & Causes
| Visual | Fields |
|---|---|
| Line chart | X `fact_flights[dep_hour]`, Y `Delay Rate %` — *"Which hours are worst?"* |
| Column chart | X `dim_date[day_name]`, Y `Delay Rate %` |
| Stacked column | X `dim_date[month_name]`, Y `SUM(delay_minutes)`, legend `cause` — shows weather seasonality |
| Bar | `cancellation_reason` count, filtered to `cancelled = 1` |
| Decomposition tree | analyse `Delayed Flights` by `airline_name` → `origin` → `time_of_day` |

### Optional Page 5 — Live & Weather (needs the API step)
After running `python -m src.api.weather ...`, load `weather_hourly` and relate it to flights on origin + hour (see `JOIN_SQL` in `src/api/weather.py`; easiest is to export that query result). Visuals: delay rate by `weather_group`, and a card showing live delays from `src/api/flight_status.py`.

## 4. Design rules used in the theme

- One blue hue for single-measure charts; the four-colour categorical set (blue, orange, aqua, yellow, always in that order) only for the delay-cause breakdown.
- No dual-axis charts; no rainbow gradients.
- Always show data labels on the KPI cards and the bar-chart ends, not on every point of a line.
- Titles state the question being answered ("Which airlines are worst?"), subtitles the measure.

## 5. Publish

File → Save as `AviationIntelligence.pbix` → Publish to Power BI Service for sharing, and schedule a refresh if the source is a live database.
