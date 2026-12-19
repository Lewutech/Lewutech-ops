# 5. API

Mọi API trả JSON dạng `{"ok": true, ...}` hoặc `{"ok": false, "error": "..."}`. Lỗi quyền trả HTTP 401/403.

## 5.1 Xác thực
- **Web:** cookie phiên Flask sau `POST /wms/login`.
- **App di động:** `POST /api/v1/auth/login {username, password}` → `token` (hạn 60 ngày, tự hết hiệu lực khi đổi mật khẩu). Gửi kèm `Authorization: Bearer <token>`; token nạp user vào phiên nên **gọi được cả API web** dưới đây.

## 5.2 API web (nhóm chính, ~180 route)

| Tiền tố | Nội dung |
|---|---|
| `/wms/api/products`, `/products/check-duplicate`, `/products/duplicates`, `/products/export`, import | Danh mục vật tư, kiểm tra trùng |
| `/wms/api/movements/*`, `/movements/export`, `/movement-lines/<id>/quantity` | Phiếu nhập/xuất, nhận/từ chối điều chuyển, sửa số lượng dòng |
| `/wms/api/workorders/*`, `/wo-material/*` | WO kỹ thuật, nghiệm thu, điều chuyển vật tư |
| `/wms/api/po*`, `/pr*`, `/grn*`, `/invoice*`, `/payment`, `/supplier-return*` | Mua hàng |
| `/wms/labels`, `/wms/s/<serial>`, `/wms/api/labels/count` | Trang in tem QR; trang thông tin thiết bị khi quét QR; đếm số tem theo tham số |
| `/wms/api/stocktakes` … | Kiểm kê: `GET` danh sách, `POST` lập; `/<id>` chi tiết; `/<id>/lines` (PUT số đếm/lý do), `/fill-book`, `/add-product`, `/scan`, `/serials/<sid>` (DELETE), `/submit`, `/approve`, `/reject`, `/cancel`, `/export`; `/warehouses`, `/products` |
| `/wms/api/misa/*` | `preview`, `export` (`type=mua_hang\|xuat_kho\|kiem_ke\|chuyen_kho`, `from`, `to`, `only_new`, `mark`), `unmark`, `settings`, `map` (GET/POST), `map/export`, `map/import` |
| `/wms/api/costing/*` | `settings` (GET/POST `method`), `nxt?ym=`, `profit?from=&to=&group=wo\|customer\|month\|sales`, `opening/template`, `opening/import`, `opening/<ym>` (DELETE); thêm `xlsx=1` để tải Excel |
| `/crm/api/*` | Khách hàng, báo giá, hợp đồng, WO kinh doanh, danh mục dịch vụ, `analytics` |
| `/crm/api/customers/<id>/legal` | GET hồ sơ pháp nhân + Bên A/lắp đặt dự kiến; PUT lưu hồ sơ |
| `/crm/api/contracts/next-no` | Gợi ý số hợp đồng kế tiếp |
| `/crm/api/contracts/<id>/renew`, `/renewals` | Gia hạn (POST `months` hoặc `new_end_date`, `notes`); lịch sử gia hạn |
| `/crm/api/contracts/<id>/bundle-appendix` | POST: tạo Phụ lục 01 kèm hợp đồng viễn thông (Nháp), chuyển bảng giá/thiết bị sang |
| `/crm/contracts/<id>/addendum` | POST `{contract_no?}`: phụ lục điều chỉnh (HĐ gốc hiệu lực/hết hạn; số trống = tự đánh) |
| `/crm/api/customers/<id>/channels` | Kênh 2 đầu của KH (`?contract_id=`, `?site_id=`, `?active=1`) kèm báo giá, hợp đồng, WO |
| `/crm/api/service-groups/two-endpoints` | Danh sách nhóm dịch vụ kênh 2 đầu |
| `/wms/settings` | Trang Cấu hình chung (admin): `?tab=banks` / `?tab=fx` |
| `/wms/settings?tab=company\|lang\|forms\|smtp` | Các thẻ Cấu hình chung mới (admin) |
| `/wms/api/site/company` · `/wms/api/site/logo` | POST thông tin công ty; POST (multipart `file`) / DELETE logo. `/brand/logo` trả logo công khai |
| `/wms/api/site/languages` · `/<code>` · `/wms/api/site/strings` | Thêm ngôn ngữ; PUT `{active}` / `{is_default}`; POST `{items:[{k,lang,text}]}` bản dịch portal |
| `/wms/api/site/forms` · `/<id>` · `/<id>/history` · `/wms/forms/<id>/download` | Tải lên biểu mẫu (`replace_id` = phiên bản mới); ẩn/sửa; lịch sử; tải về (mọi người đăng nhập). Trang `/wms/forms` |
| `/wms/api/site/system-templates/<key>` | GET tải / POST thay mẫu Word hệ thống (`contract_vi`, `contract_bilingual`, `appendix_bilingual`) |
| `/wms/api/site/smtp` · `/smtp/test` | Lưu cấu hình SMTP; gửi email thử `{to}` |
| `/portal` · `/portal/register` · `/portal/login` · `/portal/verify/<token>` · `/portal/forgot` · `/portal/reset/<token>` · `/portal/profile` · `/portal/lang/<code>` | Portal khách hàng (HTML, form POST có `_csrf`) |
| `/portal/requests` · `/portal/requests/new?type=` · `/portal/requests/<id>` · `/<id>/attachment` · `/portal/contracts` · `/portal/tickets` | Yêu cầu của khách (chỉ của mình), hợp đồng / ticket khi đã liên kết KH |
| `/crm/portal-requests` · `?tab=users` | Trang nhân viên: yêu cầu, tài khoản khách |
| `/crm/api/portal-requests/<id>` | POST `{status, assigned_to, reply}` — trả lời gửi email cho khách |
| `/crm/api/portal-requests/<id>/convert` | POST `{to: lead\|ticket}` |
| `/crm/api/portal-users/<id>` | POST `{customer_code\|customer_id, active, verify, unlock}` (Quản lý KD/BGĐ/Quản trị) |
| `/wms/api/banks` | GET danh mục ngân hàng đang dùng (mọi người đăng nhập); POST thêm, PUT `/<id>` sửa / `{active}`, DELETE (admin) |
| `/wms/api/fx` | GET tỷ giá USD đang áp dụng `{rate, raw, type, source, time, adjust}` |
| `/wms/api/fx/settings` | POST cấu hình tỷ giá (admin) |
| `/wms/api/fx/update` | POST tải tỷ giá Vietcombank ngay (admin); lỗi mạng → 502 |
| `/wms/api/fx/manual` | POST nhập tỷ giá thủ công `{buy_cash, buy_transfer, sell, note}` (admin) |
| `/crm/api/quotations/<id>/currency` | PUT `{currency: VND\|USD, fx_rate?}` — chỉ báo giá Nháp; `fx_rate` riêng chỉ Quản lý KD/BGĐ |
| `/wms/api/resolve-codes` | POST `{codes:[...]}` → `{mã: {type, id, url}}` — đổi mã chứng từ / mã KH / tên KH (duy nhất) hiện trên bảng thành liên kết; `url` null = mở Xem nhanh. Không tính là thao tác (không gia hạn phiên) |
| `/crm/api/customers/check-duplicate` | `?name=&tax_code=&exclude_id=` → `tax`, `names` (mã, tên, Sales) |
| `/crm/api/customers/duplicates` | Báo cáo KH nghi trùng (Quản lý KD/BGĐ); mỗi KH có `can_delete`, `refs_text` |
| `/crm/api/customers/<id>/delete-check` | Kiểm tra xóa KH: `allowed` (quyền), `can_delete`, `refs` (chứng từ đang tham chiếu), số liên hệ / địa điểm |
| `/crm/api/quotations/<id>` | DELETE: xóa báo giá **Nháp** (người tạo, Sales phụ trách KH, Quản lý KD/BGĐ); đã được tham chiếu (`quotation_id`, `quote_item_id`) → 409 |
| `/crm/api/work-orders/<id>` | DELETE: xóa WO KD **Nháp** (người tạo, Sales phụ trách, Quản lý KD/BGĐ); đã có WO kỹ thuật (`crm_wo_id`) → 409 |
| `/crm/api/contracts/<id>` | DELETE: xóa HĐ **Nháp** (+ phụ lục kèm) — người tạo, Sales phụ trách KH, Quản lý KD/BGĐ; đã có WO/ticket/thiết bị gắn HĐ → 409 |
| `/crm/api/customers/<id>` | DELETE: xóa KH **chưa có chứng từ** (Sales phụ trách KH, Quản lý KD/BGĐ/Admin); liên hệ + địa điểm xóa theo; có chứng từ → 409 kèm `refs` |
| `/ticket/api/tickets/<id>/appointments` | GET / POST lịch hẹn (dời lịch cần `reason`; `customer_requested` tạm dừng SLA) |
| `/ticket/api/appointments/<id>/status` | PUT `done` / `missed` / `cancelled` |
| `/ticket/api/appointments?date=` | Lịch hẹn trong ngày (KTV chỉ thấy của mình) |
| `/ticket/api/tickets/<id>/workorder(s)` | POST tạo WO sự cố (đang có WO mở → `need_confirm`, gửi lại kèm `confirm_multi: true`; cùng KTV đang có WO mở → chặn); GET danh sách WO + thiết bị thay thế |
| `/wms/api/workorders/<id>/incident-devices` | Thiết bị đang lắp cho KH, serial và vật tư trong kho KTV, `other_open_wos` (WO khác của ticket chưa xong) |
| `/wms/api/workorders/<id>/incident-complete` | POST hoàn tất WO sự cố (`result`, `root_cause`, `replacements[]`, `consumables[]`, `resolve_ticket`) |
| `/crm/api/translate` | POST `{items:[{kind,text}]}` → `{results:[{en,method}]}` (`memory`/`rule`/`null`) |
| `/ticket/api/*` | Ticket sự cố |
| `/tech/api/analytics` | Số liệu Dashboard kỹ thuật |
| `/api/notifications` | Thông báo trong ứng dụng |

