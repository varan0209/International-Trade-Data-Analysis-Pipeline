"""
Data Cleaning — base sanitization for shipments table
Original project comments:
- Load Excel, normalize columns, types, and dates; standardize units/numbers.

my note: do minimal, correct, idempotent cleaning that every downstream step can rely on.
"""
from typing import List
from pathlib import Path
import pandas as pd
import numpy as np

from config import INPUT_EXCEL

# Allowed unit normalization mapping
_UNIT_MAP = {
    "PCS": "PCS", "PC": "PCS", "NOS": "PCS", "PIECE": "PCS", "PIECES": "PCS", "NO": "PCS", "NUMBER": "PCS", "NUMBERS": "PCS",
    "SET": "SET", "SETS": "SET",
    "KG": "KG", "KGS": "KG", "KILOGRAM": "KG", "KILOGRAMS": "KG",
    "MT": "MT", "TON": "MT", "TONS": "MT", "METRIC TON": "MT", "METRIC TONS": "MT",
    "LTR": "L", "L": "L", "LITRE": "L", "LITRES": "L", "LITER": "L", "LITERS": "L",
}


def _normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    # my note: create a consistent snake_case naming
    out = df.copy()
    out.columns = (
        out.columns
        .str.strip()
        .str.lower()
        .str.replace(r"[^a-z0-9]+", "_", regex=True)
        .str.strip("_")
    )
    return out


def _ensure_date_and_year(df: pd.DataFrame) -> pd.DataFrame:
    # my note: pick the first usable date-like column and normalize to 'date_of_shipment' + derive 'ship_year'
    date_candidates = [
        "date_of_shipment", "date", "date_of_import", "date_of_export", "shipment_date"
    ]
    df = df.copy()
    found = next((c for c in date_candidates if c in df.columns), None)

    if found is not None:
        df["date_of_shipment"] = pd.to_datetime(df[found], errors="coerce", dayfirst=True)
    else:
        # create an empty column if no date available (downstream SQL can still run on other fields)
        df["date_of_shipment"] = pd.NaT

    # Helpful time parts
    df["year"] = df["date_of_shipment"].dt.year
    df["month"] = df["date_of_shipment"].dt.month
    df["quarter"] = df["date_of_shipment"].dt.quarter

    # Canonical analysis year (used by SQL if needed)
    df["ship_year"] = df["year"].astype("Int64")

    return df


def _to_numeric(df: pd.DataFrame, cols: List[str]) -> pd.DataFrame:
    # my note: strip commas/currency and coerce to numeric safely
    out = df.copy()
    for c in cols:
        if c in out.columns:
            out[c] = (
                out[c]
                .astype(str)
                .str.replace(r"[^\d\.\-]", "", regex=True)  # remove currency symbols, commas, etc.
                .replace({"": np.nan})
            )
            out[c] = pd.to_numeric(out[c], errors="coerce")
    return out


def _ensure_quantity(df: pd.DataFrame) -> pd.DataFrame:
    # my note: guarantee a 'quantity' column; fall back from common variants; also create 'effective_quantity'
    out = df.copy()
    if "quantity" not in out.columns:
        for cand in ["qty", "quantity_pcs", "quantity_units", "qty_units", "qty_pcs"]:
            if cand in out.columns:
                out["quantity"] = out[cand]
                break
        else:
            out["quantity"] = np.nan

    # numeric-ize quantity
    out = _to_numeric(out, ["quantity"])

    # effective_quantity is used later for Landed Cost per Unit checks
    if "effective_quantity" not in out.columns:
        out["effective_quantity"] = out["quantity"]

    return out


def _ensure_hsn(df: pd.DataFrame) -> pd.DataFrame:
    # my note: standardize HSN → 'hsn_code' from common variants
    out = df.copy()
    if "hsn_code" not in out.columns:
        for cand in ["hsn", "hs_code", "hsncode", "hsn_code_1"]:
            if cand in out.columns:
                out["hsn_code"] = out[cand]
                break
        else:
            out["hsn_code"] = pd.NA

    out["hsn_code"] = (
        out["hsn_code"]
        .astype("string")
        .str.strip()
        .replace({"": pd.NA, "nan": pd.NA, "none": pd.NA, "None": pd.NA})
    )
    return out


def _ensure_unit_and_standardize(df: pd.DataFrame) -> pd.DataFrame:
    # my note: if 'unit' is missing, copy from a sensible candidate and always produce 'unit_standardized'
    out = df.copy()

    # If 'unit' missing, try alternatives then create it so downstream is stable
    if "unit" not in out.columns:
        for cand in ["uom", "units", "unit_of_measure", "unit_of_measure_1"]:
            if cand in out.columns:
                out["unit"] = out[cand]
                break
        else:
            out["unit"] = pd.NA

    # Standardized form
    out["unit_standardized"] = (
        out["unit"]
        .astype("string")
        .str.strip()
        .str.upper()
        .map(_UNIT_MAP)
        .fillna(out["unit"].astype("string").str.upper().str.strip())
    )
    return out


def _trim_texts(df: pd.DataFrame) -> pd.DataFrame:
    # my note: trim common text columns so regex/NLP has clean inputs
    out = df.copy()
    for col in [
        "goods_description",
        "hsn_description",
        "supplier_name_and_address",
        "hsn_code",
        "unit",
    ]:
        if col in out.columns:
            out[col] = out[col].astype("string").str.strip()
    return out


def clean_base(input_excel: Path = INPUT_EXCEL) -> pd.DataFrame:
    # my note: top-level cleaner, returns a clean dataframe ready for parsing/feature-eng
    df = pd.read_excel(input_excel, engine="openpyxl")

    # 1) normalize column names
    df = _normalize_columns(df)

    # 2) ensure a stable date + ship_year
    df = _ensure_date_and_year(df)

    # 3) numeric columns (after normalization, typical names look like below)
    numeric_cols = [
        "quantity",
        "unit_price_inr",
        "total_value_inr",
        "duty_paid_inr",
        "grand_total_inr",  # present later sometimes; safe to coerce if exists
    ]
    df = _to_numeric(df, numeric_cols)

    # 4) ensure quantity & effective_quantity
    df = _ensure_quantity(df)

    # 5) standardize HSN into 'hsn_code'
    df = _ensure_hsn(df)

    # 6) unit → unit_standardized (even if raw column has a different name)
    df = _ensure_unit_and_standardize(df)

    # 7) trim text columns used by parsers
    df = _trim_texts(df)

    # my note: do not drop rows here; downstream handles safe math (COALESCE etc.)
    return df
