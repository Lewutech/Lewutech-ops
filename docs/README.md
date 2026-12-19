# Tài liệu kỹ thuật – LewuTech Ops (WMS · CRM · Ticket · Mua hàng · Kế toán · App di động)

> Cập nhật: 17/11/2026 — đồng bộ với mã nguồn sau PR #28.

Hệ thống quản trị vận hành nội bộ của **Công ty TNHH LewuTech**: kho vật tư – thiết bị (serial, số lượng, cáp, thuê bao đầu vào), kỹ thuật (Work Order, bảo hành/RMA), kinh doanh (CRM: khách hàng, báo giá, hợp đồng, WO kinh doanh), hỗ trợ (ticket sự cố, SLA), mua hàng (PR → PO → nhận hàng → hóa đơn NCC → công nợ), kế toán (kiểm kê, giá vốn, lợi nhuận, kết nối MISA) và app di động native Android/iOS.

## Mục lục

| # | Tài liệu | Nội dung |
|---|---|---|
| 1 | [Kiến trúc hệ thống](01-kien-truc.md) | Công nghệ, cấu trúc mã nguồn, cách các module ghép vào nhau, quy ước code |
| 2 | [Triển khai & vận hành](02-trien-khai-van-hanh.md) | Máy chủ, biến môi trường, quy trình cập nhật, sao lưu, công cụ sửa dữ liệu, xử lý sự cố |
| 3 | [Phân quyền](03-phan-quyen.md) | Vai trò, module, quyền đặc biệt theo chức năng |
| 4 | [Nghiệp vụ & luồng dữ liệu](04-nghiep-vu.md) | Kho, kỹ thuật, CRM, ticket, mua hàng, kiểm kê, giá vốn, MISA |
| 5 | [API](05-api.md) | API web (`/wms/api`, `/crm/api`, …) và API app di động (`/api/v1`) |
| 6 | [Cơ sở dữ liệu](06-co-so-du-lieu.md) | Các bảng theo nhóm, bảng tự tạo, trạng thái |
| 7 | [App di động](07-app-di-dong.md) | Cấu trúc app, build trên GitHub, thông báo đẩy Firebase |
| 7b | [Đánh giá & đề xuất nâng cấp](08-danh-gia-de-xuat.md) | Rà soát 12/2026: bảo mật, vận hành, mã nguồn, trải nghiệm; lộ trình |
| 8 | [Lịch sử thay đổi](CHANGELOG.md) | Các PR đã merge và việc cần làm khi triển khai |
| 9 | [Hướng dẫn sử dụng](huong-dan-su-dung.md) | Thao tác trên web và app cho từng phân hệ (có hình minh họa) |
| 10 | [Bộ quy trình vận hành](quy-trinh-van-hanh.md) | QT-01 → QT-13: mua hàng, kho, triển khai, bảo hành, sự cố, kiểm kê, kế toán, quản trị, portal, thuê bao & cước, chỉ tiêu kinh doanh |

**Bản Word ban hành** (thư mục [`word/`](word/)): `LWT-HD-01` Hướng dẫn sử dụng · `LWT-QT-01` Bộ quy trình vận hành · `LWT-TL-01` Tài liệu kỹ thuật. Dựng lại sau khi sửa Markdown: `cd docs/build && bash make.sh`.

## Tóm tắt nhanh

- **Máy chủ:** Flask (Python 3) + MySQL/MariaDB, chạy tại VPS `192.168.100.250` (sau Proxmox `163.223.209.30`), thư mục `/opt/wms`, cổng `5005`.
- **Mã nguồn:** repo GitHub `lewuhub/Lewutech-ops`, nhánh `main`. Mọi thay đổi đi qua Pull Request.
- **Cập nhật máy chủ:** `cd /opt/wms && git pull && sudo systemctl restart <dịch vụ app>` — xem [Triển khai](02-trien-khai-van-hanh.md).
- **App di động:** `mobile/` (Expo SDK 58), APK tự build trên GitHub Actions và đăng ở mục *Releases* (tag `mobile-bN`).
- **Ngôn ngữ giao diện:** tiếng Việt; giờ hệ thống: Asia/Ho_Chi_Minh (+07:00).
