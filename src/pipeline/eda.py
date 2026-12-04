"""Skill 2: eda_hypothesis — Khám phá dữ liệu (EDA) & Hình thành giả thuyết Đề 06 (DA301).

Thực thi hoàn toàn bằng Python (pandas, numpy, scipy.stats, matplotlib) trên toàn tập
giao dịch COMPLETED từ output/clean.csv (không lấy mẫu nhỏ):
1. Thống kê mô tả revenue (N, mean, median, std ddof=1, min, max, P25, P75, IQR, skew).
2. Phân tích tương quan collection_age_days vs discount_rate (Spearman & Pearson),
   kèm các cặp biến bổ trợ trên toàn tập COMPLETED hợp lệ (công bố rõ số cặp hợp lệ).
3. Trích xuất & kiểm định quy tắc nghiệp vụ cho các giao dịch ngoại lai hợp lệ (không xóa).
4. Xuất 4 biểu đồ độ phân giải cao (300 DPI PNG) vào output/charts/.
5. Xuất output/eda_summary.json, output/eda_correlations.csv, output/eda_hypotheses.json,
   output/eda_outliers_sample.csv và output/eda_report.md.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd
from scipy import stats


STD_DDOF = 1
STD_CONVENTION = "sample (ddof=1)"

# Clean publication styling with Vietnamese glyph support on Windows
plt.rcParams["font.sans-serif"] = ["Segoe UI", "DejaVu Sans", "Arial"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.dpi"] = 150
plt.rcParams["savefig.dpi"] = 300


def compute_series_stats(s: pd.Series, ddof: int = STD_DDOF) -> dict[str, Any]:
    """Compute descriptive statistics using sample std (ddof=1)."""
    valid = s.dropna().astype(float)
    n_valid = int(len(valid))
    n_na = int(s.isna().sum())
    if n_valid == 0:
        return {"n_valid": 0, "n_na": n_na}
    q25 = float(valid.quantile(0.25))
    q50 = float(valid.quantile(0.50))
    q75 = float(valid.quantile(0.75))
    iqr = q75 - q25
    mean_v = float(valid.mean())
    std_v = float(valid.std(ddof=ddof))
    return {
        "n_valid": n_valid,
        "n_na": n_na,
        "std_ddof": ddof,
        "mean": mean_v,
        "median": q50,
        "std": std_v,
        "cv": (std_v / mean_v) if mean_v != 0 else None,
        "min": float(valid.min()),
        "p10": float(valid.quantile(0.10)),
        "p25": q25,
        "p75": q75,
        "p90": float(valid.quantile(0.90)),
        "p95": float(valid.quantile(0.95)),
        "p99": float(valid.quantile(0.99)),
        "max": float(valid.max()),
        "iqr": iqr,
        "skewness": float(stats.skew(valid, bias=False)),
        "kurtosis_excess": float(stats.kurtosis(valid, bias=False)),
    }


def compute_pair_correlation(
    df: pd.DataFrame, x_col: str, y_col: str, scope: str
) -> dict[str, Any]:
    """Compute Spearman & Pearson on all rows with both x and y non-null."""
    pair = df[[x_col, y_col]].dropna()
    n = int(len(pair))
    if n < 3:
        return {
            "scope": scope,
            "var_x": x_col,
            "var_y": y_col,
            "n_valid_pairs": n,
            "spearman_rho": None,
            "spearman_p": None,
            "pearson_r": None,
            "pearson_p": None,
        }
    x = pair[x_col].astype(float).to_numpy()
    y = pair[y_col].astype(float).to_numpy()
    sp = stats.spearmanr(x, y)
    pe = stats.pearsonr(x, y)
    rho = float(sp.statistic)
    sp_p = float(sp.pvalue)
    pr = float(pe.statistic)
    pe_p = float(pe.pvalue)
    return {
        "scope": scope,
        "var_x": x_col,
        "var_y": y_col,
        "n_valid_pairs": n,
        "spearman_rho": rho,
        "spearman_p": sp_p,
        "pearson_r": pr,
        "pearson_p": pe_p,
    }


def classify_corr_strength(val: float) -> str:
    a = abs(val)
    if a < 0.10:
        return "rất yếu / gần như không đáng kể"
    if a < 0.30:
        return "yếu"
    if a < 0.50:
        return "trung bình"
    if a < 0.70:
        return "khá mạnh"
    return "rất mạnh"


def audit_valid_outliers(comp_df: pd.DataFrame) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Extract top valid outliers and verify every business rule on each row."""
    top_rev = comp_df.sort_values(["revenue", "quantity"], ascending=[False, False]).head(5)
    top_qty = comp_df.sort_values(["quantity", "revenue"], ascending=[False, False]).head(5)

    # Combine unique top records (prioritize top revenue & top quantity)
    seen_ids: set[str] = set()
    selected_rows: list[pd.Series] = []
    for _, row in pd.concat([top_rev, top_qty], ignore_index=True).iterrows():
        rid = str(row["record_id"])
        if rid not in seen_ids:
            seen_ids.add(rid)
            selected_rows.append(row)
        if len(selected_rows) >= 6:
            break

    audited: list[dict[str, Any]] = []
    for row in selected_rows:
        q = int(row["quantity"])
        up = Decimal(str(row["unit_price"]))
        uc = Decimal(str(row["unit_cost"]))
        dr = Decimal(str(row["discount_rate"]))
        expected_rev = (Decimal(q) * up * (Decimal("1") - dr)).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )
        rev_actual = int(row["revenue"])
        rule_checks = {
            "date_in_2025": "2025-01-01" <= str(row["record_date"]) <= "2025-12-31",
            "valid_channel": str(row["channel"]) in {"STORE", "WEB", "LIVE"},
            "valid_status": str(row["status"]) == "COMPLETED",
            "quantity_gt_0": q > 0,
            "price_and_cost_ge_0": (up >= 0) and (uc >= 0),
            "discount_in_0_1": (Decimal("0") <= dr <= Decimal("1")),
            "collection_age_ge_0": int(row["collection_age_days"]) >= 0,
            "valid_fks_present": bool(
                pd.notna(row["unit_name"])
                and pd.notna(row["item_name"])
                and pd.notna(row["segment"])
            ),
            "revenue_round_half_up_exact": int(expected_rev) == rev_actual,
        }
        audited.append(
            {
                "record_id": str(row["record_id"]),
                "source_file": str(row["source_file"]),
                "source_row": int(row["source_row"]),
                "record_date": str(row["record_date"]),
                "store_id": str(row["store_id"]),
                "region": str(row["region"]),
                "sku_id": str(row["sku_id"]),
                "category": str(row["category"]),
                "customer_id": str(row["customer_id"]),
                "segment": str(row["segment"]),
                "channel": str(row["channel"]),
                "quantity": q,
                "unit_price": float(up),
                "unit_cost": float(uc),
                "discount_rate": float(dr),
                "collection_age_days": int(row["collection_age_days"]),
                "revenue": rev_actual,
                "gross_profit": int(row["gross_profit"]),
                "gross_margin": float(row["gross_margin"]) if pd.notna(row["gross_margin"]) else None,
                "is_outlier_qty": bool(row["is_outlier_qty"]),
                "is_outlier_revenue": bool(row["is_outlier_revenue"]),
                "all_business_rules_pass": all(rule_checks.values()),
                "rule_checks": rule_checks,
            }
        )

    # Quantify impact of valid outliers on Mean vs Median (for transparency, NOT deletion)
    out_mask = comp_df["outlier_flag"].astype(bool)
    non_out = comp_df.loc[~out_mask, "revenue"]
    impact = {
        "completed_outlier_count": int(out_mask.sum()),
        "completed_outlier_share_tx_pct": round(float(out_mask.mean() * 100), 4),
        "completed_outlier_revenue_sum": int(comp_df.loc[out_mask, "revenue"].sum()),
        "completed_outlier_revenue_share_pct": round(
            float(comp_df.loc[out_mask, "revenue"].sum() / comp_df["revenue"].sum() * 100), 4
        ),
        "mean_with_outliers": float(comp_df["revenue"].mean()),
        "mean_if_removed_reference_only": float(non_out.mean()),
        "median_with_outliers": float(comp_df["revenue"].median()),
        "median_if_removed_reference_only": float(non_out.median()),
        "std_with_outliers_ddof1": float(comp_df["revenue"].std(ddof=STD_DDOF)),
        "std_if_removed_reference_only_ddof1": float(non_out.std(ddof=STD_DDOF)),
    }
    return audited, impact


