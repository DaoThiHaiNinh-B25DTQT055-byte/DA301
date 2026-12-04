---
name: kpi-diagnostic
description: Tính hệ thống KPI tài chính & vận hành (Đề 06), nối Anti-Fanout với targets/context ở cấp (month, store_id), và chẩn đoán phân rã biến động Quý III vs Quý IV năm 2025 cho Chuỗi thời trang Sắc Việt.
---

# Skill 3: `kpi_diagnostic` — Tính toán KPI, Đối chiếu Chỉ tiêu & Chẩn đoán Q3 vs Q4

## 1. Mục tiêu (Objective)
Tính toán chuẩn xác toàn bộ KPI bắt buộc và KPI riêng của Đề 06 bằng Python (`Decimal` & số học chính xác), đối chiếu chỉ tiêu không fanout và thực hiện chẩn đoán nguyên nhân biến động doanh thu/lợi nhuận giữa Quý III (07–09/2025) và Quý IV (10–12/2025):
1. **Tính bộ KPI bắt buộc & KPI riêng Đề 06**:
   - Tổng doanh thu: $\text{SUM}(r)$
   - Tổng giá vốn: $\text{SUM}(c)$
   - Tổng lợi nhuận gộp: $\text{SUM}(g) = \text{SUM}(r - c)$
   - Biên lợi nhuận tổng: $\text{SUM}(g) / \text{SUM}(r)$ (tuyệt đối KHÔNG lấy trung bình các biên lợi nhuận con)
   - Giá trị giao dịch hoàn tất bình quân (AOV): $\text{SUM}(r) / \text{COUNT}(\text{COMPLETED})$
   - Tỷ lệ hoàn thành chỉ tiêu: $\text{SUM}(r) / \text{SUM}(\text{revenue\_target})$ tại cùng cấp `(month, store_id)` hoặc tổng hợp trên tập tháng–đơn vị khớp nhau (không lấy trung bình các tỷ lệ hoàn thành)
   - **KPI riêng Đề 06 — Tỷ lệ giao dịch đề nghị đổi hàng**: $\text{COUNT}(\text{COMPLETED có} \ge 1\ \text{EXCHANGE\_REQUEST}) / \text{COUNT}(\text{COMPLETED})$
   - Mọi trường hợp mẫu số bằng `0` phải trả về `NA` (`null` trong JSON) kèm lời giải thích.
2. **Gộp cấp `(month, store_id)` TRƯỚC khi nối `targets.csv` & `context.csv` (Anti-Fanout)**:
   - Không bao giờ nối trực tiếp `targets.csv` vào bảng giao dịch rồi cộng `revenue_target`.
   - Đối soát số giao dịch và tổng doanh thu trước và sau khi nối.
3. **Chẩn đoán Quý III (07–09/2025) vs Quý IV (10–12/2025)**:
   - So sánh trên cùng phạm vi 30 cửa hàng (`U001`–`U030`).
   - Mức thay đổi: $\Delta = Q4 - Q3$; Tỷ lệ thay đổi: $(Q4 - Q3) / Q3$ (khi $Q3 \neq 0$, ngược lại `NA`).
   - Phân rã đóng góp (`Contribution / Variance Decomposition`) theo từng chiều phân tích **độc lập, không giao nhau**: `channel`, `category`, `region`, `segment`, `store_id`, `discount_band`.
   - Tổng chênh lệch các nhóm trong mỗi chiều phải **khớp 100%** chênh lệch tổng; tuyệt đối không cộng gộp đóng góp của hai chiều khác nhau thành một tổng.
   - Đánh giá cơ cấu doanh thu, hiệu ứng pha loãng biên lợi nhuận do tăng giảm giá hay thay đổi cơ cấu kênh/nhóm hàng/tuổi bộ sưu tập, và biến động tỷ lệ đổi hàng `EXCHANGE_REQUEST`.

---

## 2. Input Schema

