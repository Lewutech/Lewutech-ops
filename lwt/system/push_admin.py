# -*- coding: utf-8 -*-
"""Cấu hình chung › 🔔 Thông báo đẩy (Firebase Cloud Messaging) — chỉ Quản trị (12/2026).

Gửi thông báo đẩy đã có sẵn (mobile_api.py cho app nhân viên, lwt/portal/api.py cho app khách hàng); trang này
giúp cấu hình và kiểm tra mà không cần vào máy chủ:
  * Trạng thái máy chủ: thư viện firebase-admin, file khóa service account (dự án, email dịch vụ — KHÔNG bao giờ
    hiển thị / trả về khóa bí mật), lỗi khởi tạo, lỗi gửi gần nhất.
  * Tải lên file khóa service account (.json) → lưu đúng chỗ, quyền 600, nạp lại ngay. Kiểm tra file đúng loại và
    cùng dự án Firebase với file cấu hình app (google-services.json).
  * Trạng thái từng app / nền tảng: có file cấu hình Firebase trong mã nguồn chưa (build app mới có thông báo).
  * Thiết bị đã đăng ký (app nhân viên + app khách hàng), gỡ thiết bị, gửi thử tới một người.
  * Tùy chọn đẩy tin nhắn chat (riêng / nhóm). Nhắc tên (@) luôn đẩy.
"""
import json
import os
import stat
import tempfile

from flask import jsonify, request

APP_DIR = "/opt/wms" if os.path.isdir("/opt/wms") else os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SET_KEYS = ["push_chat_direct", "push_chat_group"]
APPS = [  # (khóa, tên, thư mục mã nguồn, package / bundle id, tên secret GitHub Android, iOS)
    ("staff", "App nhân viên (LewuTech)", "mobile", "vn.lewutech.ops", "GOOGLE_SERVICES_JSON", "GOOGLE_SERVICE_INFO_PLIST"),
    ("customer", "App khách hàng (LewuTech CSKH)", "customer-app", "vn.lewutech.cskh", "CUSTOMER_GOOGLE_SERVICES_JSON", "CUSTOMER_GOOGLE_SERVICE_INFO_PLIST"),
]


def _sa_info(path):
    """Đọc thông tin công khai của file service account (không trả khóa)."""
    out = {"path": path, "exists": os.path.isfile(path)}
    if not out["exists"]:
        return out
    try:
        mode = stat.S_IMODE(os.stat(path).st_mode)
        out["mode"] = oct(mode)[2:]
        out["mode_ok"] = not (mode & 0o077)
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
        out.update(project_id=d.get("project_id") or "", client_email=d.get("client_email") or "",
                   type_ok=d.get("type") == "service_account" and bool(d.get("private_key")))
    except Exception as e:
        out["read_error"] = str(e)[:200]
    return out


def _gs_project(path, package):
    """google-services.json: dự án + có app (package) cần thiết không."""
    if not os.path.isfile(path):
        return {"exists": False}
    try:
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
        pkgs = [c.get("client_info", {}).get("android_client_info", {}).get("package_name") for c in d.get("client", [])]
        return {"exists": True, "project_id": d.get("project_info", {}).get("project_id", ""), "has_app": package in pkgs, "packages": pkgs}
    except Exception as e:
        return {"exists": True, "error": str(e)[:200]}


def _plist_project(path, bundle):
    if not os.path.isfile(path):
        return {"exists": False}
    try:
        import plistlib
        with open(path, "rb") as fh:
            d = plistlib.load(fh)
        return {"exists": True, "project_id": d.get("PROJECT_ID", ""), "has_app": d.get("BUNDLE_ID") == bundle, "bundle": d.get("BUNDLE_ID", "")}
    except Exception as e:
        return {"exists": True, "error": str(e)[:200]}


