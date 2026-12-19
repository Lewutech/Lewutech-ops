# -*- coding: utf-8 -*-
"""Cấu hình phân quyền (Cấu hình chung › 🛡 Phân quyền, chỉ Quản trị) — 12/2026.

1. Module theo vai trò: mặc định ROLE_MODULES trong app.py; Quản trị bật / tắt từng module cho từng vai trò
   (app_settings.perm_role_modules, JSON {role: [module…]}). Tùy chỉnh module riêng từng người dùng
   (Người dùng › Sửa › Tùy chỉnh module) vẫn được ưu tiên như trước.
2. Chức năng trong module Chăm sóc khách hàng (khóa module 'ticket'): ai được tạo ticket, phân công,
   xử lý, tạo WO sự cố, đóng, leo thang, happy call, đóng WO không liên hệ được
   (app_settings.perm_cskh, JSON {chức năng: [role…]}). Quản trị luôn có mọi quyền.
3. Chức năng Thuê bao: xem / tra cứu, tạo & khai báo mã, sửa dịch vụ, sửa cước, sửa thông số kỹ thuật,
   chặn / mở, thanh lý (app_settings.perm_sub) — ctx["sub_can"](chức năng).
Mỗi tiến trình đọc lại sau tối đa 30 giây.
"""
import json
import time

from flask import jsonify, request

MODULES = [("wms", "Kho vật tư & Kỹ thuật"), ("crm", "Kinh doanh (CRM)"), ("ticket", "Chăm sóc khách hàng"),
           ("procurement", "Mua hàng")]
MODULE_LABEL = dict(MODULES)

# (khóa, nhãn, mô tả, mặc định: None = mọi vai trò có module CSKH)
CSKH_FUNCS = [
    ("ticket_create", "Tạo ticket", "Tiếp nhận phản ánh, tạo ticket mới", None),
    ("ticket_assign", "Phân công", "Gán / đổi người xử lý ticket", None),
    ("ticket_process", "Xử lý ticket", "Ghi nhật ký, hẹn lịch, đánh dấu đã khắc phục", None),
    ("ticket_wo", "Tạo WO sự cố", "Tạo WO kỹ thuật xử lý tại chỗ từ ticket", None),
    ("ticket_close", "Đóng ticket", "Đóng ticket sau khi khách xác nhận", None),
    ("ticket_escalate", "Leo thang", "Nâng mức ưu tiên ticket", None),
    ("happy_call", "Happy call", "Gọi khách sau triển khai / xử lý sự cố", ("director", "coordinator", "noc", "team_leader")),
    ("happy_call_close", "Đóng WO không liên hệ được", "Sau ≥ 3 lần gọi không được", ("director", "coordinator", "team_leader")),
]
FUNC_KEYS = [f[0] for f in CSKH_FUNCS]

# Chức năng Thuê bao (Thuê bao & cước › Thuê bao, Tra cứu thuê bao) — 12/2026.
# Mặc định None = mọi vai trò có module Kinh doanh hoặc Chăm sóc KH + Kỹ thuật / RMA.
SUB_FUNCS = [
    ("sub_view", "Xem / tra cứu thuê bao", "Danh sách, chi tiết, Tra cứu thuê bao, xuất Excel. Kinh doanh chỉ thấy khách hàng mình phụ trách", None),
    ("sub_create", "Tạo thuê bao / khai báo mã", "Nút + Thuê bao, khai báo mã trên WO kinh doanh, đổi mã thuê bao", ("director", "sales_manager", "sales")),
    ("sub_edit", "Sửa thông tin dịch vụ", "Dịch vụ, gói cước, tốc độ, hợp đồng, địa điểm, địa chỉ, ngày đấu nối", ("director", "sales_manager", "sales")),
    ("sub_billing", "Sửa cước", "Cước tháng, VAT, kiểu tính cước, lấy cước từ hợp đồng", ("director", "sales_manager", "sales", "accountant")),
    ("sub_tech", "Sửa thông số kỹ thuật", "Công nghệ, POP, thiết bị kết cuối, port, VLAN, IP, PPPoE, tuyến underlay, liên hệ kỹ thuật", ("noc", "team_leader", "coordinator", "technician")),
    ("sub_block", "Chặn / mở / tạm ngưng", "Chặn 1 chiều, 2 chiều, mở chặn, tạm ngưng, khôi phục", ("director", "accountant", "sales_manager")),
    ("sub_terminate", "Thanh lý thuê bao", "Kết thúc dịch vụ", ("director", "sales_manager")),
]
SUB_KEYS = [f[0] for f in SUB_FUNCS]
SUB_VIEW_EXTRA = ("noc", "team_leader", "coordinator", "technician", "rma")


