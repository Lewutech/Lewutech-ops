# 4. Nghiệp vụ & luồng dữ liệu

## 4.1 Kho vật tư (WMS)

### Nhóm hàng & cách theo dõi tồn
`products.group_type` → `product_groups.stock_mode` (mặc định theo chữ nhóm):

| Nhóm | stock_mode | Lưu tồn ở | Ghi chú |
|---|---|---|---|
| A | `serial` | `serial_items` (mỗi thiết bị 1 dòng, serial/MAC) | ONT, router, thiết bị… |
| B | `qty` | `stock_balance` (theo kho + lô) | Vật tư đếm được |
| C | `cable` | `cable_rolls` (mỗi cuộn: dài ban đầu / còn lại) | Cáp quang… (đơn vị m) |
| D | `subscription` | `input_subscriptions` | Thuê bao đầu vào (không phải hàng vật lý) |

### Trạng thái serial (`serial_items.status`)
`in_stock` (trong kho) → `allocated` (kho KTV giữ) → `installed` (đã lắp cho KH, kèm `subscriber_id`, `contract_id`) · `in_transit` (đang trên phiếu điều chuyển) · `recovered` (thu hồi) · `rma` (bảo hành) · `disposed` (thanh lý) · `lost` (mất — do kiểm kê).

### Phiếu kho (`stock_movements` + `movement_lines`)
| Loại | Ý nghĩa |
|---|---|
| `inbound` | Nhập kho (theo PO, thủ công, `ADJ-IN` thừa kiểm kê) |
| `outbound` + `to_warehouse_id` | **Điều chuyển** sang kho khác → trạng thái `in_transit` đến khi bên nhận *Chấp nhận* (`confirmed`) hoặc *Từ chối* (hàng hoàn về) |
| `outbound` không có kho nhận | Xuất dùng/tiêu hao/thanh lý, trả NCC (có `supplier_id`), `ADJ-OUT` thiếu kiểm kê |
| `recovery` | Thu hồi thiết bị từ khách |

Dòng phiếu: `serial_item_id` (nhóm A), `cable_roll_id` + `length_used` (nhóm C), `quantity` (nhóm B). `ref_doc` = chứng từ gốc (WO, PO, KK…).

**Tìm phiếu:** theo số phiếu, chứng từ gốc, ghi chú, **mã/tên thiết bị, serial, MAC** (`movement_filters()`); lọc loại, trạng thái, kho, khoảng ngày; phân trang 50; xuất Excel theo bộ lọc.

### Dashboard kho – vị trí thiết bị
- **Tồn Kho Tổng**: serial `in_stock` tại kho `type='central'`.
- **Đã xuất (chưa lắp)**: `allocated`/`in_transit` hoặc `in_stock` ở kho khác Kho Tổng.
- Bảng **thiết bị theo vị trí** (kho, KTV) và ô **tra cứu vị trí theo serial/MAC** (`device_location_stats()`, `serial_location_text()`).
- `/wms/stock?status=exported|central|lost|…` xem danh sách tương ứng.

### Danh mục vật tư – chống trùng
- Trùng **mã** → chặn. Trùng/gần giống **tên** (bỏ dấu, hoa/thường, khoảng trắng; difflib ≥ 0,86) → cảnh báo + gợi ý mã đã có, quản lý quyết định lưu (`force`).
- Import Excel: dòng trùng bị bỏ qua trừ khi chọn "Vẫn nhập dòng trùng tên"; nút **⚠ Kiểm tra trùng** liệt kê nhóm trùng hiện có (kèm mã, tồn, số serial).

## 4.2 Kỹ thuật – Work Order (`work_orders`)
`pending` → `in_progress` → (nghiệm thu, khai báo vật tư) → `pending_allocation` (chờ chọn serial nếu KTV có nhiều hơn số cần) → `completed` / `cancelled`.
- Vật tư dùng: `wo_materials` (`action='used'`, `status='allocated'` = đã trừ kho KTV) + `wo_material_serials`.
- Serial lắp → `installed`; vật tư số lượng trừ `stock_balance` kho KTV; cáp trừ cuộn được chọn.
- WO kỹ thuật gắn WO kinh doanh qua `work_orders.crm_wo_id`.
- Bảo hành/RMA: `rma_tickets`; thay thiết bị cho thuê bao tạo phiếu thu hồi `REC` + xuất `OUT`.

