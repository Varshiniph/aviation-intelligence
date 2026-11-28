"""Clean the raw flight file into an analysis-ready table and a data-quality report.

Every fix is counted, so the report shows exactly what was wrong with the raw data
and what was done about it.  Delay values that are missing or implausible are
recovered from the timestamps wherever possible instead of being thrown away.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from config import CLEAN_FILE, DELAY_THRESHOLD_MIN, DQ_REPORT, RAW_FILE, REF_DIR
from src.utils import SEASON_BY_MONTH, haversine_miles

NA_TOKENS = ["", "NA", "N/A", "NULL", "null", "nan", "NaN", "None", "-"]
CAUSE_COLS = ["carrier_delay", "weather_delay", "nas_delay", "security_delay", "late_aircraft_delay"]
CAUSE_LABELS = ["Carrier", "Weather", "NAS / Air Traffic", "Security", "Late Aircraft"]
CANCEL_REASON = {"A": "Carrier", "B": "Weather", "C": "NAS / Air Traffic", "D": "Security"}
TIME_COLS = ["scheduled_dep", "actual_dep", "scheduled_arr", "actual_arr"]

FINAL_COLUMNS = [
    "flight_id", "flight_date", "airline_code", "flight_number", "tail_number",
    "origin", "destination", "route", "distance_miles", "distance_band",
    "scheduled_dep", "actual_dep", "scheduled_arr", "actual_arr",
    "dep_hour", "time_of_day", "dep_delay_min", "arr_delay_min", "air_time_min",
    "cancelled", "cancellation_code", "cancellation_reason", "diverted",
    "carrier_delay", "weather_delay", "nas_delay", "security_delay", "late_aircraft_delay",
    "flight_status", "is_completed", "is_delayed", "is_on_time", "is_dep_delayed",
    "delay_bucket", "primary_delay_cause",
]


def _drop(df: pd.DataFrame, mask, label: str, log: dict) -> pd.DataFrame:
    mask = pd.Series(np.asarray(mask), index=df.index)
    log[label] = int(mask.sum())
    return df.loc[~mask].reset_index(drop=True)


def clean(raw_path=RAW_FILE, out_path=CLEAN_FILE, report_path=DQ_REPORT) -> dict:
    log: dict = {}
    df = pd.read_csv(raw_path, dtype=str, keep_default_na=False)
    log["rows_raw"] = int(len(df))

    # 1. whitespace, NA tokens, code normalisation ---------------------------
    raw_codes = df[["airline_code", "origin", "destination"]].copy()
    for c in df.columns:
        df[c] = df[c].str.strip()
    df = df.replace({t: np.nan for t in NA_TOKENS})
    log["missing_cells_before"] = {c: int(v) for c, v in df.isna().sum().items() if v}
    for c in ["airline_code", "origin", "destination"]:
        df[c] = df[c].str.upper()
    log["codes_normalised"] = int((raw_codes.ne(df[["airline_code", "origin", "destination"]])).any(axis=1).sum())

    # 2. dates and timestamps -------------------------------------------------
    log["mixed_format_dates"] = int(df["flight_date"].str.contains("/", na=False).sum())
    df["flight_date"] = pd.to_datetime(df["flight_date"], format="mixed", errors="coerce")
    for c in TIME_COLS:
        df[c] = pd.to_datetime(df[c], format="%Y-%m-%d %H:%M", errors="coerce")
    df = _drop(df, df[["scheduled_dep", "scheduled_arr", "airline_code", "origin", "destination", "flight_number"]]
               .isna().any(axis=1), "dropped_missing_key_fields", log)
    # the scheduled departure timestamp is the authoritative date
    sched_day = df["scheduled_dep"].dt.normalize()
    log["flight_date_disagrees_with_timestamp"] = int((df["flight_date"] != sched_day).sum())
    df["flight_date"] = sched_day

    # 3. numeric / flag columns -----------------------------------------------
    for c in ["flight_number", "dep_delay", "arr_delay", "distance", "air_time", *CAUSE_COLS]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    flag_map = {"1": 1, "0": 0, "Y": 1, "N": 0, "YES": 1, "NO": 0, "TRUE": 1, "FALSE": 0}
    log["cancel_flag_text_values"] = int(df["cancelled"].isin(["Y", "N", "YES", "NO", "TRUE", "FALSE"]).sum())
    for c in ["cancelled", "diverted"]:
        df[c] = df[c].str.upper().map(flag_map)
    log["flags_defaulted_to_zero"] = int(df[["cancelled", "diverted"]].isna().sum().sum())
    df[["cancelled", "diverted"]] = df[["cancelled", "diverted"]].fillna(0).astype(int)

    # 4. referential integrity -------------------------------------------------
    airlines = pd.read_csv(REF_DIR / "airlines.csv")
    airports = pd.read_csv(REF_DIR / "airports.csv")
    df = _drop(df, ~df["airline_code"].isin(airlines["airline_code"]), "dropped_unknown_airline", log)
    df = _drop(df, ~(df["origin"].isin(airports["airport_code"]) & df["destination"].isin(airports["airport_code"])),
               "dropped_unknown_airport", log)
    df = _drop(df, df["origin"] == df["destination"], "dropped_same_origin_destination", log)

    # 5. duplicates -----------------------------------------------------------
    key = ["flight_date", "airline_code", "flight_number", "origin", "destination", "scheduled_dep"]
    df = _drop(df, df.duplicated(subset=key, keep="first"), "duplicate_rows_removed", log)

    # 6. airline names from the reference table --------------------------------
    names = df["airline_code"].map(airlines.set_index("airline_code")["airline_name"])
    log["airline_names_standardised"] = int((df["airline_name"] != names).sum())
    df = df.drop(columns=["airline_name"])

    # 7. distance from airport coordinates when missing -------------------------
    coords = airports.set_index("airport_code")[["latitude", "longitude"]]
    o, d = coords.loc[df["origin"]].to_numpy(), coords.loc[df["destination"]].to_numpy()
    calc_dist = np.rint(haversine_miles(o[:, 0], o[:, 1], d[:, 0], d[:, 1]))
    miss = df["distance"].isna()
    log["distance_recovered_from_coordinates"] = int(miss.sum())
    df.loc[miss, "distance"] = calc_dist[miss.to_numpy()]

    # 8. cancelled / diverted flights carry no actuals ---------------------------
    cancelled = df["cancelled"] == 1
    df.loc[cancelled, "diverted"] = 0
    diverted = df["diverted"] == 1
    leaked = cancelled & df[["actual_dep", "actual_arr", "dep_delay", "arr_delay"]].notna().any(axis=1)
    log["cancelled_rows_with_actuals_nulled"] = int(leaked.sum())
    for col in ["actual_dep", "actual_arr"]:
        df.loc[cancelled, col] = pd.NaT
    for col in ["dep_delay", "arr_delay", "air_time", *CAUSE_COLS]:
        df.loc[cancelled, col] = np.nan
    df.loc[diverted & ~cancelled, "actual_arr"] = pd.NaT
    for col in ["arr_delay", "air_time", *CAUSE_COLS]:
        df.loc[diverted & ~cancelled, col] = np.nan

    # 9. delays: reject sentinels, then recover/verify from timestamps -----------
    dep_calc = (df["actual_dep"] - df["scheduled_dep"]).dt.total_seconds() / 60
    arr_calc = (df["actual_arr"] - df["scheduled_arr"]).dt.total_seconds() / 60
    for col, calc in (("dep_delay", dep_calc), ("arr_delay", arr_calc)):
        bad = df[col].notna() & ~df[col].between(-120, 1440)
        log[f"{col}_out_of_range_rejected"] = int(bad.sum())
        df.loc[bad, col] = np.nan
        fill = df[col].isna() & calc.notna()
        log[f"{col}_recovered_from_timestamps"] = int(fill.sum())
        df.loc[fill, col] = calc[fill].round()
        disagree = calc.notna() & df[col].notna() & ((df[col] - calc).abs() > 1)
        log[f"{col}_disagrees_with_timestamps_fixed"] = int(disagree.sum())
        df.loc[disagree, col] = calc[disagree].round()

    cancelled = df["cancelled"] == 1
    diverted = (df["diverted"] == 1) & ~cancelled
    completed = ~cancelled & ~diverted
    df = _drop(df, ~cancelled & df["dep_delay"].isna(), "dropped_no_departure_info", log)
    cancelled = df["cancelled"] == 1
    diverted = (df["diverted"] == 1) & ~cancelled
    completed = ~cancelled & ~diverted
    df = _drop(df, completed & df["arr_delay"].isna(), "dropped_no_arrival_info", log)

    # 10. delay causes (only 15+ minute arrival delays are attributed) ------------
    cancelled = df["cancelled"] == 1
    diverted = (df["diverted"] == 1) & ~cancelled
    completed = ~cancelled & ~diverted
    delayed = completed & (df["arr_delay"] >= DELAY_THRESHOLD_MIN)
    for c in CAUSE_COLS:
        df[c] = df[c].fillna(0).clip(lower=0)
    df.loc[~delayed, CAUSE_COLS] = 0
    cause_sum = df[CAUSE_COLS].sum(axis=1)
    log["delayed_flights_cause_sum_mismatch"] = int((delayed & (cause_sum != df["arr_delay"])).sum())

    # 11. derived features -------------------------------------------------------
    df["is_completed"] = completed.astype(int)
    df["is_delayed"] = delayed.astype(int)
    df["is_on_time"] = (completed & (df["arr_delay"] < DELAY_THRESHOLD_MIN)).astype(int)
    df["is_dep_delayed"] = ((~cancelled) & (df["dep_delay"] >= DELAY_THRESHOLD_MIN)).astype(int)
    df["flight_status"] = np.select([cancelled, diverted, delayed], ["Cancelled", "Diverted", "Delayed"], "On-time")

    df["route"] = df["origin"] + "-" + df["destination"]
    df["distance_miles"] = df["distance"].astype(int)
    df["distance_band"] = np.select([df["distance_miles"] < 500, df["distance_miles"] < 1500],
                                    ["Short (<500 mi)", "Medium (500-1,499 mi)"], "Long (1,500+ mi)")
    df["dep_hour"] = df["scheduled_dep"].dt.hour
    h = df["dep_hour"]
    df["time_of_day"] = np.select([(h >= 5) & (h <= 8), (h >= 9) & (h <= 11), (h >= 12) & (h <= 16), (h >= 17) & (h <= 20)],
                                  ["Early morning (5-8)", "Morning (9-11)", "Afternoon (12-16)", "Evening (17-20)"],
                                  "Night (21-4)")
    arr = df["arr_delay"]
    df["delay_bucket"] = np.select(
        [~completed, arr <= 0, arr < 15, arr < 45, arr < 120],
        ["Cancelled / diverted", "On time or early", "Minor (1-14 min)", "Moderate (15-44 min)", "Severe (45-119 min)"],
        "Extreme (120+ min)")
    cause_arr = df[CAUSE_COLS].to_numpy()
    primary = np.array(CAUSE_LABELS)[cause_arr.argmax(axis=1)]
    df["primary_delay_cause"] = np.where(delayed, np.where(cause_arr.sum(axis=1) > 0, primary, "Unattributed"), None)
    df["cancellation_reason"] = df["cancellation_code"].map(CANCEL_REASON)
    df.loc[~cancelled, ["cancellation_code", "cancellation_reason"]] = None

    df = df.rename(columns={"dep_delay": "dep_delay_min", "arr_delay": "arr_delay_min", "air_time": "air_time_min"})
    df = df.sort_values(["scheduled_dep", "airline_code", "flight_number"]).reset_index(drop=True)
    df["flight_id"] = np.arange(1, len(df) + 1)
    df = df[FINAL_COLUMNS]

    # 12. validate, write -----------------------------------------------------------
    checks = validate(df)
    log["validation"] = checks
    log["rows_clean"] = int(len(df))
    log["rows_removed_total"] = log["rows_raw"] - log["rows_clean"]
    log["date_range"] = [str(df["flight_date"].min().date()), str(df["flight_date"].max().date())]
    log["airlines"] = int(df["airline_code"].nunique())
    log["airports"] = int(pd.concat([df["origin"], df["destination"]]).nunique())
    log["routes"] = int(df["route"].nunique())

    out = df.copy()
    out["flight_date"] = out["flight_date"].dt.strftime("%Y-%m-%d")
    for c in TIME_COLS:
        out[c] = out[c].dt.strftime("%Y-%m-%d %H:%M:%S")
    for c in ["flight_number", "dep_delay_min", "arr_delay_min", "air_time_min", *CAUSE_COLS]:
        out[c] = out[c].round().astype("Int64")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(out_path, index=False)

    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(log, indent=2, default=int), encoding="utf-8")
    return log


def validate(df: pd.DataFrame) -> dict[str, bool]:
    """Integrity checks on the cleaned table (also used by the test-suite)."""
    delayed = df["is_delayed"] == 1
    cancelled = df["cancelled"] == 1
    return {
        "flight_id_unique": bool(df["flight_id"].is_unique),
        "no_duplicate_flights": not df.duplicated(
            subset=["flight_date", "airline_code", "flight_number", "origin", "destination", "scheduled_dep"]).any(),
        "origin_differs_from_destination": bool((df["origin"] != df["destination"]).all()),
        "cancelled_have_no_actuals": bool(df.loc[cancelled, ["actual_dep", "actual_arr", "arr_delay_min"]].isna().all().all()),
        "completed_have_arrival_delay": bool(df.loc[df["is_completed"] == 1, "arr_delay_min"].notna().all()),
        "delays_within_range": bool(all(
            df[c].dropna().between(-120, 1440).all() for c in ["dep_delay_min", "arr_delay_min"])),
        "causes_sum_to_delay": bool((df.loc[delayed, CAUSE_COLS].sum(axis=1) == df.loc[delayed, "arr_delay_min"]).all()),
        "no_causes_on_undelayed": bool((df.loc[~delayed, CAUSE_COLS].sum(axis=1) == 0).all()),
        "status_flags_consistent": bool((df["is_completed"] + df["cancelled"] + (df["flight_status"] == "Diverted")).eq(1).all()),
    }


if __name__ == "__main__":
    print(json.dumps(clean(), indent=2, default=int))
