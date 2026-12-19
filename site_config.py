# -*- coding: utf-8 -*-
"""Cấu hình nhận diện & hệ thống (12/2026) — mở rộng trang Hệ thống › Cấu hình chung.

Thẻ (tab):
  company  Thông tin công ty + logo (dùng cho thanh menu, trang đăng nhập, portal khách hàng, mẫu in)
  lang     Ngôn ngữ cho portal khách hàng và tài liệu gửi khách: thêm ngôn ngữ, sửa bản dịch từng chuỗi
  forms    Kho biểu mẫu (biên bản bàn giao, nghiệm thu…) có phiên bản + thay mẫu hệ thống (Word hợp đồng/phụ lục)
  smtp     Máy chủ gửi email (portal gửi mail xác nhận, đặt lại mật khẩu, thông báo)

Bảng: app_settings (k/v, dùng chung với fx_bank), i18n_languages, i18n_strings, doc_forms.
Mật khẩu SMTP mã hóa Fernet bằng khóa suy ra từ secret_key (đổi secret_key thì nhập lại mật khẩu SMTP),
hoặc đặt biến môi trường WMS_SMTP_PASSWORD (ưu tiên).
"""
import base64
import datetime as _dt
import hashlib
import os
import re
import shutil
import smtplib
import ssl
import threading
import time
import zipfile
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

from flask import jsonify, request, send_file, session
from werkzeug.utils import secure_filename

COMPANY_KEYS = ["company_initials", "company_name", "company_name_en", "company_short", "company_tagline", "company_address",
                "company_address_en", "company_tax_code", "company_phone", "company_hotline", "company_email",
                "company_website", "company_bank_account", "company_bank_name", "company_rep", "company_rep_title", "public_url", "portal_hosts", "internal_url"]
COMPANY_DEFAULTS = {"company_initials": "LW", "company_name": "Công ty LewuTech", "company_short": "LEWUTECH", "company_tagline": "Ops Platform",
                    "company_website": "https://lewutech.vn"}
SMTP_KEYS = ["smtp_host", "smtp_port", "smtp_security", "smtp_user", "smtp_from_email", "smtp_from_name", "smtp_reply_to"]
FORM_CATEGORIES = [("handover", "Biên bản bàn giao"), ("acceptance", "Biên bản nghiệm thu"), ("survey", "Biên bản khảo sát"),
                   ("incident", "Biên bản sự cố / xử lý"), ("recovery", "Biên bản thu hồi thiết bị"), ("contract", "Hợp đồng / phụ lục"),
                   ("quote", "Báo giá"), ("request", "Phiếu yêu cầu / đề nghị"), ("other", "Khác")]
FORM_EXT = {".docx", ".doc", ".xlsx", ".xls", ".pdf", ".odt", ".ods"}
LOGO_EXT = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".svg": "image/svg+xml", ".webp": "image/webp"}