## 4.3 CRM
Khách hàng (`customers`, `customer_sites`, `contacts`) → **Báo giá** (`quotations`, `quotation_items`; `total_amount` trước VAT, `grand_total` sau VAT, VAT theo từng dòng) → **Hợp đồng** (`contracts`) → **WO kinh doanh** (`crm_work_orders`, cần duyệt) → sinh WO kỹ thuật. Doanh thu CRM = báo giá của WO KD đã duyệt, theo ngày duyệt.

**Tạo hợp đồng** (`api_add_contract`): bắt buộc `quotation_id`, báo giá thuộc `CONTRACT_QUOTE_STATUSES` = approved/sent/accepted; đã có hợp đồng chính cho báo giá → 409 kèm `contract_id`; `customer_id` lấy từ báo giá. Sau khi tạo: `party_a_json = build_party_a()` (ưu tiên `customers.legal_json` → Bên A của hợp đồng gần nhất → tên/MST/địa chỉ cơ bản), `default_install()` (liên hệ chính, site đầu tiên). Lưu hợp đồng → `save_legal_from_party_a()` ghi ngược hồ sơ pháp nhân và `learn_contract()` ghi bộ nhớ dịch. Phụ lục: Bên A dựng lại từ hồ sơ hiện tại với nền là Bên A của hợp đồng gốc. Code: `contract_ext.py`.

**Phụ lục kèm hợp đồng viễn thông** (`contracts.bundled=1`): `api_add_contract` với báo giá `telecom` gọi `create_bundled_appendix()` — tạo phụ lục số `<số HĐ>/PL01`, cùng trạng thái, rồi **chuyển** `contract_pricing_items` + `contract_equipment` sang phụ lục (mẫu phụ lục in bảng giá/thiết bị). `api_update_contract_status`: từ chối đổi trạng thái trên phụ lục kèm; đổi trạng thái hợp đồng gốc thì cập nhật cùng phụ lục kèm (cả `approved_by/at`, `signed_date`); hợp đồng viễn thông đang Nháp chưa có phụ lục kèm không được trình duyệt. Xóa hợp đồng gốc Nháp xóa kèm phụ lục; không xóa riêng phụ lục kèm. `POST /crm/api/contracts/<id>/bundle-appendix` cho hợp đồng cũ. Hàng chờ duyệt (app) bỏ phụ lục kèm.

**Ticket – hẹn lịch, WO sự cố** (`ticket_ext.py`): `ticket_appointments` (dời lịch = dòng cũ `rescheduled` + lý do; `customer_requested` → `_pause_sla`: cộng phút chờ vào `sla_resolve_due`, lưu `sla_resolve_due_orig`, `tickets.sla_paused_minutes`, không áp dụng khi đã vi phạm). `POST /ticket/api/tickets/<id>/workorder` tạo `work_orders` loại `service_types.code='suco'`, `ticket_id`, `scheduled_at`, `sla_deadline` = ngày hạn khắc phục. `POST /wms/api/workorders/<id>/incident-complete`: bắt buộc ảnh; mỗi dòng thay thế → REC (về kho KTV, serial `recovered`/`rma`) + OUT (serial mới `installed`, chép `subscriber_id`, `contract_id`, `site_id`), `rma_tickets.support_ticket_id`, `wo_replacements`; vật tư nhóm B trừ `stock_balance`; ticket → `resolved`.

**Gói Combo** (`quote_combo.py`): `quotation_items.is_combo`, `quotation_item_components` (role, name, service_group, isp, bw_domestic/intl, mpls, site_a/b, point_a/b); kiểm tra địa điểm theo `endpoint_mode` của nhóm thành phần; dòng combo bỏ kiểm tra địa điểm cấp dòng. Tạo HĐ: `combo_text()` → bandwidth/point tóm tắt. `/crm/api/customers/<id>/channels` trả cả thành phần (`component_id`); WO KD lưu `quote_component_id`.

