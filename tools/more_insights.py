# tools/more_insights.py
# my note: deeper analytics to complement the SQL & PDF
from pathlib import Path
import pandas as pd
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
csv_path = ROOT / "data" / "processed" / "trade_cleaned.csv"
out_dir = ROOT / "data" / "processed"
out_dir.mkdir(parents=True, exist_ok=True)

df = pd.read_csv(csv_path, low_memory=False)

# ---- helpers ---------------------------------------------------------------
def _pick_quantity_column(frame: pd.DataFrame) -> str:
    for c in ["effective_quantity", "quantity", "qty"]:
        if c in frame.columns:
            return c
    return None

def _pick_price_column(frame: pd.DataFrame) -> str:
    # prefer a true unit price if present; else use landed cost per unit
    for c in ["unit_price_inr", "unit_price_usd", "landed_cost_per_unit"]:
        if c in frame.columns:
            return c
    return None

# ---- 1) Model-level price dispersion across suppliers ----------------------
price_col = _pick_price_column(df)
qty_col = _pick_quantity_column(df)

if price_col is None:
    raise RuntimeError("No usable price column found (expected unit_price_inr / unit_price_usd / landed_cost_per_unit).")

# Keep only rows with model_number & supplier for fair comparison
m = df.copy()
m = m[m["model_number"].notna() & m["supplier_name_and_address"].notna()]
m = m[np.isfinite(m[price_col])]

# Compute supplier-level median price per model
grp = m.groupby(["model_number", "supplier_name_and_address"], dropna=False)[price_col].median().reset_index()
grp = grp.rename(columns={price_col: "supplier_median_price"})

# Compute model-wide median
model_med = grp.groupby("model_number")["supplier_median_price"].median().rename("model_median_price")
grp = grp.merge(model_med, on="model_number", how="left")

grp["abs_diff"] = (grp["supplier_median_price"] - grp["model_median_price"]).abs()
grp["pct_diff_vs_model"] = np.where(
    grp["model_median_price"].replace(0, np.nan).notna(),
    100.0 * grp["abs_diff"] / grp["model_median_price"].replace(0, np.nan),
    np.nan
)

# Flag suppliers whose median deviates > 20% from model median
grp["price_outlier_flag"] = grp["pct_diff_vs_model"] > 20.0

dispersion_out = out_dir / "insights_top_models_price_dispersion.csv"
grp.sort_values(["pct_diff_vs_model"], ascending=False).to_csv(dispersion_out, index=False)

# ---- 2) Capacity leaders (which capacities move the most volume) -----------
cap = df.copy()
cap = cap[cap["capacity_ml"].notna()]
if qty_col:
    cap["volume"] = pd.to_numeric(cap[qty_col], errors="coerce")
else:
    cap["volume"] = 1  # fallback: treat each row as 1

cap_agg = cap.groupby("capacity_ml", dropna=False)["volume"].sum().reset_index()
cap_agg = cap_agg.sort_values("volume", ascending=False)

capacity_out = out_dir / "insights_capacity_rank.csv"
cap_agg.to_csv(capacity_out, index=False)

# ---- 3) Duty anomalies (distribution + z-scores) ---------------------------
duty = df.copy()
if "duty_percentage" not in duty.columns:
    duty["duty_percentage"] = duty["duty_paid_inr"] / duty["total_value_inr"].replace(0, np.nan)

dp = duty["duty_percentage"]
mu = dp.replace([np.inf, -np.inf], np.nan).mean(skipna=True)
sigma = dp.replace([np.inf, -np.inf], np.nan).std(skipna=True)
duty["duty_z"] = (dp - mu) / sigma

# flag: |z| > 2 (tunable)
duty["duty_outlier_flag"] = duty["duty_z"].abs() > 2

duty_cols = [
    "date_of_shipment","ship_year","hsn_code","goods_description","supplier_name_and_address",
    "total_value_inr","duty_paid_inr","duty_percentage","duty_z","duty_outlier_flag"
]
duty_out = out_dir / "insights_duty_anomalies.csv"
duty[duty_cols].to_csv(duty_out, index=False)

# ---- 4) Print a small summary ---------------------------------------------
print("Extra insights created:")
print(f"- Price dispersion per model/supplier -> {dispersion_out}")
print(f"- Capacity leaders by volume          -> {capacity_out}")
print(f"- Duty anomaly rows                   -> {duty_out}")
