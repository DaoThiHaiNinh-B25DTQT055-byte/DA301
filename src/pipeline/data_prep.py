"""Skill 1: data_prep — Chuẩn bị, khử trùng, cách ly lỗi & hợp nhất dữ liệu Đề 06 (DA301).

Tuân thủ tuyệt đối DATA_DICTIONARY.md, schema_mapping.json và manifest.json:
- Đọc dữ liệu gốc ở chế độ chỉ đọc (không sửa tệp gốc).
- Kiểm tra SHA-256 và số dòng vật lý theo manifest.json.
- Ánh xạ cột theo schema_mapping.json; thiếu cột bắt buộc -> dừng ngay, bảo toàn output cũ.
- Gắn dấu vết source_file, source_row (bắt đầu từ 1 sau header).
- Chuẩn hóa chuỗi (strip().upper()), ngày (YYYY-MM-DD hoặc DD/MM/YYYY), số (xóa dấu phẩy hàng nghìn).
- Khử trùng theo record_id TRƯỚC khi kiểm tra lỗi nghiệp vụ; trùng mã khác nội dung -> DỪNG HITL.
- Cách ly lỗi khóa/khóa ngoại/miền giá trị vào output/quarantine.csv (không đếm lặp dòng).
- Giữ đủ COMPLETED, CANCELLED, RETURNED trong output/clean.csv; đánh dấu ngoại lai hợp lệ, không xóa.
- Tính doanh thu r bằng Decimal + ROUND_HALF_UP (10.5 -> 11); CANCELLED/RETURNED có r=c=g=0.
- Tổng hợp events.csv theo record_id trước khi Left Join (Anti-Fanout); nối danh mục units/items/parties.
- Xuất output/clean.csv, output/duplicates.csv, output/quarantine.csv,
  output/quality_report.json và output/quality_report.md.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import os
import re
import sys
import tempfile
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any, Optional

import numpy as np
import pandas as pd

REQUIRED_COLUMNS: tuple[str, ...] = (
    "record_id",
    "record_date",
    "store_id",
    "sku_id",
    "customer_id",
    "channel",
    "quantity",
    "unit_price",
    "unit_cost",
    "discount_rate",
    "status",
    "collection_age_days",
)

VALID_CHANNELS: frozenset[str] = frozenset({"STORE", "WEB", "LIVE"})
VALID_STATUSES: frozenset[str] = frozenset({"COMPLETED", "CANCELLED", "RETURNED"})

RE_YYYY_MM_DD = re.compile(r"^\d{4}-\d{2}-\d{2}$")
RE_DD_MM_YYYY = re.compile(r"^\d{2}/\d{2}/\d{4}$")
RE_INT_STRICT = re.compile(r"^[+-]?\d+$")
RE_DECIMAL_STRICT = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$")


class SchemaValidationError(Exception):
    """Raised when one or more required columns are missing from a source file."""


class ConflictDuplicateError(Exception):
    """Raised when the same record_id appears with conflicting business content (HITL)."""

    def __init__(self, message: str, conflict_groups: dict[str, list[dict[str, Any]]]):
        super().__init__(message)
        self.conflict_groups = conflict_groups


def resolve_data_dir(requested_dir: Optional[str]) -> Path:
    """Resolve data directory, supporting both Du_lieu/De_06 and workspace root."""
    if requested_dir:
        p = Path(requested_dir)
        if (p / "manifest.json").exists():
            return p.resolve()
        # Fallback to workspace root if Du_lieu/De_06 does not exist
        root = Path(".").resolve()
        if (root / "manifest.json").exists():
            return root
        raise FileNotFoundError(
            f"Không tìm thấy manifest.json tại '{p}' hoặc thư mục gốc '{root}'."
        )
    for candidate in (Path("Du_lieu/De_06"), Path(".")):
        if (candidate / "manifest.json").exists():
            return candidate.resolve()
    raise FileNotFoundError("Không tìm thấy manifest.json trong workspace.")


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a file."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def count_csv_data_rows(path: Path) -> int:
    """Count physical CSV data rows (excluding header) using csv.reader."""
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        try:
            next(reader)
        except StopIteration:
            return 0
        return sum(1 for _ in reader)


def verify_manifest(data_dir: Path, manifest_path: Path) -> dict[str, Any]:
    """Verify SHA-256, byte size, and physical row counts against manifest.json."""
    with manifest_path.open("r", encoding="utf-8-sig") as f:
        manifest_entries = json.load(f)

    results = []
    all_passed = True
    for entry in manifest_entries:
        filename = entry["file"]
        fpath = data_dir / filename
        if not fpath.exists():
            all_passed = False
            results.append(
                {
                    "file": filename,
                    "exists": False,
                    "expected_rows": entry["rows"],
                    "actual_rows": None,
                    "rows_match": False,
                    "expected_bytes": entry["bytes"],
                    "actual_bytes": None,
                    "bytes_match": False,
                    "expected_sha256": entry["sha256"],
                    "actual_sha256": None,
                    "sha256_match": False,
                    "passed": False,
                }
            )
            continue

        actual_sha = sha256_file(fpath)
        actual_bytes = fpath.stat().st_size
        actual_rows = count_csv_data_rows(fpath)

        sha_ok = actual_sha == entry["sha256"]
        bytes_ok = actual_bytes == entry["bytes"]
        rows_ok = actual_rows == entry["rows"]
        passed = sha_ok and bytes_ok and rows_ok
        if not passed:
            all_passed = False

        results.append(
            {
                "file": filename,
                "exists": True,
                "expected_rows": entry["rows"],
                "actual_rows": actual_rows,
                "rows_match": rows_ok,
                "expected_bytes": entry["bytes"],
                "actual_bytes": actual_bytes,
                "bytes_match": bytes_ok,
                "expected_sha256": entry["sha256"],
                "actual_sha256": actual_sha,
                "sha256_match": sha_ok,
                "passed": passed,
            }
        )

    return {
        "all_passed": all_passed,
        "files_checked": len(results),
        "files_passed": sum(1 for r in results if r["passed"]),
        "details": results,
    }


def load_and_map_csv(
    csv_path: Path,
    col_mapping: Optional[dict[str, str]] = None,
    source_label: Optional[str] = None,
) -> list[dict[str, Any]]:
    """Read a transaction CSV using csv.DictReader, validate 12 required columns,
    map column names, and attach source_file & source_row (1-indexed after header).
    """
    label = source_label or csv_path.name
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise SchemaValidationError(f"Tệp '{label}' không có dòng tiêu đề (header).")

        raw_headers = [h.strip() for h in reader.fieldnames]
        if col_mapping:
            mapped_headers = {col_mapping.get(h, h) for h in raw_headers}
        else:
            mapped_headers = set(raw_headers)

        missing_cols = [c for c in REQUIRED_COLUMNS if c not in mapped_headers]
        if missing_cols:
            raise SchemaValidationError(
                f"Tệp '{label}' thiếu cột bắt buộc: {missing_cols}. "
                f"Dừng xử lý và giữ nguyên kết quả hợp lệ trước đó."
            )

        rows: list[dict[str, Any]] = []
        for row_num, raw_row in enumerate(reader, start=1):
            mapped: dict[str, Any] = {"source_file": label, "source_row": row_num}
            for raw_k, raw_v in raw_row.items():
                if raw_k is None:
                    continue
                clean_k = raw_k.strip()
                target_k = col_mapping.get(clean_k, clean_k) if col_mapping else clean_k
                if target_k in REQUIRED_COLUMNS:
                    mapped[target_k] = "" if raw_v is None else str(raw_v)
            rows.append(mapped)

    return rows


def parse_date_strict(raw_val: str) -> tuple[Optional[dt.date], Optional[str]]:
    """Parse strictly YYYY-MM-DD or DD/MM/YYYY."""
    s = raw_val.strip()
    if not s:
        return None, "MISSING_RECORD_DATE"
    if RE_YYYY_MM_DD.match(s):
        try:
            return dt.datetime.strptime(s, "%Y-%m-%d").date(), None
        except ValueError:
            return None, "INVALID_RECORD_DATE"
    if RE_DD_MM_YYYY.match(s):
        try:
            return dt.datetime.strptime(s, "%d/%m/%Y").date(), None
        except ValueError:
            return None, "INVALID_RECORD_DATE"
    return None, "INVALID_DATE_FORMAT"


def parse_int_strict(raw_val: str, field_name: str) -> tuple[Optional[int], Optional[str]]:
    """Strip thousand commas and parse strictly as integer."""
    s = raw_val.strip()
    if not s:
        return None, f"MISSING_{field_name.upper()}"
    cleaned = s.replace(",", "")
    if not RE_INT_STRICT.match(cleaned):
        return None, f"NON_INTEGER_{field_name.upper()}"
    try:
        return int(cleaned), None
    except ValueError:
        return None, f"INVALID_{field_name.upper()}"


def parse_decimal_strict(
    raw_val: str, field_name: str
) -> tuple[Optional[Decimal], Optional[str]]:
    """Strip thousand commas (keeping decimal dot) and parse strictly as Decimal."""
    s = raw_val.strip()
    if not s:
        return None, f"MISSING_{field_name.upper()}"
    cleaned = s.replace(",", "")
    if not RE_DECIMAL_STRICT.match(cleaned):
        return None, f"NON_NUMERIC_{field_name.upper()}"
    try:
        val = Decimal(cleaned)
        if not val.is_finite():
            return None, f"NON_FINITE_{field_name.upper()}"
        return val, None
    except InvalidOperation:
        return None, f"INVALID_{field_name.upper()}"


def normalize_transaction_row(raw_row: dict[str, Any]) -> dict[str, Any]:
    """Normalize string fields, dates, and numbers while preserving raw values and parse errors."""
    norm: dict[str, Any] = {
        "source_file": raw_row["source_file"],
        "source_row": raw_row["source_row"],
        "raw": {c: raw_row.get(c, "") for c in REQUIRED_COLUMNS},
    }

    # Normalize code/categorical strings: strip().upper()
    for col in ("record_id", "store_id", "sku_id", "customer_id", "channel", "status"):
        norm[col] = raw_row.get(col, "").strip().upper()

    # Track normalization transformations applied (for before/after quality report)
    raw_date = raw_row.get("record_date", "").strip()
    norm["_was_ddmmyyyy"] = bool(RE_DD_MM_YYYY.match(raw_date))
    norm["_was_status_case_or_ws"] = raw_row.get("status", "") != norm["status"]
    norm["_was_channel_case_or_ws"] = raw_row.get("channel", "") != norm["channel"]
    norm["_was_id_case_or_ws"] = any(
        raw_row.get(c, "") != norm[c]
        for c in ("record_id", "store_id", "sku_id", "customer_id")
    )
    norm["_had_comma_number"] = any(
        "," in raw_row.get(c, "")
        for c in ("quantity", "unit_price", "unit_cost", "discount_rate", "collection_age_days")
    )

    parse_errors: list[str] = []

    parsed_date, err = parse_date_strict(raw_row.get("record_date", ""))
    norm["record_date"] = parsed_date
    if err:
        parse_errors.append(err)

    qty, err = parse_int_strict(raw_row.get("quantity", ""), "quantity")
    norm["quantity"] = qty
    if err:
        parse_errors.append(err)

    unit_price, err = parse_decimal_strict(raw_row.get("unit_price", ""), "unit_price")
    norm["unit_price"] = unit_price
    if err:
        parse_errors.append(err)

    unit_cost, err = parse_decimal_strict(raw_row.get("unit_cost", ""), "unit_cost")
    norm["unit_cost"] = unit_cost
    if err:
        parse_errors.append(err)

    discount_rate, err = parse_decimal_strict(
        raw_row.get("discount_rate", ""), "discount_rate"
    )
    norm["discount_rate"] = discount_rate
    if err:
        parse_errors.append(err)

    col_age, err = parse_int_strict(
        raw_row.get("collection_age_days", ""), "collection_age_days"
    )
    norm["collection_age_days"] = col_age
    if err:
        parse_errors.append(err)

    norm["parse_errors"] = parse_errors
    return norm


def business_content_signature(norm_row: dict[str, Any]) -> tuple[Any, ...]:
    """Canonical signature of normalized business fields to detect exact vs conflicting duplicates."""
    def _dec_key(val: Optional[Decimal], raw_s: str) -> Any:
        if val is not None:
            # Normalize trailing zeros so Decimal('0.10') == Decimal('0.1')
            return ("DEC", val.normalize())
        return ("RAW", raw_s.strip())

    date_key = (
        ("DATE", norm_row["record_date"].isoformat())
        if norm_row["record_date"] is not None
        else ("RAW", norm_row["raw"]["record_date"].strip())
    )
    qty_key = (
        ("INT", norm_row["quantity"])
        if norm_row["quantity"] is not None
        else ("RAW", norm_row["raw"]["quantity"].strip())
    )
    age_key = (
        ("INT", norm_row["collection_age_days"])
        if norm_row["collection_age_days"] is not None
        else ("RAW", norm_row["raw"]["collection_age_days"].strip())
    )

    return (
        norm_row["record_id"],
        date_key,
        norm_row["store_id"],
        norm_row["sku_id"],
        norm_row["customer_id"],
        norm_row["channel"],
        qty_key,
        _dec_key(norm_row["unit_price"], norm_row["raw"]["unit_price"]),
        _dec_key(norm_row["unit_cost"], norm_row["raw"]["unit_cost"]),
        _dec_key(norm_row["discount_rate"], norm_row["raw"]["discount_rate"]),
        norm_row["status"],
        age_key,
    )


def deduplicate_normalized_rows(
    norm_rows: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, list[dict[str, Any]]]]:
    """Deduplicate by normalized record_id BEFORE business rule validation.

    Returns:
        - unique_rows: rows kept for validation (including any empty-record_id rows, which fail validation)
        - exact_duplicates: redundant rows with identical business content
        - conflict_groups: dict[record_id -> all rows in that conflicting group] (triggers HITL halt)
    """
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    missing_id_rows: list[dict[str, Any]] = []

    for row in norm_rows:
        rid = row["record_id"]
        if not rid:
            missing_id_rows.append(row)
        else:
            grouped[rid].append(row)

    unique_rows: list[dict[str, Any]] = []
    exact_duplicates: list[dict[str, Any]] = []
    conflict_groups: dict[str, list[dict[str, Any]]] = {}

    for rid, group in grouped.items():
        if len(group) == 1:
            unique_rows.append(group[0])
            continue

        sigs = {business_content_signature(r) for r in group}
        if len(sigs) == 1:
            kept = group[0]
            unique_rows.append(kept)
            for dup in group[1:]:
                dup_copy = dict(dup)
                dup_copy["kept_source_file"] = kept["source_file"]
                dup_copy["kept_source_row"] = kept["source_row"]
                dup_copy["reason"] = "EXACT_DUPLICATE_RECORD_ID"
                exact_duplicates.append(dup_copy)
        else:
            conflict_groups[rid] = group

    # Empty record_id rows go forward so they are quarantined with MISSING_RECORD_ID
    unique_rows.extend(missing_id_rows)

    return unique_rows, exact_duplicates, conflict_groups


def load_reference_tables(data_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Load units.csv, items.csv, parties.csv as read-only reference tables and verify PK uniqueness."""
    units_df = pd.read_csv(data_dir / "units.csv", encoding="utf-8-sig", dtype=str)
    items_df = pd.read_csv(data_dir / "items.csv", encoding="utf-8-sig", dtype=str)
    parties_df = pd.read_csv(data_dir / "parties.csv", encoding="utf-8-sig", dtype=str)

    units_df["store_id"] = units_df["store_id"].str.strip().str.upper()
    units_df["region"] = units_df["region"].str.strip().str.upper()
    units_df["unit_name"] = units_df["unit_name"].str.strip()

    items_df["sku_id"] = items_df["sku_id"].str.strip().str.upper()
    items_df["category"] = items_df["category"].str.strip().str.upper()
    items_df["item_name"] = items_df["item_name"].str.strip()

    parties_df["customer_id"] = parties_df["customer_id"].str.strip().str.upper()
    parties_df["segment"] = parties_df["segment"].str.strip().str.upper()

    pk_checks = {
        "units_store_id_unique": bool(units_df["store_id"].is_unique),
        "units_rows": int(len(units_df)),
        "items_sku_id_unique": bool(items_df["sku_id"].is_unique),
        "items_rows": int(len(items_df)),
        "parties_customer_id_unique": bool(parties_df["customer_id"].is_unique),
        "parties_rows": int(len(parties_df)),
    }
    if not (
        pk_checks["units_store_id_unique"]
        and pk_checks["items_sku_id_unique"]
        and pk_checks["parties_customer_id_unique"]
    ):
        raise ValueError(f"Khóa chính bảng danh mục không duy nhất: {pk_checks}")

    return units_df, items_df, parties_df, pk_checks


