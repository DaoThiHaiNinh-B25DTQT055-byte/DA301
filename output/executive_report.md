# BÁO CÁO ĐIỀU HÀNH CHO BAN GIÁM ĐỐC — CHUỖI THỜI TRANG SẮC VIỆT (ĐỀ 06 - DA301)

> **Phạm vi & Quy ước dữ liệu:** Phân tích trên toàn bộ lịch sử năm 2025 đã qua làm sạch và đối soát 100% (`45.120` giao dịch sạch từ `48.480` dòng gốc; `39.780` đơn `COMPLETED`; `0` dòng ngoại lai hợp lệ bị xóa; làm tròn `Decimal ROUND_HALF_UP`; nối bảng Anti-Fanout ở cấp `(month, store_id)` = 360 dòng). Lưu ý: toàn bộ số liệu là dữ liệu giả lập phục vụ học phần DA301; lợi nhuận được báo cáo là **lợi nhuận gộp** (chưa trừ chi phí cố định); điểm `event_score` không dùng để đánh giá nhân sự.

---

## 1. Tóm tắt Điều hành — Trả lời trực diện câu hỏi trọng tâm

**Câu hỏi trọng tâm:** *"Các nhóm hàng và kênh bán đóng góp thế nào vào thay đổi lợi nhuận gộp giữa Quý III và Quý IV khi mức giảm giá thay đổi?"*

**Trả lời trực diện:**
Giữa Quý III (07–09/2025) và Quý IV (10–12/2025) trên cùng phạm vi 30 cửa hàng, dù tổng sản lượng bán ra tăng nhẹ `+2,38%` (`+774` sản phẩm), **doanh thu toàn chuỗi giảm `-433,66 triệu VNĐ` (`-2,20%`)** và **lợi nhuận gộp sụt giảm mạnh gấp 4,3 lần tốc độ giảm doanh thu: `-910.733.495 VNĐ` (`-9,55%`, từ `9,54 tỷ` xuống `8,63 tỷ VNĐ`)**, khiến **biên lợi nhuận gộp rơi `-3,64 điểm %`** (từ `48,47%` xuống `44,83%`) khi **tỷ lệ giảm giá TB tăng vọt `+3,55 điểm %`** (từ `6,92%` lên `10,47%`).

Phân rã `ΔGP = -910.733.495 VNĐ` độc lập trên hai chiều **Kênh bán** và **Nhóm hàng** (mỗi chiều khớp 100%, sai số `0 VNĐ`, tuyệt đối không cộng gộp hai chiều) chỉ rõ hai cơ chế đóng góp hoàn toàn khác nhau:

1. **Theo Kênh bán (`channel`) — Kênh `LIVE` là tâm điểm gây sụt giảm đơn độc:**
   - **`LIVE`** là kênh **duy nhất** tăng vọt giảm giá trong Q4 (từ **`6,78%` lên `18,84%`, `+12,05 điểm %`**), làm biên lợi nhuận rơi tự do **`-9,58 điểm %`** (từ `48,62%` xuống `39,04%`) và doanh thu mất `-1,036 tỷ VNĐ` (`-16,12%`). Riêng `LIVE` làm **bốc hơi `-1.020.325.033 VNĐ` lợi nhuận gộp (`-32,64%`)**, chiếm tới **`112,03%`** tổng mức sụt giảm lợi nhuận gộp toàn chuỗi.
   - **`STORE`** không tăng giảm giá (`7,01% -> 6,72%`) nhưng giảm nhẹ `-140.309.461 VNĐ` GP (`15,41%` mức giảm, biên LN `-1,27 điểm %`).
   - **`WEB`** giữ kỷ luật giá (`6,96% -> 6,84%`), tăng trưởng doanh thu `+720,07 triệu VNĐ` (`+10,99%`) và **tăng ngược `+249.900.999 VNĐ` GP (`+7,87%`)**, bù đắp được `-27,44%` tổn thất từ kênh `LIVE`.

2. **Theo Nhóm hàng (`category`) — Cú sốc giảm giá lan đều cả 4 nhóm, nhưng doanh thu phân hóa mạnh:**
   - Cả 4 nhóm hàng đều chịu mức tăng giảm giá Q4 gần như đồng đều (`+3,43` đến `+3,70 điểm %`) và cùng mất biên lợi nhuận `-3,42` đến `-3,88 điểm %`.
   - **`DRESS`** kéo giảm GP mạnh nhất (`-467.233.036 VNĐ`, `-19,43%`, chiếm **`51,30%`** tổng `ΔGP`), theo sau là **`BOTTOM`** (`-346.335.939 VNĐ`, `38,03%`) và **`ACCESSORY`** (`-329.030.496 VNĐ`, `36,13%`).
   - Riêng **`TOP`** có sức cầu Q4 vượt trội (doanh thu tăng `+921,22 triệu VNĐ`, `+18,37%`), giúp **tăng ngược `+231.865.976 VNĐ` GP (`+9,55%`)** và bù đắp `-25,46%` tổn thất chung dù biên lợi nhuận vẫn giảm `-3,61 điểm %`.

