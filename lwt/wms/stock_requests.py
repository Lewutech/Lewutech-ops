# -*- coding: utf-8 -*-
"""Phiếu yêu cầu xuất kho theo WO kỹ thuật (12/2026).

- WO kỹ thuật vừa tạo: kỹ thuật (KTV của WO, Trưởng nhóm KT, Điều phối, BGĐ, Quản trị) lập phiếu yêu cầu
  vật tư / thiết bị THEO CHỦNG LOẠI (mã sản phẩm + số lượng / số mét), hoặc bấm "Bỏ qua" nếu không cần.
- Kho xuất đề xuất = kho cha của kho KTV (đổi được). Thủ kho kho đó nhận thông báo, mở trang
  "Yêu cầu xuất kho", bấm "Xuất kho" → form Xuất kho điền sẵn kho xuất / kho nhận (kho KTV) / WO và
  danh sách yêu cầu; thủ kho chọn serial / cuộn thực tế. Phiếu xuất gắn vào yêu cầu, số đã xuất được
  cộng theo từng mã → yêu cầu Xuất một phần / Đã xuất đủ.
- Thủ kho có thể Từ chối (lý do) hoặc Đóng yêu cầu khi đã xuất một phần; người yêu cầu Hủy khi còn chờ.
"""
import datetime

from flask import jsonify, redirect, request, session

REQ_ROLES = ("admin", "director", "team_leader", "coordinator", "technician")
KHO_ROLES = ("admin", "director", "warehouse_central", "warehouse_branch")
STATUS = {"pending": ("Chờ xuất", "amber"), "partial": ("Xuất một phần", "blue"), "issued": ("Đã xuất đủ", "green"),
          "closed": ("Đã đóng", "gray"), "rejected": ("Từ chối", "red"), "cancelled": ("Đã hủy", "gray")}
OPEN = ("pending", "partial")


