"""Skill 3: kpi_diagnostic — Tính KPI, Đối chiếu Chỉ tiêu Anti-Fanout & Chẩn đoán Q3 vs Q4 (Đề 06 - DA301).

Tuân thủ tuyệt đối DATA_DICTIONARY.md & .agent/rules/rules.md:
- Tính toàn bộ KPI bằng Python (Decimal cho số học chính xác), dùng tỷ lệ của tổng
  (SUM(g)/SUM(r), SUM(r)/SUM(revenue_target)), tuyệt đối không lấy trung bình các tỷ lệ con.
- Mẫu số = 0 -> trả về NA (None/chuỗi 'NA') kèm giải thích.
- Gộp KPI về cấp (month, store_id) TRƯỚC khi nối targets.csv và context.csv (Anti-Fanout);
  đối soát số giao dịch, tổng doanh thu và tổng chỉ tiêu trước/sau nối.
- So sánh Quý III (07-09/2025) vs Quý IV (10-12/2025) trên cùng phạm vi 30 cửa hàng;
  phân rã Delta Gross Profit (và Delta Revenue) độc lập theo 4 chiều:
  category, channel, region, segment — tổng mỗi chiều khớp 100% chênh lệch tổng.
- Kiểm chứng 2 giả thuyết Bước 3 (H1, H2) và so sánh nhóm bộ sưu tập <= 90 ngày vs > 90 ngày.
- Xuất output/kpi_summary.csv, output/q3_q4_decomposition.csv,
  output/kpi_monthly_store.csv và output/kpi_diagnostic_report.json.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
from decimal import Decimal
from pathlib import Path
from typing import Any, Optional

import numpy as np
import pandas as pd
from scipy import stats


def safe_ratio_dec(numerator: Decimal, denominator: Decimal) -> tuple[Optional[Decimal], Optional[str]]:
    """Exact Decimal division; returns (None, explanation) if denominator == 0."""
    if denominator == Decimal("0"):
        return None, "Mẫu số bằng 0 -> trả về NA (không thực hiện phép chia cho 0)."
    return numerator / denominator, None


def dec_sum(series: pd.Series) -> Decimal:
    """Exact Decimal sum of integer/numeric series."""
    total = Decimal("0")
    for v in series:
        if pd.notna(v):
            total += Decimal(str(int(v))) if isinstance(v, (int, np.integer)) else Decimal(str(v))
    return total


def build_monthly_store_mart(
    clean_df: pd.DataFrame, targets_df: pd.DataFrame, context_df: pd.DataFrame
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Aggregate clean_df to (month, store_id) BEFORE joining targets.csv & context.csv (Anti-Fanout)."""
    comp_df = clean_df[clean_df["status"] == "COMPLETED"].copy()
    comp_df["gross_list_value"] = comp_df["quantity"].astype(float) * comp_df["unit_price"].astype(float)

    # Pre-join totals for Anti-Fanout audit
    tx_total_before = int(len(clean_df))
    comp_tx_before = int(len(comp_df))
    rev_before = dec_sum(clean_df["revenue"])
    gp_before = dec_sum(clean_df["gross_profit"])

    targets_clean = targets_df.copy()
    targets_clean["month"] = targets_clean["month"].str.strip()
    targets_clean["store_id"] = targets_clean["store_id"].str.strip().str.upper()
    targets_clean["revenue_target"] = targets_clean["revenue_target"].astype(int)

    context_clean = context_df.copy()
    context_clean["month"] = context_clean["month"].str.strip()
    context_clean["store_id"] = context_clean["store_id"].str.strip().str.upper()
    context_clean["promo_index"] = context_clean["promo_index"].astype(float)
    context_clean["operating_days"] = context_clean["operating_days"].astype(int)

    target_sum_before = dec_sum(targets_clean["revenue_target"])
    assert targets_clean.duplicated(subset=["month", "store_id"]).sum() == 0, "targets.csv duplicate keys!"
    assert context_clean.duplicated(subset=["month", "store_id"]).sum() == 0, "context.csv duplicate keys!"

    # Aggregate ALL clean rows by (month, store_id)
    all_ms = (
        clean_df.groupby(["month", "store_id"], as_index=False)
        .agg(
            total_clean_tx=("record_id", "count"),
            completed_tx=("status", lambda s: int((s == "COMPLETED").sum())),
            cancelled_tx=("status", lambda s: int((s == "CANCELLED").sum())),
            returned_tx=("status", lambda s: int((s == "RETURNED").sum())),
            revenue=("revenue", "sum"),
            cogs=("cogs", "sum"),
            gross_profit=("gross_profit", "sum"),
            unit_name=("unit_name", "first"),
            region=("region", "first"),
        )
    )

    # Aggregate COMPLETED-specific metrics by (month, store_id)
    comp_ms = (
        comp_df.groupby(["month", "store_id"], as_index=False)
        .agg(
            exchange_completed_tx=("has_exchange_request", "sum"),
            mean_discount_rate=("discount_rate", "mean"),
            gross_list_value=("gross_list_value", "sum"),
            mean_collection_age=("collection_age_days", "mean"),
        )
    )

    ms = all_ms.merge(comp_ms, on=["month", "store_id"], how="left", validate="one_to_one")
    ms["exchange_completed_tx"] = ms["exchange_completed_tx"].fillna(0).astype(int)

    # Join targets & context strictly at (month, store_id) level
    ms = targets_clean.merge(ms, on=["month", "store_id"], how="left", validate="one_to_one")
    ms = ms.merge(context_clean, on=["month", "store_id"], how="left", validate="one_to_one")

    # Fill 0 counts if any store-month had zero transactions (verify none lost)
    for col in ("total_clean_tx", "completed_tx", "cancelled_tx", "returned_tx", "revenue", "cogs", "gross_profit", "exchange_completed_tx"):
        ms[col] = ms[col].fillna(0).astype(int)

    ms["quarter"] = ms["month"].apply(lambda m: f"Q{(int(m.split('-')[1]) - 1) // 3 + 1}")

    # Ratio metrics with zero-denominator -> NaN (NA)
    ms["gross_margin_ratio"] = np.where(ms["revenue"] > 0, ms["gross_profit"] / ms["revenue"], np.nan)
    ms["aov_completed"] = np.where(ms["completed_tx"] > 0, ms["revenue"] / ms["completed_tx"], np.nan)
    ms["target_achievement_rate"] = np.where(
        ms["revenue_target"] > 0, ms["revenue"] / ms["revenue_target"], np.nan
    )
    ms["exchange_request_rate"] = np.where(
        ms["completed_tx"] > 0, ms["exchange_completed_tx"] / ms["completed_tx"], np.nan
    )
    ms["weighted_discount_rate"] = np.where(
        ms["gross_list_value"] > 0, 1.0 - (ms["revenue"] / ms["gross_list_value"]), np.nan
    )
    ms["revenue_gap_vs_target"] = ms["revenue"] - ms["revenue_target"]

    # Post-join Anti-Fanout audit
    tx_total_after = int(ms["total_clean_tx"].sum())
    comp_tx_after = int(ms["completed_tx"].sum())
    rev_after = dec_sum(ms["revenue"])
    gp_after = dec_sum(ms["gross_profit"])
    target_sum_after = dec_sum(ms["revenue_target"])

    antifanout = {
        "month_store_rows": int(len(ms)),
        "expected_month_store_rows": int(len(targets_clean)),
        "total_clean_tx_before": tx_total_before,
        "total_clean_tx_after": tx_total_after,
        "completed_tx_before": comp_tx_before,
        "completed_tx_after": comp_tx_after,
        "revenue_before": int(rev_before),
        "revenue_after": int(rev_after),
        "gross_profit_before": int(gp_before),
        "gross_profit_after": int(gp_after),
        "revenue_target_sum_before": int(target_sum_before),
        "revenue_target_sum_after": int(target_sum_after),
        "antifanout_pass": (
            len(ms) == len(targets_clean)
            and tx_total_before == tx_total_after
            and comp_tx_before == comp_tx_after
            and rev_before == rev_after
            and gp_before == gp_after
            and target_sum_before == target_sum_after
        ),
    }
    if not antifanout["antifanout_pass"]:
        raise AssertionError(f"Anti-Fanout check FAILED: {antifanout}")

    return ms, antifanout