*(Bổ trợ từ chiều Vùng `region` & Phân khúc `segment`: vùng **`NAM`** giảm biên LN sâu nhất `-6,68 điểm %` do tỷ lệ giá vốn/giá bán tăng đột biến từ `48,08%` lên `52,11%` trong Q4 dù doanh thu vẫn tăng `+4,01%`; phân khúc **`PRIORITY`** chiếm `55,17%` tổng mức sụt giảm GP với `-502,42 triệu VNĐ`).*

---

## 2. Ba Insights cốt lõi có dẫn chứng số liệu

### Insight 1 — Giảm giá sâu kiểu "bùng nổ đơn kênh" trên `LIVE` phản tác dụng: không cứu được doanh thu mà còn đốt sạch hơn 1,02 tỷ VNĐ lợi nhuận gộp
- Cả năm 2025, toàn chuỗi đạt doanh thu **77,12 tỷ VNĐ** (hoàn thành **96,41%** chỉ tiêu `79,99 tỷ VNĐ`), lợi nhuận gộp **36,68 tỷ VNĐ** (biên **47,56%**).
- Bước sang Q4, trong khi `WEB` giữ mức giảm giá `6,84%` vẫn tăng doanh thu `+10,99%` và tăng GP `+7,87%`, thì kênh `LIVE` đẩy chiết khấu lên gấp gần **2,8 lần** (`6,78% -> 18,84%`), khiến doanh thu `LIVE` giảm `-16,12%` và lợi nhuận gộp lao dốc `-32,64%` (`-1,020 tỷ VNĐ`).
- Trên toàn tập `39.780` giao dịch `COMPLETED`, `discount_rate` tương quan âm **rất mạnh** với biên lợi nhuận từng giao dịch (`Spearman ρ = -0,8525`, $p < 0,0001$), chứng minh chiến lược "đốt giá trên livestream" không tạo ra hiệu ứng đòn bẩy sản lượng đủ bù đắp xói mòn biên lợi nhuận.
- *Lưu ý bổ trợ về giá vốn:* Riêng tại vùng **`NAM`** trong Q4, tỷ lệ `unit_cost / unit_price` tăng vọt `+4,04 điểm %` (`48,08% -> 52,11%`), cộng hưởng cùng cú sốc giảm giá `LIVE` đẩy biên LN vùng `NAM` tụt xuống mức thấp nhất toàn hệ thống (`41,86%`, giảm `-6,68 điểm %`).

### Insight 2 — Chính sách giảm giá hiện tại "mù tuổi tồn kho", xả giá tràn lan lên cả bộ sưu tập mới (`<= 90 ngày`)
- Phân tích tương quan trên toàn bộ `N = 39.780` cặp hợp lệ cho thấy **không có mối liên hệ giữa tuổi bộ sưu tập và mức giảm giá**: `Spearman ρ = +0,0037` ($p = 0,4597$), `Pearson r = +0,0038` ($p = 0,4543$), và đường trung bình giảm giá nằm phẳng trên cả 4 nhóm hàng.
- So sánh trực tiếp hai nhóm tuổi bộ sưu tập cả năm 2025:
  - **Hàng mới `<= 90 ngày`** (`9.086` GD, doanh thu `17,70 tỷ VNĐ`, GP `8,44 tỷ VNĐ`): giảm giá TB **`7,71%`**, biên LN **`47,66%`**.
  - **Hàng cũ hơn `> 90 ngày`** (`30.694` GD, doanh thu `59,41 tỷ VNĐ`, GP `28,24 tỷ VNĐ`): giảm giá TB **`7,74%`**, biên LN **`47,54%`**.
  - Chênh lệch giữa hai nhóm hoàn toàn không có ý nghĩa thống kê (`Mann-Whitney p = 0,6766` cho giảm giá; `p = 0,6208` cho biên LN).
- Trong Q4, hàng mới `<= 90 ngày` bị áp cú sốc tăng chiết khấu y hệt hàng cũ (`+3,54 pp` vs `+3,56 pp`), khiến riêng nhóm hàng mới mất **`-271,56 triệu VNĐ` lợi nhuận gộp (`-12,49%`)** và tụt `-3,63 điểm %` biên LN một cách không cần thiết.