| Tệp | Cấp độ & Khóa | Các trường sử dụng |
|---|---|---|
| `output/clean.csv` | Giao dịch sạch (`record_id`) | `record_id`, `month`, `quarter`, `store_id`, `channel`, `category`, `region`, `segment`, `status`, `quantity`, `discount_rate`, `collection_age_days`, `revenue`, `cogs`, `gross_profit`, `has_exchange_request`, `event_count`, `event_score_mean` |
| `targets.csv` | 360 dòng, khóa `(month, store_id)` | `month` (`2025-01`..`2025-12`), `store_id`, `revenue_target` (VNĐ, `>= 0`) |
| `context.csv` | 360 dòng, khóa `(month, store_id)` | `month`, `store_id`, `promo_index` (0–10), `operating_days` |

---

## 3. Output Schema

1. **`output/kpi_overall.json`**:
   - Toàn bộ KPI tổng thể năm 2025 (tính từ tỷ lệ của tổng): `total_revenue`, `total_cogs`, `total_gross_profit`, `gross_margin_ratio`, `completed_count`, `cancelled_count`, `returned_count`, `aov_completed`, `total_revenue_target`, `target_achievement_rate`, `exchange_request_completed_count`, `exchange_request_rate`, `weighted_avg_discount_rate`, `avg_collection_age_completed`.
   - Kèm bảng KPI tổng hợp theo quý (`Q1`, `Q2`, `Q3`, `Q4`) và theo từng chiều kinh doanh (`channel`, `category`, `region`, `segment`).

2. **`output/kpi_monthly_store.csv`**:
   - Đúng **360 dòng** (12 tháng × 30 cửa hàng), khóa `(month, store_id)`:
   - Các cột: `month`, `quarter`, `store_id`, `unit_name`, `region`, `total_clean_tx`, `completed_tx`, `cancelled_tx`, `returned_tx`, `revenue`, `cogs`, `gross_profit`, `gross_margin_ratio`, `aov_completed`, `revenue_target`, `target_achievement_rate`, `revenue_gap_vs_target`, `exchange_request_tx`, `exchange_request_rate`, `promo_index`, `operating_days`, `revenue_per_operating_day`.

3. **`output/kpi_q3_vs_q4_diagnostic.json`** & **`output/kpi_q3_vs_q4_breakdown.csv`**:
   - **Tổng quan Q3 vs Q4**: `q3_revenue`, `q4_revenue`, `delta_revenue`, `pct_change_revenue`, `q3_gross_profit`, `q4_gross_profit`, `delta_gross_profit`, `pct_change_gross_profit`, `q3_margin_ratio`, `q4_margin_ratio`, `delta_margin_pp`, `q3_aov`, `q4_aov`, `q3_target_achievement`, `q4_target_achievement`, `q3_exchange_rate`, `q4_exchange_rate`, `q3_avg_discount`, `q4_avg_discount`.
   - **Phân rã đóng góp theo từng chiều độc lập** (`dimension` ∈ `{channel, category, region, segment, store_id, discount_band}`):
     - `dimension`, `group_value`, `q3_revenue`, `q4_revenue`, `delta_revenue`, `pct_change_revenue`, `revenue_contribution_share`, `q3_gross_profit`, `q4_gross_profit`, `delta_gross_profit`, `gp_contribution_share`, `q3_margin_ratio`, `q4_margin_ratio`, `delta_margin_pp`, `q3_exchange_rate`, `q4_exchange_rate`.
   - **Cầu lợi nhuận gộp / Chẩn đoán nguyên nhân (Diagnostic Drivers)**: Tách rõ nhóm/cửa hàng/kênh kéo tăng vs kéo giảm doanh thu và biên lợi nhuận trong Q4, liên hệ với `discount_rate`, `collection_age_days`, `promo_index`, và `exchange_request_rate`.

