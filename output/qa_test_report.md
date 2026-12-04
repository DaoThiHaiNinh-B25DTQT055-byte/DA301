# Báo cáo Kiểm thử Chất lượng & Replay Idempotency (Task 5 — `qa_replay`)

- **Thời điểm chạy:** `2026-12-04T14:58:36`
- **Tổng số Test Case:** `8` | **PASS:** `8` | **FAIL:** `0`
- **Trạng thái tổng thể (HITL #3 Release Gate):** **`PASS`**
- **Tổng thời gian thực thi toàn bộ suite:** `7.3494 giây`

## 1. Bảng Tổng hợp Kết quả 8 Test Case Bắt buộc

| Mã Test Case | Trạng thái | Thời gian (s) | Đầu vào | Kết quả kỳ vọng | Kết quả thực tế |
|---|---|---:|---|---|---|
| `TC01_STANDARDIZATION` | **`PASS`** | 0.2073 | Mẫu chuẩn hóa ('29/01/2025', '516,800', ' completed ', '  web '), biên 10.5/11.5/0.5 & toàn bộ output/clean.csv (45.120 dòng) | Ngày ISO YYYY-MM-DD, xóa dấu phẩy số, strip().upper(), ROUND_HALF_UP(10.5)=11 (khác Python round=10), CANCELLED/RETURNED=0, 0 lỗi định dạng trong clean.csv | norm_date=2025-01-29, price=516800, r(10.5)=11, r(11.5)=12, r(0.5)=1, r(CANCELLED)=0, clean_csv_format_errors=0 |
| `TC02_DUPLICATES` | **`PASS`** | 0.2292 | output/duplicates.csv (480 dòng thực tế) + Bộ test giả lập trùng mã D06-CONFLICT-01 khác đơn giá (500.000 vs 650.000) | Tách đúng 480 bản lặp có đủ dấu vết source_file/source_row/reason; clean.csv duy nhất 100%; trùng mã khác nội dung phải dừng HITL & cách ly cả nhóm (2 dòng) | duplicates=480 dòng (đủ dấu vết=True), clean_unique=True, conflict_halted=True, isolated_group=2 |
| `TC03_QUARANTINE` | **`PASS`** | 0.1900 | output/quarantine.csv (2.880 dòng thực tế) + 4 ca test lỗi (sai FK, số âm/qty<=0, discount=1.25, khuyết unit_price) | 48.480 = 45.120 + 2.880 + 480; không đếm trùng dòng đa lỗi; 4/4 ca lỗi bị cách ly (0 dòng tự điền khuyết) | quarantine_actual=2880 (48480_ok=True), synthetic_quarantined=4/4, multi_error_T-Q2='QUANTITY_LE_ZERO;NEGATIVE_UNIT_PRICE;NEGATIVE_UNIT_COST;NEGATIVE_COLLECTION_AGE_DAYS' |
| `TC04_VALID_OUTLIERS` | **`PASS`** | 0.1057 | output/clean.csv & output/quarantine.csv (kiểm tra 3 ngoại lai lớn nhất: D06-004689, D06-026571, D06-021882) | Ngoại lai hợp lệ được gắn cờ outlier_flag=True và giữ nguyên 100% trong clean.csv (0 dòng bị xóa/cách ly vì lớn) | outlier_flag=True: 242 dòng (qty=87, rev=234), max_qty=210, max_rev=154,424,970 VNĐ, 3/3 top outlier giữ nguyên trong clean.csv |
| `TC05_SAFE_JOINS` | **`PASS`** | 0.2265 | events.csv (71.977 dòng), targets.csv (360 dòng), output/clean.csv (45.120 dòng), output/kpi_monthly_store.csv (360 dòng) | 0 dòng nhân bản; doanh thu trước/sau nối = 77.115.552.503 VNĐ; tổng target = 79.986.560.316 VNĐ; sự kiện của dòng lỗi không kéo dòng lỗi vào clean.csv; không sự kiện -> event_score_mean=NaN | clean_rows=45120, ms_rows=360, rev=77,115,552,503, target=79,986,560,316, q_pulled_back=0/2192, no_ev_nan=True |
| `TC06_INDEPENDENT_KPI` | **`PASS`** | 0.8117 | Tính độc lập từ đầu bằng Python thuần (chỉ dùng csv + decimal, KHÔNG dùng pandas) trên source_A.csv + source_B.csv + danh mục | Sai số = 0 tuyệt đối so với pipeline pandas cho 3 KPI: Tổng doanh thu, Tổng lợi nhuận gộp và AOV COMPLETED | Pure Python: Rev=77,115,552,503, GP=36,679,788,679, AOV=1,938,550.84 ; Pipeline: Rev=77,115,552,503, GP=36,679,788,679, AOV=1,938,550.84 ; Diff: Rev=0, GP=0, AOV=0.0 |
| `TC07_IDEMPOTENT_REPLAY` | **`PASS`** | 3.7808 | Bản sao cô lập của output/clean.csv (45.120 dòng) + nạp replay_batch.csv (1.050 dòng = 1.000 mới T01/2026 + 50 đã có) 2 lần liên tiếp | Run 1 nạp phần mới hợp lệ & bỏ 50 mã cũ; Run 2 thêm 0 dòng mới, giữ nguyên 100% tập khóa hợp lệ (SHA-256) và tổng doanh thu; T01/2026 trả target_achievement=NA; lịch sử 2025 bất biến | Run 1 (3.5335s): +1000 sạch, 50 trùng cũ, 0 lỗi -> Tổng khóa=46,120, Tổng DT=78,807,994,740 VNĐ (T01/2026=1,692,442,237 VNĐ, target=NA) ; Run 2 (0.2473s): +0 sạch -> Tổng khóa=46,120, Tổng DT=78,807,994,740 VNĐ (Chênh lệch Run2-Run1 = 0 VNĐ, SHA-256 khóa khớp=True, Lịch sử 2025 bất biến=True) |
| `TC08_MISSING_COLUMN` | **`PASS`** | 0.0627 | source_A.csv bản thử nghiệm bị xóa cột bắt buộc `unit_price` (còn 11/12 cột) + output/clean.csv hợp lệ có sẵn trước đó | Báo lỗi SchemaValidationError chỉ rõ cột `unit_price`, dừng xuất kết quả phân tích mới và giữ nguyên SHA-256 kết quả hợp lệ trước đó | error_raised=True ('Tệp 'source_A.csv' thiếu cột bắt buộc: ['unit_price']. Dừng xử lý và giữ nguyên kết quả hợp lệ trước đó.'), prior_output_sha256_unchanged=True, no_new_output=True |

## 2. Đối chiếu Chi tiết Replay Idempotency (`TC07_IDEMPOTENT_REPLAY` — Chạy 2 lần trên bản sao cô lập)

| Chỉ tiêu kiểm chứng | Lần nạp 1 (Run 1) | Lần nạp 2 (Run 2) | Chênh lệch (Run 2 - Run 1) | Trạng thái |
|---|---:|---:|---:|---|
| Số dòng đầu vào `replay_batch.csv` | 1,050 | 1,050 | 0 | PASS |
| Số dòng phát hiện trùng mã đã có | 50 | 1,050 | +1,000 | PASS |
| Số dòng sạch mới được thêm vào trạng thái | 1,000 | 0 | — (Lần 2 = 0) | PASS |
| Số dòng lỗi bị cách ly trong lô replay | 0 | 0 | 0 | PASS |
| **Tổng số khóa `record_id` hợp lệ (sau nạp)** | **46,120** | **46,120** | **0** | **`PASS`** |
| **SHA-256 tập khóa hợp lệ** | `c8ae46f4ab3fd8d7...` | `c8ae46f4ab3fd8d7...` | **Khớp 100%** | **`PASS`** |
| **Tổng doanh thu trạng thái (VNĐ)** | **78,807,994,740** | **78,807,994,740** | **0 VNĐ** | **`PASS`** |
| Doanh thu riêng tháng `2026-01` (VNĐ) | 1,692,442,237 | 1,692,442,237 | 0 VNĐ | PASS |
| Chỉ tiêu & Tỷ lệ hoàn thành tháng `2026-01` | `NA` (`all_na=True`) | `NA` (`all_na=True`) | Không tự điền `0` | **`PASS`** |
| Thời gian chạy mỗi lần | `3.5335 s` | `0.2473 s` | — | Ghi nhận đầy đủ |

- **Bảo toàn lịch sử 2025:** Toàn bộ SHA-256 của `output/clean.csv`, `output/kpi_summary.csv`, `output/kpi_monthly_store.csv` và `output/kpi_diagnostic_report.json` hoàn toàn bất biến trước và sau khi chạy Replay.
