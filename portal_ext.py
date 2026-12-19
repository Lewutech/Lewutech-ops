# -*- coding: utf-8 -*-
"""Portal dịch vụ khách hàng (12/2026) — /portal

Khách hàng tự đăng ký (email + mật khẩu, xác nhận qua email), cập nhật hồ sơ, gửi yêu cầu:
mua dịch vụ, dùng thử, báo sự cố, khiếu nại, góp ý; theo dõi trạng thái, nhận phản hồi, đánh giá.
Khi tài khoản được nhân viên **liên kết với khách hàng trong CRM**, khách xem thêm hợp đồng và ticket
của mình; báo sự cố tự tạo ticket.

Nhân viên xử lý ở CRM › Yêu cầu từ portal (/crm/portal-requests): phân công, đổi trạng thái, trả lời
(gửi email cho khách), chuyển thành khách hàng tiềm năng / ticket, liên kết tài khoản với khách hàng.

Bảo mật: mật khẩu băm PBKDF2/scrypt (werkzeug, có muối); khóa 15 phút sau 5 lần đăng nhập sai; token
xác nhận / đặt lại mật khẩu lưu dạng SHA-256, có hạn; CSRF token cho mọi form; khách chỉ xem dữ liệu của
chính mình (và của khách hàng đã liên kết). Phiên portal dùng khóa riêng trong session (`pu`), độc lập
với phiên nhân viên.
"""
import datetime as _dt
import hashlib
import os
import re
import secrets
import time

from flask import abort, jsonify, redirect, request, send_file, session
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

REQ_TYPES = ["purchase", "trial", "incident", "complaint", "feedback"]
REQ_STATUS = ["new", "processing", "done", "rejected"]
REQ_LABEL_VI = {"purchase": "Mua dịch vụ", "trial": "Dùng thử", "incident": "Báo sự cố", "complaint": "Khiếu nại", "feedback": "Góp ý"}
ROLE_VN = {"admin": "Quản trị", "director": "Ban Giám đốc", "sales": "Kinh doanh", "sales_manager": "Quản lý KD",
           "warehouse_central": "Thủ kho tổng", "warehouse_branch": "Thủ kho chi nhánh", "coordinator": "Điều phối",
           "technician": "Kỹ thuật viên", "team_leader": "Trưởng nhóm KT", "noc": "NOC", "rma": "RMA", "accountant": "Kế toán", "viewer": "Chỉ xem"}
ST_LABEL_VI = {"new": "Mới", "processing": "Đang xử lý", "done": "Đã xử lý", "rejected": "Từ chối"}
ATT_EXT = {".pdf", ".jpg", ".jpeg", ".png", ".docx", ".xlsx", ".doc", ".xls", ".txt"}
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]{2,}$")
LOCK_AFTER, LOCK_MIN = 5, 15


def _h(tok):
    return hashlib.sha256(tok.encode()).hexdigest()


