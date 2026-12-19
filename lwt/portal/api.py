# -*- coding: utf-8 -*-
"""API JSON cho app di động của khách hàng (customer-app/) — /portal/api/v1

Nằm dưới /portal nên vẫn mở được trên tên miền riêng của portal (vd https://cskh.lewutech.vn),
nơi các trang nội bộ bị chặn.

Xác thực: POST /auth/login trả token ngẫu nhiên; app gửi "Authorization: Bearer <token>".
  * Server chỉ lưu SHA-256 của token (bảng portal_tokens), hạn TOKEN_DAYS ngày tính từ lần dùng cuối.
  * Token mất hiệu lực khi: đăng xuất, đổi / đặt lại mật khẩu (so pw_v với password_hash hiện tại),
    tài khoản bị khóa (active=0).
  * Không dùng cookie / session → không cần CSRF.
Nghiệp vụ (đăng ký, đăng nhập, gửi yêu cầu, đánh giá...) dùng chung với web qua ctx["portal_svc"]
(portal_ext.py) nên hai bên luôn cùng quy tắc.

Thông báo đẩy: app gửi FCM token lên /push/register (bảng portal_push_tokens). Khi nhân viên trả lời
hoặc đổi trạng thái yêu cầu, portal_ext gọi ctx["PORTAL_PUSH"] → gửi qua Firebase (dùng chung
service account với app nhân viên, ctx["fcm_app"]). App khách hàng phải là một Android / iOS app
trong CÙNG dự án Firebase.

Phát hành app Android cho khách: repo GitHub là private nên khách không tải được từ Releases. Quản trị tải file
APK (Releases → LewuTech CSKH) lên Cấu hình chung › App khách hàng; khách tải tại <portal>/portal/app
(nút "Tải app Android" trên trang chủ portal). Chỉ giữ 1 bản mới nhất.

Khởi tạo từ app.py (sau portal_ext):  from lwt.portal import api as portal_api; portal_api.init(app, globals())
"""
import datetime as _dt
import decimal
import hashlib
import json
import os
import re
import secrets
import threading
import time

from flask import g, jsonify, redirect, request, send_file, session
from itsdangerous import BadSignature, URLSafeTimedSerializer

API = "/portal/api/v1"
TOKEN_DAYS = 180
RATE = {"register": (5, 3600), "forgot": (5, 3600), "resend": (5, 3600), "login": (20, 600)}   # (số lần, giây) / IP


def _h(tok):
    return hashlib.sha256(tok.encode()).hexdigest()


def _j(v):
    """Giá trị CSDL → JSON (ngày giờ ISO, Decimal → số)."""
    if isinstance(v, decimal.Decimal): return float(v)
    if isinstance(v, _dt.datetime): return v.strftime("%Y-%m-%dT%H:%M:%S")
    if isinstance(v, _dt.date): return v.isoformat()
    if isinstance(v, dict): return {k: _j(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)): return [_j(x) for x in v]
    return v


USER_FIELDS = ("id", "email", "full_name", "phone", "company", "tax_code", "address", "lang", "customer_id", "created_at", "last_login")
REQ_FIELDS = ("id", "code", "type", "service", "subject", "content", "site_address", "attachment_name", "status",
              "staff_reply", "replied_at", "ticket_id", "rating", "rating_comment", "created_at", "updated_at")


