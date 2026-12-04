# Báo cáo Chất lượng & Đối soát Dữ liệu (Task 2 — `data_prep`)

- **Thời điểm chạy:** `2026-12-04T14:43:43`
- **Thư mục nguồn (Read-Only):** `C:\Users\Admin\Downloads\DA301_GK`
- **Kiểm tra toàn vẹn `manifest.json`:** `PASS` (9/9 tệp khớp 100% SHA-256, bytes, số dòng)
- **Trạng thái trùng mã mâu thuẫn nội dung (HITL):** `0` nhóm -> `PASS (Không có mâu thuẫn)`

## 1. Bảng Đối soát Số dòng Bắt buộc

| Hạng mục | Số dòng | Tỷ lệ trên Raw | Ghi chú |
|---|---:|---:|---|
| `source_A.csv` (Raw) | 24,000 | 49.50% | 12 cột chuẩn |
| `source_B.csv` (Raw) | 24,480 | 50.50% | Ánh xạ từ tiền tố `src_` |
| **Tổng đầu vào (`raw_rows`)** | **48,480** | **100.00%** | Khớp `manifest.json` |
| Bảng sạch (`clean.csv`) | 45,120 | 93.07% | Giữ đủ `COMPLETED`, `CANCELLED`, `RETURNED` |
| Cách ly lỗi (`quarantine.csv`) | 2,880 | 5.94% | Mỗi dòng lỗi đếm đúng 1 lần |
| Bản ghi dư trùng (`duplicates.csv`) | 480 | 0.99% | Trùng `record_id`, nội dung đồng nhất |
| **Kiểm chứng tổng (`clean + quarantine + duplicates`)** | **48,480** | **100.00%** | **`PASS`** |

## 2. So sánh Trước và Sau Làm sạch

| Chỉ tiêu chất lượng | Trước làm sạch (Raw 48,480) | Sau làm sạch (`clean.csv`) | Xử lý áp dụng |
|---|---:|---:|---|
| Tổng số dòng giao dịch | 48,480 | 45,120 | Loại 480 trùng + cách ly 2,880 lỗi |
| Số `record_id` duy nhất | 48,000 | 45,120 | 100% duy nhất sau khử trùng |
| Ngày định dạng `DD/MM/YYYY` | 480 | 0 (100% `YYYY-MM-DD`) | Chuẩn hóa về ISO `YYYY-MM-DD` |
| Cột số chứa dấu phẩy hàng nghìn | 480 | 0 | Xóa dấu phẩy trước khi chuyển `Decimal` |
| Chuỗi `status`/`channel`/mã sai chữ hoa hoặc khoảng trắng | 960 | 0 | Chuẩn hóa `strip().upper()` |
| Lỗi nghiệp vụ / khóa ngoại / kiểu dữ liệu | 2,880 dòng | 0 | Đưa toàn bộ vào `output/quarantine.csv` |
| Ngoại lai hợp lệ (`quantity` hoặc `revenue`) | Đánh dấu sau sạch | 242 dòng (đánh dấu cờ) | **Giữ nguyên 100% (0 dòng bị xóa)** |

## 3. Phân tích Lý do Cách ly (`output/quarantine.csv`)

- Tổng số dòng duy nhất bị cách ly: **2,880** (trong đó số dòng có từ 2 lỗi trở lên: **0**).

| Mã lý do lỗi (`reason`) | Số lần ghi nhận (không tính cộng dồn để ra tổng dòng) |
|---|---:|
| `DISCOUNT_RATE_OUT_OF_RANGE` | 480 |
| `INVALID_FK_SKU_ID` | 480 |
| `INVALID_RECORD_DATE` | 480 |
| `MISSING_STORE_ID` | 480 |
| `NON_NUMERIC_UNIT_PRICE` | 480 |
| `QUANTITY_LE_ZERO` | 480 |

### Phân bố tổ hợp lý do trên từng dòng cách ly (tổng bằng chính xác `quarantine_rows`)

| Tổ hợp lý do (`reason`) | Số dòng duy nhất |
|---|---:|
| `DISCOUNT_RATE_OUT_OF_RANGE` | 480 |
| `INVALID_FK_SKU_ID` | 480 |
| `INVALID_RECORD_DATE` | 480 |
| `MISSING_STORE_ID` | 480 |
| `NON_NUMERIC_UNIT_PRICE` | 480 |
| `QUANTITY_LE_ZERO` | 480 |

## 4. Phân bố Trạng thái & Số liệu Tài chính (`ROUND_HALF_UP`)

| Trạng thái (`status`) | Số giao dịch | Tỷ lệ | Doanh thu ghi nhận (VNĐ) | Giá vốn (VNĐ) | Lợi nhuận gộp (VNĐ) |
|---|---:|---:|---:|---:|---:|
| `COMPLETED` | 39,780 | 88.16% | 77,115,552,503 | 40,435,763,824 | 36,679,788,679 |
| `CANCELLED` | 3,055 | 6.77% | 0 | 0 | 0 |
| `RETURNED` | 2,285 | 5.06% | 0 | 0 | 0 |
| **Tổng cộng (`clean.csv`)** | **45,120** | **100.00%** | **77,115,552,503** | **40,435,763,824** | **36,679,788,679** |

## 5. Kiểm chứng Anti-Fanout (Nối `events.csv` & Danh mục `units`, `items`, `parties`)

| Bước nối | Số dòng trước | Số dòng sau | Doanh thu trước (VNĐ) | Doanh thu sau (VNĐ) | Kết quả |
|---|---:|---:|---:|---:|---|
| Left Join `events.csv` (đã gộp về `record_id`) | 45,120 | 45,120 | 77,115,552,503 | 77,115,552,503 | **`PASS`** |
| Left Join `units`, `items`, `parties` | 45,120 | 45,120 | 77,115,552,503 | 77,115,552,503 | **`PASS`** |

- `events.csv` tổng: **71,977** sự kiện -> khớp với `clean.csv`: **67,593** sự kiện; bỏ qua do thuộc giao dịch bị cách ly: **4,384** sự kiện (không kéo giao dịch lỗi quay lại bảng sạch).
- Giao dịch trong `clean.csv` có sự kiện: **33,724**; không có sự kiện: **11,396** (100% có `event_count=0` và `event_score_mean=NaN`: `True`).

## 6. Đánh dấu Ngoại lai Hợp lệ (Không xóa)

- Phương pháp: `Tukey Upper Fence (Q3 + 1.5 * IQR) — flag only, 0 rows deleted`
- `quantity`: Q1=2.0, Q3=4.0, Upper Fence=7.0, Max=210 -> **87** dòng đánh dấu `is_outlier_qty=True`.
- `revenue` (`COMPLETED`): Q1=930,240, Q3=2,510,280, Upper Fence=4,880,340, Max=154,424,970 -> **234** dòng đánh dấu `is_outlier_revenue=True`.
- Tổng dòng đánh dấu `outlier_flag=True`: **242** (Số dòng bị xóa vì ngoại lai: **0**).