# Chuỗi mặc định cho portal khách hàng (vi, en). Quản trị sửa / thêm ngôn ngữ ở thẻ Ngôn ngữ.
PORTAL_STRINGS = {
    "nav.home": ("Trang chủ", "Home"),
    "nav.services": ("Dịch vụ", "Services"),
    "nav.requests": ("Yêu cầu của tôi", "My requests"),
    "nav.contracts": ("Hợp đồng", "Contracts"),
    "nav.tickets": ("Hỗ trợ kỹ thuật", "Support tickets"),
    "nav.profile": ("Hồ sơ", "Profile"),
    "nav.login": ("Đăng nhập", "Sign in"),
    "nav.register": ("Đăng ký", "Sign up"),
    "nav.logout": ("Đăng xuất", "Sign out"),
    "home.title": ("Cổng dịch vụ khách hàng", "Customer service portal"),
    "home.subtitle": ("Đăng ký dịch vụ, dùng thử, báo sự cố và theo dõi yêu cầu của bạn tại một nơi.",
                      "Order services, request a trial, report incidents and track your requests in one place."),
    "home.cta_register": ("Tạo tài khoản", "Create an account"),
    "home.cta_login": ("Tôi đã có tài khoản", "I already have an account"),
    "auth.email": ("Email", "Email"),
    "auth.password": ("Mật khẩu", "Password"),
    "auth.password2": ("Nhập lại mật khẩu", "Confirm password"),
    "auth.full_name": ("Họ và tên", "Full name"),
    "auth.phone": ("Số điện thoại", "Phone number"),
    "auth.company": ("Tên công ty / tổ chức", "Company / organization"),
    "auth.tax_code": ("Mã số thuế", "Tax code"),
    "auth.address": ("Địa chỉ", "Address"),
    "auth.agree": ("Tôi đồng ý với điều khoản sử dụng và chính sách bảo mật", "I agree to the terms of use and privacy policy"),
    "auth.submit_register": ("Đăng ký", "Sign up"),
    "auth.submit_login": ("Đăng nhập", "Sign in"),
    "auth.forgot": ("Quên mật khẩu?", "Forgot password?"),
    "auth.reset_send": ("Gửi liên kết đặt lại mật khẩu", "Send reset link"),
    "auth.reset_new": ("Đặt mật khẩu mới", "Set new password"),
    "auth.check_email": ("Vui lòng kiểm tra email để xác nhận tài khoản.", "Please check your email to verify your account."),
    "auth.verified": ("Email đã được xác nhận. Bạn có thể đăng nhập.", "Your email is verified. You can sign in now."),
    "auth.invalid": ("Email hoặc mật khẩu không đúng.", "Incorrect email or password."),
    "auth.not_verified": ("Tài khoản chưa xác nhận email.", "Your email has not been verified yet."),
    "auth.locked": ("Đăng nhập sai quá nhiều lần, vui lòng thử lại sau 15 phút.", "Too many failed attempts, please try again in 15 minutes."),
    "req.new": ("Gửi yêu cầu mới", "New request"),
    "req.type": ("Loại yêu cầu", "Request type"),
    "req.type.purchase": ("Đăng ký mua dịch vụ", "Order a service"),
    "req.type.trial": ("Đăng ký dùng thử", "Request a trial"),
    "req.type.complaint": ("Khiếu nại", "Complaint"),
    "req.type.feedback": ("Góp ý", "Feedback"),
    "req.type.incident": ("Báo sự cố kỹ thuật", "Report an incident"),
    "req.service": ("Dịch vụ quan tâm", "Service of interest"),
    "req.subject": ("Tiêu đề", "Subject"),
    "req.content": ("Nội dung", "Details"),
    "req.site": ("Địa điểm lắp đặt / sử dụng", "Installation / service address"),
    "req.attachment": ("Tệp đính kèm", "Attachment"),
    "req.submit": ("Gửi yêu cầu", "Submit"),
    "req.sent": ("Đã gửi yêu cầu. Chúng tôi sẽ liên hệ sớm nhất.", "Your request has been sent. We will contact you shortly."),
    "req.status": ("Trạng thái", "Status"),
    "req.code": ("Mã yêu cầu", "Request no."),
    "req.date": ("Ngày gửi", "Submitted"),
    "req.reply": ("Phản hồi", "Reply"),
    "req.empty": ("Chưa có yêu cầu nào.", "No requests yet."),
    "st.new": ("Mới", "New"),
    "st.processing": ("Đang xử lý", "In progress"),
    "st.done": ("Đã xử lý", "Resolved"),
    "st.rejected": ("Từ chối", "Rejected"),
    "rating.title": ("Đánh giá mức độ hài lòng", "Rate your satisfaction"),
    "common.save": ("Lưu", "Save"),
    "common.cancel": ("Hủy", "Cancel"),
    "common.back": ("Quay lại", "Back"),
    "common.required": ("Bắt buộc", "Required"),
    "common.contact": ("Liên hệ", "Contact"),
    "common.hotline": ("Hotline", "Hotline"),
    "footer.copyright": ("Bản quyền thuộc", "Copyright"),
}


def _fernet(secret):
    from cryptography.fernet import Fernet
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(("lwt-smtp:" + str(secret)).encode()).digest()))


