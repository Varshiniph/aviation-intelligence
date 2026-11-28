"""Generate a realistic synthetic US domestic flight dataset.

No real flight records can be bundled with this project, so this script builds
a dataset with the same shape as the US DOT / BTS "On-Time Performance" files:
airline, flight number, origin / destination, scheduled and actual times,
delays, cancellations and the five delay-cause columns.

Delay behaviour comes from explicit rules (airline quality, airport congestion,
time of day, season, regional weather events, delay propagation), so the
analysis has genuine structure to find.  Findings on this data demonstrate the
method; they are NOT statements about real airlines or airports.

The "raw" file is deliberately messy (duplicates, mixed date formats, inconsistent
codes, sentinel values, missing fields) so the cleaning step has real work to do.

To use real data instead, put a BTS-style CSV at data/raw/flights_raw.csv with the
same columns (see README) and skip this step.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from config import N_FLIGHTS, RANDOM_SEED, RAW_FILE, REF_DIR, YEAR
from src.utils import haversine_miles

# code, name, type, traffic share, P(carrier delay), mean carrier delay (min),
# late-aircraft multiplier, cancellation multiplier, hub airports
AIRLINES = [
    ("DL", "Delta Air Lines", "Network", 0.17, 0.060, 25, 0.9, 0.7,
     ["ATL", "DTW", "MSP", "SLC", "SEA", "JFK", "LGA", "BOS", "LAX"]),
    ("AA", "American Airlines", "Network", 0.17, 0.090, 30, 1.0, 1.0,
     ["DFW", "CLT", "PHL", "MIA", "PHX", "ORD", "DCA"]),
    ("UA", "United Airlines", "Network", 0.15, 0.090, 30, 1.0, 1.0,
     ["ORD", "DEN", "EWR", "IAH", "SFO", "LAX"]),
    ("WN", "Southwest Airlines", "Low-cost", 0.17, 0.100, 28, 1.3, 1.1,
     ["LAS", "BWI", "DEN", "MDW", "PHX", "SAN"]),
    ("B6", "JetBlue Airways", "Low-cost", 0.07, 0.120, 33, 1.1, 1.3,
     ["JFK", "BOS", "MCO", "EWR", "MIA"]),
    ("AS", "Alaska Airlines", "Network", 0.06, 0.070, 26, 0.9, 0.8,
     ["SEA", "SFO", "LAX", "SAN"]),
    ("NK", "Spirit Airlines", "Ultra low-cost", 0.05, 0.130, 35, 1.2, 1.4,
     ["MCO", "LAS", "MIA", "DTW", "ORD"]),
    ("F9", "Frontier Airlines", "Ultra low-cost", 0.04, 0.130, 35, 1.2, 1.4,
     ["DEN", "MCO", "LAS", "PHL"]),
    ("G4", "Allegiant Air", "Ultra low-cost", 0.02, 0.120, 36, 1.1, 1.2,
     ["LAS", "PHX", "MCO"]),
    ("OO", "SkyWest Airlines", "Regional", 0.10, 0.090, 28, 1.2, 1.2,
     ["DEN", "SLC", "ORD", "LAX", "SFO", "SEA", "PHX", "DFW"]),
]

# code, name, city, state, lat, lon, UTC offset (standard time), size,
# congestion, snow exposure, thunderstorm exposure, fog exposure
AIRPORTS = [
    ("ATL", "Hartsfield-Jackson Atlanta International", "Atlanta", "GA", 33.6407, -84.4277, -5, 10.0, 1.0, 0.10, 0.80, 0.10),
    ("LAX", "Los Angeles International", "Los Angeles", "CA", 33.9416, -118.4085, -8, 8.0, 1.1, 0.00, 0.05, 0.30),
    ("ORD", "Chicago O'Hare International", "Chicago", "IL", 41.9742, -87.9073, -6, 9.0, 1.5, 0.80, 0.60, 0.20),
    ("DFW", "Dallas/Fort Worth International", "Dallas", "TX", 32.8998, -97.0403, -6, 8.5, 1.0, 0.15, 0.80, 0.10),
    ("DEN", "Denver International", "Denver", "CO", 39.8561, -104.6737, -7, 8.0, 0.9, 0.80, 0.50, 0.05),
    ("JFK", "John F. Kennedy International", "New York", "NY", 40.6413, -73.7781, -5, 7.0, 1.6, 0.60, 0.40, 0.30),
    ("SFO", "San Francisco International", "San Francisco", "CA", 37.6213, -122.3790, -8, 6.0, 1.4, 0.00, 0.02, 0.90),
    ("SEA", "Seattle-Tacoma International", "Seattle", "WA", 47.4502, -122.3088, -8, 6.0, 0.8, 0.15, 0.05, 0.40),
    ("LAS", "Harry Reid International", "Las Vegas", "NV", 36.0840, -115.1537, -8, 6.5, 0.7, 0.00, 0.15, 0.00),
    ("MCO", "Orlando International", "Orlando", "FL", 28.4312, -81.3081, -5, 6.5, 0.8, 0.00, 0.90, 0.10),
    ("MIA", "Miami International", "Miami", "FL", 25.7959, -80.2870, -5, 6.0, 1.0, 0.00, 0.95, 0.05),
    ("PHX", "Phoenix Sky Harbor International", "Phoenix", "AZ", 33.4342, -112.0116, -7, 6.0, 0.7, 0.00, 0.30, 0.00),
    ("IAH", "George Bush Intercontinental", "Houston", "TX", 29.9902, -95.3368, -6, 6.5, 0.9, 0.02, 0.80, 0.30),
    ("BOS", "Boston Logan International", "Boston", "MA", 42.3656, -71.0096, -5, 5.5, 1.3, 0.80, 0.40, 0.40),
    ("EWR", "Newark Liberty International", "Newark", "NJ", 40.6895, -74.1745, -5, 6.0, 1.8, 0.60, 0.45, 0.30),
    ("MSP", "Minneapolis-Saint Paul International", "Minneapolis", "MN", 44.8848, -93.2223, -6, 5.5, 0.7, 0.90, 0.50, 0.20),
    ("DTW", "Detroit Metropolitan Wayne County", "Detroit", "MI", 42.2162, -83.3554, -5, 5.0, 0.8, 0.80, 0.45, 0.25),
    ("PHL", "Philadelphia International", "Philadelphia", "PA", 39.8744, -75.2424, -5, 4.5, 1.3, 0.50, 0.50, 0.20),
    ("LGA", "LaGuardia", "New York", "NY", 40.7769, -73.8740, -5, 5.5, 1.6, 0.60, 0.40, 0.30),
    ("CLT", "Charlotte Douglas International", "Charlotte", "NC", 35.2140, -80.9431, -5, 6.0, 0.9, 0.15, 0.60, 0.20),
    ("SLC", "Salt Lake City International", "Salt Lake City", "UT", 40.7899, -111.9791, -7, 4.5, 0.6, 0.60, 0.20, 0.15),
    ("BWI", "Baltimore/Washington International", "Baltimore", "MD", 39.1774, -76.6684, -5, 4.0, 0.9, 0.40, 0.50, 0.20),
    ("SAN", "San Diego International", "San Diego", "CA", 32.7338, -117.1933, -8, 4.0, 0.7, 0.00, 0.02, 0.60),
    ("DCA", "Ronald Reagan Washington National", "Washington", "DC", 38.8512, -77.0402, -5, 4.5, 1.2, 0.40, 0.50, 0.20),
    ("MDW", "Chicago Midway International", "Chicago", "IL", 41.7868, -87.7522, -6, 3.5, 1.2, 0.80, 0.60, 0.20),
]

RAW_COLUMNS = [
    "flight_date", "airline_code", "airline_name", "flight_number", "tail_number",
    "origin", "destination", "scheduled_dep", "actual_dep", "scheduled_arr", "actual_arr",
    "dep_delay", "arr_delay", "cancelled", "cancellation_code", "diverted",
    "distance", "air_time", "carrier_delay", "weather_delay", "nas_delay",
    "security_delay", "late_aircraft_delay",
]


def reference_frames() -> tuple[pd.DataFrame, pd.DataFrame]:
    airlines = pd.DataFrame([(a[0], a[1], a[2]) for a in AIRLINES],
                            columns=["airline_code", "airline_name", "airline_type"])
    airports = pd.DataFrame([p[:7] for p in AIRPORTS],
                            columns=["airport_code", "airport_name", "city", "state",
                                     "latitude", "longitude", "utc_offset_hours"])
    return airlines, airports


def _td(minutes) -> pd.Series:
    """Minutes (array, NaN allowed) -> Timedelta series on a RangeIndex."""
    return pd.Series(pd.to_timedelta(np.asarray(minutes, dtype=float), unit="m"))


def generate_truth(n: int = N_FLIGHTS, seed: int = RANDOM_SEED, year: int = YEAR) -> pd.DataFrame:
    """Build the clean 'ground truth' flight table (before data-quality problems)."""
    rng = np.random.default_rng(seed)

    codes = np.array([p[0] for p in AIRPORTS])
    lat = np.array([p[4] for p in AIRPORTS])
    lon = np.array([p[5] for p in AIRPORTS])
    tz = np.array([p[6] for p in AIRPORTS])
    size = np.array([p[7] for p in AIRPORTS])
    cong = np.array([p[8] for p in AIRPORTS])
    snow = np.array([p[9] for p in AIRPORTS])
    storm = np.array([p[10] for p in AIRPORTS])
    fog = np.array([p[11] for p in AIRPORTS])
    n_ap = len(codes)
    ap_index = {c: i for i, c in enumerate(codes)}
    dist_mat = haversine_miles(lat[:, None], lon[:, None], lat[None, :], lon[None, :])

    # ---- routes: gravity model, no hops under 150 miles ---------------------
    w = size[:, None] * size[None, :] / np.maximum(dist_mat, 100.0) ** 0.5
    w[dist_mat < 150] = 0.0
    pick = rng.choice(n_ap * n_ap, size=n, p=(w / w.sum()).ravel())
    o_idx, d_idx = np.divmod(pick, n_ap)
    distance = np.rint(dist_mat[o_idx, d_idx]).astype(int)

    # ---- airline, conditional on origin (hubs get 3.5x share) ---------------
    air_codes = np.array([a[0] for a in AIRLINES])
    air_names = np.array([a[1] for a in AIRLINES])
    share = np.array([a[3] for a in AIRLINES])
    carrier_p = np.array([a[4] for a in AIRLINES])
    carrier_mean = np.array([a[5] for a in AIRLINES])
    late_mult = np.array([a[6] for a in AIRLINES])
    cancel_mult = np.array([a[7] for a in AIRLINES])
    mult = np.ones((len(AIRLINES), n_ap))
    for j, a in enumerate(AIRLINES):
        for hub in a[8]:
            mult[j, ap_index[hub]] = 3.5
    probs = share[:, None] * mult
    probs = probs / probs.sum(axis=0)
    a_idx = np.empty(n, dtype=int)
    for i in range(n_ap):
        m = o_idx == i
        a_idx[m] = rng.choice(len(AIRLINES), size=int(m.sum()), p=probs[:, i])

    # ---- dates: seasonal + day-of-week volume ------------------------------
    days = pd.date_range(f"{year}-01-01", f"{year}-12-31", freq="D")
    n_days = len(days)
    month_w = np.array([0.90, 0.85, 1.00, 0.97, 1.00, 1.10, 1.12, 1.08, 0.90, 0.98, 1.00, 1.05])
    dow_w = np.array([1.00, 0.95, 0.95, 1.00, 1.05, 0.88, 1.05])  # Mon..Sun
    dw = month_w[days.month - 1] * dow_w[days.dayofweek]
    day_idx = rng.choice(n_days, size=n, p=dw / dw.sum())
    month = days.month.to_numpy()[day_idx]

    # ---- regional weather events (multi-day, spatially clustered) ----------
    event = np.zeros((n_days, n_ap))
    for _ in range(36):
        d = int(rng.integers(0, n_days))
        m = days[d].month
        if m in (12, 1, 2, 3):
            prof = snow + 0.02
        elif m in (6, 7, 8, 9):
            prof = storm + 0.02
        else:
            prof = 0.4 * storm + 0.2 * snow + 0.02
        center = int(rng.choice(n_ap, p=prof / prof.sum()))
        affected = dist_mat[center] <= rng.uniform(300, 750)
        boost = rng.uniform(0.25, 0.55) * (0.6 + 0.4 * prof[affected] / prof.max())
        for k in range(int(rng.integers(1, 4))):
            if d + k < n_days:
                event[d + k, affected] = np.maximum(event[d + k, affected], boost * 0.7 ** k)

    # ---- scheduled departure time ------------------------------------------
    hours = np.arange(5, 24)
    hw = np.array([0.5, 1.0, 1.1, 1.0, 0.9, 0.85, 0.85, 0.9, 0.95, 0.95,
                   1.0, 1.05, 1.1, 1.05, 0.95, 0.8, 0.55, 0.3, 0.15])
    hour = rng.choice(hours, size=n, p=hw / hw.sum())
    minute = rng.choice(np.arange(0, 60, 5), size=n)

    # ---- delay components (minutes) ----------------------------------------
    evt_o = event[day_idx, o_idx]
    evt_d = event[day_idx, d_idx]
    snow_season = np.select([np.isin(month, [12, 1, 2]), np.isin(month, [11, 3])], [1.0, 0.4], 0.0)
    storm_season = np.select([np.isin(month, [6, 7, 8]), np.isin(month, [5, 9])], [1.0, 0.5], 0.1)
    pm = (hour >= 14) & (hour <= 20)

    def weather_base(idx):
        return (0.008 + 0.05 * snow[idx] * snow_season
                + 0.045 * storm[idx] * storm_season * (1 + 0.6 * pm)
                + 0.018 * fog[idx] * (hour <= 9))

    w_o = np.clip(weather_base(o_idx) + evt_o, 0, 0.95)
    w_d = np.clip(weather_base(d_idx) + evt_d, 0, 0.95)
    weather_p = 1 - (1 - w_o) * (1 - 0.4 * w_d)
    weather = (rng.random(n) < weather_p) * rng.exponential(30 + 80 * evt_o)

    hour_factor = np.interp(hour, [5, 8, 12, 16, 18, 21, 23], [0.5, 1.0, 0.9, 1.3, 1.5, 1.2, 0.8])
    nas_p = np.clip(0.03 + 0.07 * cong[o_idx] * hour_factor + 0.02 * cong[d_idx] + 0.10 * evt_o, 0, 0.9)
    nas = (rng.random(n) < nas_p) * rng.exponential(24 * (0.8 + 0.3 * cong[o_idx]))

    carr_p = carrier_p[a_idx] * 1.35 * (1 + 0.2 * (hour >= 16))
    carrier = (rng.random(n) < carr_p) * rng.exponential(carrier_mean[a_idx])

    season_mult = np.select([np.isin(month, [6, 7, 8]), np.isin(month, [12, 1, 2])], [1.25, 1.10], 1.0)
    late_p = np.clip((0.03 + 0.17 * np.clip((hour - 5) / 15, 0, 1)) * late_mult[a_idx]
                     * season_mult * (1 + 1.2 * weather_p), 0, 0.8)
    late = (rng.random(n) < late_p) * rng.exponential(36, n)

    security = (rng.random(n) < 0.0006) * rng.exponential(30, n)

    comps = np.rint(np.column_stack([carrier, weather, nas, security, late])).astype(int)
    dep_delay = np.rint(rng.normal(-2.5, 5, n) + comps.sum(axis=1)).astype(int)
    recover = 0.5 * np.minimum(np.maximum(dep_delay, 0), distance / 100)
    arr_delay = np.rint(dep_delay + rng.normal(0, 6, n) - recover).astype(int)

    # ---- cancellations and diversions --------------------------------------
    weather_cancel = 0.12 * weather_p ** 1.5
    cancel_p = 0.007 * cancel_mult[a_idx] + weather_cancel
    cancelled = rng.random(n) < cancel_p
    v = rng.random(n)
    other_code = np.where(v < 0.62, "A", np.where(v < 0.98, "C", "D"))
    cancel_code = np.where(cancelled,
                           np.where(rng.random(n) < weather_cancel / cancel_p, "B", other_code),
                           "")
    diverted = (~cancelled) & (rng.random(n) < 0.0012 + 0.01 * np.clip(w_d - 0.05, 0, 1))

    # ---- attribute 15+ minute arrival delays to causes (BTS convention) ----
    delayed = (~cancelled) & (~diverted) & (arr_delay >= 15)
    tot = comps.sum(axis=1)
    alloc = np.zeros(comps.shape, dtype=int)
    has = delayed & (tot > 0)
    alloc[has] = np.floor(comps[has] / tot[has, None] * arr_delay[has, None]).astype(int)
    none = delayed & (tot == 0)
    alloc[none, 2] = arr_delay[none]  # unexplained delay -> air traffic / NAS
    big = np.where(tot == 0, 2, comps.argmax(axis=1))
    resid = np.where(delayed, arr_delay - alloc.sum(axis=1), 0)
    alloc[np.arange(n), big] += resid

    # ---- timestamps (local airport time; DST ignored) ----------------------
    sched_dep = pd.Series(days[day_idx]) + _td(hour * 60 + minute)
    sched_elapsed = np.rint(distance / 480 * 60 + 32 + rng.normal(0, 3, n)).astype(int)
    sched_arr = sched_dep + _td(sched_elapsed + (tz[d_idx] - tz[o_idx]) * 60)
    dep_f = np.where(cancelled, np.nan, dep_delay.astype(float))
    arr_f = np.where(cancelled | diverted, np.nan, arr_delay.astype(float))
    actual_dep = sched_dep + _td(dep_f)
    actual_arr = sched_arr + _td(arr_f)
    taxi = np.clip(rng.normal(24, 6, n), 12, 45)
    air_time = np.rint(np.maximum(25, sched_elapsed + arr_delay - dep_delay - taxi))
    air_time = np.where(cancelled | diverted, np.nan, air_time)

    flight_number = ((o_idx * 37 + d_idx * 91 + hour * 13 + a_idx * 101 + (minute // 5) * 7) % 8900) + 100
    fleet = (share * 3000).astype(int) + 30
    tail = np.char.add(np.char.add("N", (100 + rng.integers(0, fleet[a_idx])).astype(str)),
                       air_codes[a_idx])

    def cause(k):
        return np.where(delayed, alloc[:, k], np.nan)

    truth = pd.DataFrame({
        "flight_date": pd.Series(days[day_idx]),
        "airline_code": air_codes[a_idx],
        "airline_name": air_names[a_idx],
        "flight_number": flight_number,
        "tail_number": tail,
        "origin": codes[o_idx],
        "destination": codes[d_idx],
        "scheduled_dep": sched_dep,
        "actual_dep": actual_dep,
        "scheduled_arr": sched_arr,
        "actual_arr": actual_arr,
        "dep_delay": dep_f,
        "arr_delay": arr_f,
        "cancelled": cancelled.astype(int),
        "cancellation_code": np.where(cancel_code == "", None, cancel_code),
        "diverted": diverted.astype(int),
        "distance": distance,
        "air_time": air_time,
        "carrier_delay": cause(0),
        "weather_delay": cause(1),
        "nas_delay": cause(2),
        "security_delay": cause(3),
        "late_aircraft_delay": cause(4),
    })
    key = ["flight_date", "airline_code", "flight_number", "origin", "destination", "scheduled_dep"]
    return truth.drop_duplicates(subset=key).reset_index(drop=True)


def make_raw(truth: pd.DataFrame, seed: int = RANDOM_SEED) -> pd.DataFrame:
    """Inject realistic data-quality problems into the clean table."""
    rng = np.random.default_rng(seed + 1)
    raw = truth.sort_values("scheduled_dep", kind="stable").reset_index(drop=True)

    def pick(p: float) -> np.ndarray:
        return rng.random(len(raw)) < p

    for c in ["scheduled_dep", "actual_dep", "scheduled_arr", "actual_arr"]:
        raw[c] = raw[c].dt.strftime("%Y-%m-%d %H:%M")
    raw["flight_date"] = raw["flight_date"].dt.strftime("%Y-%m-%d")

    # mixed date formats
    m = pick(0.03)
    raw.loc[m, "flight_date"] = pd.to_datetime(raw.loc[m, "flight_date"]).dt.strftime("%m/%d/%Y")

    # inconsistent codes (case, stray whitespace)
    m = pick(0.02)
    raw.loc[m, "airline_code"] = raw.loc[m, "airline_code"].str.lower() + " "
    m = pick(0.02)
    raw.loc[m, "origin"] = " " + raw.loc[m, "origin"].str.lower()
    m = pick(0.02)
    raw.loc[m, "destination"] = raw.loc[m, "destination"].str.lower()

    # airline-name variants and gaps
    def variant(name: str, k: int) -> str:
        options = [name.upper(), name.replace(" Air Lines", " Airlines"),
                   name.replace(" Airlines", "").replace(" Air Lines", "").replace(" Air", ""),
                   name.lower()]
        return options[k]

    idx = raw.index[pick(0.04)]
    raw.loc[idx, "airline_name"] = [variant(raw.at[i, "airline_name"], int(rng.integers(0, 4))) for i in idx]
    raw.loc[pick(0.01), "airline_name"] = np.nan

    # numeric columns as nullable ints -> object so we can plant text tokens
    int_cols = ["flight_number", "dep_delay", "arr_delay", "distance", "air_time",
                "carrier_delay", "weather_delay", "nas_delay", "security_delay",
                "late_aircraft_delay", "cancelled", "diverted"]
    for c in int_cols:
        raw[c] = raw[c].astype("Int64").astype(object)

    flew = (raw["cancelled"] == 0).to_numpy()
    raw.loc[pick(0.02) & flew, "dep_delay"] = "NA"       # text token, recoverable
    raw.loc[pick(0.0008) & flew, "dep_delay"] = 9999     # sentinel values
    raw.loc[pick(0.0008) & flew, "arr_delay"] = -999
    raw.loc[pick(0.005), "distance"] = pd.NA             # recoverable from coordinates
    m = pick(0.02)
    raw.loc[m, "cancelled"] = raw.loc[m, "cancelled"].map({1: "Y", 0: "N"})

    # invalid / impossible airports
    raw.loc[pick(0.0003), "destination"] = "XXX"
    m = pick(0.0003)
    raw.loc[m, "destination"] = raw.loc[m, "origin"]

    # exact duplicate rows
    dups = raw.sample(frac=0.004, random_state=seed)
    raw = pd.concat([raw, dups]).sort_values("scheduled_dep", kind="stable").reset_index(drop=True)
    return raw[RAW_COLUMNS]


def main() -> None:
    RAW_FILE.parent.mkdir(parents=True, exist_ok=True)
    REF_DIR.mkdir(parents=True, exist_ok=True)
    airlines, airports = reference_frames()
    airlines.to_csv(REF_DIR / "airlines.csv", index=False)
    airports.to_csv(REF_DIR / "airports.csv", index=False)

    truth = generate_truth()
    raw = make_raw(truth)
    raw.to_csv(RAW_FILE, index=False, na_rep="")

    done = truth[(truth.cancelled == 0) & (truth.diverted == 0)]
    print(f"Generated {len(raw):,} raw rows ({len(truth):,} unique flights) -> {RAW_FILE}")
    print(f"  delayed (15+ min arrival): {(done.arr_delay >= 15).mean():.1%}   "
          f"cancelled: {truth.cancelled.mean():.2%}   diverted: {truth.diverted.mean():.2%}")


if __name__ == "__main__":
    main()
