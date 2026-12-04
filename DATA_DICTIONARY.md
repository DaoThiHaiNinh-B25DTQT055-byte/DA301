# Từ điển dữ liệu Đề 06

Doanh nghiệp Chuỗi thời trang Sắc Việt và toàn bộ dữ liệu đều là giả lập phục vụ thi. Không dùng làm thông tin thực tế về một doanh nghiệp. Tệp CSV dùng UTF-8 BOM, dấu phẩy ngăn cột. Giá trị có dấu phẩy hàng nghìn được đặt trong dấu nháy kép theo chuẩn CSV.

## 1 Cấu trúc và cấp độ dữ liệu

Hai tệp source_A.csv và source_B.csv là hai phần xuất của cùng một bảng sales. Dùng schema_mapping.json để đổi tên cột trước khi hợp nhất. Không cộng các tệp kiểm thử vào lịch sử 2025.

| Tệp | Số dòng | Cấp độ và khóa |
|---|---:|---|
| context.csv | 360 | Một dòng một tháng và cửa hàng; khóa ghép month, store_id |
| events.csv | 71,977 | Một dòng một sự kiện; khóa event_id; nhiều dòng có thể cùng record_id |
| items.csv | 120 | Một dòng một mẫu hàng; khóa sku_id |
| parties.csv | 6,000 | Một dòng một khách hàng; khóa customer_id |
| replay_batch.csv | 1,050 | Lô thử riêng có mã mới và mã đã có; không đưa vào KPI lịch sử |
| source_A.csv | 24,000 | Giao dịch, record_id sau chuẩn hóa và khử trùng |
| source_B.csv | 24,480 | Giao dịch, record_id sau ánh xạ cột và khử trùng |
| targets.csv | 360 | Một dòng một tháng và cửa hàng; khóa ghép month, store_id |
| units.csv | 30 | Một dòng một cửa hàng; khóa store_id |

## 2 Các trường của bảng giao dịch

| Trường | Ý nghĩa và miền hợp lệ |
|---|---|
| record_id | Mã giao dịch duy nhất sau khử trùng. Một dòng = một giao dịch một mặt hàng/gói dịch vụ; không có hóa đơn nhiều dòng. Với DA301 Đề 08, một giao dịch = một lượt đăng ký một khóa học. |
| record_date | Ngày nghiệp vụ, YYYY-MM-DD hoặc DD/MM/YYYY. Lịch sử 01/01–31/12/2025; replay có thêm tháng 01/2026. |
| store_id | Mã cửa hàng, khóa ngoại đến units.csv, cắt khoảng trắng và chuyển chữ hoa trước khi kiểm tra. |
| sku_id | Mã mẫu hàng, khóa ngoại đến items.csv. |
| customer_id | Mã khách hàng, khóa ngoại đến parties.csv. |
| channel | Kênh chuẩn: STORE, WEB, LIVE. Cắt khoảng trắng và chuyển chữ hoa. |
| quantity | Số lượng nguyên > 0. Không đặt ngưỡng trên để tự xóa giao dịch lớn. |
| unit_price | Giá bán đơn vị, VNĐ, số >= 0; dấu phẩy chỉ phân cách hàng nghìn, dấu chấm là thập phân. |
| unit_cost | Giá vốn/chi phí trực tiếp đơn vị, VNĐ, số >= 0; lợi nhuận trong đề chỉ là lợi nhuận gộp, chưa trừ chi phí cố định. |
| discount_rate | Tỷ lệ giảm giá trên giá bán, số từ 0 đến 1, bao gồm hai biên. |
| status | COMPLETED, CANCELLED, RETURNED. Cắt khoảng trắng và chuyển chữ hoa. |
| collection_age_days | Tuổi bộ sưu tập tại ngày bán, ngày, số nguyên không âm |

## 3 Bảng danh mục và bảng bổ sung

