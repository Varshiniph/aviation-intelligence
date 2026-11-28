"""Live flight status (optional advanced feature).

Two providers are supported behind one interface:

* OpenSky Network  - free, no key for anonymous use, live *aircraft positions* and
                     recent arrivals/departures per airport (ICAO codes).
* AviationStack    - free tier with a key (env AVIATIONSTACK_KEY): live schedule,
                     delay minutes and status per flight.

    python -m src.api.flight_status --provider opensky --airport KORD
    AVIATIONSTACK_KEY=... python -m src.api.flight_status --provider aviationstack --airport ORD

Requires outbound internet access.  Never commit API keys; keep them in the environment.
"""
from __future__ import annotations

import argparse
import os
import time

import pandas as pd
import requests

OPENSKY_URL = "https://opensky-network.org/api"
AVIATIONSTACK_URL = "https://api.aviationstack.com/v1/flights"


def opensky_departures(icao: str, hours_back: int = 2) -> pd.DataFrame:
    """Recent departures from an airport (ICAO code, e.g. KORD)."""
    end = int(time.time())
    resp = requests.get(f"{OPENSKY_URL}/flights/departure",
                        params={"airport": icao, "begin": end - hours_back * 3600, "end": end}, timeout=30)
    resp.raise_for_status()
    df = pd.DataFrame(resp.json())
    if df.empty:
        return df
    df["first_seen"] = pd.to_datetime(df["firstSeen"], unit="s", utc=True)
    df["last_seen"] = pd.to_datetime(df["lastSeen"], unit="s", utc=True)
    return df[["icao24", "callsign", "estDepartureAirport", "estArrivalAirport", "first_seen", "last_seen"]]


def aviationstack_flights(airport_iata: str, limit: int = 100) -> pd.DataFrame:
    """Live departures with delay minutes (needs AVIATIONSTACK_KEY)."""
    key = os.environ.get("AVIATIONSTACK_KEY")
    if not key:
        raise RuntimeError("Set the AVIATIONSTACK_KEY environment variable (free key at aviationstack.com).")
    resp = requests.get(AVIATIONSTACK_URL,
                        params={"access_key": key, "dep_iata": airport_iata, "limit": limit}, timeout=30)
    resp.raise_for_status()
    rows = []
    for item in resp.json().get("data", []):
        rows.append({
            "flight": (item.get("flight") or {}).get("iata"),
            "airline": (item.get("airline") or {}).get("iata"),
            "status": item.get("flight_status"),
            "origin": (item.get("departure") or {}).get("iata"),
            "destination": (item.get("arrival") or {}).get("iata"),
            "scheduled_dep": (item.get("departure") or {}).get("scheduled"),
            "dep_delay_min": (item.get("departure") or {}).get("delay"),
            "arr_delay_min": (item.get("arrival") or {}).get("delay"),
        })
    return pd.DataFrame(rows)


def live_delay_summary(df: pd.DataFrame, threshold: int = 15) -> dict:
    """Quick live KPIs from an AviationStack frame."""
    if df.empty:
        return {"flights": 0}
    d = pd.to_numeric(df["dep_delay_min"], errors="coerce").fillna(0)
    return {"flights": int(len(df)), "delayed_pct": round(100 * (d >= threshold).mean(), 1),
            "avg_dep_delay_min": round(float(d.mean()), 1),
            "cancelled": int((df["status"] == "cancelled").sum())}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--provider", choices=["opensky", "aviationstack"], default="opensky")
    ap.add_argument("--airport", required=True, help="ICAO for opensky (KORD), IATA for aviationstack (ORD)")
    args = ap.parse_args()
    if args.provider == "opensky":
        df = opensky_departures(args.airport)
        print(df.head(20).to_string(index=False) if not df.empty else "No recent departures returned.")
    else:
        df = aviationstack_flights(args.airport)
        print(df.head(20).to_string(index=False))
        print(live_delay_summary(df))


if __name__ == "__main__":
    main()
