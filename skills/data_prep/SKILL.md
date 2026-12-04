---
name: data-prep
description: Tiền xử lý, chuẩn hóa, khử trùng, cách ly lỗi, tính trường tài chính cơ sở (Decimal ROUND_HALF_UP) và nối bảng Anti-Fanout cho dữ liệu giao dịch Chuỗi thời trang Sắc Việt (Đề 06 - DA301).
---

# Skill 1: `data_prep` — Tiền xử lý, Khử trùng & Kiểm soát chất lượng dữ liệu

## 1. Mục tiêu (Objective)
Xây dựng pipeline tiền xử lý có tính xác định (deterministic) và bảo toàn dấu vết (full lineage) cho dữ liệu giao dịch năm 2025 của Chuỗi thời trang Sắc Việt:
1. Xác thực tính toàn vẹn tệp đầu vào (mã băm SHA-256, dung lượng byte, số dòng vật lý) dựa trên `manifest.json`.
2. Đọc dữ liệu bằng thư viện CSV chuẩn (hỗ trợ UTF-8 BOM, dấu nháy kép cho số có dấu phẩy hàng nghìn), ánh xạ cột của `source_A.csv` và `source_B.csv` theo `schema_mapping.json`, tuyệt đối không sửa tệp gốc.
3. Gắn dấu vết nguồn (`source_file`, `source_row` bắt đầu từ `1` sau dòng tiêu đề) cho từng bản ghi.
4. Chuẩn hóa kiểu dữ liệu và chuỗi (`strip().upper()` cho mã và danh mục; chấp nhận đúng 2 định dạng ngày `YYYY-MM-DD` và `DD/MM/YYYY`; loại bỏ dấu phẩy phân cách hàng nghìn trước khi ép kiểu số).
5. **Khử trùng theo `record_id` TRƯỚC khi kiểm tra lỗi nghiệp vụ**:
   - Nếu trùng `record_id` và nội dung nghiệp vụ tương đương -> giữ 1 bản ghi đầu tiên, ghi các bản dư vào `output/duplicates.csv`.
   - Nếu trùng `record_id` nhưng **khác nội dung nghiệp vụ** -> **DỪNG (kích hoạt HITL #1)** và cách ly toàn bộ nhóm mã mâu thuẫn để người dùng kiểm tra, tuyệt đối không tự ý chọn bản ghi.
6. Kiểm tra đầy đủ quy tắc miền giá trị & khóa ngoại đối chiếu `units.csv`, `items.csv`, `parties.csv`; cách ly bản ghi vi phạm vào `output/quarantine.csv` kèm danh sách lý do (`reason`). Không tự điền khuyết giá/mã/ngày; không xóa ngoại lai hợp lệ chỉ vì lớn; không diễn giải `quantity <= 0` thành hàng trả.
7. Giữ lại cả 3 trạng thái hợp lệ `{COMPLETED, CANCELLED, RETURNED}` trong `output/clean.csv`, đồng thời tính các trường tài chính từng giao dịch bằng `decimal.Decimal` (`ROUND_HALF_UP`).
8. Tổng hợp `events.csv` về cấp `record_id` (`event_count`, `event_score_mean`, `has_exchange_request`) TRƯỚC khi Left Join vào `clean.csv` (Anti-Fanout), đảm bảo sự kiện thuộc giao dịch bị cách ly không kéo giao dịch đó quay lại bảng sạch.

---

## 2. Input Schema

### 2.1 Tệp cấu hình & kiểm chứng
| Tệp | Vai trò | Yêu cầu cấu trúc |
|---|---|---|
| `manifest.json` | Kiểm tra toàn vẹn tệp gốc | Mảng JSON gồm `file`, `rows`, `sha256`, `bytes` cho 9 tệp CSV |
| `schema_mapping.json` | Ánh xạ tên cột về chuẩn | Ánh xạ 12 cột cho `source_A.csv` và `source_B.csv` (`src_*` -> tên chuẩn) |

### 2.2 Bảng giao dịch lịch sử 2025 (Bắt buộc đủ 12 cột)
- `source_A.csv` (24,000 dòng) & `source_B.csv` (24,480 dòng) -> Tổng `raw_rows = 48,480` dòng.
- Lưu ý: KHÔNG gộp `replay_batch.csv` vào lịch sử 2025 ở bước này.

| Cột chuẩn | Kiểu đích | Quy tắc chuẩn hóa & miền hợp lệ |
|---|---|---|
| `record_id` | `string` | `strip().upper()`, không rỗng, duy nhất sau khử trùng |
| `record_date` | `date` (`YYYY-MM-DD`) | Chỉ chấp nhận `YYYY-MM-DD` hoặc `DD/MM/YYYY`, ngày lịch hợp lệ, thuộc `2025-01-01`..`2025-12-31` (lịch sử) |
| `store_id` | `string` | `strip().upper()`, phải tồn tại trong `units.csv.store_id` |
| `sku_id` | `string` | `strip().upper()`, phải tồn tại trong `items.csv.sku_id` |
| `customer_id` | `string` | `strip().upper()`, phải tồn tại trong `parties.csv.customer_id` |
| `channel` | `string` | `strip().upper()`, thuộc `{STORE, WEB, LIVE}` |
| `quantity` | `int` | Số nguyên nghiêm ngặt `> 0` (không đặt trần để xóa ngoại lai) |
| `unit_price` | `Decimal` | Bỏ dấu phẩy hàng nghìn, số `>= 0` (VNĐ) |
| `unit_cost` | `Decimal` | Bỏ dấu phẩy hàng nghìn, số `>= 0` (VNĐ) |
| `discount_rate` | `Decimal` | Số trong đoạn `[0, 1]` (bao gồm hai biên) |
| `status` | `string` | `strip().upper()`, thuộc `{COMPLETED, CANCELLED, RETURNED}` |
| `collection_age_days` | `int` | Số nguyên không âm (`>= 0`) |

### 2.3 Bảng danh mục chuẩn & sự kiện (Chỉ đọc, không tự sửa)
| Tệp | Số dòng | Khóa chính | Các cột |
|---|---:|---|---|
| `units.csv` | 30 | `store_id` | `store_id`, `unit_name`, `region` (`BAC`, `TRUNG`, `NAM`) |
| `items.csv` | 120 | `sku_id` | `sku_id`, `item_name`, `category` (`TOP`, `BOTTOM`, `DRESS`, `ACCESSORY`), `standard_price`, `sla_days` |
| `parties.csv` | 6,000 | `customer_id` | `customer_id`, `segment` (`NEW`, `REGULAR`, `PRIORITY`) |
| `events.csv` | 71,977 | `event_id` (nhiều dòng / `record_id`) | `event_id`, `record_id`, `event_type` (`EXCHANGE_REQUEST`), `event_date`, `event_score` (1–5) |

---

## 3. Output Schema

Tất cả đầu ra được ghi vào thư mục `output/` (không ghi đè tệp gốc):

1. **`output/clean.csv`** (Bảng giao dịch sạch đã làm giàu — giữ cả `COMPLETED`, `CANCELLED`, `RETURNED`):
   - Dấu vết: `source_file`, `source_row`
   - 12 cột chuẩn: `record_id`, `record_date`, `store_id`, `sku_id`, `customer_id`, `channel`, `quantity`, `unit_price`, `unit_cost`, `discount_rate`, `status`, `collection_age_days`
   - Cột thời gian dẫn xuất: `month` (`YYYY-MM`), `quarter` (`Q1`..`Q4`)
   - Cột tài chính (`Decimal` + `ROUND_HALF_UP`, chỉ tính cho `COMPLETED`, ngược lại `0`):
     - `revenue` (`r = ROUND_HALF_UP(quantity * unit_price * (1 - discount_rate))` đến VNĐ nguyên gần nhất)
     - `cogs` (`c = quantity * unit_cost`)
     - `gross_profit` (`g = r - c`)
     - `gross_margin` (`g / r` khi `r > 0`, ngược lại để trống/`NA`)
   - Cột sự kiện tổng hợp theo `record_id` (Anti-Fanout):
     - `event_count` (`int`, `0` nếu không có sự kiện)
     - `event_score_mean` (`float`, để trống/`NA` nếu `event_count == 0`, tuyệt đối không gán `0`)
     - `has_exchange_request` (`bool`: `True` nếu có ít nhất 1 sự kiện `EXCHANGE_REQUEST`)
   - Thuộc tính danh mục (Left Join nhiều–một): `unit_name`, `region`, `item_name`, `category`, `segment`
   - Cờ đánh dấu ngoại lai (chỉ đánh dấu, KHÔNG xóa): `is_outlier_qty`, `is_outlier_revenue`

2. **`output/duplicates.csv`**:
   - Chứa các bản ghi dư trùng `record_id` (đồng nhất nội dung): `source_file`, `source_row`, 12 cột thô đã ánh xạ, `kept_source_file`, `kept_source_row`, `duplicate_type` (`EXACT_CONTENT`).

3. **`output/quarantine.csv`**:
   - Chứa các bản ghi vi phạm (mỗi dòng lỗi xuất hiện đúng 1 lần): `source_file`, `source_row`, 12 cột thô đã ánh xạ, `reason` (các mã lỗi cách nhau bởi `;`, ví dụ: `INVALID_DATE;INVALID_FK_SKU`), `is_conflict_duplicate` (`bool`).

4. **`output/reconciliation_prep.json`**:
   - Bảng đối soát tổng hợp cho chốt kiểm tra HITL #1:
     - `manifest_check`: trạng thái khớp SHA-256 & số dòng của 9 tệp.
     - `raw_rows`, `clean_rows`, `quarantine_rows`, `duplicate_rows`, `reconciliation_pass` (`bool`).
     - `conflict_duplicate_groups_count`, `conflict_duplicate_ids`.
     - `quarantine_reason_counts` (thống kê số lần xuất hiện từng loại lỗi & số dòng duy nhất bị cách ly).
     - `status_counts` trong `clean.csv` (`COMPLETED`, `CANCELLED`, `RETURNED`).
     - `antifanout_check`: số dòng trước và sau khi nối danh mục và `events.csv`, số sự kiện bị bỏ qua do thuộc giao dịch cách ly.
     - `outlier_flags_summary`: số lượng giao dịch hợp lệ được đánh dấu ngoại lai (vẫn giữ lại trong `clean.csv`).

---

## 4. Lệnh / Hàm gọi (Commands & Functions)

### Lệnh thực thi CLI
```powershell
python src/data_prep.py --data-dir . --output-dir output --manifest manifest.json --mapping schema_mapping.json
```

### Giao diện hàm Python (`src/data_prep.py`)
| Hàm | Mô tả chức năng |
|---|---|
| `verify_manifest(data_dir, manifest_path) -> dict` | Kiểm tra SHA-256, byte size, số dòng vật lý của tất cả tệp trong `manifest.json`. |
| `load_and_map_sources(data_dir, mapping_path, source_files) -> list[dict]` | Đọc CSV (UTF-8-SIG), kiểm tra đủ 12 cột bắt buộc (thiếu -> raise `SchemaValidationError` và dừng ngay không ghi đè output cũ), ánh xạ tên cột và gắn `source_file`, `source_row`. |
| `normalize_record(raw_row) -> dict` | Chuẩn hóa chuỗi (`strip().upper()`), parse ngày 2 định dạng chuẩn, bỏ dấu phẩy hàng nghìn và kiểm tra kiểu số. |
| `deduplicate_by_record_id(records) -> tuple[list, list, list]` | Khử trùng theo `record_id` đã chuẩn hóa. Tách thành `(unique_records, exact_duplicates, conflict_records)`. |
| `validate_and_quarantine(records, ref_keys, date_bounds) -> tuple[list, list]` | Kiểm tra khóa, khóa ngoại (`units`, `items`, `parties`), miền giá trị (`quantity > 0`, giá/vốn `>= 0`, `0 <= discount_rate <= 1`, `channel`, `status`, `collection_age_days >= 0`). |
| `compute_financials_decimal(clean_df) -> DataFrame` | Tính `revenue` (`Decimal` + `ROUND_HALF_UP`), `cogs`, `gross_profit`, `gross_margin` theo đúng quy ước `COMPLETED` vs `CANCELLED`/`RETURNED`. |
| `aggregate_and_join_events(clean_df, events_path) -> tuple[DataFrame, dict]` | Tổng hợp `events.csv` về `record_id` (`event_count`, `event_score_mean`, `has_exchange_request`), Left Join vào `clean_df`, kiểm tra không đổi số dòng. |
| `join_dimensions_and_flag_outliers(clean_df, units_df, items_df, parties_df) -> DataFrame` | Kiểm tra duy nhất khóa danh mục, Left Join nhiều–một, gắn cờ ngoại lai (IQR) mà không xóa dòng. |
| `export_prep_outputs(output_dir, ...)` | Ghi nguyên tử (atomic write) ra `output/clean.csv`, `duplicates.csv`, `quarantine.csv`, `reconciliation_prep.json`. |

---

## 5. Điều kiện kiểm tra đầu ra & Chốt HITL #1 (Output Validation)

Mọi điều kiện sau phải đạt **100% PASS** trước khi chuyển sang `eda_hypothesis`:
1. **Toàn vẹn tệp nguồn**: SHA-256 và số dòng của `source_A.csv` (24,000), `source_B.csv` (24,480) và các bảng danh mục khớp hoàn toàn `manifest.json`.
2. **Đủ 12 cột bắt buộc**: Nếu thiếu bất kỳ cột nào -> báo lỗi, thoát mã khác 0, giữ nguyên kết quả hợp lệ cũ.
3. **Đẳng thức đối soát bắt buộc**:
   $$\text{raw\_rows}\ (48{,}480) = \text{clean\_rows} + \text{quarantine\_rows} + \text{duplicate\_rows}$$
   Mỗi dòng vật lý chỉ thuộc đúng 1 tập (không giao nhau, không đếm lặp dòng đa lỗi).
4. **Tính duy nhất khóa**: `clean.csv` có `record_id` duy nhất 100%, không còn bản ghi null khóa hoặc sai khóa ngoại.
5. **Trùng mã mâu thuẫn nội dung (`HITL #1`)**: `conflict_duplicate_groups_count == 0`. Nếu `> 0` -> **BẮT BUỘC DỪNG** chờ người dùng kiểm tra và ra quyết định.
6. **Bảo toàn trạng thái & ngoại lai**: `clean.csv` có đủ 3 trạng thái `COMPLETED`, `CANCELLED`, `RETURNED`; các ngoại lai hợp lệ chỉ được đánh dấu cờ, không bị xóa.
7. **Anti-Fanout**: `len(clean_after_join) == len(clean_before_join)`; giao dịch không có sự kiện có `event_count == 0` và `event_score_mean` là rỗng (`NaN`); không có sự kiện của dòng bị cách ly lọt vào `clean.csv`.
8. **Chốt HITL #1**: Dừng báo cáo bảng đối soát số liệu (`reconciliation_prep.json`) để người dùng phê duyệt trước khi chạy Skill 2.
