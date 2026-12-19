# -*- coding: utf-8 -*-
"""Tem QR cho thiết bị có serial (12/2026).

Mã QR = liên kết  <web nội bộ>/wms/s/<SERIAL>
  * App / máy quét gửi nguyên chuỗi → serial_from_code() (app.py) lấy ra serial, nên quét tem khi kiểm kê,
    nhập / xuất, tra cứu đều dùng được ngay (không cần cập nhật app).
  * Quét bằng camera điện thoại thường → mở trang thông tin thiết bị (cần đăng nhập).
Web nội bộ: Cấu hình chung › Công ty & logo › "Địa chỉ web nội bộ (dùng cho tem QR thiết bị)"; trống = địa chỉ đang mở.

Trang in /wms/labels (chọn khổ khi in: tem nhiệt 40×30 mm, hoặc A4 nhiều tem) nhận một trong các nguồn:
  ?serial_ids=1,2,3            từng thiết bị
  ?movement_id=ID              serial của phiếu nhập / xuất (in ngay sau khi nhập kho)
  ?stocktake_id=ID             serial trong phiếu kiểm kê (sổ sách + thừa phát hiện)
  ?warehouse_id=&product_id=   hàng loạt theo kho / sản phẩm (serial đang tồn: trong kho / đã cấp)
Tối đa MAX_LABELS tem / lần.
"""
import re
from urllib.parse import quote

from flask import abort, jsonify, redirect, request, session

MAX_LABELS = 2000
STOCK_STATUSES = ("in_stock", "allocated")
VIEW_ROLES_BLOCKED = ("sales", "sales_manager")


