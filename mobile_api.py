"""API cho app mobile LewuTech (Android/iOS - thu muc mobile/).

Thiet ke:
- Dang nhap tra ve TOKEN ky bang app.secret_key (itsdangerous), khong can bang
  moi trong DB. Token tu het han sau TOKEN_DAYS ngay va mat hieu luc khi doi
  mat khau (token chua 1 doan bam cua password_hash).
- Moi request co header "Authorization: Bearer <token>" duoc nap thong tin
  user vao session y nhu khi dang nhap web -> app dung LAI TOAN BO API JSON
  san co (/wms/api/..., /crm/api/..., /ticket/api/..., /api/notifications)
  voi dung quyen nhu tren web. Session nay KHONG duoc ghi ra cookie.
- Cac endpoint /api/v1/... duoi day bo sung phan DOC du lieu (danh sach, chi
  tiet, tong hop) ma tren web dang render HTML.

Khoi tao tu app.py:  import mobile_api; mobile_api.init(app, globals())
"""
import datetime, os, time
import decimal
import hashlib

from flask import request, jsonify, session, g
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired

TOKEN_DAYS = 60
OUTBOUND_ROLES = ('admin', 'director', 'warehouse_central', 'warehouse_branch', 'coordinator', 'team_leader', 'accountant')
API = "/api/v1"


def _j(v):
    if isinstance(v, decimal.Decimal):
        return float(v)
    if isinstance(v, datetime.datetime):
        return v.strftime("%Y-%m-%d %H:%M")
    if isinstance(v, datetime.date):
        return v.isoformat()
    if isinstance(v, (bytes, bytearray)):
        return None
    return v


def _rows(rows):
    return [{k: _j(v) for k, v in r.items()} for r in rows]


def _row(r):
    return {k: _j(v) for k, v in r.items()} if r else None


def _as_dt(v):
    """DATE -> DATETIME cuoi ngay (23:59) de so sanh voi now(); DATETIME giu nguyen; khac -> None."""
    if isinstance(v, datetime.datetime): return v
    if isinstance(v, datetime.date): return datetime.datetime.combine(v, datetime.time(23, 59, 59))
    return None


