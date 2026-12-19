# -*- coding: utf-8 -*-
"""Danh mục thiết bị & vật tư đã triển khai cho một khách hàng.

Nguồn (mọi WO kỹ thuật của khách hàng):
  - WO triển khai mới: work_orders.crm_wo_id → crm_work_orders.customer_id
  - WO ứng cứu sự cố:  work_orders.ticket_id → tickets.customer_id
Gồm:
  - wo_materials (+ wo_material_serials): thiết bị / vật tư / cáp khai khi nghiệm thu,
    khi hoàn tất xử lý sự cố, và phần Admin bổ sung sau.
  - wo_replacements: thiết bị thay thế khi xử lý sự cố (thiết bị cũ thu hồi / RMA).
  - Thiết bị đang lắp theo số HĐ của khách hàng nhưng không gắn WO nào (dữ liệu cũ).

Trước đây trang khách hàng chỉ lấy serial có contract_id = số HĐ của khách hàng
và vật tư của WO triển khai có hợp đồng — nên thiết bị / vật tư của WO sự cố
(ticket không gắn HĐ, vật tư, cáp, thiết bị thay thế) không hiện.
"""
from flask import jsonify, redirect, session

KIND_LABEL = {"install": "Triển khai mới", "incident": "Ứng cứu sự cố", "other": "Khác"}
GROUP_ACTION = {"A": "Lắp đặt", "B": "Vật tư", "C": "Cáp", "D": "Dịch vụ / thuê bao"}