def validate_and_partition(
    unique_rows: list[dict[str, Any]],
    valid_stores: set[str],
    valid_skus: set[str],
    valid_customers: set[str],
    date_min: dt.date = dt.date(2025, 1, 1),
    date_max: dt.date = dt.date(2025, 12, 31),
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Validate all business rules & foreign keys. Each failing row appears ONCE in quarantine."""
    clean_rows: list[dict[str, Any]] = []
    quarantine_rows: list[dict[str, Any]] = []

    for row in unique_rows:
        reasons: list[str] = list(row["parse_errors"])

        # Key & FK checks
        if not row["record_id"]:
            reasons.append("MISSING_RECORD_ID")

        if not row["store_id"]:
            reasons.append("MISSING_STORE_ID")
        elif row["store_id"] not in valid_stores:
            reasons.append("INVALID_FK_STORE_ID")

        if not row["sku_id"]:
            reasons.append("MISSING_SKU_ID")
        elif row["sku_id"] not in valid_skus:
            reasons.append("INVALID_FK_SKU_ID")

        if not row["customer_id"]:
            reasons.append("MISSING_CUSTOMER_ID")
        elif row["customer_id"] not in valid_customers:
            reasons.append("INVALID_FK_CUSTOMER_ID")

        # Date range check
        if row["record_date"] is not None:
            if row["record_date"] < date_min or row["record_date"] > date_max:
                reasons.append("DATE_OUT_OF_RANGE")

        # Domain checks: channel & status
        if not row["channel"]:
            reasons.append("MISSING_CHANNEL")
        elif row["channel"] not in VALID_CHANNELS:
            reasons.append("INVALID_CHANNEL")

        if not row["status"]:
            reasons.append("MISSING_STATUS")
        elif row["status"] not in VALID_STATUSES:
            reasons.append("INVALID_STATUS")

        # Numeric domain checks
        if row["quantity"] is not None and row["quantity"] <= 0:
            reasons.append("QUANTITY_LE_ZERO")

        if row["unit_price"] is not None and row["unit_price"] < Decimal("0"):
            reasons.append("NEGATIVE_UNIT_PRICE")

        if row["unit_cost"] is not None and row["unit_cost"] < Decimal("0"):
            reasons.append("NEGATIVE_UNIT_COST")

        if row["discount_rate"] is not None and (
            row["discount_rate"] < Decimal("0") or row["discount_rate"] > Decimal("1")
        ):
            reasons.append("DISCOUNT_RATE_OUT_OF_RANGE")

        if row["collection_age_days"] is not None and row["collection_age_days"] < 0:
            reasons.append("NEGATIVE_COLLECTION_AGE_DAYS")

        if reasons:
            # Deduplicate reason tokens while preserving order
            dedup_reasons = list(dict.fromkeys(reasons))
            q_row = dict(row)
            q_row["reason"] = ";".join(dedup_reasons)
            quarantine_rows.append(q_row)
        else:
            clean_rows.append(row)

    return clean_rows, quarantine_rows


def compute_revenue_decimal(
    quantity: int, unit_price: Decimal, discount_rate: Decimal, status: str
) -> Decimal:
    """Compute transaction revenue r using Decimal ROUND_HALF_UP to nearest VND.
    Only COMPLETED records recognize revenue; CANCELLED/RETURNED = 0.
    """
    if status != "COMPLETED":
        return Decimal("0")
    raw_rev = Decimal(quantity) * unit_price * (Decimal("1") - discount_rate)
    return raw_rev.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def compute_cogs_decimal(quantity: int, unit_cost: Decimal, status: str) -> Decimal:
    """Compute transaction COGS c = quantity * unit_cost on COMPLETED; else 0."""
    if status != "COMPLETED":
        return Decimal("0")
    return Decimal(quantity) * unit_cost


def build_clean_dataframe(clean_rows: list[dict[str, Any]]) -> tuple[pd.DataFrame, Decimal]:
    """Convert validated clean rows into a DataFrame with exact Decimal financial calculations."""
    records: list[dict[str, Any]] = []
    total_revenue_dec = Decimal("0")

    for r in clean_rows:
        rev = compute_revenue_decimal(
            r["quantity"], r["unit_price"], r["discount_rate"], r["status"]
        )
        cogs = compute_cogs_decimal(r["quantity"], r["unit_cost"], r["status"])
        gp = rev - cogs
        total_revenue_dec += rev

        if r["status"] == "COMPLETED" and rev > Decimal("0"):
            gm: Optional[float] = float(gp / rev)
        else:
            gm = np.nan

        rec_date: dt.date = r["record_date"]
        quarter_num = (rec_date.month - 1) // 3 + 1

        records.append(
            {
                "source_file": r["source_file"],
                "source_row": int(r["source_row"]),
                "record_id": r["record_id"],
                "record_date": rec_date.isoformat(),
                "month": f"{rec_date.year:04d}-{rec_date.month:02d}",
                "quarter": f"Q{quarter_num}",
                "store_id": r["store_id"],
                "sku_id": r["sku_id"],
                "customer_id": r["customer_id"],
                "channel": r["channel"],
                "quantity": int(r["quantity"]),
                "unit_price": float(r["unit_price"]),
                "unit_cost": float(r["unit_cost"]),
                "discount_rate": float(r["discount_rate"]),
                "status": r["status"],
                "collection_age_days": int(r["collection_age_days"]),
                "revenue": int(rev),
                "cogs": int(cogs) if cogs == cogs.to_integral_value() else float(cogs),
                "gross_profit": int(gp) if gp == gp.to_integral_value() else float(gp),
                "gross_margin": gm,
            }
        )

    clean_df = pd.DataFrame(records)
    return clean_df, total_revenue_dec


def flag_valid_outliers(clean_df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Flag valid outliers (IQR method on quantity and COMPLETED revenue) WITHOUT deleting rows."""
    df = clean_df.copy()

    # Quantity outlier fence (Tukey 1.5*IQR upper fence on all clean rows)
    q1_qty = float(df["quantity"].quantile(0.25))
    q3_qty = float(df["quantity"].quantile(0.75))
    iqr_qty = q3_qty - q1_qty
    fence_qty = q3_qty + 1.5 * iqr_qty
    df["is_outlier_qty"] = df["quantity"] > fence_qty

    # Revenue outlier fence (Tukey 1.5*IQR upper fence computed on COMPLETED rows)
    comp_rev = df.loc[df["status"] == "COMPLETED", "revenue"]
    q1_rev = float(comp_rev.quantile(0.25)) if len(comp_rev) > 0 else 0.0
    q3_rev = float(comp_rev.quantile(0.75)) if len(comp_rev) > 0 else 0.0
    iqr_rev = q3_rev - q1_rev
    fence_rev = q3_rev + 1.5 * iqr_rev
    df["is_outlier_revenue"] = (df["status"] == "COMPLETED") & (df["revenue"] > fence_rev)

    df["outlier_flag"] = df["is_outlier_qty"] | df["is_outlier_revenue"]

    summary = {
        "method": "Tukey Upper Fence (Q3 + 1.5 * IQR) — flag only, 0 rows deleted",
        "quantity_q1": q1_qty,
        "quantity_q3": q3_qty,
        "quantity_iqr": iqr_qty,
        "quantity_upper_fence": fence_qty,
        "quantity_max": int(df["quantity"].max()) if len(df) else 0,
        "outlier_qty_count": int(df["is_outlier_qty"].sum()),
        "completed_revenue_q1": q1_rev,
        "completed_revenue_q3": q3_rev,
        "completed_revenue_iqr": iqr_rev,
        "completed_revenue_upper_fence": fence_rev,
        "completed_revenue_max": int(comp_rev.max()) if len(comp_rev) else 0,
        "outlier_revenue_count": int(df["is_outlier_revenue"].sum()),
        "outlier_any_count": int(df["outlier_flag"].sum()),
        "rows_deleted_as_outliers": 0,
    }
    return df, summary


def aggregate_and_join_events(
    clean_df: pd.DataFrame, events_path: Path
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Aggregate events.csv by normalized record_id BEFORE Left Join into clean_df (Anti-Fanout)."""
    events_df = pd.read_csv(events_path, encoding="utf-8-sig", dtype=str)
    total_events_raw = int(len(events_df))

    events_df["record_id"] = events_df["record_id"].str.strip().str.upper()
    events_df["event_type"] = events_df["event_type"].str.strip().str.upper()
    events_df["event_score_num"] = pd.to_numeric(events_df["event_score"], errors="coerce")

    clean_id_set = set(clean_df["record_id"])
    events_matching_clean = int(events_df["record_id"].isin(clean_id_set).sum())
    events_not_in_clean = total_events_raw - events_matching_clean

    # Aggregate strictly to record_id granularity
    ev_agg = (
        events_df.groupby("record_id", as_index=False)
        .agg(
            event_count=("event_id", "count"),
            event_score_mean=("event_score_num", "mean"),
            exchange_request_count=(
                "event_type",
                lambda s: int((s == "EXCHANGE_REQUEST").sum()),
            ),
        )
    )
    ev_agg["has_exchange_request"] = ev_agg["exchange_request_count"] > 0

    rows_before = int(len(clean_df))
    rev_before = int(clean_df["revenue"].sum())

    merged = clean_df.merge(
        ev_agg[["record_id", "event_count", "event_score_mean", "has_exchange_request"]],
        on="record_id",
        how="left",
        validate="one_to_one",
    )

    # Transactions without events: event_count = 0, event_score_mean = NaN (NEVER 0)
    merged["event_count"] = merged["event_count"].fillna(0).astype(int)
    merged["has_exchange_request"] = (
        merged["has_exchange_request"].fillna(False).astype(bool)
    )

    rows_after = int(len(merged))
    rev_after = int(merged["revenue"].sum())

    no_event_mask = merged["event_count"] == 0
    no_event_mean_all_nan = bool(merged.loc[no_event_mask, "event_score_mean"].isna().all())

    stats = {
        "events_raw_rows": total_events_raw,
        "events_unique_record_ids": int(len(ev_agg)),
        "events_matched_to_clean": events_matching_clean,
        "events_excluded_non_clean_records": events_not_in_clean,
        "clean_rows_with_events": int((merged["event_count"] > 0).sum()),
        "clean_rows_without_events": int(no_event_mask.sum()),
        "no_event_score_mean_is_nan": no_event_mean_all_nan,
        "rows_before_event_join": rows_before,
        "rows_after_event_join": rows_after,
        "revenue_before_event_join": rev_before,
        "revenue_after_event_join": rev_after,
        "antifanout_events_passed": (rows_before == rows_after) and (rev_before == rev_after),
    }
    return merged, stats


def join_dimensions(
    clean_df: pd.DataFrame,
    units_df: pd.DataFrame,
    items_df: pd.DataFrame,
    parties_df: pd.DataFrame,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Left Join reference dimensions (many-to-one) and verify zero fanout."""
    rows_before = int(len(clean_df))
    rev_before = int(clean_df["revenue"].sum())

    df = clean_df.merge(
        units_df[["store_id", "unit_name", "region"]],
        on="store_id",
        how="left",
        validate="many_to_one",
    )
    df = df.merge(
        items_df[["sku_id", "item_name", "category", "standard_price", "sla_days"]],
        on="sku_id",
        how="left",
        validate="many_to_one",
    )
    df = df.merge(
        parties_df[["customer_id", "segment"]],
        on="customer_id",
        how="left",
        validate="many_to_one",
    )

    rows_after = int(len(df))
    rev_after = int(df["revenue"].sum())

    null_dim_counts = {
        "null_unit_name": int(df["unit_name"].isna().sum()),
        "null_region": int(df["region"].isna().sum()),
        "null_item_name": int(df["item_name"].isna().sum()),
        "null_category": int(df["category"].isna().sum()),
        "null_segment": int(df["segment"].isna().sum()),
    }

    stats = {
        "rows_before_dim_join": rows_before,
        "rows_after_dim_join": rows_after,
        "revenue_before_dim_join": rev_before,
        "revenue_after_dim_join": rev_after,
        "null_dimension_fields": null_dim_counts,
        "antifanout_dims_passed": (
            (rows_before == rows_after)
            and (rev_before == rev_after)
            and all(v == 0 for v in null_dim_counts.values())
        ),
    }
    return df, stats


def atomic_write_csv(df: pd.DataFrame, target_path: Path) -> None:
    """Write CSV atomically via temp file in the same directory so prior outputs stay safe on error."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=target_path.parent, suffix=".tmp")
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        df.to_csv(tmp_path, index=False, encoding="utf-8-sig")
        os.replace(tmp_path, target_path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink()
        raise


def atomic_write_text(content: str, target_path: Path) -> None:
    """Write text/JSON atomically via temp file."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=target_path.parent, suffix=".tmp")
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        tmp_path.write_text(content, encoding="utf-8")
        os.replace(tmp_path, target_path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink()
        raise


def rows_to_audit_df(
    rows: list[dict[str, Any]], extra_cols: tuple[str, ...]
) -> pd.DataFrame:
    """Convert raw/normalized duplicate or quarantine row dicts into a tidy DataFrame."""
    base_cols = ["source_file", "source_row", *REQUIRED_COLUMNS, *extra_cols]
    out_records = []
    for r in rows:
        rec = {
            "source_file": r["source_file"],
            "source_row": r["source_row"],
        }
        for c in REQUIRED_COLUMNS:
            rec[c] = r["raw"].get(c, "")
        for ec in extra_cols:
            rec[ec] = r.get(ec, "")
        out_records.append(rec)
    return pd.DataFrame(out_records, columns=base_cols)


def render_quality_report_markdown(report: dict[str, Any]) -> str:
    """Render a concise, audit-ready Markdown comparison report (before vs after cleaning)."""
    rec = report["reconciliation"]
    mf = report["manifest_verification"]
    norm = report["normalization_summary"]
    ev = report["events_join_reconciliation"]
    dm = report["dimension_join_reconciliation"]
    ol = report["outlier_summary"]
    st = report["clean_status_distribution"]
    fin = report["financial_summary_clean"]

    lines = [
        "# Báo cáo Chất lượng & Đối soát Dữ liệu (Task 2 — `data_prep`)",
        "",
        f"- **Thời điểm chạy:** `{report['run_timestamp']}`",
        f"- **Thư mục nguồn (Read-Only):** `{report['data_dir']}`",
        f"- **Kiểm tra toàn vẹn `manifest.json`:** `{'PASS' if mf['all_passed'] else 'FAIL'}` ({mf['files_passed']}/{mf['files_checked']} tệp khớp 100% SHA-256, bytes, số dòng)",
        f"- **Trạng thái trùng mã mâu thuẫn nội dung (HITL):** `{rec['conflict_duplicate_groups_count']}` nhóm -> `{'PASS (Không có mâu thuẫn)' if rec['conflict_duplicate_groups_count'] == 0 else 'DỪNG HITL'}`",
        "",
        "## 1. Bảng Đối soát Số dòng Bắt buộc",
        "",
        "| Hạng mục | Số dòng | Tỷ lệ trên Raw | Ghi chú |",
        "|---|---:|---:|---|",
        f"| `source_A.csv` (Raw) | {rec['source_row_counts'].get('source_A.csv', 0):,} | {rec['source_row_counts'].get('source_A.csv', 0)/rec['raw_rows']*100:.2f}% | 12 cột chuẩn |",
        f"| `source_B.csv` (Raw) | {rec['source_row_counts'].get('source_B.csv', 0):,} | {rec['source_row_counts'].get('source_B.csv', 0)/rec['raw_rows']*100:.2f}% | Ánh xạ từ tiền tố `src_` |",
        f"| **Tổng đầu vào (`raw_rows`)** | **{rec['raw_rows']:,}** | **100.00%** | Khớp `manifest.json` |",
        f"| Bảng sạch (`clean.csv`) | {rec['clean_rows']:,} | {rec['clean_rows']/rec['raw_rows']*100:.2f}% | Giữ đủ `COMPLETED`, `CANCELLED`, `RETURNED` |",
        f"| Cách ly lỗi (`quarantine.csv`) | {rec['quarantine_rows']:,} | {rec['quarantine_rows']/rec['raw_rows']*100:.2f}% | Mỗi dòng lỗi đếm đúng 1 lần |",
        f"| Bản ghi dư trùng (`duplicates.csv`) | {rec['duplicate_rows']:,} | {rec['duplicate_rows']/rec['raw_rows']*100:.2f}% | Trùng `record_id`, nội dung đồng nhất |",
        f"| **Kiểm chứng tổng (`clean + quarantine + duplicates`)** | **{rec['clean_rows'] + rec['quarantine_rows'] + rec['duplicate_rows']:,}** | **100.00%** | **`{'PASS' if rec['reconciliation_pass'] else 'FAIL'}`** |",
        "",
        "## 2. So sánh Trước và Sau Làm sạch",
        "",
        "| Chỉ tiêu chất lượng | Trước làm sạch (Raw 48,480) | Sau làm sạch (`clean.csv`) | Xử lý áp dụng |",
        "|---|---:|---:|---|",
        f"| Tổng số dòng giao dịch | {rec['raw_rows']:,} | {rec['clean_rows']:,} | Loại {rec['duplicate_rows']:,} trùng + cách ly {rec['quarantine_rows']:,} lỗi |",
        f"| Số `record_id` duy nhất | {rec['raw_unique_record_ids']:,} | {rec['clean_unique_record_ids']:,} | 100% duy nhất sau khử trùng |",
        f"| Ngày định dạng `DD/MM/YYYY` | {norm['rows_converted_ddmmyyyy']:,} | 0 (100% `YYYY-MM-DD`) | Chuẩn hóa về ISO `YYYY-MM-DD` |",
        f"| Cột số chứa dấu phẩy hàng nghìn | {norm['rows_with_comma_numbers']:,} | 0 | Xóa dấu phẩy trước khi chuyển `Decimal` |",
        f"| Chuỗi `status`/`channel`/mã sai chữ hoa hoặc khoảng trắng | {norm['rows_normalized_case_or_ws']:,} | 0 | Chuẩn hóa `strip().upper()` |",
        f"| Lỗi nghiệp vụ / khóa ngoại / kiểu dữ liệu | {rec['quarantine_rows']:,} dòng | 0 | Đưa toàn bộ vào `output/quarantine.csv` |",
        f"| Ngoại lai hợp lệ (`quantity` hoặc `revenue`) | Đánh dấu sau sạch | {ol['outlier_any_count']:,} dòng (đánh dấu cờ) | **Giữ nguyên 100% (0 dòng bị xóa)** |",
        "",
        "## 3. Phân tích Lý do Cách ly (`output/quarantine.csv`)",
        "",
        f"- Tổng số dòng duy nhất bị cách ly: **{rec['quarantine_rows']:,}** (trong đó số dòng có từ 2 lỗi trở lên: **{report['quarantine_multi_reason_rows']:,}**).",
        "",
        "| Mã lý do lỗi (`reason`) | Số lần ghi nhận (không tính cộng dồn để ra tổng dòng) |",
        "|---|---:|",
    ]
    for reason, cnt in sorted(
        report["quarantine_reason_token_counts"].items(), key=lambda kv: (-kv[1], kv[0])
    ):
        lines.append(f"| `{reason}` | {cnt:,} |")

    lines.extend(
        [
            "",
            "### Phân bố tổ hợp lý do trên từng dòng cách ly (tổng bằng chính xác `quarantine_rows`)",
            "",
            "| Tổ hợp lý do (`reason`) | Số dòng duy nhất |",
            "|---|---:|",
        ]
    )
    for combo, cnt in sorted(
        report["quarantine_reason_combo_counts"].items(), key=lambda kv: (-kv[1], kv[0])
    ):
        lines.append(f"| `{combo}` | {cnt:,} |")

    lines.extend(
        [
            "",
            "## 4. Phân bố Trạng thái & Số liệu Tài chính (`ROUND_HALF_UP`)",
            "",
            "| Trạng thái (`status`) | Số giao dịch | Tỷ lệ | Doanh thu ghi nhận (VNĐ) | Giá vốn (VNĐ) | Lợi nhuận gộp (VNĐ) |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for status_key in ("COMPLETED", "CANCELLED", "RETURNED"):
        info = st.get(status_key, {"count": 0, "revenue": 0, "cogs": 0, "gross_profit": 0})
        pct = (info["count"] / rec["clean_rows"] * 100) if rec["clean_rows"] else 0.0
        lines.append(
            f"| `{status_key}` | {info['count']:,} | {pct:.2f}% | {info['revenue']:,} | {info['cogs']:,} | {info['gross_profit']:,} |"
        )
    lines.append(
        f"| **Tổng cộng (`clean.csv`)** | **{rec['clean_rows']:,}** | **100.00%** | **{fin['total_revenue']:,}** | **{fin['total_cogs']:,}** | **{fin['total_gross_profit']:,}** |"
    )

    lines.extend(
        [
            "",
            "## 5. Kiểm chứng Anti-Fanout (Nối `events.csv` & Danh mục `units`, `items`, `parties`)",
            "",
            "| Bước nối | Số dòng trước | Số dòng sau | Doanh thu trước (VNĐ) | Doanh thu sau (VNĐ) | Kết quả |",
            "|---|---:|---:|---:|---:|---|",
            f"| Left Join `events.csv` (đã gộp về `record_id`) | {ev['rows_before_event_join']:,} | {ev['rows_after_event_join']:,} | {ev['revenue_before_event_join']:,} | {ev['revenue_after_event_join']:,} | **`{'PASS' if ev['antifanout_events_passed'] else 'FAIL'}`** |",
            f"| Left Join `units`, `items`, `parties` | {dm['rows_before_dim_join']:,} | {dm['rows_after_dim_join']:,} | {dm['revenue_before_dim_join']:,} | {dm['revenue_after_dim_join']:,} | **`{'PASS' if dm['antifanout_dims_passed'] else 'FAIL'}`** |",
            "",
            f"- `events.csv` tổng: **{ev['events_raw_rows']:,}** sự kiện -> khớp với `clean.csv`: **{ev['events_matched_to_clean']:,}** sự kiện; bỏ qua do thuộc giao dịch bị cách ly: **{ev['events_excluded_non_clean_records']:,}** sự kiện (không kéo giao dịch lỗi quay lại bảng sạch).",
            f"- Giao dịch trong `clean.csv` có sự kiện: **{ev['clean_rows_with_events']:,}**; không có sự kiện: **{ev['clean_rows_without_events']:,}** (100% có `event_count=0` và `event_score_mean=NaN`: `{ev['no_event_score_mean_is_nan']}`).",
            "",
            "## 6. Đánh dấu Ngoại lai Hợp lệ (Không xóa)",
            "",
            f"- Phương pháp: `{ol['method']}`",
            f"- `quantity`: Q1={ol['quantity_q1']}, Q3={ol['quantity_q3']}, Upper Fence={ol['quantity_upper_fence']}, Max={ol['quantity_max']:,} -> **{ol['outlier_qty_count']:,}** dòng đánh dấu `is_outlier_qty=True`.",
            f"- `revenue` (`COMPLETED`): Q1={ol['completed_revenue_q1']:,.0f}, Q3={ol['completed_revenue_q3']:,.0f}, Upper Fence={ol['completed_revenue_upper_fence']:,.0f}, Max={ol['completed_revenue_max']:,} -> **{ol['outlier_revenue_count']:,}** dòng đánh dấu `is_outlier_revenue=True`.",
            f"- Tổng dòng đánh dấu `outlier_flag=True`: **{ol['outlier_any_count']:,}** (Số dòng bị xóa vì ngoại lai: **0**).",
        ]
    )
    return "\n".join(lines) + "\n"


def run_data_prep(
    data_dir: Path,
    output_dir: Path,
    manifest_name: str = "manifest.json",
    mapping_name: str = "schema_mapping.json",
    source_files: tuple[str, ...] = ("source_A.csv", "source_B.csv"),
    date_min: dt.date = dt.date(2025, 1, 1),
    date_max: dt.date = dt.date(2025, 12, 31),
    verify_manifest_flag: bool = True,
) -> dict[str, Any]:
    """Execute full data_prep pipeline and return structured reconciliation report."""
    manifest_path = data_dir / manifest_name
    mapping_path = data_dir / mapping_name

    # Step 1: Manifest SHA-256 & physical row verification
    if verify_manifest_flag:
        manifest_report = verify_manifest(data_dir, manifest_path)
        if not manifest_report["all_passed"]:
            raise RuntimeError(
                f"Kiểm tra manifest.json THẤT BẠI: {json.dumps(manifest_report, ensure_ascii=False)}"
            )
    else:
        manifest_report = {"all_passed": True, "files_checked": 0, "files_passed": 0, "details": []}

    # Step 2: Load schema mapping & source files (validates all 12 required columns)
    with mapping_path.open("r", encoding="utf-8-sig") as f:
        schema_mapping: dict[str, dict[str, str]] = json.load(f)

    raw_rows: list[dict[str, Any]] = []
    source_row_counts: dict[str, int] = {}
    for sfile in source_files:
        col_map = schema_mapping.get(sfile)
        loaded = load_and_map_csv(data_dir / sfile, col_mapping=col_map, source_label=sfile)
        source_row_counts[sfile] = len(loaded)
        raw_rows.extend(loaded)

    total_raw_rows = len(raw_rows)

    # Step 3: Normalize strings, dates, and numeric strings
    norm_rows = [normalize_transaction_row(r) for r in raw_rows]
    raw_unique_ids = len({r["record_id"] for r in norm_rows if r["record_id"]})

    normalization_summary = {
        "rows_converted_ddmmyyyy": sum(1 for r in norm_rows if r["_was_ddmmyyyy"]),
        "rows_with_comma_numbers": sum(1 for r in norm_rows if r["_had_comma_number"]),
        "rows_normalized_case_or_ws": sum(
            1
            for r in norm_rows
            if r["_was_status_case_or_ws"]
            or r["_was_channel_case_or_ws"]
            or r["_was_id_case_or_ws"]
        ),
    }

    # Step 4: Deduplicate by record_id BEFORE business rule validation
    unique_rows, exact_duplicates, conflict_groups = deduplicate_normalized_rows(norm_rows)

    if conflict_groups:
        # HITL Halt: isolate entire conflicting groups and stop without overwriting valid clean output
        conflict_rows = []
        for rid, grp in conflict_groups.items():
            for r in grp:
                c_row = dict(r)
                c_row["reason"] = "CONFLICT_DUPLICATE_RECORD_ID_DIFFERENT_CONTENT"
                conflict_rows.append(c_row)
        conflict_df = rows_to_audit_df(conflict_rows, extra_cols=("reason",))
        atomic_write_csv(conflict_df, output_dir / "conflict_duplicates_hitl.csv")
        raise ConflictDuplicateError(
            f"HITL DỪNG KHẨN CẤP: Phát hiện {len(conflict_groups)} mã record_id trùng nhau nhưng KHÁC nội dung nghiệp vụ! "
            f"Đã cách ly toàn bộ nhóm mã vào output/conflict_duplicates_hitl.csv.",
            conflict_groups=conflict_groups,
        )

    # Step 5: Load reference tables (read-only) & validate business rules + FKs
    units_df, items_df, parties_df, dim_pk_checks = load_reference_tables(data_dir)
    valid_stores = set(units_df["store_id"])
    valid_skus = set(items_df["sku_id"])
    valid_customers = set(parties_df["customer_id"])

    clean_rows, quarantine_rows = validate_and_partition(
        unique_rows=unique_rows,
        valid_stores=valid_stores,
        valid_skus=valid_skus,
        valid_customers=valid_customers,
        date_min=date_min,
        date_max=date_max,
    )

    # Step 6: Financial calculation (Decimal ROUND_HALF_UP) & outlier flagging (no deletion)
    clean_df, total_rev_dec = build_clean_dataframe(clean_rows)
    clean_df, outlier_summary = flag_valid_outliers(clean_df)

    # Step 7: Anti-Fanout joins (events aggregated to record_id, then dimensions)
    clean_df, events_stats = aggregate_and_join_events(clean_df, data_dir / "events.csv")
    clean_df, dim_stats = join_dimensions(clean_df, units_df, items_df, parties_df)

    # Reconciliation assertions
    n_clean = int(len(clean_df))
    n_quarantine = int(len(quarantine_rows))
    n_duplicates = int(len(exact_duplicates))
    reconciliation_pass = (total_raw_rows == n_clean + n_quarantine + n_duplicates)
    clean_ids_unique = bool(clean_df["record_id"].is_unique)
    final_rev_sum = int(clean_df["revenue"].sum())
    rev_exact_match = (Decimal(final_rev_sum) == total_rev_dec)

    if not reconciliation_pass:
        raise AssertionError(
            f"Lệch đối soát số dòng: {total_raw_rows} != {n_clean} + {n_quarantine} + {n_duplicates}"
        )
    if not clean_ids_unique:
        raise AssertionError("record_id trong clean.csv không duy nhất!")
    if not events_stats["antifanout_events_passed"] or not dim_stats["antifanout_dims_passed"]:
        raise AssertionError("Phát hiện fanout khi nối bảng events hoặc danh mục!")
    if not rev_exact_match:
        raise AssertionError(
            f"Doanh thu Decimal ({total_rev_dec}) khác tổng doanh thu bảng sạch ({final_rev_sum})!"
        )

    # Quarantine reason breakdown
    reason_token_counts: Counter[str] = Counter()
    reason_combo_counts: Counter[str] = Counter()
    multi_reason_rows = 0
    for qr in quarantine_rows:
        combo = qr["reason"]
        reason_combo_counts[combo] += 1
        tokens = combo.split(";")
        if len(tokens) > 1:
            multi_reason_rows += 1
        for tok in tokens:
            reason_token_counts[tok] += 1

    # Status breakdown on clean.csv
    status_dist: dict[str, dict[str, Any]] = {}
    for st_val in ("COMPLETED", "CANCELLED", "RETURNED"):
        sub = clean_df[clean_df["status"] == st_val]
        status_dist[st_val] = {
            "count": int(len(sub)),
            "revenue": int(sub["revenue"].sum()),
            "cogs": int(sub["cogs"].sum()),
            "gross_profit": int(sub["gross_profit"].sum()),
        }

    total_cogs = int(clean_df["cogs"].sum())
    total_gp = int(clean_df["gross_profit"].sum())

    # Step 8: Atomic writes to output/
    duplicates_df = rows_to_audit_df(
        exact_duplicates, extra_cols=("kept_source_file", "kept_source_row", "reason")
    )
    quarantine_df = rows_to_audit_df(quarantine_rows, extra_cols=("reason",))

    atomic_write_csv(clean_df, output_dir / "clean.csv")
    atomic_write_csv(duplicates_df, output_dir / "duplicates.csv")
    atomic_write_csv(quarantine_df, output_dir / "quarantine.csv")

    report: dict[str, Any] = {
        "run_timestamp": dt.datetime.now().isoformat(timespec="seconds"),
        "data_dir": str(data_dir),
        "output_dir": str(output_dir),
        "manifest_verification": manifest_report,
        "dimension_pk_checks": dim_pk_checks,
        "reconciliation": {
            "source_row_counts": source_row_counts,
            "raw_rows": total_raw_rows,
            "raw_unique_record_ids": raw_unique_ids,
            "clean_rows": n_clean,
            "clean_unique_record_ids": int(clean_df["record_id"].nunique()),
            "quarantine_rows": n_quarantine,
            "duplicate_rows": n_duplicates,
            "conflict_duplicate_groups_count": 0,
            "reconciliation_formula": f"{total_raw_rows} == {n_clean} + {n_quarantine} + {n_duplicates}",
            "reconciliation_pass": reconciliation_pass,
            "clean_record_id_unique": clean_ids_unique,
        },
        "normalization_summary": normalization_summary,
        "quarantine_multi_reason_rows": multi_reason_rows,
        "quarantine_reason_token_counts": dict(reason_token_counts),
        "quarantine_reason_combo_counts": dict(reason_combo_counts),
        "clean_status_distribution": status_dist,
        "financial_summary_clean": {
            "rounding_rule": "Decimal ROUND_HALF_UP to nearest VND (0.5 -> up)",
            "total_revenue": final_rev_sum,
            "total_cogs": total_cogs,
            "total_gross_profit": total_gp,
            "overall_gross_margin_ratio": (
                round(total_gp / final_rev_sum, 6) if final_rev_sum > 0 else None
            ),
        },
        "events_join_reconciliation": events_stats,
        "dimension_join_reconciliation": dim_stats,
        "outlier_summary": outlier_summary,
        "outputs": {
            "clean_csv": str((output_dir / "clean.csv").resolve()),
            "duplicates_csv": str((output_dir / "duplicates.csv").resolve()),
            "quarantine_csv": str((output_dir / "quarantine.csv").resolve()),
            "quality_report_json": str((output_dir / "quality_report.json").resolve()),
            "quality_report_md": str((output_dir / "quality_report.md").resolve()),
        },
    }

    report_json_str = json.dumps(report, ensure_ascii=False, indent=2)
    report_md_str = render_quality_report_markdown(report)

    atomic_write_text(report_json_str, output_dir / "quality_report.json")
    atomic_write_text(report_md_str, output_dir / "quality_report.md")

    return report


def print_console_summary(report: dict[str, Any]) -> None:
    """Print clear reconciliation tables to stdout."""
    rec = report["reconciliation"]
    ev = report["events_join_reconciliation"]
    dm = report["dimension_join_reconciliation"]
    fin = report["financial_summary_clean"]
    ol = report["outlier_summary"]

    print("=" * 78)
    print("BẢNG ĐỐI SOÁT TIỀN XỬ LÝ DỮ LIỆU (TASK 2 - data_prep)")
    print("=" * 78)
    print(f"Manifest SHA-256 & Row Check : {'PASS' if report['manifest_verification']['all_passed'] else 'FAIL'} "
          f"({report['manifest_verification']['files_passed']}/{report['manifest_verification']['files_checked']} files)")
    print(f"Conflict Duplicate Groups    : {rec['conflict_duplicate_groups_count']} (HITL Clear)")
    print("-" * 78)
    print(f"Raw Rows (source_A + source_B): {rec['raw_rows']:>10,}")
    print(f"  - Clean Rows                : {rec['clean_rows']:>10,}")
    print(f"  - Quarantine Rows           : {rec['quarantine_rows']:>10,}")
    print(f"  - Duplicate Rows            : {rec['duplicate_rows']:>10,}")
    print(f"Reconciliation Check          : {rec['reconciliation_formula']} -> {'PASS' if rec['reconciliation_pass'] else 'FAIL'}")
    print("-" * 78)
    print("ANTI-FANOUT CHECK (Số dòng & Tổng doanh thu ROUND_HALF_UP):")
    print(f"  Before Events Join : rows={ev['rows_before_event_join']:,} | revenue={ev['revenue_before_event_join']:,} VND")
    print(f"  After  Events Join : rows={ev['rows_after_event_join']:,} | revenue={ev['revenue_after_event_join']:,} VND | PASS={ev['antifanout_events_passed']}")
    print(f"  After  Dims   Join : rows={dm['rows_after_dim_join']:,} | revenue={dm['revenue_after_dim_join']:,} VND | PASS={dm['antifanout_dims_passed']}")
    print("-" * 78)
    print(f"Total Revenue (COMPLETED)     : {fin['total_revenue']:>18,} VND")
    print(f"Total COGS (COMPLETED)        : {fin['total_cogs']:>18,} VND")
    print(f"Total Gross Profit            : {fin['total_gross_profit']:>18,} VND")
    print(f"Overall Gross Margin          : {fin['overall_gross_margin_ratio']*100:>17.4f} %")
    print(f"Valid Outliers Flagged (Kept) : {ol['outlier_any_count']:>10,} rows (0 deleted)")
    print("=" * 78)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Task 2: Data Prep & Reconciliation Pipeline for DA301 Exam 06"
    )
    parser.add_argument(
        "--data-dir",
        default=None,
        help="Thư mục dữ liệu gốc (mặc định tự tìm Du_lieu/De_06 hoặc thư mục gốc hiện tại)",
    )
    parser.add_argument(
        "--output-dir",
        default="output",
        help="Thư mục lưu kết quả đầu ra (mặc định: output)",
    )
    args = parser.parse_args()

    try:
        data_dir = resolve_data_dir(args.data_dir)
        output_dir = Path(args.output_dir).resolve()
        report = run_data_prep(data_dir=data_dir, output_dir=output_dir)
        print_console_summary(report)
        return 0
    except (SchemaValidationError, ConflictDuplicateError) as exc:
        print(f"[ERROR - HALTED] {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"[FATAL ERROR] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