def init(app, ctx):
    def get_db():
        return ctx["get_db"]()

    def hash_pass(p):
        return ctx["hash_pass"](p)
    VN_STATUS = ctx.get("VN_STATUS", {})
    ROLE_MODULES = ctx.get("ROLE_MODULES", {})

    def H(name):
        return ctx[name]

    serializer = URLSafeTimedSerializer(app.secret_key, salt="lewutech-mobile-v1")

    def _pw_tag(pw_hash):
        return hashlib.sha256(("m1:" + (pw_hash or "")).encode()).hexdigest()[:12]

    def make_token(user):
        return serializer.dumps({"uid": user["id"], "pw": _pw_tag(user["password_hash"])})

    def _load_user(uid):
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("SELECT * FROM users WHERE id=%s AND active=1", (uid,))
        u = cur.fetchone()
        cur.close(); c.close()
        return u

    def _fill_session(user):
        session["logged_in"] = True
        session["username"] = user["username"]
        session["user_id"] = user["id"]
        session["role"] = user["role"]
        session["warehouse_id"] = user.get("warehouse_id")
        session["full_name"] = user.get("full_name") or user["username"]
        session["module_override"] = user.get("module_access")

    @app.before_request
    def _mobile_bearer_auth():
        auth = request.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            return None
        g.mobile = True
        if request.path.startswith("/portal/api/"):
            return None   # token cua app khach hang - do lwt/portal/api.py xac thuc
        token = auth[7:].strip()
        try:
            data = serializer.loads(token, max_age=TOKEN_DAYS * 86400)
        except SignatureExpired:
            return jsonify({"ok": False, "error": "Phiên đăng nhập đã hết hạn", "code": "token_expired"}), 401
        except BadSignature:
            return jsonify({"ok": False, "error": "Token không hợp lệ", "code": "token_invalid"}), 401
        user = _load_user(data.get("uid"))
        if not user or _pw_tag(user["password_hash"]) != data.get("pw"):
            return jsonify({"ok": False, "error": "Tài khoản đã đổi mật khẩu hoặc bị khóa", "code": "token_invalid"}), 401
        if _idle_expired(token, user["id"]):
            return jsonify({"ok": False, "code": "session_idle",
                            "error": "Phiên làm việc đã hết hạn do không thao tác %d phút. Vui lòng đăng nhập lại." % max(1, _idle() // 60)}), 401
        session.clear()
        _fill_session(user)
        return None

    # ── Het phien khi khong thao tac (12/2026) ──
    # Moi request cua app deu do nguoi dung thao tac (app khong poll ngam) -> request la "hoat dong".
    # Luu thoi diem hoat dong cuoi theo token (bam SHA1) trong bang mobile_activity; qua IDLE giay
    # khong co request nao thi token bi tu choi (401 session_idle), app ve man dang nhap.
    def _idle():
        """Giây không thao tác trước khi hết phiên app (0 = không tự đăng xuất) — Cấu hình chung › Phiên đăng nhập."""
        f = ctx.get("session_idle_mobile")
        try:
            return f() if f else int(os.environ.get("WMS_MOBILE_IDLE_TIMEOUT") or ctx.get("IDLE_TIMEOUT") or 300)
        except Exception:
            return 300
    _act = {"ok": False}

    def _act_ready(cur):
        if _act["ok"]:
            return True
        try:
            cur.execute("""CREATE TABLE IF NOT EXISTS mobile_activity (
                tok CHAR(40) PRIMARY KEY, user_id INT NOT NULL, last_at DOUBLE NOT NULL,
                expired TINYINT(1) NOT NULL DEFAULT 0, KEY idx_user (user_id))""")
            _act["ok"] = True
        except Exception as e:
            app.logger.warning("mobile_activity: %s", e)
        return _act["ok"]

    def _touch(token, uid, now=None):
        now = now or time.time()
        c = get_db(); cur = c.cursor()
        try:
            if _act_ready(cur):
                cur.execute("""INSERT INTO mobile_activity (tok, user_id, last_at) VALUES (%s,%s,%s)
                    ON DUPLICATE KEY UPDATE last_at=VALUES(last_at), expired=0""", (hashlib.sha1(token.encode()).hexdigest(), uid, now))
                c.commit()
        except Exception as e:
            app.logger.warning("mobile_activity touch: %s", e)
        finally:
            cur.close(); c.close()

    def _idle_expired(token, uid):
        IDLE = _idle()
        if IDLE <= 0:
            return False
        th = hashlib.sha1(token.encode()).hexdigest()
        now = time.time()
        c = get_db(); cur = c.cursor()
        try:
            if not _act_ready(cur):
                return False
            cur.execute("SELECT last_at, expired FROM mobile_activity WHERE tok=%s", (th,))
            r = cur.fetchone()
            if r and (r[1] or now - float(r[0]) > IDLE):
                if not r[1]:
                    # Danh dau het han vinh vien: token nay khong dung lai duoc, phai dang nhap lai
                    cur.execute("UPDATE mobile_activity SET expired=1 WHERE tok=%s", (th,))
                    c.commit()
                return True
            # Token cu (truoc ban nay) chua co dong -> bat dau tinh tu bay gio
            cur.execute("""INSERT INTO mobile_activity (tok, user_id, last_at) VALUES (%s,%s,%s)
                ON DUPLICATE KEY UPDATE last_at=VALUES(last_at)""", (th, uid, now))
            if now % 50 < 1:   # thinh thoang don dong cu
                cur.execute("DELETE FROM mobile_activity WHERE last_at < %s", (now - 86400 * (TOKEN_DAYS + 1),))
            c.commit()
            return False
        except Exception as e:
            app.logger.warning("mobile_activity: %s", e)
            return False
        finally:
            cur.close(); c.close()

    @app.after_request
    def _mobile_no_cookie(resp):
        # Request tu app dung token -> khong cap cookie phien web.
        if getattr(g, "mobile", False):
            try:
                session.modified = False
                session.accessed = False
            except Exception:
                pass
            resp.headers.pop("Set-Cookie", None)
            if "Vary" in resp.headers:
                resp.headers["Vary"] = ", ".join(v for v in resp.headers["Vary"].split(", ") if v != "Cookie") or "Accept"
        return resp

    def need_login():
        if not H("logged_in")():
            return jsonify({"ok": False, "error": "Chưa đăng nhập", "code": "auth"}), 401
        return None

    def me_payload(user=None):
        role = H("get_role")()
        mods = {m: H("has_module")(m) for m in ("wms", "crm", "ticket", "procurement")}
        return {
            "id": session.get("user_id"), "username": session.get("username"),
            "full_name": session.get("full_name"), "role": role,
            "warehouse_id": session.get("warehouse_id"),
            "modules": mods,
            "is_super": H("is_super")(), "is_admin": H("is_admin")(), "is_readonly": H("is_readonly")(),
            "can_receive_po": H("can_receive_po")(),
            "is_manager": role in H("CRM_MANAGER_ROLES"),
            "is_technician": role in ("technician", "team_leader", "noc", "rma", "coordinator"),
            "is_warehouse": role in ("warehouse_central", "warehouse_branch") or H("is_super")(),
            "is_sales": role in ("sales", "sales_manager"),
            "can_procure": H("procurement_role_ok")(),
            "can_outbound": (not H("is_readonly")()) and role in OUTBOUND_ROLES,
            "can_create_tech_wo": role in ctx.get("TECH_ASSIGN_ROLES", []),
            "scoped_warehouse_id": H("get_scoped_warehouse")(),
            "idle_timeout": _idle(),
        }

    # ── AUTH ───────────────────────────────────────────────────────────
    @app.route(API + "/auth/login", methods=["POST"])
    def m_login():
        d = request.get_json(silent=True) or {}
        u = (d.get("username") or "").strip()
        p = d.get("password") or ""
        if not u or not p:
            return jsonify({"ok": False, "error": "Nhập tên đăng nhập và mật khẩu"})
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("SELECT * FROM users WHERE username=%s AND active=1", (u,))
        user = cur.fetchone()
        cur.close(); c.close()
        if not user or user["password_hash"] != hash_pass(p):
            return jsonify({"ok": False, "error": "Sai tên đăng nhập hoặc mật khẩu"}), 401
        g.mobile = True
        session.clear()
        _fill_session(user)
        try:
            H("log_action")("Đăng nhập app mobile", "users", user["id"])
        except Exception:
            pass
        tok = make_token(user)
        _touch(tok, user["id"])
        return jsonify({"ok": True, "token": tok, "user": me_payload(),
                        "expires_days": TOKEN_DAYS, "idle_timeout": _idle()})

    @app.route(API + "/me")
    def m_me():
        r = need_login()
        if r: return r
        return jsonify({"ok": True, "user": me_payload()})

    # ── TRANG CHU: viec can lam theo vai tro ───────────────────────────
    @app.route(API + "/home")
    def m_home():
        r = need_login()
        if r: return r
        me = me_payload()
        uid = me["id"]; role = me["role"]
        out = {"user": me, "cards": []}
        c = get_db(); cur = c.cursor(dictionary=True)

        def one(sql, params=()):
            try:
                cur.execute(sql, params)
                row = cur.fetchone()
                return int(list(row.values())[0] or 0) if row else 0
            except Exception:
                return 0
        try:
            if me["modules"]["wms"] and role not in ("sales", "sales_manager"):
                if role == "technician":
                    out["cards"].append({"key": "my_wo", "label": "WO của tôi đang mở", "route": "/work",
                        "value": one("SELECT COUNT(*) n FROM work_orders WHERE technician_user_id=%s AND status IN ('pending','in_progress')", (uid,))})
                    out["cards"].append({"key": "my_wo_overdue", "label": "WO quá hạn", "route": "/work?filter=overdue", "tone": "critical",
                        "value": one("""SELECT COUNT(*) n FROM work_orders wo LEFT JOIN crm_work_orders cw ON wo.crm_wo_id=cw.id
                            WHERE wo.technician_user_id=%s AND wo.status IN ('pending','in_progress')
                            AND COALESCE(wo.sla_deadline, cw.sla_deadline) < NOW()""", (uid,))})
                else:
                    out["cards"].append({"key": "open_wo", "label": "WO kỹ thuật đang mở", "route": "/work",
                        "value": one("SELECT COUNT(*) n FROM work_orders WHERE status IN ('pending','in_progress')")})
                wh = session.get("warehouse_id")
                if me["is_super"] or role == "warehouse_central":
                    out["cards"].append({"key": "transfers", "label": "Phiếu chờ xác nhận nhận hàng", "route": "/warehouse/transfers",
                        "value": one("SELECT COUNT(*) n FROM stock_movements WHERE status='in_transit'")})
                elif wh:
                    out["cards"].append({"key": "transfers", "label": "Hàng chuyển đến chờ nhận", "route": "/warehouse/transfers",
                        "value": one("SELECT COUNT(*) n FROM stock_movements WHERE status='in_transit' AND to_warehouse_id=%s", (wh,))})
                if me["can_receive_po"]:
                    out["cards"].append({"key": "inbound_po", "label": "PO chờ nhập kho", "route": "/warehouse/inbound-po",
                        "value": one("""SELECT COUNT(DISTINCT po_id) n FROM goods_receipts
                            WHERE (movement_id IS NULL OR movement_id=0)""")})
            if me["modules"]["crm"]:
                if role == "sales":
                    out["cards"].append({"key": "my_quotes", "label": "Báo giá đang xử lý", "route": "/sales/quotations",
                        "value": one("""SELECT COUNT(*) n FROM quotations q JOIN customers cu ON q.customer_id=cu.id
                            WHERE q.status IN ('draft','pending_approval','approved','sent')
                            AND (cu.sales_user_id=%s OR cu.backup_sales_user_id=%s)""", (uid, uid))})
                else:
                    out["cards"].append({"key": "quotes", "label": "Báo giá đang xử lý", "route": "/sales/quotations",
                        "value": one("SELECT COUNT(*) n FROM quotations WHERE status IN ('draft','pending_approval','approved','sent')")})
            if me["modules"]["ticket"]:
                out["cards"].append({"key": "tickets", "label": "Ticket đang mở", "route": "/tickets",
                    "value": one("SELECT COUNT(*) n FROM tickets WHERE status NOT IN ('closed','resolved')")})
        finally:
            cur.close(); c.close()
        out["approvals"] = len(_approvals())
        try:
            c = get_db(); cur = c.cursor()
            cur.execute("SELECT COUNT(*) FROM notifications WHERE user_id=%s AND is_read=0", (uid,))
            out["unread"] = int(cur.fetchone()[0])
            cur.close(); c.close()
        except Exception:
            out["unread"] = 0
        return jsonify({"ok": True, "data": out})

    # ── WORK ORDER KY THUAT ────────────────────────────────────────────
    @app.route(API + "/workorders")
    def m_workorders():
        r = need_login()
        if r: return r
        role = H("get_role")()
        if role in ("sales", "sales_manager"):
            return jsonify({"ok": False, "error": "Không có quyền"}), 403
        status = request.args.get("status", "")
        q = (request.args.get("q") or "").strip()
        flt = request.args.get("filter", "")
        mine = request.args.get("mine") == "1" or role == "technician"
        where, params = ["1=1"], []
        if mine:
            where.append("wo.technician_user_id=%s"); params.append(session["user_id"])
        if status == "open":
            where.append("wo.status IN ('pending','in_progress')")
        elif status:
            where.append("wo.status=%s"); params.append(status)
        if flt == "overdue":
            where.append("wo.status IN ('pending','in_progress') AND COALESCE(wo.sla_deadline, cw.sla_deadline) < NOW()")
        if q:
            where.append("(wo.wo_code LIKE %s OR wo.customer_name LIKE %s OR wo.address LIKE %s)")
            params += [f"%{q}%"] * 3
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute(f"""SELECT wo.id, wo.wo_code, wo.status, wo.customer_name, wo.customer_phone, wo.address,
                wo.created_at, COALESCE(wo.sla_deadline, cw.sla_deadline) as deadline,
                st.name as service_name, st.code as service_code, u.full_name as technician_name
            FROM work_orders wo
            LEFT JOIN service_types st ON wo.service_type_id=st.id
            LEFT JOIN users u ON wo.technician_user_id=u.id
            LEFT JOIN crm_work_orders cw ON wo.crm_wo_id=cw.id
            WHERE {' AND '.join(where)}
            ORDER BY FIELD(wo.status,'in_progress','pending','pending_allocation','completed','cancelled'),
                     COALESCE(wo.sla_deadline, cw.sla_deadline) IS NULL, COALESCE(wo.sla_deadline, cw.sla_deadline), wo.id DESC
            LIMIT 200""", params)
        rows = cur.fetchall()
        cur.close(); c.close()
        now = datetime.datetime.now()
        for w in rows:
            dl = _as_dt(w.get("deadline"))   # han co the la DATE hoac DATETIME
            w["overdue"] = bool(dl and w["status"] in ("pending", "in_progress") and dl < now)
            w["status_label"] = VN_STATUS.get(w["status"], w["status"])
        return jsonify({"ok": True, "data": _rows(rows)})

    @app.route(API + "/workorders/<int:wo_id>")
    def m_workorder(wo_id):
        r = need_login()
        if r: return r
        role = H("get_role")()
        if role in ("sales", "sales_manager"):
            return jsonify({"ok": False, "error": "Không có quyền"}), 403
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            cur.execute("""SELECT wo.*, st.name as service_name, st.code as service_code,
                    u.full_name as technician_name, cw.wo_code as crm_wo_code, cw.sla_deadline as crm_sla_deadline,
                    cw.service_detail as crm_service_detail
                FROM work_orders wo LEFT JOIN service_types st ON wo.service_type_id=st.id
                LEFT JOIN users u ON wo.technician_user_id=u.id
                LEFT JOIN crm_work_orders cw ON wo.crm_wo_id=cw.id WHERE wo.id=%s""", (wo_id,))
            wo = cur.fetchone()
            if not wo:
                return jsonify({"ok": False, "error": "Không tìm thấy WO"}), 404
            if role == "technician" and wo.get("technician_user_id") not in (None, session["user_id"]):
                return jsonify({"ok": False, "error": "Không có quyền"}), 403
            cur.execute("""SELECT a.id, a.kind, a.original_name, a.file_path, a.uploaded_at, u2.full_name as uploader
                FROM wo_attachments a LEFT JOIN users u2 ON a.uploaded_by=u2.id WHERE a.wo_id=%s ORDER BY a.id""", (wo_id,))
            atts = cur.fetchall()
            cur.execute("""SELECT r.*, u3.full_name as by_name FROM wo_reschedules r
                LEFT JOIN users u3 ON r.rescheduled_by=u3.id WHERE r.wo_id=%s ORDER BY r.rescheduled_at DESC""", (wo_id,))
            resch = cur.fetchall()
            cur.execute("""SELECT wm.id, wm.product_id, wm.quantity, wm.length_used, wm.status, p.code as product_code, p.name as product_name,
                    p.uom, p.group_type FROM wo_materials wm JOIN products p ON wm.product_id=p.id WHERE wm.wo_id=%s""", (wo_id,))
            mats = cur.fetchall()
            ticket = None
            if wo.get("ticket_id"):
                cur.execute("SELECT id, ticket_no, title, priority, status FROM tickets WHERE id=%s", (wo["ticket_id"],))
                ticket = cur.fetchone()
        except Exception as e:
            return jsonify({"ok": False, "error": str(e)})
        finally:
            cur.close(); c.close()
        deadline = wo.get("sla_deadline") or wo.get("crm_sla_deadline")
        wo["deadline"] = deadline
        wo["status_label"] = VN_STATUS.get(wo["status"], wo["status"])
        wo["overdue"] = bool(deadline and wo["status"] in ("pending", "in_progress")
                             and (deadline if isinstance(deadline, datetime.datetime) else datetime.datetime.combine(deadline, datetime.time(23, 59))) < datetime.datetime.now())
        for a in atts:
            fn = (a.get("file_path") or "").split("/")[-1]
            a["url"] = f"/wms/uploads/workorders/{wo_id}/{fn}" if fn else None
            a.pop("file_path", None)
        can_act = (H("is_super")() or role in ("team_leader", "coordinator")
                   or session.get("user_id") == wo.get("technician_user_id")) and not H("is_readonly")()
        return jsonify({"ok": True, "data": {
            "wo": _row(wo), "attachments": _rows(atts), "reschedules": _rows(resch), "materials": _rows(mats),
            "can_act": can_act, "is_survey": wo.get("service_code") == "khaosat",
            "is_incident": wo.get("service_code") == "suco" or bool(wo.get("ticket_id")), "ticket": _row(ticket) if ticket else None,
            "photo_count": sum(1 for a in atts if a["kind"] == "photo"),
            "handover_count": sum(1 for a in atts if a["kind"] == "handover"),
        }})

    @app.route(API + "/my-stock-products")
    def m_my_stock_products():
        """San pham con hang o kho cua KTV (de khai bao vat tu khi nghiem thu)."""
        r = need_login()
        if r: return r
        wh = request.args.get("warehouse_id") or session.get("warehouse_id")
        if not wh:
            return jsonify({"ok": True, "data": []})
        c = get_db(); cur = c.cursor(dictionary=True)
        mode = "COALESCE(pg.stock_mode, CASE p.group_type WHEN 'A' THEN 'serial' WHEN 'C' THEN 'cable' WHEN 'D' THEN 'subscription' ELSE 'qty' END)"
        cur.execute(f"""SELECT p.id, p.code, p.name, p.uom, p.group_type, {mode} as stock_mode,
                COALESCE((SELECT COUNT(*) FROM serial_items si WHERE si.product_id=p.id AND si.warehouse_id=%s AND si.status IN ('in_stock','allocated')),0)
                + COALESCE((SELECT SUM(sb.quantity) FROM stock_balance sb WHERE sb.product_id=p.id AND sb.warehouse_id=%s),0)
                + COALESCE((SELECT SUM(cr.length_remaining) FROM cable_rolls cr WHERE cr.product_id=p.id AND cr.warehouse_id=%s AND cr.status='active'),0) as available
            FROM products p LEFT JOIN product_groups pg ON p.group_type=pg.code
            WHERE p.active=1 AND (p.code LIKE %s OR p.name LIKE %s) HAVING available > 0 ORDER BY p.name""",
            (wh, wh, wh, f"%{(request.args.get('q') or '').strip()}%", f"%{(request.args.get('q') or '').strip()}%"))
        rows = cur.fetchall()
        # Thiet bi serial: tra kem danh sach serial trong kho KTV de chon DUNG serial da lap khi nghiem thu (12/2026)
        ser_pids = [r["id"] for r in rows if r.get("stock_mode") == "serial"]
        if ser_pids:
            cur.execute(f"""SELECT id, product_id, serial, mac FROM serial_items WHERE warehouse_id=%s AND status IN ('in_stock','allocated')
                AND product_id IN ({','.join(['%s'] * len(ser_pids))}) ORDER BY serial""", [wh] + ser_pids)
            by = {}
            for s_ in cur.fetchall():
                by.setdefault(s_["product_id"], []).append({"id": s_["id"], "serial": s_["serial"], "mac": s_["mac"]})
            for r in rows:
                if r.get("stock_mode") == "serial": r["serials"] = by.get(r["id"], [])
        cur.close(); c.close()
        return jsonify({"ok": True, "data": _rows(rows)})

    # ── KHO ────────────────────────────────────────────────────────────
    @app.route(API + "/stock")
    def m_stock():
        r = need_login()
        if r: return r
        role = H("get_role")()
        if role in ("sales", "sales_manager"):
            return jsonify({"ok": False, "error": "Không có quyền"}), 403
        q = (request.args.get("q") or "").strip()
        wh_scope = H("get_scoped_warehouse")() if "get_scoped_warehouse" in ctx else None
        if role in ("technician", "noc", "rma") and session.get("warehouse_id"):
            wh_scope = session.get("warehouse_id")
        c = get_db(); cur = c.cursor(dictionary=True)
        params = []
        wf = ""
        if wh_scope:
            wf = " AND w.id=%s"
        like = f"%{q}%"
        sql = f"""SELECT p.id as product_id, p.code, p.name, p.uom, w.id as warehouse_id, w.name as warehouse_name, x.qty, x.kind
            FROM (
              SELECT product_id, warehouse_id, COUNT(*) as qty, 'serial' as kind FROM serial_items WHERE status='in_stock' GROUP BY product_id, warehouse_id
              UNION ALL SELECT product_id, warehouse_id, SUM(quantity), 'qty' FROM stock_balance GROUP BY product_id, warehouse_id HAVING SUM(quantity)<>0
              UNION ALL SELECT product_id, warehouse_id, SUM(length_remaining), 'cable' FROM cable_rolls WHERE status='active' GROUP BY product_id, warehouse_id HAVING SUM(length_remaining)>0
            ) x JOIN products p ON x.product_id=p.id JOIN warehouses w ON x.warehouse_id=w.id
            WHERE (p.code LIKE %s OR p.name LIKE %s){wf}
            ORDER BY p.name, w.name LIMIT 300"""
        params = [like, like] + ([wh_scope] if wh_scope else [])
        cur.execute(sql, params)
        rows = cur.fetchall()
        cur.close(); c.close()
        return jsonify({"ok": True, "data": _rows(rows)})

    @app.route(API + "/serial")
    def m_serial():
        r = need_login()
        if r: return r
        sn = ctx["serial_from_code"](request.args.get("q") or "").strip()   # nhan ca noi dung tem QR
        if not sn:
            return jsonify({"ok": True, "data": []})
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("""SELECT si.id, si.serial, si.mac, si.status, si.subscriber_id, si.contract_id, si.lot_no, si.warranty_until,
                p.code as product_code, p.name as product_name, w.name as warehouse_name, w.type as warehouse_type,
                COALESCE(tu.full_name, ou.full_name) as owner_name
            FROM serial_items si JOIN products p ON si.product_id=p.id LEFT JOIN warehouses w ON si.warehouse_id=w.id
            LEFT JOIN users tu ON si.technician_user_id=tu.id LEFT JOIN users ou ON w.owner_user_id=ou.id
            WHERE si.serial LIKE %s OR si.mac LIKE %s ORDER BY si.serial LIMIT 30""", (f"%{sn}%", f"%{sn}%"))
        items = cur.fetchall()
        loc_text = H("serial_location_text")
        for it in items:
            cur.execute("""SELECT sm.id, sm.doc_no, sm.type, sm.status, sm.created_at, sm.ref_doc,
                    fw.name as from_wh, tw.name as to_wh
                FROM movement_lines ml JOIN stock_movements sm ON ml.movement_id=sm.id
                LEFT JOIN warehouses fw ON sm.from_warehouse_id=fw.id LEFT JOIN warehouses tw ON sm.to_warehouse_id=tw.id
                WHERE ml.serial_item_id=%s ORDER BY sm.id DESC LIMIT 10""", (it["id"],))
            it["history"] = _rows(cur.fetchall())
            it["status_label"] = VN_STATUS.get(it["status"], it["status"])
            if it["status"] == "installed":
                it["subscriber_code"] = it.get("subscriber_id")
                it["customer_name"] = None
                try:
                    cur.execute("""SELECT wo.wo_code as wo_no, wo.customer_name FROM wo_material_serials wms
                        JOIN wo_materials wm ON wms.wo_material_id=wm.id JOIN work_orders wo ON wm.wo_id=wo.id
                        WHERE wms.serial_item_id=%s ORDER BY wms.id DESC LIMIT 1""", (it["id"],))
                    w = cur.fetchone()
                    if w: it["wo_no"] = w.get("wo_no"); it["customer_name"] = w.get("customer_name")
                except Exception:
                    pass
            it["location"] = loc_text(it)
        cur.close(); c.close()
        return jsonify({"ok": True, "data": _rows(items)})

    @app.route(API + "/movements")
    def m_movements():
        r = need_login()
        if r: return r
        role = H("get_role")()
        if role in ("sales", "sales_manager"):
            return jsonify({"ok": False, "error": "Không có quyền"}), 403
        status = request.args.get("status", "")
        incoming = request.args.get("incoming") == "1"
        where, params = ["1=1"], []
        wh = session.get("warehouse_id")
        if incoming:
            where.append("sm.status='in_transit'")
            if not (H("is_super")() or role == "warehouse_central") and wh:
                where.append("sm.to_warehouse_id=%s"); params.append(wh)
        elif role in ("technician", "noc", "rma", "warehouse_branch") and wh:
            where.append("(sm.from_warehouse_id=%s OR sm.to_warehouse_id=%s)"); params += [wh, wh]
        # Bo loc dung chung voi web: q (so phieu / ma-ten thiet bi / serial / MAC), type, wh, date_from, date_to
        fargs = {k: request.args.get(k) for k in ("q", "type", "wh", "date_from", "date_to")}
        if status: fargs["status"] = status
        fw_sql, fw_params = H("movement_filters")(fargs)
        if fw_sql:
            where.append(fw_sql.replace(" WHERE ", "", 1)); params += fw_params
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute(f"""SELECT sm.id, sm.doc_no, sm.type, sm.status, sm.ref_doc, sm.created_at, sm.notes, sm.to_warehouse_id,
                fw.name as from_wh, tw.name as to_wh, u.full_name as creator,
                (SELECT COUNT(*) FROM movement_lines ml WHERE ml.movement_id=sm.id) as line_count
            FROM stock_movements sm LEFT JOIN warehouses fw ON sm.from_warehouse_id=fw.id
            LEFT JOIN warehouses tw ON sm.to_warehouse_id=tw.id LEFT JOIN users u ON sm.created_by=u.id
            WHERE {' AND '.join(where)} ORDER BY sm.id DESC LIMIT 100""", params)
        rows = cur.fetchall()
        matched = H("movement_matched_lines")(cur, [m["id"] for m in rows], request.args.get("q"))
        cur.close(); c.close()
        tvn = {"inbound": "Nhập kho", "outbound": "Xuất kho", "recovery": "Thu hồi", "transfer": "Điều chuyển"}
        for m in rows:
            m["matched_lines"] = matched.get(m["id"], [])
            m["type_label"] = "Xuất điều chuyển" if m["type"] == "outbound" and m.get("to_warehouse_id") else tvn.get(m["type"], m["type"])
            m["status_label"] = "Đang chuyển – chờ nhận" if m["status"] == "in_transit" else VN_STATUS.get(m["status"], m["status"])
        return jsonify({"ok": True, "data": _rows(rows)})

    @app.route(API + "/inbound-pos")
    def m_inbound_pos():
        r = need_login()
        if r: return r
        if not H("can_receive_po")():
            return jsonify({"ok": True, "data": []})
        c = get_db(); cur = c.cursor(dictionary=True)
        sql = """SELECT po.id, po.po_no, po.status, s.name as supplier_name, w.name as warehouse_name,
                (SELECT COUNT(*) FROM goods_receipts gr WHERE gr.po_id=po.id AND (gr.movement_id IS NULL OR gr.movement_id=0)) as pending_grn
            FROM purchase_orders po LEFT JOIN suppliers s ON po.supplier_id=s.id LEFT JOIN warehouses w ON po.warehouse_id=w.id
            WHERE EXISTS (SELECT 1 FROM goods_receipts gr WHERE gr.po_id=po.id AND (gr.movement_id IS NULL OR gr.movement_id=0))"""
        params = []
        if H("get_role")() == "warehouse_branch" and not H("procurement_role_ok")():
            sql += " AND po.warehouse_id=%s"; params.append(session.get("warehouse_id"))
        cur.execute(sql + " ORDER BY po.id DESC", params)
        rows = cur.fetchall()
        cur.close(); c.close()
        for p in rows:
            p["status_label"] = H("PO_STATUS_LABEL").get(p["status"], p["status"])
        return jsonify({"ok": True, "data": _rows(rows)})

    # ── KINH DOANH ─────────────────────────────────────────────────────
    def _sales_scope(alias="cu"):
        if H("get_role")() == "sales":
            uid = session["user_id"]
            return f" AND ({alias}.sales_user_id=%s OR {alias}.backup_sales_user_id=%s)", [uid, uid]
        return "", []

    @app.route(API + "/customers")
    def m_customers():
        r = need_login()
        if r: return r
        if not H("has_module")("crm"): return jsonify({"ok": False, "error": "Không có quyền"}), 403
        q = (request.args.get("q") or "").strip()
        sf, sp = _sales_scope("cu")
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute(f"""SELECT cu.id, cu.code, cu.name, cu.short_name, cu.status, cu.address, cu.tax_code,
                u.full_name as sales_name,
                (SELECT ct.phone FROM contacts ct WHERE ct.customer_id=cu.id ORDER BY ct.is_primary DESC, ct.id LIMIT 1) as phone
            FROM customers cu LEFT JOIN users u ON cu.sales_user_id=u.id
            WHERE (cu.name LIKE %s OR cu.code LIKE %s OR cu.short_name LIKE %s OR cu.tax_code LIKE %s){sf}
            ORDER BY cu.name LIMIT 100""", [f"%{q}%"] * 4 + sp)
        rows = cur.fetchall()
        cur.close(); c.close()
        for x in rows:
            x["status_label"] = "Tiềm năng" if x.get("status") == "lead" else VN_STATUS.get(x.get("status"), x.get("status"))
        return jsonify({"ok": True, "data": _rows(rows)})

    @app.route(API + "/customers/<int:cid>")
    def m_customer(cid):
        r = need_login()
        if r: return r
        if not H("has_module")("crm"): return jsonify({"ok": False, "error": "Không có quyền"}), 403
        sf, sp = _sales_scope("cu")
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            cur.execute(f"""SELECT cu.*, u.full_name as sales_name FROM customers cu
                LEFT JOIN users u ON cu.sales_user_id=u.id WHERE cu.id=%s{sf}""", [cid] + sp)
            cu = cur.fetchone()
            if not cu:
                return jsonify({"ok": False, "error": "Không tìm thấy hoặc không có quyền"}), 404
            cur.execute("SELECT * FROM contacts WHERE customer_id=%s ORDER BY is_primary DESC, id", (cid,))
            contacts = cur.fetchall()
            cur.execute("SELECT * FROM customer_sites WHERE customer_id=%s ORDER BY id", (cid,))
            sites = cur.fetchall()
            cur.execute("SELECT id, code, status, grand_total, created_at FROM quotations WHERE customer_id=%s ORDER BY id DESC LIMIT 30", (cid,))
            quotes = cur.fetchall()
            cur.execute("SELECT id, contract_no, status, total_value, signed_date, end_date FROM contracts WHERE customer_id=%s ORDER BY id DESC LIMIT 30", (cid,))
            contracts = cur.fetchall()
            cur.execute("SELECT id, wo_code, status, service_type, created_at FROM crm_work_orders WHERE customer_id=%s ORDER BY id DESC LIMIT 30", (cid,))
            wos = cur.fetchall()
        finally:
            cur.close(); c.close()
        for lst in (quotes, contracts, wos):
            for x in lst:
                x["status_label"] = VN_STATUS.get(x.get("status"), x.get("status"))
        return jsonify({"ok": True, "data": {"customer": _row(cu), "contacts": _rows(contacts), "sites": _rows(sites),
                                             "quotations": _rows(quotes), "contracts": _rows(contracts), "work_orders": _rows(wos)}})

    def _crm_list(kind):
        q = (request.args.get("q") or "").strip()
        status = request.args.get("status", "")
        sf, sp = _sales_scope("cu")
        like = f"%{q}%"
        if kind == "quotations":
            sql = f"""SELECT q.id, q.code, q.status, q.grand_total, q.created_at, cu.name as customer_name
                FROM quotations q JOIN customers cu ON q.customer_id=cu.id
                WHERE (q.code LIKE %s OR cu.name LIKE %s){sf}"""
        elif kind == "contracts":
            sql = f"""SELECT ct.id, ct.contract_no as code, ct.status, ct.total_value as grand_total, ct.signed_date as created_at,
                    ct.end_date, cu.name as customer_name
                FROM contracts ct JOIN customers cu ON ct.customer_id=cu.id
                WHERE (ct.contract_no LIKE %s OR cu.name LIKE %s){sf}"""
        else:
            sql = f"""SELECT w.id, w.wo_code as code, w.status, w.created_at, w.service_type, w.sla_deadline, cu.name as customer_name
                FROM crm_work_orders w JOIN customers cu ON w.customer_id=cu.id
                WHERE (w.wo_code LIKE %s OR cu.name LIKE %s){sf}"""
        params = [like, like] + sp
        alias = {"quotations": "q", "contracts": "ct"}.get(kind, "w")
        if status:
            sql += f" AND {alias}.status=%s"; params.append(status)
        sql += f" ORDER BY {alias}.id DESC LIMIT 150"
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute(sql, params)
        rows = cur.fetchall()
        cur.close(); c.close()
        for x in rows:
            x["status_label"] = VN_STATUS.get(x.get("status"), x.get("status"))
        return jsonify({"ok": True, "data": _rows(rows)})

    @app.route(API + "/quotations")
    def m_quotations():
        r = need_login()
        if r: return r
        if not H("has_module")("crm"): return jsonify({"ok": False, "error": "Không có quyền"}), 403
        return _crm_list("quotations")

    @app.route(API + "/contracts")
    def m_contracts():
        r = need_login()
        if r: return r
        if not H("has_module")("crm"): return jsonify({"ok": False, "error": "Không có quyền"}), 403
        return _crm_list("contracts")

    @app.route(API + "/crm-workorders")
    def m_crm_wos():
        r = need_login()
        if r: return r
        if not H("has_module")("crm"): return jsonify({"ok": False, "error": "Không có quyền"}), 403
        return _crm_list("crm_wo")

    # ── TICKET ─────────────────────────────────────────────────────────
    @app.route(API + "/tickets")
    def m_tickets():
        r = need_login()
        if r: return r
        if not H("has_module")("ticket"): return jsonify({"ok": False, "error": "Không có quyền"}), 403
        mine = request.args.get("mine") == "1"
        status = request.args.get("status", "open")
        where, params = ["1=1"], []
        if status == "open":
            where.append("t.status NOT IN ('closed','resolved')")
        elif status:
            where.append("t.status=%s"); params.append(status)
        if mine:
            where.append("t.assigned_to=%s"); params.append(session["user_id"])
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute(f"""SELECT t.id, t.ticket_no, t.title, t.status, t.priority, t.created_at, t.sla_resolve_due,
                c.name as customer_name, u.full_name as assigned_name
            FROM tickets t JOIN customers c ON t.customer_id=c.id LEFT JOIN users u ON t.assigned_to=u.id
            WHERE {' AND '.join(where)} ORDER BY FIELD(t.priority,'P1','P2','P3','P4'), t.id DESC LIMIT 150""", params)
        rows = cur.fetchall()
        cur.close(); c.close()
        now = datetime.datetime.now()
        for t in rows:
            t["status_label"] = VN_STATUS.get(t["status"], t["status"])
            d = _as_dt(t.get("sla_resolve_due"))
            t["overdue"] = bool(d and d < now and t["status"] not in ("closed", "resolved"))
        return jsonify({"ok": True, "data": _rows(rows)})

    # ── VIEC CAN DUYET ─────────────────────────────────────────────────
    def _approvals():
        role = H("get_role")()
        out = []
        if H("is_readonly")():
            return out
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            if role in H("CRM_MANAGER_ROLES") or H("is_admin")():
                cur.execute("""SELECT q.id, q.code, q.grand_total as amount, q.created_at, cu.name as subtitle
                    FROM quotations q JOIN customers cu ON q.customer_id=cu.id WHERE q.status='pending_approval' ORDER BY q.id""")
                for x in cur.fetchall():
                    out.append({"type": "quotation", "type_label": "Báo giá", **x,
                        "approve": {"method": "PUT", "url": f"/crm/api/quotations/{x['id']}/status", "body": {"status": "approved"}},
                        "reject": {"method": "PUT", "url": f"/crm/api/quotations/{x['id']}/status", "body": {"status": "rejected"}}})
                cur.execute("""SELECT w.id, w.wo_code as code, w.created_at, cu.name as subtitle, NULL as amount
                    FROM crm_work_orders w JOIN customers cu ON w.customer_id=cu.id WHERE w.status='pending_approval' ORDER BY w.id""")
                for x in cur.fetchall():
                    out.append({"type": "crm_wo", "type_label": "WO kinh doanh", **x,
                        "approve": {"method": "POST", "url": f"/crm/api/work-orders/{x['id']}/approve", "body": {}},
                        "reject": {"method": "PUT", "url": f"/crm/api/work-orders/{x['id']}/status", "body": {"status": "draft"}, "label": "Trả lại"}})
                # Phu luc kem hop dong vien thong duyet cung hop dong goc -> khong hien rieng
                _nb = " AND COALESCE(ct.bundled,0)=0" if ("contract_ext_ensure" in ctx and ctx["contract_ext_ensure"]()) else ""
                cur.execute(f"""SELECT ct.id, ct.contract_no as code, ct.total_value as amount, ct.created_at, cu.name as subtitle
                    FROM contracts ct JOIN customers cu ON ct.customer_id=cu.id
                    WHERE ct.status='pending_approval'{_nb} ORDER BY ct.id""")
                for x in cur.fetchall():
                    out.append({"type": "contract", "type_label": "Hợp đồng", **x,
                        "approve": {"method": "PUT", "url": f"/crm/api/contracts/{x['id']}/status", "body": {"status": "approved"}},
                        "reject": {"method": "PUT", "url": f"/crm/api/contracts/{x['id']}/status", "body": {"status": "draft"}, "label": "Trả lại"}})
            if H("is_super")():
                cur.execute("""SELECT pr.id, pr.pr_no as code, pr.total_amount as amount, pr.created_at, w.name as subtitle
                    FROM purchase_requests pr LEFT JOIN warehouses w ON pr.warehouse_id=w.id WHERE pr.status='submitted' ORDER BY pr.id""")
                for x in cur.fetchall():
                    out.append({"type": "pr", "type_label": "Yêu cầu mua (PR)", **x,
                        "approve": {"method": "POST", "url": f"/wms/api/pr/{x['id']}/approve", "body": {}},
                        "reject": {"method": "POST", "url": f"/wms/api/pr/{x['id']}/reject", "body": {"reason": ""}, "need_reason": True}})
            if H("procurement_role_ok")():
                cur.execute("""SELECT po.id, po.po_no as code, po.total_amount as amount, po.created_at, s.name as subtitle
                    FROM purchase_orders po LEFT JOIN suppliers s ON po.supplier_id=s.id WHERE po.status='draft' ORDER BY po.id""")
                for x in cur.fetchall():
                    out.append({"type": "po", "type_label": "Đơn đặt hàng (PO)", **x, "approve_label": "Xác nhận",
                        "approve": {"method": "POST", "url": f"/wms/api/po/{x['id']}/confirm", "body": {}},
                        "reject": {"method": "POST", "url": f"/wms/api/po/{x['id']}/cancel", "body": {}, "label": "Hủy PO"}})
                cur.execute("""SELECT si.id, si.invoice_no as code, si.total_amount as amount, si.created_at, s.name as subtitle
                    FROM supplier_invoices si LEFT JOIN suppliers s ON si.supplier_id=s.id WHERE si.status IN ('draft','verified') ORDER BY si.id""")
                for x in cur.fetchall():
                    out.append({"type": "invoice", "type_label": "Hóa đơn NCC", **x,
                        "approve": {"method": "POST", "url": f"/wms/api/invoice/{x['id']}/approve", "body": {}}})
        except Exception as e:
            app.logger.warning("mobile approvals: %s", e)
        finally:
            cur.close(); c.close()
        return out

    @app.route(API + "/approvals")
    def m_approvals():
        r = need_login()
        if r: return r
        return jsonify({"ok": True, "data": _rows(_approvals())})


    # ── MUA HANG ───────────────────────────────────────────────────────
    PROC_SQL = {
        "prs": ("""SELECT pr.id, pr.pr_no as code, pr.status, pr.total_amount as amount, pr.created_at,
                    s.name as supplier_name, w.name as warehouse_name, u.full_name as creator,
                    (SELECT COUNT(*) FROM pr_lines WHERE pr_id=pr.id) as line_count
                FROM purchase_requests pr LEFT JOIN suppliers s ON pr.supplier_id=s.id
                LEFT JOIN warehouses w ON pr.warehouse_id=w.id LEFT JOIN users u ON pr.requested_by=u.id
                WHERE (pr.pr_no LIKE %s OR COALESCE(s.name,'') LIKE %s)""", "pr", "PR_STATUS_LABEL"),
        "pos": ("""SELECT po.id, po.po_no as code, po.status, po.total_amount as amount, po.created_at,
                    s.name as supplier_name, w.name as warehouse_name,
                    (SELECT COALESCE(SUM(quantity),0) FROM po_lines WHERE po_id=po.id) as total_ordered,
                    (SELECT COALESCE(SUM(qty_received),0) FROM po_lines WHERE po_id=po.id) as total_received
                FROM purchase_orders po LEFT JOIN suppliers s ON po.supplier_id=s.id
                LEFT JOIN warehouses w ON po.warehouse_id=w.id
                WHERE (po.po_no LIKE %s OR COALESCE(s.name,'') LIKE %s)""", "po", "PO_STATUS_LABEL"),
        "grns": ("""SELECT gr.id, gr.grn_no as code, IF(gr.movement_id IS NULL OR gr.movement_id=0,'pending_inbound','posted') as status,
                    NULL as amount, gr.created_at, s.name as supplier_name, w.name as warehouse_name, po.po_no,
                    gr.delivery_note_no, (SELECT sm.doc_no FROM stock_movements sm WHERE sm.id=gr.movement_id) as movement_doc_no
                FROM goods_receipts gr LEFT JOIN suppliers s ON gr.supplier_id=s.id
                LEFT JOIN warehouses w ON gr.warehouse_id=w.id LEFT JOIN purchase_orders po ON gr.po_id=po.id
                WHERE (gr.grn_no LIKE %s OR COALESCE(s.name,'') LIKE %s)""", "gr", None),
        "invoices": ("""SELECT si.id, si.invoice_no as code, si.status, si.total_amount as amount, si.created_at,
                    s.name as supplier_name, po.po_no, si.paid_amount
                FROM supplier_invoices si LEFT JOIN suppliers s ON si.supplier_id=s.id
                LEFT JOIN purchase_orders po ON si.po_id=po.id
                WHERE (si.invoice_no LIKE %s OR COALESCE(s.name,'') LIKE %s)""", "si", None),
    }
    PROC_SQL["payments"] = ("""SELECT sp.id, sp.payment_no as code, 'paid' as status, sp.amount, sp.created_at, s.name as supplier_name,
                si.invoice_no as po_no, sp.payment_method, sp.payment_date, sp.reference
            FROM supplier_payments sp LEFT JOIN suppliers s ON sp.supplier_id=s.id LEFT JOIN supplier_invoices si ON sp.invoice_id=si.id
            WHERE (sp.payment_no LIKE %s OR COALESCE(s.name,'') LIKE %s)""", "sp", None)
    PROC_SQL["returns"] = ("""SELECT sr.id, sr.return_no as code, sr.status, sr.total_amount as amount, sr.created_at, s.name as supplier_name,
                w.name as warehouse_name, po.po_no, sr.reason
            FROM supplier_returns sr LEFT JOIN suppliers s ON sr.supplier_id=s.id LEFT JOIN warehouses w ON sr.warehouse_id=w.id
            LEFT JOIN purchase_orders po ON sr.po_id=po.id
            WHERE (sr.return_no LIKE %s OR COALESCE(s.name,'') LIKE %s)""", "sr", None)
    INV_LABEL = {"draft": "Nháp", "verified": "Đã kiểm", "approved": "Đã duyệt", "partial_paid": "Thanh toán 1 phần", "paid": "Đã thanh toán", "cancelled": "Đã hủy"}
    GRN_LABEL = {"pending_inbound": "Chờ nhập kho", "posted": "Đã nhập kho"}

    @app.route(API + "/procurement/<kind>")
    def m_procurement(kind):
        r = need_login()
        if r: return r
        if kind not in PROC_SQL: return jsonify({"ok": False, "error": "Loại không hợp lệ"}), 404
        if not (H("procurement_role_ok")() or H("is_super")() or (kind in ("pos", "grns") and H("can_receive_po")())):
            return jsonify({"ok": False, "error": "Không có quyền phân hệ Mua hàng"}), 403
        sql, alias, lbl = PROC_SQL[kind]
        q = (request.args.get("q") or "").strip()
        status = request.args.get("status", "")
        params = [f"%{q}%", f"%{q}%"]
        if status == "receivable":
            sql += f" AND {alias}.status IN ('confirmed','partial_received')"
        elif status == "payable" and kind == "invoices":
            sql += " AND si.status IN ('approved','partial_paid')"
        elif status and kind not in ("grns", "payments"):
            sql += f" AND {alias}.status=%s"; params.append(status)
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            cur.execute(sql + f" ORDER BY {alias}.id DESC LIMIT 150", params)
            rows = cur.fetchall()
        finally:
            cur.close(); c.close()
        labels = ctx.get(lbl, {}) if lbl else {}
        for x in rows:
            x.setdefault("name", x.get("code"))
            st = x.get("status")
            x["status_label"] = (GRN_LABEL.get(st) if kind == "grns" else INV_LABEL.get(st, st) if kind == "invoices"
                                 else "Đã chi" if kind == "payments" else (labels.get(st) or VN_STATUS.get(st, st)))
        return jsonify({"ok": True, "data": _rows(rows)})


    # ── MUA HANG: cong no NCC ─────────────────────────────────────────
    @app.route(API + "/supplier-balance")
    def m_supplier_balance():
        r = need_login()
        if r: return r
        if not H("procurement_role_ok")(): return jsonify({"ok": False, "error": "Không có quyền"}), 403
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            cur.execute("""SELECT s.id, s.code, s.name, COALESCE(inv.total_inv,0) as total_invoiced, COALESCE(inv.total_paid,0) as total_paid,
                    COALESCE(inv.total_inv,0)-COALESCE(inv.total_paid,0) as balance, COALESCE(inv.n,0) as invoice_count
                FROM suppliers s LEFT JOIN (SELECT supplier_id, SUM(total_amount) as total_inv, SUM(paid_amount) as total_paid, COUNT(*) as n
                    FROM supplier_invoices WHERE status!='cancelled' GROUP BY supplier_id) inv ON s.id=inv.supplier_id
                WHERE s.active=1 AND (COALESCE(inv.total_inv,0)>0 OR COALESCE(inv.total_paid,0)>0) ORDER BY balance DESC""")
            rows = cur.fetchall()
        finally:
            cur.close(); c.close()
        return jsonify({"ok": True, "data": _rows(rows)})

    # ── KHO: thue bao dau vao, bao cao, dashboard ─────────────────────
    @app.route(API + "/subscriptions")
    def m_subscriptions():
        r = need_login()
        if r: return r
        if H("get_role")() in ("technician", "noc", "rma", "team_leader"): return jsonify({"ok": False, "error": "Không có quyền"}), 403
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            cur.execute("""SELECT s.id, s.contract_no, s.term_months, s.start_date, s.end_date, s.monthly_cost, s.status, s.notes,
                    p.code AS product_code, p.name AS product_name, sup.name AS supplier_name, w.name as warehouse_name,
                    DATEDIFF(s.end_date, CURDATE()) AS days_left
                FROM input_subscriptions s JOIN products p ON s.product_id=p.id LEFT JOIN suppliers sup ON s.supplier_id=sup.id
                LEFT JOIN warehouses w ON s.warehouse_id=w.id
                ORDER BY (s.status='active') DESC, s.end_date ASC""")
            rows = cur.fetchall()
        finally:
            cur.close(); c.close()
        for x in rows: x["status_label"] = VN_STATUS.get(x["status"], x["status"])
        return jsonify({"ok": True, "data": _rows(rows)})

    @app.route(API + "/wms-report")
    def m_wms_report():
        r = need_login()
        if r: return r
        if H("get_role")() in ("sales", "sales_manager"): return jsonify({"ok": False, "error": "Không có quyền"}), 403
        c = get_db(); cur = c.cursor(dictionary=True)
        out = {}
        try:
            cur.execute("SELECT status, COUNT(*) n FROM serial_items GROUP BY status")
            out["serial_status"] = [{"status": x["status"], "label": VN_STATUS.get(x["status"], x["status"]), "n": x["n"]} for x in cur.fetchall()]
            cur.execute("""SELECT type, COUNT(*) n FROM stock_movements WHERE created_at >= DATE_SUB(CURDATE(), INTERVAL 30 DAY) GROUP BY type""")
            out["movements_30d"] = cur.fetchall()
            cur.execute("SELECT COUNT(*) n FROM stock_movements WHERE status='in_transit'")
            out["in_transit"] = cur.fetchone()["n"]
            cur.execute("""SELECT w.name as warehouse, p.code, p.name as product, p.uom, sb.quantity, p.min_stock
                FROM stock_balance sb JOIN products p ON sb.product_id=p.id JOIN warehouses w ON sb.warehouse_id=w.id
                WHERE sb.quantity <= p.min_stock AND p.min_stock > 0 ORDER BY sb.quantity LIMIT 50""")
            out["low_stock"] = cur.fetchall()
            cur.execute("""SELECT p.group_type, p.code, p.name, SUM(si.status='in_stock') as in_stock, SUM(si.status='installed') as installed,
                    SUM(si.status='allocated') as allocated, SUM(si.status IN ('recovered','rma')) as returned, COUNT(*) as total
                FROM serial_items si JOIN products p ON si.product_id=p.id GROUP BY p.id ORDER BY total DESC LIMIT 100""")
            out["serial_by_product"] = cur.fetchall()
            cur.execute("""SELECT w.name as warehouse, COUNT(DISTINCT sb.product_id) as products, COALESCE(SUM(sb.quantity),0) as qty
                FROM warehouses w LEFT JOIN stock_balance sb ON sb.warehouse_id=w.id AND sb.quantity<>0 WHERE w.active=1
                GROUP BY w.id ORDER BY qty DESC""")
            out["by_warehouse"] = cur.fetchall()
            cur.execute("""SELECT u.full_name as technician, COUNT(DISTINCT CASE WHEN si.status='allocated' THEN si.id END) as holding,
                    COUNT(DISTINCT wo.id) as completed_wo FROM users u
                LEFT JOIN serial_items si ON si.technician_user_id=u.id
                LEFT JOIN work_orders wo ON wo.technician_user_id=u.id AND wo.status='completed'
                WHERE u.role='technician' AND u.active=1 GROUP BY u.id ORDER BY holding DESC""")
            out["by_technician"] = cur.fetchall()
            try:
                out["device_location"] = H("device_location_stats")(cur)
            except Exception:
                pass
        finally:
            cur.close(); c.close()
        return jsonify({"ok": True, "data": {k: (_rows(v) if isinstance(v, list) and v and isinstance(v[0], dict) else v) for k, v in out.items()}})

    @app.route(API + "/wo-material/<int:wm_id>/serials")
    def m_wo_material_serials(wm_id):
        """Serial con trong kho cua KTV phu trach WO - de chon khi dieu chuyen."""
        r = need_login()
        if r: return r
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            cur.execute("""SELECT wm.product_id, wm.quantity, u.warehouse_id FROM wo_materials wm JOIN work_orders wo ON wm.wo_id=wo.id
                LEFT JOIN users u ON wo.technician_user_id=u.id WHERE wm.id=%s""", (wm_id,))
            m = cur.fetchone()
            if not m: return jsonify({"ok": False, "error": "Không tìm thấy dòng vật tư"})
            if not m["warehouse_id"]: return jsonify({"ok": False, "error": "KTV phụ trách WO chưa được gán kho"})
            cur.execute("""SELECT id, serial as name, serial, mac, status FROM serial_items
                WHERE product_id=%s AND warehouse_id=%s AND status IN ('in_stock','allocated') ORDER BY serial LIMIT 500""",
                (m["product_id"], m["warehouse_id"]))
            rows = cur.fetchall()
        finally:
            cur.close(); c.close()
        return jsonify({"ok": True, "data": _rows(rows), "need": float(m["quantity"] or 0)})

    # ── DANH MUC (cho o chon tren form) ────────────────────────────────
    MODE_SQL = "COALESCE(pg.stock_mode, CASE p.group_type WHEN 'A' THEN 'serial' WHEN 'C' THEN 'cable' WHEN 'D' THEN 'subscription' ELSE 'qty' END)"
    LOOKUPS = {
        "products": (f"""SELECT p.id, p.code, p.name, p.uom, p.group_type, {MODE_SQL} as stock_mode
            FROM products p LEFT JOIN product_groups pg ON p.group_type=pg.code
            WHERE p.active=1 AND (p.code LIKE %s OR p.name LIKE %s) ORDER BY p.name LIMIT 60""", 2),
        "suppliers": ("SELECT id, code, name FROM suppliers WHERE active=1 AND (code LIKE %s OR name LIKE %s) ORDER BY name LIMIT 60", 2),
        "warehouses": ("SELECT id, code, name, type, parent_id FROM warehouses WHERE active=1 AND (code LIKE %s OR name LIKE %s) ORDER BY name LIMIT 200", 2),
        "technicians": ("""SELECT id, full_name as name, role, warehouse_id FROM users WHERE active=1
            AND role IN ('technician','team_leader','noc','rma') AND full_name LIKE %s ORDER BY full_name LIMIT 100""", 1),
        "users": ("SELECT id, full_name as name, role FROM users WHERE active=1 AND full_name LIKE %s ORDER BY full_name LIMIT 100", 1),
        "sales": ("SELECT id, full_name as name, role FROM users WHERE active=1 AND role IN ('sales','sales_manager') AND full_name LIKE %s ORDER BY full_name", 1),
        "service_types": ("SELECT id, code, name FROM service_types WHERE active=1 AND name LIKE %s ORDER BY name", 1),
        "service_groups": ("SELECT id, code, name, vat_rate FROM crm_service_groups WHERE active=1 AND name LIKE %s ORDER BY sort_order, name", 1),
        "services": ("""SELECT s.id, s.code, s.name, s.service_group, s.spec, s.unit, s.default_price, s.monthly_price,
                s.default_discount_pct, g.name as group_name, COALESCE(g.vat_rate, 10) as vat_rate
            FROM crm_services s LEFT JOIN crm_service_groups g ON s.group_id=g.id
            WHERE s.active=1 AND (s.code LIKE %s OR s.name LIKE %s) ORDER BY g.sort_order, s.name LIMIT 100""", 2),
        "provinces": ("SELECT province_name as id, province_name as name, code FROM crm_province_codes WHERE province_name LIKE %s ORDER BY province_name", 1),
        "sites": ("""SELECT id, site_code as code, site_name as name, address, province, contact_name, contact_phone
            FROM customer_sites WHERE customer_id=%s AND (site_name LIKE %s OR address LIKE %s) ORDER BY id""", -2),
        "contracts": ("""SELECT id, contract_no as code, contract_no as name, service_summary, total_value
            FROM contracts WHERE customer_id=%s AND status='active' AND contract_no LIKE %s ORDER BY id DESC""", -1),
        "quotations": ("""SELECT id, code, code as name, grand_total, status FROM quotations
            WHERE customer_id=%s AND status IN ('approved','sent','accepted') AND code LIKE %s ORDER BY id DESC""", -1),
        "accepted_quotations": ("""SELECT id, code, code as name, grand_total, status FROM quotations q
            WHERE customer_id=%s AND status IN ('approved','sent','accepted') AND code LIKE %s
              AND NOT EXISTS (SELECT 1 FROM contracts ct WHERE ct.quotation_id=q.id AND ct.parent_contract_id IS NULL)
            ORDER BY id DESC""", -1),
        # Bao gia da duyet chua co hop dong (moi khach hang) - hop dong chi tao tu day
        "contract_quotations": ("""SELECT q.id, q.code, CONCAT(q.code,' — ',cu.name) as name, q.grand_total, q.status,
                q.customer_id, cu.name as customer_name
            FROM quotations q JOIN customers cu ON q.customer_id=cu.id
            WHERE q.status IN ('approved','sent','accepted') AND (q.code LIKE %s OR cu.name LIKE %s)
              AND NOT EXISTS (SELECT 1 FROM contracts ct WHERE ct.quotation_id=q.id AND ct.parent_contract_id IS NULL)
            ORDER BY q.id DESC LIMIT 100""", 2),
        "customers": ("""SELECT id, code, name, address FROM customers WHERE (name LIKE %s OR code LIKE %s OR tax_code LIKE %s)
            ORDER BY name LIMIT 60""", 3),
        "crm_wos": ("""SELECT w.id, w.wo_code as code, CONCAT(w.wo_code,' — ',cu.name) as name, cu.name as customer_name,
                w.install_address FROM crm_work_orders w JOIN customers cu ON w.customer_id=cu.id
            WHERE w.status IN ('approved','in_progress') AND (w.wo_code LIKE %s OR cu.name LIKE %s) ORDER BY w.id DESC LIMIT 60""", 2),
    }

    @app.route(API + "/lookup/<kind>")
    def m_lookup(kind):
        r = need_login()
        if r: return r
        if kind not in LOOKUPS: return jsonify({"ok": False, "error": "Danh mục không hợp lệ"}), 404
        sql, n = LOOKUPS[kind]
        like = f"%{(request.args.get('q') or '').strip()}%"
        if n < 0:   # danh muc theo khach hang
            cid = request.args.get("customer_id")
            if not cid: return jsonify({"ok": True, "data": []})
            params = [cid] + [like] * (-n)
        else:
            params = [like] * n
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            cur.execute(sql, params)
            rows = cur.fetchall()
        except Exception as e:
            app.logger.warning("mobile lookup %s: %s", kind, e)
            rows = []
        finally:
            cur.close(); c.close()
        return jsonify({"ok": True, "data": _rows(rows)})

    @app.route(API + "/serial-resolve")
    def m_serial_resolve():
        """Quet serial khi lap phieu xuat: tra ve serial con trong kho nguon."""
        r = need_login()
        if r: return r
        code = ctx["serial_from_code"](request.args.get("code") or "").strip()   # nhan ca noi dung tem QR
        wh = request.args.get("warehouse_id")
        if not code: return jsonify({"ok": False, "error": "Thiếu serial"})
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            cur.execute("""SELECT si.id, si.serial, si.mac, si.status, si.warehouse_id, si.product_id,
                    p.code as product_code, p.name as product_name, w.name as warehouse_name
                FROM serial_items si JOIN products p ON si.product_id=p.id LEFT JOIN warehouses w ON si.warehouse_id=w.id
                WHERE si.serial=%s OR si.mac=%s LIMIT 1""", (code, code))
            it = cur.fetchone()
        finally:
            cur.close(); c.close()
        if not it: return jsonify({"ok": False, "error": f"Không tìm thấy serial {code}"})
        if it["status"] != "in_stock":
            return jsonify({"ok": False, "error": f"Serial {it['serial']} đang ở trạng thái \"{VN_STATUS.get(it['status'], it['status'])}\" — không xuất được"})
        if wh and str(it["warehouse_id"]) != str(wh):
            return jsonify({"ok": False, "error": f"Serial {it['serial']} đang ở {it['warehouse_name'] or 'kho khác'}, không thuộc kho xuất"})
        return jsonify({"ok": True, "data": _row(it)})

    @app.route(API + "/ticket-meta")
    def m_ticket_meta():
        r = need_login()
        if r: return r
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            cur.execute("SELECT priority, response_hours, resolve_hours FROM sla_rules ORDER BY priority")
            sla = cur.fetchall()
            cur.execute("SELECT DISTINCT category FROM tickets WHERE category<>'' ORDER BY category LIMIT 50")
            cats = [x["category"] for x in cur.fetchall()]
        except Exception:
            sla, cats = [], []
        finally:
            cur.close(); c.close()
        return jsonify({"ok": True, "data": {"sla": _rows(sla), "categories": cats}})



    # ── TAI FILE (Excel / Word / PDF / file dinh kem) ─────────────────
    # App xin 1 link ky so song 5 phut cho 1 duong dan GET noi bo; trinh duyet
    # dien thoai mo link -> may chu chay dung route do voi quyen cua user.
    # Khong tao cookie phien web, link chi dung cho dung duong dan da ky.
    dl_ser = URLSafeTimedSerializer(app.secret_key, salt="lewutech-mobile-dl-v1")

    @app.route(API + "/download-link", methods=["POST"])
    def m_download_link():
        r = need_login()
        if r: return r
        path = ((request.json or {}).get("path") or "").strip()
        if not path.startswith("/") or path.startswith("//") or path.startswith(API):
            return jsonify({"ok": False, "error": "Đường dẫn không hợp lệ"})
        u = _load_user(session["user_id"])
        tok = dl_ser.dumps({"uid": u["id"], "pw": _pw_tag(u["password_hash"]), "p": path})
        return jsonify({"ok": True, "url": f"{API}/dl?t={tok}"})

    @app.route(API + "/dl")
    def m_download():
        try:
            data = dl_ser.loads(request.args.get("t", ""), max_age=300)
        except Exception:
            return "Link tải đã hết hạn — mở lại từ app", 403
        user = _load_user(data.get("uid"))
        if not user or _pw_tag(user["password_hash"]) != data.get("pw"):
            return "Không có quyền", 403
        path = data["p"]
        from urllib.parse import urlsplit
        sp = urlsplit(path)
        adapter = app.url_map.bind("localhost")
        try:
            endpoint, args = adapter.match(sp.path, method="GET")
        except Exception:
            return "Không tìm thấy", 404
        g.mobile = True
        with app.test_request_context(sp.path, query_string=sp.query, method="GET"):
            session.clear()
            _fill_session(user)
            g.mobile = True
            rv = app.view_functions[endpoint](**args)
            return app.make_response(rv)

    # ── KINH DOANH: dong bao gia, file hop dong, doanh thu ─────────────
    @app.route(API + "/quotations/<int:qid>/items")
    def m_quote_items(qid):
        r = need_login()
        if r: return r
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            cur.execute("""SELECT q.id, q.code, q.status, q.customer_id, q.valid_days, q.payment_terms, q.sla_terms, q.notes,
                    q.total_amount, q.vat_amount, q.grand_total, cu.name as customer_name
                FROM quotations q JOIN customers cu ON q.customer_id=cu.id WHERE q.id=%s""", (qid,))
            q = cur.fetchone()
            if not q: return jsonify({"ok": False, "error": "Không tìm thấy báo giá"})
            if not H("_qv_sales_ok")(cur, q["customer_id"]): return jsonify({"ok": False, "error": "Không có quyền"}), 403
            ep_ok = "endpoints_ensure" in ctx and ctx["endpoints_ensure"]()
            cur.execute("""SELECT * FROM quotation_items WHERE quotation_id=%s ORDER BY sort_order, id""", (qid,))
            keep = ("id", "service_code", "service_name", "service_group", "spec", "unit", "quantity", "unit_price", "price_type",
                    "discount_pct", "line_total", "vat_rate", "notes", "site_a_id", "site_b_id", "point_a", "point_b",
                    "leasedline_bw_domestic", "leasedline_bw_intl", "leasedline_mpls", "billing_type", "prepaid_months")
            raw = cur.fetchall()
            items = [{k: r.get(k) for k in keep} for r in raw]
            if "combo_components_of" in ctx:
                cm = ctx["combo_components_of"](cur, [r["id"] for r in raw if r.get("is_combo")])
                for it, r in zip(items, raw):
                    it["is_combo"] = bool(r.get("is_combo"))
                    it["components"] = [{k: x.get(k) for k in ("role", "name", "isp", "bw_domestic", "bw_intl", "mpls", "point_a", "point_b")} for x in cm.get(r["id"], [])]
            ep_groups = []; ep_modes = {}
            if ep_ok:
                cur.execute("SELECT code, name, endpoint_mode FROM crm_service_groups WHERE endpoint_mode IN ('single','two')")
                for g in cur.fetchall():
                    for x in (g["code"], g["name"]):
                        if x:
                            ep_modes[str(x).strip().lower()] = g["endpoint_mode"]
                            if g["endpoint_mode"] == "two": ep_groups.append(str(x).strip().lower())
        finally:
            cur.close(); c.close()
        return jsonify({"ok": True, "data": {"quotation": _row(q), "items": _rows(items), "endpoint_groups": ep_groups, "endpoint_modes": ep_modes}})

    @app.route(API + "/contracts/<int:cid>/files")
    def m_contract_files(cid):
        r = need_login()
        if r: return r
        if not H("_contract_access")(cid): return jsonify({"ok": False, "error": "Không có quyền"}), 403
        _bc = "COALESCE(ct.bundled,0)" if ("contract_ext_ensure" in ctx and ctx["contract_ext_ensure"]()) else "0"
        _bc2 = _bc.replace("ct.", "")
        c = get_db(); cur = c.cursor(dictionary=True)
        addenda = []; can_sign = False
        try:
            cur.execute(f"""SELECT ct.id, ct.contract_no, ct.status, ct.customer_id, ct.quotation_id, ct.parent_contract_id, ct.addendum_no,
                    ct.total_value, ct.start_date, ct.end_date, ct.signed_date, ct.payment_cycle, cu.name as customer_name,
                    {_bc} as bundled, p.contract_no as parent_no
                FROM contracts ct JOIN customers cu ON ct.customer_id=cu.id LEFT JOIN contracts p ON ct.parent_contract_id=p.id
                WHERE ct.id=%s""", (cid,))
            ct = cur.fetchone()
            kind = "telecom"
            if ct:
                try:
                    kind = H("quotation_contract_kind")(cur, ct.get("quotation_id")) or "telecom"
                except Exception:
                    kind = "telecom"
                cur.execute(f"""SELECT id, contract_no, addendum_no, status, {_bc2} as bundled FROM contracts
                    WHERE parent_contract_id=%s ORDER BY id""", (cid,))
                addenda = cur.fetchall()
                role = H("get_role")()
                can_sign = role in ctx.get("CRM_MANAGER_ROLES", []) or H("is_admin")() or (role == "sales" and H("_qv_sales_ok")(cur, ct["customer_id"]))
        finally:
            cur.close(); c.close()
        return jsonify({"ok": True, "data": {"contract": _row(ct), "files": H("list_contract_files")(cid),
                                             "kind": kind, "addenda": _rows(addenda), "can_sign": bool(can_sign)}})

    @app.route(API + "/revenue")
    def m_revenue():
        r = need_login()
        if r: return r
        if not H("has_module")("crm"): return jsonify({"ok": False, "error": "Không có quyền"}), 403
        year = request.args.get("year") or str(datetime.date.today().year)
        month = request.args.get("month") or ""
        c = get_db(); cur = c.cursor(dictionary=True)
        out = {}
        try:
            base = """SELECT w.id, w.wo_code, w.status, COALESCE(w.approved_at,w.created_at) as at, cu.name as customer_name,
                    w.service_type, q.code as quote_code, q.grand_total, u.full_name as sales_name
                FROM crm_work_orders w JOIN customers cu ON w.customer_id=cu.id
                LEFT JOIN quotations q ON w.quotation_id=q.id LEFT JOIN users u ON w.sales_user_id=u.id WHERE """
            for key, st, dcol in (("real", "('approved','in_progress','completed')", "COALESCE(w.approved_at,w.created_at)"),
                                  ("estimate", "('draft','pending_approval')", "w.created_at")):
                sql = base + f"w.status IN {st} AND YEAR({dcol})=%s"; params = [year]
                if month: sql += f" AND MONTH({dcol})=%s"; params.append(month)
                cur.execute(sql + f" ORDER BY {dcol} DESC LIMIT 300", params)
                out[key] = _rows(cur.fetchall())
                cur.execute(f"""SELECT DATE_FORMAT({dcol},'%Y-%m') as ym, COUNT(*) as wo_count, SUM(COALESCE(q.grand_total,0)) as total
                    FROM crm_work_orders w LEFT JOIN quotations q ON w.quotation_id=q.id
                    WHERE w.status IN {st} AND YEAR({dcol})=%s GROUP BY ym ORDER BY ym""", (year,))
                out[key + "_monthly"] = _rows(cur.fetchall())
            cur.execute("""SELECT COALESCE(u.full_name,'(Chưa gán)') as sales_name, COUNT(*) as wo_count, SUM(COALESCE(q.grand_total,0)) as total
                FROM crm_work_orders w LEFT JOIN quotations q ON w.quotation_id=q.id LEFT JOIN users u ON w.sales_user_id=u.id
                WHERE w.status IN ('approved','in_progress','completed') AND YEAR(COALESCE(w.approved_at,w.created_at))=%s
                GROUP BY u.id, u.full_name ORDER BY total DESC""", (year,))
            out["by_sales"] = _rows(cur.fetchall())
        finally:
            cur.close(); c.close()
        return jsonify({"ok": True, "data": out})


    # ── KY THUAT & HO TRO: RMA, dashboard ticket; doi mat khau ─────────
    RMA_LABEL = {"received": "Đã nhận", "sent_to_supplier": "Đã gửi NCC", "repaired": "Đã sửa", "replaced": "Đã đổi mới", "disposed": "Thanh lý"}

    @app.route(API + "/rma")
    def m_rma():
        r = need_login()
        if r: return r
        st = request.args.get("status", "")
        sql = """SELECT r.id, r.ticket_no, r.status, r.issue_description as issue, r.resolution, r.created_at, si.serial, p.name as product_name,
                u.full_name as creator_name, s.name as supplier_name
            FROM rma_tickets r JOIN serial_items si ON r.serial_item_id=si.id JOIN products p ON si.product_id=p.id
            JOIN users u ON r.created_by=u.id LEFT JOIN suppliers s ON r.supplier_id=s.id WHERE 1=1"""
        params = []
        if st == "open": sql += " AND r.status IN ('received','sent_to_supplier')"
        elif st: sql += " AND r.status=%s"; params.append(st)
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            cur.execute(sql + " ORDER BY r.created_at DESC LIMIT 200", params); rows = cur.fetchall()
        finally:
            cur.close(); c.close()
        for x in rows: x["status_label"] = RMA_LABEL.get(x["status"], x["status"])
        return jsonify({"ok": True, "data": _rows(rows)})

    @app.route(API + "/ticket-dashboard")
    def m_ticket_dashboard():
        r = need_login()
        if r: return r
        if not H("has_module")("ticket"): return jsonify({"ok": False, "error": "Không có quyền"}), 403
        c = get_db(); cur = c.cursor(dictionary=True)
        out = {}
        try:
            for k, q in (("open", "status='open'"), ("in_progress", "status IN ('assigned','in_progress')"),
                         ("p1", "priority='P1' AND status NOT IN ('closed','cancelled','resolved')"),
                         ("breached", "sla_resolve_breached=1 AND status NOT IN ('closed','cancelled')"),
                         ("wait_confirm", "status='resolved' AND customer_confirmed=0")):
                cur.execute(f"SELECT COUNT(*) as v FROM tickets WHERE {q}"); out[k] = cur.fetchone()["v"]
            cur.execute("SELECT priority, COUNT(*) as n FROM tickets WHERE status NOT IN ('closed','cancelled') GROUP BY priority ORDER BY priority")
            out["by_priority"] = _rows(cur.fetchall())
            cur.execute("""SELECT t.id, t.ticket_no, t.title, t.priority, t.status, t.sla_resolve_due, c.name as customer_name, u.full_name as assigned_name
                FROM tickets t JOIN customers c ON t.customer_id=c.id LEFT JOIN users u ON t.assigned_to=u.id
                WHERE t.status NOT IN ('closed','cancelled','resolved') AND t.sla_resolve_due < NOW() ORDER BY t.sla_resolve_due LIMIT 30""")
            out["overdue"] = _rows(cur.fetchall())
            cur.execute("""SELECT COALESCE(u.full_name,'(Chưa phân công)') as name, COUNT(*) as n FROM tickets t LEFT JOIN users u ON t.assigned_to=u.id
                WHERE t.status NOT IN ('closed','cancelled','resolved') GROUP BY u.id, u.full_name ORDER BY n DESC""")
            out["by_assignee"] = _rows(cur.fetchall())
            cur.execute("SELECT priority, response_hours, resolve_hours FROM sla_rules ORDER BY priority")
            out["sla"] = _rows(cur.fetchall())
        finally:
            cur.close(); c.close()
        return jsonify({"ok": True, "data": out})

    @app.route(API + "/me/password", methods=["POST"])
    def m_change_password():
        r = need_login()
        if r: return r
        d = request.json or {}
        old, new = d.get("old_password") or "", d.get("new_password") or ""
        if len(new) < 6: return jsonify({"ok": False, "error": "Mật khẩu mới tối thiểu 6 ký tự"})
        u = _load_user(session["user_id"])
        if not u or u["password_hash"] != hash_pass(old): return jsonify({"ok": False, "error": "Mật khẩu hiện tại không đúng"})
        c = get_db(); cur = c.cursor()
        try:
            cur.execute("UPDATE users SET password_hash=%s WHERE id=%s", (hash_pass(new), u["id"])); c.commit()
        finally:
            cur.close(); c.close()
        H("log_action")("Đổi mật khẩu (app)", "users", u["id"])
        u["password_hash"] = hash_pass(new)
        return jsonify({"ok": True, "token": make_token(u)})


    # ── THONG BAO DAY (Firebase Cloud Messaging) cho Android & iOS ─────
    # App gui FCM token len /push/register; moi lan he thong goi notify()
    # (giao WO, cho duyet, phieu chuyen den...) se day ve dien thoai cua
    # nguoi nhan. Can file service account Firebase tren may chu:
    #   WMS_FIREBASE_CREDENTIALS=/duong/dan.json  (mac dinh /opt/wms/firebase-service-account.json)
    # va: pip install firebase-admin. Thieu 1 trong 2 -> tu tat, khong loi.
    import threading
    push_state = {"app": None, "error": None, "checked": False}

    def _ensure_push_table():
        try:
            c = get_db(); cur = c.cursor()
            cur.execute("""CREATE TABLE IF NOT EXISTS mobile_push_tokens (
                id INT AUTO_INCREMENT PRIMARY KEY, user_id INT NOT NULL, token VARCHAR(255) NOT NULL,
                platform VARCHAR(10), app_version VARCHAR(20), created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP, last_error VARCHAR(255),
                UNIQUE KEY uq_token (token), KEY idx_user (user_id))""")
            c.commit(); cur.close(); c.close()
        except Exception as e:
            app.logger.warning("mobile_push_tokens: %s", e)

    def _cred_path():
        return os.environ.get("WMS_FIREBASE_CREDENTIALS") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "firebase-service-account.json")

    def _fcm_reload():
        """Doc lai file service account (sau khi Quan tri tai len file moi o Cau hinh chung › Thong bao day)."""
        old = push_state.get("app")
        if old is not None:
            try:
                import firebase_admin
                firebase_admin.delete_app(old)
            except Exception:
                pass
        push_state.update({"app": None, "error": None, "checked": False})
        return _fcm()

    def _fcm():
        if push_state["checked"]:
            return push_state["app"]
        push_state["checked"] = True
        path = _cred_path()
        if not os.path.exists(path):
            push_state["error"] = f"Chưa có file service account Firebase ({path})"
            return None
        try:
            import firebase_admin
            from firebase_admin import credentials
            push_state["app"] = firebase_admin.initialize_app(credentials.Certificate(path), name="lewutech-push")
        except Exception as e:
            push_state["error"] = f"Không khởi tạo được Firebase: {e}"
        return push_state["app"]

    def send_push(user_ids, title, body, link=None, ntype="info"):
        """Gui thong bao toi moi thiet bi cua cac user; tra ve (so gui OK, so loi)."""
        fa = _fcm()
        if not fa or not user_ids:
            return 0, 0
        from firebase_admin import messaging
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            ph = ",".join(["%s"] * len(user_ids))
            cur.execute(f"SELECT id, user_id, token FROM mobile_push_tokens WHERE user_id IN ({ph})", tuple(user_ids))
            toks = cur.fetchall()
            unread = {}
            for uid in set(t["user_id"] for t in toks):
                cur.execute("SELECT COUNT(*) n FROM notifications WHERE user_id=%s AND is_read=0", (uid,))
                unread[uid] = int(cur.fetchone()["n"])
        finally:
            cur.close(); c.close()
        ok = fail = 0
        dead = []
        for t in toks:
            msg = messaging.Message(
                token=t["token"],
                notification=messaging.Notification(title=title[:180], body=(body or "")[:400]),
                data={"link": link or "", "type": ntype or "info"},
                android=messaging.AndroidConfig(priority="high", notification=messaging.AndroidNotification(sound="default")),
                apns=messaging.APNSConfig(payload=messaging.APNSPayload(aps=messaging.Aps(sound="default", badge=unread.get(t["user_id"], 0)))),
            )
            try:
                messaging.send(msg, app=fa); ok += 1
            except (messaging.UnregisteredError, messaging.SenderIdMismatchError):
                dead.append(t["id"]); fail += 1
            except Exception as e:
                app.logger.warning("FCM gui loi: %s", e); fail += 1
                push_state["last_send_error"] = str(e)[:255]
                try:
                    c2 = get_db(); cu2 = c2.cursor()
                    cu2.execute("UPDATE mobile_push_tokens SET last_error=%s WHERE id=%s", (str(e)[:255], t["id"]))
                    c2.commit(); cu2.close(); c2.close()
                except Exception:
                    pass
        if dead:
            try:
                c = get_db(); cur = c.cursor()
                cur.execute(f"DELETE FROM mobile_push_tokens WHERE id IN ({','.join(['%s'] * len(dead))})", tuple(dead))
                c.commit(); cur.close(); c.close()
            except Exception:
                pass
        return ok, fail

    def _push_hook(user_id, ntype, title, message, link_url):
        if not _fcm():
            return
        threading.Thread(target=send_push, args=([user_id], title, message, link_url, ntype), daemon=True).start()

    ctx["PUSH_HOOK"] = _push_hook
    ctx["fcm_app"] = _fcm   # dung chung cho app khach hang (lwt/portal/api.py)
    ctx["fcm_reload"] = _fcm_reload
    ctx["fcm_cred_path"] = _cred_path
    ctx["push_state"] = push_state
    ctx["send_push"] = send_push   # (user_ids, title, body, link, ntype) -> (ok, fail)
    _ensure_push_table()

    @app.route(API + "/push/register", methods=["POST"])
    def m_push_register():
        r = need_login()
        if r: return r
        d = request.json or {}
        tok = (d.get("token") or "").strip()
        if not tok or len(tok) > 255: return jsonify({"ok": False, "error": "Token không hợp lệ"})
        if not push_state.get("table"):
            _ensure_push_table(); push_state["table"] = True
        c = get_db(); cur = c.cursor()
        try:
            cur.execute("""INSERT INTO mobile_push_tokens (user_id, token, platform, app_version) VALUES (%s,%s,%s,%s)
                ON DUPLICATE KEY UPDATE user_id=VALUES(user_id), platform=VALUES(platform), app_version=VALUES(app_version), updated_at=NOW()""",
                (session["user_id"], tok, (d.get("platform") or "")[:10], (d.get("app_version") or "")[:20]))
            c.commit()
        finally:
            cur.close(); c.close()
        return jsonify({"ok": True, "push_enabled": bool(_fcm())})

    @app.route(API + "/push/unregister", methods=["POST"])
    def m_push_unregister():
        r = need_login()
        if r: return r
        tok = ((request.json or {}).get("token") or "").strip()
        c = get_db(); cur = c.cursor()
        try:
            cur.execute("DELETE FROM mobile_push_tokens WHERE token=%s AND user_id=%s", (tok, session["user_id"]))
            c.commit()
        finally:
            cur.close(); c.close()
        return jsonify({"ok": True})

    @app.route(API + "/push/test", methods=["POST"])
    def m_push_test():
        r = need_login()
        if r: return r
        if not _fcm():
            return jsonify({"ok": False, "error": push_state["error"] or "Firebase chưa cấu hình"})
        ok, fail = send_push([session["user_id"]], "LewuTech – thử thông báo", "Nếu bạn thấy tin này, thông báo đẩy đã hoạt động.", "/notifications", "test")
        if not ok:
            return jsonify({"ok": False, "error": "Không gửi được tới thiết bị nào của bạn (mở app, cho phép thông báo rồi thử lại)"})
        return jsonify({"ok": True, "sent": ok, "failed": fail})

    # ── QUAN TRI & DANH MUC (danh sach cho man hinh native) ───────────
    def _is_super(): return H("is_super")()
    def _is_admin(): return H("is_admin")()
    def _not_tech(): return H("get_role")() not in ("technician", "noc", "rma", "team_leader") and H("get_role")() not in ("sales", "sales_manager")
    def _crm(): return H("has_module")("crm") or H("get_role")() in ctx.get("CRM_CATALOG_EXTRA_ROLES", [])
    ADMIN = {
        "users": (_is_admin, """SELECT u.id, u.username, u.full_name, u.role, u.warehouse_id, w.name as warehouse_name,
                u.module_access, u.active FROM users u LEFT JOIN warehouses w ON u.warehouse_id=w.id ORDER BY u.active DESC, u.full_name"""),
        "tax_rates": (lambda: True, "SELECT id, code, name, rate, active FROM tax_rates ORDER BY active DESC, rate"),
        "product_groups": (lambda: True, "SELECT id, code, name, description, stock_mode, sort_order, active FROM product_groups ORDER BY active DESC, sort_order, code"),
        "categories": (lambda: True, "SELECT id, code, name, group_type, description, active FROM product_categories ORDER BY active DESC, group_type, code"),
        "uoms": (lambda: True, "SELECT id, name, sort_order, active FROM units_of_measure ORDER BY active DESC, sort_order, name"),
        "warehouse_types": (lambda: True, "SELECT id, code, label as name, is_system, sort_order FROM warehouse_types ORDER BY sort_order, label"),
        "warehouses": (lambda: True, """SELECT w.id, w.code, w.name, w.type, w.parent_id, p.name as parent_name, w.address, w.active,
                u.full_name as owner_name FROM warehouses w LEFT JOIN warehouses p ON w.parent_id=p.id
                LEFT JOIN users u ON w.owner_user_id=u.id ORDER BY w.active DESC, w.name"""),
        "products": (lambda: True, """SELECT p.id, p.code, p.name, p.group_type, p.uom, p.uom_secondary, p.category_id,
                c.name as category_name, p.min_stock, p.active FROM products p LEFT JOIN product_categories c ON p.category_id=c.id
                ORDER BY p.active DESC, p.name"""),
        "suppliers": (lambda: True, "SELECT id, code, name, tax_code, phone, email, address, contact_person, website, active FROM suppliers ORDER BY active DESC, name"),
        "service_groups": (_crm, "SELECT id, code, name, description, sort_order, vat_rate, is_telecom, active FROM crm_service_groups ORDER BY active DESC, sort_order, name"),
        "services": (_crm, """SELECT s.id, s.code, s.name, s.group_id, g.name as group_name, s.service_group, s.spec, s.unit, s.setup_fee,
                s.monthly_price, s.default_discount_pct, s.min_contract_months, s.billing_cycle, s.description, s.active
                FROM crm_services s LEFT JOIN crm_service_groups g ON s.group_id=g.id ORDER BY s.active DESC, g.sort_order, s.name"""),
        "provinces": (_crm, "SELECT id, province_name as name, code FROM crm_province_codes ORDER BY province_name"),
    }

    @app.route(API + "/admin/<entity>")
    def m_admin_list(entity):
        r = need_login()
        if r: return r
        if entity not in ADMIN: return jsonify({"ok": False, "error": "Danh mục không hợp lệ"}), 404
        allow, sql = ADMIN[entity]
        if not allow(): return jsonify({"ok": False, "error": "Không có quyền"}), 403
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            cur.execute(sql)
            rows = cur.fetchall()
        except Exception as e:
            app.logger.warning("mobile admin %s: %s", entity, e)
            # Cot tuy chon (active/is_telecom/min_stock...) co the chua co tren DB cu -> lay toan bo cot
            table = {"users": "users", "tax_rates": "tax_rates", "product_groups": "product_groups", "categories": "product_categories",
                     "uoms": "units_of_measure", "warehouse_types": "warehouse_types", "warehouses": "warehouses", "products": "products",
                     "suppliers": "suppliers", "service_groups": "crm_service_groups", "services": "crm_services", "provinces": "crm_province_codes"}[entity]
            cur.execute(f"SELECT * FROM {table}")
            rows = cur.fetchall()
            for x in rows:
                x.pop("password_hash", None)
                if "label" in x and "name" not in x: x["name"] = x["label"]
                if "province_name" in x and "name" not in x: x["name"] = x["province_name"]
        finally:
            cur.close(); c.close()
        return jsonify({"ok": True, "data": _rows(rows)})

    @app.route(API + "/admin/audit-log")
    def m_audit_log():
        r = need_login()
        if r: return r
        if not _is_admin(): return jsonify({"ok": False, "error": "Không có quyền"}), 403
        page = max(1, int(request.args.get("page") or 1))
        q = (request.args.get("q") or "").strip()
        sql = """SELECT al.id, al.action, al.table_name, al.record_id, al.ip_address, al.created_at, u.username, u.full_name
            FROM audit_log al JOIN users u ON al.user_id=u.id WHERE 1=1"""
        params = []
        if q:
            sql += " AND (al.action LIKE %s OR u.username LIKE %s OR u.full_name LIKE %s)"; params += [f"%{q}%"] * 3
        sql += " ORDER BY al.created_at DESC LIMIT 50 OFFSET %s"; params.append((page - 1) * 50)
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            cur.execute(sql, params); rows = cur.fetchall()
        finally:
            cur.close(); c.close()
        return jsonify({"ok": True, "data": _rows(rows), "page": page})

    @app.route(API + "/admin/meta")
    def m_admin_meta():
        r = need_login()
        if r: return r
        role_vn = {"admin": "Quản trị", "director": "Ban Giám đốc", "sales": "Kinh doanh", "sales_manager": "Quản lý KD",
            "warehouse_central": "Thủ kho tổng", "warehouse_branch": "Thủ kho chi nhánh", "coordinator": "Điều phối",
            "technician": "Kỹ thuật viên", "team_leader": "Trưởng nhóm KT", "noc": "NOC", "rma": "RMA", "accountant": "Kế toán", "viewer": "Chỉ xem"}
        return jsonify({"ok": True, "data": {
            "roles": [{"id": k, "name": role_vn.get(k, k), "modules": v} for k, v in ROLE_MODULES.items()],
            "modules": [{"id": "wms", "name": "Kho vật tư"}, {"id": "crm", "name": "Kinh doanh (CRM)"},
                        {"id": "ticket", "name": "Ticket hỗ trợ"}, {"id": "procurement", "name": "Mua hàng"}],
            "is_admin": _is_admin(), "is_super": _is_super(), "role": H("get_role")(),
            "crm_settings": H("get_role")() in ctx.get("CRM_SETTINGS_ROLES", []) + ctx.get("CRM_CATALOG_EXTRA_ROLES", []),
            "crm_catalog": _crm(),
        }})

    @app.route(API + "/ping")
    def m_ping():
        return jsonify({"ok": True, "app": "LewuTech", "api": "v1", "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")})