**Portal khách hàng** (`portal_ext.py`, `portal.html`): bảng `portal_users` (mật khẩu `werkzeug` PBKDF2/scrypt có muối, token xác nhận / đặt lại lưu SHA-256, khóa 15′ sau 5 lần sai) và `portal_requests` (mã `YC-yymm-nnnn`, loại purchase/trial/incident/complaint/feedback, trạng thái new/processing/done/rejected, phản hồi, đánh giá, `ticket_id`). Phiên portal dùng khóa `pu` trong session (đổi mật khẩu → phiên cũ hết hiệu lực), CSRF token cho mọi form. Khách chỉ xem yêu cầu của mình; hợp đồng / ticket theo `customer_id` đã được nhân viên liên kết. Báo sự cố từ tài khoản đã liên kết → tự tạo ticket P3 kênh `portal`. "Tạo / liên kết KH": dò trùng MST bằng `customer_find_duplicates`, không trùng thì tạo KH `lead` + liên hệ. Email gửi qua `send_mail_async` (site_config), liên kết dùng `public_url` (Cấu hình chung › Công ty) hoặc `WMS_PUBLIC_URL`.

**Xóa bản nháp** (`draft_delete.py`): báo giá / WO KD / hợp đồng trạng thái `draft` xóa được bởi người tạo (`created_by`), Sales phụ trách (`customers.sales_user_id`, `crm_work_orders.sales_user_id`), Quản lý KD, BGĐ, Admin. Trước khi xóa dò `information_schema` các cột tham chiếu (`quotation_id`, `quote_item_id`, `crm_wo_id`, `contract_id`) — có dòng tham chiếu → 409. Báo giá xóa kèm dòng + thành phần combo; HĐ xóa kèm bảng giá, thiết bị, phụ lục kèm.

**Khách hàng trùng** (`customer_ext.py`): tạo KH — MST chuẩn hóa trùng → 409 (`duplicate: tax`); tên chuẩn hóa (bỏ loại hình DN, dấu) giống ≥ 0,88 → 409 `need_confirm`, gửi lại với `confirm_duplicate`. Sửa KH đổi sang MST đã có → 409. NV KD tạo KH: Sales phụ trách = mình, được đặt Sales hỗ trợ; Sales phụ trách chính được đổi Sales hỗ trợ cho KH của mình.

**Kết quả khảo sát**: `work_orders.survey_result/survey_note` hiển thị ở WO KT, WO KD liên kết, quick-view, app; trả kết quả → `notify` Sales phụ trách + người tạo WO KD.

**Xác nhận đã ký**: `CONTRACT_TRANSITIONS['approved']['active'] = CRM_MANAGER_ROLES + ['sales']`; NV KD phải qua `_qv_sales_ok` (KH mình phụ trách / hỗ trợ).

**Phụ lục điều chỉnh** (`/crm/contracts/<id>/addendum`): hợp đồng gốc `active` hoặc `expired`, không phải phụ lục; số trống → `addendum_no_for()` = `<số HĐ>/PLnn`.

**Địa điểm & hình thức tính cước (12/2026)** (`service_endpoints.py`): `crm_service_groups.endpoint_mode` = `none` / `single` / `two` (`two_endpoints` giữ đồng bộ = `two`); lần đầu thêm cột tự xếp theo tên (`guess_mode`: Leased Line/ILL/FTTH/Internet → single; quang trắng/P2P/MPLS/MetroWAN/truyền dẫn → two). `quotation_items.billing_type` (`monthly`/`one_time`/`prepaid`) + `prepaid_months`; `billing_of()` quyết định section hợp đồng (bỏ trống → đoán: "một lần"/đơn vị Lần → install; "trả trước"/đơn vị Gói, Năm → prepaid). `contract_pricing_items.point_a(_en)/point_b(_en)/bandwidth(_en)/months` — context Word mỗi dòng có thêm `start_point(_en)`, `end_point(_en)`, `bandwidth(_en)`, `months`; `prepaid_summary.months`. Dòng cũ chỉ có `site_address` "A: … ↔ B: …" được tách khi xuất / hiển thị.

**Kênh 2 đầu** (`service_endpoints.py`): `crm_service_groups.two_endpoints`; dòng báo giá thuộc nhóm này bắt buộc `site_a_id` ≠ `site_b_id` (địa điểm của KH báo giá), lưu kèm ảnh chụp `point_a/point_b` = "tên điểm — địa chỉ, tỉnh". PUT dòng báo giá không gửi các trường kênh/leasedline thì giữ giá trị cũ. Tạo hợp đồng: `channel_text()` → `site_address` = `A: … ↔ B: …` (+ EN: tên điểm dịch kiểu `site`, địa chỉ kiểu `address`). WO KD nhận `quote_item_id`. Các cột địa chỉ liên quan được nới lên `VARCHAR(600)`.