def init(app, ctx):
    H = lambda n: ctx[n]
    st = {"ok": False, "retry": 0}
    cache = {"brand": None, "t": 0, "strings": {}, "st": 0}
    app_dir = "/opt/wms" if os.path.isdir("/opt/wms") else os.path.dirname(os.path.abspath(__file__))
    BRAND_DIR = os.path.join(app_dir, "uploads", "branding")
    FORMS_DIR = os.path.join(app_dir, "uploads", "forms")
    SYSTEM_TEMPLATES = {  # khóa: (tên hiển thị, đường dẫn)
        "contract_vi": ("Hợp đồng — tiếng Việt", (ctx.get("CONTRACT_TEMPLATES") or {}).get("vi")),
        "contract_bilingual": ("Hợp đồng — song ngữ Việt/Anh", (ctx.get("CONTRACT_TEMPLATES") or {}).get("bilingual")),
        "appendix_bilingual": ("Phụ lục hợp đồng — song ngữ", (ctx.get("APPENDIX_TEMPLATES") or {}).get("bilingual")),
    }

    # ── Schema ──────────────────────────────────────────────────────────
    def ensure():
        if st["ok"]: return True
        if time.time() < st["retry"]: return False
        c = H("get_db")(); cur = c.cursor()
        try:
            cur.execute("SET SESSION lock_wait_timeout=5")
            cur.execute("""CREATE TABLE IF NOT EXISTS app_settings (
                k VARCHAR(64) PRIMARY KEY, v TEXT NULL, updated_by INT NULL,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP) DEFAULT CHARSET=utf8mb4""")
            cur.execute("""CREATE TABLE IF NOT EXISTS i18n_languages (
                code VARCHAR(10) PRIMARY KEY, name VARCHAR(60) NOT NULL, native_name VARCHAR(60) NULL,
                active TINYINT(1) NOT NULL DEFAULT 1, is_default TINYINT(1) NOT NULL DEFAULT 0, sort_order INT NOT NULL DEFAULT 100
                ) DEFAULT CHARSET=utf8mb4""")
            cur.execute("""CREATE TABLE IF NOT EXISTS i18n_strings (
                k VARCHAR(80) NOT NULL, lang VARCHAR(10) NOT NULL, text TEXT NOT NULL,
                updated_by INT NULL, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                PRIMARY KEY (k, lang)) DEFAULT CHARSET=utf8mb4""")
            cur.execute("""CREATE TABLE IF NOT EXISTS doc_forms (
                id INT AUTO_INCREMENT PRIMARY KEY, category VARCHAR(20) NOT NULL, name VARCHAR(200) NOT NULL,
                lang VARCHAR(10) NOT NULL DEFAULT 'vi', file_name VARCHAR(200) NOT NULL, orig_name VARCHAR(255) NOT NULL,
                size INT NOT NULL DEFAULT 0, version INT NOT NULL DEFAULT 1, group_id INT NULL,
                is_current TINYINT(1) NOT NULL DEFAULT 1, active TINYINT(1) NOT NULL DEFAULT 1, notes VARCHAR(500) NULL,
                uploaded_by INT NULL, uploaded_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                KEY idx_cat (category, is_current, active)) DEFAULT CHARSET=utf8mb4""")
            cur.execute("SELECT COUNT(*) FROM i18n_languages")
            if not cur.fetchone()[0]:
                cur.execute("INSERT INTO i18n_languages (code,name,native_name,active,is_default,sort_order) VALUES "
                            "('vi','Tiếng Việt','Tiếng Việt',1,1,10),('en','Tiếng Anh','English',1,0,20)")
            c.commit()
            st["ok"] = True
        except Exception as e:
            app.logger.warning("site_config: khong cap nhat duoc CSDL: %s", e)
            st["retry"] = time.time() + 300
        finally:
            try: cur.close(); c.close()
            except Exception: pass
        return st["ok"]
    ctx["site_config_ensure"] = ensure

    def get_settings(keys):
        out = {}
        if not ensure(): return out
        c = H("get_db")(); cur = c.cursor()
        try:
            cur.execute(f"SELECT k, v FROM app_settings WHERE k IN ({','.join(['%s'] * len(keys))})", tuple(keys))
            out = {k: v for k, v in cur.fetchall()}
        finally:
            cur.close(); c.close()
        return out

    def put_settings(d):
        c = H("get_db")(); cur = c.cursor()
        try:
            for k, v in d.items():
                cur.execute("""INSERT INTO app_settings (k, v, updated_by) VALUES (%s,%s,%s)
                    ON DUPLICATE KEY UPDATE v=VALUES(v), updated_by=VALUES(updated_by)""", (k, v, session.get("user_id")))
            c.commit()
        finally:
            cur.close(); c.close()
        cache["t"] = 0; cache["st"] = 0

    # ── Nhận diện (brand) ───────────────────────────────────────────────
    def _logo_file():
        if not os.path.isdir(BRAND_DIR): return None
        for ext in LOGO_EXT:
            p = os.path.join(BRAND_DIR, "logo" + ext)
            if os.path.isfile(p): return p
        return None

    def brand():
        if cache["brand"] is not None and time.time() - cache["t"] < 60:
            return cache["brand"]
        b = dict(COMPANY_DEFAULTS)
        try:
            b.update({k: v for k, v in get_settings(COMPANY_KEYS).items() if v})
        except Exception:
            pass
        lf = _logo_file()
        b["logo_url"] = f"/brand/logo?v={int(os.path.getmtime(lf))}" if lf else None
        b["logo_ext"] = os.path.splitext(lf)[1].lstrip(".") if lf else None   # app di dong khong hien duoc SVG
        b["initials"] = (b.get("company_initials") or "LW").strip()[:3].upper()
        if "ui_brand_extend" in ctx:   # màu chủ đạo, logo trên nền màu... (lwt/system/branding.py)
            try: b.update(ctx["ui_brand_extend"](b))
            except Exception: pass
        cache["brand"], cache["t"] = b, time.time()
        return b
    ctx["site_brand"] = brand
    ctx["site_get_settings"], ctx["site_put_settings"] = get_settings, put_settings
    ctx["site_brand_dir"], ctx["site_logo_file"] = BRAND_DIR, _logo_file

    @app.route("/brand/logo")
    def brand_logo():
        lf = _logo_file()
        if not lf: return ("", 404)
        resp = send_file(lf, mimetype=LOGO_EXT[os.path.splitext(lf)[1]], max_age=86400)
        resp.headers["X-Content-Type-Options"] = "nosniff"
        if lf.endswith(".svg"): resp.headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'"
        return resp

    # ── Ngôn ngữ ───────────────────────────────────────────────────────
    def languages(active_only=True):
        if not ensure(): return [{"code": "vi", "name": "Tiếng Việt", "native_name": "Tiếng Việt", "is_default": 1, "active": 1}]
        c = H("get_db")(); cur = c.cursor(dictionary=True)
        try:
            cur.execute("SELECT * FROM i18n_languages" + (" WHERE active=1" if active_only else "") + " ORDER BY sort_order, code")
            return cur.fetchall()
        finally:
            cur.close(); c.close()
    ctx["i18n_languages"] = languages

    def strings(lang):
        """Bản dịch portal cho 1 ngôn ngữ: mặc định (vi/en) ← ghi đè bởi CSDL. Ngôn ngữ mới thiếu chuỗi → tiếng Anh."""
        if time.time() - cache["st"] > 60:
            cache["strings"] = {}; cache["st"] = time.time()
        if lang in cache["strings"]: return cache["strings"][lang]
        base = {k: (v[1] if lang != "vi" else v[0]) for k, v in PORTAL_STRINGS.items()}
        if ensure():
            c = H("get_db")(); cur = c.cursor()
            try:
                cur.execute("SELECT k, text FROM i18n_strings WHERE lang=%s", (lang,))
                base.update({k: t for k, t in cur.fetchall() if t})
            finally:
                cur.close(); c.close()
        cache["strings"][lang] = base
        return base
    ctx["i18n_strings"] = strings

    # ── Email ──────────────────────────────────────────────────────────
    def smtp_conf():
        s = get_settings(SMTP_KEYS + ["smtp_password_enc"])
        pw = os.environ.get("WMS_SMTP_PASSWORD")
        if not pw and s.get("smtp_password_enc"):
            try: pw = _fernet(app.secret_key).decrypt(s["smtp_password_enc"].encode()).decode()
            except Exception: pw = None
        s["password"] = pw
        return s

    def send_mail(to, subject, html=None, text=None, conf=None):
        """Gửi email qua SMTP đã cấu hình. Trả về (ok, lỗi)."""
        s = conf or smtp_conf()
        if not s.get("smtp_host") or not s.get("smtp_from_email"):
            return False, "Chưa cấu hình máy chủ email (Hệ thống › Cấu hình chung › Email)"
        b = brand()
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = formataddr((s.get("smtp_from_name") or b.get("company_name") or "", s["smtp_from_email"]))
        msg["To"] = to if isinstance(to, str) else ", ".join(to)
        if s.get("smtp_reply_to"): msg["Reply-To"] = s["smtp_reply_to"]
        msg["Message-ID"] = make_msgid(domain=s["smtp_from_email"].split("@")[-1])
        msg.set_content(text or re.sub(r"<[^>]+>", "", html or ""))
        if html: msg.add_alternative(html, subtype="html")
        port = int(s.get("smtp_port") or 587)
        sec = s.get("smtp_security") or ("ssl" if port == 465 else "starttls")
        try:
            if sec == "ssl":
                srv = smtplib.SMTP_SSL(s["smtp_host"], port, timeout=20, context=ssl.create_default_context())
            else:
                srv = smtplib.SMTP(s["smtp_host"], port, timeout=20)
                if sec == "starttls": srv.starttls(context=ssl.create_default_context())
            with srv:
                if s.get("smtp_user"): srv.login(s["smtp_user"], s.get("password") or "")
                srv.send_message(msg)
            return True, None
        except Exception as e:
            return False, str(e)[:300]
    ctx["send_mail"] = send_mail

    def send_mail_async(to, subject, html=None, text=None):
        threading.Thread(target=lambda: send_mail(to, subject, html, text), daemon=True).start()
    ctx["send_mail_async"] = send_mail_async

    # ── Dữ liệu cho các thẻ trên trang Cấu hình chung ──────────────────
    def view(tab):
        ensure()
        if tab == "company":
            s = dict(COMPANY_DEFAULTS); s.update({k: v for k, v in get_settings(COMPANY_KEYS).items() if v is not None})
            return {"company": s, "brand_info": brand()}
        if tab == "lang":
            langs = languages(False)
            c = H("get_db")(); cur = c.cursor()
            try:
                cur.execute("SELECT k, lang, text FROM i18n_strings")
                over = {}
                for k, l, t in cur.fetchall(): over.setdefault(k, {})[l] = t
            finally:
                cur.close(); c.close()
            rows = []
            for k, (vi, en) in PORTAL_STRINGS.items():
                vals = {}
                for lg in langs:
                    dflt = vi if lg["code"] == "vi" else en if lg["code"] == "en" else ""
                    vals[lg["code"]] = over.get(k, {}).get(lg["code"], dflt)
                rows.append({"k": k, "vals": vals})
            return {"langs": langs, "i18n_rows": rows}
        if tab == "forms":
            c = H("get_db")(); cur = c.cursor(dictionary=True)
            try:
                cur.execute("""SELECT f.*, u.full_name AS by_name FROM doc_forms f LEFT JOIN users u ON f.uploaded_by=u.id
                    WHERE f.is_current=1 ORDER BY f.active DESC, f.category, f.name""")
                forms = cur.fetchall()
            finally:
                cur.close(); c.close()
            sys_t = [{"key": k, "label": v[0], "exists": bool(v[1] and os.path.isfile(v[1])),
                      "mtime": _dt.datetime.fromtimestamp(os.path.getmtime(v[1])) if v[1] and os.path.isfile(v[1]) else None}
                     for k, v in SYSTEM_TEMPLATES.items() if v[1]]
            return {"forms": forms, "form_cats": FORM_CATEGORIES, "form_cat_map": dict(FORM_CATEGORIES), "sys_templates": sys_t, "langs": languages()}
        if tab == "session":
            return ctx["session_policy_view"]() if "session_policy_view" in ctx else {}
        if tab == "push":
            return ctx["push_admin_view"]() if "push_admin_view" in ctx else {}
        if tab == "perm":
            return ctx["permissions_view"]() if "permissions_view" in ctx else {}
        if tab == "ui":
            return ctx["branding_view"]() if "branding_view" in ctx else {}
        if tab == "app":
            return ctx["portal_app_view"]() if "portal_app_view" in ctx else {}
        if tab == "smtp":
            s = get_settings(SMTP_KEYS + ["smtp_password_enc"])
            return {"smtp": {k: s.get(k) or "" for k in SMTP_KEYS}, "smtp_has_pw": bool(s.get("smtp_password_enc") or os.environ.get("WMS_SMTP_PASSWORD")),
                    "smtp_env_pw": bool(os.environ.get("WMS_SMTP_PASSWORD"))}
        return {}
    ctx["site_config_view"] = view

    def _admin():
        return H("logged_in")() and H("is_admin")()

    def _deny():
        return jsonify({"ok": False, "error": "Chỉ quản trị hệ thống"}), 403

    # ── API: công ty & logo ─────────────────────────────────────────────
    @app.route("/wms/api/site/company", methods=["POST"])
    def api_site_company():
        if not _admin(): return _deny()
        ensure()
        d = request.json or {}
        clean = {k: str(d.get(k) or "").strip()[:500] for k in COMPANY_KEYS if k in d}
        if "company_email" in clean and clean["company_email"] and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", clean["company_email"]):
            return jsonify({"ok": False, "error": "Email không hợp lệ"}), 400
        put_settings(clean)
        H("log_action")("Cập nhật thông tin công ty", "app_settings", None)
        return jsonify({"ok": True})

    @app.route("/wms/api/site/logo", methods=["POST", "DELETE"])
    def api_site_logo():
        if not _admin(): return _deny()
        os.makedirs(BRAND_DIR, exist_ok=True)
        for ext in LOGO_EXT:
            p = os.path.join(BRAND_DIR, "logo" + ext)
            if request.method == "DELETE" and os.path.isfile(p): os.remove(p)
        if request.method == "DELETE":
            cache["t"] = 0
            return jsonify({"ok": True})
        f = request.files.get("file")
        ext = os.path.splitext((f.filename if f else "") or "")[1].lower()
        if not f or ext not in LOGO_EXT: return jsonify({"ok": False, "error": "Chọn ảnh PNG, JPG, WEBP hoặc SVG"}), 400
        data = f.read(2 * 1024 * 1024 + 1)
        if len(data) > 2 * 1024 * 1024: return jsonify({"ok": False, "error": "Logo tối đa 2 MB"}), 400
        if ext == ".svg" and re.search(rb"<script|on\w+\s*=|javascript:", data, re.I):
            return jsonify({"ok": False, "error": "Tệp SVG chứa mã lệnh, không chấp nhận"}), 400
        sig = {".png": b"\x89PNG", ".jpg": b"\xff\xd8", ".jpeg": b"\xff\xd8", ".webp": b"RIFF"}.get(ext)
        if sig and not data.startswith(sig): return jsonify({"ok": False, "error": "Nội dung tệp không đúng định dạng ảnh"}), 400
        for e2 in LOGO_EXT:
            p = os.path.join(BRAND_DIR, "logo" + e2)
            if os.path.isfile(p): os.remove(p)
        with open(os.path.join(BRAND_DIR, "logo" + ext), "wb") as out:
            out.write(data)
        cache["t"] = 0
        H("log_action")("Cập nhật logo công ty", "app_settings", None)
        return jsonify({"ok": True, "url": brand()["logo_url"]})

    # ── API: ngôn ngữ ───────────────────────────────────────────────────
    @app.route("/wms/api/site/languages", methods=["POST"])
    def api_site_lang_add():
        if not _admin(): return _deny()
        ensure()
        d = request.json or {}
        code = str(d.get("code") or "").strip().lower()
        if not re.fullmatch(r"[a-z]{2,3}(-[a-z0-9]{2,4})?", code): return jsonify({"ok": False, "error": "Mã ngôn ngữ dạng ISO, vd: ja, ko, zh-cn"}), 400
        name = str(d.get("name") or "").strip()[:60]
        if not name: return jsonify({"ok": False, "error": "Nhập tên ngôn ngữ"}), 400
        c = H("get_db")(); cur = c.cursor()
        try:
            cur.execute("INSERT INTO i18n_languages (code,name,native_name,active,sort_order) VALUES (%s,%s,%s,1,%s)",
                        (code, name, str(d.get("native_name") or name)[:60], int(d.get("sort_order") or 100)))
            c.commit()
        except Exception as e:
            return jsonify({"ok": False, "error": "Ngôn ngữ đã có" if "Duplicate" in str(e) else str(e)}), 400
        finally:
            cur.close(); c.close()
        cache["st"] = 0
        H("log_action")(f"Thêm ngôn ngữ {code}", "i18n_languages", None)
        return jsonify({"ok": True})

    @app.route("/wms/api/site/languages/<code>", methods=["PUT"])
    def api_site_lang_edit(code):
        if not _admin(): return _deny()
        d = request.json or {}
        c = H("get_db")(); cur = c.cursor()
        try:
            if d.get("is_default"):
                cur.execute("UPDATE i18n_languages SET is_default=(code=%s), active=IF(code=%s,1,active)", (code, code))
            if "active" in d:
                cur.execute("SELECT is_default FROM i18n_languages WHERE code=%s", (code,))
                r = cur.fetchone()
                if r and r[0] and not d["active"]:
                    return jsonify({"ok": False, "error": "Không tắt được ngôn ngữ mặc định"}), 400
                cur.execute("UPDATE i18n_languages SET active=%s WHERE code=%s", (1 if d["active"] else 0, code))
            c.commit()
        finally:
            cur.close(); c.close()
        cache["st"] = 0
        return jsonify({"ok": True})

    @app.route("/wms/api/site/strings", methods=["POST"])
    def api_site_strings():
        if not _admin(): return _deny()
        items = (request.json or {}).get("items") or []
        c = H("get_db")(); cur = c.cursor()
        n = 0
        try:
            for it in items[:2000]:
                k, lg, tx = str(it.get("k") or ""), str(it.get("lang") or ""), str(it.get("text") or "")
                if k not in PORTAL_STRINGS or not re.fullmatch(r"[a-z]{2,3}(-[a-z0-9]{2,4})?", lg): continue
                cur.execute("""INSERT INTO i18n_strings (k, lang, text, updated_by) VALUES (%s,%s,%s,%s)
                    ON DUPLICATE KEY UPDATE text=VALUES(text), updated_by=VALUES(updated_by)""", (k, lg, tx[:2000], session.get("user_id")))
                n += 1
            c.commit()
        finally:
            cur.close(); c.close()
        cache["st"] = 0
        H("log_action")(f"Cập nhật {n} bản dịch portal", "i18n_strings", None)
        return jsonify({"ok": True, "saved": n})

    # ── API: biểu mẫu ───────────────────────────────────────────────────
    def _save_upload(f):
        ext = os.path.splitext(f.filename or "")[1].lower()
        if ext not in FORM_EXT: raise ValueError("Chỉ nhận Word, Excel, PDF hoặc OpenDocument")
        os.makedirs(FORMS_DIR, exist_ok=True)
        name = _dt.datetime.now().strftime("%Y%m%d%H%M%S") + "_" + os.urandom(3).hex() + ext
        p = os.path.join(FORMS_DIR, name)
        f.save(p)
        size = os.path.getsize(p)
        if size > 20 * 1024 * 1024:
            os.remove(p); raise ValueError("Tệp tối đa 20 MB")
        if ext in (".docx", ".xlsx") and not zipfile.is_zipfile(p):
            os.remove(p); raise ValueError("Tệp Word/Excel bị hỏng")
        return name, size

    @app.route("/wms/api/site/forms", methods=["POST"])
    def api_forms_add():
        if not _admin(): return _deny()
        ensure()
        f = request.files.get("file")
        if not f: return jsonify({"ok": False, "error": "Chọn tệp"}), 400
        cat = request.form.get("category") or "other"
        if cat not in dict(FORM_CATEGORIES): cat = "other"
        name = (request.form.get("name") or "").strip()[:200] or os.path.splitext(f.filename)[0]
        lang = (request.form.get("lang") or "vi")[:10]
        replace_id = request.form.get("replace_id", type=int)
        try:
            fn, size = _save_upload(f)
        except ValueError as e:
            return jsonify({"ok": False, "error": str(e)}), 400
        c = H("get_db")(); cur = c.cursor(dictionary=True)
        try:
            version, group = 1, None
            if replace_id:
                cur.execute("SELECT id, version, group_id, category, name, lang FROM doc_forms WHERE id=%s", (replace_id,))
                old = cur.fetchone()
                if old:
                    group = old["group_id"] or old["id"]; version = old["version"] + 1
                    cat, name, lang = old["category"], request.form.get("name") or old["name"], old["lang"]
                    cur.execute("UPDATE doc_forms SET is_current=0 WHERE id=%s OR group_id=%s", (group, group))
            cur.execute("""INSERT INTO doc_forms (category,name,lang,file_name,orig_name,size,version,group_id,notes,uploaded_by)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                        (cat, name, lang, fn, secure_filename(f.filename) or fn, size, version, group,
                         (request.form.get("notes") or "")[:500], session.get("user_id")))
            fid = cur.lastrowid
            if not group: cur.execute("UPDATE doc_forms SET group_id=id WHERE id=%s", (fid,))
            c.commit()
        finally:
            cur.close(); c.close()
        H("log_action")(f"Tải lên biểu mẫu {name} v{version}", "doc_forms", fid)
        return jsonify({"ok": True, "id": fid, "version": version})

    @app.route("/wms/api/site/forms/<int:fid>", methods=["PUT"])
    def api_forms_edit(fid):
        if not _admin(): return _deny()
        d = request.json or {}
        c = H("get_db")(); cur = c.cursor()
        try:
            if "active" in d:
                cur.execute("UPDATE doc_forms SET active=%s WHERE id=%s OR group_id=(SELECT g FROM (SELECT group_id g FROM doc_forms WHERE id=%s) t)",
                            (1 if d["active"] else 0, fid, fid))
            if d.get("name"):
                cat = d.get("category") if d.get("category") in dict(FORM_CATEGORIES) else None
                cur.execute("UPDATE doc_forms SET name=%s, category=COALESCE(%s,category), notes=%s WHERE id=%s",
                            (str(d["name"])[:200], cat, str(d.get("notes") or "")[:500], fid))
            c.commit()
        finally:
            cur.close(); c.close()
        return jsonify({"ok": True})

    @app.route("/wms/forms/<int:fid>/download")
    def form_download(fid):
        if not H("logged_in")(): return jsonify({"ok": False}), 401
        c = H("get_db")(); cur = c.cursor(dictionary=True)
        try:
            cur.execute("SELECT * FROM doc_forms WHERE id=%s", (fid,))
            f = cur.fetchone()
        finally:
            cur.close(); c.close()
        if not f or (not f["active"] and not H("is_admin")()): return jsonify({"ok": False, "error": "Không tìm thấy"}), 404
        p = os.path.join(FORMS_DIR, os.path.basename(f["file_name"]))
        if not os.path.isfile(p): return jsonify({"ok": False, "error": "Tệp không còn trên máy chủ"}), 404
        ext = os.path.splitext(f["file_name"])[1]
        nice = re.sub(r"[\\/:*?\"<>|]+", "_", f["name"]) + (f" v{f['version']}" if f["version"] > 1 else "") + ext
        return send_file(p, as_attachment=True, download_name=nice)

    @app.route("/wms/api/site/forms/<int:fid>/history")
    def api_forms_history(fid):
        if not _admin(): return _deny()
        c = H("get_db")(); cur = c.cursor(dictionary=True)
        try:
            cur.execute("""SELECT f.id, f.version, f.orig_name, f.size, f.uploaded_at, u.full_name AS by_name, f.is_current
                FROM doc_forms f LEFT JOIN users u ON f.uploaded_by=u.id
                WHERE f.group_id=(SELECT g FROM (SELECT group_id g FROM doc_forms WHERE id=%s) t) ORDER BY f.version DESC""", (fid,))
            rows = cur.fetchall()
        finally:
            cur.close(); c.close()
        for r in rows: r["uploaded_at"] = r["uploaded_at"].strftime("%d/%m/%Y %H:%M") if r["uploaded_at"] else ""
        return jsonify({"ok": True, "data": rows})

    @app.route("/wms/forms")
    def forms_page():
        from flask import redirect
        if not H("logged_in")(): return redirect("/wms/login")
        ensure()
        c = H("get_db")(); cur = c.cursor(dictionary=True)
        try:
            cur.execute("""SELECT id, category, name, lang, version, size, orig_name, notes, uploaded_at FROM doc_forms
                WHERE is_current=1 AND active=1 ORDER BY category, name""")
            rows = cur.fetchall()
        finally:
            cur.close(); c.close()
        groups = [(k, lbl, [r for r in rows if r["category"] == k]) for k, lbl in FORM_CATEGORIES]
        return H("render")("main.html", page="forms", form_groups=[g for g in groups if g[2]], langs=languages(), **H("base_ctx")())

    # Mẫu hệ thống (Word hợp đồng / phụ lục dùng khi xuất)
    @app.route("/wms/api/site/system-templates/<key>", methods=["GET", "POST"])
    def api_sys_template(key):
        if not _admin(): return _deny()
        if key not in SYSTEM_TEMPLATES or not SYSTEM_TEMPLATES[key][1]: return jsonify({"ok": False, "error": "Không có mẫu này"}), 404
        label, path = SYSTEM_TEMPLATES[key]
        if request.method == "GET":
            if not os.path.isfile(path): return jsonify({"ok": False, "error": "Chưa có tệp mẫu trên máy chủ"}), 404
            return send_file(path, as_attachment=True, download_name=os.path.basename(path))
        f = request.files.get("file")
        if not f or not (f.filename or "").lower().endswith(".docx"): return jsonify({"ok": False, "error": "Chọn tệp Word .docx"}), 400
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".upload"
        f.save(tmp)
        try:
            from docxtpl import DocxTemplate
            DocxTemplate(tmp).get_undeclared_template_variables()
        except Exception as e:
            os.remove(tmp)
            return jsonify({"ok": False, "error": f"Mẫu Word không hợp lệ (lỗi cú pháp {{{{ }}}}): {str(e)[:200]}"}), 400
        if os.path.isfile(path):
            shutil.copy2(path, path + "." + _dt.datetime.now().strftime("%Y%m%d%H%M%S") + ".bak")
        os.replace(tmp, path)
        H("log_action")(f"Thay mẫu hệ thống {label}", "templates", None)
        return jsonify({"ok": True})

    # ── API: email ──────────────────────────────────────────────────────
    @app.route("/wms/api/site/smtp", methods=["POST"])
    def api_site_smtp():
        if not _admin(): return _deny()
        ensure()
        d = request.json or {}
        clean = {k: str(d.get(k) or "").strip()[:200] for k in SMTP_KEYS if k in d}
        if clean.get("smtp_security") and clean["smtp_security"] not in ("ssl", "starttls", "none"):
            return jsonify({"ok": False, "error": "Kiểu bảo mật không hợp lệ"}), 400
        if clean.get("smtp_port") and not clean["smtp_port"].isdigit():
            return jsonify({"ok": False, "error": "Cổng phải là số"}), 400
        for k in ("smtp_from_email", "smtp_reply_to"):
            if clean.get(k) and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", clean[k]):
                return jsonify({"ok": False, "error": "Email không hợp lệ"}), 400
        if d.get("password"):
            clean["smtp_password_enc"] = _fernet(app.secret_key).encrypt(str(d["password"]).encode()).decode()
        if d.get("clear_password"):
            clean["smtp_password_enc"] = ""
        put_settings(clean)
        H("log_action")("Cập nhật cấu hình email (SMTP)", "app_settings", None)
        return jsonify({"ok": True})

    @app.route("/wms/api/site/smtp/test", methods=["POST"])
    def api_site_smtp_test():
        if not _admin(): return _deny()
        to = str((request.json or {}).get("to") or "").strip()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", to): return jsonify({"ok": False, "error": "Nhập email nhận thử"}), 400
        b = brand()
        ok, err = send_mail(to, f"[{b.get('company_short')}] Email thử từ hệ thống",
                            html=f"<p>Xin chào,</p><p>Đây là email thử từ <b>{b.get('company_name')}</b>. Cấu hình gửi email đã hoạt động.</p>")
        return (jsonify({"ok": True}) if ok else (jsonify({"ok": False, "error": err}), 502))