- units.csv: store_id (khóa), unit_name (tên), region (BAC, TRUNG, NAM).
- items.csv: sku_id (khóa), item_name (tên), category (TOP, BOTTOM, DRESS, ACCESSORY), standard_price (giá tham chiếu VNĐ, không dùng thay giá giao dịch bị khuyết), sla_days (số ngày cam kết; chỉ Đề 05 dùng để tính KPI giao đúng hẹn).
- parties.csv: customer_id (khóa), segment (NEW, REGULAR, PRIORITY). Đây là phân nhóm được cung cấp; không cần tái tính từ lịch sử.
- events.csv: event_id, record_id, event_type (EXCHANGE_REQUEST), event_date (ngày sự kiện), event_score (điểm mã hóa 1–5). event_score càng cao biểu thị phản hồi/tiến trình thuận lợi hơn; đây là điểm giả lập, không dùng để suy ra chất lượng nhân viên.
- targets.csv: month (YYYY-MM), store_id, revenue_target (chỉ tiêu doanh thu ghi nhận VNĐ, >=0). Chỉ có lịch sử năm 2025.
- context.csv: month, store_id, promo_index (chỉ số cường độ khuyến mại quy ước 0–10), operating_days (số ngày hoạt động). promo_index là dữ liệu bối cảnh, không phải tỷ lệ giảm giá.

## 4 Quy tắc xử lý bắt buộc

1. Đọc tệp bằng thư viện CSV, giữ dấu vết source_file và source_row (số dòng dữ liệu, bắt đầu 1 sau tiêu đề). Cắt khoảng trắng các trường mã, chuyển chữ hoa mã và status/channel. Ngày chỉ chấp nhận hai định dạng đã nêu. Số có dấu phẩy được bỏ dấu phẩy trước khi chuyển kiểu. Không dùng LLM tính tổng.
2. Khử bản ghi xuất lặp theo record_id sau chuẩn hóa. Các bản ghi lặp trong bộ lịch sử có nội dung nghiệp vụ tương đương; giữ một bản, lưu các bản dư trong duplicates.csv. Nếu gặp trùng mã nhưng nội dung khác, dừng hoặc cách ly toàn bộ nhóm mã và yêu cầu kiểm tra, không tự chọn dữ liệu.
3. Sau khử trùng, cách ly bản ghi thiếu khóa, sai khóa ngoại, ngày không hợp lệ, số không chuyển kiểu được, quantity <= 0, tiền âm, discount_rate ngoài [0,1], trạng thái/kênh không thuộc danh mục hoặc biến bổ sung ngoài miền. Không tự bù giá, mã hay ngày. Ghi reason và dấu vết vào quarantine.csv. Các bảng danh mục là danh mục chuẩn, không tự sửa.
4. Không tự loại ngoại lai chỉ vì lớn. Phải đánh dấu, kiểm tra quy tắc và giữ bản ghi hợp lệ. Không diễn giải quantity <= 0 thành hàng trả vì trạng thái RETURNED đã mô tả trả lại.
5. Đối soát: raw_rows = clean_rows + quarantine_rows + duplicate_rows. Mỗi dòng đầu vào chỉ thuộc một tập; danh sách lý do có thể nhiều nhưng không đếm dòng lỗi hai lần. Bảng sạch giữ cả COMPLETED, CANCELLED và RETURNED hợp lệ.
6. Nối danh mục theo quan hệ nhiều–một; kiểm tra duy nhất khóa danh mục. Tổng hợp events theo record_id trước khi nối: event_count và event_score_mean. Giao dịch không có sự kiện: event_count=0, event_score_mean để trống (không gán 0). Sự kiện gắn giao dịch cách ly không được kéo giao dịch đó trở lại bảng phân tích.
7. Gộp KPI theo month và store_id trước khi nối targets/context. Kiểm tra số giao dịch và tổng doanh thu trước/sau nối, không nhân chỉ tiêu tháng theo số giao dịch.
8. Thiếu cột bắt buộc: báo lỗi và dừng xuất kết quả phân tích mới. Giữ dữ liệu đầu vào và kết quả hợp lệ trước đó. Tất cả trường giao dịch ở Mục 2 là bắt buộc.