4. **`output/kpi_reconciliation.json`**:
   - Bằng chứng đối soát phục vụ chốt kiểm tra **HITL #2**:
     - `antifanout_revenue_before == antifanout_revenue_after`
     - `antifanout_completed_tx_before == antifanout_completed_tx_after`
     - `antifanout_target_sum_before == antifanout_target_sum_after` (khớp đúng tổng 360 dòng `targets.csv`)
     - `q3_q4_dimension_reconciliation`: Với mỗi chiều phân tích, xác nhận `SUM(delta_revenue_groups) == total_delta_revenue` và `SUM(delta_gp_groups) == total_delta_gp` (sai số `0`).
     - `zero_denominator_cases`: Danh sách các ô có mẫu số `0` (nếu có) và xác nhận đã trả về `NA`.

---

## 4. Lệnh / Hàm gọi (Commands & Functions)

### Lệnh thực thi CLI
```powershell
python src/kpi_diagnostic.py --clean output/clean.csv --targets targets.csv --context context.csv --output-dir output
```

### Giao diện hàm Python (`src/kpi_diagnostic.py`)
| Hàm | Mô tả chức năng |
|---|---|
| `safe_ratio(numerator, denominator) -> tuple[Decimal|None, str|None]` | Chia an toàn bằng `Decimal`; trả `(None, "Mẫu số bằng 0 -> NA")` khi `denominator == 0`. |
| `compute_overall_and_period_kpis(clean_df, targets_df) -> dict` | Tính KPI tổng năm 2025 và theo quý/chiều bằng tỷ lệ của tổng (`SUM(g)/SUM(r)`, `SUM(r)/SUM(target)`). |
| `build_monthly_store_mart(clean_df, targets_df, context_df) -> tuple[DataFrame, dict]` | Gộp `clean_df` về `(month, store_id)` TRƯỚC khi nối `targets.csv` và `context.csv`; đối soát số dòng, tổng doanh thu, tổng chỉ tiêu trước và sau nối. |
| `run_q3_vs_q4_diagnostic(clean_df, monthly_store_df) -> tuple[dict, DataFrame]` | So sánh Q3 (07–09/2025) vs Q4 (10–12/2025) trên cùng phạm vi đơn vị; phân rã đóng góp trên từng chiều không giao nhau. |
| `verify_kpi_reconciliation(...) -> dict` | Kiểm tra toàn bộ bất biến toán học và xuất `output/kpi_reconciliation.json`. |

---

## 5. Điều kiện kiểm tra đầu ra & Chốt HITL #2 (Output Validation)

Mọi điều kiện sau phải đạt **100% PASS** trước khi chốt số liệu kinh doanh:
1. **Anti-Fanout tuyệt đối**:
   - `SUM(revenue)` trên `kpi_monthly_store.csv` == `SUM(revenue)` trên `clean.csv` (chênh lệch = `0` VNĐ).
   - `SUM(completed_tx)` trên `kpi_monthly_store.csv` == `COUNT(COMPLETED)` trên `clean.csv`.
   - `SUM(revenue_target)` trên `kpi_monthly_store.csv` == `SUM(revenue_target)` trên `targets.csv` (360 dòng, không bị nhân bản).
2. **Đúng công thức tỷ lệ của tổng**: Không có KPI nào được tính bằng `mean()` của các tỷ lệ cấp nhỏ hơn.
3. **Khớp tổng phân rã Q3 vs Q4**: Trên từng chiều (`channel`, `category`, `region`, `segment`, `store_id`, `discount_band`), tổng `delta_revenue` các nhóm bằng chính xác `Q4_revenue - Q3_revenue`, và tổng `delta_gross_profit` các nhóm bằng chính xác `Q4_gp - Q3_gp`. Tuyệt đối không cộng hai chiều khác nhau thành một tổng.
4. **Quy tắc mẫu số 0**: Bất kỳ tỷ lệ nào có mẫu số `0` đều xuất `NA` kèm giải thích.
5. **Chốt HITL #2**: Dừng báo cáo kết quả EDA + KPI + Chẩn đoán Q3 vs Q4 và bảng đối soát `kpi_reconciliation.json` để người dùng phê duyệt trước khi chuyển sang kiểm thử chạy lại (`qa_replay`) và dựng báo cáo/dashboard cuối cùng.
