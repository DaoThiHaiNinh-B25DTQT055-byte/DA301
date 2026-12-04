---
name: eda-hypothesis
description: Phân tích khám phá dữ liệu (EDA) toàn tập lịch sử 2025 và kiểm định giả thuyết thống kê bằng Python/SciPy cho bài toán giảm giá và cơ cấu doanh thu Chuỗi thời trang Sắc Việt (Đề 06 - DA301).
---

# Skill 2: `eda_hypothesis` — Phân tích Khám phá (EDA) & Kiểm định Giả thuyết

## 1. Mục tiêu (Objective)
Thực hiện phân tích khám phá dữ liệu toàn diện (toàn bộ lịch sử năm 2025, tuyệt đối không lấy mẫu nhỏ thay thế) và kiểm định các giả thuyết nghiệp vụ trọng tâm của Đề 06 bằng Python (`pandas`, `numpy`, `scipy.stats`):
1. Thống kê mô tả phân bố các biến định lượng (`quantity`, `unit_price`, `unit_cost`, `discount_rate`, `collection_age_days`, `revenue`, `gross_profit`, `gross_margin`, `event_count`, `event_score_mean`) và biến phân loại (`status`, `channel`, `category`, `region`, `segment`) với quy ước độ lệch chuẩn mẫu nhất quán (`ddof=1`).
2. Phân tích đặc điểm ngoại lai (được giữ lại từ `data_prep`) để đánh giá ảnh hưởng thực tế đến phân bố và giá trị trung bình vs trung vị.
3. Tính tương quan (Pearson & Spearman) trên **toàn bộ giao dịch `COMPLETED` có đủ cả hai giá trị hợp lệ (không `NA`)** và công bố minh bạch số cặp hợp lệ `n_valid_pairs` cho từng cặp biến (đặc biệt lưu ý `gross_margin` từng giao dịch là `g/r` khi `r > 0`, còn `event_score_mean` để `NA` khi không có sự kiện).
4. Xây dựng và kiểm định hệ thống giả thuyết nghiệp vụ cốt lõi của Chuỗi thời trang Sắc Việt:
   - **H1 (Xói mòn biên lợi nhuận do giảm giá)**: Mức `discount_rate` cao có tương quan âm đáng kể với `gross_margin` từng giao dịch và phân nhóm theo kênh (`LIVE`, `WEB`, `STORE`).
   - **H2 (Tuổi bộ sưu tập & áp lực xả hàng)**: `collection_age_days` cao hơn có liên quan đến mức `discount_rate` cao hơn và/hoặc tỷ lệ giảm giá sâu tăng lên.
   - **H3 (Khác biệt theo kênh bán hàng & nhóm hàng)**: Tỷ lệ giảm giá, biên lợi nhuận từng giao dịch và tỷ lệ đổi hàng (`EXCHANGE_REQUEST`) có sự khác biệt có ý nghĩa thống kê giữa `{STORE, WEB, LIVE}` và giữa `{TOP, BOTTOM, DRESS, ACCESSORY}`.
   - **H4 (Hành vi theo phân khúc khách hàng & vùng miền)**: So sánh cơ cấu doanh thu, mức hưởng giảm giá và tần suất đổi hàng giữa `{NEW, REGULAR, PRIORITY}` và `{BAC, TRUNG, NAM}`.
   - **H5 (Bối cảnh khuyến mại tháng vs giảm giá thực tế)**: Phân tích tương quan ở cấp `(month, store_id)` (360 dòng, không fanout) giữa `promo_index` (dữ liệu bối cảnh trong `context.csv`) với mức giảm giá trung bình thực tế và doanh thu tháng.

---

## 2. Input Schema

| Tệp | Phạm vi | Các trường chính sử dụng |
|---|---|---|
| `output/clean.csv` | Toàn bộ lịch sử 2025 đã duyệt qua HITL #1 | `record_id`, `record_date`, `month`, `quarter`, `store_id`, `sku_id`, `customer_id`, `channel`, `quantity`, `unit_price`, `unit_cost`, `discount_rate`, `status`, `collection_age_days`, `revenue`, `cogs`, `gross_profit`, `gross_margin`, `event_count`, `event_score_mean`, `has_exchange_request`, `region`, `category`, `segment`, `is_outlier_qty`, `is_outlier_revenue` |
| `context.csv` | 360 dòng cấp `(month, store_id)` | `month`, `store_id`, `promo_index` (0–10, bối cảnh — không phải tỷ lệ giảm giá), `operating_days` |

---

## 3. Output Schema