## 5 Công thức và phạm vi ghi nhận

Ghi nhận hoàn toàn theo quy ước bài thi: doanh thu r = round(quantity × unit_price × (1 - discount_rate)) trên từng giao dịch COMPLETED, ngược lại r = 0. Làm tròn đến VNĐ gần nhất, trường hợp đúng 0,5 VNĐ làm tròn lên (ROUND_HALF_UP), ví dụ 10,5 thành 11. Tính bằng số thập phân chính xác hoặc cách tương đương, không dùng làm tròn mặc định đến số chẵn. Giá vốn c = quantity × unit_cost trên COMPLETED, ngược lại c = 0. Lợi nhuận gộp g = r - c. CANCELLED và RETURNED đều có doanh thu, giá vốn ghi nhận bằng 0 trong bài thi; không trừ doanh thu lần thứ hai. Các khoản tiền không gồm VAT theo quy ước giả lập.

KPI bắt buộc: tổng doanh thu SUM(r); tổng lợi nhuận gộp SUM(g); biên lợi nhuận SUM(g)/SUM(r); giá trị giao dịch hoàn tất bình quân SUM(r)/COUNT(COMPLETED); tỷ lệ hoàn thành chỉ tiêu = SUM(r)/SUM(revenue_target) tại cùng cấp tháng–đơn vị. Không lấy trung bình các biên hoặc tỷ lệ hoàn thành để thay tỷ lệ của tổng. Mẫu số 0: trả về NA và giải thích.

Các trường tính thêm dùng trong đề: revenue = r, gross_profit = g; gross_margin của một giao dịch = g/r khi r > 0, ngược lại NA. gross_margin từng giao dịch dùng để EDA/tương quan, khác với biên lợi nhuận tổng SUM(g)/SUM(r). event_score_mean là trung bình điểm sự kiện của riêng record_id; khi không có sự kiện thì NA. Dùng toàn bộ giao dịch COMPLETED có đủ hai giá trị khi tính tương quan và công bố số cặp hợp lệ. Quy ước std có thể chọn mẫu (ddof=1) hoặc tổng thể (ddof=0) nhưng phải ghi rõ và tính nhất quán.

KPI riêng: Tỷ lệ giao dịch đề nghị đổi hàng = số giao dịch COMPLETED có ít nhất một sự kiện EXCHANGE_REQUEST / số giao dịch COMPLETED.

So sánh quý III (07–09/2025) và quý IV (10–12/2025), cùng phạm vi đơn vị. Mức thay đổi = Q4 - Q3; tỷ lệ thay đổi = (Q4-Q3)/Q3 khi Q3 khác 0. Phân rã đóng góp theo nhóm không giao nhau; tổng chênh lệch các nhóm phải khớp chênh lệch tổng. Không cộng đóng góp của hai chiều phân tích khác nhau thành một tổng.

## 6 Bộ kiểm thử chạy lại

replay_batch.csv dùng cùng tên cột chuẩn như source_A.csv, có 1.000 giao dịch mới tháng 01/2026 và 50 giao dịch đã có. Thử nạp lô này hai lần trên bản sao trạng thái; mỗi lần phải tạo cùng tập khóa hợp lệ và tổng doanh thu. Tháng 01/2026 chưa có chỉ tiêu và events: không tự điền chỉ tiêu bằng 0 hay coi là không đạt. Chỉ cần kiểm tra làm sạch, số dòng, tính lại tổng và khả năng tái dùng Skills; không yêu cầu hệ thống lịch chạy, API hay triển khai đám mây.

## 7 Quy mô sử dụng

Nhóm dùng toàn bộ lịch sử, không lấy một mẫu nhỏ thay cho dữ liệu đầy đủ. Có thể dùng mẫu để minh họa đối soát thủ công. Thư mục không chứa lời giải, bộ sạch chuẩn hay khóa chấm. manifest.json công bố số dòng vật lý và mã SHA-256 để kiểm tra tệp; số dòng sạch do nhóm tự xác định.
