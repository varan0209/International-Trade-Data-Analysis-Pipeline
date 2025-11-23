# tools/quick_check.py
# my note: sanity checks so we know parsing & engineering worked

from pathlib import Path
import pandas as pd
from sqlalchemy import create_engine, text  # <-- text() is required on SQLAlchemy 2.x

print("== Quick Checks ==")

# 1) CSV checks
csv_path = Path(r".\data\processed\trade_cleaned.csv")
if not csv_path.exists():
    raise FileNotFoundError(f"Processed CSV not found: {csv_path.resolve()} — run `python runner.py` first.")

df = pd.read_csv(csv_path, low_memory=False)
print(f"Rows: {len(df):,}")
print("Columns:", ", ".join(sorted(df.columns)[:25]), "...")

must_have = [
    "date_of_shipment","ship_year","hsn_code","unit_standardized",
    "grand_total_inr","landed_cost_per_unit","model_number","capacity_ml",
    "supplier_name_and_address"
]
missing = [c for c in must_have if c not in df.columns]
print("Missing expected cols:", missing if missing else "None")

# parse coverage
coverage = {
    "model_number_non_null": int(df["model_number"].notna().sum()) if "model_number" in df else 0,
    "capacity_ml_non_null" : int(df["capacity_ml"].notna().sum()) if "capacity_ml" in df else 0,
    "material_type_non_null": int(df["material_type"].notna().sum()) if "material_type" in df else 0,
}
print("Parsed-field coverage:", coverage)

# duty % sanity
if "total_value_inr" in df and "duty_paid_inr" in df:
    duty_pct = (df["duty_paid_inr"].fillna(0) / df["total_value_inr"].replace(0, pd.NA)).astype(float)
    finite = duty_pct.replace([pd.NA, float("inf")], pd.NA).notna().sum()
    print("Duty % – finite rows:", finite)

# 2) DB checks
db_path = Path("trade_analysis.sqlite")
if not db_path.exists():
    raise FileNotFoundError(f"DB not found: {db_path.resolve()} — run `python runner.py` first.")

engine = create_engine(f"sqlite:///{db_path.as_posix()}")
with engine.connect() as conn:
    n_ship = conn.execute(text("SELECT COUNT(*) FROM shipments")).scalar()
    yr_min, yr_max = conn.execute(text("SELECT MIN(ship_year), MAX(ship_year) FROM shipments")).fetchone()

print(f"DB shipments: {n_ship:,}, years: {yr_min}–{yr_max}")
print("OK ✓")
