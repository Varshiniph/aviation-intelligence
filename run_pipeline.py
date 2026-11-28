"""Run the whole project end to end:  python run_pipeline.py

    1. generate (or skip if you supplied data/raw/flights_raw.csv)
    2. clean  -> data/processed/flights_clean.csv + reports/data_quality_report.json
    3. load   -> data/aviation.db (SQLite star schema, indexes, views)
    4. analyse-> reports/tables/*.csv, reports/figures/*.png, reports/key_findings.md
    5. export -> powerbi/exports/*.csv
"""
from __future__ import annotations

import argparse
import time

from config import RAW_FILE


def step(label: str, fn):
    t0 = time.time()
    print(f"\n=== {label} ===")
    out = fn()
    print(f"    done in {time.time() - t0:.1f}s")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-generate", action="store_true",
                    help="use the existing data/raw/flights_raw.csv (e.g. real BTS data)")
    args = ap.parse_args()

    from src import analysis, clean_data, generate_data, load_db, powerbi_export

    if args.skip_generate:
        if not RAW_FILE.exists():
            raise SystemExit(f"--skip-generate given but {RAW_FILE} does not exist")
    else:
        step("1/5 Generate synthetic data", generate_data.main)
    log = step("2/5 Clean data", clean_data.clean)
    print(f"    {log['rows_raw']:,} raw -> {log['rows_clean']:,} clean rows; validation ok: {all(log['validation'].values())}")
    counts = step("3/5 Build SQL database", load_db.build_db)
    print("    " + ", ".join(f"{k}={v:,}" for k, v in counts.items()))
    step("4/5 Analyse (SQL queries, charts, findings)", analysis.run)
    step("5/5 Export Power BI tables", powerbi_export.export)
    print("\nAll done. Open reports/key_findings.md and follow powerbi/DASHBOARD_GUIDE.md.")


if __name__ == "__main__":
    main()
