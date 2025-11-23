"""
Runner — end-to-end orchestration
Original project comments:
- Execute pipeline: clean → parse → feature engineer → save CSV → DB → SQL analyses → PDF export.

my note: one entrypoint to grade and operate; clear print logs for each stage.
"""
import sys
from pathlib import Path
import pandas as pd
import warnings

from config import (
    INPUT_EXCEL, DATA_PROCESSED_DIR, CLEANED_CSV,
    PDF_EXPORT_PATH
)
from src.cleaning.clean_base import clean_base
from src.parsing.parse_goods_description import parse_goods_description
from src.feature_engineering.features import engineer_features
from src.db.load_to_db import load_dataframe_to_db
from src.analysis.run_sql import execute_query_file


def main():
    try:
        print("==> Phase 1: Cleaning base data")
        df = clean_base(INPUT_EXCEL)
        print(f"   rows loaded: {len(df):,}")

        print("==> Phase 2: Parsing goods description")
        df = parse_goods_description(df)

        print("==> Phase 3: Feature engineering")
        df = engineer_features(df)

        # ---------- NEW: guarantee a DB-safe year column ----------
        # my note: ensure 'ship_year' exists so SQL can aggregate by year
        if "ship_year" not in df.columns:
            from pandas.api.types import is_datetime64_any_dtype as _is_dt

            # prefer any existing parsed 'year'
            if "year" in df.columns and df["year"].notna().any():
                df["ship_year"] = df["year"]
            else:
                df["ship_year"] = None

            # backfill from date_of_shipment if available
            if "date_of_shipment" in df.columns:
                if _is_dt(df["date_of_shipment"]):
                    df["ship_year"] = df["ship_year"].fillna(df["date_of_shipment"].dt.year)
                else:
                    tmp = pd.to_datetime(df["date_of_shipment"], errors="coerce", dayfirst=True)
                    df["ship_year"] = df["ship_year"].fillna(tmp.dt.year)

            # cast to nullable integer if possible
            try:
                df["ship_year"] = df["ship_year"].astype("Int64")
            except Exception:
                pass
        # ---------- END NEW ----------

        # ---------- UPDATED: guarantee robust 'hsn_code' ----------
        # my note: files use many spellings; normalize to 'hsn_code' reliably
        if "hsn_code" not in df.columns:
            # build a normalized lookup of headers -> original name
            def _norm(s: str) -> str:
                return str(s).strip().lower().replace(" ", "").replace("_", "").replace(".", "")

            header_map = {_norm(c): c for c in df.columns}

            # common variants in priority order
            candidates = (
                "hsncode", "hscode", "hsn", "hs",
                "hsncode8digit", "hsn8digit", "hs8digit",
                "hsn_code", "hs_code", "hsn code", "hs code"
            )
            picked = None
            for key in candidates:
                norm_key = _norm(key)
                if norm_key in header_map:
                    picked = header_map[norm_key]
                    break

            if picked is None:
                # last resort: any header containing both 'hs' and 'code'
                for nk, orig in header_map.items():
                    if "hs" in nk and "code" in nk:
                        picked = orig
                        break

            if picked is not None:
                df["hsn_code"] = df[picked]
            else:
                df["hsn_code"] = pd.NA  # create empty column so SQL won't fail

        # tidy to string NA-safe
        df["hsn_code"] = (
            df["hsn_code"]
            .astype("string")
            .str.strip()
            .replace({"": pd.NA, "nan": pd.NA, "None": pd.NA})
        )
        # ---------- END UPDATED ----------

        # ---------- NEW: guarantee 'supplier_name_and_address' ----------
        # my note: raw often uses 'Supplier Name and Address' → standardize
        if "supplier_name_and_address" not in df.columns:
            def _norm2(s: str) -> str:
                return str(s).strip().lower().replace(" ", "").replace("_", "").replace(".", "")

            header_map2 = {_norm2(c): c for c in df.columns}
            supplier_keys = (
                "suppliernameandaddress", "suppliername&address",
                "suppliername", "supplier", "supplier_address", "supplieraddress"
            )
            pick_sup = None
            for key in supplier_keys:
                if key in header_map2:
                    pick_sup = header_map2[key]
                    break
            if pick_sup is not None:
                df["supplier_name_and_address"] = df[pick_sup]
            else:
                df["supplier_name_and_address"] = pd.NA

        df["supplier_name_and_address"] = (
            df["supplier_name_and_address"]
            .astype("string")
            .str.strip()
            .replace({"": pd.NA, "nan": pd.NA, "None": pd.NA})
        )
        # ---------- END NEW ----------

        # (Optional safety) ensure total_value_inr exists if SQL uses it
        # my note: macro & pareto SQL aggregate on total_value_inr; map common variants
        if "total_value_inr" not in df.columns:
            mapped = False
            for cand in ("Total Value (INR)", "Total Value INR", "total_value", "assessable value (inr)"):
                if cand in df.columns:
                    df["total_value_inr"] = pd.to_numeric(df[cand], errors="coerce")
                    mapped = True
                    break
            if not mapped:
                df["total_value_inr"] = pd.to_numeric(pd.Series([0] * len(df)), errors="coerce")

        DATA_PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
        df.to_csv(CLEANED_CSV, index=False)
        print(f"   saved cleaned CSV -> {CLEANED_CSV}")

        print("==> Phase 4: Load to DB")
        load_dataframe_to_db(df)
        print("   DB load complete.")

        print("==> Phase 5: SQL analyses")
        yearly_df = execute_query_file("macro_trends.sql")
        pareto_df = execute_query_file("pareto_hsn.sql")
        supplier_df = execute_query_file("supplier_analysis.sql")
        print("   SQL analyses complete.")

        print("==> Phase 6: Build PDF dashboard")
        from src.reporting.build_pdf import build_pdf
        build_pdf(
            yearly_df=yearly_df,
            pareto_df=pareto_df,
            supplier_df=supplier_df,
            base_df=df,
            export_path=PDF_EXPORT_PATH
        )
        print(f"   Exported dashboard PDF -> {PDF_EXPORT_PATH}")

        print("==> ALL DONE ✅")
        print("Artifacts:")
        print(f"- Processed CSV: {CLEANED_CSV}")
        print(f"- SQLite DB: {Path('trade_analysis.sqlite').resolve()}")
        print(f"- Dashboard PDF: {PDF_EXPORT_PATH.resolve()}")

    except Exception as e:
        warnings.warn(f"Pipeline failed: {e}")
        raise


if __name__ == "__main__":
    sys.exit(main())