def ensure(cur):
    cur.execute("""CREATE TABLE IF NOT EXISTS stock_requests (
        id INT AUTO_INCREMENT PRIMARY KEY,
        req_no VARCHAR(30) NOT NULL,
        wo_id INT NOT NULL,
        from_warehouse_id INT DEFAULT NULL,
        to_warehouse_id INT DEFAULT NULL,
        status VARCHAR(20) NOT NULL DEFAULT 'pending',
        note VARCHAR(1000) DEFAULT NULL,
        requested_by INT DEFAULT NULL,
        created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
        handled_by INT DEFAULT NULL,
        handled_at DATETIME DEFAULT NULL,
        reason VARCHAR(500) DEFAULT NULL,
        UNIQUE KEY uq_sr_no (req_no),
        KEY idx_sr_wo (wo_id),
        KEY idx_sr_status (status, from_warehouse_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
    cur.execute("""CREATE TABLE IF NOT EXISTS stock_request_lines (
        id INT AUTO_INCREMENT PRIMARY KEY,
        request_id INT NOT NULL,
        product_id INT NOT NULL,
        quantity DECIMAL(12,2) NOT NULL,
        issued_qty DECIMAL(12,2) NOT NULL DEFAULT 0,
        note VARCHAR(255) DEFAULT NULL,
        KEY idx_srl_req (request_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
    cur.execute("""CREATE TABLE IF NOT EXISTS stock_request_movements (
        request_id INT NOT NULL,
        movement_id INT NOT NULL,
        PRIMARY KEY (request_id, movement_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
    cur.execute("""CREATE TABLE IF NOT EXISTS wo_stock_request_skips (
        wo_id INT PRIMARY KEY,
        user_id INT DEFAULT NULL,
        created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")


def line_amount(line):
    """Số lượng 1 dòng phiếu xuất (serial = số serial, cáp = số mét, vật tư = số lượng)."""
    if line.get("serial_ids"): return float(len(line["serial_ids"]))
    if line.get("length") not in (None, ""): return float(line["length"] or 0)
    if line.get("subscription_id"): return 1.0
    return float(line.get("quantity") or 0)


def apply_issue(cur, req_id, movement_id, lines):
    """Ghi nhận phiếu xuất cho yêu cầu: cộng số đã xuất theo mã, cập nhật trạng thái. Trả về trạng thái mới."""
    cur.execute("SELECT id, status FROM stock_requests WHERE id=%s FOR UPDATE", (req_id,))
    r = cur.fetchone()
    if not r or r["status"] not in OPEN: return None
    got = {}
    for l in lines or []:
        try:
            pid = int(l.get("product_id") or 0)
        except (TypeError, ValueError):
            continue
        if pid: got[pid] = got.get(pid, 0) + line_amount(l)
    cur.execute("SELECT id, product_id, quantity, issued_qty FROM stock_request_lines WHERE request_id=%s ORDER BY id", (req_id,))
    for ln in cur.fetchall():
        add = got.pop(ln["product_id"], 0)
        if add:
            cur.execute("UPDATE stock_request_lines SET issued_qty=issued_qty+%s WHERE id=%s", (add, ln["id"]))
    cur.execute("INSERT IGNORE INTO stock_request_movements (request_id, movement_id) VALUES (%s,%s)", (req_id, movement_id))
    cur.execute("SELECT SUM(issued_qty>=quantity) done, COUNT(*) n, SUM(issued_qty>0) any_ FROM stock_request_lines WHERE request_id=%s", (req_id,))
    s = cur.fetchone()
    new = "issued" if int(s["done"] or 0) == int(s["n"] or 0) else "partial" if int(s["any_"] or 0) else r["status"]
    cur.execute("UPDATE stock_requests SET status=%s, handled_by=%s, handled_at=NOW() WHERE id=%s", (new, session.get("user_id"), req_id))
    return new


def init(app, ctx):
    H = ctx.__getitem__
    _ready = {"ok": False}

    def db():
        c = H("get_db")(); return c, c.cursor(dictionary=True)

    def ready(cur):
        if not _ready["ok"]:
            ensure(cur); _ready["ok"] = True

    def stock_requests_ensure():
        c, cur = db()
        try:
            ready(cur); c.commit(); return True
        except Exception as e:
            app.logger.warning("stock_requests: %s", e); return False
        finally:
            cur.close(); c.close()

    ctx["stock_requests_ensure"] = stock_requests_ensure

    def role():
        return H("get_role")()

    def next_no(cur):
        p = "YC-" + datetime.date.today().strftime("%y%m") + "-"
        cur.execute("SELECT req_no FROM stock_requests WHERE req_no LIKE %s ORDER BY id DESC LIMIT 1", (p + "%",))
        r = cur.fetchone()
        n = int(r["req_no"].rsplit("-", 1)[1]) + 1 if r else 1
        return f"{p}{n:04d}"

    def wo_requests(cur, wo_id):
        ready(cur)
        cur.execute("""SELECT r.*, u.full_name AS requester, h.full_name AS handler, wf.name AS from_wh, wt.name AS to_wh
            FROM stock_requests r LEFT JOIN users u ON r.requested_by=u.id LEFT JOIN users h ON r.handled_by=h.id
            LEFT JOIN warehouses wf ON r.from_warehouse_id=wf.id LEFT JOIN warehouses wt ON r.to_warehouse_id=wt.id
            WHERE r.wo_id=%s ORDER BY r.id""", (wo_id,))
        reqs = cur.fetchall()
        for r in reqs:
            cur.execute("""SELECT l.*, p.code, p.name, p.uom FROM stock_request_lines l JOIN products p ON l.product_id=p.id
                WHERE l.request_id=%s ORDER BY l.id""", (r["id"],))
            r["lines"] = cur.fetchall()
        cur.execute("SELECT 1 FROM wo_stock_request_skips WHERE wo_id=%s", (wo_id,))
        return reqs, bool(cur.fetchone())

    def can_request(wo):
        if H("is_readonly")(): return False
        r = role()
        if r not in REQ_ROLES: return False
        if r == "technician" and wo.get("technician_user_id") != session.get("user_id"): return False
        return wo.get("status") in ("pending", "in_progress")

    def wo_context(cur, wo):
        """Dữ liệu cho trang chi tiết WO kỹ thuật."""
        reqs, skipped = wo_requests(cur, wo["id"])
        can = can_request(wo)
        default_from, default_to = None, None
        if can:
            cur.execute("""SELECT w.id, w.parent_id FROM users u JOIN warehouses w ON u.warehouse_id=w.id WHERE u.id=%s""",
                        (wo.get("technician_user_id"),))
            k = cur.fetchone()
            if k:
                default_to, default_from = k["id"], k["parent_id"]
            if not default_from:
                cur.execute("SELECT id FROM warehouses WHERE type='central' AND active=1 ORDER BY id LIMIT 1")
                c0 = cur.fetchone(); default_from = c0 and c0["id"]
        products, whs = [], []
        if can:
            cur.execute("SELECT id, code, name, uom, group_type FROM products WHERE active=1 ORDER BY group_type, name")
            products = cur.fetchall()
            cur.execute("SELECT id, name, type FROM warehouses WHERE active=1 ORDER BY type, name")
            whs = cur.fetchall()
        return {"requests": reqs, "skipped": skipped, "can_request": can, "products": products, "warehouses": whs, "status_map": STATUS,
                "prompt": can and not reqs and not skipped and wo.get("service_type_code") != "khaosat",
                "default_from": default_from, "default_to": default_to}

    ctx["wo_stock_requests"] = wo_context
    ctx["STOCK_REQ_STATUS"] = STATUS

    def load_wo(cur, wo_id):
        cur.execute("""SELECT w.*, st.code AS service_type_code FROM work_orders w JOIN service_types st ON w.service_type_id=st.id
            WHERE w.id=%s""", (wo_id,))
        return cur.fetchone()

    @app.route("/wms/api/workorders/<int:wo_id>/stock-requests", methods=["POST"])
    def api_wo_stock_request(wo_id):
        if not H("logged_in")(): return jsonify({"ok": False}), 401
        d = request.get_json(silent=True) or {}
        c, cur = db()
        try:
            ready(cur)
            wo = load_wo(cur, wo_id)
            if not wo: return jsonify({"ok": False, "error": "Không tìm thấy WO"}), 404
            if not can_request(wo):
                return jsonify({"ok": False, "error": "Chỉ KTV của WO / Trưởng nhóm / Điều phối lập yêu cầu được, khi WO chưa hoàn tất"}), 403
            if d.get("skip"):
                cur.execute("INSERT IGNORE INTO wo_stock_request_skips (wo_id, user_id) VALUES (%s,%s)", (wo_id, session.get("user_id")))
                c.commit()
                return jsonify({"ok": True, "skipped": True})
            lines = []
            for l in d.get("lines") or []:
                try:
                    pid, qty = int(l.get("product_id") or 0), float(str(l.get("quantity") or 0).replace(",", "."))
                except (TypeError, ValueError):
                    return jsonify({"ok": False, "error": "Số lượng không hợp lệ"})
                if pid and qty > 0: lines.append((pid, qty, (l.get("note") or "").strip()[:255] or None))
            if not lines: return jsonify({"ok": False, "error": "Thêm ít nhất 1 dòng vật tư / thiết bị có số lượng"})
            pids = [x[0] for x in lines]
            if len(set(pids)) != len(pids): return jsonify({"ok": False, "error": "Mỗi mã chỉ một dòng — gộp số lượng lại"})
            cur.execute(f"SELECT id, uom, name FROM products WHERE id IN ({','.join(['%s'] * len(pids))}) AND active=1", pids)
            prods = {r["id"]: r for r in cur.fetchall()}
            if len(prods) != len(pids): return jsonify({"ok": False, "error": "Có mã vật tư không tồn tại / ngừng dùng"})
            from_wh = int(d.get("from_warehouse_id") or 0) or None
            to_wh = int(d.get("to_warehouse_id") or 0) or None
            if not from_wh: return jsonify({"ok": False, "error": "Chọn kho xuất"})
            if from_wh == to_wh: return jsonify({"ok": False, "error": "Kho xuất trùng kho nhận"})
            no = next_no(cur)
            cur.execute("""INSERT INTO stock_requests (req_no, wo_id, from_warehouse_id, to_warehouse_id, note, requested_by)
                VALUES (%s,%s,%s,%s,%s,%s)""", (no, wo_id, from_wh, to_wh, (d.get("note") or "").strip()[:1000] or None, session.get("user_id")))
            rid = cur.lastrowid
            for pid, qty, note in lines:
                cur.execute("INSERT INTO stock_request_lines (request_id, product_id, quantity, note) VALUES (%s,%s,%s,%s)", (rid, pid, qty, note))
            cur.execute("DELETE FROM wo_stock_request_skips WHERE wo_id=%s", (wo_id,))
            cur.execute("""SELECT id FROM users WHERE active=1 AND (
                    (role IN ('warehouse_central','warehouse_branch') AND warehouse_id=%s)
                    OR (role='warehouse_central' AND NOT EXISTS (SELECT 1 FROM users x WHERE x.active=1
                        AND x.role IN ('warehouse_central','warehouse_branch') AND x.warehouse_id=%s)))""", (from_wh, from_wh))
            kho = [r["id"] for r in cur.fetchall()]
            c.commit()
        finally:
            cur.close(); c.close()
        for uid in kho:
            H("notify")(uid, "stock_request", f"Yêu cầu xuất kho {no} cho WO {wo['wo_code']}",
                        f"{len(lines)} mã vật tư / thiết bị", f"/wms/stock-requests?open={rid}")
        H("log_action")(f"Lập yêu cầu xuất kho {no} cho WO {wo['wo_code']}", "stock_requests", rid)
        return jsonify({"ok": True, "id": rid, "req_no": no})

    def kho_scope(cur):
        """Thủ kho chi nhánh chỉ thấy yêu cầu xuất từ kho mình (và kho con)."""
        if role() != "warehouse_branch": return "", []
        cur.execute("SELECT warehouse_id FROM users WHERE id=%s", (session.get("user_id"),))
        w = (cur.fetchone() or {}).get("warehouse_id")
        return " AND (r.from_warehouse_id=%s OR r.from_warehouse_id IN (SELECT id FROM warehouses WHERE parent_id=%s))", [w, w]

    @app.route("/wms/stock-requests")
    def wms_stock_requests():
        if not H("logged_in")(): return redirect("/wms/login")
        if role() not in KHO_ROLES + ("team_leader", "coordinator", "technician"): return redirect("/home")
        tab = request.args.get("tab", "open")
        c, cur = db()
        try:
            ready(cur)
            where, p = [], []
            if tab == "open": where.append("r.status IN ('pending','partial')")
            elif tab == "done": where.append("r.status IN ('issued','closed')")
            elif tab == "rejected": where.append("r.status IN ('rejected','cancelled')")
            if role() == "technician":
                where.append("(r.requested_by=%s OR w.technician_user_id=%s)"); p += [session.get("user_id")] * 2
            sc, sp = kho_scope(cur)
            cur.execute(f"""SELECT r.*, w.wo_code, w.customer_name, w.address, w.technician_user_id, u.full_name AS requester,
                    t.full_name AS technician_name, h.full_name AS handler, wf.name AS from_wh, wt.name AS to_wh
                FROM stock_requests r JOIN work_orders w ON r.wo_id=w.id
                LEFT JOIN users u ON r.requested_by=u.id LEFT JOIN users t ON w.technician_user_id=t.id
                LEFT JOIN users h ON r.handled_by=h.id
                LEFT JOIN warehouses wf ON r.from_warehouse_id=wf.id LEFT JOIN warehouses wt ON r.to_warehouse_id=wt.id
                WHERE {' AND '.join(where) or '1=1'}{sc} ORDER BY r.status='pending' DESC, r.id DESC LIMIT 300""", p + sp)
            rows = cur.fetchall()
            for r in rows:
                cur.execute("""SELECT l.*, p.code, p.name, p.uom FROM stock_request_lines l JOIN products p ON l.product_id=p.id
                    WHERE l.request_id=%s ORDER BY l.id""", (r["id"],))
                r["lines"] = cur.fetchall()
                cur.execute("""SELECT m.id, m.doc_no, m.status FROM stock_request_movements x JOIN stock_movements m ON x.movement_id=m.id
                    WHERE x.request_id=%s ORDER BY m.id""", (r["id"],))
                r["movements"] = cur.fetchall()
            cur.execute(f"SELECT COUNT(*) n FROM stock_requests r WHERE r.status IN ('pending','partial'){sc}", sp)
            n_open = cur.fetchone()["n"]
        finally:
            cur.close(); c.close()
        return H("render")("main.html", page="stock_requests", sr_rows=rows, sr_tab=tab, sr_open=n_open, sr_status=STATUS,
                           sr_kho=role() in KHO_ROLES and not H("is_readonly")(),
                           sr_focus=request.args.get("open", ""), **H("base_ctx")(), error=None)

    @app.route("/wms/api/stock-requests/<int:rid>")
    def api_stock_request_get(rid):
        if not H("logged_in")(): return jsonify({"ok": False}), 401
        c, cur = db()
        try:
            ready(cur)
            cur.execute("""SELECT r.*, w.wo_code FROM stock_requests r JOIN work_orders w ON r.wo_id=w.id WHERE r.id=%s""", (rid,))
            r = cur.fetchone()
            if not r: return jsonify({"ok": False, "error": "Không tìm thấy"}), 404
            cur.execute("""SELECT l.product_id, l.quantity, l.issued_qty, p.code, p.name, p.uom FROM stock_request_lines l
                JOIN products p ON l.product_id=p.id WHERE l.request_id=%s ORDER BY l.id""", (rid,))
            lines = cur.fetchall()
        finally:
            cur.close(); c.close()
        for k in ("created_at", "handled_at"):
            if r.get(k): r[k] = r[k].isoformat()
        return jsonify({"ok": True, "request": r, "lines": [dict(l, quantity=float(l["quantity"]), issued_qty=float(l["issued_qty"])) for l in lines]})

    @app.route("/wms/api/stock-requests/<int:rid>/status", methods=["POST"])
    def api_stock_request_status(rid):
        if not H("logged_in")(): return jsonify({"ok": False}), 401
        d = request.get_json(silent=True) or {}
        action = d.get("action")
        reason = (d.get("reason") or "").strip()[:500]
        c, cur = db()
        try:
            ready(cur)
            cur.execute("""SELECT r.*, w.wo_code, w.technician_user_id FROM stock_requests r JOIN work_orders w ON r.wo_id=w.id
                WHERE r.id=%s FOR UPDATE""", (rid,))
            r = cur.fetchone()
            if not r: return jsonify({"ok": False, "error": "Không tìm thấy"}), 404
            if action == "cancel":
                if r["status"] != "pending": return jsonify({"ok": False, "error": "Chỉ hủy được yêu cầu đang chờ xuất"})
                if r["requested_by"] != session.get("user_id") and role() not in ("admin", "director", "team_leader", "coordinator"):
                    return jsonify({"ok": False, "error": "Không có quyền"}), 403
                new = "cancelled"
            elif action in ("reject", "close"):
                if role() not in KHO_ROLES or H("is_readonly")(): return jsonify({"ok": False, "error": "Chỉ thủ kho xử lý"}), 403
                if r["status"] not in OPEN: return jsonify({"ok": False, "error": "Yêu cầu đã xử lý xong"})
                if action == "reject" and r["status"] != "pending":
                    return jsonify({"ok": False, "error": "Đã xuất một phần — dùng Đóng yêu cầu"})
                if len(reason) < 3: return jsonify({"ok": False, "error": "Nhập lý do"})
                new = "rejected" if action == "reject" else "closed"
            else:
                return jsonify({"ok": False, "error": "Thao tác không hợp lệ"})
            cur.execute("UPDATE stock_requests SET status=%s, reason=%s, handled_by=%s, handled_at=NOW() WHERE id=%s",
                        (new, reason or None, session.get("user_id"), rid))
            c.commit()
        finally:
            cur.close(); c.close()
        if new in ("rejected", "closed"):
            for uid in {r["requested_by"], r["technician_user_id"]} - {None}:
                H("notify")(uid, "stock_request", f"Yêu cầu xuất kho {r['req_no']}: {STATUS[new][0]}", reason, f"/wms/workorders/{r['wo_id']}")
        H("log_action")(f"Yêu cầu xuất kho {r['req_no']}: {STATUS[new][0]} {reason}", "stock_requests", rid)
        return jsonify({"ok": True, "status": new})

    def issue_hook(cur, req_id, movement_id, lines):
        """Gọi trong api_outbound (cùng giao dịch) khi phiếu xuất được lập từ yêu cầu."""
        ready(cur)
        new = apply_issue(cur, req_id, movement_id, lines)
        if new:
            cur.execute("""SELECT r.req_no, r.requested_by, r.wo_id, w.technician_user_id FROM stock_requests r
                JOIN work_orders w ON r.wo_id=w.id WHERE r.id=%s""", (req_id,))
            x = cur.fetchone()
            for uid in {x["requested_by"], x["technician_user_id"]} - {None}:
                H("notify")(uid, "stock_request", f"Yêu cầu {x['req_no']}: {STATUS[new][0]}", "Kho đã lập phiếu xuất — kiểm đếm và Chấp nhận",
                            f"/wms/workorders/{x['wo_id']}")
        return new

    ctx["stock_request_issue"] = issue_hook