### Insight 3 — Tỷ lệ đề nghị đổi hàng (`EXCHANGE_REQUEST`) duy trì ở ngưỡng báo động `74,74%` trên mọi kênh/nhóm hàng và không hề giảm khi tăng chiết khấu
- KPI riêng Đề 06 ghi nhận **`29.730 / 39.780` giao dịch `COMPLETED` (`74,74%`)** phát sinh ít nhất một yêu cầu đổi hàng trong năm 2025; tỷ lệ này đồng đều ở cả 3 kênh (`STORE 75,13%`, `WEB 74,62%`, `LIVE 74,44%`), 4 nhóm hàng (`74,31%`–`74,94%`), 2 nhóm tuổi BST (`<= 90 ngày: 74,36%`, `> 90 ngày: 74,85%`) và giữ nguyên từ Q3 (`74,59%`) sang Q4 (`74,56%`).
- Tương quan giữa `discount_rate` và `event_score_mean` (`N = 29.730` cặp có sự kiện) bằng `+0,0020` ($p = 0,7347$). Khi biên lợi nhuận gộp đã bị bào mòn xuống `39,04%` trên kênh `LIVE` (Q4) mà gần 3/4 đơn hàng hoàn tất vẫn phát sinh quy trình đổi hàng, **chi phí vận hành hậu mãi ẩn** (vận chuyển 2 chiều, đóng gói, nhân công xử lý) có nguy cơ ăn mòn sâu vào lợi nhuận ròng thực tế.

---

## 3. Hai Hành động đề xuất cụ thể cho Ban Giám đốc

### Hành động 1 — Tái thiết kế ma trận trần chiết khấu phân tầng theo tuổi bộ sưu tập (`Collection-Age Gated Discounting`)

| Hạng mục | Nội dung chi tiết |
|---|---|
| **Đối tượng áp dụng** | Toàn bộ 120 mã hàng (`items.csv`) và 30 cửa hàng (`U001`–`U030`), ưu tiên áp dụng khẩn cấp trên kênh **`LIVE`** (nơi chiết khấu Q4 vọt lên `18,84%`) và bảo vệ tuyệt đối nhóm bộ sưu tập mới **`<= 90 ngày`** (đang chiếm `22,84%` số đơn / `17,70 tỷ VNĐ` doanh thu). |
| **Cách thức thực hiện** | 1. **Khóa trần giảm giá trên hệ thống POS/Livestream theo 3 bậc tuổi BST:**<br>   - Bậc 1 (`<= 90 ngày` — Hàng mới): Trần chiết khấu tối đa **`5%`** (ưu tiên tặng kèm voucher/combo thay vì giảm giá trực tiếp).<br>   - Bậc 2 (`91–180 ngày` — Giữa mùa): Trần chiết khấu **`8%–10%`**, chỉ mở trong khung chiến dịch có kiểm soát.<br>   - Bậc 3 (`> 180 ngày` — Xả tồn cuối mùa): Cho phép chiết khấu linh hoạt **`12%–20%`** để giải phóng vốn lưu động.<br>2. **Cơ chế phê duyệt vượt trần (HITL Pricing Guard):** Mọi chương trình giảm giá vượt trần trên kênh `LIVE` (hoặc giảm giá cho phân khúc `PRIORITY` thay vì giảm đại trà) bắt buộc có phê duyệt định lượng biên LN mục tiêu trước khi phát sóng. |
| **KPI theo dõi** | - Tỷ lệ giảm giá TB nhóm `<= 90 ngày`: kéo từ `10,36%` (Q4) về **`<= 5,0%`**.<br>- Tỷ lệ giảm giá TB kênh `LIVE`: kéo từ `18,84%` (Q4) về vùng mục tiêu **`8%–10%`**.<br>- Tương quan Spearman(`collection_age_days`, `discount_rate`): chuyển từ `~0,00` sang **`>= +0,40`** (chứng minh chiết khấu tập trung đúng hàng tồn cũ).<br>- Biên lợi nhuận gộp nhóm `<= 90 ngày` và toàn chuỗi: phục hồi lên **`>= 48,5%`** (khôi phục tối thiểu `250–300 triệu VNĐ`/quý từ riêng nhóm hàng mới). |
| **Giới hạn / Rủi ro lưu ý** | - Giảm chiết khấu đột ngột trên kênh `LIVE` có thể làm giảm ngắn hạn lượt xem/số đơn mua ngẫu hứng (`impulse buy`) trong 2–4 tuần đầu chuyển đổi -> cần thử nghiệm A/B trên 5 cửa hàng/phiên live trước khi nhân rộng.<br>- Số liệu hiện tại chưa có độ co giãn cầu theo giá theo từng SKU cụ thể và chưa tính chi phí lưu kho hàng tồn quá hạn (`holding cost`), do đó cần theo dõi song song vòng quay tồn kho nhóm `> 180 ngày`. |

