# 8. Đánh giá hệ thống và đề xuất nâng cấp (12/2026)

Rà soát mã nguồn `main` sau PR #52: khoảng 28.800 dòng; 276 route web và 40 API app di động; 4 phân hệ (Kho, Kinh doanh, Kỹ thuật – Hỗ trợ, Mua hàng – Kế toán), app Android/iOS. Mức ưu tiên: **P1** = nên làm ngay (rủi ro thật), **P2** = trong quý, **P3** = khi có nguồn lực.

## 8.1 Điểm mạnh hiện có

- **Nghiệp vụ phủ rộng và khớp thực tế viễn thông:** báo giá → hợp đồng (song ngữ, phụ lục, kênh 2 đầu A–B) → WO kinh doanh → WO kỹ thuật → xuất kho theo serial / cuộn cáp → nghiệm thu; ticket có SLA, hẹn lịch, thay thiết bị / RMA; mua hàng PR → PO → nhận hàng → hóa đơn → công nợ; giá vốn bình quân; xuất MISA.
- **Kiểm soát dữ liệu tốt ở các điểm nhạy cảm:** chặn KH trùng MST, số phiếu có khóa liên tiến trình, xóa chứng từ chỉ khi chưa được tham chiếu (dò tự động qua `information_schema`), nhật ký thao tác.
- **Giao diện đã đồng nhất** (theme sáng/tối, icon Lucide, Trang chủ theo phân hệ, quay lại nhanh, bấm thẳng vào dòng, form vừa khung hình), có app di động thật.
- **Vận hành:** Gunicorn nhiều tiến trình, cache template, tự đăng xuất khi không thao tác, tự cập nhật lược đồ lúc khởi động.

## 8.2 Vấn đề cần xử lý

### Bảo mật

| # | Vấn đề | Rủi ro | Đề xuất | Mức |
|---|---|---|---|---|
| B1 | Mật khẩu băm **SHA-256 không muối** (`hash_pass`) | Lộ CSDL → dò ngược mật khẩu yếu rất nhanh bằng bảng tra | Chuyển sang PBKDF2/bcrypt có muối; **tự nâng cấp khi người dùng đăng nhập** (không bắt đổi mật khẩu hàng loạt) | P1 |
| B2 | Không giới hạn số lần đăng nhập sai (web + app) | Dò mật khẩu tự động | Khóa tạm 15 phút sau 5 lần sai / tài khoản / IP; ghi nhật ký | P1 |
| B3 | Mật khẩu CSDL và `secret_key` có **giá trị dự phòng viết cứng** trong `app.py` | Ai đọc được mã nguồn đều có khóa ký phiên | Bắt buộc `WMS_DB_PASSWORD`, `WMS_SECRET_KEY` qua biến môi trường (đã hướng dẫn ở 2.2); xóa giá trị dự phòng; đổi mật khẩu CSDL | P1 |
| B4 | Hai khóa Firebase từng gửi qua kênh không an toàn | Kẻ khác gửi thông báo giả tới app | Thu hồi, tạo khóa mới | P1 |
| B5 | Chạy HTTP cổng 5005; cookie phiên chưa đặt `Secure` | Nghe lén mật khẩu / cookie trên đường truyền; iOS chặn HTTP | Nginx + Let's Encrypt (HTTPS), `SESSION_COOKIE_SECURE`, `HttpOnly`, HSTS | P1 |
| B6 | Không có token chống CSRF (chỉ dựa vào `SameSite=Lax`) | Thấp với trình duyệt hiện đại; tăng khi mở portal khách hàng | Thêm CSRF token cho form/API thay đổi dữ liệu (bắt buộc với portal) | P2 |
| B7 | ~69 API trả nguyên `str(e)` cho người dùng | Lộ tên bảng/cột, cấu trúc CSDL | Thông báo chung + mã lỗi; chi tiết ghi log | P2 |
| B8 | Chưa có xác thực 2 lớp cho Quản trị / BGĐ | Lộ mật khẩu 1 tài khoản quản trị = lộ toàn bộ | TOTP (Google Authenticator) cho admin/director | P3 |

### Dữ liệu và vận hành

| # | Vấn đề | Đề xuất | Mức |
|---|---|---|---|
| V1 | Sao lưu chỉ là lệnh tay trong tài liệu, chưa có lịch, chưa kiểm tra phục hồi | **Đang làm (PR kế tiếp):** sao lưu tự động CSDL + tệp đính kèm, giữ N bản, đẩy sang SFTP / Google Drive, phục hồi có kiểm soát | P1 |
| V2 | Không có giám sát (máy chủ chết chỉ biết khi người dùng báo) | `/api/v1/ping` + Uptime Kuma / healthchecks; cảnh báo qua Zalo/Telegram/email | P2 |
| V3 | Lược đồ CSDL thay đổi bằng `ALTER TABLE` rải rác trong nhiều module | Gom về một bộ migration có đánh số phiên bản (bảng `schema_version`) | P2 |
| V4 | Log chỉ ra `journalctl`, không có log nghiệp vụ lỗi tập trung | Log JSON có request-id; trang "Lỗi hệ thống gần đây" cho admin | P3 |
| V5 | Triển khai = `git pull` tay, VPS hỏi mật khẩu GitHub | Deploy key chỉ đọc + script `deploy.sh` (sao lưu → pull → restart → kiểm tra ping → tự quay lại nếu lỗi) | P2 |