**Gia hạn** (`POST /crm/api/contracts/<id>/renew`): chỉ hợp đồng chính ở `active`/`expired`, người dùng phải có quyền với KH (`_qv_sales_ok`); `months` hoặc `new_end_date` (phải sau ngày hết hạn cũ); cập nhật `end_date`, `status=active`, ghi `contract_renewals`, thông báo admin/director/sales_manager.

**Dịch Việt → Anh** (`contract_i18n.py`): `translate_rule(kind, text)` theo loại (`org_name`, `person`, `title`, `address`, `bank`, `branch`, `issue_place`, `unit`, `item`, `note`, `text`) — từ điển `TERMS`/`TITLES`/`BANKS`/`UNITS`, quy tắc đảo cụm (Phí/Cước/Thuê… đặt sau), bỏ dấu tên người. Không dịch hết từ tiếng Việt → trả `None` (để trống). `translate_many()` tra `crm_translation_memory` trước; `learn()` lưu bản người dùng sửa (bỏ qua tên người và bản trùng kết quả máy).

**Loại hợp đồng** (`quotation_contract_kind()`): nhóm dịch vụ có cờ `crm_service_groups.is_telecom` (mặc định 1). Báo giá gốc có ≥ 1 dòng thuộc nhóm viễn thông (hoặc HĐ không có báo giá) → `telecom`: xuất Word từ mẫu (`docxtpl`, `templates/contract_template_vi.docx` / `_bilingual.docx`, route `/crm/contracts/<id>/export.docx`). Mọi dòng thuộc nhóm không viễn thông → `other`: không xuất mẫu, phải tải lên file tự soạn (PDF/DOC/DOCX/JPG/PNG, lưu `/opt/wms/uploads/contracts/<id>/`) trước khi chuyển khỏi Nháp. API: `POST/DELETE /crm/api/contracts/<id>/files`, tải về `/crm/contracts/<id>/files/<tên>`; app: `/api/v1/contracts/<id>/files`.

## 4.4 Ticket sự cố
`tickets` + `ticket_logs`, SLA theo mức ưu tiên (`sla_rules`, P1–P4: giờ phản hồi / giờ khắc phục), Dashboard hỗ trợ.

## 4.5 Mua hàng
**PR** (`purchase_requests`, duyệt → `converted`) → **PO** (`purchase_orders`, `po_lines`) → **Nhận hàng** (`goods_receipts`, `grn_lines`; nhận đủ PO tự đóng) → Thủ kho **Nhập kho theo PO** (phiếu `IN`, quét serial, số lô) → **Hóa đơn NCC** (`supplier_invoices`, `invoice_lines`; draft → verified → approved → partial_paid/paid) → **Thanh toán** (`supplier_payments`) → **Công nợ NCC**. Trả hàng NCC: `supplier_returns` + `return_lines` → phiếu xuất.

## 4.6 Kiểm kê & điều chỉnh tồn (`stocktake.py`)
1. **Lập phiếu KK** cho 1 kho (toàn kho hoặc theo nhóm): chốt số sổ sách (serial trong kho, SL vật tư, từng cuộn cáp). Mỗi kho chỉ 1 phiếu đang mở.
2. **Đếm**: nhập số thực tế; quét serial → *khớp* / *thừa* (đang ghi ở kho khác) / *serial mới* (chọn sản phẩm). App có quét liên tục bằng camera.
3. **Gửi duyệt**: dòng lệch bắt buộc lý do (`lost`, `damaged`, `surplus`, `data_error`, `other`); chặn nếu serial thừa đang `installed`/`rma`/`in_transit`.
4. **Duyệt** (admin/director, 1 giao dịch): sinh `ADJ-IN` (inbound) / `ADJ-OUT` (outbound), `ref_doc` = số KK. Serial thiếu → `lost` (hỏng → `disposed`), serial lệch kho → chuyển về, serial mới → tạo; chênh lệch = đếm − sổ lúc chốt, cộng/trừ vào tồn hiện tại. Trả lại → về `counting`.
5. Biên bản Excel để in ký.
6. **Tem QR** (`lwt/wms/labels.py`): QR = `<internal_url | host>/wms/s/<SERIAL>`; `serial_from_code()` tách serial khỏi đường dẫn nên `normalize_serial`, quét kiểm kê, tra serial (web + app) nhận cả QR lẫn mã vạch serial. Trang in `/wms/labels` (`serial_ids` / `movement_id` / `stocktake_id`[+`only`] / `warehouse_id`+`product_id`, tối đa 2000 tem), mã QR vẽ phía trình duyệt bằng `vendor/qrcode.js` (qrcode-generator 1.4.4, MIT). Trang thiết bị `/wms/s/<serial>` (chưa đăng nhập → đăng nhập xong quay lại).

