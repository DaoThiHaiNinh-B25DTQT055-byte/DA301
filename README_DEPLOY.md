# Hướng dẫn Chạy thử & Triển khai Web AI Agent lên Vercel (Đề 06 - DA301)

Ứng dụng Web AI Agent đóng gói trọn bộ **4 Skills Python** (`data_prep`, `eda_hypothesis`, `kpi_diagnostic`, `qa_replay`), **3 Chốt kiểm tra Human-in-the-Loop (HITL)**, tải xuống toàn bộ tệp đối soát và **Agent Chat 100% dựa trên JSON thực** (không tự bịa số liệu).

---

## 1. Kiến trúc thư mục triển khai

```text
DA301_GK/
├── api/
│   └── index.py              # FastAPI Backend (Vercel Serverless Entrypoint + Local Server)
├── public/
│   └── index.html            # Giao diện Web AI Agent (Tailwind CSS + Chart.js, không cần build Node)
├── src/
│   ├── pipeline/
│   │   ├── data_prep.py      # Skill 1: SHA-256, chuẩn hóa, khử trùng, cách ly, Decimal ROUND_HALF_UP
│   │   ├── eda.py            # Skill 2: Thống kê ddof=1, Spearman/Pearson, ngoại lai, 4 biểu đồ 300 DPI
│   │   └── kpi_diagnostic.py # Skill 3: 6 KPI, Anti-Fanout 360 dòng, phân rã Q3 vs Q4 (4 chiều)
│   └── tests/
│       └── run_qa_suite.py   # Skill 4: 8 Test Case (Python thuần, Replay 2 lần, Fail-Safe thiếu cột)
├── skills/                   # 4 tệp đặc tả SKILL.md chuẩn cấu trúc
├── requirements.txt          # Thư viện Python cho Backend / Vercel
├── vercel.json               # Cấu hình định tuyến /api/* -> FastAPI và / -> public/index.html
└── README_DEPLOY.md          # Tài liệu hướng dẫn này
```

---

## 2. Hướng dẫn chạy thử trên máy cá nhân (Local — 1 lệnh duy nhất)

### Cách A: Dùng `uv` (khuyến nghị, đã có sẵn trên máy)
Mở PowerShell tại thư mục gốc `DA301_GK` và chạy:

```powershell
uv run --python 3.12 --with fastapi --with uvicorn --with python-multipart --with pandas --with numpy --with scipy --with matplotlib uvicorn api.index:app --host 127.0.0.1 --port 8000 --reload
```

### Cách B: Dùng `pip` / môi trường ảo `.venv` tiêu chuẩn
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn api.index:app --host 127.0.0.1 --port 8000 --reload
```

Sau khi máy chủ khởi động, mở trình duyệt tại:
- **Giao diện Web AI Agent:** `http://127.0.0.1:8000`
- **Tài liệu API Swagger (FastAPI):** `http://127.0.0.1:8000/docs`

---

## 3. Hướng dẫn triển khai lên Vercel

### Cách 1: Triển khai qua GitHub → Vercel (Khuyến nghị cho nhóm sinh viên)
1. Khởi tạo Git và đẩy mã nguồn lên kho GitHub (bao gồm 9 tệp CSV gốc, `manifest.json`, `schema_mapping.json`, `api/`, `public/`, `src/`, `requirements.txt`, `vercel.json`):
   ```powershell
   git init
   git add .
   git commit -m "Deploy DA301 Exam 06 Data Analytics AI Agent"
   git branch -M main
   git remote add origin https://github.com/<your-username>/da301-sacviet-agent.git
   git push -u origin main
   ```
