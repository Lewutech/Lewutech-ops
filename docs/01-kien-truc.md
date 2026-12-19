# 1. Kiến trúc hệ thống

## 1.1 Công nghệ

| Lớp | Công nghệ |
|---|---|
| Máy chủ web | Python 3, Flask chạy dưới Gunicorn (nhiều tiến trình, cổng 5005; vẫn chạy được bằng `python3 app.py`), `mysql-connector-python` |
| CSDL | MySQL/MariaDB, charset `utf8mb4`, mỗi phiên đặt `time_zone='+07:00'` |
| Giao diện web | Jinja2 render từ các file HTML lớn (`main.html`, `crm.html`, `ticket.html`, `login.html`) + JavaScript thuần; Chart.js (cdnjs) cho biểu đồ |
| Xuất/nhập file | `openpyxl` (Excel), `docxtpl` / `python-docx` (Word), file đính kèm lưu ở `uploads/` |
| App di động | React Native + Expo SDK 58, expo-router, TypeScript (`mobile/`) |
| Thông báo đẩy | Firebase Cloud Messaging (`firebase-admin` phía máy chủ, `@react-native-firebase/messaging` phía app) |
| CI/CD | GitHub Actions: Android APK trên Ubuntu; iOS IPA trên macOS runner qua `.github/workflows/ios-appstore.yml` |

## 1.2 Cấu trúc mã nguồn

```
/opt/wms  (= repo lewuhub/Lewutech-ops)
├── app.py               Ứng dụng Flask chính (~9.800 dòng): đăng nhập, phân quyền, WMS, kỹ thuật,
│                        mua hàng, CRM, ticket, thông báo, xuất Excel… Cuối file đăng ký các module phụ.
├── mobile_api.py        API cho app di động (/api/v1/*), xác thực Bearer token, thông báo đẩy FCM
├── stocktake.py         Kiểm kê & điều chỉnh tồn (phiếu KK → ADJ-IN/ADJ-OUT)
├── misa.py              Kết nối MISA SME: ghép mã, tài khoản, xuất chứng từ Excel
├── costing.py           Giá vốn bình quân gia quyền (cuối kỳ/tức thời), lợi nhuận gộp
├── analytics.py         Hàm tính số liệu Dashboard Kinh doanh / Kỹ thuật (không truy cập DB)
├── main.html            Giao diện WMS + mua hàng + kế toán (mỗi trang là 1 khối {% elif page == '…' %})
├── crm.html             Giao diện CRM (khách hàng, báo giá, hợp đồng, WO KD, doanh thu, dashboard)
├── ticket.html          Giao diện Ticket sự cố
├── login.html           Trang đăng nhập
├── ui/nav.html          Menu trái dùng chung (ưu tiên hơn templates/nav.html cũ trên VPS)
├── gunicorn.conf.py     Cấu hình Gunicorn (chạy nhiều tiến trình) — xem 02-trien-khai §2.3a
├── ui/theme.css         Hệ thống giao diện dùng chung (màu, chữ, nút, bảng, thẻ, hộp thoại; sáng/tối) — /wms/assets/theme.css
├── ui_icons.js          Bộ icon nét mảnh (Lucide, ISC) + tự thay emoji cũ + thanh tiêu đề — /wms/assets/icons.js
├── ui_shell.js          Khung giao diện: lọc menu, tìm nhanh chứng từ (Ctrl+K), ngăn "Xem nhanh"
├── searchable_select.js Biến <select> nhiều lựa chọn thành ô gõ-để-tìm
├── dashboard_charts.js  Biểu đồ Dashboard Kinh doanh / Kỹ thuật
├── tools/               Script sửa dữ liệu một lần (fix_timezone.py, fix_fraction_qty.py); build_icons.py sinh ui_icons.js
├── portal_ext.py        Portal khách hàng (web /portal) + nghiệp vụ dùng chung ctx["portal_svc"]
├── lwt/                 Gói mã nguồn mới — module cũ được chuyển dần vào đây theo mảng nghiệp vụ
│   ├── tech/wo_flow.py  WO kỹ thuật tự sinh (loại dịch vụ theo nhóm) + happy call (ui/happy_calls.html, ui/happy_call_modal.html)
│   ├── crm/subscribers.py  Thuê bao khách hàng, chặn / mở (ui/crm_subscribers.html)
│   ├── crm/billing.py   Cước & công nợ khách hàng: kỳ cước, thanh toán, giải trình, tồn thu (ui/crm_billing.html, ui/bill_macros.html)
│   ├── crm/deployed.py  Thiết bị & vật tư đã triển khai theo khách hàng (WO triển khai + WO sự cố)
│   ├── portal/api.py    API cho app khách hàng (/portal/api/v1), thông báo đẩy khách, phát hành APK
│   ├── wms/movement_drafts.py  Phiếu nhập / xuất kho nháp (lưu không ghi kho, mở lại, gửi)
│   ├── wms/stock_requests.py  Yêu cầu xuất kho theo WO kỹ thuật (ui/stock_requests.html, ui/wo_stock_request.html)
│   ├── wms/labels.py    Tem QR thiết bị serial (/wms/labels) + trang quét QR /wms/s/<serial>
│   └── system/          branding.py (giao diện, trang đăng nhập), session_policy.py (thời gian tự đăng xuất)
├── ui/labels.html, ui/serial_card.html  Trang in tem QR, trang thông tin thiết bị
├── vendor/qrcode.js     Thư viện vẽ mã QR (qrcode-generator 1.4.4, MIT)
├── mobile/              App di động nhân viên (xem 07-app-di-dong.md)
├── customer-app/        App di động khách hàng "LewuTech CSKH" (xem 07-app-di-dong.md §7.6)
├── tests/               Bộ test tự động (pytest) — xem §1.5; requirements.txt: thư viện Python
├── docs/                Tài liệu kỹ thuật (thư mục này)
└── .github/workflows/   CI build app nhân viên (mobile-build.yml) và app khách hàng (customer-app-build.yml)
```

