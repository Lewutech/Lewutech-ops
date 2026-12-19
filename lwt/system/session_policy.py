# -*- coding: utf-8 -*-
"""Thời gian tự đăng xuất khi không thao tác (Cấu hình chung › Phiên đăng nhập, chỉ Quản trị).

  * Web nội bộ: hết phiên sau N phút không thao tác (mặc định theo biến môi trường WMS_IDLE_TIMEOUT, không có thì 5 phút).
  * App nhân viên: hết phiên sau N phút không thao tác; 0 = không tự đăng xuất (chỉ hết hạn token);
    để trống = theo web (hoặc WMS_MOBILE_IDLE_TIMEOUT nếu có).
Lưu trong app_settings (sec_idle_web_min, sec_idle_mobile_min); mỗi tiến trình đọc lại sau tối đa 30 giây.

Dùng: ctx["session_idle_web"]() / ctx["session_idle_mobile"]() → số giây.
Khởi tạo sau site_config:  from lwt.system import session_policy; session_policy.init(app, globals())
"""
import os
import time

from flask import jsonify, request

KEYS = ("sec_idle_web_min", "sec_idle_mobile_min")
WEB_MIN, WEB_MAX = 1, 1440          # 1 phút – 24 giờ
MOBILE_MAX = 10080                  # 7 ngày


def _env_int(name):
    try:
        v = os.environ.get(name)
        return int(v) if v not in (None, "") else None
    except ValueError:
        return None


def env_web_seconds():
    return _env_int("WMS_IDLE_TIMEOUT") or 300


def env_mobile_seconds():
    v = _env_int("WMS_MOBILE_IDLE_TIMEOUT")
    return v if v is not None else None


def parse_minutes(v, lo, hi):
    """'' / None → None (theo mặc định); số ngoài khoảng → lỗi."""
    if v in (None, ""):
        return None
    try:
        n = int(float(str(v).replace(",", ".")))
    except ValueError:
        raise ValueError("Nhập số phút")
    if not lo <= n <= hi:
        raise ValueError(f"Giá trị từ {lo} đến {hi} phút")
    return n


def init(app, ctx):
    H = lambda n: ctx[n]
    cache = {"t": 0, "v": {}}

    def values():
        if time.time() - cache["t"] > 30:
            try:
                cache["v"] = ctx["site_get_settings"](list(KEYS))
            except Exception:
                cache["v"] = {}
            cache["t"] = time.time()
        return cache["v"]

    def web_seconds():
        v = values().get("sec_idle_web_min")
        try:
            return max(WEB_MIN, min(WEB_MAX, int(v))) * 60 if v not in (None, "") else env_web_seconds()
        except ValueError:
            return env_web_seconds()

    def mobile_seconds():
        v = values().get("sec_idle_mobile_min")
        if v not in (None, ""):
            try:
                return max(0, min(MOBILE_MAX, int(v))) * 60
            except ValueError:
                pass
        e = env_mobile_seconds()
        return e if e is not None else web_seconds()

    ctx["session_idle_web"], ctx["session_idle_mobile"] = web_seconds, mobile_seconds

    def view():
        v = values()
        return {"sess": {"web": v.get("sec_idle_web_min") or "", "mobile": v.get("sec_idle_mobile_min") or "",
                         "web_eff": web_seconds() // 60, "mobile_eff": mobile_seconds() // 60,
                         "env_web": env_web_seconds() // 60, "env_mobile": (env_mobile_seconds() // 60) if env_mobile_seconds() is not None else None}}
    ctx["session_policy_view"] = view

    @app.route("/wms/api/site/session", methods=["POST"])
    def api_site_session():
        if not (H("logged_in")() and H("is_admin")()):
            return jsonify({"ok": False, "error": "Chỉ quản trị hệ thống"}), 403
        d = request.json or {}
        try:
            web = parse_minutes(d.get("web"), WEB_MIN, WEB_MAX)
            mob = parse_minutes(d.get("mobile"), 0, MOBILE_MAX)
        except ValueError as e:
            return jsonify({"ok": False, "error": str(e)}), 400
        ctx["site_put_settings"]({"sec_idle_web_min": "" if web is None else str(web),
                                  "sec_idle_mobile_min": "" if mob is None else str(mob)})
        cache["t"] = 0
        H("log_action")(f"Đổi thời gian tự đăng xuất: web {web or 'mặc định'} phút, app {mob if mob is not None else 'theo web'} phút",
                        "app_settings", None)
        return jsonify({"ok": True, "web_min": web_seconds() // 60, "mobile_min": mobile_seconds() // 60})