def init(app, ctx):
    H = lambda n: ctx[n]
    cache = {"t": 0, "rm": None, "cskh": None, "sub": None}
    roles = [r for r in ctx["ROLE_MODULES"]]

    def _load():
        if time.time() - cache["t"] > 30:
            try:
                s = ctx["site_get_settings"](["perm_role_modules", "perm_cskh", "perm_sub"])
            except Exception:
                s = {}
            try:
                rm = json.loads(s.get("perm_role_modules") or "null")
            except ValueError:
                rm = None
            try:
                ck = json.loads(s.get("perm_cskh") or "null")
            except ValueError:
                ck = None
            try:
                sb = json.loads(s.get("perm_sub") or "null")
            except ValueError:
                sb = None
            cache.update(rm=rm if isinstance(rm, dict) else None, cskh=ck if isinstance(ck, dict) else None,
                         sub=sb if isinstance(sb, dict) else None, t=time.time())
        return cache

    def role_modules():
        rm = _load()["rm"]
        base = {r: list(m) for r, m in ctx["ROLE_MODULES"].items()}
        if rm:
            for r, mods in rm.items():
                if r in base and isinstance(mods, list):
                    base[r] = [m for m in mods if m in MODULE_LABEL]
        return base

    def cskh_roles(func):
        ck = _load()["cskh"] or {}
        if func in ck and isinstance(ck[func], list):
            return set(ck[func])
        d = next((f[3] for f in CSKH_FUNCS if f[0] == func), None)
        if d is None:
            return {r for r, m in role_modules().items() if "ticket" in m}
        return set(d)

    def can(func, role=None):
        """Quyền chức năng CSKH của người đang đăng nhập (đã có module CSKH)."""
        role = role or H("get_role")()
        if role == "admin": return True
        if not H("has_module")("ticket"): return False
        return role in cskh_roles(func) and not H("is_readonly")()

    def sub_roles(func):
        sb = _load()["sub"] or {}
        if func in sb and isinstance(sb[func], list):
            return set(sb[func])
        d = next((f[3] for f in SUB_FUNCS if f[0] == func), None)
        if d is None:
            return {r for r, m in role_modules().items() if "crm" in m or "ticket" in m} | set(SUB_VIEW_EXTRA)
        return set(d)

    def sub_can(func, role=None):
        """Quyền chức năng Thuê bao của người đang đăng nhập. Quản trị luôn có; Chỉ xem chỉ được xem."""
        role = role or H("get_role")()
        if role == "admin": return True
        if func != "sub_view" and H("is_readonly")(): return False
        return role in sub_roles(func)

    ctx["sub_can"] = sub_can
    app.jinja_env.globals["sub_can"] = sub_can
    ctx["perm_role_modules"] = role_modules
    ctx["cskh_can"] = can
    ctx["cskh_perms"] = lambda: {k: can(k) for k in FUNC_KEYS}

    def view():
        rm = role_modules()
        return {"perm": {"roles": roles, "modules": MODULES, "role_modules": rm, "funcs": CSKH_FUNCS,
                         "cskh": {k: sorted(cskh_roles(k)) for k in FUNC_KEYS},
                         "sub_funcs": SUB_FUNCS, "sub": {k: sorted(sub_roles(k)) for k in SUB_KEYS}}}

    ctx["permissions_view"] = view

    @app.route("/wms/api/site/permissions", methods=["POST"])
    def api_site_permissions():
        if not (H("logged_in")() and H("is_admin")()):
            return jsonify({"ok": False, "error": "Chỉ quản trị hệ thống"}), 403
        d = request.json or {}
        rm = d.get("role_modules") or {}
        ck = d.get("cskh") or {}
        sb = d.get("sub") or {}
        if not isinstance(rm, dict) or not isinstance(ck, dict) or not isinstance(sb, dict):
            return jsonify({"ok": False, "error": "Dữ liệu không hợp lệ"}), 400
        clean_rm = {r: [m for m in (rm.get(r) or []) if m in MODULE_LABEL] for r in roles if r in rm}
        clean_rm["admin"] = [m for m, _ in MODULES]            # Quản trị luôn đủ module
        clean_ck = {k: sorted({r for r in (ck.get(k) or []) if r in roles}) for k in FUNC_KEYS if k in ck}
        clean_sb = {k: sorted({r for r in (sb.get(k) or []) if r in roles}) for k in SUB_KEYS if k in sb}
        put = {"perm_role_modules": json.dumps(clean_rm, ensure_ascii=False),
               "perm_cskh": json.dumps(clean_ck, ensure_ascii=False)}
        if sb: put["perm_sub"] = json.dumps(clean_sb, ensure_ascii=False)
        ctx["site_put_settings"](put)
        cache["t"] = 0
        H("log_action")("Đổi cấu hình phân quyền (module theo vai trò, chức năng CSKH, thuê bao)", "app_settings", None)
        return jsonify({"ok": True})

    @app.route("/wms/api/site/permissions/reset", methods=["POST"])
    def api_site_permissions_reset():
        if not (H("logged_in")() and H("is_admin")()):
            return jsonify({"ok": False, "error": "Chỉ quản trị hệ thống"}), 403
        ctx["site_put_settings"]({"perm_role_modules": "", "perm_cskh": "", "perm_sub": ""})
        cache["t"] = 0
        H("log_action")("Khôi phục phân quyền mặc định", "app_settings", None)
        return jsonify({"ok": True})