## 5.3 API app di động (`/api/v1`, `mobile_api.py`)

| Nhóm | Endpoint |
|---|---|
| Phiên | `/auth/login`, `/me`, `/me/password`, `/ping` |
| Trang chủ & duyệt | `/home`, `/approvals`, `/notifications` (dùng `/api/notifications`) |
| Kỹ thuật | `/workorders`, `/workorders/<id>`, `/my-stock-products`, `/wo-material/<id>/serials`, `/rma` |
| Kho | `/stock`, `/serial?q=` (kèm vị trí, KTV, khách hàng, WO, lịch sử), `/serial-resolve`, `/movements` (bộ lọc giống web, `matched_lines`), `/inbound-pos`, `/subscriptions`, `/wms-report` (kèm `device_location`) |
| Kinh doanh | `/customers`, `/customers/<id>`, `/quotations`, `/quotations/<id>/items`, `/contracts`, `/contracts/<id>/files`, `/crm-workorders`, `/revenue` |
| Mua hàng | `/procurement/<kind>`, `/supplier-balance` |
| Ticket | `/tickets`, `/ticket-meta`, `/ticket-dashboard` |
| Quản trị | `/admin/<entity>`, `/admin/meta`, `/admin/audit-log` |
| Tiện ích | `/lookup/<kind>` (danh sách chọn; `contract_quotations` = báo giá đã duyệt chưa có hợp đồng), `/download-link` + `/dl` (link tải file có hạn), `/push/register`, `/push/unregister`, `/push/test` |