def build_monthly_table(comp_df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate COMPLETED transactions by month (12 months of 2025)."""
    df = comp_df.copy()
    df["gross_list_value"] = df["quantity"] * df["unit_price"]
    monthly = (
        df.groupby("month", as_index=False)
        .agg(
            completed_tx=("record_id", "count"),
            total_qty=("quantity", "sum"),
            revenue=("revenue", "sum"),
            cogs=("cogs", "sum"),
            gross_profit=("gross_profit", "sum"),
            gross_list_value=("gross_list_value", "sum"),
            mean_discount_rate=("discount_rate", "mean"),
            median_discount_rate=("discount_rate", "median"),
            mean_collection_age=("collection_age_days", "mean"),
            exchange_tx=("has_exchange_request", "sum"),
        )
        .sort_values("month")
        .reset_index(drop=True)
    )
    monthly["gross_margin_ratio"] = monthly["gross_profit"] / monthly["revenue"]
    monthly["weighted_discount_rate"] = 1.0 - (monthly["revenue"] / monthly["gross_list_value"])
    monthly["exchange_rate"] = monthly["exchange_tx"] / monthly["completed_tx"]
    return monthly


def build_group_table(comp_df: pd.DataFrame, group_col: str) -> pd.DataFrame:
    """Aggregate COMPLETED transactions by a business dimension using ratio of sums."""
    total_rev = comp_df["revenue"].sum()
    total_gp = comp_df["gross_profit"].sum()
    df = comp_df.copy()
    df["gross_list_value"] = df["quantity"] * df["unit_price"]
    grp = (
        df.groupby(group_col, as_index=False)
        .agg(
            completed_tx=("record_id", "count"),
            revenue=("revenue", "sum"),
            cogs=("cogs", "sum"),
            gross_profit=("gross_profit", "sum"),
            gross_list_value=("gross_list_value", "sum"),
            mean_discount_rate=("discount_rate", "mean"),
            median_discount_rate=("discount_rate", "median"),
            mean_collection_age=("collection_age_days", "mean"),
            median_collection_age=("collection_age_days", "median"),
            exchange_tx=("has_exchange_request", "sum"),
        )
        .sort_values("revenue", ascending=False)
        .reset_index(drop=True)
    )
    grp["revenue_share"] = grp["revenue"] / total_rev
    grp["gp_share"] = grp["gross_profit"] / total_gp
    grp["gross_margin_ratio"] = grp["gross_profit"] / grp["revenue"]
    grp["weighted_discount_rate"] = 1.0 - (grp["revenue"] / grp["gross_list_value"])
    grp["aov"] = grp["revenue"] / grp["completed_tx"]
    grp["exchange_rate"] = grp["exchange_tx"] / grp["completed_tx"]
    return grp


def build_age_tier_table(comp_df: pd.DataFrame) -> pd.DataFrame:
    """Profile discount_rate, gross_margin, and revenue across collection_age_days bands."""
    df = comp_df.copy()
    bins = [-1, 60, 120, 180, 270, 10000]
    labels = ["0-60 ngày", "61-120 ngày", "121-180 ngày", "181-270 ngày", ">270 ngày"]
    df["age_band"] = pd.cut(df["collection_age_days"], bins=bins, labels=labels)
    out = (
        df.groupby("age_band", observed=False, as_index=False)
        .agg(
            completed_tx=("record_id", "count"),
            revenue=("revenue", "sum"),
            gross_profit=("gross_profit", "sum"),
            mean_discount_rate=("discount_rate", "mean"),
            median_discount_rate=("discount_rate", "median"),
            pct_discounted=("discount_rate", lambda s: float((s > 0).mean())),
            pct_deep_discount=("discount_rate", lambda s: float((s >= 0.20).mean())),
            mean_tx_gross_margin=("gross_margin", "mean"),
        )
    )
    out["gross_margin_ratio"] = out["gross_profit"] / out["revenue"]
    return out


# ---------------------------------------------------------------------------
# Charting functions (4 high-res 300 DPI PNGs)
# ---------------------------------------------------------------------------

def plot_chart1_revenue_distribution(
    comp_df: pd.DataFrame, rev_stats: dict[str, Any], out_path: Path
) -> None:
    """Biểu đồ 1: Phân phối doanh thu giao dịch COMPLETED (Boxplot + Histogram, Mean vs Median)."""
    rev_m = comp_df["revenue"].astype(float) / 1e6  # Triệu VNĐ
    mean_m = rev_stats["mean"] / 1e6
    median_m = rev_stats["median"] / 1e6
    p25_m = rev_stats["p25"] / 1e6
    p75_m = rev_stats["p75"] / 1e6
    p99_m = rev_stats["p99"] / 1e6
    max_m = rev_stats["max"] / 1e6

    fig = plt.figure(figsize=(12.5, 8.0), facecolor="white")
    gs = fig.add_gridspec(2, 1, height_ratios=[1.15, 3.2], hspace=0.30)

    ax_box = fig.add_subplot(gs[0])
    ax_hist = fig.add_subplot(gs[1])

    # Top panel: Full-range Boxplot on log scale so extreme right tail is clearly visible
    bp = ax_box.boxplot(
        rev_m,
        orientation="horizontal",
        widths=0.52,
        patch_artist=True,
        boxprops=dict(facecolor="#3B82F6", alpha=0.55, edgecolor="#1E3A8A", linewidth=1.3),
        medianprops=dict(color="#DC2626", linewidth=2.2),
        whiskerprops=dict(color="#1E3A8A", linewidth=1.2),
        capprops=dict(color="#1E3A8A", linewidth=1.2),
        flierprops=dict(
            marker="o", markerfacecolor="#F59E0B", markeredgecolor="#B45309",
            markersize=3.8, alpha=0.65
        ),
    )
    ax_box.set_xscale("log")
    ax_box.axvline(mean_m, color="#059669", linestyle="--", linewidth=1.8, label=f"Mean = {mean_m:.2f} tr VNĐ")
    ax_box.axvline(median_m, color="#DC2626", linestyle="-", linewidth=1.8, label=f"Median = {median_m:.2f} tr VNĐ")
    ax_box.set_yticks([])
    ax_box.set_xlabel("Doanh thu giao dịch — Thang Log₁₀ (Triệu VNĐ) [Toàn dải tới Max = 154,42 tr VNĐ]", fontsize=9.5, color="#334155")
    ax_box.set_title(
        "BIỂU ĐỒ 1: PHÂN PHỐI DOANH THU GIAO DỊCH COMPLETED (N = 39.780) — LỆCH PHẢI MẠNH",
        fontsize=12.5, fontweight="bold", color="#0F172A", pad=12,
    )
    ax_box.grid(axis="x", linestyle=":", alpha=0.55)
    ax_box.spines["top"].set_visible(False)
    ax_box.spines["right"].set_visible(False)
    ax_box.spines["left"].set_visible(False)

    # Bottom panel: Histogram focused on [0, 7.0] triệu VNĐ (>99% giao dịch) + inset tail callout
    upper_vis = max(6.5, p99_m * 1.15)
    clipped = rev_m[rev_m <= upper_vis]
    n_tail = int((rev_m > upper_vis).sum())

    ax_hist.hist(
        clipped,
        bins=55,
        color="#2563EB",
        alpha=0.72,
        edgecolor="white",
        linewidth=0.5,
        label=f"Giao dịch ≤ {upper_vis:.1f} tr VNĐ ({len(clipped):,} GD = {len(clipped)/len(rev_m)*100:.2f}%)",
    )
    ax_hist.axvspan(p25_m, p75_m, color="#93C5FD", alpha=0.25, label=f"Khoảng tứ phân vị IQR: [{p25_m:.2f}; {p75_m:.2f}] tr VNĐ")
    ax_hist.axvline(
        median_m, color="#DC2626", linestyle="-", linewidth=2.3,
        label=f"Median (P50) = {rev_stats['median']:,.0f} VNĐ"
    )
    ax_hist.axvline(
        mean_m, color="#059669", linestyle="--", linewidth=2.3,
        label=f"Mean = {rev_stats['mean']:,.0f} VNĐ (Mean > Median +{((mean_m/median_m)-1)*100:.1f}%)"
    )

    # Callout stats box
    stats_text = (
        f"Thống kê COMPLETED (N = {rev_stats['n_valid']:,})\n"
        f"• Mean      : {rev_stats['mean']:,.0f} VNĐ\n"
        f"• Median    : {rev_stats['median']:,.0f} VNĐ\n"
        f"• Std (ddof=1): {rev_stats['std']:,.0f} VNĐ\n"
        f"• P25 / P75 : {rev_stats['p25']:,.0f} / {rev_stats['p75']:,.0f} VNĐ\n"
        f"• IQR       : {rev_stats['iqr']:,.0f} VNĐ\n"
        f"• Min / Max : {rev_stats['min']:,.0f} / {rev_stats['max']:,.0f} VNĐ\n"
        f"• Skewness  : +{rev_stats['skewness']:.2f} (Lệch phải rất mạnh)\n"
        f"• Đuôi phải > {upper_vis:.1f} tr: {n_tail:,} GD (tới {max_m:.2f} tr VNĐ)"
    )
    ax_hist.text(
        0.985, 0.96, stats_text,
        transform=ax_hist.transAxes,
        ha="right", va="top",
        fontsize=9.0,
        family="monospace",
        bbox=dict(boxstyle="round,pad=0.55", facecolor="#F8FAFC", edgecolor="#94A3B8", linewidth=1.0),
    )

    ax_hist.set_xlim(0, upper_vis)
    ax_hist.set_xlabel("Doanh thu mỗi giao dịch COMPLETED (Triệu VNĐ) — Khung phóng đại 99% phân bố chính", fontsize=10.5, fontweight="bold", color="#1E293B")
    ax_hist.set_ylabel("Số lượng giao dịch", fontsize=10.5, fontweight="bold", color="#1E293B")
    ax_hist.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"{int(v):,}"))
    ax_hist.grid(axis="y", linestyle=":", alpha=0.55)
    ax_hist.legend(loc="center right", bbox_to_anchor=(0.985, 0.36), fontsize=8.8, frameon=True, facecolor="white")
    ax_hist.spines["top"].set_visible(False)
    ax_hist.spines["right"].set_visible(False)

    fig.subplots_adjust(left=0.08, right=0.97, top=0.92, bottom=0.09)
    fig.savefig(out_path, dpi=300)
    plt.close(fig)


def plot_chart2_monthly_trends(monthly_df: pd.DataFrame, out_path: Path) -> None:
    """Biểu đồ 2: Xu hướng Doanh thu, Lợi nhuận gộp và Tỷ lệ giảm giá TB theo 12 tháng 2025."""
    months = monthly_df["month"].tolist()
    short_m = [f"T{m.split('-')[1]}" for m in months]
    x = np.arange(len(months))
    rev_b = monthly_df["revenue"].astype(float) / 1e9  # Tỷ VNĐ
    gp_b = monthly_df["gross_profit"].astype(float) / 1e9
    disc_pct = monthly_df["mean_discount_rate"].astype(float) * 100.0
    wdisc_pct = monthly_df["weighted_discount_rate"].astype(float) * 100.0

    fig, ax1 = plt.subplots(figsize=(13.2, 6.6), facecolor="white")

    # Subtle shading for Q3 (idx 6..8) and Q4 (idx 9..11)
    ax1.axvspan(5.5, 8.5, color="#EFF6FF", alpha=0.75, zorder=0)
    ax1.axvspan(8.5, 11.5, color="#FEF2F2", alpha=0.75, zorder=0)

    width = 0.36
    bars_rev = ax1.bar(
        x - width / 2, rev_b, width=width, color="#2563EB", alpha=0.88,
        label="Doanh thu ghi nhận (Tỷ VNĐ)", zorder=2
    )
    bars_gp = ax1.bar(
        x + width / 2, gp_b, width=width, color="#10B981", alpha=0.88,
        label="Lợi nhuận gộp (Tỷ VNĐ)", zorder=2
    )

    for b in bars_rev:
        h = b.get_height()
        ax1.text(b.get_x() + b.get_width() / 2, h + 0.08, f"{h:.2f}", ha="center", va="bottom", fontsize=7.6, color="#1E3A8A", fontweight="bold")
    for b in bars_gp:
        h = b.get_height()
        ax1.text(b.get_x() + b.get_width() / 2, h + 0.08, f"{h:.2f}", ha="center", va="bottom", fontsize=7.4, color="#065F46")

    ax1.set_xticks(x)
    ax1.set_xticklabels(short_m, fontsize=10, fontweight="bold")
    ax1.set_xlabel("Tháng trong năm 2025", fontsize=10.5, fontweight="bold", color="#1E293B")
    ax1.set_ylabel("Doanh thu & Lợi nhuận gộp (Tỷ VNĐ)", fontsize=10.5, fontweight="bold", color="#1E293B")
    ymax1 = max(rev_b.max() * 1.25, 1.0)
    ax1.set_ylim(0, ymax1)
    ax1.grid(axis="y", linestyle=":", alpha=0.55, zorder=1)
    ax1.spines["top"].set_visible(False)

    # Quarter labels at top
    ax1.text(7.0, ymax1 * 0.96, "QUÝ III (T07–T09)", ha="center", va="top", fontsize=9.2, fontweight="bold", color="#1D4ED8")
    ax1.text(10.0, ymax1 * 0.96, "QUÝ IV (T10–T12)", ha="center", va="top", fontsize=9.2, fontweight="bold", color="#B91C1C")

    # Right axis: Average discount rate (%)
    ax2 = ax1.twinx()
    line1 = ax2.plot(
        x, disc_pct, color="#DC2626", marker="o", linewidth=2.4, markersize=6.5,
        label="Tỷ lệ giảm giá TB đơn giản (%)", zorder=4
    )
    line2 = ax2.plot(
        x, wdisc_pct, color="#F59E0B", marker="s", linestyle="--", linewidth=1.8, markersize=5.2,
        label="Tỷ lệ giảm giá gia quyền theo doanh số (%)", zorder=4
    )
    for xi, yi in zip(x, disc_pct):
        ax2.annotate(
            f"{yi:.1f}%", (xi, yi), textcoords="offset points", xytext=(0, 8),
            ha="center", fontsize=8.0, fontweight="bold", color="#B91C1C"
        )

    ax2.set_ylabel("Tỷ lệ giảm giá trung bình (%)", fontsize=10.5, fontweight="bold", color="#B91C1C")
    ax2.set_ylim(0, max(disc_pct.max(), wdisc_pct.max()) * 1.45)
    ax2.spines["top"].set_visible(False)

    # Combined legend
    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, loc="upper left", fontsize=8.8, frameon=True, facecolor="white", ncol=2)

    ax1.set_title(
        "BIỂU ĐỒ 2: XU HƯỚNG DOANH THU, LỢI NHUẬN GỘP & TỶ LỆ GIẢM GIÁ TRUNG BÌNH 12 THÁNG NĂM 2025",
        fontsize=12.0, fontweight="bold", color="#0F172A", pad=14,
    )
    fig.tight_layout()
    fig.savefig(out_path, dpi=300)
    plt.close(fig)


def plot_chart3_category_channel(
    cat_df: pd.DataFrame, ch_df: pd.DataFrame, out_path: Path
) -> None:
    """Biểu đồ 3: Cơ cấu Doanh thu & Lợi nhuận gộp theo Nhóm hàng (category) và Kênh bán (channel)."""
    fig, (ax_cat, ax_ch) = plt.subplots(1, 2, figsize=(14.0, 6.4), facecolor="white")

    def _draw_panel(ax: plt.Axes, df: pd.DataFrame, col: str, title: str) -> None:
        labels = df[col].tolist()
        x = np.arange(len(labels))
        rev_b = df["revenue"].astype(float) / 1e9
        gp_b = df["gross_profit"].astype(float) / 1e9
        rev_sh = df["revenue_share"].astype(float) * 100.0
        gm_pct = df["gross_margin_ratio"].astype(float) * 100.0
        disc_pct = df["mean_discount_rate"].astype(float) * 100.0

        w = 0.36
        b1 = ax.bar(x - w / 2, rev_b, width=w, color="#1D4ED8", alpha=0.88, label="Doanh thu (Tỷ VNĐ)")
        b2 = ax.bar(x + w / 2, gp_b, width=w, color="#059669", alpha=0.88, label="Lợi nhuận gộp (Tỷ VNĐ)")

        ymax = rev_b.max() * 1.36
        ax.set_ylim(0, ymax)

        for i, (r_bar, g_bar) in enumerate(zip(b1, b2)):
            rh = r_bar.get_height()
            gh = g_bar.get_height()
            ax.text(
                r_bar.get_x() + r_bar.get_width() / 2, rh + ymax * 0.015,
                f"{rh:.2f} tỷ\n({rev_sh.iloc[i]:.1f}%)",
                ha="center", va="bottom", fontsize=8.3, fontweight="bold", color="#1E3A8A"
            )
            ax.text(
                g_bar.get_x() + g_bar.get_width() / 2, gh + ymax * 0.015,
                f"{gh:.2f} tỷ",
                ha="center", va="bottom", fontsize=8.2, color="#065F46"
            )
            # Margin & Discount badge above pair
            ax.text(
                x[i], max(rh, gh) + ymax * 0.135,
                f"Biên LN: {gm_pct.iloc[i]:.1f}%\nGiảm TB: {disc_pct.iloc[i]:.1f}%",
                ha="center", va="bottom", fontsize=8.0, color="#334155",
                bbox=dict(boxstyle="round,pad=0.25", facecolor="#F8FAFC", edgecolor="#CBD5E1", linewidth=0.8)
            )

        ax.set_xticks(x)
        ax.set_xticklabels(labels, fontsize=10.5, fontweight="bold")
        ax.set_ylabel("Giá trị (Tỷ VNĐ)", fontsize=10, fontweight="bold", color="#1E293B")
        ax.set_title(title, fontsize=11.0, fontweight="bold", color="#0F172A", pad=12)
        ax.grid(axis="y", linestyle=":", alpha=0.55)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)

    _draw_panel(ax_cat, cat_df, "category", "A. Theo Nhóm hàng (category)")
    _draw_panel(ax_ch, ch_df, "channel", "B. Theo Kênh bán (channel)")

    handles, labels = ax_cat.get_legend_handles_labels()
    fig.legend(
        handles, labels, loc="upper center", bbox_to_anchor=(0.5, 0.935),
        ncol=2, fontsize=9.5, frameon=True, facecolor="white", edgecolor="#CBD5E1"
    )

    fig.suptitle(
        "BIỂU ĐỒ 3: CƠ CẤU DOANH THU, LỢI NHUẬN GỘP & BIÊN LỢI NHUẬN THEO NHÓM HÀNG VÀ KÊNH BÁN (2025)",
        fontsize=12.4, fontweight="bold", color="#0F172A", y=0.985
    )
    fig.tight_layout(rect=[0, 0, 1, 0.89])
    fig.savefig(out_path, dpi=300)
    plt.close(fig)


def plot_chart4_age_vs_discount_by_category(
    comp_df: pd.DataFrame, cat_corrs: dict[str, dict[str, Any]], out_path: Path
) -> None:
    """Biểu đồ 4: Quan hệ collection_age_days vs discount_rate phân tách theo 4 nhóm hàng."""
    categories = ["DRESS", "TOP", "BOTTOM", "ACCESSORY"]
    palette = {
        "DRESS": "#7C3AED",
        "TOP": "#2563EB",
        "BOTTOM": "#059669",
        "ACCESSORY": "#D97706",
    }

    fig, axes = plt.subplots(2, 2, figsize=(13.6, 9.2), facecolor="white", sharex=True, sharey=True)
    axes_flat = axes.flatten()

    age_max = float(comp_df["collection_age_days"].max())
    bin_edges = np.arange(0, age_max + 30, 30)

    for ax, cat in zip(axes_flat, categories):
        sub = comp_df[comp_df["category"] == cat]
        x = sub["collection_age_days"].astype(float)
        y = sub["discount_rate"].astype(float) * 100.0
        col = palette[cat]

        # Scatter with low alpha to reveal density & zero-discount floor
        ax.scatter(x, y, s=8, alpha=0.10, color=col, edgecolors="none", rasterized=True)

        # Binned mean & median curve every 30 days
        binned = (
            sub.assign(age_bin=pd.cut(sub["collection_age_days"], bins=bin_edges, include_lowest=True))
            .groupby("age_bin", observed=False)
            .agg(
                x_mid=("collection_age_days", "mean"),
                y_mean=("discount_rate", lambda s: float(s.mean() * 100.0)),
                y_p25=("discount_rate", lambda s: float(s.quantile(0.25) * 100.0)),
                y_p75=("discount_rate", lambda s: float(s.quantile(0.75) * 100.0)),
                cnt=("discount_rate", "count"),
            )
            .dropna()
        )
        binned = binned[binned["cnt"] >= 10]
        ax.fill_between(binned["x_mid"], binned["y_p25"], binned["y_p75"], color=col, alpha=0.18, label="Dải P25–P75")
        ax.plot(binned["x_mid"], binned["y_mean"], color="#0F172A", linewidth=2.2, marker="o", markersize=4.5, label="TB giảm giá theo nhóm 30 ngày")

        cinfo = cat_corrs[cat]
        p_txt = "< 0,001" if cinfo["spearman_p"] < 0.001 else f"= {cinfo['spearman_p']:.4f}"
        annot = (
            f"N = {cinfo['n_valid_pairs']:,}\n"
            f"Spearman ρ = {cinfo['spearman_rho']:+.4f} (p {p_txt})\n"
            f"Pearson r  = {cinfo['pearson_r']:+.4f}\n"
            f"TB giảm giá: {y.mean():.2f}% | TB tuổi BST: {x.mean():.1f} ngày"
        )
        ax.text(
            0.03, 0.96, annot,
            transform=ax.transAxes, ha="left", va="top",
            fontsize=8.6, family="monospace",
            bbox=dict(boxstyle="round,pad=0.4", facecolor="white", edgecolor="#CBD5E1", alpha=0.93),
        )

        ax.set_title(f"Nhóm hàng: {cat}", fontsize=11.0, fontweight="bold", color=col)
        ax.grid(True, linestyle=":", alpha=0.5)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.legend(loc="lower right", fontsize=8.0, frameon=True, facecolor="white")

    for ax in axes[1, :]:
        ax.set_xlabel("Tuổi bộ sưu tập tại ngày bán — collection_age_days (ngày)", fontsize=10, fontweight="bold", color="#1E293B")
    for ax in axes[:, 0]:
        ax.set_ylabel("Tỷ lệ giảm giá — discount_rate (%)", fontsize=10, fontweight="bold", color="#1E293B")

    fig.suptitle(
        "BIỂU ĐỒ 4: QUAN HỆ TUỔI BỘ SƯU TẬP (collection_age_days) VÀ TỶ LỆ GIẢM GIÁ (discount_rate) THEO NHÓM HÀNG",
        fontsize=12.2, fontweight="bold", color="#0F172A", y=0.985,
    )
    fig.tight_layout(rect=[0, 0, 1, 0.955])
    fig.savefig(out_path, dpi=300)
    plt.close(fig)


def run_eda(clean_path: Path, context_path: Path, output_dir: Path) -> dict[str, Any]:
    """Execute full Task 3 EDA & hypothesis formation pipeline."""
    clean_df = pd.read_csv(clean_path, encoding="utf-8-sig")
    comp_df = clean_df[clean_df["status"] == "COMPLETED"].copy()

    # 1. Descriptive statistics (ddof=1)
    rev_stats = compute_series_stats(comp_df["revenue"], ddof=STD_DDOF)
    other_stats = {
        col: compute_series_stats(comp_df[col], ddof=STD_DDOF)
        for col in (
            "quantity",
            "unit_price",
            "unit_cost",
            "discount_rate",
            "collection_age_days",
            "gross_profit",
            "gross_margin",
            "event_score_mean",
        )
    }

    # Distribution diagnostics for discount_rate & collection_age_days (to justify Spearman vs Pearson)
    disc_zero_share = float((comp_df["discount_rate"] == 0).mean())
    disc_unique_vals = int(comp_df["discount_rate"].nunique())
    # Normality check (D'Agostino-Pearson omnibus test)
    _, p_norm_age = stats.normaltest(comp_df["collection_age_days"].dropna().astype(float))
    _, p_norm_disc = stats.normaltest(comp_df["discount_rate"].dropna().astype(float))

    # 2. Correlation analysis (overall COMPLETED + per category + supporting pairs)
    corr_rows: list[dict[str, Any]] = []
    primary_corr = compute_pair_correlation(
        comp_df, "collection_age_days", "discount_rate", scope="ALL_COMPLETED"
    )
    corr_rows.append(primary_corr)

    cat_corrs: dict[str, dict[str, Any]] = {}
    for cat in ("DRESS", "TOP", "BOTTOM", "ACCESSORY"):
        sub = comp_df[comp_df["category"] == cat]
        c = compute_pair_correlation(
            sub, "collection_age_days", "discount_rate", scope=f"CATEGORY_{cat}"
        )
        cat_corrs[cat] = c
        corr_rows.append(c)

    for x_col, y_col in (
        ("discount_rate", "gross_margin"),
        ("collection_age_days", "gross_margin"),
        ("discount_rate", "revenue"),
        ("discount_rate", "event_score_mean"),
        ("collection_age_days", "event_score_mean"),
    ):
        corr_rows.append(compute_pair_correlation(comp_df, x_col, y_col, scope="ALL_COMPLETED"))

    # Anti-fanout monthly-store join with context.csv (360 rows)
    ctx_df = pd.read_csv(context_path, encoding="utf-8-sig")
    ctx_df["store_id"] = ctx_df["store_id"].str.strip().str.upper()
    ms_df = (
        comp_df.groupby(["month", "store_id"], as_index=False)
        .agg(
            ms_revenue=("revenue", "sum"),
            ms_gross_profit=("gross_profit", "sum"),
            ms_mean_discount=("discount_rate", "mean"),
            ms_mean_age=("collection_age_days", "mean"),
        )
    )
    ms_joined = ctx_df.merge(ms_df, on=["month", "store_id"], how="left", validate="one_to_one")
    assert len(ms_joined) == 360, f"Expected 360 month-store rows, got {len(ms_joined)}"
    assert int(ms_joined["ms_revenue"].sum()) == int(comp_df["revenue"].sum()), "Anti-fanout mismatch with context.csv"

    corr_rows.append(
        compute_pair_correlation(ms_joined, "promo_index", "ms_mean_discount", scope="MONTH_STORE_360")
    )
    corr_rows.append(
        compute_pair_correlation(ms_joined, "promo_index", "ms_revenue", scope="MONTH_STORE_360")
    )

    corr_df = pd.DataFrame(corr_rows)

    # 3. Valid outliers audit
    audited_outliers, outlier_impact = audit_valid_outliers(comp_df)

    # 4. Tables for trends, category/channel structure, and age bands
    monthly_df = build_monthly_table(comp_df)
    cat_df = build_group_table(comp_df, "category")
    ch_df = build_group_table(comp_df, "channel")
    age_band_df = build_age_tier_table(comp_df)

    # Statistical tests backing our 2 verifiable hypotheses
    # Test A: Kruskal-Wallis across age bands for discount_rate & gross_margin
    age_groups_disc = [
        comp_df.loc[
            (comp_df["collection_age_days"] > lo) & (comp_df["collection_age_days"] <= hi),
            "discount_rate",
        ].to_numpy()
        for lo, hi in ((-1, 60), (60, 120), (120, 180), (180, 270), (270, 10000))
    ]
    kw_age_disc = stats.kruskal(*age_groups_disc)

    # Test B: Kruskal-Wallis across categories for discount_rate & gross_margin
    cat_groups_disc = [
        comp_df.loc[comp_df["category"] == c, "discount_rate"].to_numpy()
        for c in ("TOP", "BOTTOM", "DRESS", "ACCESSORY")
    ]
    cat_groups_gm = [
        comp_df.loc[comp_df["category"] == c, "gross_margin"].dropna().to_numpy()
        for c in ("TOP", "BOTTOM", "DRESS", "ACCESSORY")
    ]
    kw_cat_disc = stats.kruskal(*cat_groups_disc)
    kw_cat_gm = stats.kruskal(*cat_groups_gm)

    # Test C: Kruskal-Wallis across channels for discount_rate & gross_margin
    ch_groups_disc = [
        comp_df.loc[comp_df["channel"] == c, "discount_rate"].to_numpy()
        for c in ("STORE", "WEB", "LIVE")
    ]
    ch_groups_gm = [
        comp_df.loc[comp_df["channel"] == c, "gross_margin"].dropna().to_numpy()
        for c in ("STORE", "WEB", "LIVE")
    ]
    kw_ch_disc = stats.kruskal(*ch_groups_disc)
    kw_ch_gm = stats.kruskal(*ch_groups_gm)

    # Test D: Q3 vs Q4 preliminary check on discount_rate & collection_age_days
    q3_sub = comp_df[comp_df["quarter"] == "Q3"]
    q4_sub = comp_df[comp_df["quarter"] == "Q4"]
    mw_q3_q4_disc = stats.mannwhitneyu(q4_sub["discount_rate"], q3_sub["discount_rate"], alternative="two-sided")
    mw_q3_q4_age = stats.mannwhitneyu(q4_sub["collection_age_days"], q3_sub["collection_age_days"], alternative="two-sided")

    # 5. Generate 4 high-resolution PNG charts
    charts_dir = output_dir / "charts"
    charts_dir.mkdir(parents=True, exist_ok=True)

    c1_path = charts_dir / "chart1_revenue_distribution.png"
    c2_path = charts_dir / "chart2_monthly_trends_2025.png"
    c3_path = charts_dir / "chart3_category_channel_structure.png"
    c4_path = charts_dir / "chart4_age_vs_discount_by_category.png"

    plot_chart1_revenue_distribution(comp_df, rev_stats, c1_path)
    plot_chart2_monthly_trends(monthly_df, c2_path)
    plot_chart3_category_channel(cat_df, ch_df, c3_path)
    plot_chart4_age_vs_discount_by_category(comp_df, cat_corrs, c4_path)

    # Export CSV/JSON artifacts
    corr_df.to_csv(output_dir / "eda_correlations.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(audited_outliers).drop(columns=["rule_checks"]).to_csv(
        output_dir / "eda_outliers_sample.csv", index=False, encoding="utf-8-sig"
    )

    hypotheses = [
        {
            "hypothesis_id": "H1",
            "title": "Chính sách giảm giá hiện tại không gắn với tuổi bộ sưu tập (giảm giá tràn lan lên cả hàng mới), trực tiếp làm xói mòn biên lợi nhuận gộp",
            "verifiable_statement": (
                "Giảm giá (discount_rate) tại Sắc Việt không tập trung vào nhóm hàng tồn cũ (collection_age_days cao) mà phân bổ gần như đồng đều "
                "ở mọi độ tuổi bộ sưu tập (Spearman ρ ≈ +0,0037, p = 0,460; nhóm 0–60 ngày vẫn giảm TB 7,76% tương đương nhóm >270 ngày là 7,73%). "
                "Vì discount_rate tương quan âm rất mạnh với gross_margin từng giao dịch (Spearman ρ = -0,8525, p < 0,001), việc tăng giảm giá "
                "không chọn lọc theo tuổi bộ sưu tập sẽ làm giảm mạnh lợi nhuận gộp mà không tối ưu giải phóng hàng tồn cũ."
            ),
            "preliminary_evidence": {
                "spearman_age_vs_discount": primary_corr["spearman_rho"],
                "spearman_age_vs_discount_p": primary_corr["spearman_p"],
                "kruskal_age_bands_discount_stat": float(kw_age_disc.statistic),
                "kruskal_age_bands_discount_p": float(kw_age_disc.pvalue),
                "spearman_discount_vs_gross_margin": float(
                    corr_df.loc[
                        (corr_df["var_x"] == "discount_rate") & (corr_df["var_y"] == "gross_margin"),
                        "spearman_rho",
                    ].iloc[0]
                ),
            },
            "how_to_verify_in_task4": (
                "Phân rã biến động doanh thu và lợi nhuận gộp Q3 vs Q4 theo dải giảm giá và dải tuổi bộ sưu tập; "
                "kiểm tra xem mức sụt giảm lợi nhuận gộp Q4 có xảy ra đồng loạt trên cả hàng mới (<=120 ngày) lẫn hàng cũ (>180 ngày) hay không."
            ),
        },
        {
            "hypothesis_id": "H2",
            "title": "Cú sốc tăng giảm giá trong Quý IV tập trung theo kênh bán (đặc biệt LIVE) và lan đều các nhóm hàng là nguyên nhân chính kéo tụt lợi nhuận gộp Q4",
            "verifiable_statement": (
                "Trong khi cơ cấu nhóm hàng (TOP, BOTTOM, DRESS, ACCESSORY) có mức giảm giá (~7,68%–7,77%, Kruskal p = 0,492) và biên lợi nhuận "
                "(~47,36%–47,72%, p = 0,740) rất cân bằng, sự phân hóa lớn nhất lại nằm ở kênh bán (LIVE giảm TB 9,56%, biên LN 46,41% so với "
                "WEB 6,84%/48,17% và STORE 6,85%/48,04%; Kruskal p < 1e-135) và thời điểm Q4 (giảm giá TB nhảy vọt từ 6,92% ở Q3 lên 10,47% ở Q4, "
                "Mann-Whitney p < 1e-239 trong khi tuổi BST không đổi, p = 0,322). Đợt tăng giảm giá Q4 khiến lợi nhuận gộp Q4 giảm sâu dù sản lượng tăng."
            ),
            "preliminary_evidence": {
                "kruskal_category_discount_stat": float(kw_cat_disc.statistic),
                "kruskal_category_discount_p": float(kw_cat_disc.pvalue),
                "kruskal_category_gm_stat": float(kw_cat_gm.statistic),
                "kruskal_category_gm_p": float(kw_cat_gm.pvalue),
                "kruskal_channel_discount_stat": float(kw_ch_disc.statistic),
                "kruskal_channel_discount_p": float(kw_ch_disc.pvalue),
                "kruskal_channel_gm_stat": float(kw_ch_gm.statistic),
                "kruskal_channel_gm_p": float(kw_ch_gm.pvalue),
                "q3_mean_discount": float(q3_sub["discount_rate"].mean()),
                "q4_mean_discount": float(q4_sub["discount_rate"].mean()),
                "mw_q3_q4_discount_p": float(mw_q3_q4_disc.pvalue),
                "q3_mean_age": float(q3_sub["collection_age_days"].mean()),
                "q4_mean_age": float(q4_sub["collection_age_days"].mean()),
                "mw_q3_q4_age_p": float(mw_q3_q4_age.pvalue),
            },
            "how_to_verify_in_task4": (
                "Thực hiện phân rã đóng góp Q4 - Q3 độc lập theo từng chiều channel, category, region, segment và store_id; "
                "định lượng phần đóng góp của kênh LIVE, từng nhóm hàng và từng cửa hàng vào chênh lệch doanh thu, lợi nhuận gộp và tỷ lệ đổi hàng (EXCHANGE_REQUEST)."
            ),
        },
    ]

    summary: dict[str, Any] = {
        "run_timestamp": dt.datetime.now().isoformat(timespec="seconds"),
        "scope": "ALL COMPLETED transactions in output/clean.csv (Year 2025, no sampling)",
        "std_convention": STD_CONVENTION,
        "completed_rows": int(len(comp_df)),
        "revenue_stats_completed": rev_stats,
        "supporting_numeric_stats_completed": other_stats,
        "distribution_diagnostics_age_discount": {
            "discount_zero_share": disc_zero_share,
            "discount_unique_values": disc_unique_vals,
            "normality_test_p_age": float(p_norm_age),
            "normality_test_p_discount": float(p_norm_disc),
            "recommended_correlation": "Spearman",
        },
        "primary_correlation_age_vs_discount": primary_corr,
        "category_correlations_age_vs_discount": cat_corrs,
        "all_correlations": corr_rows,
        "age_band_profile": age_band_df.to_dict(orient="records"),
        "monthly_trends_2025": monthly_df.to_dict(orient="records"),
        "category_structure": cat_df.to_dict(orient="records"),
        "channel_structure": ch_df.to_dict(orient="records"),
        "valid_outliers_audited": audited_outliers,
        "outlier_impact_reference": outlier_impact,
        "hypotheses": hypotheses,
        "charts": {
            "chart1_revenue_distribution": str(c1_path.resolve()),
            "chart2_monthly_trends_2025": str(c2_path.resolve()),
            "chart3_category_channel_structure": str(c3_path.resolve()),
            "chart4_age_vs_discount_by_category": str(c4_path.resolve()),
        },
    }

    (output_dir / "eda_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (output_dir / "eda_hypotheses.json").write_text(
        json.dumps(hypotheses, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    return summary


def print_console_eda(summary: dict[str, Any]) -> None:
    rs = summary["revenue_stats_completed"]
    pc = summary["primary_correlation_age_vs_discount"]
    dd = summary["distribution_diagnostics_age_discount"]
    oi = summary["outlier_impact_reference"]

    print("=" * 82)
    print("KẾT QUẢ EDA & GIẢ THUYẾT (TASK 3 - eda.py) — TẬP COMPLETED (N = 39,780)")
    print("=" * 82)
    print(f"Quy ước độ lệch chuẩn : {summary['std_convention']}")
    print(f"Revenue N             : {rs['n_valid']:,}")
    print(f"Revenue Mean          : {rs['mean']:,.2f} VND")
    print(f"Revenue Median (P50)  : {rs['median']:,.2f} VND")
    print(f"Revenue Std (ddof=1)  : {rs['std']:,.2f} VND")
    print(f"Revenue P25 / P75     : {rs['p25']:,.2f} / {rs['p75']:,.2f} VND (IQR = {rs['iqr']:,.2f} VND)")
    print(f"Revenue Min / Max     : {rs['min']:,.0f} / {rs['max']:,.0f} VND")
    print(f"Revenue Skewness      : {rs['skewness']:+.4f}")
    print("-" * 82)
    print("TƯƠNG QUAN collection_age_days vs discount_rate (COMPLETED):")
    print(f"  Valid Pairs (N)     : {pc['n_valid_pairs']:,}")
    print(f"  Spearman rho        : {pc['spearman_rho']:+.6f} (p = {pc['spearman_p']:.3e})")
    print(f"  Pearson r           : {pc['pearson_r']:+.6f} (p = {pc['pearson_p']:.3e})")
    print(f"  Tỷ lệ discount = 0  : {dd['discount_zero_share']*100:.2f}% | Normality p(age)={dd['normality_test_p_age']:.2e}, p(disc)={dd['normality_test_p_discount']:.2e}")
    print("-" * 82)
    print("NGOẠI LAI HỢP LỆ (GIỮ NGUYÊN 100%):")
    print(f"  Số GD outlier (COMPLETED): {oi['completed_outlier_count']:,} ({oi['completed_outlier_share_tx_pct']:.2f}% GD, đóng góp {oi['completed_outlier_revenue_share_pct']:.2f}% doanh thu)")
    for rec in summary["valid_outliers_audited"][:3]:
        print(
            f"  - {rec['record_id']} ({rec['source_file']}:{rec['source_row']}): "
            f"qty={rec['quantity']}, price={rec['unit_price']:,.0f}, disc={rec['discount_rate']*100:.0f}%, "
            f"rev={rec['revenue']:,} VND, rules_pass={rec['all_business_rules_pass']}"
        )
    print("=" * 82)


def main() -> int:
    parser = argparse.ArgumentParser(description="Task 3: EDA & Hypothesis Formation (DA301 Exam 06)")
    parser.add_argument("--clean", default="output/clean.csv", help="Đường dẫn tới output/clean.csv")
    parser.add_argument("--context", default="context.csv", help="Đường dẫn tới context.csv")
    parser.add_argument("--output-dir", default="output", help="Thư mục xuất kết quả")
    args = parser.parse_args()

    clean_path = Path(args.clean)
    context_path = Path(args.context)
    if not context_path.exists() and Path("Du_lieu/De_06/context.csv").exists():
        context_path = Path("Du_lieu/De_06/context.csv")
    output_dir = Path(args.output_dir)

    summary = run_eda(clean_path=clean_path, context_path=context_path, output_dir=output_dir)
    print_console_eda(summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