### Yêu cầu xuất kho theo WO (`lwt/wms/stock_requests.py`)
Bảng `stock_requests` (YC-yymm-nnnn; `pending → partial → issued`, hoặc `rejected / closed / cancelled`), `stock_request_lines` (product_id, quantity, issued_qty), `stock_request_movements`, `wo_stock_request_skips` (WO bấm Bỏ qua). `api_outbound` nhận `stock_request_id` → `apply_issue()` cộng `issued_qty` theo mã (serial = số serial, cáp = số mét, vật tư = số lượng) trong cùng giao dịch. Trang `/wms/stock-requests`; mở form xuất điền sẵn bằng `/wms/movements?stock_request=<id>`.
**WO kinh doanh không duyệt (12/2026):** `api_add_crm_wo` tạo `status='approved'` (hiển thị *Chờ bắt đầu*, `approved_by` = người tạo); `wo_flow_ensure` chuyển WO `draft / pending_approval` cũ sang `approved`; API đổi trạng thái chỉ nhận `approved / in_progress / completed / cancelled`.

### WO kỹ thuật tự sinh & happy call (`lwt/tech/wo_flow.py`)
Loại WO kỹ thuật tự sinh: `resolve_service_type()` — `crm_service_groups.tech_service_type_id` → `service_types.code` = mã nhóm (chữ thường) → `service_types.name` = tên nhóm → tạo mới; ghi lại vào `tech_service_type_id` (bỏ cách cũ `name LIKE` rồi lấy loại đầu tiên). `repair_service_types()` (khởi động + khi đổi ánh xạ) sửa WO tự sinh lệch loại chưa có `wo_materials`. KTV của WO tự sinh chỉ lấy khi người tạo thuộc `TECH_ASSIGN_ROLES`.
Happy call: cột `work_orders.happy_call_status` (`pending / done / unreachable`), `happy_call_result` (`satisfied / unsatisfied / unreachable`), `happy_call_at/by`, `closed_at`; bảng `wo_happy_calls` (mỗi lần gọi). `require_happy_call()` khi nghiệm thu WO triển khai / hoàn tất WO sự cố; `status`, `nghiem_thu_at`, `completed_at` không đổi nên KPI, giá vốn, MISA không đổi. API `POST /tech/api/happy-calls/<wo_id>`; trang `/tech/happy-calls`.

### Thuê bao (`lwt/crm/subscribers.py`)
Bảng `subscribers` (1 dòng / kênh dịch vụ, `crm_wo_id` duy nhất) + `subscriber_events` (lịch sử). `sync_from_crm_wos()` tạo thuê bao cho WO kinh doanh có WO kỹ thuật (`wms_wo_id` / `work_orders.crm_wo_id`) **đã nghiệm thu** (`nghiem_thu_at`), loại dịch vụ khác `khaosat` / `suco`, và dòng báo giá `billing_type='monthly'` (hoặc không có báo giá); `activated_at` = ngày nghiệm thu; cước tháng = `unit_price × quantity × (1 − discount_pct)`. `cleanup_unqualified()` (1 lần / tiến trình + trước khi lập kỳ cước) xóa thuê bao tự tạo theo quy tắc cũ không đủ điều kiện nếu chưa có cước đã xác nhận, và chỉnh ngày đấu nối của thuê bao tự tạo chưa sửa. Lập kỳ cước chỉ lấy `billing_type='monthly'`, `activated_at` có giá trị, khác `pending`. Trạng thái `pending / active / blocked_1 / blocked_2 / suspended / terminated`, chuyển qua `change_status()` (`ctx["subscriber_change_status"]`, dùng lại cho gợi ý chặn do nợ cước).

