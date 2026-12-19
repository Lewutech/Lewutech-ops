# 6. Cơ sở dữ liệu

Database `wms` (MySQL/MariaDB, `utf8mb4`). Repo không chứa `schema.sql` (file nằm trên VPS, bị `.gitignore`); các bảng mới do module tự tạo.

## 6.1 Bảng theo nhóm

| Nhóm | Bảng |
|---|---|
| Người dùng & hệ thống | `users`, `audit_log`, `notifications`, `mobile_push_tokens`*, `mobile_activity`* (thời điểm thao tác cuối theo token app), `tax_rates` |
| Danh mục kho | `warehouses` (`type`: central/branch/mobile…, `parent_id`, `owner_user_id`), `warehouse_types`, `products`, `product_groups` (`stock_mode`), `product_categories`, `units_of_measure`, `suppliers` |
| Tồn kho | `serial_items`, `stock_balance`, `cable_rolls`, `input_subscriptions` |
| Phiếu kho | `stock_movements`, `movement_lines`, `movement_attachments` |
| Kỹ thuật | `work_orders`, `wo_materials`, `wo_material_serials`, `wo_attachments`, `wo_reschedules`, `rma_tickets`, `service_types` |
| Mua hàng | `purchase_requests`, `pr_lines`, `purchase_orders`, `po_lines`, `goods_receipts`, `grn_lines`, `supplier_invoices`, `invoice_lines`, `supplier_payments`, `supplier_returns`, `return_lines` |
| CRM | `customers`, `customer_sites`, `contacts`, `quotations`, `quotation_items`, `contracts`, `contract_pricing_items`, `contract_equipment`, `crm_work_orders`, `crm_services`, `crm_service_groups`, `crm_province_codes`, `contract_renewals`\*, `crm_translation_memory`\* |
| Ticket | `tickets`, `ticket_logs`, `sla_rules` |
| Kiểm kê* | `stocktakes`, `stocktake_lines`, `stocktake_serials` |
| MISA* | `misa_settings`, `misa_map` (entity: product/supplier/warehouse/group), `misa_exports` |
| Giá vốn* | `cost_settings` (`method`), `cost_opening` (tồn đầu kỳ theo tháng) |
| Cấu hình chung* | `app_settings` (k/v: `fx_source`, `fx_rate_type`, `fx_auto`, `fx_interval_hours`, `fx_adjust`, `fx_url`), `banks` (danh mục ngân hàng, SWIFT), `exchange_rates` (lịch sử tỷ giá: `buy_cash`, `buy_transfer`, `sell`, `source` vcb/manual); `quotations` thêm `currency`, `fx_rate`, `fx_date`, `fx_source` |
| Portal khách hàng* | `portal_users` (email, password_hash, hồ sơ, `customer_id`, xác nhận email, token đặt lại, khóa đăng nhập sai), `portal_requests` (code, type, status, nội dung, tệp `uploads/portal/`, phản hồi, đánh giá, `ticket_id`); app khách hàng: `portal_tokens` (token_hash SHA-256, pw_v, device, last_used, expires_at), `portal_push_tokens` (FCM token, platform, app_version) |
| Nhận diện, ngôn ngữ, biểu mẫu* | `app_settings` thêm `company_*`, `smtp_*` (`smtp_password_enc` mã hóa Fernet theo `secret_key`); `i18n_languages` (code, name, active, is_default), `i18n_strings` (k, lang, text — chuỗi portal); `doc_forms` (category, name, lang, file_name, version, group_id, is_current, active). Tệp: `uploads/branding/logo.*`, `uploads/forms/` |

\* Tự tạo bằng `CREATE TABLE IF NOT EXISTS` ở lần dùng đầu tiên.

## 6.2 Thay đổi lược đồ tự động
- `crm_service_groups.is_telecom` — tự thêm cột nếu thiếu.
- `customers.legal_json` (TEXT, JSON hồ sơ pháp nhân VI/EN) — tự thêm cột nếu thiếu.
- `crm_service_groups.endpoint_mode` (`none`/`single`/`two`); `quotation_items.billing_type`, `prepaid_months`; `contract_pricing_items.point_a`, `point_a_en`, `point_b`, `point_b_en`, `bandwidth`, `bandwidth_en`, `months` (12/2026).
- `ticket_appointments`, `wo_replacements`; `work_orders.ticket_id`, `incident_result`, `scheduled_at`; `tickets.sla_paused_minutes`, `sla_resolve_due_orig`; `rma_tickets.support_ticket_id`; `service_types` thêm `suco` (Xử lý sự cố).
- `quotation_items.is_combo`, `quotation_item_components`; `crm_work_orders.quote_component_id`; `contract_pricing_items.bandwidth(_en)` nới `VARCHAR(600)`.
- `contracts.bundled` (TINYINT, 1 = Phụ lục 01 kèm hợp đồng viễn thông).
- `crm_service_groups.two_endpoints` (TINYINT; lần đầu tự bật cho nhóm có tên/mã kiểu kênh); `quotation_items.site_a_id`, `site_b_id`, `point_a`, `point_b`; `crm_work_orders.quote_item_id`.
- Nới `contract_pricing_items.site_address(_en)`, `crm_work_orders.install_address`, `work_orders.address` lên `VARCHAR(600)` (địa chỉ 2 đầu kênh).
- `contract_renewals(contract_id, old_end_date, new_end_date, months, notes, created_by, created_at)` — lịch sử gia hạn.
- `crm_translation_memory(kind, vi_key, vi, en, hits, updated_by, updated_at)`, khóa `(kind, vi_key)` — bộ nhớ dịch tự học.
- `serial_items.status` — nếu là ENUM chưa có `lost`, lần duyệt kiểm kê đầu tiên tự bổ sung (giữ nguyên NULL/DEFAULT); không được thì dùng `disposed`.

## 6.3 Lưu ý
- Giờ: Python và phiên MySQL dùng +07:00; dữ liệu trước 11/2026 đã/đang chuyển bằng `tools/fix_timezone.py`.
- Tránh JOIN chuỗi giữa bảng cũ và bảng tự tạo (collation có thể khác nhau) — module mới ghép dữ liệu trong Python.