def init(app, ctx):
    H = lambda n: ctx[n]
    st = {"ok": False, "retry": 0}
    app_dir = "/opt/wms" if os.path.isdir("/opt/wms") else os.path.dirname(os.path.abspath(__file__))
    ATT_DIR = os.path.join(app_dir, "uploads", "portal")

    # ── Schema ──────────────────────────────────────────────────────────
    def ensure():
        if st["ok"]: return True
        if time.time() < st["retry"]: return False
        c = H("get_db")(); cur = c.cursor()
        try:
            cur.execute("SET SESSION lock_wait_timeout=5")
            cur.execute("""CREATE TABLE IF NOT EXISTS portal_users (
                id INT AUTO_INCREMENT PRIMARY KEY, email VARCHAR(190) NOT NULL, password_hash VARCHAR(255) NOT NULL,
                full_name VARCHAR(150) NOT NULL, phone VARCHAR(40) NULL, company VARCHAR(255) NULL, tax_code VARCHAR(30) NULL,
                address VARCHAR(500) NULL, lang VARCHAR(10) NOT NULL DEFAULT 'vi', customer_id INT NULL,
                email_verified_at DATETIME NULL, verify_token CHAR(64) NULL, reset_token CHAR(64) NULL, reset_expires DATETIME NULL,
                failed_count INT NOT NULL DEFAULT 0, locked_until DATETIME NULL, active TINYINT(1) NOT NULL DEFAULT 1,
                last_login DATETIME NULL, created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                UNIQUE KEY uq_email (email), KEY idx_cust (customer_id)) DEFAULT CHARSET=utf8mb4""")
            cur.execute("""CREATE TABLE IF NOT EXISTS portal_requests (
                id INT AUTO_INCREMENT PRIMARY KEY, code VARCHAR(30) NOT NULL, portal_user_id INT NOT NULL, customer_id INT NULL,
                type VARCHAR(15) NOT NULL, service VARCHAR(255) NULL, subject VARCHAR(255) NOT NULL, content TEXT NOT NULL,
                site_address VARCHAR(500) NULL, attachment VARCHAR(255) NULL, attachment_name VARCHAR(255) NULL,
                status VARCHAR(15) NOT NULL DEFAULT 'new', assigned_to INT NULL, staff_reply TEXT NULL, replied_by INT NULL,
                replied_at DATETIME NULL, ticket_id INT NULL, rating TINYINT NULL, rating_comment VARCHAR(1000) NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                UNIQUE KEY uq_code (code), KEY idx_user (portal_user_id), KEY idx_status (status, type)) DEFAULT CHARSET=utf8mb4""")
            c.commit()
            st["ok"] = True
        except Exception as e:
            app.logger.warning("portal: khong cap nhat duoc CSDL: %s", e)
            st["retry"] = time.time() + 300
        finally:
            try: cur.close(); c.close()
            except Exception: pass
        return st["ok"]
    ctx["portal_ensure"] = ensure

    def db():
        c = H("get_db")()
        return c, c.cursor(dictionary=True)

    # ── Ngôn ngữ / giao diện ────────────────────────────────────────────
    def lang():
        langs = {l["code"] for l in (ctx["i18n_languages"]() if "i18n_languages" in ctx else [])} or {"vi", "en"}
        l = session.get("p_lang") or (request.accept_languages.best_match(list(langs)) if request.accept_languages else None) or "vi"
        return l if l in langs else "vi"

    def T(l=None):
        return ctx["i18n_strings"](l or lang()) if "i18n_strings" in ctx else {}

    def csrf():
        if not session.get("p_csrf"): session["p_csrf"] = secrets.token_urlsafe(24)
        return session["p_csrf"]

    def check_csrf():
        tok = request.form.get("_csrf") or request.headers.get("X-CSRF-Token")
        if not tok or not secrets.compare_digest(tok, session.get("p_csrf") or ""):
            abort(400)

    def me():
        uid = session.get("pu")
        if not uid: return None
        c, cur = db()
        try:
            cur.execute("SELECT * FROM portal_users WHERE id=%s AND active=1", (uid,))
            u = cur.fetchone()
        finally:
            cur.close(); c.close()
        if not u or session.get("pu_v") != (u["password_hash"] or "")[-12:]:
            session.pop("pu", None); session.pop("pu_v", None)
            return None
        return u

    def page(view, **kw):
        b = ctx["site_brand"]() if "site_brand" in ctx else {"company_short": "LewuTech", "initials": "LW"}
        langs = ctx["i18n_languages"]() if "i18n_languages" in ctx else [{"code": "vi", "native_name": "Tiếng Việt"}, {"code": "en", "native_name": "English"}]
        flash = session.pop("p_flash", None)
        return H("render")("portal.html", view=view, t=T(), lang=lang(), langs=langs, brand=b, csrf=csrf(), me=kw.pop("me", None) or me(),
                           flash=flash, req_types=REQ_TYPES,
                           app_apk=ctx["portal_app_info"]() if "portal_app_info" in ctx else None, **kw)

    def flash_and(url, msg, kind="ok"):
        session["p_flash"] = {"msg": msg, "kind": kind}
        return redirect(url)

    def base_url():
        """Địa chỉ công khai để đặt vào email (sau reverse proxy request.host_url có thể là IP nội bộ)."""
        u = os.environ.get("WMS_PUBLIC_URL") or ((ctx["site_brand"]() or {}).get("public_url") if "site_brand" in ctx else "")
        return (u or request.host_url).rstrip("/")

    def mail(to, subject, html):
        if "send_mail_async" in ctx:
            ctx["send_mail_async"](to, subject, html)

    def smtp_ready():
        try:
            c, cur = db()
            try:
                cur.execute("SELECT v FROM app_settings WHERE k IN ('smtp_host','smtp_from_email')")
                vals = [r["v"] for r in cur.fetchall() if r["v"]]
            finally:
                cur.close(); c.close()
            return len(vals) == 2
        except Exception:
            return False

    def need_login():
        u = me()
        if not u:
            session["p_next"] = request.full_path if request.method == "GET" else None
            return None, redirect("/portal/login")
        return u, None

    # ── Tên miền riêng cho portal (vd cskh.lewutech.vn) ────────────────
    # Trên tên miền này chỉ mở portal: "/" → /portal, các trang nội bộ (/wms, /crm, /ticket, /home, /api…) trả 404.
    PORTAL_OPEN = ("/portal", "/brand/", "/wms/assets/", "/favicon", "/robots.txt")

    def portal_hosts():
        raw = os.environ.get("WMS_PORTAL_HOSTS") or ((ctx["site_brand"]() or {}).get("portal_hosts") if "site_brand" in ctx else "") or ""
        return {h.strip().lower().split(":")[0] for h in re.split(r"[,\s]+", raw) if h.strip()}

    def _portal_host_guard():
        hosts = portal_hosts()
        if not hosts: return None
        host = (request.host or "").lower().split(":")[0]
        if host not in hosts: return None
        path = request.path
        if path in ("/", ""): return redirect("/portal")
        if path == "/robots.txt":
            return app.response_class("User-agent: *\nDisallow: /portal/requests\nDisallow: /portal/profile\n", mimetype="text/plain")
        if path.startswith(PORTAL_OPEN): return None
        abort(404)
    app.before_request_funcs.setdefault(None, []).insert(0, _portal_host_guard)
    ctx["portal_hosts"] = portal_hosts

    # ── Trang công khai ─────────────────────────────────────────────────
    @app.route("/portal")
    @app.route("/portal/")
    def portal_home():
        if not ensure(): return page("error", msg="Hệ thống đang bảo trì, vui lòng thử lại sau.")
        u = me()
        if not u: return page("landing")
        return page("dashboard", me=u, **svc_dashboard(u))

    @app.route("/portal/lang/<code>")
    def portal_lang(code):
        session["p_lang"] = svc_set_lang(me(), code) or re.sub(r"[^a-z\-]", "", code.lower())[:10]
        nxt = request.args.get("next") or "/portal"
        return redirect(nxt if nxt.startswith("/portal") else "/portal")

    # ── Nghiệp vụ dùng chung cho web (/portal) và app (/portal/api/v1) ──
    # Các hàm dưới đây không đọc session / form: nhận dữ liệu và ngôn ngữ qua tham số, trả kết quả.
    # Route web và API chỉ lo phần vào/ra (form ↔ HTML, JSON ↔ JSON).
    def _vi(l):
        return (l or "vi") == "vi"

    def pw_error(pw, l, pw2=None):
        if len(pw) < 8 or not re.search(r"[A-Za-z]", pw) or not re.search(r"\d", pw):
            return "Mật khẩu tối thiểu 8 ký tự, gồm chữ và số." if _vi(l) else "Password: at least 8 characters with letters and digits."
        if pw2 is not None and pw != pw2:
            return "Mật khẩu nhập lại không khớp." if _vi(l) else "Passwords do not match."
        return None

    PROFILE_FIELDS = ("full_name", "phone", "company", "tax_code", "address")

    def svc_register(f, pw, pw2, agree, l):
        """Đăng ký. f: email + PROFILE_FIELDS. Trả {"error"} | {"uid", "verify": bool, "pw_v"}."""
        t = T(l)
        f = {k: str(f.get(k) or "").strip() for k in ("email",) + PROFILE_FIELDS}
        f["email"] = f["email"].lower()
        err = None
        if not EMAIL_RE.match(f["email"]): err = t.get("auth.email", "Email") + ": ?"
        elif not f["full_name"]: err = t.get("auth.full_name", "") + " — " + t.get("common.required", "")
        else: err = pw_error(pw, l, pw2)
        if not err and not agree: err = t.get("auth.agree", "")
        if err: return {"error": err}
        verify = smtp_ready()
        tok = secrets.token_urlsafe(32)
        ph = generate_password_hash(pw)
        c, cur = db()
        try:
            cur.execute("SELECT id FROM portal_users WHERE email=%s", (f["email"],))
            if cur.fetchone():
                return {"error": "Email này đã được đăng ký. Hãy đăng nhập hoặc dùng Quên mật khẩu." if _vi(l)
                        else "This email is already registered. Sign in or reset your password."}
            cur.execute("""INSERT INTO portal_users (email,password_hash,full_name,phone,company,tax_code,address,lang,email_verified_at,verify_token)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                        (f["email"], ph, f["full_name"][:150], f["phone"][:40], f["company"][:255],
                         f["tax_code"][:30], f["address"][:500], l or "vi", None if verify else _dt.datetime.now(), _h(tok) if verify else None))
            uid = cur.lastrowid
            c.commit()
        finally:
            cur.close(); c.close()
        try:
            H("notify_roles")(["sales_manager", "admin"], "portal", f"Khách hàng mới đăng ký portal: {f['full_name']}",
                              f"{f['company'] or ''} {f['email']}".strip(), "/crm/portal-requests?tab=users")
        except Exception:
            pass
        if verify:
            b = ctx["site_brand"]() if "site_brand" in ctx else {}
            link = f"{base_url()}/portal/verify/{tok}"
            mail(f["email"], f"[{b.get('company_short', '')}] " + ("Xác nhận email đăng ký" if _vi(l) else "Verify your email"),
                 f"<p>{f['full_name']},</p><p>{'Bấm vào liên kết dưới đây để xác nhận email và kích hoạt tài khoản:' if _vi(l) else 'Click the link below to verify your email and activate your account:'}</p>"
                 f"<p><a href='{link}'>{link}</a></p>")
        return {"uid": uid, "verify": verify, "pw_v": ph[-12:]}

    def svc_authenticate(email, pw, l):
        """Kiểm tra đăng nhập (đếm sai, khóa tạm). Trả (user, None) hoặc (None, (mã lỗi, thông báo))."""
        t = T(l)
        email = (email or "").strip().lower()
        c, cur = db()
        try:
            cur.execute("SELECT * FROM portal_users WHERE email=%s AND active=1", (email,))
            u = cur.fetchone()
            now = _dt.datetime.now()
            if u and u["locked_until"] and u["locked_until"] > now:
                return None, ("locked", t.get("auth.locked", ""))
            if not u or not check_password_hash(u["password_hash"], pw or ""):
                if u:
                    n = u["failed_count"] + 1
                    cur.execute("UPDATE portal_users SET failed_count=%s, locked_until=%s WHERE id=%s",
                                (0 if n >= LOCK_AFTER else n, now + _dt.timedelta(minutes=LOCK_MIN) if n >= LOCK_AFTER else None, u["id"]))
                    c.commit()
                return None, ("invalid", t.get("auth.invalid", ""))
            if not u["email_verified_at"]:
                return None, ("not_verified", t.get("auth.not_verified", ""))
            cur.execute("UPDATE portal_users SET failed_count=0, locked_until=NULL, last_login=NOW() WHERE id=%s", (u["id"],))
            c.commit()
        finally:
            cur.close(); c.close()
        return u, None

    def svc_resend_verify(email):
        email = (email or "").strip().lower()
        tok = secrets.token_urlsafe(32)
        c, cur = db()
        try:
            cur.execute("UPDATE portal_users SET verify_token=%s WHERE email=%s AND email_verified_at IS NULL", (_h(tok), email))
            n = cur.rowcount; c.commit()
        finally:
            cur.close(); c.close()
        if n:
            link = f"{base_url()}/portal/verify/{tok}"
            mail(email, "Xác nhận email / Verify your email", f"<p><a href='{link}'>{link}</a></p>")

    def svc_forgot(email, l):
        """Gửi liên kết đặt lại mật khẩu (luôn trả cùng thông báo để không lộ email nào đã đăng ký)."""
        email = (email or "").strip().lower()
        tok = secrets.token_urlsafe(32)
        c, cur = db()
        try:
            cur.execute("UPDATE portal_users SET reset_token=%s, reset_expires=%s WHERE email=%s AND active=1",
                        (_h(tok), _dt.datetime.now() + _dt.timedelta(hours=1), email))
            n = cur.rowcount; c.commit()
        finally:
            cur.close(); c.close()
        if n:
            link = f"{base_url()}/portal/reset/{tok}"
            mail(email, "Đặt lại mật khẩu / Reset your password",
                 f"<p>{'Bấm liên kết sau để đặt mật khẩu mới (hiệu lực 1 giờ):' if _vi(l) else 'Use this link to set a new password (valid for 1 hour):'}</p><p><a href='{link}'>{link}</a></p>")
        return ("Nếu email đã đăng ký, bạn sẽ nhận được liên kết đặt lại mật khẩu." if _vi(l)
                else "If the email is registered, you will receive a reset link.")

    def svc_update_profile(u, f, cur_pw, new_pw, l):
        """Cập nhật hồ sơ (+ đổi mật khẩu nếu new_pw). Trả (lỗi | None, password_hash mới | None)."""
        f = {k: str(f.get(k) if f.get(k) is not None else (u.get(k) or "")).strip() for k in PROFILE_FIELDS}
        if not f["full_name"]: return T(l).get("auth.full_name", "") + " — " + T(l).get("common.required", ""), None
        c, cur = db()
        ph = None
        try:
            cur.execute("UPDATE portal_users SET full_name=%s, phone=%s, company=%s, tax_code=%s, address=%s WHERE id=%s",
                        (f["full_name"][:150], f["phone"][:40], f["company"][:255], f["tax_code"][:30], f["address"][:500], u["id"]))
            if new_pw:
                if not check_password_hash(u["password_hash"], cur_pw or ""):
                    c.rollback()
                    return ("Mật khẩu hiện tại không đúng." if _vi(l) else "Current password is incorrect."), None
                if pw_error(new_pw, l):
                    c.rollback()
                    return ("Mật khẩu mới tối thiểu 8 ký tự, gồm chữ và số." if _vi(l) else "New password: at least 8 characters with letters and digits."), None
                ph = generate_password_hash(new_pw)
                cur.execute("UPDATE portal_users SET password_hash=%s WHERE id=%s", (ph, u["id"]))
            c.commit()
        finally:
            cur.close(); c.close()
        return None, ph

    def svc_set_lang(u, code):
        code = re.sub(r"[^a-z\-]", "", (code or "").lower())[:10]
        if u and code:
            c, cur = db()
            try:
                cur.execute("UPDATE portal_users SET lang=%s WHERE id=%s", (code, u["id"])); c.commit()
            finally:
                cur.close(); c.close()
        return code

    def gen_code(cur):
        pre = "YC-" + _dt.datetime.now().strftime("%y%m") + "-"
        cur.execute("SELECT code FROM portal_requests WHERE code LIKE %s ORDER BY id DESC LIMIT 1", (pre + "%",))
        r = cur.fetchone()
        n = int(r["code"].rsplit("-", 1)[1]) + 1 if r else 1
        return f"{pre}{n:04d}"

    def services_list():
        c, cur = db()
        try:
            cur.execute("SELECT name FROM crm_services WHERE COALESCE(active,1)=1 ORDER BY name LIMIT 200")
            return [r["name"] for r in cur.fetchall()]
        except Exception:
            return []
        finally:
            cur.close(); c.close()

    def create_ticket(cur, req, staff_id=None):
        """Tạo ticket từ yêu cầu báo sự cố (khách đã liên kết KH). Trả về id ticket."""
        code = H("gen_code")("TK", "tickets", "ticket_no")
        cur.execute("SELECT response_hours, resolve_hours FROM sla_rules WHERE priority='P3'")
        sla = cur.fetchone() or {}
        now = _dt.datetime.now()
        rd = now + _dt.timedelta(hours=float(sla["response_hours"])) if sla.get("response_hours") else None
        sd = now + _dt.timedelta(hours=float(sla["resolve_hours"])) if sla.get("resolve_hours") else None
        if not staff_id:
            # Khách tự gửi: tickets.created_by bắt buộc (khóa ngoại users) → ghi nhận cho Sales phụ trách KH,
            # không có thì Quản trị đầu tiên đang hoạt động.
            cur.execute("""SELECT COALESCE((SELECT u.id FROM customers c JOIN users u ON u.id=c.sales_user_id AND u.active=1 WHERE c.id=%s),
                (SELECT MIN(id) FROM users WHERE role='admin' AND active=1), (SELECT MIN(id) FROM users)) AS uid""", (req["customer_id"],))
            staff_id = cur.fetchone()["uid"]
        cur.execute("""INSERT INTO tickets (ticket_no,customer_id,title,description,channel,priority,category,status,sla_response_due,sla_resolve_due,notes,created_by)
            VALUES (%s,%s,%s,%s,'portal','P3','portal','open',%s,%s,%s,%s)""",
                    (code, req["customer_id"], req["subject"][:255], req["content"], rd, sd, f"Từ yêu cầu portal {req['code']}", staff_id))
        tid = cur.lastrowid
        cur.execute("INSERT INTO ticket_logs (ticket_id,action_type,content,new_status,created_by) VALUES (%s,'created',%s,'open',%s)",
                    (tid, f"Ticket tạo từ portal khách hàng ({req['code']})", staff_id))
        return tid, code

    def svc_create_request(u, typ, f, att, l):
        """Gửi yêu cầu. att = (tên tệp, bytes) hoặc None. Trả {"error"} | {"id", "code", "ticket_no"}."""
        t = T(l)
        typ = typ if typ in REQ_TYPES else "purchase"
        f = {k: str(f.get(k) or "").strip() for k in ("service", "subject", "content", "site_address")}
        if not f["subject"] or not f["content"]:
            return {"error": t.get("req.subject", "") + " / " + t.get("req.content", "") + " — " + t.get("common.required", "")}
        att_name = att_path = None
        if att and att[0]:
            ext = os.path.splitext(att[0])[1].lower()
            if ext not in ATT_EXT:
                return {"error": "Tệp đính kèm: PDF, ảnh, Word, Excel, TXT." if _vi(l) else "Attachment: PDF, image, Word, Excel or TXT."}
            if len(att[1]) > 10 * 1024 * 1024:
                return {"error": "≤ 10 MB"}
            os.makedirs(ATT_DIR, exist_ok=True)
            att_path = secrets.token_hex(12) + ext
            with open(os.path.join(ATT_DIR, att_path), "wb") as fo: fo.write(att[1])
            att_name = secure_filename(att[0]) or ("tep" + ext)
        c, cur = db()
        try:
            code = gen_code(cur)
            cur.execute("""INSERT INTO portal_requests (code,portal_user_id,customer_id,type,service,subject,content,site_address,attachment,attachment_name)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                        (code, u["id"], u["customer_id"], typ, f["service"][:255], f["subject"][:255], f["content"][:10000],
                         f["site_address"][:500], att_path, att_name))
            rid = cur.lastrowid
            tno = None
            if typ == "incident" and u["customer_id"]:
                tid, tno = create_ticket(cur, {"customer_id": u["customer_id"], "subject": f["subject"], "content": f["content"], "code": code})
                cur.execute("UPDATE portal_requests SET ticket_id=%s, status='processing' WHERE id=%s", (tid, rid))
            c.commit()
        finally:
            cur.close(); c.close()
        roles = ["coordinator", "noc", "team_leader", "admin"] if typ == "incident" else \
                ["sales_manager", "admin"] if typ in ("purchase", "trial") else ["sales_manager", "director", "admin"]
        try:
            H("notify_roles")(roles, "portal", f"Portal: {REQ_LABEL_VI[typ]} {code}" + (f" → ticket {tno}" if tno else ""),
                              f"{u['full_name']} ({u['company'] or u['email']}): {f['subject']}", f"/crm/portal-requests?open={rid}")
        except Exception:
            pass
        return {"id": rid, "code": code, "ticket_no": tno}

    def own_request(u, rid):
        c, cur = db()
        try:
            cur.execute("SELECT * FROM portal_requests WHERE id=%s AND portal_user_id=%s", (rid, u["id"]))
            return cur.fetchone()
        finally:
            cur.close(); c.close()

    def svc_rate(u, rid, rating, comment):
        """Đánh giá yêu cầu đã xử lý xong / bị từ chối (1–5 sao). Trả True nếu đã lưu."""
        req = own_request(u, rid)
        try: rating = int(rating or 0)
        except (TypeError, ValueError): rating = 0
        if not req or req["status"] not in ("done", "rejected") or not 1 <= rating <= 5:
            return False
        c, cur = db()
        try:
            cur.execute("UPDATE portal_requests SET rating=%s, rating_comment=%s WHERE id=%s", (rating, (comment or "")[:1000], rid)); c.commit()
        finally:
            cur.close(); c.close()
        return True

    def svc_ticket_of(req):
        if not req or not req["ticket_id"]: return None
        c, cur = db()
        try:
            cur.execute("SELECT ticket_no, status FROM tickets WHERE id=%s", (req["ticket_id"],)); return cur.fetchone()
        finally:
            cur.close(); c.close()

    def svc_dashboard(u):
        c, cur = db()
        try:
            cur.execute("SELECT * FROM portal_requests WHERE portal_user_id=%s ORDER BY id DESC LIMIT 5", (u["id"],))
            reqs = cur.fetchall()
            cur.execute("SELECT status, COUNT(*) n FROM portal_requests WHERE portal_user_id=%s GROUP BY status", (u["id"],))
            counts = {r["status"]: r["n"] for r in cur.fetchall()}
            contracts, tickets = [], []
            if u["customer_id"]:
                cur.execute("""SELECT id, contract_no, status, start_date, end_date FROM contracts WHERE customer_id=%s
                    AND status IN ('active','approved','expired') ORDER BY end_date DESC LIMIT 5""", (u["customer_id"],))
                contracts = cur.fetchall()
                cur.execute("SELECT id, ticket_no, title, status, priority, created_at FROM tickets WHERE customer_id=%s ORDER BY id DESC LIMIT 5",
                            (u["customer_id"],))
                tickets = cur.fetchall()
        finally:
            cur.close(); c.close()
        return {"reqs": reqs, "counts": counts, "contracts": contracts, "tickets": tickets}

    def svc_requests(u, status=None):
        c, cur = db()
        try:
            q, p = "SELECT * FROM portal_requests WHERE portal_user_id=%s", [u["id"]]
            if status in REQ_STATUS: q += " AND status=%s"; p.append(status)
            cur.execute(q + " ORDER BY id DESC", p)
            return cur.fetchall()
        finally:
            cur.close(); c.close()

    def svc_contracts(u):
        if not u["customer_id"]: return []
        c, cur = db()
        try:
            cur.execute("""SELECT id, contract_no, status, start_date, end_date, total_value FROM contracts
                WHERE customer_id=%s AND status IN ('active','approved','expired') ORDER BY end_date DESC""", (u["customer_id"],))
            return cur.fetchall()
        finally:
            cur.close(); c.close()

    def svc_tickets(u):
        if not u["customer_id"]: return []
        c, cur = db()
        try:
            cur.execute("""SELECT id, ticket_no, title, status, priority, created_at, resolved_at FROM tickets
                WHERE customer_id=%s ORDER BY id DESC LIMIT 200""", (u["customer_id"],))
            return cur.fetchall()
        finally:
            cur.close(); c.close()

    def att_file(req):
        """Đường dẫn tệp đính kèm của yêu cầu (None nếu không có)."""
        if not req or not req["attachment"]: return None
        p = os.path.join(ATT_DIR, os.path.basename(req["attachment"]))
        return p if os.path.isfile(p) else None

    from types import SimpleNamespace
    ctx["portal_svc"] = SimpleNamespace(
        ensure=ensure, db=db, T=T, smtp_ready=smtp_ready, pw_error=pw_error, PROFILE_FIELDS=PROFILE_FIELDS,
        register=svc_register, authenticate=svc_authenticate, resend_verify=svc_resend_verify, forgot=svc_forgot,
        update_profile=svc_update_profile, set_lang=svc_set_lang, services=services_list,
        create_request=svc_create_request, own_request=own_request, rate=svc_rate, ticket_of=svc_ticket_of,
        dashboard=svc_dashboard, requests=svc_requests, contracts=svc_contracts, tickets=svc_tickets, att_file=att_file,
        REQ_TYPES=REQ_TYPES, REQ_STATUS=REQ_STATUS)

    # ── Web: đăng ký / xác nhận / đăng nhập ────────────────────────────
    @app.route("/portal/register", methods=["GET", "POST"])
    def portal_register():
        ensure()
        if request.method == "GET": return page("register", form={})
        check_csrf()
        f = {k: (request.form.get(k) or "").strip() for k in ("email",) + PROFILE_FIELDS}
        f["email"] = f["email"].lower()
        r = svc_register(f, request.form.get("password") or "", request.form.get("password2") or "", request.form.get("agree"), lang())
        if r.get("error"): return page("register", form=f, error=r["error"])
        if r["verify"]:
            return flash_and("/portal/login", T().get("auth.check_email", ""))
        session["pu"], session["pu_v"] = r["uid"], r["pw_v"]
        return flash_and("/portal", "✓")

    @app.route("/portal/verify/<tok>")
    def portal_verify(tok):
        ensure()
        c, cur = db()
        try:
            cur.execute("UPDATE portal_users SET email_verified_at=NOW(), verify_token=NULL WHERE verify_token=%s", (_h(tok),))
            ok = cur.rowcount; c.commit()
        finally:
            cur.close(); c.close()
        t = T()
        return flash_and("/portal/login", t.get("auth.verified", "") if ok else ("Liên kết không hợp lệ hoặc đã dùng." if lang() == "vi" else "Invalid or used link."),
                         "ok" if ok else "err")

    @app.route("/portal/login", methods=["GET", "POST"])
    def portal_login():
        ensure()
        if request.method == "GET":
            return redirect("/portal") if me() else page("login", form={})
        check_csrf()
        email = (request.form.get("email") or "").strip().lower()
        u, err = svc_authenticate(email, request.form.get("password") or "", lang())
        if err:
            return page("login", form={"email": email}, error=err[1], **({"resend": True} if err[0] == "not_verified" else {}))
        session["pu"], session["pu_v"] = u["id"], u["password_hash"][-12:]
        session["p_lang"] = u["lang"] or session.get("p_lang")
        nxt = session.pop("p_next", None)
        return redirect(nxt if nxt and nxt.startswith("/portal") else "/portal")

    @app.route("/portal/resend", methods=["POST"])
    def portal_resend():
        check_csrf()
        svc_resend_verify(request.form.get("email"))
        return flash_and("/portal/login", T().get("auth.check_email", ""))

    @app.route("/portal/logout")
    def portal_logout():
        for k in ("pu", "pu_v", "p_next"): session.pop(k, None)
        return redirect("/portal")

    @app.route("/portal/forgot", methods=["GET", "POST"])
    def portal_forgot():
        ensure()
        if request.method == "GET": return page("forgot")
        check_csrf()
        return flash_and("/portal/login", svc_forgot(request.form.get("email"), lang()))

    @app.route("/portal/reset/<tok>", methods=["GET", "POST"])
    def portal_reset(tok):
        ensure()
        c, cur = db()
        try:
            cur.execute("SELECT id FROM portal_users WHERE reset_token=%s AND reset_expires>NOW() AND active=1", (_h(tok),))
            u = cur.fetchone()
            if not u:
                return flash_and("/portal/forgot", "Liên kết đã hết hạn." if lang() == "vi" else "The link has expired.", "err")
            if request.method == "GET": return page("reset", tok=tok)
            check_csrf()
            pw = request.form.get("password") or ""
            if pw_error(pw, lang(), request.form.get("password2") or ""):
                return page("reset", tok=tok, error="Mật khẩu tối thiểu 8 ký tự, gồm chữ và số, nhập lại phải khớp." if lang() == "vi"
                            else "At least 8 characters with letters and digits; both entries must match.")
            cur.execute("""UPDATE portal_users SET password_hash=%s, reset_token=NULL, reset_expires=NULL, failed_count=0, locked_until=NULL,
                email_verified_at=COALESCE(email_verified_at, NOW()) WHERE id=%s""", (generate_password_hash(pw), u["id"]))
            c.commit()
        finally:
            cur.close(); c.close()
        return flash_and("/portal/login", "✓ " + ("Đã đặt mật khẩu mới, mời đăng nhập." if lang() == "vi" else "Password updated, please sign in."))

    # ── Web: hồ sơ ──────────────────────────────────────────────────────
    @app.route("/portal/profile", methods=["GET", "POST"])
    def portal_profile():
        u, r = need_login()
        if r: return r
        if request.method == "GET": return page("profile", me=u)
        check_csrf()
        f = {k: (request.form.get(k) or "").strip() for k in PROFILE_FIELDS}
        err, ph = svc_update_profile(u, f, request.form.get("current_password"), request.form.get("new_password") or "", lang())
        if err: return page("profile", me=u, error=err)
        if ph: session["pu_v"] = ph[-12:]
        return flash_and("/portal/profile", "✓ " + T().get("common.save", ""))

    # ── Web: yêu cầu ────────────────────────────────────────────────────
    @app.route("/portal/requests")
    def portal_requests():
        u, r = need_login()
        if r: return r
        return page("requests", me=u, rows=svc_requests(u))

    @app.route("/portal/requests/new", methods=["GET", "POST"])
    def portal_request_new():
        u, r = need_login()
        if r: return r
        typ = request.values.get("type") if request.values.get("type") in REQ_TYPES else "purchase"
        if request.method == "GET":
            return page("request_new", me=u, rtype=typ, services=services_list(), form={})
        check_csrf()
        f = {k: (request.form.get(k) or "").strip() for k in ("service", "subject", "content", "site_address")}
        up = request.files.get("attachment")
        att = (up.filename, up.read(10 * 1024 * 1024 + 1)) if up and up.filename else None
        res = svc_create_request(u, typ, f, att, lang())
        if res.get("error"):
            return page("request_new", me=u, rtype=typ, services=services_list(), form=f, error=res["error"])
        return flash_and(f"/portal/requests/{res['id']}", T().get("req.sent", ""))

    @app.route("/portal/requests/<int:rid>", methods=["GET", "POST"])
    def portal_request_view(rid):
        u, r = need_login()
        if r: return r
        req = own_request(u, rid)
        if not req: abort(404)
        if request.method == "POST":   # đánh giá
            check_csrf()
            svc_rate(u, rid, request.form.get("rating"), request.form.get("rating_comment"))
            return flash_and(f"/portal/requests/{rid}", "✓")
        return page("request_view", me=u, req=req, ticket=svc_ticket_of(req))

    @app.route("/portal/requests/<int:rid>/attachment")
    def portal_request_att(rid):
        u = me()
        c, cur = db()
        try:
            cur.execute("SELECT * FROM portal_requests WHERE id=%s", (rid,)); req = cur.fetchone()
        finally:
            cur.close(); c.close()
        staff = H("logged_in")()
        if not req or not req["attachment"] or not (staff or (u and req["portal_user_id"] == u["id"])): abort(404)
        p = att_file(req)
        if not p: abort(404)
        return send_file(p, as_attachment=True, download_name=req["attachment_name"] or os.path.basename(p))

    @app.route("/portal/contracts")
    def portal_contracts():
        u, r = need_login()
        if r: return r
        return page("contracts", me=u, rows=svc_contracts(u))

    @app.route("/portal/tickets")
    def portal_tickets():
        u, r = need_login()
        if r: return r
        return page("tickets", me=u, rows=svc_tickets(u))

    # ── Phía nhân viên ──────────────────────────────────────────────────
    def staff_ok():
        return H("logged_in")() and (H("has_module")("crm") or H("has_module")("ticket"))

    @app.route("/crm/portal-requests")
    def staff_portal_page():
        if not H("logged_in")(): return redirect("/wms/login")
        if not staff_ok(): return redirect("/home")
        ensure()
        tab = request.args.get("tab", "requests")
        stt = request.args.get("status", "")
        typ = request.args.get("type", "")
        c, cur = db()
        try:
            q = """SELECT r.*, u.full_name AS cust_name, u.email AS cust_email, u.phone AS cust_phone, u.company AS cust_company,
                    cu.name AS customer_name, cu.code AS customer_code, s.full_name AS assignee, t.ticket_no
                FROM portal_requests r JOIN portal_users u ON r.portal_user_id=u.id
                LEFT JOIN customers cu ON r.customer_id=cu.id LEFT JOIN users s ON r.assigned_to=s.id
                LEFT JOIN tickets t ON r.ticket_id=t.id WHERE 1=1"""
            p = []
            if stt in REQ_STATUS: q += " AND r.status=%s"; p.append(stt)
            if typ in REQ_TYPES: q += " AND r.type=%s"; p.append(typ)
            cur.execute(q + " ORDER BY FIELD(r.status,'new','processing','done','rejected'), r.id DESC LIMIT 500", p)
            reqs = cur.fetchall()
            cur.execute("""SELECT u.*, cu.name AS customer_name, cu.code AS customer_code,
                    (SELECT COUNT(*) FROM portal_requests r WHERE r.portal_user_id=u.id) AS n_req
                FROM portal_users u LEFT JOIN customers cu ON u.customer_id=cu.id ORDER BY u.id DESC LIMIT 500""")
            users = cur.fetchall()
            for x in users: x.pop("password_hash", None); x.pop("verify_token", None); x.pop("reset_token", None)
            cur.execute("SELECT status, COUNT(*) n FROM portal_requests GROUP BY status")
            counts = {r["status"]: r["n"] for r in cur.fetchall()}
            cur.execute("SELECT id, full_name, role FROM users WHERE active=1 ORDER BY full_name")
            staff = cur.fetchall()
        finally:
            cur.close(); c.close()
        return H("render")("crm.html", page="crm_portal", tab=tab, preqs=reqs, pusers=users, pcounts=counts, staff_users=staff,
                           sel_status=stt, sel_type=typ, req_label=REQ_LABEL_VI, st_label=ST_LABEL_VI, role_label=ROLE_VN, **H("base_ctx")())

    def _req(rid):
        c, cur = db()
        try:
            cur.execute("""SELECT r.*, u.email, u.full_name, u.lang FROM portal_requests r JOIN portal_users u ON r.portal_user_id=u.id
                WHERE r.id=%s""", (rid,))
            return cur.fetchone()
        finally:
            cur.close(); c.close()

    @app.route("/crm/api/portal-requests/<int:rid>", methods=["POST"])
    def staff_portal_update(rid):
        if not staff_ok(): return jsonify({"ok": False}), 401
        if H("is_readonly")(): return jsonify({"ok": False, "error": "Tài khoản chỉ xem"}), 403
        req = _req(rid)
        if not req: return jsonify({"ok": False, "error": "Không tìm thấy"}), 404
        d = request.json or {}
        sets, vals = [], []
        if d.get("status") in REQ_STATUS: sets.append("status=%s"); vals.append(d["status"])
        if "assigned_to" in d: sets.append("assigned_to=%s"); vals.append(d["assigned_to"] or None)
        reply = (d.get("reply") or "").strip()
        if reply:
            sets += ["staff_reply=%s", "replied_by=%s", "replied_at=NOW()"]; vals += [reply[:5000], session.get("user_id")]
        if not sets: return jsonify({"ok": False, "error": "Không có thay đổi"}), 400
        c, cur = db()
        try:
            cur.execute(f"UPDATE portal_requests SET {', '.join(sets)} WHERE id=%s", vals + [rid]); c.commit()
        finally:
            cur.close(); c.close()
        if d.get("assigned_to"):
            try: H("notify")(int(d["assigned_to"]), "portal", f"Bạn được giao yêu cầu portal {req['code']}", req["subject"], f"/crm/portal-requests?open={rid}")
            except Exception: pass
        if reply or d.get("status") in ("done", "rejected"):
            vi = (req.get("lang") or "vi") == "vi"
            stl = {"new": ("Mới", "New"), "processing": ("Đang xử lý", "In progress"), "done": ("Đã xử lý", "Resolved"),
                   "rejected": ("Từ chối", "Rejected")}.get(d.get("status") or req["status"], ("", ""))
            link = f"{base_url()}/portal/requests/{rid}"
            mail(req["email"], f"[{req['code']}] " + (req["subject"] or ""),
                 f"<p>{req['full_name']},</p><p>{'Yêu cầu' if vi else 'Your request'} <b>{req['code']}</b>: <b>{stl[0] if vi else stl[1]}</b></p>"
                 + (f"<blockquote style='border-left:3px solid #2a78d6;padding-left:10px'>{reply.replace(chr(10), '<br>')}</blockquote>" if reply else "")
                 + f"<p><a href='{link}'>{link}</a></p>")
        if (reply or d.get("status")) and ctx.get("PORTAL_PUSH"):
            # Thông báo đẩy tới app khách hàng (lwt/portal/api.py) — không có app / Firebase thì bỏ qua
            vi = (req.get("lang") or "vi") == "vi"
            new_st = d.get("status") or req["status"]
            title = f"{req['code']}: " + (("Có phản hồi mới" if vi else "New reply") if reply else
                                          {"processing": ("Đang xử lý", "In progress"), "done": ("Đã xử lý", "Resolved"),
                                           "rejected": ("Từ chối", "Rejected"), "new": ("Mới", "New")}.get(new_st, ("", ""))[0 if vi else 1])
            try: ctx["PORTAL_PUSH"](req["portal_user_id"], title, reply or req["subject"] or "", f"/requests/{rid}", "portal_request")
            except Exception: pass
        H("log_action")(f"Xử lý yêu cầu portal {req['code']}: {d}", "portal_requests", rid)
        return jsonify({"ok": True})

    @app.route("/crm/api/portal-requests/<int:rid>/convert", methods=["POST"])
    def staff_portal_convert(rid):
        """to=lead: tạo / liên kết khách hàng tiềm năng trong CRM; to=ticket: tạo ticket (cần đã liên kết KH)."""
        if not staff_ok(): return jsonify({"ok": False}), 401
        if H("is_readonly")(): return jsonify({"ok": False, "error": "Tài khoản chỉ xem"}), 403
        to = (request.json or {}).get("to")
        req = _req(rid)
        if not req: return jsonify({"ok": False, "error": "Không tìm thấy"}), 404
        c, cur = db()
        try:
            cur.execute("SELECT * FROM portal_users WHERE id=%s", (req["portal_user_id"],)); pu = cur.fetchone()
            if to == "lead":
                cid = pu["customer_id"]
                msg = "Đã liên kết khách hàng có sẵn"
                if not cid:
                    dup = None
                    if "customer_find_duplicates" in ctx and (pu["tax_code"] or pu["company"]):
                        try: dup = ctx["customer_find_duplicates"](cur, pu["company"] or pu["full_name"], pu["tax_code"])
                        except Exception: dup = None
                    if dup and dup.get("tax"):
                        cid = dup["tax"]["id"]; msg = f"MST trùng khách hàng {dup['tax'].get('code')} — đã liên kết"
                    else:
                        code = H("gen_code")("KH", "customers", "code")
                        sales = session.get("user_id") if H("get_role")() == "sales" else None
                        cur.execute("""INSERT INTO customers (code,name,tax_code,type,status,address,sales_user_id,notes)
                            VALUES (%s,%s,%s,'sme','lead',%s,%s,%s)""",
                                    (code, pu["company"] or pu["full_name"], pu["tax_code"] or "", pu["address"] or "", sales,
                                     f"Từ portal: {pu['full_name']} · {pu['email']} · {pu['phone'] or ''}"))
                        cid = cur.lastrowid
                        cur.execute("INSERT INTO contacts (customer_id, full_name, phone, email, is_primary, notes) VALUES (%s,%s,%s,%s,1,%s)",
                                    (cid, pu["full_name"], (pu["phone"] or "")[:20], pu["email"], "Tài khoản portal"))
                        msg = f"Đã tạo khách hàng tiềm năng {code}"
                    cur.execute("UPDATE portal_users SET customer_id=%s WHERE id=%s", (cid, pu["id"]))
                cur.execute("UPDATE portal_requests SET customer_id=%s, status=IF(status='new','processing',status) WHERE portal_user_id=%s AND customer_id IS NULL",
                            (cid, pu["id"]))
                c.commit()
                H("log_action")(f"Portal {req['code']}: {msg}", "portal_requests", rid)
                return jsonify({"ok": True, "message": msg, "customer_id": cid})
            if to == "ticket":
                if req["ticket_id"]: return jsonify({"ok": False, "error": "Yêu cầu đã có ticket"}), 409
                if not pu["customer_id"]: return jsonify({"ok": False, "error": "Tài khoản chưa liên kết khách hàng — bấm 'Tạo / liên kết KH' trước"}), 409
                tid, tno = create_ticket(cur, {"customer_id": pu["customer_id"], "subject": req["subject"], "content": req["content"], "code": req["code"]},
                                         session.get("user_id"))
                cur.execute("UPDATE portal_requests SET ticket_id=%s, customer_id=%s, status='processing' WHERE id=%s", (tid, pu["customer_id"], rid))
                c.commit()
                H("log_action")(f"Portal {req['code']}: tạo ticket {tno}", "portal_requests", rid)
                return jsonify({"ok": True, "message": f"Đã tạo ticket {tno}", "ticket_id": tid})
        finally:
            cur.close(); c.close()
        return jsonify({"ok": False, "error": "Thao tác không hợp lệ"}), 400

    @app.route("/crm/api/portal-users/<int:uid>", methods=["POST"])
    def staff_portal_user(uid):
        if not staff_ok(): return jsonify({"ok": False}), 401
        if H("get_role")() not in ("admin", "director", "sales_manager") and not H("is_super")():
            return jsonify({"ok": False, "error": "Chỉ Quản lý KD / BGĐ / Quản trị"}), 403
        d = request.json or {}
        c, cur = db()
        try:
            if "customer_code" in d or "customer_id" in d:
                cid = d.get("customer_id") or None
                code = str(d.get("customer_code") or "").strip()
                if code:
                    cur.execute("SELECT id FROM customers WHERE code=%s OR tax_code=%s LIMIT 2", (code, code))
                    rows = cur.fetchall()
                    if len(rows) != 1: return jsonify({"ok": False, "error": "Không tìm thấy (hoặc trùng) khách hàng theo mã KH / MST"}), 404
                    cid = rows[0]["id"]
                elif cid:
                    cur.execute("SELECT id FROM customers WHERE id=%s", (cid,))
                    if not cur.fetchone(): return jsonify({"ok": False, "error": "Không tìm thấy khách hàng"}), 404
                cur.execute("UPDATE portal_users SET customer_id=%s WHERE id=%s", (cid, uid))
            if "active" in d: cur.execute("UPDATE portal_users SET active=%s WHERE id=%s", (1 if d["active"] else 0, uid))
            if d.get("verify"): cur.execute("UPDATE portal_users SET email_verified_at=COALESCE(email_verified_at,NOW()), verify_token=NULL WHERE id=%s", (uid,))
            if d.get("unlock"): cur.execute("UPDATE portal_users SET failed_count=0, locked_until=NULL WHERE id=%s", (uid,))
            c.commit()
        finally:
            cur.close(); c.close()
        H("log_action")(f"Cập nhật tài khoản portal #{uid}: {d}", "portal_users", uid)
        return jsonify({"ok": True})