2. Đăng nhập [https://vercel.com](https://vercel.com) → chọn **Add New… → Project** → Import repo vừa đẩy.
3. Ở mục **Framework Preset**: giữ nguyên **Other** (Vercel tự nhận diện `vercel.json`, `public/index.html` và Python FastAPI tại `api/index.py`).
4. *(Tùy chọn)* Thêm biến môi trường trong **Project Settings → Environment Variables**:
   - `GEMINI_API_KEY`: nếu muốn Agent Chat trả lời ngôn ngữ tự nhiên nâng cao qua Gemini 2.5 Flash (vẫn ép ràng buộc 100% trên JSON kết quả). Nếu **không đặt** biến này, hệ thống tự động dùng **Deterministic Grounded JSON Engine** hoạt động tức thì, miễn phí và chính xác tuyệt đối 0% bịa số.
5. Bấm **Deploy** và đợi khoảng 1–2 phút để nhận đường link `https://<ten-du-an>.vercel.app`.

### Cách 2: Triển khai trực tiếp từ CLI (`vercel`)
```powershell
npm i -g vercel
vercel login
vercel --prod
```

> **Lưu ý kỹ thuật về giới hạn gói miễn phí của Vercel Serverless:**
> - Vercel giới hạn kích thước gói hàm Python sau giải nén ở mức **250 MB** (tổ hợp `pandas + scipy + matplotlib` đôi khi chạm ngưỡng 250 MB tùy nền tảng build).
> - Nếu gặp cảnh báo dung lượng 250 MB trên Vercel Free Tier, nhóm chỉ cần triển khai **FastAPI Backend** (`api/index.py` + `src/` + CSV) lên **Render.com** hoặc **Railway.app** (miễn phí, hỗ trợ trọn bộ `pandas/scipy/matplotlib` không giới hạn 250 MB) với Start Command:
>   ```bash
>   uvicorn api.index:app --host 0.0.0.0 --port $PORT
>   ```
>   và cập nhật `destination` trong `vercel.json` trỏ `/api/(.*)` sang URL của Render/Railway — khi đó Frontend chạy trên Vercel CDN và gọi API Python thời gian thực!

---

## 4. Kịch bản Demo trực tiếp trước Giảng viên (5 phút)

1. **Kích hoạt bộ dữ liệu mẫu (1 phút):**
   - Chọn **Bộ dữ liệu mẫu Đề 06 (Server)** → bấm **"Kích hoạt Data Analytics Agent"**.
   - Quan sát Live Execution Log chạy thật `data_prep` trên 48.480 dòng và dừng tại **Chốt HITL #1** (hiển thị `48.480 == 45.120 + 2.880 + 480`, `0` trùng mã mâu thuẫn, Anti-Fanout PASS).
2. **Duyệt HITL #1 → Xem EDA, 4 Biểu đồ, 6 KPI & Phân rã Q3–Q4 (1,5 phút):**
   - Bấm **"Phê duyệt HITL #1 & Chạy EDA + KPI"**.
   - Xem 6 thẻ KPI, chuyển qua lại chế độ **Ảnh 300 DPI (Python)** và **Biểu đồ Tương tác**, chuyển 4 tab phân rã (`channel`, `category`, `region`, `segment`) chứng minh tổng `ΔGP = -910.733.495 VNĐ` khớp 100% (sai số `0 VNĐ`), chỉ rõ 2 nguyên nhân gốc rễ (`LIVE` +12,05 pp giảm giá; vùng `NAM` tăng tỷ lệ giá vốn Q4).
3. **Duyệt HITL #2 → Xem 8 Test Case & Replay 2 lần (1 phút):**
   - Bấm **"Phê duyệt HITL #2 & Chạy 8 Test Case + Replay"** → kiểm chứng **8/8 PASS**, đối chiếu `TC06` (Python thuần sai số `0 VNĐ`) và `TC07` (Replay `01/2026` 2 lần giữ nguyên doanh thu, chỉ tiêu trả `NA`).
   - Bấm **"Phê duyệt HITL #3"** và tải thử trực tiếp `clean.csv`, `quarantine.csv`, `duplicates.csv`, `quality_report.json`.
4. **Thử nghiệm Agent Chat & Phòng thủ lỗi Upload (1,5 phút):**
   - Đặt câu hỏi bất kỳ trên khung **Agent Chat** (VD: *"Tại sao lợi nhuận gộp Quý IV giảm so với Quý III?"*) và chỉ ra nguồn trích dẫn JSON.
   - Chuyển sang tab **Upload file CSV mới**, tải lên bản CSV bị xóa cột `unit_price` → bấm kích hoạt để chứng minh Agent lập tức **DỪNG AN TOÀN tại HITL #1** và báo lỗi rõ tên cột bị thiếu.
