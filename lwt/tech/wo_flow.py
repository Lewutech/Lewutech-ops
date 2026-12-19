# -*- coding: utf-8 -*-
"""WO kỹ thuật (12/2026):

1. Loại dịch vụ của WO kỹ thuật tự sinh từ WO kinh doanh — ánh xạ CỐ ĐỊNH theo nhóm dịch vụ:
   crm_service_groups.tech_service_type_id → service_types.code = mã nhóm → service_types.name = tên nhóm
   → tạo service_types mới đúng mã / tên nhóm. Trước đây dò `name LIKE %tên%`, không thấy thì lấy loại
   ĐẦU TIÊN đang dùng → WO "FTTH Doanh nghiệp" có thể ra WO kỹ thuật "Khảo sát".
   `repair_service_types()` sửa các WO kỹ thuật tự sinh bị lệch mà chưa khai vật tư.

2. Happy call sau thực hiện cho WO triển khai và WO xử lý sự cố:
   - Khi KTV nghiệm thu / hoàn tất → work_orders.happy_call_status = 'pending' (Chờ happy call).
     Trạng thái kỹ thuật (status, nghiem_thu_at, completed_at) GIỮ NGUYÊN → KPI triển khai / xử lý
     của kỹ thuật tính như cũ, thời gian chờ gọi không cộng vào KPI.
   - WO chỉ ĐÓNG (closed_at) khi happy call xong: gọi được khách (hài lòng / chưa hài lòng), hoặc
     quản lý đóng "không liên hệ được" sau ≥ 3 lần gọi không được.
   - WO sự cố: khách hài lòng → đóng ticket (nếu đã khắc phục); chưa hài lòng → mở lại ticket.
   - KTV của chính WO không được tự happy call.
"""
import time

from flask import jsonify, redirect, request, session

HC_ROLES = ("admin", "director", "coordinator", "noc", "team_leader", "sales_manager")
HC_CLOSE_ROLES = ("admin", "director", "coordinator", "team_leader")
OUTCOMES = {"reached": "Liên hệ được", "no_answer": "Không nghe máy", "busy": "Máy bận / hẹn gọi lại",
            "wrong_number": "Sai số / không liên lạc được"}
HC_STATUS = {"pending": ("Chờ happy call", "amber"), "done": ("Đã happy call", "green"),
             "unreachable": ("Đóng — không liên hệ được", "gray")}
MAX_FAILED = 3


def resolve_service_type(cur, group_name, create=True):
    """Tên nhóm dịch vụ CRM → service_types.id (None nếu không có tên)."""
    name = (group_name or "").strip()
    if not name: return None
    g = None
    try:
        cur.execute("SELECT id, code, name, tech_service_type_id FROM crm_service_groups WHERE name=%s ORDER BY active DESC LIMIT 1", (name,))
        g = cur.fetchone()
    except Exception:
        cur.execute("SELECT id, code, name, NULL AS tech_service_type_id FROM crm_service_groups WHERE name=%s ORDER BY active DESC LIMIT 1", (name,))
        g = cur.fetchone()
    if g and g.get("tech_service_type_id"):
        cur.execute("SELECT id FROM service_types WHERE id=%s", (g["tech_service_type_id"],))
        if cur.fetchone(): return g["tech_service_type_id"]
    code = ((g or {}).get("code") or "").strip().lower()
    sid = None
    if code:
        cur.execute("SELECT id FROM service_types WHERE LOWER(code)=%s ORDER BY active DESC, id LIMIT 1", (code,))
        r = cur.fetchone(); sid = r and r["id"]
    if not sid:
        cur.execute("SELECT id FROM service_types WHERE LOWER(TRIM(name))=LOWER(%s) ORDER BY active DESC, id LIMIT 1", (name,))
        r = cur.fetchone(); sid = r and r["id"]
    if not sid and create:
        base = code or "dv"
        new_code, n = base, 1
        while True:
            cur.execute("SELECT 1 FROM service_types WHERE code=%s", (new_code,))
            if not cur.fetchone(): break
            n += 1; new_code = f"{base}{n}"
        cur.execute("INSERT INTO service_types (code, name, active) VALUES (%s,%s,1)", (new_code, name))
        sid = cur.lastrowid
    if sid and g:
        try:
            cur.execute("UPDATE crm_service_groups SET tech_service_type_id=%s WHERE id=%s AND tech_service_type_id IS NULL", (sid, g["id"]))
        except Exception:
            pass
    return sid


