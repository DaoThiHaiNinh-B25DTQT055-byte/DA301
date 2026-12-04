---
name: qa-replay
description: Kiểm thử tự động toàn bộ quy tắc nghiệp vụ, tính bất biến khi chạy lại (Idempotency) với replay_batch.csv trên bản sao cô lập, kiểm thử thiếu cột bắt buộc và bảo toàn lịch sử 2025 cho Đề 06 - DA301.
---

# Skill 4: `qa_replay` — Kiểm thử Chất lượng (QA), Replay Idempotency & Phòng thủ Lỗi

## 1. Mục tiêu (Objective)
Đảm bảo hệ thống Data Analytics Agent của Đề 06 hoạt động chính xác, tái lập được (reproducible), bất biến khi nạp lặp (idempotent) và phòng thủ an toàn trước dữ liệu lỗi trước khi xuất báo cáo cuối cùng và triển khai ứng dụng:
1. **Kiểm thử đơn vị công thức & quy tắc (Golden Math & Business Rules)**:
   - Xác minh làm tròn `Decimal` với `ROUND_HALF_UP` (ví dụ `10.5 -> 11`, `11.5 -> 12`, không dùng Banker's rounding của `round()` Python).
   - Xác minh `CANCELLED` và `RETURNED` đều ghi nhận `r = 0, c = 0, g = 0` và `gross_margin = NA` (không trừ doanh thu lần 2).
   - Xác minh đẳng thức đối soát `raw_rows (48,480) == clean_rows + quarantine_rows + duplicate_rows` và toàn bộ bất biến Anti-Fanout.
   - Xác minh cơ chế kích hoạt HITL khi gặp trùng `record_id` nhưng khác nội dung nghiệp vụ (dừng & cách ly cả nhóm mã).
2. **Kiểm thử nạp lặp trên bản sao cô lập (Replay Idempotency Test)**:
   - Dùng `replay_batch.csv` (1,050 dòng = 1,000 giao dịch mới tháng `01/2026` + 50 giao dịch đã có trong lịch sử 2025, cấu trúc cột giống `source_A.csv`).
   - Sao chép trạng thái `output/clean.csv` sang thư mục sandbox cô lập (`output/replay_sandbox/`), **tuyệt đối KHÔNG chỉnh sửa dữ liệu lịch sử 2025** và **KHÔNG cộng `replay_batch.csv` vào KPI năm 2025**.
   - **Lần nạp 1 (Run 1)**: Tái sử dụng đúng các hàm chuẩn hóa, khử trùng, kiểm định và tính tài chính từ `skills/data_prep` để nạp `replay_batch.csv` vào bản sao trạng thái -> ghi nhận tập `record_id` hợp lệ (kèm SHA-256 hash), số dòng sạch/trùng/cách ly, tổng doanh thu và tổng lợi nhuận gộp.
   - **Lần nạp 2 (Run 2)**: Nạp lại chính `replay_batch.csv` một lần nữa vào trạng thái sau Run 1 -> xác minh Run 2 tạo ra **chính xác cùng tập `record_id` hợp lệ và cùng tổng doanh thu / lợi nhuận gộp** như Run 1 (Idempotency = 100%).
   - **Xác minh xử lý tháng `01/2026` khuyết chỉ tiêu & sự kiện**: Kiểm tra tháng `2026-01` có `revenue_target = NA`, `target_achievement_rate = NA` (tuyệt đối không tự điền `0` hay gắn nhãn "không đạt"), và `event_count = 0`, `event_score_mean = NA`.
3. **Kiểm thử phòng thủ thiếu cột bắt buộc (Missing-Column Fail-Safe Test)**:
   - Tạo bản thử nghiệm thiếu 1 cột trong 12 cột bắt buộc -> chạy pipeline `data_prep` -> xác minh hệ thống báo lỗi rõ ràng, dừng xuất kết quả phân tích mới và **bảo toàn nguyên vẹn** các tệp đầu ra hợp lệ trước đó (kiểm tra bằng SHA-256 trước/sau).
4. **Kiểm thử bảo toàn lịch sử 2025 (Baseline Immutability)**:
   - Xác nhận SHA-256 của toàn bộ tệp gốc và các tệp đầu ra lịch sử 2025 (`output/clean.csv`, `output/kpi_overall.json`, `output/kpi_monthly_store.csv`) hoàn toàn bất biến trước và sau khi chạy QA/Replay.

---

## 2. Input Schema

| Tệp | Vai trò trong QA |
|---|---|
| `output/clean.csv`, `output/reconciliation_prep.json`, `output/kpi_overall.json`, `output/kpi_monthly_store.csv`, `output/kpi_reconciliation.json` | Trạng thái baseline lịch sử 2025 cần kiểm chứng và bảo toàn bất biến |
| `replay_batch.csv` | 1,050 dòng kiểm thử nạp lặp (cùng 12 cột chuẩn như `source_A.csv`, có 1,000 dòng tháng 01/2026 và 50 mã đã có) |
| `units.csv`, `items.csv`, `parties.csv`, `events.csv`, `targets.csv`, `manifest.json`, `schema_mapping.json` | Bảng danh mục chuẩn và cấu hình tái sử dụng |

---

## 3. Output Schema

1. **`output/qa_replay_report.json`**:
   - `run_timestamp`: Thời điểm chạy kiểm thử.
   - `overall_qa_status`: `"PASS"` hoặc `"FAIL"`.
   - `checks`: Đối tượng chi tiết từng bộ kiểm thử:
     - `manifest_integrity`: `{status, files_checked, mismatches}`
     - `rounding_half_up_cases`: `{status, test_cases_passed, sample_checks}`
     - `status_financial_rules`: `{status, cancelled_nonzero_count, returned_nonzero_count}`
     - `reconciliation_and_antifanout`: `{status, raw_equals_parts, fanout_delta_rows, fanout_delta_revenue, q3_q4_decomp_exact_match}`
     - `conflict_duplicate_hitl_guard`: `{status, halted_on_conflict, isolated_group_size}`
     - `missing_column_fail_safe`: `{status, error_raised, prior_outputs_preserved}`
     - `replay_idempotency`:
       - `replay_raw_rows`: `1050`
       - `run1`: `{clean_total_rows, new_valid_rows, duplicate_rows, quarantine_rows, valid_id_set_sha256, total_revenue, jan_2026_revenue}`
       - `run2`: `{clean_total_rows, new_valid_rows, duplicate_rows, quarantine_rows, valid_id_set_sha256, total_revenue, jan_2026_revenue}`
       - `idempotent_keys_match`: `bool` (`run1.valid_id_set_sha256 == run2.valid_id_set_sha256`)
       - `idempotent_revenue_match`: `bool` (`run1.total_revenue == run2.total_revenue`)
     - `jan_2026_missing_target_event_check`: `{status, revenue_target_is_na, achievement_rate_is_na, event_count_zero, event_score_mean_is_na}`
     - `historical_2025_immutability`: `{status, clean_csv_sha256_unchanged, kpi_json_sha256_unchanged}`
2. **`output/replay_sandbox/`**:
   - Thư mục chứa bản sao trạng thái Run 1 & Run 2 (`replay_run1_clean.csv`, `replay_run2_clean.csv`, `replay_run1_duplicates.csv`, `replay_run1_quarantine.csv`) phục vụ đối soát và minh chứng demo; hoàn toàn tách biệt với dữ liệu sản phẩm lịch sử 2025.

---

## 4. Lệnh / Hàm gọi (Commands & Functions)

### Lệnh thực thi CLI
```powershell
python src/qa_replay.py --data-dir . --output-dir output --replay-file replay_batch.csv
```
Hoặc chạy bộ kiểm thử tự động:
```powershell
pytest tests/test_qa_replay.py -v
```

### Giao diện hàm Python (`src/qa_replay.py`)
| Hàm | Mô tả chức năng |
|---|---|
| `check_rounding_half_up() -> dict` | Kiểm thử `Decimal` + `ROUND_HALF_UP` trên các ca biên (`10.5 -> 11`, `0.5 -> 1`, `2.5 -> 3`, và kiểm tra chéo mẫu giao dịch thực tế). |
| `check_historical_invariants(output_dir, data_dir) -> dict` | Xác minh đẳng thức đối soát, quy tắc trạng thái, Anti-Fanout và khớp tổng phân rã Q3 vs Q4. |
| `run_replay_idempotency_suite(data_dir, output_dir, replay_file) -> dict` | Sao chép baseline sang `output/replay_sandbox/`, nạp `replay_batch.csv` 2 lần liên tiếp bằng lại đúng hàm của `data_prep`, đối chiếu tập khóa & doanh thu Run 1 vs Run 2 và xác minh xử lý `NA` cho tháng `2026-01`. |
| `check_conflict_duplicate_guard() -> dict` | Tạo ca kiểm thử giả lập trong bộ nhớ/temp với cùng `record_id` khác nội dung -> xác nhận `data_prep` kích hoạt cờ dừng HITL và cách ly cả nhóm. |
| `check_missing_column_fail_safe(output_dir) -> dict` | Chạy `data_prep` trên tệp tạm thiếu 1 cột bắt buộc -> xác nhận báo lỗi, dừng an toàn và SHA-256 của đầu ra cũ không đổi. |
| `verify_baseline_immutability(before_hashes, after_hashes) -> dict` | Đối chiếu SHA-256 của tệp gốc và tệp lịch sử 2025 trước/sau toàn bộ quy trình QA. |
| `export_qa_report(output_dir, report)` | Xuất `output/qa_replay_report.json` và trả mã thoát `0` nếu `PASS`, mã khác `0` nếu `FAIL`. |

---

## 5. Điều kiện kiểm tra đầu ra & Chốt HITL #3 (Output Validation)

Toàn bộ các điều kiện sau là tiêu chuẩn bắt buộc để mở khóa bước Báo cáo & Triển khai (Release Gate — **HITL #3**):
1. `overall_qa_status == "PASS"` (100% kiểm thử thành công, 0 lỗi nghiêm trọng).
2. **Idempotency tuyệt đối**: `run1.valid_id_set_sha256 == run2.valid_id_set_sha256` và `run1.total_revenue == run2.total_revenue` (chênh lệch = `0` VNĐ); 50 mã đã có không gây cộng đúp.
3. **Tháng `2026-01` xử lý đúng chuẩn**: Không tự điền `revenue_target = 0` và không gán trạng thái "không đạt chỉ tiêu"; `event_score_mean` là `NA`.
4. **Fail-Safe thiếu cột**: Hệ thống chặn chạy và không làm hỏng dữ liệu đầu ra hợp lệ trước đó.
5. **Cô lập lịch sử 2025**: SHA-256 của `output/clean.csv`, `output/kpi_overall.json`, `output/kpi_monthly_store.csv` và toàn bộ 9 tệp CSV gốc hoàn toàn không đổi sau quá trình kiểm thử.
6. **Chốt HITL #3**: Trình bày báo cáo QA/Replay tổng hợp cho người dùng phê duyệt trước khi sinh Báo cáo điều hành cuối cùng và triển khai giao diện Web Dashboard (Vercel).