1. **`output/eda_summary.json`**:
   - `metadata`: `std_convention` (`"sample_ddof_1"`), `total_clean_rows`, `completed_rows`, `cancelled_rows`, `returned_rows`, `date_range`.
   - `numeric_profile`: Với từng biến số (phạm vi `COMPLETED` và toàn bộ clean): `count_valid`, `count_na`, `mean`, `std`, `min`, `p25`, `median`, `p75`, `max`, `iqr`, `skewness`, `outlier_count_iqr`.
   - `categorical_profile`: Phân bố số dòng, tỷ trọng, tổng doanh thu, tỷ lệ `CANCELLED`/`RETURNED` theo `channel`, `category`, `region`, `segment`, `discount_band` (`0%`, `(0-10%]`, `(10-20%]`, `(20-30%]`, `>30%`).
   - `data_notes`: Ghi chú minh bạch về ngoại lai hợp lệ được giữ nguyên và phạm vi không suy diễn `event_score` thành chất lượng nhân viên.

2. **`output/eda_correlations.csv`**:
   - Các cột: `pair_id`, `var_x`, `var_y`, `granularity` (`TRANSACTION_COMPLETED` hoặc `MONTH_STORE`), `n_valid_pairs`, `pearson_r`, `pearson_p`, `spearman_rho`, `spearman_p`, `interpretation_direction`.

3. **`output/eda_hypotheses.json`**:
   - Mảng các giả thuyết `H1`..`H5`, mỗi phần tử gồm: `hypothesis_id`, `statement`, `scope`, `n_observations`, `test_name` (VD: `Kruskal-Wallis`, `Mann-Whitney U`, `Chi-square`, `Spearman rank correlation`), `statistic`, `p_value`, `alpha` (`0.05`), `effect_size`, `decision` (`SUPPORTED` / `REJECTED`), `business_evidence` (các con số định lượng lấy trực tiếp từ Python).

4. **`output/figures/eda_*.png`** (tùy chọn trực quan phục vụ thuyết trình/dashboard):
   - Biểu đồ phân bố `discount_rate` theo `channel` & `category`, phân tán `collection_age_days` vs `discount_rate`, boxplot `gross_margin` theo dải giảm giá, xu hướng tháng 01–12/2025.

---

## 4. Lệnh / Hàm gọi (Commands & Functions)

### Lệnh thực thi CLI
```powershell
python src/eda_hypothesis.py --clean output/clean.csv --context context.csv --output-dir output --ddof 1
```

### Giao diện hàm Python (`src/eda_hypothesis.py`)
| Hàm | Mô tả chức năng |
|---|---|
| `load_clean_and_validate_scope(clean_path) -> DataFrame` | Đọc `output/clean.csv`, xác minh toàn bộ phạm vi năm 2025 và giữ nguyên kiểu `NaN` cho `gross_margin`, `event_score_mean`. |
| `compute_descriptive_stats(df, ddof=1) -> dict` | Tính thống kê mô tả cho toàn tập `COMPLETED` và phân tổ theo các chiều phân loại. |
| `profile_outliers(df) -> dict` | Báo cáo thống kê các bản ghi ngoại lai hợp lệ (định lượng ảnh hưởng lên mean vs median, tuyệt đối không xóa). |
| `compute_pairwise_correlations(completed_df, monthly_context_df) -> DataFrame` | Tính Pearson & Spearman trên tập cặp đầy đủ (`dropna` theo từng cặp biến), công bố rõ `n_valid_pairs`. |
| `run_hypothesis_tests(completed_df, clean_df, monthly_context_df) -> list[dict]` | Thực thi kiểm định phi tham số/tham số bằng `scipy.stats` cho H1–H5. |
| `export_eda_artifacts(output_dir, summary, corr_df, hypotheses)` | Xuất `eda_summary.json`, `eda_correlations.csv`, `eda_hypotheses.json` và biểu đồ PNG. |

---

## 5. Điều kiện kiểm tra đầu ra (Output Validation)

1. **Toàn bộ lịch sử (No Sampling)**: `completed_rows` trong `eda_summary.json` khớp 100% số dòng `status == 'COMPLETED'` của `output/clean.csv`.
2. **Nhất quán `std` (`ddof=1`)**: Trường `metadata.std_convention == "sample_ddof_1"` được khai báo rõ và dùng thống nhất ở mọi bảng thống kê.
3. **Đúng quy ước `NA` khi tính tương quan**:
   - Không gán `0` cho `event_score_mean` bị khuyết hoặc `gross_margin` khi `revenue == 0`.
   - Mọi hàng trong `eda_correlations.csv` đều có `n_valid_pairs > 0`, khớp chính xác số bản ghi `COMPLETED` có đủ cả hai giá trị không `NA`.
4. **Phân biệt rõ biến**: Không nhầm lẫn `gross_margin` từng giao dịch (`g/r`) với biên lợi nhuận tổng (`SUM(g)/SUM(r)`); không nhầm lẫn `promo_index` (`context.csv`) với `discount_rate`.
5. **Anti-Fanout khi nối `context.csv`**: Bảng phân tích theo tháng–cửa hàng phải có đúng 360 dòng `(month, store_id)`, tổng doanh thu khớp 100% tổng doanh thu `clean.csv`.
6. **Không xóa ngoại lai**: Số dòng phân tích không bị cắt gọt vì ngưỡng ngoại lai.