def repair_service_types(cur):
    """WO kỹ thuật tự sinh (từ WO kinh doanh, không phải sự cố) lệch loại dịch vụ với WO kinh doanh và CHƯA
    khai vật tư → sửa theo ánh xạ. Trả về số WO đã sửa."""
    cur.execute("""SELECT w.id, w.service_type_id, cw.service_type
        FROM work_orders w JOIN crm_work_orders cw ON w.crm_wo_id=cw.id
        WHERE w.ticket_id IS NULL AND COALESCE(cw.service_type,'')<>''
          AND NOT EXISTS (SELECT 1 FROM wo_materials m WHERE m.wo_id=w.id)""")
    n = 0
    cache = {}
    for r in cur.fetchall():
        nm = r["service_type"].strip()
        if nm not in cache: cache[nm] = resolve_service_type(cur, nm)
        sid = cache[nm]
        if sid and sid != r["service_type_id"]:
            cur.execute("UPDATE work_orders SET service_type_id=%s WHERE id=%s", (sid, r["id"]))
            n += 1
    return n


def require_happy_call(cur, wo_id):
    """Gọi khi KTV nghiệm thu WO triển khai / hoàn tất WO sự cố."""
    cur.execute("UPDATE work_orders SET happy_call_status='pending' WHERE id=%s AND happy_call_status IS NULL", (wo_id,))