Các file không có trong repo nhưng có trên VPS: `templates/`, `static/`, `uploads/`, `firebase-service-account.json` (khóa bí mật), file sao lưu `*.bak`, `backup_before_tz_*.sql` (đã chặn trong `.gitignore`).

## 1.3 Cách các phần ghép vào nhau

```
Trình duyệt ──cookie session──▶ Flask app.py ──▶ MySQL
App di động ──Bearer token────▶   ├─ mobile_api.init(app, globals())   /api/v1/*
                                  ├─ stocktake.init(app, globals())    /wms/stocktakes, /wms/api/stocktakes/*
                                  ├─ misa.init(app, globals())         /wms/misa, /wms/api/misa/*
                                  └─ costing.init(app, globals())      /wms/costing, /wms/api/costing/*
```

- **Module phụ** nhận `globals()` của `app.py` làm `ctx` và gọi hàm dùng chung qua `H("tên")` (vd `H("get_db")()`, `H("notify")(...)`, `H("render")(...)`). Nhờ vậy module mới không cần import vòng và luôn dùng đúng phiên bản hàm của app.
- **Xác thực app di động:** `mobile_api` đăng ký `before_request`: nếu có header `Authorization: Bearer <token>` thì nạp thông tin user vào `session` → **mọi API web (`/wms/api/...`) đều gọi được từ app** với cùng phân quyền.
- **Render giao diện:** `render(tpl, **kw)` đọc file `/opt/wms/<tpl>` và gọi `render_template_string`. Một file HTML chứa nhiều trang, chọn bằng biến `page`. Menu nạp từ `ui/nav.html` (Jinja `ChoiceLoader` ưu tiên thư mục `ui/`).
- **Thông báo:** `notify(user_id, …)` / `notify_roles(roles, …)` ghi bảng `notifications`, đồng thời gọi `PUSH_HOOK` (do `mobile_api` đăng ký) để đẩy FCM xuống điện thoại. Lỗi thông báo không bao giờ làm hỏng thao tác chính.
- **Bảng tự tạo:** các module mới tạo bảng của mình bằng `CREATE TABLE IF NOT EXISTS` ở lần gọi đầu (`mobile_push_tokens`, `stocktake*`, `misa_*`, `cost_*`) → triển khai không cần chạy migration tay.

## 1.4 Quy ước