## 5.4 API app khách hàng (`/portal/api/v1`, `lwt/portal/api.py`)

Nằm dưới `/portal` nên mở được trên tên miền portal (`cskh.lewutech.vn`). Trả JSON `{"ok": true, …}` / `{"ok": false, "error", "code"}`;
ngày giờ dạng ISO. Header `X-Lang` chọn ngôn ngữ thông báo lỗi / bản dịch.

**Xác thực:** `POST /auth/login` → `token` (chuỗi ngẫu nhiên; máy chủ chỉ lưu SHA-256 trong `portal_tokens`, hạn 180 ngày tính từ lần dùng
cuối). Gửi `Authorization: Bearer <token>`. Token mất hiệu lực khi đăng xuất, đổi / đặt lại mật khẩu hoặc tài khoản bị khóa.
Không dùng cookie → không cần CSRF. Token app nhân viên và token khách hàng tách biệt (`mobile_api` bỏ qua đường dẫn `/portal/api/`).
Giới hạn theo IP: đăng nhập 20 lần / 10 phút; đăng ký, quên mật khẩu, gửi lại email 5 lần / giờ (HTTP 429).

| Nhóm | Endpoint |
|---|---|
| Không cần đăng nhập | `GET /config` (thương hiệu, ngôn ngữ, bản dịch, loại yêu cầu, trạng thái, dịch vụ, `email_verification`), `POST /auth/register`, `/auth/login` (`code`: `invalid` / `locked` / `not_verified`), `/auth/forgot`, `/auth/resend` |
| Tài khoản | `GET/PUT /me` (hồ sơ, `lang`), `POST /me/password` (trả token mới, các máy khác bị đăng xuất), `POST /auth/logout` (`push_token` để gỡ thiết bị) |
| Dữ liệu | `GET /home`, `GET /requests?status=`, `POST /requests` (JSON hoặc multipart, tệp ở trường `attachment`), `GET /requests/<id>` (kèm `attachment_url` ký số 30 phút, `ticket`), `POST /requests/<id>/rating`, `GET /contracts`, `GET /tickets` |
| Thông báo đẩy | `POST /push/register`, `POST /push/unregister` (bảng `portal_push_tokens`) |

Nghiệp vụ dùng chung với web qua `ctx["portal_svc"]` (portal_ext.py): đăng ký, đăng nhập, gửi yêu cầu, đánh giá… nên web và app cùng quy tắc.
Khi nhân viên trả lời / đổi trạng thái yêu cầu, `portal_ext` gọi `ctx["PORTAL_PUSH"]` → đẩy tới mọi thiết bị của khách (link `/requests/<id>`).

**Phát hành APK:** `GET /portal/app` (chuyển tới `/portal/app/android.apk` nếu có), `POST/DELETE /wms/api/portal-app` (Quản trị, tải lên / gỡ file `.apk`, lưu ở `uploads/portal-app/`).