### Chất lượng mã nguồn

| # | Vấn đề | Đề xuất | Mức |
|---|---|---|---|
| M1 | `app.py` 10.400 dòng, `main.html` 5.500, `crm.html` 3.600 — khó sửa, dễ xung đột | Tách dần theo phân hệ (Blueprint `wms/`, `crm/`, `ticket/`, `proc/`), mỗi trang một template kế thừa `base.html` | P2 |
| M2 | **Không có kiểm thử tự động** phía máy chủ | Bộ pytest + MariaDB tạm cho các luồng tiền/kho (xuất kho, giá vốn, công nợ, hóa đơn); chạy trên GitHub Actions mỗi PR | P2 |
| M3 | Tên trong JS chèn kiểu `'{{customer.name}}'` (36 chỗ) | Tên có dấu nháy hiện sai (`&#39;`) hoặc vỡ JS → dùng `{{ x\|tojson }}` | P2 |
| M4 | Nhiều đoạn SQL ghép chuỗi `f"..."` (78 chỗ, hiện đều dùng tên cột cố định, chưa thấy lỗ hổng) | Quy ước: chỉ ghép tên cột/bảng từ danh sách trắng; giá trị luôn qua tham số | P3 |

### Trải nghiệm và nghiệp vụ

| # | Đề xuất | Lợi ích | Mức |
|---|---|---|---|
| U1 | **Mẫu in / PDF báo giá** (VND hoặc USD, logo, chữ ký, QR liên hệ), gửi email trực tiếp cho khách | Hiện chưa có bản báo giá gửi khách | P1 |
| U2 | **Email thông báo** (SMTP): duyệt chứng từ, ticket mới, hợp đồng sắp hết hạn, tỷ giá không cập nhật được | Không phụ thuộc người dùng mở hệ thống | P2 |
| U3 | **Nhắc gia hạn hợp đồng** tự động 60/30/7 ngày; danh sách cơ hội tái ký | Giữ doanh thu định kỳ | P2 |
| U4 | **Phiếu thu / công nợ phải thu khách hàng** (hiện chỉ có công nợ NCC) | Theo dõi tiền về theo hợp đồng | P2 |
| U5 | Báo cáo quản trị: doanh thu định kỳ (MRR), tỉ lệ rời bỏ, SLA theo khách, hiệu suất KTV | Ra quyết định | P3 |
| U6 | Tìm kiếm toàn văn trên mọi chứng từ / khách hàng / serial (Ctrl+K hiện tìm theo mã) | Nhanh hơn khi tra cứu | P3 |
| U7 | **Portal khách hàng** tự phục vụ (đăng ký, yêu cầu dịch vụ, dùng thử, khiếu nại, góp ý, theo dõi ticket/hợp đồng) | Giảm tải CSKH, chuyên nghiệp — **đang làm** | P1 |
| U8 | **Cấu hình nhận diện**: logo, thông tin công ty, ngôn ngữ, kho biểu mẫu biên bản — **đang làm** | Tài liệu gửi khách đồng nhất | P1 |
| U9 | **Chuẩn hóa thuật ngữ tiếng Việt** (Work Order/WO/Phiếu công việc, Xóa/Xóa, Hủy/Hủy…) — **đang làm** | Giao diện chuyên nghiệp, đào tạo dễ | P1 |

## 8.3 Lộ trình đề xuất

| Đợt | Nội dung | Ghi chú |
|---|---|---|
| **Đang làm** | Chuẩn hóa thuật ngữ → Sao lưu & phục hồi → Cấu hình (logo, ngôn ngữ, biểu mẫu, SMTP) → Portal khách hàng | Mỗi mục 1 PR |
| **Đợt 1 – bảo mật (1–2 tuần)** | B1 mật khẩu có muối, B2 khóa đăng nhập sai, B3 bỏ khóa viết cứng, B5 HTTPS + cookie an toàn, B7 ẩn lỗi nội bộ, V5 deploy key | Cần anh hỗ trợ cài Nginx/HTTPS trên Proxmox |
| **Đợt 2 – khách hàng & tiền** | U1 mẫu in báo giá, U2 email, U3 nhắc gia hạn, U4 công nợ phải thu | |
| **Đợt 3 – nền tảng** | M2 kiểm thử tự động + CI, V3 migration, M1 tách module, V2 giám sát | Làm dần, không dừng tính năng |
| **Đợt 4** | B8 2FA, U5 báo cáo quản trị, U6 tìm kiếm toàn văn, V4 log tập trung | |
