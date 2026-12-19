# LewuTech Ops

Hệ thống quản trị vận hành LewuTech: Kho vật tư (WMS) · Kỹ thuật · CRM · Ticket · Mua hàng · Kế toán (kiểm kê, giá vốn, MISA) · App di động Android/iOS.

- Tài liệu kỹ thuật: [`docs/`](docs/README.md)
- App di động: [`mobile/README.md`](mobile/README.md)
- Build iOS lên TestFlight/App Store bằng GitHub Actions: [`docs/IOS-GITHUB-ACTIONS.md`](docs/IOS-GITHUB-ACTIONS.md)
- Lịch sử thay đổi: [`docs/CHANGELOG.md`](docs/CHANGELOG.md)

Chạy máy chủ: Python 3 + Flask, `python3 app.py` (cổng 5005), cấu hình CSDL qua biến `WMS_DB_*` — xem [Triển khai & vận hành](docs/02-trien-khai-van-hanh.md).
