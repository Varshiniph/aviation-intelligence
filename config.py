"""Central configuration for the Aviation Intelligence project."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent

DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
REF_DIR = DATA_DIR / "reference"
DB_PATH = DATA_DIR / "aviation.db"

SQL_DIR = ROOT / "sql"
REPORT_DIR = ROOT / "reports"
FIG_DIR = REPORT_DIR / "figures"
TABLE_DIR = REPORT_DIR / "tables"
POWERBI_DIR = ROOT / "powerbi" / "exports"

RAW_FILE = RAW_DIR / "flights_raw.csv"
CLEAN_FILE = PROCESSED_DIR / "flights_clean.csv"
DQ_REPORT = REPORT_DIR / "data_quality_report.json"

# US DOT definition: a flight is "delayed" when it arrives 15+ minutes late.
DELAY_THRESHOLD_MIN = 15

# Synthetic-data settings (only used by src/generate_data.py)
RANDOM_SEED = 42
N_FLIGHTS = 120_000
YEAR = 2025