def init(app, ctx):
    H = ctx.__getitem__
    st = {"ok": False, "retry": 0}

    def ensure():
        if st["ok"]: return True
        if time.time() < st["retry"]: return False
        c = H("get_db")(); cur = c.cursor(dictionary=True)
        try:
            cur.execute("SET SESSION lock_wait_timeout=5")
            cur.execute("""SELECT TABLE_NAME t, COLUMN_NAME col FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE()
                AND TABLE_NAME IN ('work_orders','crm_service_groups')""")
            have = {(r["t"], r["col"]) for r in cur.fetchall()}
            adds = [("work_orders", "happy_call_status", "VARCHAR(20) DEFAULT NULL COMMENT 'pending / done / unreachable'"),
                    ("work_orders", "happy_call_result", "VARCHAR(20) DEFAULT NULL COMMENT 'satisfied / unsatisfied / unreachable'"),
                    ("work_orders", "happy_call_at", "DATETIME DEFAULT NULL"),
                    ("work_orders", "happy_call_by", "INT DEFAULT NULL"),
                    ("work_orders", "closed_at", "DATETIME DEFAULT NULL COMMENT 'Đóng WO sau happy call'"),
                    ("crm_service_groups", "tech_service_type_id", "INT DEFAULT NULL COMMENT 'Loại WO kỹ thuật tự sinh'")]
            for t, col, ddl in adds:
                if (t, col) not in have:
                    cur.execute(f"ALTER TABLE {t} ADD COLUMN {col} {ddl}")
            cur.execute("""CREATE TABLE IF NOT EXISTS wo_happy_calls (
                id INT AUTO_INCREMENT PRIMARY KEY,
                wo_id INT NOT NULL,
                attempt_no INT NOT NULL DEFAULT 1,
                outcome VARCHAR(20) NOT NULL,
                satisfaction TINYINT DEFAULT NULL,
                service_ok TINYINT DEFAULT NULL,
                on_time TINYINT DEFAULT NULL,
                tech_attitude TINYINT DEFAULT NULL,
                clean_site TINYINT DEFAULT NULL,
                contact_name VARCHAR(150) DEFAULT NULL,
                contact_phone VARCHAR(50) DEFAULT NULL,
                note TEXT DEFAULT NULL,
                created_by INT DEFAULT NULL,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                KEY idx_hc_wo (wo_id)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
            fixed = repair_service_types(cur)
            # 12/2026: bo buoc duyet WO kinh doanh - WO dang Nhap / Cho duyet chuyen thang "Cho bat dau"
            cur.execute("""UPDATE crm_work_orders SET status='approved', approved_at=COALESCE(approved_at, NOW())
                WHERE status IN ('draft','pending_approval')""")
            if cur.rowcount: app.logger.warning("wo_flow: %s WO kinh doanh Nhap/Cho duyet -> Cho bat dau", cur.rowcount)
            c.commit()
            if fixed: app.logger.warning("wo_flow: da sua loai dich vu cho %s WO ky thuat tu sinh", fixed)
            st["ok"] = True
        except Exception as e:
            c.rollback()
            app.logger.warning("wo_flow: chua cap nhat CSDL duoc: %s", e)
            st["retry"] = time.time() + 300
        finally:
            cur.close(); c.close()
        return st["ok"]

    ctx["wo_flow_ensure"] = ensure

    def _resolve(cur, name):
        ensure()
        return resolve_service_type(cur, name)

    def _require(cur, wo_id):
        if ensure(): require_happy_call(cur, wo_id)

    ctx["tech_service_type_for"] = _resolve
    ctx["happy_call_require"] = _require
    ctx["HC_STATUS"] = HC_STATUS

    def role():
        return H("get_role")()

    # 12/2026: Happy call thuoc module Cham soc khach hang - quyen cau hinh o Cau hinh chung › Phan quyen
    def hc_can(func):
        f = ctx.get("cskh_can")
        if f: return f(func)
        return role() in (HC_ROLES if func == "happy_call" else HC_CLOSE_ROLES)

    def can_call():
        return H("logged_in")() and hc_can("happy_call") and not H("is_readonly")()

    ctx["can_happy_call"] = lambda: hc_can("happy_call")

    def db():
        c = H("get_db")(); return c, c.cursor(dictionary=True)

    def wo_calls(cur, wo_id):
        cur.execute("""SELECT h.*, u.full_name FROM wo_happy_calls h LEFT JOIN users u ON h.created_by=u.id
            WHERE h.wo_id=%s ORDER BY h.id""", (wo_id,))
        return cur.fetchall()

    ctx["happy_call_history"] = lambda cur, wo_id: wo_calls(cur, wo_id) if ensure() else []

    @app.route("/tech/happy-calls")
    def tech_happy_calls():
        if not H("logged_in")(): return redirect("/wms/login")
        if not (H("has_module")("ticket") and (hc_can("happy_call") or hc_can("happy_call_close"))): return redirect("/home")
        ensure()
        tab = request.args.get("tab", "pending")
        kind = request.args.get("kind", "")
        c, cur = db()
        try:
            where = ["w.happy_call_status='pending'"] if tab == "pending" else ["w.happy_call_status IN ('done','unreachable')"]
            if kind == "incident": where.append("(w.ticket_id IS NOT NULL OR st.code='suco')")
            elif kind == "deploy": where.append("w.ticket_id IS NULL AND st.code<>'suco'")
            cur.execute(f"""SELECT w.id, w.wo_code, w.status, w.customer_name, w.customer_phone, w.address, w.ticket_id,
                    w.nghiem_thu_at, w.completed_at, w.happy_call_status, w.happy_call_result, w.happy_call_at, w.closed_at,
                    w.technician_user_id, st.code AS svc_code, st.name AS service_name, u.full_name AS technician_name,
                    cw.wo_code AS crm_wo_code, cw.service_type AS crm_service, t.ticket_no, hb.full_name AS hc_by_name,
                    (SELECT COUNT(*) FROM wo_happy_calls h WHERE h.wo_id=w.id) AS attempts,
                    (SELECT COUNT(*) FROM wo_happy_calls h WHERE h.wo_id=w.id AND h.outcome<>'reached') AS failed,
                    (SELECT MAX(h.satisfaction) FROM wo_happy_calls h WHERE h.wo_id=w.id AND h.outcome='reached') AS satisfaction,
                    TIMESTAMPDIFF(HOUR, COALESCE(w.nghiem_thu_at, w.completed_at), NOW()) AS wait_h
                FROM work_orders w JOIN service_types st ON w.service_type_id=st.id
                LEFT JOIN users u ON w.technician_user_id=u.id LEFT JOIN users hb ON w.happy_call_by=hb.id
                LEFT JOIN crm_work_orders cw ON w.crm_wo_id=cw.id LEFT JOIN tickets t ON w.ticket_id=t.id
                WHERE {' AND '.join(where)}
                ORDER BY {'COALESCE(w.nghiem_thu_at, w.completed_at)' if tab == 'pending' else 'w.happy_call_at DESC'} LIMIT 500""")
            rows = cur.fetchall()
            cur.execute("SELECT COUNT(*) n FROM work_orders WHERE happy_call_status='pending'")
            n_pending = cur.fetchone()["n"]
        finally:
            cur.close(); c.close()
        return H("render")("main.html", page="happy_calls", hc_rows=rows, hc_tab=tab, hc_kind=kind, hc_pending=n_pending,
                           hc_status=HC_STATUS, hc_outcomes=OUTCOMES, hc_max_failed=MAX_FAILED,
                           can_hc_close=hc_can("happy_call_close"), can_hc_call=hc_can("happy_call"), **H("base_ctx")(), error=None)

    def _int01(v):
        if v in (None, ""): return None
        return 1 if str(v) in ("1", "true", "True", "yes") else 0

    @app.route("/tech/api/happy-calls/<int:wo_id>", methods=["POST"])
    def tech_happy_call_save(wo_id):
        d = request.get_json(silent=True) or {}
        if not (can_call() or (d.get("close_unreachable") and hc_can("happy_call_close") and not H("is_readonly")())):
            return jsonify({"ok": False, "error": "Không có quyền happy call (Cấu hình chung › Phân quyền)"}), 403
        if not ensure(): return jsonify({"ok": False, "error": "CSDL đang cập nhật, thử lại sau"})
        outcome = d.get("outcome")
        close_unreachable = bool(d.get("close_unreachable"))
        if outcome not in OUTCOMES and not close_unreachable:
            return jsonify({"ok": False, "error": "Chọn kết quả cuộc gọi"})
        note = (d.get("note") or "").strip()[:2000]
        c, cur = db()
        try:
            cur.execute("""SELECT w.*, st.code AS svc_code FROM work_orders w JOIN service_types st ON w.service_type_id=st.id
                WHERE w.id=%s FOR UPDATE""", (wo_id,))
            wo = cur.fetchone()
            if not wo: return jsonify({"ok": False, "error": "Không tìm thấy WO"}), 404
            if wo.get("happy_call_status") != "pending":
                return jsonify({"ok": False, "error": "WO không ở trạng thái chờ happy call"})
            if wo.get("technician_user_id") == session.get("user_id"):
                return jsonify({"ok": False, "error": "KTV thực hiện WO không được tự happy call"})
            uid = session.get("user_id")
            cur.execute("SELECT COUNT(*) n, SUM(outcome<>'reached') f FROM wo_happy_calls WHERE wo_id=%s", (wo_id,))
            cnt = cur.fetchone()
            attempts, failed = int(cnt["n"] or 0), int(cnt["f"] or 0)
            if close_unreachable:
                if not hc_can("happy_call_close"):
                    return jsonify({"ok": False, "error": "Không có quyền đóng WO không liên hệ được (Cấu hình chung › Phân quyền)"}), 403
                if failed < MAX_FAILED:
                    return jsonify({"ok": False, "error": f"Cần ít nhất {MAX_FAILED} lần gọi không được trước khi đóng"})
                if len(note) < 3: return jsonify({"ok": False, "error": "Nhập lý do đóng"})
                cur.execute("""UPDATE work_orders SET happy_call_status='unreachable', happy_call_result='unreachable',
                    happy_call_at=NOW(), happy_call_by=%s, closed_at=NOW() WHERE id=%s""", (uid, wo_id))
                cur.execute("""INSERT INTO wo_happy_calls (wo_id, attempt_no, outcome, note, created_by)
                    VALUES (%s,%s,'wrong_number',%s,%s)""", (wo_id, attempts + 1, "[Đóng — không liên hệ được] " + note, uid))
                c.commit()
                H("log_action")(f"Đóng WO {wo['wo_code']} — không liên hệ được khách (happy call)", "work_orders", wo_id)
                return jsonify({"ok": True, "closed": True})
            sat = None
            if outcome == "reached":
                try:
                    sat = int(d.get("satisfaction") or 0)
                except (TypeError, ValueError):
                    sat = 0
                if not 1 <= sat <= 5: return jsonify({"ok": False, "error": "Chọn mức hài lòng 1–5"})
                if _int01(d.get("service_ok")) is None:
                    return jsonify({"ok": False, "error": "Xác nhận dịch vụ đang hoạt động ổn định hay không"})
            cur.execute("""INSERT INTO wo_happy_calls (wo_id, attempt_no, outcome, satisfaction, service_ok, on_time, tech_attitude,
                    clean_site, contact_name, contact_phone, note, created_by)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (wo_id, attempts + 1, outcome, sat, _int01(d.get("service_ok")), _int01(d.get("on_time")),
                 _int01(d.get("tech_attitude")), _int01(d.get("clean_site")),
                 (d.get("contact_name") or "").strip()[:150] or None, (d.get("contact_phone") or "").strip()[:50] or None,
                 note or None, uid))
            res = {"ok": True, "closed": False}
            if outcome == "reached":
                satisfied = sat >= 3 and _int01(d.get("service_ok")) == 1
                cur.execute("""UPDATE work_orders SET happy_call_status='done', happy_call_result=%s, happy_call_at=NOW(),
                    happy_call_by=%s, closed_at=NOW() WHERE id=%s""", ("satisfied" if satisfied else "unsatisfied", uid, wo_id))
                res.update(closed=True, satisfied=satisfied)
                if wo.get("ticket_id"):
                    cur.execute("SELECT id, status, ticket_no, csat_score, assigned_to FROM tickets WHERE id=%s", (wo["ticket_id"],))
                    t = cur.fetchone()
                    if t:
                        txt = f"Happy call WO {wo['wo_code']}: hài lòng {sat}/5, dịch vụ {'ổn định' if d.get('service_ok') in (1, '1', True) else 'CHƯA ổn định'}" + (f" — {note}" if note else "")
                        if satisfied and t["status"] == "resolved":
                            cur.execute("UPDATE tickets SET status='closed', closed_at=NOW(), csat_score=COALESCE(csat_score,%s) WHERE id=%s", (sat, t["id"]))
                            new = "closed"
                        elif not satisfied and t["status"] in ("resolved", "closed"):
                            cur.execute("UPDATE tickets SET status='in_progress', closed_at=NULL WHERE id=%s", (t["id"],))
                            new = "in_progress"; txt += " → mở lại ticket"
                        else:
                            new = t["status"]
                        cur.execute("""INSERT INTO ticket_logs (ticket_id, action_type, content, old_status, new_status, created_by)
                            VALUES (%s,'note',%s,%s,%s,%s)""", (t["id"], txt[:2000], t["status"], new, uid))
                        res["ticket_status"] = new
                        if not satisfied and t.get("assigned_to"):
                            H("notify")(t["assigned_to"], "ticket_reopened", f"{t['ticket_no']} mở lại sau happy call", txt[:200], f"/ticket/{t['id']}")
                if not satisfied:
                    cur.execute("SELECT id FROM users WHERE active=1 AND role IN ('team_leader','coordinator')")
                    for u in cur.fetchall():
                        H("notify")(u["id"], "happy_call_issue", f"Happy call {wo['wo_code']}: khách chưa hài lòng",
                                    (note or f"Hài lòng {sat}/5")[:200], f"/wms/workorders/{wo_id}")
            c.commit()
            H("log_action")(f"Happy call WO {wo['wo_code']}: {OUTCOMES[outcome]}", "work_orders", wo_id)
            res["failed"] = failed + (0 if outcome == "reached" else 1)
            return jsonify(res)
        except Exception:
            c.rollback(); raise
        finally:
            cur.close(); c.close()

    @app.route("/crm/api/service-groups/<int:gid>/tech-type", methods=["POST"])
    def crm_service_group_tech_type(gid):
        if not H("logged_in")(): return jsonify({"ok": False}), 401
        if role() not in ("admin", "director", "team_leader", "coordinator"):
            return jsonify({"ok": False, "error": "Chỉ Quản trị / BGĐ / quản lý kỹ thuật được đổi"}), 403
        if not ensure(): return jsonify({"ok": False, "error": "CSDL đang cập nhật"})
        d = request.get_json(silent=True) or {}
        sid = int(d.get("service_type_id") or 0) or None
        c, cur = db()
        try:
            if sid:
                cur.execute("SELECT id FROM service_types WHERE id=%s", (sid,))
                if not cur.fetchone(): return jsonify({"ok": False, "error": "Loại WO không tồn tại"})
            cur.execute("UPDATE crm_service_groups SET tech_service_type_id=%s WHERE id=%s", (sid, gid))
            fixed = repair_service_types(cur)
            c.commit()
            return jsonify({"ok": True, "fixed": fixed})
        finally:
            cur.close(); c.close()
