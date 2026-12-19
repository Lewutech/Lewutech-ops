# 3. Phân quyền

## 3.1 Vai trò (cột `users.role`)

| Mã | Tên | Module mặc định (`ROLE_MODULES`) |
|---|---|---|
| `admin` | Quản trị | wms, crm, ticket, procurement — riêng khu Hệ thống (người dùng, activity log, thuế, import user) chỉ admin |
| `director` | Ban Giám đốc | wms, crm, ticket, procurement — toàn quyền nghiệp vụ (`is_super()`) |
| `sales` | Kinh doanh | wms, crm |
| `sales_manager` | Quản lý KD | wms, crm |
| `warehouse_central` | Thủ kho tổng | wms, procurement; xem danh mục CRM (dịch vụ, nhóm DV, mã tỉnh) |
| `warehouse_branch` | Thủ kho chi nhánh | wms (giới hạn kho được gán + kho con) |
| `coordinator` | Điều phối | wms, ticket |
| `technician` | Kỹ thuật viên | wms, ticket (kho cá nhân, WO của mình) |
| `team_leader` | Trưởng nhóm KT | wms, ticket (kho đội + kho con của KTV) |
| `noc` / `rma` | NOC / RMA | wms, ticket |
| `accountant` | Kế toán | wms, crm, procurement; trang Kế toán |
| `viewer` | Chỉ xem | wms, crm, ticket — **chỉ đọc** (`READONLY_ROLES`) |

Có thể **ghi đè module theo từng người dùng** (`users.module_access`) — khi đã ghi đè thì chỉ dùng đúng danh sách đó (`has_module()`).

**Module `ticket` = Chăm sóc khách hàng** (12/2026): Dashboard CSKH, Ticket sự cố, Happy call. **Cấu hình phân quyền** (`lwt/system/permissions.py`, Cấu hình chung › 🛡 Phân quyền): `app_settings.perm_role_modules` (JSON vai trò → module, ghi đè `ROLE_MODULES`; `has_module()` đọc qua `perm_role_modules()`, cache 30 s) và `app_settings.perm_cskh` (JSON chức năng → vai trò). Chức năng: `ticket_create`, `ticket_assign`, `ticket_process`, `ticket_wo`, `ticket_close`, `ticket_escalate`, `happy_call`, `happy_call_close`; kiểm tra bằng `cskh_can(func)` (admin luôn đúng; cần module `ticket`; vai trò chỉ xem bị chặn). Mặc định: 6 chức năng ticket = mọi vai trò có module; happy call = director, coordinator, noc, team_leader; đóng không liên hệ được = director, coordinator, team_leader. Template nhận `cskh` (dict chức năng → bool) qua `base_ctx()`.

## 3.2 Phạm vi kho

- `technician`/`noc`/`rma`: chỉ kho cá nhân (`users.warehouse_id`).
- `team_leader`, `warehouse_branch`: kho được gán + mọi kho con (`warehouses.parent_id`) — hàm `get_team_leader_warehouse_ids()`.
- Còn lại: mọi kho.
- Điều chuyển chỉ cho phép giữa **kho cha ↔ kho con trực tiếp**.

## 3.3 Quyền theo chức năng

| Chức năng | Ai được làm |
|---|---|
| Sửa số lượng dòng phiếu đã lập (✏) | `LINE_FIX_ROLES` = admin, director, warehouse_central |
| Gán KTV cho WO | `TECH_ASSIGN_ROLES` = admin, director, team_leader, coordinator |
| Cài đặt CRM | `CRM_SETTINGS_ROLES` = admin, director, sales_manager |
| Danh mục CRM (dịch vụ, nhóm DV, mã tỉnh) | admin, director, sales_manager + `warehouse_central` (`can_crm_catalog()`) |
| Quản lý CRM (xem toàn bộ) | `CRM_MANAGER_ROLES` = admin, director, team_leader, sales_manager |
| Duyệt hợp đồng | `CRM_MANAGER_ROLES` |
| Xác nhận hợp đồng đã ký | `CRM_MANAGER_ROLES` + `sales` (chỉ KH mình phụ trách / hỗ trợ — `_qv_sales_ok`) |
| Kiểm kê: lập & đếm | admin, director, warehouse_central (mọi kho); warehouse_branch, team_leader (kho mình) |
| Kiểm kê: duyệt / trả lại | admin, director |
| Kiểm kê: xem | + accountant |
| Kết nối MISA, Giá vốn & lợi nhuận | admin, director, accountant |
| Mua hàng (PR/PO/nhận hàng/hóa đơn/công nợ) | người có module `procurement` (`procurement_role_ok()`) |

App di động dùng chung phân quyền (token nạp đúng role/kho/module vào phiên); menu và tab app tự ẩn theo vai trò.
