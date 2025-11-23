"""
Siddharth Associates — Trade Pipeline Configuration
Original project comments:
- Centralize constants and tunables for paths, DB, and behavior.

my note: keep all knobs in one place so runs are repeatable and reviewable.
"""
from pathlib import Path

# my note: project root is inferred from this file's location
PROJECT_ROOT = Path(__file__).parent.resolve()

# Paths
DATA_RAW_DIR = PROJECT_ROOT / "data" / "raw"
DATA_PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
DASHBOARD_DIR = PROJECT_ROOT / "dashboards"
EXPORTS_DIR = DASHBOARD_DIR / "exports"
SQL_DIR = PROJECT_ROOT / "sql"

# Input files
INPUT_EXCEL = DATA_RAW_DIR / "Siddharth_Associates_sample data 2.xlsx"   # my note: place downloaded file here

# Processed output
CLEANED_CSV = DATA_PROCESSED_DIR / "trade_cleaned.csv"

# Database
# my note: default to SQLite for zero-config local use
DB_URL = f"sqlite:///{(PROJECT_ROOT / 'trade_analysis.sqlite').as_posix()}"

# Load behavior
WRITE_IF_EXISTS = "replace"  # "replace" or "append"
DB_TABLE = "shipments"

# Plot/Export
PDF_EXPORT_PATH = EXPORTS_DIR / "trade_dashboard.pdf"

# Chunking
TO_SQL_CHUNKSIZE = 5000

# Safety flags
RAISE_ON_PARSING_ERROR = False  # my note: set True to fail fast for debugging
