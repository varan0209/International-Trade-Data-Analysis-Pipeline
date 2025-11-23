"""
Feature Engineering
Original project comments:
- Compute grand total, landed cost per unit, category/subcategory from HSN/keywords,
  duty% and anomaly flags; effective quantity using embedded packs.

my note: keep pure functions, make rules easy to extend, and protect against divide-by-zero.
"""
import pandas as pd
import numpy as np
from typing import Optional

def _hsn_prefix(hsn: Optional[str]) -> Optional[str]:
    if not isinstance(hsn, str) or not hsn.strip():
        return None
    digits = "".join([ch for ch in hsn if ch.isdigit()])
    return digits[:2] if digits else None

def _assign_category(desc: str, hsn_desc: str, hsn_code: str) -> str:
    text = f"{desc or ''} {hsn_desc or ''}".upper()
    prefix = _hsn_prefix(hsn_code) or ""
    # my note: HSN-driven defaults
    if prefix in {"70"}:
        return "Glass"
    if prefix in {"44"}:
        return "Wooden"
    if prefix in {"39"}:
        return "Plastic"
    if prefix in {"72", "73"}:
        return "Steel/Metal"
    if prefix in {"84"}:
        return "Machinery"
    if prefix in {"85"}:
        return "Electronics"

    # keyword fallback
    if "GLASS" in text:
        return "Glass"
    if "WOOD" in text or "WOODEN" in text:
        return "Wooden"
    if "PLASTIC" in text or "POLY" in text:
        return "Plastic"
    if "STEEL" in text or "SS " in text or text.endswith(" SS") or "STAINLESS" in text:
        return "Steel/Metal"
    if any(k in text for k in ["MOTOR", "PUMP", "MACHINE"]):
        return "Machinery"
    if any(k in text for k in ["PCB", "IC ", "TRANSISTOR", "ELECTRONIC", "ADAPTER", "CABLE"]):
        return "Electronics"
    return "Others"

def _assign_subcategory(category: str, desc: str) -> str:
    text = (desc or "").upper()
    if category == "Glass":
        if "BOROSILICATE" in text:
            return "Borosilicate"
        if "OPAL" in text or "OPALWARE" in text:
            return "Opalware"
        if "BOTTLE" in text:
            return "Bottle"
        if "JAR" in text:
            return "Jar"
    if category == "Wooden":
        if "SPOON" in text:
            return "Spoon"
        if "FORK" in text:
            return "Fork"
        if "CHOPSTICK" in text:
            return "Chopsticks"
        if "BOWL" in text:
            return "Bowl"
    if category == "Plastic":
        if "CONTAINER" in text:
            return "Container"
        if "BOTTLE" in text:
            return "Bottle"
        if "SHEET" in text:
            return "Sheet"
    if category == "Steel/Metal":
        if "SS" in text or "STAINLESS" in text:
            return "Stainless"
        if "PIPE" in text or "TUBE" in text:
            return "Pipe/Tube"
        if "SHEET" in text or "PLATE" in text:
            return "Sheet/Plate"
    if category == "Machinery":
        if "PUMP" in text:
            return "Pump"
        if "MOTOR" in text:
            return "Motor"
        if "COMPRESSOR" in text:
            return "Compressor"
    if category == "Electronics":
        if "ADAPTER" in text or "CHARGER" in text:
            return "Power/Adapter"
        if "CABLE" in text or "WIRE" in text:
            return "Cabling"
        if "SENSOR" in text:
            return "Sensor"
    return "Others"

def engineer_features(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()

    # my note: grand total
    if "total_value_inr" in out.columns and "duty_paid_inr" in out.columns:
        out["grand_total_inr"] = (out["total_value_inr"].fillna(0) + out["duty_paid_inr"].fillna(0))
    else:
        out["grand_total_inr"] = np.nan

    # my note: effective quantity with embedded packs when present
    if "quantity" in out.columns:
        out["embedded_quantity"] = out.get("embedded_quantity")
        out["effective_quantity"] = out.apply(
            lambda r: r["quantity"] * r["embedded_quantity"] if pd.notnull(r.get("embedded_quantity")) else r["quantity"],
            axis=1
        )
    else:
        out["effective_quantity"] = np.nan

    # Landed cost per unit (guard div-by-zero)
    out["landed_cost_per_unit"] = out.apply(
        lambda r: (r["grand_total_inr"] / r["effective_quantity"])
        if pd.notnull(r.get("grand_total_inr")) and pd.notnull(r.get("effective_quantity")) and r["effective_quantity"] > 0
        else np.nan,
        axis=1
    )

    # Category/Subcategory
    out["category"] = out.apply(
        lambda r: _assign_category(r.get("goods_description"), r.get("hsn_description"), r.get("hsn_code")),
        axis=1
    )
    out["sub_category"] = out.apply(lambda r: _assign_subcategory(r["category"], r.get("goods_description")), axis=1)

    # Duty percentage and anomaly flags
    out["duty_percentage"] = out.apply(
        lambda r: (r["duty_paid_inr"] / r["total_value_inr"]) if (pd.notnull(r.get("duty_paid_inr")) and pd.notnull(r.get("total_value_inr")) and r["total_value_inr"] > 0) else np.nan,
        axis=1
    )
    mean = out["duty_percentage"].mean(skipna=True)
    std = out["duty_percentage"].std(skipna=True)
    out["duty_anomaly_flag"] = out["duty_percentage"].apply(
        lambda v: True if (pd.notnull(v) and pd.notnull(std) and std > 0 and abs((v - mean) / std) > 2.0) else False
    )

    return out
