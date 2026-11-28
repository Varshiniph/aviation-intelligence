# DAX measures

Create these in a dedicated **`_Measures`** table (Home → Enter data → blank table named `_Measures`, then add each measure).
They assume the star schema from `powerbi/exports/` with these relationships (all many-to-one, single direction, from the fact table):

| From (fact_flights) | To | Notes |
|---|---|---|
| `flight_date` | `dim_date[date_key]` | set `date_key` to **Date** type and mark `dim_date` as the date table |
| `airline_code` | `dim_airline[airline_code]` | |
| `origin` | `dim_airport[airport_code]` | active |
| `destination` | `dim_airport[airport_code]` | **inactive** (use `USERELATIONSHIP` below) |

`fact_flights[is_delayed]`, `is_on_time`, `is_completed`, `is_dep_delayed` and `cancelled` are 0/1 flags, so every KPI is a simple sum or ratio.

## Core KPIs

```DAX
Total Flights = COUNTROWS ( fact_flights )

Completed Flights = SUM ( fact_flights[is_completed] )

Delayed Flights = SUM ( fact_flights[is_delayed] )

Cancelled Flights = SUM ( fact_flights[cancelled] )

Diverted Flights = CALCULATE ( COUNTROWS ( fact_flights ), fact_flights[flight_status] = "Diverted" )

On-Time % = DIVIDE ( SUM ( fact_flights[is_on_time] ), [Completed Flights] )

Delay Rate % = DIVIDE ( [Delayed Flights], [Completed Flights] )

Cancellation Rate % = DIVIDE ( [Cancelled Flights], [Total Flights] )

Avg Arrival Delay (min) = AVERAGE ( fact_flights[arr_delay_min] )

Avg Departure Delay (min) =
CALCULATE ( AVERAGE ( fact_flights[dep_delay_min] ), fact_flights[cancelled] = 0 )

Avg Delay When Delayed (min) =
CALCULATE ( AVERAGE ( fact_flights[arr_delay_min] ), fact_flights[is_delayed] = 1 )

Total Delay Hours =
DIVIDE (
    SUMX ( fact_flights, MAX ( fact_flights[arr_delay_min], 0 ) ),
    60
)
```

## Departure-side metrics (use with `dim_airport` as origin)

```DAX
Departure Delay Rate % =
DIVIDE (
    SUM ( fact_flights[is_dep_delayed] ),
    CALCULATE ( COUNTROWS ( fact_flights ), fact_flights[cancelled] = 0 )
)

Arrival Delay Rate % by Destination =
CALCULATE ( [Delay Rate %], USERELATIONSHIP ( fact_flights[destination], dim_airport[airport_code] ) )
```

## Delay causes (minutes)

```DAX
Carrier Delay Min       = SUM ( fact_flights[carrier_delay] )
Weather Delay Min       = SUM ( fact_flights[weather_delay] )
NAS Delay Min           = SUM ( fact_flights[nas_delay] )
Security Delay Min      = SUM ( fact_flights[security_delay] )
Late Aircraft Delay Min = SUM ( fact_flights[late_aircraft_delay] )

Total Attributed Delay Min =
[Carrier Delay Min] + [Weather Delay Min] + [NAS Delay Min]
    + [Security Delay Min] + [Late Aircraft Delay Min]

Late Aircraft Share % = DIVIDE ( [Late Aircraft Delay Min], [Total Attributed Delay Min] )
```

For a single "cause" visual, use **`delay_causes_long`** instead (axis = `cause`, values = `SUM(delay_minutes)`); relate it to `dim_airline` and `dim_date` the same way.

## Benchmarks and trends

```DAX
Network Delay Rate % = CALCULATE ( [Delay Rate %], ALL ( dim_airline ), ALL ( dim_airport ) )

Delay Rate vs Network (pp) = ( [Delay Rate %] - [Network Delay Rate %] ) * 100

Delay Rate Rank (Airline) =
RANKX ( ALL ( dim_airline[airline_name] ), [Delay Rate %], , DESC, DENSE )

Delay Rate % MoM Change =
VAR prev = CALCULATE ( [Delay Rate %], DATEADD ( dim_date[date_key], -1, MONTH ) )
RETURN IF ( NOT ISBLANK ( prev ), [Delay Rate %] - prev )

Delay Rate % 7-Day Avg =
AVERAGEX ( DATESINPERIOD ( dim_date[date_key], MAX ( dim_date[date_key] ), -7, DAY ), [Delay Rate %] )
```

## Conditional-format helper (for table/matrix cells)

```DAX
Delay Status Color =
SWITCH (
    TRUE (),
    [Delay Rate %] >= [Network Delay Rate %] + 0.03, "#DC3C3D",   -- clearly worse than network
    [Delay Rate %] <= [Network Delay Rate %] - 0.03, "#0AAC23",   -- clearly better
    "#666666"
)
```

Pair every red/green cue with a label or icon so colour is never the only signal.

## Format strings

- `On-Time %`, `Delay Rate %`, `Cancellation Rate %`, `Late Aircraft Share %` → `0.0%`
- Minutes → `0.0`; counts → `#,0`; `Total Delay Hours` → `#,0`