def init(app, ctx):
    H = lambda n: ctx[n]

    def base_url():
        b = ctx["site_brand"]() if "site_brand" in ctx else {}
        return ((b.get("internal_url") or "").strip() or request.host_url).rstrip("/")

    def qr_link(serial):
        return f"{base_url()}/wms/s/{quote(serial, safe='')}"
    ctx["serial_qr_link"] = qr_link

    def _ids(v):
        return [int(x) for x in re.findall(r"\d+", v or "")][:MAX_LABELS]

    def _allowed():
        return H("logged_in")() and H("get_role")() not in VIEW_ROLES_BLOCKED

    SELECT = """SELECT si.id, si.product_id, si.serial, si.mac, si.status, si.created_at, si.warehouse_id, p.code AS product_code, p.name AS product_name,
        w.name AS warehouse_name,
        (SELECT MIN(sm.created_at) FROM movement_lines ml JOIN stock_movements sm ON ml.movement_id=sm.id
          WHERE ml.serial_item_id=si.id AND sm.type='inbound') AS inbound_at
        FROM serial_items si JOIN products p ON si.product_id=p.id LEFT JOIN warehouses w ON si.warehouse_id=w.id"""

    def collect(cur, a):
        """→ (tiêu đề, danh sách serial) theo tham số trang in."""
        if a.get("serial_ids"):
            ids = _ids(a["serial_ids"])
            if not ids: return "Tem thiết bị", []
            cur.execute(SELECT + f" WHERE si.id IN ({','.join(['%s'] * len(ids))}) ORDER BY p.name, si.serial", ids)
            return "Tem thiết bị", cur.fetchall()
        if a.get("movement_id"):
            mid = int(a["movement_id"])
            cur.execute("SELECT doc_no FROM stock_movements WHERE id=%s", (mid,))
            m = cur.fetchone()
            if not m: abort(404)
            cur.execute(SELECT + """ WHERE si.id IN (SELECT serial_item_id FROM movement_lines WHERE movement_id=%s AND serial_item_id IS NOT NULL)
                ORDER BY p.name, si.serial LIMIT %s""", (mid, MAX_LABELS))
            return f"Tem thiết bị — phiếu {m['doc_no']}", cur.fetchall()
        if a.get("stocktake_id"):
            sid = int(a["stocktake_id"])
            cur.execute("SELECT st_no FROM stocktakes WHERE id=%s", (sid,))
            st = cur.fetchone()
            if not st: abort(404)
            only = a.get("only")   # found | missing | surplus
            cond = {"found": " AND ss.found=1", "missing": " AND ss.expected=1 AND ss.found=0", "surplus": " AND ss.expected=0"}.get(only, "")
            cur.execute(SELECT + f""" WHERE si.id IN (SELECT ss.serial_item_id FROM stocktake_serials ss WHERE ss.stocktake_id=%s
                AND ss.serial_item_id IS NOT NULL{cond}) ORDER BY p.name, si.serial LIMIT %s""", (sid, MAX_LABELS))
            return f"Tem thiết bị — phiếu kiểm kê {st['st_no']}", cur.fetchall()
        conds, args = [f"si.status IN ({','.join(['%s'] * len(STOCK_STATUSES))})"], list(STOCK_STATUSES)
        title = "Tem thiết bị đang tồn"
        if a.get("warehouse_id"):
            conds.append("si.warehouse_id=%s"); args.append(int(a["warehouse_id"]))
        if a.get("product_id"):
            conds.append("si.product_id=%s"); args.append(int(a["product_id"]))
        if not (a.get("warehouse_id") or a.get("product_id")):
            return title, []
        cur.execute(SELECT + " WHERE " + " AND ".join(conds) + " ORDER BY p.name, si.serial LIMIT %s", args + [MAX_LABELS])
        return title, cur.fetchall()

    @app.route("/wms/labels")
    def wms_labels():
        if not H("logged_in")(): return redirect("/wms/login")
        if not _allowed(): abort(403)
        c = H("get_db")(); cur = c.cursor(dictionary=True)
        try:
            title, rows = collect(cur, request.args)
            cur.execute("SELECT id, name FROM warehouses WHERE COALESCE(active,1)=1 ORDER BY name")
            whs = cur.fetchall()
            cur.execute("""SELECT p.id, p.code, p.name FROM products p LEFT JOIN product_groups pg ON p.group_type=pg.code
                WHERE COALESCE(pg.stock_mode, CASE p.group_type WHEN 'A' THEN 'serial' ELSE 'x' END)='serial' AND COALESCE(p.active,1)=1
                ORDER BY p.name""")
            prods = cur.fetchall()
        finally:
            cur.close(); c.close()
        labels = [{"serial": r["serial"], "mac": r["mac"] or "", "code": r["product_code"] or "", "name": r["product_name"] or "",
                   "wh": r["warehouse_name"] or "",
                   "date": (r["inbound_at"] or r["created_at"]).strftime("%d/%m/%Y") if (r["inbound_at"] or r["created_at"]) else "",
                   "url": qr_link(r["serial"])} for r in rows]
        return H("render")("ui/labels.html", title=title, labels=labels, warehouses=whs, products=prods, args=request.args,
                           brand=ctx["site_brand"]() if "site_brand" in ctx else {}, truncated=len(rows) >= MAX_LABELS, max_labels=MAX_LABELS)

    # ── Quét tem bằng camera thường → thông tin thiết bị ────────────────
    @app.route("/wms/s/<path:code>")
    def wms_serial_card(code):
        if not H("logged_in")():
            session["login_next"] = request.path   # đăng nhập xong quay lại đúng thiết bị
            return redirect("/wms/login")
        sn = H("normalize_serial")(code)
        c = H("get_db")(); cur = c.cursor(dictionary=True)
        try:
            si = None
            if sn:
                cur.execute(SELECT.replace("FROM serial_items si", """, si.subscriber_id, si.contract_id, si.warranty_until, si.lot_no,
                    u.full_name AS technician_name FROM serial_items si LEFT JOIN users u ON si.technician_user_id=u.id""") + " WHERE si.serial=%s LIMIT 1", (sn,))
                si = cur.fetchone()
            moves = []
            if si:
                cur.execute("""SELECT sm.id, sm.doc_no, sm.type, sm.status, sm.created_at, fw.name AS from_wh, tw.name AS to_wh
                    FROM movement_lines ml JOIN stock_movements sm ON ml.movement_id=sm.id
                    LEFT JOIN warehouses fw ON sm.from_warehouse_id=fw.id LEFT JOIN warehouses tw ON sm.to_warehouse_id=tw.id
                    WHERE ml.serial_item_id=%s ORDER BY sm.created_at DESC, sm.id DESC LIMIT 30""", (si["id"],))
                moves = cur.fetchall()
            # Phiếu kiểm kê đang mở → nút ghi nhận nhanh
            open_st = []
            if si and H("get_role")() not in VIEW_ROLES_BLOCKED:
                try:
                    cur.execute("""SELECT id, st_no FROM stocktakes WHERE status='counting' AND warehouse_id=%s ORDER BY id DESC LIMIT 5""",
                                (si["warehouse_id"],))
                    open_st = cur.fetchall()
                except Exception:
                    open_st = []
        finally:
            cur.close(); c.close()
        html = H("render")("ui/serial_card.html", code=code, sn=sn, si=si, moves=moves, open_st=open_st,
                           status_label=H("VN_STATUS"), brand=ctx["site_brand"]() if "site_brand" in ctx else {})
        return (html, 200) if si else (html, 404)

    @app.route("/wms/api/labels/count")
    def wms_labels_count():
        """Số tem sẽ in (để hiện trên nút trước khi mở trang in)."""
        if not _allowed(): return jsonify({"ok": False}), 401
        c = H("get_db")(); cur = c.cursor(dictionary=True)
        try:
            _, rows = collect(cur, request.args)
        finally:
            cur.close(); c.close()
        return jsonify({"ok": True, "count": len(rows)})