def init(app, ctx):
    S = ctx["portal_svc"]
    signer = URLSafeTimedSerializer(app.secret_key, salt="portal-att")
    st = {"ok": False, "retry": 0}
    hits = {}
    hits_lock = threading.Lock()

    # ── Schema ──────────────────────────────────────────────────────────
    def ensure():
        if st["ok"]: return S.ensure()
        if time.time() < st["retry"] or not S.ensure(): return False
        c, cur = S.db()
        try:
            cur.execute("SET SESSION lock_wait_timeout=5")
            cur.execute("""CREATE TABLE IF NOT EXISTS portal_tokens (
                id INT AUTO_INCREMENT PRIMARY KEY, portal_user_id INT NOT NULL, token_hash CHAR(64) NOT NULL, pw_v VARCHAR(12) NOT NULL,
                device VARCHAR(120) NULL, created_at DATETIME DEFAULT CURRENT_TIMESTAMP, last_used DATETIME NULL, expires_at DATETIME NOT NULL,
                UNIQUE KEY uq_tok (token_hash), KEY idx_user (portal_user_id)) DEFAULT CHARSET=utf8mb4""")
            cur.execute("""CREATE TABLE IF NOT EXISTS portal_push_tokens (
                id INT AUTO_INCREMENT PRIMARY KEY, portal_user_id INT NOT NULL, token VARCHAR(255) NOT NULL, platform VARCHAR(10) NULL,
                app_version VARCHAR(20) NULL, created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                UNIQUE KEY uq_token (token), KEY idx_user (portal_user_id)) DEFAULT CHARSET=utf8mb4""")
            c.commit()
            st["ok"] = True
        except Exception as e:
            app.logger.warning("portal api: khong cap nhat duoc CSDL: %s", e)
            st["retry"] = time.time() + 300
        finally:
            cur.close(); c.close()
        return st["ok"]
    ctx["portal_api_ensure"] = ensure

    # ── Tiện ích ────────────────────────────────────────────────────────
    def ok(**kw):
        return jsonify({"ok": True, **_j(kw)})

    def err(msg, status=400, code=None):
        return jsonify({"ok": False, "error": msg, **({"code": code} if code else {})}), status

    def body():
        if request.is_json: return request.get_json(silent=True) or {}
        return request.form.to_dict()

    def client_ip():
        return (request.headers.get("X-Real-IP") or (request.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
                or request.remote_addr or "?")

    def limited(bucket):
        """Giới hạn số lần gọi theo IP (chống dò mật khẩu / spam email). True = vượt giới hạn."""
        n, win = RATE[bucket]
        now = time.time()
        key = (bucket, client_ip())
        with hits_lock:
            arr = [t for t in hits.get(key, []) if now - t < win]
            arr.append(now)
            hits[key] = arr
            if len(hits) > 5000:   # dọn bớt khi quá nhiều IP
                for k in list(hits)[:2500]: hits.pop(k, None)
        return len(arr) > n

    def lang(u=None):
        codes = {l["code"] for l in ctx["i18n_languages"]()} if "i18n_languages" in ctx else {"vi", "en"}
        l = (request.headers.get("X-Lang") or request.args.get("lang") or (u or {}).get("lang") or
             (request.accept_languages.best_match(list(codes)) if request.accept_languages else None) or "vi")
        return l if l in codes else "vi"

    def vi(l):
        return l == "vi"

    def user_out(u):
        return _j({k: u.get(k) for k in USER_FIELDS})

    def req_out(r):
        d = {k: r.get(k) for k in REQ_FIELDS}
        if r.get("attachment"):
            d["attachment_url"] = f"{API}/requests/{r['id']}/attachment?s=" + signer.dumps({"r": r["id"], "u": r["portal_user_id"]})
        return _j(d)

    def issue_token(u, device=None):
        tok = secrets.token_urlsafe(32)
        c, cur = S.db()
        try:
            cur.execute("INSERT INTO portal_tokens (portal_user_id, token_hash, pw_v, device, last_used, expires_at) VALUES (%s,%s,%s,%s,NOW(),%s)",
                        (u["id"], _h(tok), u["password_hash"][-12:], (device or "")[:120],
                         _dt.datetime.now() + _dt.timedelta(days=TOKEN_DAYS)))
            cur.execute("DELETE FROM portal_tokens WHERE portal_user_id=%s AND expires_at<NOW()", (u["id"],))
            c.commit()
        finally:
            cur.close(); c.close()
        return tok

    def bearer():
        a = request.headers.get("Authorization", "")
        return a[7:].strip() if a.startswith("Bearer ") else ""

    def current():
        """Khách hàng của token hiện tại (dict) hoặc None. Gia hạn token nếu lần dùng cuối > 1 giờ."""
        if hasattr(g, "pu"): return g.pu
        g.pu = None
        tok = bearer()
        if not tok or not ensure(): return None
        c, cur = S.db()
        try:
            cur.execute("""SELECT u.*, t.id AS tok_id, t.pw_v, t.last_used AS tok_used FROM portal_tokens t
                JOIN portal_users u ON u.id=t.portal_user_id WHERE t.token_hash=%s AND t.expires_at>NOW() AND u.active=1""", (_h(tok),))
            u = cur.fetchone()
            if not u or u["pw_v"] != u["password_hash"][-12:]: return None
            if not u["tok_used"] or (_dt.datetime.now() - u["tok_used"]).total_seconds() > 3600:
                cur.execute("UPDATE portal_tokens SET last_used=NOW(), expires_at=%s WHERE id=%s",
                            (_dt.datetime.now() + _dt.timedelta(days=TOKEN_DAYS), u["tok_id"]))
                c.commit()
        finally:
            cur.close(); c.close()
        g.pu = u
        return u

    def need():
        u = current()
        if u: return u, None
        return None, err("Phiên đăng nhập đã hết hạn, vui lòng đăng nhập lại." if vi(lang()) else "Your session has expired, please sign in again.",
                         401, "auth")

    # ── Cấu hình cho app (không cần đăng nhập) ──────────────────────────
    @app.route(API + "/config")
    def papi_config():
        if not ensure(): return err("Hệ thống đang bảo trì, vui lòng thử lại sau.", 503, "maintenance")
        l = lang(current())
        b = ctx["site_brand"]() if "site_brand" in ctx else {}
        t = S.T(l)
        langs = ctx["i18n_languages"]() if "i18n_languages" in ctx else [{"code": "vi", "native_name": "Tiếng Việt"}, {"code": "en", "native_name": "English"}]
        return ok(
            lang=l,
            brand={k: b.get(k) for k in ("company_name", "company_name_en", "company_short", "company_tagline", "company_hotline",
                                         "company_phone", "company_email", "company_website", "company_address", "initials", "logo_url", "logo_ext")},
            languages=[{"code": x["code"], "name": x.get("native_name") or x.get("name") or x["code"]} for x in langs],
            strings=t,
            request_types=[{"code": k, "label": t.get("req.type." + k, k)} for k in S.REQ_TYPES],
            statuses=[{"code": k, "label": t.get("st." + k, k)} for k in S.REQ_STATUS],
            services=S.services(),
            email_verification=S.smtp_ready(),
        )

    # ── Tài khoản ───────────────────────────────────────────────────────
    @app.route(API + "/auth/register", methods=["POST"])
    def papi_register():
        if not ensure(): return err("Hệ thống đang bảo trì, vui lòng thử lại sau.", 503, "maintenance")
        l = lang()
        if limited("register"): return err("Thao tác quá nhiều lần, vui lòng thử lại sau." if vi(l) else "Too many attempts, try again later.", 429)
        d = body()
        pw = str(d.get("password") or "")
        r = S.register(d, pw, str(d.get("password2", pw)), d.get("agree"), l)
        if r.get("error"): return err(r["error"])
        if r["verify"]:
            return ok(verify=True, message=S.T(l).get("auth.check_email", ""))
        c, cur = S.db()
        try:
            cur.execute("SELECT * FROM portal_users WHERE id=%s", (r["uid"],)); u = cur.fetchone()
        finally:
            cur.close(); c.close()
        return ok(verify=False, token=issue_token(u, d.get("device")), user=user_out(u))

    @app.route(API + "/auth/login", methods=["POST"])
    def papi_login():
        if not ensure(): return err("Hệ thống đang bảo trì, vui lòng thử lại sau.", 503, "maintenance")
        l = lang()
        if limited("login"): return err("Thao tác quá nhiều lần, vui lòng thử lại sau." if vi(l) else "Too many attempts, try again later.", 429)
        d = body()
        u, e = S.authenticate(d.get("email"), str(d.get("password") or ""), l)
        if e: return err(e[1], 401, e[0])
        return ok(token=issue_token(u, d.get("device")), user=user_out(u))

    @app.route(API + "/auth/logout", methods=["POST"])
    def papi_logout():
        tok = bearer()
        d = body()
        if tok and ensure():
            c, cur = S.db()
            try:
                cur.execute("SELECT portal_user_id FROM portal_tokens WHERE token_hash=%s", (_h(tok),))
                row = cur.fetchone()
                cur.execute("DELETE FROM portal_tokens WHERE token_hash=%s", (_h(tok),))
                if row and d.get("push_token"):
                    cur.execute("DELETE FROM portal_push_tokens WHERE token=%s AND portal_user_id=%s", (str(d["push_token"])[:255], row["portal_user_id"]))
                c.commit()
            finally:
                cur.close(); c.close()
        return ok()

    @app.route(API + "/auth/forgot", methods=["POST"])
    def papi_forgot():
        l = lang()
        if limited("forgot"): return err("Thao tác quá nhiều lần, vui lòng thử lại sau." if vi(l) else "Too many attempts, try again later.", 429)
        if not S.ensure(): return err("Hệ thống đang bảo trì, vui lòng thử lại sau.", 503, "maintenance")
        return ok(message=S.forgot(body().get("email"), l))

    @app.route(API + "/auth/resend", methods=["POST"])
    def papi_resend():
        l = lang()
        if limited("resend"): return err("Thao tác quá nhiều lần, vui lòng thử lại sau." if vi(l) else "Too many attempts, try again later.", 429)
        if not S.ensure(): return err("Hệ thống đang bảo trì, vui lòng thử lại sau.", 503, "maintenance")
        S.resend_verify(body().get("email"))
        return ok(message=S.T(l).get("auth.check_email", ""))

    @app.route(API + "/me", methods=["GET", "PUT"])
    def papi_me():
        u, r = need()
        if r: return r
        if request.method == "GET": return ok(user=user_out(u))
        d = body()
        e, _ = S.update_profile(u, {k: d.get(k) for k in S.PROFILE_FIELDS}, None, "", lang(u))
        if e: return err(e)
        if d.get("lang"): S.set_lang(u, d["lang"])
        c, cur = S.db()
        try:
            cur.execute("SELECT * FROM portal_users WHERE id=%s", (u["id"],)); u = cur.fetchone()
        finally:
            cur.close(); c.close()
        return ok(user=user_out(u))

    @app.route(API + "/me/password", methods=["POST"])
    def papi_password():
        u, r = need()
        if r: return r
        d = body()
        new = str(d.get("new_password") or "")
        if not new: return err("Nhập mật khẩu mới." if vi(lang(u)) else "Enter a new password.")
        e, ph = S.update_profile(u, {}, str(d.get("current_password") or ""), new, lang(u))
        if e: return err(e)
        # Đổi mật khẩu → mọi token cũ mất hiệu lực (pw_v khác); cấp token mới cho máy đang dùng
        c, cur = S.db()
        try:
            cur.execute("DELETE FROM portal_tokens WHERE portal_user_id=%s", (u["id"],)); c.commit()
        finally:
            cur.close(); c.close()
        u = dict(u, password_hash=ph)
        return ok(token=issue_token(u, d.get("device")))

    # ── Dữ liệu ─────────────────────────────────────────────────────────
    @app.route(API + "/home")
    def papi_home():
        u, r = need()
        if r: return r
        d = S.dashboard(u)
        return ok(user=user_out(u), counts=d["counts"], requests=[req_out(x) for x in d["reqs"]],
                  contracts=d["contracts"], tickets=d["tickets"], linked=bool(u["customer_id"]))

    @app.route(API + "/requests", methods=["GET", "POST"])
    def papi_requests():
        u, r = need()
        if r: return r
        if request.method == "GET":
            return ok(items=[req_out(x) for x in S.requests(u, request.args.get("status"))])
        d = body()
        att = None
        up = request.files.get("attachment") or request.files.get("file")
        if up and up.filename:
            att = (up.filename, up.read(10 * 1024 * 1024 + 1))
        res = S.create_request(u, d.get("type"), d, att, lang(u))
        if res.get("error"): return err(res["error"])
        return ok(id=res["id"], code=res["code"], ticket_no=res["ticket_no"], message=S.T(lang(u)).get("req.sent", ""))

    @app.route(API + "/requests/<int:rid>")
    def papi_request(rid):
        u, r = need()
        if r: return r
        req = S.own_request(u, rid)
        if not req: return err("Không tìm thấy." if vi(lang(u)) else "Not found.", 404)
        return ok(item=req_out(req), ticket=S.ticket_of(req))

    @app.route(API + "/requests/<int:rid>/rating", methods=["POST"])
    def papi_rating(rid):
        u, r = need()
        if r: return r
        d = body()
        if not S.rate(u, rid, d.get("rating"), d.get("comment")):
            return err("Chỉ đánh giá được yêu cầu đã xử lý xong (1–5 sao)." if vi(lang(u)) else "Only resolved requests can be rated (1–5 stars).")
        return ok(item=req_out(S.own_request(u, rid)))

    @app.route(API + "/requests/<int:rid>/attachment")
    def papi_attachment(rid):
        """Tải tệp đính kèm bằng liên kết ký số (attachment_url, hạn 30 phút) — mở được bằng trình duyệt điện thoại."""
        try:
            s = signer.loads(request.args.get("s") or "", max_age=1800)
        except BadSignature:
            return err("Liên kết đã hết hạn.", 403)
        if s.get("r") != rid: return err("Liên kết không hợp lệ.", 403)
        c, cur = S.db()
        try:
            cur.execute("SELECT * FROM portal_requests WHERE id=%s AND portal_user_id=%s", (rid, s.get("u"))); req = cur.fetchone()
        finally:
            cur.close(); c.close()
        p = S.att_file(req)
        if not p: return err("Không tìm thấy tệp.", 404)
        return send_file(p, as_attachment=True, download_name=req["attachment_name"] or "attachment")

    @app.route(API + "/contracts")
    def papi_contracts():
        u, r = need()
        if r: return r
        return ok(items=S.contracts(u), linked=bool(u["customer_id"]))

    @app.route(API + "/tickets")
    def papi_tickets():
        u, r = need()
        if r: return r
        return ok(items=S.tickets(u), linked=bool(u["customer_id"]))

    # ── Thông báo đẩy ───────────────────────────────────────────────────
    @app.route(API + "/push/register", methods=["POST"])
    def papi_push_register():
        u, r = need()
        if r: return r
        d = body()
        tok = str(d.get("token") or "").strip()
        if not tok or len(tok) > 255: return err("token?")
        c, cur = S.db()
        try:
            cur.execute("""INSERT INTO portal_push_tokens (portal_user_id, token, platform, app_version) VALUES (%s,%s,%s,%s)
                ON DUPLICATE KEY UPDATE portal_user_id=VALUES(portal_user_id), platform=VALUES(platform), app_version=VALUES(app_version)""",
                        (u["id"], tok, str(d.get("platform") or "")[:10], str(d.get("app_version") or "")[:20]))
            c.commit()
        finally:
            cur.close(); c.close()
        return ok(enabled=bool(ctx.get("fcm_app") and ctx["fcm_app"]()))

    @app.route(API + "/push/unregister", methods=["POST"])
    def papi_push_unregister():
        u, r = need()
        if r: return r
        c, cur = S.db()
        try:
            cur.execute("DELETE FROM portal_push_tokens WHERE token=%s AND portal_user_id=%s", (str(body().get("token") or "")[:255], u["id"]))
            c.commit()
        finally:
            cur.close(); c.close()
        return ok()

    def send_push(portal_user_id, title, text, link="", ntype="portal"):
        """Gửi thông báo tới mọi thiết bị của khách hàng. Trả (số gửi được, số lỗi)."""
        fa = ctx["fcm_app"]() if ctx.get("fcm_app") else None
        if not fa or not ensure(): return 0, 0
        from firebase_admin import messaging
        c, cur = S.db()
        try:
            cur.execute("SELECT id, token FROM portal_push_tokens WHERE portal_user_id=%s", (portal_user_id,))
            toks = cur.fetchall()
        finally:
            cur.close(); c.close()
        sent = fail = 0
        dead = []
        for t in toks:
            msg = messaging.Message(
                token=t["token"],
                notification=messaging.Notification(title=(title or "")[:180], body=(text or "")[:400]),
                data={"link": link or "", "type": ntype or "portal"},
                android=messaging.AndroidConfig(priority="high", notification=messaging.AndroidNotification(sound="default")),
                apns=messaging.APNSConfig(payload=messaging.APNSPayload(aps=messaging.Aps(sound="default"))),
            )
            try:
                messaging.send(msg, app=fa); sent += 1
            except (messaging.UnregisteredError, messaging.SenderIdMismatchError):
                dead.append(t["id"]); fail += 1
            except Exception as e:
                app.logger.warning("portal push: %s", e); fail += 1
        if dead:
            c, cur = S.db()
            try:
                cur.execute(f"DELETE FROM portal_push_tokens WHERE id IN ({','.join(['%s'] * len(dead))})", tuple(dead)); c.commit()
            finally:
                cur.close(); c.close()
        return sent, fail

    def push_async(portal_user_id, title, text, link="", ntype="portal"):
        if not (ctx.get("fcm_app") and ctx["fcm_app"]()): return
        threading.Thread(target=send_push, args=(portal_user_id, title, text, link, ntype), daemon=True).start()

    ctx["PORTAL_PUSH"] = push_async
    ctx["portal_send_push"] = send_push

    # ── Phát hành file APK cho khách hàng ───────────────────────────────
    app_dir = "/opt/wms" if os.path.isdir("/opt/wms") else os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    APK_DIR = os.path.join(app_dir, "uploads", "portal-app")
    APK_META = os.path.join(APK_DIR, "meta.json")
    APK_MAX = 200 * 1024 * 1024

    def apk_info():
        """Thông tin bản APK đang phát hành (None nếu chưa có)."""
        try:
            with open(APK_META, encoding="utf-8") as fo: m = json.load(fo)
        except (OSError, ValueError):
            return None
        p = os.path.join(APK_DIR, os.path.basename(m.get("file") or ""))
        if not m.get("file") or not os.path.isfile(p): return None
        m["size_mb"] = round(os.path.getsize(p) / 1048576, 1)
        return m
    ctx["portal_app_info"] = apk_info

    def app_view():
        b = ctx["site_brand"]() if "site_brand" in ctx else {}
        base = (os.environ.get("WMS_PUBLIC_URL") or b.get("public_url") or request.host_url).rstrip("/")
        return {"apk": apk_info(), "apk_link": base + "/portal/app"}
    ctx["portal_app_view"] = app_view

    @app.route("/portal/app")
    def portal_app_page():
        return redirect("/portal/app/android.apk" if apk_info() else "/portal")

    @app.route("/portal/app/android.apk")
    def portal_app_apk():
        m = apk_info()
        if not m: return err("Chưa có bản cài đặt.", 404)
        resp = send_file(os.path.join(APK_DIR, os.path.basename(m["file"])), mimetype="application/vnd.android.package-archive",
                         as_attachment=True, download_name=m.get("download_name") or "LewuTech-CSKH.apk", max_age=300)
        return resp

    @app.route("/wms/api/portal-app", methods=["POST", "DELETE"])
    def portal_app_upload():
        if not (ctx["logged_in"]() and ctx["is_admin"]()): return err("Chỉ quản trị hệ thống", 403)
        os.makedirs(APK_DIR, exist_ok=True)
        old = apk_info()
        if request.method == "DELETE":
            if old:
                try: os.remove(os.path.join(APK_DIR, os.path.basename(old["file"])))
                except OSError: pass
            try: os.remove(APK_META)
            except OSError: pass
            ctx["log_action"]("Gỡ file cài app khách hàng", "portal_app", 0)
            return ok()
        f = request.files.get("file")
        if not f or not f.filename.lower().endswith(".apk"): return err("Chọn file .apk (tải từ GitHub › Releases › LewuTech CSKH)")
        head = f.stream.read(4); f.stream.seek(0)
        if head != b"PK\x03\x04": return err("File không phải gói APK hợp lệ")
        name = "cskh-" + secrets.token_hex(6) + ".apk"
        path = os.path.join(APK_DIR, name)
        f.save(path)
        if os.path.getsize(path) > APK_MAX:
            os.remove(path); return err("File quá lớn (> 200 MB)")
        mv = re.search(r"(\d+\.\d+\.\d+)(?:-b(\d+))?", f.filename)
        meta = {"file": name, "original_name": f.filename[:200], "version": (mv.group(1) + (f" (build {mv.group(2)})" if mv.group(2) else "")) if mv else "",
                "download_name": re.sub(r"[^A-Za-z0-9._-]", "_", os.path.basename(f.filename))[:120] or "LewuTech-CSKH.apk",
                "uploaded_at": _dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "uploaded_by": session.get("full_name") or ""}
        with open(APK_META + ".tmp", "w", encoding="utf-8") as fo: json.dump(meta, fo, ensure_ascii=False)
        os.replace(APK_META + ".tmp", APK_META)
        if old and old["file"] != name:
            try: os.remove(os.path.join(APK_DIR, os.path.basename(old["file"])))
            except OSError: pass
        ctx["log_action"](f"Phát hành app khách hàng {meta['version'] or meta['original_name']}", "portal_app", 0)
        return ok(apk=apk_info())