### Cước & công nợ khách hàng (`lwt/crm/billing.py`)
`sub_charges` (kỳ cước `period` = ngày 1 tháng; `kind` monthly / prepaid / promo / adjust / one_time; `status` draft → confirmed; tiền làm tròn đồng) và `customer_payments` (`contract_id` NULL = trả chung; hủy bằng `voided`). `charge_for()` tính cước theo ngày / trả trước / tạm ngưng; `allocate()` phân bổ FIFO (thanh toán gắn HĐ trước, chỉ trong HĐ; thanh toán chung cho mọi cước). Giải trình: Nợ cuối kỳ = đầu kỳ − trả + (cước + KM + điều chỉnh); "tiền khách trả" của HĐ / thuê bao là phần phân bổ của các thanh toán có ngày trong tháng. Hạn thanh toán `bill_due_days`, gợi ý chặn `bill_block_days` (app_settings); chặn qua `subscriber_change_status()`.

### Thiết bị & vật tư đã triển khai theo khách hàng (`lwt/crm/deployed.py`)
WO kỹ thuật của khách hàng = `work_orders.crm_wo_id → crm_work_orders.customer_id` (triển khai) hoặc `work_orders.ticket_id → tickets.customer_id` (ứng cứu). Danh mục gồm `wo_materials` (+ `wo_material_serials`), `wo_replacements` (thiết bị thay thế / thu hồi), và serial `installed` theo số HĐ của khách hàng không gắn WO nào. Trước đây chỉ lấy serial có `contract_id` = số HĐ và vật tư WO triển khai có hợp đồng, nên thiết bị / vật tư WO sự cố (nhất là ticket không gắn HĐ) không hiện. API `/crm/api/customers/<id>/deployed` (+ `/export`).

## 4.7 Giá vốn & lợi nhuận (`costing.py`)
- **Phương pháp** (cấu hình): *Bình quân cuối kỳ (tháng)* — mặc định, giống MISA; *Bình quân tức thời*.
- Nhập có giá = dòng hóa đơn NCC (ngày hóa đơn). Thu hồi, `ADJ-IN` nhập theo đơn giá bình quân. Xuất = vật tư WO đã nghiệm thu + phiếu xuất không có kho nhận. Điều chuyển nội bộ và nhóm D không ảnh hưởng. Tính toàn công ty theo mặt hàng.
- **Tồn đầu kỳ** (`cost_opening`): nhập từ báo cáo *Tổng hợp tồn kho* của MISA; từ tháng đó trở đi WMS tự tính.
- Báo cáo **Nhập–xuất–tồn theo giá trị** (đối chiếu MISA) và **Lợi nhuận gộp** theo WO KD / khách hàng / tháng / NV KD: doanh thu = báo giá trước VAT của WO KD đã duyệt; giá vốn = vật tư các WO kỹ thuật gắn với WO KD. Chưa gồm nhân công/chi phí khác; dịch vụ thu phí định kỳ đang tính một lần.

## 4.8 Kết nối MISA SME (`misa.py`)
Xuất Excel theo khoảng ngày để kế toán dùng **Nhập từ Excel** của MISA:

| Loại | Nguồn | Hạch toán mặc định |
|---|---|---|
| Chứng từ mua hàng | Hóa đơn NCC (trừ nháp/hủy) | Nợ TK kho / Có 331; thuế 1331 |
| Phiếu xuất kho | Vật tư WO đã nghiệm thu, phiếu xuất tiêu hao | Nợ 632 / Có TK kho; đơn giá để trống (MISA tự tính) |
| Điều chỉnh kiểm kê | Phiếu KK đã duyệt | Thừa: Nợ kho / Có 3381 (đơn giá BQ); thiếu: Nợ 1381, hỏng Nợ 811 |
| Chuyển kho | Điều chuyển đã nhận giữa 2 kho có mã kho MISA khác nhau | — |

- Ghép mã vật tư/NCC (`misa_map`; trống = dùng mã WMS), TK kho + mã kho MISA theo nhóm hàng hoặc theo kho (kho KTV theo kho cha). Serial → cột **Mã quy cách**.
- Đánh dấu chứng từ đã xuất (`misa_exports`) để không nhập trùng.
- Lần đầu nhập vào MISA cần kiểm tra bước **Ghép dữ liệu**; khi có tệp mẫu MISA có thể đặt tên cột trùng hẳn.