def init(app, ctx):
    H = ctx.__getitem__

    def settings():
        s = H("site_get_settings")(SET_KEYS)
        return {k: (s.get(k) or "1") != "0" for k in SET_KEYS}

    ctx["push_settings"] = settings

    def _rows(sql, args=()):
        c = H("get_db")(); cur = c.cursor(dictionary=True)
        try:
            cur.execute(sql, args); return cur.fetchall()
        except Exception:
            return []
        finally:
            cur.close(); c.close()

    def view():
        st = ctx.get("push_state") or {}
        fa = ctx["fcm_app"]() if ctx.get("fcm_app") else None
        try:
            import firebase_admin  # noqa: F401
            lib = True
        except Exception:
            lib = False
        sa = _sa_info(ctx["fcm_cred_path"]() if ctx.get("fcm_cred_path") else os.path.join(APP_DIR, "firebase-service-account.json"))
        apps = []
        for key, name, folder, pkg, sec_a, sec_i in APPS:
            a = _gs_project(os.path.join(APP_DIR, folder, "google-services.json"), pkg)
            i = _plist_project(os.path.join(APP_DIR, folder, "GoogleService-Info.plist"), pkg)
            apps.append(dict(key=key, name=name, folder=folder, package=pkg, secret_android=sec_a, secret_ios=sec_i, android=a, ios=i))
        staff = _rows("""SELECT t.id, t.user_id, t.platform, t.app_version, t.updated_at, t.last_error, u.full_name, u.username, u.role
            FROM mobile_push_tokens t LEFT JOIN users u ON u.id=t.user_id ORDER BY t.updated_at DESC LIMIT 300""")
        cust = _rows("""SELECT t.platform, COUNT(*) AS n, MAX(t.updated_at) AS last FROM portal_push_tokens t GROUP BY t.platform""")
        stats = {"staff": {}, "customer": {r["platform"] or "?": int(r["n"]) for r in cust}}
        for r in staff:
            stats["staff"][r["platform"] or "?"] = stats["staff"].get(r["platform"] or "?", 0) + 1
        users = _rows("SELECT id, full_name, username, role FROM users WHERE active=1 ORDER BY full_name")
        return {"push": dict(lib=lib, ready=bool(fa), error=st.get("error"), last_send_error=st.get("last_send_error"), sa=sa,
                             apps=apps, tokens=staff, stats=stats, users=users, settings=settings(),
                             project_mismatch=bool(sa.get("project_id") and any(
                                 x[p].get("project_id") and x[p]["project_id"] != sa["project_id"] for x in apps for p in ("android", "ios"))))}

    ctx["push_admin_view"] = view

    def admin_only():
        if not H("logged_in")() or not H("is_admin")():
            return jsonify({"ok": False, "error": "Chỉ Quản trị"}), 403
        return None

    @app.route("/wms/api/site/push/credentials", methods=["POST"])
    def push_upload_credentials():
        r = admin_only()
        if r: return r
        f = request.files.get("file")
        if not f: return jsonify({"ok": False, "error": "Chọn file khóa service account (.json)"}), 400
        raw = f.read(200_000)
        try:
            d = json.loads(raw.decode("utf-8"))
        except Exception:
            return jsonify({"ok": False, "error": "File không phải JSON hợp lệ"}), 400
        if d.get("type") != "service_account" or not d.get("private_key") or not d.get("client_email") or not d.get("project_id"):
            return jsonify({"ok": False, "error": "Không phải file khóa service account của Firebase (thiếu type / private_key / client_email / project_id). "
                                                  "Lấy ở Firebase console › Project settings › Service accounts › Generate new private key."}), 400
        path = ctx["fcm_cred_path"]()
        folder = os.path.dirname(path) or "."
        try:
            fd, tmp = tempfile.mkstemp(prefix=".fsa-", dir=folder)
            with os.fdopen(fd, "wb") as fh:
                fh.write(raw)
            os.chmod(tmp, 0o600)
            os.replace(tmp, path)
        except Exception as e:
            return jsonify({"ok": False, "error": "Không ghi được file trên máy chủ: %s" % e}), 500
        fa = ctx["fcm_reload"]()
        st = ctx.get("push_state") or {}
        try:
            H("log_action")("push_credentials", "app_settings", None, None, "Tải lên khóa Firebase (dự án %s)" % d.get("project_id"))
        except Exception:
            pass
        return jsonify({"ok": bool(fa), "project_id": d.get("project_id"), "client_email": d.get("client_email"),
                        "error": None if fa else (st.get("error") or "Không khởi tạo được Firebase")})

    @app.route("/wms/api/site/push/reload", methods=["POST"])
    def push_reload():
        r = admin_only()
        if r: return r
        fa = ctx["fcm_reload"]()
        return jsonify({"ok": bool(fa), "error": None if fa else (ctx.get("push_state") or {}).get("error")})

    @app.route("/wms/api/site/push/settings", methods=["POST"])
    def push_save_settings():
        r = admin_only()
        if r: return r
        d = request.get_json(silent=True) or {}
        H("site_put_settings")({k: "1" if d.get(k) else "0" for k in SET_KEYS})
        return jsonify({"ok": True, "settings": settings()})

    @app.route("/wms/api/site/push/test", methods=["POST"])
    def push_test():
        r = admin_only()
        if r: return r
        uid = int((request.get_json(silent=True) or {}).get("user_id") or 0)
        if not uid: return jsonify({"ok": False, "error": "Chọn người nhận"}), 400
        if not (ctx.get("fcm_app") and ctx["fcm_app"]()):
            return jsonify({"ok": False, "error": (ctx.get("push_state") or {}).get("error") or "Firebase chưa cấu hình"})
        n = _rows("SELECT COUNT(*) AS n FROM mobile_push_tokens WHERE user_id=%s", (uid,))
        if not n or not n[0]["n"]:
            return jsonify({"ok": False, "error": "Người này chưa có thiết bị nào đăng ký (mở app, đăng nhập và cho phép thông báo)"})
        ok, fail = H("send_push")([uid], "LewuTech – thử thông báo", "Quản trị gửi thử: nếu bạn thấy tin này, thông báo đẩy đã hoạt động.", "/notifications", "test")
        st = ctx.get("push_state") or {}
        return jsonify({"ok": ok > 0, "sent": ok, "failed": fail,
                        "error": None if ok else (st.get("last_send_error") or "Không gửi được tới thiết bị nào")})

    @app.route("/wms/api/site/push/tokens/<int:tid>/delete", methods=["POST"])
    def push_token_delete(tid):
        r = admin_only()
        if r: return r
        c = H("get_db")(); cur = c.cursor()
        try:
            cur.execute("DELETE FROM mobile_push_tokens WHERE id=%s", (tid,)); c.commit()
        finally:
            cur.close(); c.close()
        return jsonify({"ok": True})