def build_kpi_summary_table(
    clean_df: pd.DataFrame, ms_df: pd.DataFrame
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Compute the 5 required general KPIs + 1 Exam-06 specific KPI with exact Decimal arithmetic."""
    comp_df = clean_df[clean_df["status"] == "COMPLETED"]

    total_rev = dec_sum(clean_df["revenue"])
    total_cogs = dec_sum(clean_df["cogs"])
    total_gp = dec_sum(clean_df["gross_profit"])
    completed_cnt = Decimal(int(len(comp_df)))
    total_target = dec_sum(ms_df["revenue_target"])
    exchange_comp_cnt = Decimal(int(comp_df["has_exchange_request"].sum()))

    gm_ratio, gm_note = safe_ratio_dec(total_gp, total_rev)
    aov_val, aov_note = safe_ratio_dec(total_rev, completed_cnt)
    target_ach, target_note = safe_ratio_dec(total_rev, total_target)
    exch_rate, exch_note = safe_ratio_dec(exchange_comp_cnt, completed_cnt)

    rows = [
        {
            "kpi_code": "KPI_01_TOTAL_REVENUE",
            "kpi_type": "KPI chung",
            "kpi_name": "Tổng doanh thu",
            "formula": "SUM(r) với r = ROUND_HALF_UP(quantity * unit_price * (1 - discount_rate)) trên COMPLETED; CANCELLED/RETURNED = 0",
            "unit": "VNĐ",
            "granularity": "Toàn chuỗi năm 2025 (tổng hợp từ 45.120 giao dịch sạch)",
            "numerator": int(total_rev),
            "denominator": "Không áp dụng (chỉ số cộng dồn)",
            "value": int(total_rev),
            "value_formatted": f"{int(total_rev):,} VNĐ",
            "zero_denominator_rule": "Không áp dụng (tổng bằng 0 VNĐ nếu không có giao dịch COMPLETED)",
            "business_meaning": "Đo quy mô doanh thu thực ghi nhận của Chuỗi thời trang Sắc Việt trong năm 2025 sau chiết khấu, không gồm VAT và loại bỏ đơn hủy/trả hàng.",
        },
        {
            "kpi_code": "KPI_02_TOTAL_GROSS_PROFIT",
            "kpi_type": "KPI chung",
            "kpi_name": "Tổng lợi nhuận gộp",
            "formula": "SUM(g) = SUM(r - c) với c = quantity * unit_cost trên COMPLETED; CANCELLED/RETURNED = 0",
            "unit": "VNĐ",
            "granularity": "Toàn chuỗi năm 2025 (tổng hợp từ 45.120 giao dịch sạch)",
            "numerator": int(total_gp),
            "denominator": "Không áp dụng (chỉ số cộng dồn)",
            "value": int(total_gp),
            "value_formatted": f"{int(total_gp):,} VNĐ",
            "zero_denominator_rule": "Không áp dụng (tổng bằng 0 VNĐ nếu không có giao dịch COMPLETED)",
            "business_meaning": "Đo phần giá trị tạo ra trực tiếp sau khi trừ giá vốn hàng bán (chưa trừ chi phí cố định), là nguồn bù đắp chi phí vận hành và tạo lợi nhuận ròng.",
        },
        {
            "kpi_code": "KPI_03_GROSS_MARGIN",
            "kpi_type": "KPI chung",
            "kpi_name": "Biên lợi nhuận gộp",
            "formula": "SUM(g) / SUM(r) (tỷ lệ của tổng; KHÔNG lấy trung bình các biên con)",
            "unit": "%",
            "granularity": "Toàn chuỗi năm 2025 (tính từ tổng SUM(g) / SUM(r))",
            "numerator": int(total_gp),
            "denominator": int(total_rev),
            "value": round(float(gm_ratio), 6) if gm_ratio is not None else "NA",
            "value_formatted": f"{float(gm_ratio) * 100:.2f}%" if gm_ratio is not None else "NA",
            "zero_denominator_rule": "Nếu SUM(r) = 0 -> trả về NA và giải thích (không chia cho 0)",
            "business_meaning": "Phản ánh tỷ lệ lợi nhuận gộp giữ lại trên mỗi đồng doanh thu sau giảm giá; chỉ số nhạy cảm trực tiếp với chính sách chiết khấu và cơ cấu kênh/nhóm hàng.",
        },
        {
            "kpi_code": "KPI_04_AOV_COMPLETED",
            "kpi_type": "KPI chung",
            "kpi_name": "Giá trị giao dịch hoàn tất bình quân (AOV)",
            "formula": "SUM(r) / COUNT(COMPLETED)",
            "unit": "VNĐ / giao dịch",
            "granularity": "Toàn chuỗi năm 2025 (39.780 giao dịch COMPLETED)",
            "numerator": int(total_rev),
            "denominator": int(completed_cnt),
            "value": round(float(aov_val), 2) if aov_val is not None else "NA",
            "value_formatted": f"{float(aov_val):,.0f} VNĐ" if aov_val is not None else "NA",
            "zero_denominator_rule": "Nếu COUNT(COMPLETED) = 0 -> trả về NA và giải thích",
            "business_meaning": "Đo quy mô doanh thu trung bình trên mỗi đơn hàng hoàn tất; chịu ảnh hưởng đồng thời bởi sản lượng/đơn, đơn giá niêm yết và mức giảm giá (cần đọc kèm Median 1.668.960 VNĐ do phân phối lệch phải).",
        },
        {
            "kpi_code": "KPI_05_TARGET_ACHIEVEMENT",
            "kpi_type": "KPI chung",
            "kpi_name": "Tỷ lệ hoàn thành chỉ tiêu doanh thu",
            "formula": "SUM(r) / SUM(revenue_target) sau khi gộp về cấp (month, store_id) [360 dòng] nối targets.csv",
            "unit": "%",
            "granularity": "Cấp (month, store_id) — 12 tháng × 30 cửa hàng = 360 dòng (Anti-Fanout)",
            "numerator": int(total_rev),
            "denominator": int(total_target),
            "value": round(float(target_ach), 6) if target_ach is not None else "NA",
            "value_formatted": f"{float(target_ach) * 100:.2f}%" if target_ach is not None else "NA",
            "zero_denominator_rule": "Nếu SUM(revenue_target) = 0 hoặc tháng chưa có chỉ tiêu (như 01/2026) -> trả về NA, không tự điền 0",
            "business_meaning": "Đánh giá mức độ thực hiện kế hoạch doanh thu năm 2025 của toàn chuỗi so với mục tiêu giao cho 30 cửa hàng theo từng tháng.",
        },
        {
            "kpi_code": "KPI_06_EXCHANGE_REQUEST_RATE",
            "kpi_type": "KPI riêng Đề 06",
            "kpi_name": "Tỷ lệ giao dịch đề nghị đổi hàng (EXCHANGE_REQUEST)",
            "formula": "COUNT(COMPLETED có >= 1 sự kiện EXCHANGE_REQUEST) / COUNT(COMPLETED)",
            "unit": "%",
            "granularity": "Cấp giao dịch COMPLETED (sau khi gộp events.csv về record_id, Anti-Fanout)",
            "numerator": int(exchange_comp_cnt),
            "denominator": int(completed_cnt),
            "value": round(float(exch_rate), 6) if exch_rate is not None else "NA",
            "value_formatted": f"{float(exch_rate) * 100:.2f}%" if exch_rate is not None else "NA",
            "zero_denominator_rule": "Nếu COUNT(COMPLETED) = 0 -> trả về NA và giải thích",
            "business_meaning": "Đo tần suất phát sinh yêu cầu đổi hàng trên các đơn đã hoàn tất (phản ánh chi phí xử lý hậu mãi, rủi ro sai kích cỡ/mẫu mã); lưu ý điểm event_score là dữ liệu giả lập, không dùng suy diễn chất lượng nhân viên.",
        },
    ]

    kpi_df = pd.DataFrame(rows)
    kpi_dict = {
        "total_revenue": int(total_rev),
        "total_cogs": int(total_cogs),
        "total_gross_profit": int(total_gp),
        "gross_margin_ratio": float(gm_ratio) if gm_ratio is not None else None,
        "completed_count": int(completed_cnt),
        "aov_completed": float(aov_val) if aov_val is not None else None,
        "total_revenue_target": int(total_target),
        "target_achievement_rate": float(target_ach) if target_ach is not None else None,
        "exchange_completed_count": int(exchange_comp_cnt),
        "exchange_request_rate": float(exch_rate) if exch_rate is not None else None,
    }
    return kpi_df, kpi_dict


def compute_period_metrics(comp_sub: pd.DataFrame, ms_sub: Optional[pd.DataFrame] = None) -> dict[str, Any]:
    """Compute standardized KPIs for any subset of COMPLETED transactions."""
    rev = dec_sum(comp_sub["revenue"])
    cogs = dec_sum(comp_sub["cogs"])
    gp = dec_sum(comp_sub["gross_profit"])
    tx = int(len(comp_sub))
    qty = int(comp_sub["quantity"].sum()) if tx > 0 else 0
    exch_tx = int(comp_sub["has_exchange_request"].sum()) if tx > 0 else 0
    gross_list = float((comp_sub["quantity"].astype(float) * comp_sub["unit_price"].astype(float)).sum()) if tx > 0 else 0.0

    gm = float(gp / rev) if rev > 0 else None
    aov = float(rev / Decimal(tx)) if tx > 0 else None
    exch_rate = (exch_tx / tx) if tx > 0 else None
    mean_disc = float(comp_sub["discount_rate"].mean()) if tx > 0 else None
    w_disc = (1.0 - float(rev) / gross_list) if gross_list > 0 else None
    mean_age = float(comp_sub["collection_age_days"].mean()) if tx > 0 else None

    res: dict[str, Any] = {
        "completed_tx": tx,
        "total_qty": qty,
        "revenue": int(rev),
        "cogs": int(cogs),
        "gross_profit": int(gp),
        "gross_margin_ratio": gm,
        "aov_completed": aov,
        "mean_discount_rate": mean_disc,
        "weighted_discount_rate": w_disc,
        "mean_collection_age": mean_age,
        "exchange_completed_tx": exch_tx,
        "exchange_request_rate": exch_rate,
    }

    if ms_sub is not None:
        tgt = dec_sum(ms_sub["revenue_target"])
        res["revenue_target"] = int(tgt)
        res["target_achievement_rate"] = float(rev / tgt) if tgt > 0 else None
        res["mean_promo_index"] = float(ms_sub["promo_index"].mean()) if len(ms_sub) > 0 else None
    return res


def pct_change_safe(q3_val: Optional[float], q4_val: Optional[float]) -> Optional[float]:
    if q3_val is None or q4_val is None or q3_val == 0:
        return None
    return (q4_val - q3_val) / q3_val


def run_q3_vs_q4_analysis(
    clean_df: pd.DataFrame, ms_df: pd.DataFrame
) -> tuple[dict[str, Any], pd.DataFrame, dict[str, Any]]:
    """Compare Q3 (07-09/2025) vs Q4 (10-12/2025) on identical store scope & decompose across 4 independent dimensions."""
    comp_df = clean_df[clean_df["status"] == "COMPLETED"].copy()
    q3_comp = comp_df[comp_df["quarter"] == "Q3"].copy()
    q4_comp = comp_df[comp_df["quarter"] == "Q4"].copy()
    q3_ms = ms_df[ms_df["quarter"] == "Q3"].copy()
    q4_ms = ms_df[ms_df["quarter"] == "Q4"].copy()

    # Verify identical store scope (30 stores)
    q3_stores = set(q3_ms["store_id"].unique())
    q4_stores = set(q4_ms["store_id"].unique())
    same_scope = (q3_stores == q4_stores) and (len(q3_stores) == 30)
    if not same_scope:
        raise AssertionError("Phạm vi cửa hàng giữa Q3 và Q4 không trùng khớp!")

    q3_m = compute_period_metrics(q3_comp, q3_ms)
    q4_m = compute_period_metrics(q4_comp, q4_ms)

    delta_rev = q4_m["revenue"] - q3_m["revenue"]
    delta_gp = q4_m["gross_profit"] - q3_m["gross_profit"]
    delta_gm = q4_m["gross_margin_ratio"] - q3_m["gross_margin_ratio"]
    delta_mean_disc = q4_m["mean_discount_rate"] - q3_m["mean_discount_rate"]
    delta_w_disc = q4_m["weighted_discount_rate"] - q3_m["weighted_discount_rate"]
    delta_exch = q4_m["exchange_request_rate"] - q3_m["exchange_request_rate"]
    delta_tgt_ach = q4_m["target_achievement_rate"] - q3_m["target_achievement_rate"]

    overall_q3_q4 = {
        "store_scope_count": len(q3_stores),
        "same_store_scope_verified": same_scope,
        "q3": q3_m,
        "q4": q4_m,
        "changes": {
            "delta_revenue": delta_rev,
            "pct_change_revenue": pct_change_safe(q3_m["revenue"], q4_m["revenue"]),
            "delta_gross_profit": delta_gp,
            "pct_change_gross_profit": pct_change_safe(q3_m["gross_profit"], q4_m["gross_profit"]),
            "delta_gross_margin_ratio": delta_gm,
            "delta_gross_margin_pp": delta_gm * 100.0,
            "pct_change_gross_margin": pct_change_safe(q3_m["gross_margin_ratio"], q4_m["gross_margin_ratio"]),
            "delta_mean_discount_rate": delta_mean_disc,
            "delta_mean_discount_pp": delta_mean_disc * 100.0,
            "pct_change_mean_discount": pct_change_safe(q3_m["mean_discount_rate"], q4_m["mean_discount_rate"]),
            "delta_weighted_discount_rate": delta_w_disc,
            "delta_weighted_discount_pp": delta_w_disc * 100.0,
            "pct_change_weighted_discount": pct_change_safe(q3_m["weighted_discount_rate"], q4_m["weighted_discount_rate"]),
            "delta_completed_tx": q4_m["completed_tx"] - q3_m["completed_tx"],
            "pct_change_completed_tx": pct_change_safe(q3_m["completed_tx"], q4_m["completed_tx"]),
            "delta_total_qty": q4_m["total_qty"] - q3_m["total_qty"],
            "pct_change_total_qty": pct_change_safe(q3_m["total_qty"], q4_m["total_qty"]),
            "delta_aov": q4_m["aov_completed"] - q3_m["aov_completed"],
            "pct_change_aov": pct_change_safe(q3_m["aov_completed"], q4_m["aov_completed"]),
            "delta_target_achievement_pp": delta_tgt_ach * 100.0,
            "delta_exchange_rate_pp": delta_exch * 100.0,
            "pct_change_exchange_rate": pct_change_safe(q3_m["exchange_request_rate"], q4_m["exchange_request_rate"]),
        },
    }

    # Decompose across 4 independent dimensions (NEVER sum across different dimensions!)
    dimensions = ("category", "channel", "region", "segment")
    decomp_rows: list[dict[str, Any]] = []
    reconciliation_by_dim: dict[str, Any] = {}

    for dim in dimensions:
        groups = sorted(comp_df[dim].dropna().unique().tolist())
        dim_delta_gp_sum = 0
        dim_delta_rev_sum = 0
        dim_q3_gp_sum = 0
        dim_q4_gp_sum = 0

        for grp_val in groups:
            g_q3 = compute_period_metrics(q3_comp[q3_comp[dim] == grp_val])
            g_q4 = compute_period_metrics(q4_comp[q4_comp[dim] == grp_val])

            d_rev = g_q4["revenue"] - g_q3["revenue"]
            d_gp = g_q4["gross_profit"] - g_q3["gross_profit"]
            d_gm_pp = (
                (g_q4["gross_margin_ratio"] - g_q3["gross_margin_ratio"]) * 100.0
                if (g_q3["gross_margin_ratio"] is not None and g_q4["gross_margin_ratio"] is not None)
                else None
            )
            d_disc_pp = (
                (g_q4["mean_discount_rate"] - g_q3["mean_discount_rate"]) * 100.0
                if (g_q3["mean_discount_rate"] is not None and g_q4["mean_discount_rate"] is not None)
                else None
            )

            dim_delta_gp_sum += d_gp
            dim_delta_rev_sum += d_rev
            dim_q3_gp_sum += g_q3["gross_profit"]
            dim_q4_gp_sum += g_q4["gross_profit"]

            decomp_rows.append(
                {
                    "dimension": dim,
                    "group_value": grp_val,
                    "q3_completed_tx": g_q3["completed_tx"],
                    "q4_completed_tx": g_q4["completed_tx"],
                    "q3_revenue": g_q3["revenue"],
                    "q4_revenue": g_q4["revenue"],
                    "delta_revenue": d_rev,
                    "pct_change_revenue": pct_change_safe(g_q3["revenue"], g_q4["revenue"]),
                    "revenue_contribution_share": (d_rev / delta_rev) if delta_rev != 0 else None,
                    "q3_gross_profit": g_q3["gross_profit"],
                    "q4_gross_profit": g_q4["gross_profit"],
                    "delta_gross_profit": d_gp,
                    "pct_change_gross_profit": pct_change_safe(g_q3["gross_profit"], g_q4["gross_profit"]),
                    "gp_contribution_share": (d_gp / delta_gp) if delta_gp != 0 else None,
                    "q3_gross_margin_ratio": g_q3["gross_margin_ratio"],
                    "q4_gross_margin_ratio": g_q4["gross_margin_ratio"],
                    "delta_gross_margin_pp": d_gm_pp,
                    "q3_mean_discount_rate": g_q3["mean_discount_rate"],
                    "q4_mean_discount_rate": g_q4["mean_discount_rate"],
                    "delta_mean_discount_pp": d_disc_pp,
                    "q3_weighted_discount_rate": g_q3["weighted_discount_rate"],
                    "q4_weighted_discount_rate": g_q4["weighted_discount_rate"],
                    "q3_exchange_rate": g_q3["exchange_request_rate"],
                    "q4_exchange_rate": g_q4["exchange_request_rate"],
                }
            )

        gp_exact_match = (dim_delta_gp_sum == delta_gp)
        rev_exact_match = (dim_delta_rev_sum == delta_rev)
        if not gp_exact_match or not rev_exact_match:
            raise AssertionError(
                f"Phân rã chiều '{dim}' không khớp tổng! "
                f"GP: {dim_delta_gp_sum} vs {delta_gp}; Rev: {dim_delta_rev_sum} vs {delta_rev}"
            )

        reconciliation_by_dim[dim] = {
            "groups_count": len(groups),
            "sum_q3_gp": dim_q3_gp_sum,
            "sum_q4_gp": dim_q4_gp_sum,
            "sum_delta_gp": dim_delta_gp_sum,
            "total_delta_gp": delta_gp,
            "gp_diff_vnd": dim_delta_gp_sum - delta_gp,
            "gp_exact_match_100pct": gp_exact_match,
            "sum_delta_revenue": dim_delta_rev_sum,
            "total_delta_revenue": delta_rev,
            "revenue_diff_vnd": dim_delta_rev_sum - delta_rev,
            "revenue_exact_match_100pct": rev_exact_match,
        }

    decomp_df = pd.DataFrame(decomp_rows)
    return overall_q3_q4, decomp_df, reconciliation_by_dim


def compare_collection_age_90d(clean_df: pd.DataFrame) -> dict[str, Any]:
    """Compare collection_age_days <= 90 vs > 90 on Full Year 2025 AND split by Q3 vs Q4."""
    comp_df = clean_df[clean_df["status"] == "COMPLETED"].copy()
    comp_df["age_group_90d"] = np.where(comp_df["collection_age_days"] <= 90, "<= 90 ngày", "> 90 ngày")

    def _profile(df_scope: pd.DataFrame) -> dict[str, Any]:
        g_le = compute_period_metrics(df_scope[df_scope["age_group_90d"] == "<= 90 ngày"])
        g_gt = compute_period_metrics(df_scope[df_scope["age_group_90d"] == "> 90 ngày"])
        # Non-parametric test for discount_rate & gross_margin between <=90 and >90
        mw_disc = stats.mannwhitneyu(
            df_scope.loc[df_scope["age_group_90d"] == "<= 90 ngày", "discount_rate"],
            df_scope.loc[df_scope["age_group_90d"] == "> 90 ngày", "discount_rate"],
            alternative="two-sided",
        )
        mw_gm = stats.mannwhitneyu(
            df_scope.loc[df_scope["age_group_90d"] == "<= 90 ngày", "gross_margin"].dropna(),
            df_scope.loc[df_scope["age_group_90d"] == "> 90 ngày", "gross_margin"].dropna(),
            alternative="two-sided",
        )
        return {
            "le_90_days": g_le,
            "gt_90_days": g_gt,
            "diff_gt_minus_le": {
                "delta_gross_margin_pp": (g_gt["gross_margin_ratio"] - g_le["gross_margin_ratio"]) * 100.0,
                "delta_mean_discount_pp": (g_gt["mean_discount_rate"] - g_le["mean_discount_rate"]) * 100.0,
                "delta_weighted_discount_pp": (g_gt["weighted_discount_rate"] - g_le["weighted_discount_rate"]) * 100.0,
            },
            "mann_whitney_discount_p": float(mw_disc.pvalue),
            "mann_whitney_gross_margin_p": float(mw_gm.pvalue),
        }

    fy = _profile(comp_df)
    q3 = _profile(comp_df[comp_df["quarter"] == "Q3"])
    q4 = _profile(comp_df[comp_df["quarter"] == "Q4"])

    # Also Q4 vs Q3 change inside each age group (direct test of H1!)
    q3_q4_inside = {}
    for key, label in (("le_90_days", "<= 90 ngày"), ("gt_90_days", "> 90 ngày")):
        m3 = q3[key]
        m4 = q4[key]
        q3_q4_inside[key] = {
            "label": label,
            "q3_revenue": m3["revenue"],
            "q4_revenue": m4["revenue"],
            "delta_revenue": m4["revenue"] - m3["revenue"],
            "q3_gross_profit": m3["gross_profit"],
            "q4_gross_profit": m4["gross_profit"],
            "delta_gross_profit": m4["gross_profit"] - m3["gross_profit"],
            "pct_change_gross_profit": pct_change_safe(m3["gross_profit"], m4["gross_profit"]),
            "q3_margin_ratio": m3["gross_margin_ratio"],
            "q4_margin_ratio": m4["gross_margin_ratio"],
            "delta_margin_pp": (m4["gross_margin_ratio"] - m3["gross_margin_ratio"]) * 100.0,
            "q3_mean_discount": m3["mean_discount_rate"],
            "q4_mean_discount": m4["mean_discount_rate"],
            "delta_mean_discount_pp": (m4["mean_discount_rate"] - m3["mean_discount_rate"]) * 100.0,
        }

    # Verify exact match of <=90 + >90 == total_delta_gp
    total_gp_q3_q4 = (
        int(comp_df[comp_df["quarter"] == "Q4"]["gross_profit"].sum())
        - int(comp_df[comp_df["quarter"] == "Q3"]["gross_profit"].sum())
    )
    sum_age_gp_delta = q3_q4_inside["le_90_days"]["delta_gross_profit"] + q3_q4_inside["gt_90_days"]["delta_gross_profit"]
    assert sum_age_gp_delta == total_gp_q3_q4, "Age 90d decomposition mismatch!"

    return {
        "full_year_2025": fy,
        "q3_2025": q3,
        "q4_2025": q4,
        "q3_vs_q4_within_age_groups": q3_q4_inside,
        "age_group_delta_gp_exact_match": (sum_age_gp_delta == total_gp_q3_q4),
    }


def check_store_and_channel_q4_drivers(clean_df: pd.DataFrame, ms_df: pd.DataFrame) -> dict[str, Any]:
    """Identify top stores/regions/channels driving Q4 gross profit drop and target miss."""
    comp_df = clean_df[clean_df["status"] == "COMPLETED"].copy()
    q3_c = comp_df[comp_df["quarter"] == "Q3"]
    q4_c = comp_df[comp_df["quarter"] == "Q4"]

    # Channel × Quarter exact check (test whether LIVE alone or ALL channels spiked discount in Q4!)
    ch_stats = {}
    for ch in ("STORE", "WEB", "LIVE"):
        s3 = q3_c[q3_c["channel"] == ch]
        s4 = q4_c[q4_c["channel"] == ch]
        mw = stats.mannwhitneyu(s4["discount_rate"], s3["discount_rate"], alternative="two-sided")
        ch_stats[ch] = {
            "q3_mean_discount": float(s3["discount_rate"].mean()),
            "q4_mean_discount": float(s4["discount_rate"].mean()),
            "delta_discount_pp": float((s4["discount_rate"].mean() - s3["discount_rate"].mean()) * 100.0),
            "mw_discount_p": float(mw.pvalue),
            "q3_gp": int(s3["gross_profit"].sum()),
            "q4_gp": int(s4["gross_profit"].sum()),
            "delta_gp": int(s4["gross_profit"].sum() - s3["gross_profit"].sum()),
            "q3_margin": float(s3["gross_profit"].sum() / s3["revenue"].sum()),
            "q4_margin": float(s4["gross_profit"].sum() / s4["revenue"].sum()),
        }

    # Category × Quarter check
    cat_stats = {}
    for cat in ("TOP", "BOTTOM", "DRESS", "ACCESSORY"):
        s3 = q3_c[q3_c["category"] == cat]
        s4 = q4_c[q4_c["category"] == cat]
        cat_stats[cat] = {
            "q3_mean_discount": float(s3["discount_rate"].mean()),
            "q4_mean_discount": float(s4["discount_rate"].mean()),
            "delta_discount_pp": float((s4["discount_rate"].mean() - s3["discount_rate"].mean()) * 100.0),
            "delta_gp": int(s4["gross_profit"].sum() - s3["gross_profit"].sum()),
            "q3_margin": float(s3["gross_profit"].sum() / s3["revenue"].sum()),
            "q4_margin": float(s4["gross_profit"].sum() / s4["revenue"].sum()),
        }

    # Store-level Q3 vs Q4 GP & Revenue delta
    st3 = q3_c.groupby(["store_id", "unit_name", "region"], as_index=False).agg(
        q3_rev=("revenue", "sum"), q3_gp=("gross_profit", "sum"), q3_disc=("discount_rate", "mean")
    )
    st4 = q4_c.groupby(["store_id"], as_index=False).agg(
        q4_rev=("revenue", "sum"), q4_gp=("gross_profit", "sum"), q4_disc=("discount_rate", "mean")
    )
    st = st3.merge(st4, on="store_id", how="inner")
    st["delta_rev"] = st["q4_rev"] - st["q3_rev"]
    st["delta_gp"] = st["q4_gp"] - st["q3_gp"]
    st["delta_disc_pp"] = (st["q4_disc"] - st["q3_disc"]) * 100.0
    st_sorted = st.sort_values("delta_gp")

    return {
        "channel_q3_q4": ch_stats,
        "category_q3_q4": cat_stats,
        "stores_with_gp_decline": int((st["delta_gp"] < 0).sum()),
        "stores_total": int(len(st)),
        "top5_gp_declining_stores": st_sorted.head(5).to_dict(orient="records"),
        "top3_gp_improving_stores": st_sorted.tail(3).iloc[::-1].to_dict(orient="records"),
    }


def run_kpi_diagnostic(
    clean_path: Path, targets_path: Path, context_path: Path, output_dir: Path
) -> dict[str, Any]:
    """Execute full Task 4 KPI & Diagnostic pipeline."""
    clean_df = pd.read_csv(clean_path, encoding="utf-8-sig")
    targets_df = pd.read_csv(targets_path, encoding="utf-8-sig", dtype=str)
    context_df = pd.read_csv(context_path, encoding="utf-8-sig", dtype=str)

    # 1. Build Anti-Fanout (month, store_id) mart
    ms_df, antifanout = build_monthly_store_mart(clean_df, targets_df, context_df)

    # 2. Compute 5 general KPIs + 1 Exam-06 specific KPI
    kpi_df, kpi_dict = build_kpi_summary_table(clean_df, ms_df)

    # 3. Q3 vs Q4 comparison & 4-dimension decomposition
    q3_q4_overall, decomp_df, dim_reconciliation = run_q3_vs_q4_analysis(clean_df, ms_df)

    # 4. Collection age <= 90 vs > 90 days comparison
    age_90d = compare_collection_age_90d(clean_df)

    # 5. Deep drivers (channel/category/store Q3 vs Q4) for H1 & H2 verification
    drivers = check_store_and_channel_q4_drivers(clean_df, ms_df)

    # Export required CSVs & comprehensive JSON
    output_dir.mkdir(parents=True, exist_ok=True)
    kpi_df.to_csv(output_dir / "kpi_summary.csv", index=False, encoding="utf-8-sig")
    decomp_df.to_csv(output_dir / "q3_q4_decomposition.csv", index=False, encoding="utf-8-sig")
    ms_df.to_csv(output_dir / "kpi_monthly_store.csv", index=False, encoding="utf-8-sig")

    report = {
        "run_timestamp": dt.datetime.now().isoformat(timespec="seconds"),
        "antifanout_reconciliation": antifanout,
        "kpi_overall_2025": kpi_dict,
        "kpi_summary_table": kpi_df.to_dict(orient="records"),
        "q3_vs_q4_overall": q3_q4_overall,
        "q3_vs_q4_4dim_reconciliation": dim_reconciliation,
        "collection_age_90d_comparison": age_90d,
        "q4_drivers_detail": drivers,
        "outputs": {
            "kpi_summary_csv": str((output_dir / "kpi_summary.csv").resolve()),
            "q3_q4_decomposition_csv": str((output_dir / "q3_q4_decomposition.csv").resolve()),
            "kpi_monthly_store_csv": str((output_dir / "kpi_monthly_store.csv").resolve()),
            "kpi_diagnostic_report_json": str((output_dir / "kpi_diagnostic_report.json").resolve()),
        },
    }

    (output_dir / "kpi_diagnostic_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return report


def print_console_report(report: dict[str, Any]) -> None:
    af = report["antifanout_reconciliation"]
    ko = report["kpi_overall_2025"]
    qq = report["q3_vs_q4_overall"]
    ch = qq["changes"]
    dr = report["q3_vs_q4_4dim_reconciliation"]
    a90 = report["collection_age_90d_comparison"]["full_year_2025"]

    print("=" * 84)
    print("BÁO CÁO KPI & CHẨN ĐOÁN Q3 vs Q4 (TASK 4 - kpi_diagnostic.py)")
    print("=" * 84)
    print(f"ANTI-FANOUT (month, store_id = {af['month_store_rows']} dòng): PASS={af['antifanout_pass']}")
    print(f"  Revenue before/after : {af['revenue_before']:,} == {af['revenue_after']:,} VND")
    print(f"  Target  before/after : {af['revenue_target_sum_before']:,} == {af['revenue_target_sum_after']:,} VND")
    print("-" * 84)
    print("6 KPI CHÍNH NĂM 2025:")
    print(f"  1. Tổng doanh thu             : {ko['total_revenue']:>18,} VND")
    print(f"  2. Tổng lợi nhuận gộp         : {ko['total_gross_profit']:>18,} VND")
    print(f"  3. Biên lợi nhuận (SUMg/SUMr) : {ko['gross_margin_ratio']*100:>17.2f} %")
    print(f"  4. AOV COMPLETED              : {ko['aov_completed']:>18,.0f} VND")
    print(f"  5. Hoàn thành chỉ tiêu        : {ko['target_achievement_rate']*100:>17.2f} % (Target={ko['total_revenue_target']:,} VND)")
    print(f"  6. Tỷ lệ đổi hàng (Đề 06)     : {ko['exchange_request_rate']*100:>17.2f} % ({ko['exchange_completed_count']:,}/{ko['completed_count']:,})")
    print("-" * 84)
    print("SO SÁNH QUÝ III (07-09) vs QUÝ IV (10-12/2025) — 30 CỬA HÀNG:")
    print(f"  Doanh thu      : Q3={qq['q3']['revenue']:,} | Q4={qq['q4']['revenue']:,} | Delta={ch['delta_revenue']:+,} ({ch['pct_change_revenue']*100:+.2f}%)")
    print(f"  Lợi nhuận gộp  : Q3={qq['q3']['gross_profit']:,} | Q4={qq['q4']['gross_profit']:,} | Delta={ch['delta_gross_profit']:+,} ({ch['pct_change_gross_profit']*100:+.2f}%)")
    print(f"  Biên lợi nhuận : Q3={qq['q3']['gross_margin_ratio']*100:.2f}% | Q4={qq['q4']['gross_margin_ratio']*100:.2f}% | Delta={ch['delta_gross_margin_pp']:+.2f} pp ({ch['pct_change_gross_margin']*100:+.2f}%)")
    print(f"  Giảm giá TB    : Q3={qq['q3']['mean_discount_rate']*100:.2f}% | Q4={qq['q4']['mean_discount_rate']*100:.2f}% | Delta={ch['delta_mean_discount_pp']:+.2f} pp ({ch['pct_change_mean_discount']*100:+.2f}%)")
    print(f"  Giảm giá GQ    : Q3={qq['q3']['weighted_discount_rate']*100:.2f}% | Q4={qq['q4']['weighted_discount_rate']*100:.2f}% | Delta={ch['delta_weighted_discount_pp']:+.2f} pp ({ch['pct_change_weighted_discount']*100:+.2f}%)")
    print("-" * 84)
    print("KIỂM CHỨNG PHÂN RÃ DELTA GROSS PROFIT TRÊN 4 CHIỀU ĐỘC LẬP:")
    for dim, info in dr.items():
        print(f"  - {dim:10s}: SUM(delta_gp) = {info['sum_delta_gp']:>14,} == Total {info['total_delta_gp']:>14,} | Diff={info['gp_diff_vnd']} | PASS={info['gp_exact_match_100pct']}")
    print("-" * 84)
    print("SO SÁNH TUỔI BỘ SƯU TẬP <= 90 NGÀY vs > 90 NGÀY (CẢ NĂM 2025):")
    for lbl, key in (("<= 90 ngày", "le_90_days"), ("> 90 ngày", "gt_90_days")):
        m = a90[key]
        print(
            f"  {lbl:10s}: TX={m['completed_tx']:>6,} | Rev={m['revenue']:>14,} | GP={m['gross_profit']:>14,} | "
            f"Margin={m['gross_margin_ratio']*100:.2f}% | MeanDisc={m['mean_discount_rate']*100:.2f}%"
        )
    print("=" * 84)


def main() -> int:
    parser = argparse.ArgumentParser(description="Task 4: KPI & Diagnostic Pipeline (DA301 Exam 06)")
    parser.add_argument("--clean", default="output/clean.csv")
    parser.add_argument("--targets", default="targets.csv")
    parser.add_argument("--context", default="context.csv")
    parser.add_argument("--output-dir", default="output")
    args = parser.parse_args()

    targets_path = Path(args.targets)
    if not targets_path.exists() and Path("Du_lieu/De_06/targets.csv").exists():
        targets_path = Path("Du_lieu/De_06/targets.csv")
    context_path = Path(args.context)
    if not context_path.exists() and Path("Du_lieu/De_06/context.csv").exists():
        context_path = Path("Du_lieu/De_06/context.csv")

    report = run_kpi_diagnostic(
        clean_path=Path(args.clean),
        targets_path=targets_path,
        context_path=context_path,
        output_dir=Path(args.output_dir),
    )
    print_console_report(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