- **Số chứng từ:** `gen_doc_no(prefix)` → `PREFIX-YYYYMMDD-HHMMSS[-n]` (IN, OUT, REC, RMA, PR, PO, GR, RT, PAY, WO, KK, ADJ-IN, ADJ-OUT…).
- **Trạng thái hiển thị:** dict `VN_STATUS` + filter Jinja `|vnst` để đổi mã trạng thái sang tiếng Việt.
- **Ngày giờ:** filter `|vndt` (dd/mm/yyyy hh:mm). Toàn hệ thống dùng giờ Việt Nam (biến `WMS_TZ`, `WMS_DB_TZ`).
- **Số lượng:** `qty_unit_error()` bắt buộc số nguyên với đơn vị đếm được (Cái, Bộ, Chiếc…); chỉ cho số lẻ với đơn vị trong `DECIMAL_UOMS` (m, kg, lít…) hoặc hàng nhóm cáp.
- **Serial:** `normalize_serial()` — in hoa, chỉ chữ/số/dấu `-`, không bắt đầu bằng `-`.
- **Nhật ký:** `log_action(action, table, record_id, old, new)` ghi `audit_log` (xem ở Hệ thống › Activity log).
- **Giao diện:** màu/chữ/khoảng cách lấy từ token trong `ui/theme.css` (`--accent`, `--text`, `--border`…), không viết mã màu cứng. Icon dùng `<svg class="ic"><use href="#i-tên"/></svg>` hoặc `lwIcon('tên')` trong JS (danh sách tên ở `tools/build_icons.py`; thêm icon → chạy lại script). Không dùng emoji làm icon — `ui_icons.js` vẫn tự đổi emoji cũ sang icon tương ứng. Font Inter, độ đậm 400–600.
- **Commit/PR:** mỗi thay đổi một nhánh + PR vào `main`; mô tả PR ghi rõ cách kiểm thử và việc cần làm khi triển khai.

## 1.5 Kiểm thử

Bộ test tự động ở `tests/` (pytest), **chạy trên GitHub cho mọi PR** (workflow `tests.yml`, MariaDB 10.11 tạm). PR có test đỏ thì không merge.

| File | Kiểm tra |
|---|---|
| `conftest.py` | Tạo CSDL tạm `wms_test_<pid>`, nạp `tests/schema.sql` + dữ liệu mẫu (5 tài khoản các vai trò, 2 kho, 1 khách hàng, SLA), import `app.py`; fixture `A` (module app), `q` (chạy SQL), `staff(role, id)` (client nhân viên đã đăng nhập), `client` |
| `test_smoke.py` | ~110 trang / API GET không lỗi 500 với 5 vai trò; chưa đăng nhập bị chuyển hướng |
| `test_mobile_api.py` | App nhân viên: đăng nhập token, token sai, không dùng chéo với app khách hàng |
| `test_portal_web.py` | Portal web: CSRF, đăng ký, gửi yêu cầu + tệp, quyền riêng tư, nhân viên xử lý, đánh giá, báo sự cố → ticket, khóa đăng nhập, tên miền riêng |
| `test_branding.py` | Giao diện: màu tương phản, xóa nền trắng logo, trang đăng nhập theo cấu hình (escape nội dung), xem trước không lưu, chỉ Quản trị |
| `test_session_policy.py` | Thời gian tự đăng xuất: kiểm tra giá trị, áp cho web (hết phiên đúng lúc), app = 0 không tự đăng xuất |
| `test_movement_drafts.py` | Phiếu nhập / xuất nháp: không ghi kho khi lưu, mở lại, sửa giữ số phiếu, gửi ghi kho đúng 1 lần, quyền, xóa, nháp kiểu cũ |
| `test_incident_wo.py` | Hoàn tất WO sự cố: lắp thêm thiết bị, vật tư, cáp từ kho KTV, 1 phiếu xuất dùng; chặn serial ngoài kho KTV / thiếu cáp |
| `test_portal_api.py` | API app khách hàng: cấu hình, đăng ký / đăng nhập, yêu cầu, tệp ký số, thông báo đẩy, đổi mật khẩu thu hồi token, giới hạn IP, phát hành APK |

Chạy trên máy dev (cần MariaDB, tài khoản có quyền tạo CSDL, và `/opt/wms` trỏ tới repo):

```bash
pip install -r requirements-dev.txt
sudo ln -sfn "$PWD" /opt/wms              # một lần
WMS_TEST_DB_USER=root WMS_TEST_DB_PASSWORD=... python3 -m pytest
```

`tests/schema.sql` là cấu trúc xuất từ máy chủ (không dữ liệu), đã bỏ các bảng do module tự tạo. Khi CSDL máy chủ được thêm bảng / cột bằng tay: xuất lại `sudo mysqldump --no-data --skip-comments --skip-dump-date wms` và thay file (giữ cách bỏ bảng tự tạo).

Ngoài bộ test: `npx tsc --noEmit` cho 2 app di động (CI), chụp màn hình bằng Playwright khi đổi giao diện.