---

### Hành động 2 — Tối ưu cơ cấu Kênh bán – Nhóm hàng & Kiểm toán Giá vốn vùng `NAM` kết hợp giảm áp lực Đổi hàng

| Hạng mục | Nội dung chi tiết |
|---|---|
| **Đối tượng áp dụng** | - **Kênh & Nhóm hàng:** Đẩy mạnh nhóm chủ lực **`TOP`** (đang tăng `+18,37%` doanh thu Q4) trên kênh hiệu quả cao **`WEB`** (biên LN `48,17%`, tăng trưởng `+10,99%` Q4) & **`STORE`**; tái cấu trúc danh mục sụt giảm **`DRESS`** (`-467,23 triệu` GP Q4) và giữ chân khách hàng **`PRIORITY`** (đóng góp `55,17%` mức giảm GP Q4).<br>- **Địa bàn trọng điểm:** 10 cửa hàng vùng **`NAM`** (nơi tỷ lệ `unit_cost/unit_price` tăng `+4,04 điểm %` trong Q4) và nhóm cửa hàng sụt giảm sâu (`U028`, `U029`, `U013`, `U024`, `U009`). |
| **Cách thức thực hiện** | 1. **Điều phối lại cơ cấu kênh & nhóm hàng:** Chuyển một phần ngân sách khuyến mại từ giảm giá sâu đại trà trên `LIVE` sang đẩy lưu lượng và bán chéo (bundle `TOP + ACCESSORY/BOTTOM`) trên kênh **`WEB`** và **`STORE`**; chuyển đổi vai trò của `LIVE` thành kênh giới thiệu bộ sưu tập mới (`DRESS`/`TOP`) dẫn khách về `WEB`/`STORE` thay vì chỉ xả hàng giá rẻ.<br>2. **Chăm sóc giữ chân khách `PRIORITY`:** Áp dụng ưu đãi phi chiết khấu giá (miễn phí đổi size nhanh, ưu tiên đặt trước mẫu mới `TOP`/`DRESS`) để khôi phục tần suất mua của tệp `PRIORITY` mà không làm loãng biên LN.<br>3. **Kiểm toán khẩn cấp giá vốn vùng `NAM`:** Rà soát hợp đồng nhà cung cấp, chi phí vận chuyển nội bộ và định mức giá vốn đơn vị (`unit_cost`) phát sinh tăng từ `48,08%` lên `52,11%` trong Q4 tại vùng `NAM`.<br>4. **Giảm tỷ lệ đề nghị đổi hàng (`74,74%`):** Bổ sung bảng tư vấn size chuẩn hóa và video cận chất liệu/form dáng trên `WEB` & `LIVE` (đặc biệt cho `DRESS` và `BOTTOM`) để giảm lỗi chọn nhầm kích cỡ. |
| **KPI theo dõi** | - Tỷ trọng doanh thu kênh **`WEB`** tăng từ `34,2%` lên **`38%–40%`** trong khi giữ biên LN `WEB >= 48,0%`.<br>- Tỷ lệ `unit_cost / unit_price` vùng **`NAM`**: kéo từ `52,11%` (Q4) về mức chuẩn lịch sử **`<= 48,5%`** (cải thiện trực tiếp ~`250 triệu VNĐ`/quý lợi nhuận gộp).<br>- Tỷ lệ hoàn thành chỉ tiêu toàn chuỗi: nâng từ `96,41%` lên **`>= 100%`**.<br>- KPI riêng **Tỷ lệ giao dịch đề nghị đổi hàng (`EXCHANGE_REQUEST`)**: giảm từ nền `74,74%` xuống mục tiêu **`<= 60%`** trong 2 quý tới. |
| **Giới hạn / Rủi ro lưu ý** | - Báo cáo chỉ đo **lợi nhuận gộp**, chưa gồm chi phí chuyển đổi khách hàng (CAC/Ads) khi mở rộng kênh `WEB` hay chi phí cố định mặt bằng `STORE`; cần bổ sung P&L cấp kênh (có chi phí marketing & logistics đổi hàng) trước khi phân bổ ngân sách quy mô lớn.<br>- Việc `EXCHANGE_REQUEST` đồng đều ~74,7% ở mọi nhóm trong bộ dữ liệu giả lập cho thấy cần kiểm tra thêm nguyên nhân gốc tại thực địa (phân loại lý do đổi: sai size vs lỗi sản phẩm vs đổi ý) trước khi đầu tư hệ thống vận hành lớn; tuyệt đối không dùng `event_score` để phạt nhân viên. |