def init(app, ctx):
    H = ctx.__getitem__

    def _wo_set_sql():
        return """FROM work_orders wo
            LEFT JOIN crm_work_orders cw ON wo.crm_wo_id=cw.id
            LEFT JOIN contracts ct ON cw.contract_id=ct.id
            LEFT JOIN tickets t ON wo.ticket_id=t.id
            LEFT JOIN contracts ctt ON t.contract_id=ctt.id
            LEFT JOIN users u ON wo.technician_user_id=u.id"""

    WO_COLS = """wo.id AS wo_id, wo.wo_code, wo.status AS wo_status,
        CASE WHEN wo.ticket_id IS NOT NULL THEN 'incident' ELSE 'install' END AS kind,
        t.id AS ticket_id, t.ticket_no, COALESCE(ct.contract_no, ctt.contract_no) AS wo_contract_no,
        COALESCE(wo.completed_at, wo.nghiem_thu_at, wo.created_at) AS done_at, u.full_name AS technician_name"""

    def deployed_items(cur, cid):
        """→ list dict, mới nhất trước. Mỗi thiết bị serial 1 dòng; vật tư / cáp 1 dòng / lần khai."""
        out, seen_serials = [], set()
        cur.execute(f"""SELECT {WO_COLS}, wm.id AS wm_id, wm.quantity, wm.length_used, wm.status AS wm_status,
                p.id AS product_id, p.code AS product_code, p.name AS product_name, p.group_type, p.uom,
                si.id AS serial_id, si.serial, si.mac, si.subscriber_id, si.status AS serial_status, si.contract_id AS serial_contract
            {_wo_set_sql()}
            JOIN wo_materials wm ON wm.wo_id=wo.id
            JOIN products p ON wm.product_id=p.id
            LEFT JOIN wo_material_serials wms ON wms.wo_material_id=wm.id
            LEFT JOIN serial_items si ON si.id=COALESCE(wms.serial_item_id, wm.serial_item_id)
            WHERE cw.customer_id=%s OR t.customer_id=%s
            ORDER BY done_at DESC, wo.id DESC, wm.id""", (cid, cid))
        dup = set()
        for r in cur.fetchall():
            g = r["group_type"]
            if (r["wm_id"], r["serial_id"]) in dup: continue    # serial gắn trùng vào 1 dòng vật tư
            dup.add((r["wm_id"], r["serial_id"]))
            if r["serial_id"]:
                seen_serials.add(r["serial_id"])
                r["quantity"], r["length_used"] = 1, None
                act = "Lắp thêm" if r["kind"] == "incident" else "Lắp đặt"
            else:
                act = GROUP_ACTION.get(g, "Vật tư")
            r.update(source="material", action=act, replaced_serial=None,
                     contract_no=r["serial_contract"] or r["wo_contract_no"])
            r["state"] = _state(r)
            out.append(r)
        # Thiết bị thay thế khi xử lý sự cố
        try:
            cur.execute(f"""SELECT {WO_COLS}, rp.id AS rp_id, rp.rma_id,
                    p.id AS product_id, p.code AS product_code, p.name AS product_name, p.group_type, p.uom,
                    ns.id AS serial_id, ns.serial, ns.mac, ns.subscriber_id, ns.status AS serial_status, ns.contract_id AS serial_contract,
                    os.serial AS replaced_serial, os.status AS replaced_status
                {_wo_set_sql()}
                JOIN wo_replacements rp ON rp.wo_id=wo.id
                JOIN serial_items os ON rp.old_serial_id=os.id
                LEFT JOIN serial_items ns ON rp.new_serial_id=ns.id
                JOIN products p ON p.id=COALESCE(ns.product_id, os.product_id)
                WHERE cw.customer_id=%s OR t.customer_id=%s
                ORDER BY done_at DESC, rp.id DESC""", (cid, cid))
            reps = cur.fetchall()
        except Exception:
            reps = []
        for r in reps:
            if r["serial_id"]:
                seen_serials.add(r["serial_id"])
                act = "Thay thế"
            else:   # chỉ thu hồi, không lắp thiết bị mới
                r.update(serial=r["replaced_serial"], serial_status=r["replaced_status"], replaced_serial=None)
                act = "Thu hồi"
            r.update(source="replacement", action=act, quantity=1, length_used=None, wm_status="allocated",
                     contract_no=r["serial_contract"] or r["wo_contract_no"])
            r["state"] = _state(r)
            out.append(r)
        # Thiết bị đang lắp theo HĐ của khách hàng nhưng không gắn WO nào (dữ liệu cũ / nhập tay)
        cur.execute("""SELECT si.id AS serial_id, si.serial, si.mac, si.subscriber_id, si.status AS serial_status,
                si.contract_id AS contract_no, si.updated_at AS done_at,
                p.id AS product_id, p.code AS product_code, p.name AS product_name, p.group_type, p.uom,
                u.full_name AS technician_name
            FROM serial_items si JOIN products p ON si.product_id=p.id
            LEFT JOIN users u ON si.technician_user_id=u.id
            WHERE si.status='installed' AND si.contract_id IN (SELECT contract_no FROM contracts WHERE customer_id=%s)
            ORDER BY si.updated_at DESC""", (cid,))
        for r in cur.fetchall():
            if r["serial_id"] in seen_serials: continue
            r.update(source="serial", kind="other", action="Lắp đặt", wo_id=None, wo_code=None, ticket_id=None, ticket_no=None,
                     quantity=1, length_used=None, wm_status="allocated", replaced_serial=None)
            r["state"] = _state(r)
            out.append(r)
        out.sort(key=lambda r: (r.get("done_at") is not None, r.get("done_at")), reverse=True)
        for r in out:
            r["kind_label"] = KIND_LABEL.get(r["kind"], "")
        return out

    def _state(r):
        """(nhãn, màu) trạng thái hiện tại của dòng."""
        if r.get("serial_id") or r.get("serial"):
            st = r.get("serial_status")
            if st == "installed": return ("Đang sử dụng", "green")
            return (H("VN_STATUS").get(st, st or "—"), "amber")
        if r.get("wm_status") == "declared":
            return ("Chờ điều chuyển serial" if r.get("group_type") == "A" else "Chờ xuất kho", "amber")
        return ("Đã xuất kho", "green")

    def summary(items):
        dev = [r for r in items if r.get("serial_id")]
        return {
            "devices_in_use": sum(1 for r in dev if r.get("serial_status") == "installed"),
            "devices_total": len(dev),
            "materials": sum(1 for r in items if not r.get("serial_id") and r.get("group_type") in ("B", "D")),
            "cable_m": sum(float(r.get("length_used") or 0) for r in items if r.get("group_type") == "C"),
            "wos": len({r["wo_id"] for r in items if r.get("wo_id")}),
            "incident": sum(1 for r in items if r["kind"] == "incident"),
        }

    ctx["customer_deployed_items"] = deployed_items
    ctx["customer_deployed_summary"] = summary

    def _can_view(cur, cid):
        if not H("logged_in")(): return False
        cur.execute("SELECT sales_user_id, backup_sales_user_id FROM customers WHERE id=%s", (cid,))
        cu = cur.fetchone()
        if not cu: return False
        if H("get_role")() == "sales" and session.get("user_id") not in (cu["sales_user_id"], cu["backup_sales_user_id"]):
            return False
        return True

    def _qty(r):
        if r.get("group_type") == "C" and r.get("length_used"):
            return f"{float(r['length_used']):g} m"
        q = float(r.get("quantity") or 0)
        return f"{q:g} {r.get('uom') or ''}".strip()

    @app.route("/crm/api/customers/<int:cid>/deployed")
    def api_customer_deployed(cid):
        c = H("get_db")(); cur = c.cursor(dictionary=True)
        try:
            if not _can_view(cur, cid): return jsonify({"ok": False, "error": "Không có quyền"}), 403
            items = deployed_items(cur, cid)
        finally:
            cur.close(); c.close()
        keep = ("kind", "kind_label", "action", "wo_id", "wo_code", "ticket_id", "ticket_no", "contract_no", "product_code",
                "product_name", "group_type", "serial", "mac", "subscriber_id", "replaced_serial", "technician_name")
        rows = []
        for r in items:
            d = {k: r.get(k) for k in keep}
            d.update(qty=_qty(r), state=r["state"][0], done_at=r["done_at"].strftime("%d/%m/%Y") if r.get("done_at") else None)
            rows.append(d)
        return jsonify({"ok": True, "items": rows, "summary": summary(items)})

    @app.route("/crm/api/customers/<int:cid>/deployed/export")
    def api_customer_deployed_export(cid):
        c = H("get_db")(); cur = c.cursor(dictionary=True)
        try:
            if not _can_view(cur, cid): return redirect("/crm/customers")
            cur.execute("SELECT code, name FROM customers WHERE id=%s", (cid,))
            cu = cur.fetchone() or {}
            items = deployed_items(cur, cid)
        finally:
            cur.close(); c.close()
        return H("export_xlsx_response")("Thiết bị & vật tư", [
            ("Ngày", lambda r: r["done_at"].strftime("%d/%m/%Y") if r.get("done_at") else ""),
            ("Loại", "kind_label"), ("Thao tác", "action"),
            ("Số WO", "wo_code"), ("Ticket", "ticket_no"), ("Số HĐ", "contract_no"),
            ("Mã SP", "product_code"), ("Thiết bị / vật tư", "product_name"), ("Nhóm", "group_type"),
            ("Serial", "serial"), ("MAC", "mac"), ("Thay cho serial", "replaced_serial"),
            ("Số lượng", _qty), ("Mã thuê bao", "subscriber_id"),
            ("KTV", "technician_name"), ("Trạng thái", lambda r: r["state"][0]),
        ], items, f"thiet_bi_vat_tu_{(cu.get('code') or cid)}.xlsx")
