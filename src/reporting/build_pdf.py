"""
PDF Dashboard Builder
Original project comments:
- Produce a multi-page PDF with trends, YoY heatmap, treemap for category drill-down,
  supplier analysis charts, and unit economics scatter.

my note: consistent style, clear labels, reliable output with minimal deps.
"""
from pathlib import Path
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
import squarify  # my note: for treemap

plt.rcParams["figure.dpi"] = 120


def _safe_group_sum(df: pd.DataFrame, by: str, col: str) -> pd.DataFrame:
    # original: simple groupby sum
    # my note: NaN-safe sum and stable shape
    if df is None or df.empty or by not in df.columns or col not in df.columns:
        return pd.DataFrame({by: [], col: []})
    g = df.groupby(by, dropna=False)[col].sum().reset_index()
    g[col] = g[col].fillna(0)
    return g


def build_pdf(
    yearly_df: pd.DataFrame,
    pareto_df: pd.DataFrame,
    supplier_df: pd.DataFrame,
    base_df: pd.DataFrame,
    export_path: Path
) -> None:
    export_path.parent.mkdir(parents=True, exist_ok=True)

    with PdfPages(export_path) as pdf:

        # =========================
        # Page 1: Macro Trends line chart
        # =========================
        fig = plt.figure(figsize=(10, 6))
        ax = fig.add_subplot(111)

        required_cols = {"year", "total_value_inr", "duty_paid_inr", "grand_total_inr"}
        if yearly_df is not None and not yearly_df.empty and required_cols.issubset(yearly_df.columns):
            ydf = yearly_df.copy().sort_values("year")
            ax.plot(ydf["year"], ydf["total_value_inr"], marker="o", label="Total Value (INR)")
            ax.plot(ydf["year"], ydf["duty_paid_inr"], marker="o", label="Duty Paid (INR)")
            ax.plot(ydf["year"], ydf["grand_total_inr"], marker="o", label="Grand Total (INR)")
            ax.set_title("Macro Trend: Total Imports vs Duty Paid (2017–2025)")
            ax.set_xlabel("Year")
            ax.set_ylabel("Amount (INR)")
            ax.grid(True, alpha=0.3)
            ax.legend()
        else:
            ax.text(0.5, 0.5, "No macro trend data", ha="center", va="center", transform=ax.transAxes)
            ax.set_title("Macro Trend: Total Imports vs Duty Paid (2017–2025)")
            ax.axis("off")

        pdf.savefig(fig, bbox_inches="tight")
        plt.close(fig)

        # =========================
        # Page 2: YoY growth heatmap
        # =========================
        fig = plt.figure(figsize=(8, 4.5))
        ax = fig.add_subplot(111)

        if yearly_df is not None and not yearly_df.empty and "year" in yearly_df.columns:
            ydf = yearly_df.copy().sort_values("year")
            for c in ("yoy_total_value_pct", "yoy_duty_paid_pct", "yoy_grand_total_pct"):
                if c not in ydf.columns:
                    ydf[c] = np.nan
            heat = ydf[["yoy_total_value_pct", "yoy_duty_paid_pct", "yoy_grand_total_pct"]].to_numpy(dtype=float)
            # my note: guard empty shape to avoid identical ylims warning
            if heat.size == 0 or heat.shape[0] == 0 or heat.shape[1] == 0:
                ax.text(0.5, 0.5, "No YoY data", ha="center", va="center", transform=ax.transAxes)
                ax.set_title("YoY Growth Heatmap")
                ax.axis("off")
            else:
                im = ax.imshow(np.nan_to_num(heat, nan=0.0), aspect="auto")
                ax.set_yticks(range(len(ydf)))
                ax.set_yticklabels(ydf["year"].astype(int).tolist())
                ax.set_xticks([0, 1, 2])
                ax.set_xticklabels(["YoY Total Value %", "YoY Duty Paid %", "YoY Grand Total %"], rotation=20, ha="right")
                ax.set_title("YoY Growth Heatmap")
                fig.colorbar(im, ax=ax, label="%")
        else:
            ax.text(0.5, 0.5, "No YoY data", ha="center", va="center", transform=ax.transAxes)
            ax.set_title("YoY Growth Heatmap")
            ax.axis("off")

        pdf.savefig(fig, bbox_inches="tight")
        plt.close(fig)

        # =========================
        # Page 3: Category → Subcategory Treemap
        # =========================
        fig = plt.figure(figsize=(10, 6))
        ax = fig.add_subplot(111)

        if base_df is not None and not base_df.empty:
            cat_df = base_df.copy()
            if "category" not in cat_df.columns:
                cat_df["category"] = "Others"
            if "sub_category" not in cat_df.columns:
                cat_df["sub_category"] = "Others"
            if "grand_total_inr" not in cat_df.columns:
                cat_df["grand_total_inr"] = 0

            cat_df["label"] = cat_df["category"].fillna("Others") + " / " + cat_df["sub_category"].fillna("Others")
            agg = _safe_group_sum(cat_df, "label", "grand_total_inr").sort_values("grand_total_inr", ascending=False)

            sizes = agg["grand_total_inr"].values if not agg.empty else np.array([])
            if sizes.size == 0 or np.nanmax(np.nan_to_num(sizes, nan=0.0)) <= 0:
                ax.text(0.5, 0.5, "No category/subcategory totals", ha="center", va="center", transform=ax.transAxes)
                ax.set_title("Category → Subcategory Treemap (by Grand Total INR)")
                ax.axis('off')
            else:
                labels = [f"{l}\n₹{v:,.0f}" for l, v in zip(agg["label"], agg["grand_total_inr"])]
                squarify.plot(sizes=sizes, label=labels, alpha=0.85, ax=ax)
                ax.set_title("Category → Subcategory Treemap (by Grand Total INR)")
                ax.axis('off')
        else:
            ax.text(0.5, 0.5, "No data for treemap", ha="center", va="center", transform=ax.transAxes)
            ax.set_title("Category → Subcategory Treemap (by Grand Total INR)")
            ax.axis('off')

        pdf.savefig(fig, bbox_inches="tight")
        plt.close(fig)

        # =========================
        # Page 4: Top Suppliers by Value
        # =========================
        fig = plt.figure(figsize=(10, 6))
        ax = fig.add_subplot(111)

        if base_df is not None and not base_df.empty and "grand_total_inr" in base_df.columns:
            sup_col = "supplier_name_and_address" if "supplier_name_and_address" in base_df.columns else None
            if sup_col is None:
                ax.text(0.5, 0.5, "No supplier column found", ha="center", va="center", transform=ax.transAxes)
                ax.set_title("Top Suppliers by Value (Grand Total INR)")
                ax.axis("off")
            else:
                sup_tot = base_df.groupby(sup_col, dropna=False)["grand_total_inr"].sum().reset_index()
                sup_tot = sup_tot.sort_values("grand_total_inr", ascending=False).head(20)
                if sup_tot.empty:
                    ax.text(0.5, 0.5, "No supplier totals", ha="center", va="center", transform=ax.transAxes)
                    ax.set_title("Top Suppliers by Value (Grand Total INR)")
                    ax.axis("off")
                else:
                    ax.barh(sup_tot[sup_col].astype(str), sup_tot["grand_total_inr"])
                    ax.invert_yaxis()
                    ax.set_title("Top Suppliers by Value (Grand Total INR)")
                    ax.set_xlabel("Amount (INR)")
                    ax.set_ylabel("Supplier")
        else:
            ax.text(0.5, 0.5, "No data for suppliers", ha="center", va="center", transform=ax.transAxes)
            ax.set_title("Top Suppliers by Value (Grand Total INR)")
            ax.axis("off")

        pdf.savefig(fig, bbox_inches="tight")
        plt.close(fig)

        # =========================
        # Page 5: Supplier status counts
        # =========================
        fig = plt.figure(figsize=(7, 5))
        ax = fig.add_subplot(111)
        # my note: never rely on a column literally named "index"; name columns explicitly
        if supplier_df is not None and not supplier_df.empty and "status_2025" in supplier_df.columns:
            vc = supplier_df["status_2025"].fillna("Unknown").value_counts(dropna=False)
            sc = vc.rename_axis("status_2025").reset_index(name="count")  # columns: status_2025, count
            ax.bar(sc["status_2025"].astype(str), sc["count"])
            ax.set_xlabel("Supplier status (2025)")
            ax.set_ylabel("Count")
            ax.tick_params(axis="x", labelrotation=20)
            ax.set_title("Suppliers: Status in 2025")
        else:
            ax.text(0.5, 0.5, "No supplier status data", ha="center", va="center", transform=ax.transAxes)
            ax.set_title("Suppliers: Status in 2025")
            ax.axis("off")

        pdf.savefig(fig, bbox_inches="tight")
        plt.close(fig)

        # =========================
        # Page 6: Unit Economics scatter: capacity (ml) vs landed cost per unit
        # =========================
        fig = plt.figure(figsize=(9, 6))
        ax = fig.add_subplot(111)

        cap_col = "capacity_ml" if "capacity_ml" in base_df.columns else None
        lpu_col = "landed_cost_per_unit" if "landed_cost_per_unit" in base_df.columns else None
        if base_df is not None and not base_df.empty and cap_col and lpu_col:
            ue = base_df.loc[
                base_df[cap_col].notna()
                & base_df[lpu_col].notna()
                & np.isfinite(base_df[cap_col])
                & np.isfinite(base_df[lpu_col])
            ].copy()
            if ue.empty:
                ax.text(0.5, 0.5, "No unit economics points", ha="center", va="center", transform=ax.transAxes)
                ax.set_title("Capacity vs Per Unit Landed Cost")
                ax.axis("off")
            else:
                ax.scatter(ue[cap_col], ue[lpu_col], alpha=0.6)
                ax.set_xlabel("Capacity (ml)")
                ax.set_ylabel("Landed Cost per Unit (INR)")
                ax.set_title("Capacity vs Per Unit Landed Cost")
                ax.grid(True, alpha=0.3)
        else:
            ax.text(0.5, 0.5, "No data for unit economics", ha="center", va="center", transform=ax.transAxes)
            ax.set_title("Capacity vs Per Unit Landed Cost")
            ax.axis("off")

        pdf.savefig(fig, bbox_inches="tight")
        plt.close(fig)
