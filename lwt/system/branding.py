# -*- coding: utf-8 -*-
"""Giao diện & thương hiệu (Cấu hình chung › Giao diện, chỉ Quản trị).

  * Màu chủ đạo: nút, liên kết, ô logo trên web nội bộ (khi người dùng chưa tự chọn màu riêng), trang đăng nhập, portal.
  * Nền khung thương hiệu trang đăng nhập: theo màu chủ đạo / tối / màu tùy chọn.
  * Logo trên nền màu: logo riêng cho nền màu (bản trắng / trong suốt) nếu có tải lên; không có thì tự xóa nền trắng
    của logo chính (Pillow, chỉ xóa vùng trắng nối với mép ảnh nên chữ / chi tiết trắng bên trong logo giữ nguyên).
    Chế độ "Ô trắng" giữ cách cũ (logo đặt trên ô trắng bo góc).
  * Nội dung trang đăng nhập: tiêu đề, mô tả, tối đa 4 điểm nổi bật (biểu tượng + tiêu đề + mô tả), tiêu đề / dòng phụ
    của khung đăng nhập, ghi chú, chân trang. Chuỗi rỗng = dùng mặc định.

Lưu trong app_settings (khóa ui_* / login_*). Ảnh: uploads/branding/logo_light.* (logo nền màu do quản trị tải lên),
uploads/branding/_logo_on_color[_all].png (bản tự xóa nền, tạo lại khi logo chính đổi).

Khởi tạo sau site_config:  from lwt.system import branding; branding.init(app, globals())
"""
import datetime as _dt
import json
import os
import re

from flask import jsonify, request, send_file

COLOR_DEFAULT = "#1D5FD1"
DEFAULTS = {
    "ui_color": COLOR_DEFAULT,
    "ui_panel": "brand",            # brand | dark | custom
    "ui_panel_color": "#0C111D",
    "ui_logo_mode": "auto",         # auto | plate | original
    "ui_logo_clear_all": "0",       # 1 = xóa cả vùng trắng bị bao bên trong logo (khe giữa các chữ)
    "login_logo_size": "48",        # chiều cao logo trên trang đăng nhập (px, 24–160)
    "login_logo_pos": "top-left",   # top-left | top-center | middle | middle-center | form
    "login_logo_name": "0",         # 1 = hiện tên công ty cạnh logo
    "login_title": "Nền tảng vận hành LewuTech Ops",
    "login_subtitle": "Quản lý kho vật tư, kinh doanh và kỹ thuật – hỗ trợ khách hàng trên một hệ thống thống nhất.",
    "login_features": json.dumps([
        {"icon": "box", "title": "Kho vật tư", "desc": "Tồn kho, serial, nhập – xuất – điều chuyển, kiểm kê"},
        {"icon": "chart", "title": "Kinh doanh", "desc": "Khách hàng, báo giá, hợp đồng, doanh thu"},
        {"icon": "wrench", "title": "Kỹ thuật & hỗ trợ", "desc": "Work Order, ticket SLA, bảo hành / RMA"},
    ], ensure_ascii=False),
    "login_show_features": "1",
    "login_form_title": "Đăng nhập",
    "login_form_sub": "Sử dụng tài khoản được cấp bởi quản trị hệ thống.",
    "login_note": "Quên mật khẩu hoặc cần cấp quyền truy cập, vui lòng liên hệ Quản trị hệ thống.",
    "login_footer": "© {year} {company}",
}
KEYS = list(DEFAULTS)
PANELS = ("brand", "dark", "custom")
LOGO_MODES = ("auto", "plate", "original")
LOGO_POS = {"top-left": "Góc trên trái", "top-center": "Giữa phía trên", "middle": "Trên tiêu đề (căn trái)",
            "middle-center": "Giữa khung (căn giữa cả nội dung)", "form": "Trên khung đăng nhập (nền trắng)"}
# Biểu tượng cho điểm nổi bật (Lucide, giấy phép ISC) — tên: (nhãn, các path SVG 24×24)
ICONS = {
    "box": ("Kho / hàng hóa", ['M11 21.73a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73z', 'M12 22V12', 'm3.3 7 7.703 4.734a2 2 0 0 0 1.994 0L20.7 7', 'm7.5 4.27 9 5.15']),
    "chart": ("Biểu đồ / kinh doanh", ['M3 3v16a2 2 0 0 0 2 2h16', 'm19 9-5 5-4-4-3 3']),
    "wrench": ("Kỹ thuật", ['M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z']),
    "shield": ("Bảo mật / bảo hành", ['M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z', 'm9 12 2 2 4-4']),
    "users": ("Khách hàng / nhân sự", ['M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2', 'M16 3.128a4 4 0 0 1 0 7.744', 'M22 21v-2a4 4 0 0 0-3-3.87', 'M9 3a4 4 0 1 1 0 8 4 4 0 0 1 0-8z']),
    "headset": ("Hỗ trợ khách hàng", ['M3 11h3a2 2 0 0 1 2 2v3a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-5Zm0 0a9 9 0 1 1 18 0m0 0v5a2 2 0 0 1-2 2h-1a2 2 0 0 1-2-2v-3a2 2 0 0 1 2-2h3Z', 'M21 16v2a4 4 0 0 1-4 4h-5']),
    "network": ("Mạng / hạ tầng", ['M16 16h6v6h-6z', 'M2 16h6v6H2z', 'M9 2h6v6H9z', 'M5 16v-3a1 1 0 0 1 1-1h12a1 1 0 0 1 1 1v3', 'M12 12V8']),
    "cloud": ("Đám mây / dịch vụ", ['M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z']),
    "truck": ("Vận chuyển / giao hàng", ['M14 18V6a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2v11a1 1 0 0 0 1 1h2', 'M15 18H9', 'M19 18h2a1 1 0 0 0 1-1v-3.65a1 1 0 0 0-.22-.624l-3.48-4.35A1 1 0 0 0 17.52 8H14', 'M17 16a2 2 0 1 1 0 4 2 2 0 0 1 0-4z', 'M7 16a2 2 0 1 1 0 4 2 2 0 0 1 0-4z']),
    "file": ("Hợp đồng / tài liệu", ['M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z', 'M14 2v4a2 2 0 0 0 2 2h4', 'M10 9H8', 'M16 13H8', 'M16 17H8']),
}
HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
LIGHT_EXT = {".png": "image/png", ".webp": "image/webp", ".svg": "image/svg+xml"}


def _size(v):
    try:
        return max(24, min(160, int(float(v))))
    except (TypeError, ValueError):
        return 48


# ── Màu ─────────────────────────────────────────────────────────────────
def _rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def _hex(rgb):
    return "#%02X%02X%02X" % tuple(max(0, min(255, round(v))) for v in rgb)


def mix(h, other, t):
    """Trộn màu h với other theo tỷ lệ t (0 = h, 1 = other)."""
    a, b = _rgb(h), _rgb(other)
    return _hex([x + (y - x) * t for x, y in zip(a, b)])


def luminance(h):
    def ch(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(v) for v in _rgb(h))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def palette(color, panel, panel_color):
    """Màu dẫn xuất cho trang đăng nhập / web nội bộ."""
    color = color if HEX_RE.match(color or "") else COLOR_DEFAULT
    if panel == "dark":
        bg1 = bg2 = "#0C111D"
    elif panel == "custom" and HEX_RE.match(panel_color or ""):
        bg1, bg2 = panel_color, mix(panel_color, "#000000", 0.25)
    else:
        bg1, bg2 = mix(color, "#000000", 0.08), mix(color, "#000000", 0.55)
    on_light = luminance(mix(bg1, bg2, 0.5)) > 0.45      # nền sáng → chữ tối
    return {
        "color": color, "color_d": mix(color, "#000000", 0.22), "color_l": mix(color, "#FFFFFF", 0.9),
        "color_ring": "rgba(%d,%d,%d,.16)" % _rgb(color),
        "panel_bg": bg1 if bg1 == bg2 else f"linear-gradient(150deg,{bg1} 0%,{bg2} 100%)",
        "panel_text": "#101828" if on_light else "#FFFFFF",
        "panel_muted": "#475467" if on_light else "rgba(255,255,255,.72)",
        "panel_line": "rgba(16,24,40,.10)" if on_light else "rgba(255,255,255,.14)",
        "btn_text": "#101828" if luminance(color) > 0.55 else "#FFFFFF",
    }


# ── Logo trên nền màu: xóa nền trắng nối với mép ảnh ───────────────────
def clear_white_background(src, dst, thresh=232, all_white=False):
    """Ghi bản PNG trong suốt của logo vào dst. Trả True nếu tạo được (cần Pillow, ảnh raster).
    Mặc định chỉ xóa vùng trắng nối với mép ảnh; all_white=True xóa mọi vùng trắng (kể cả khe kín giữa các chữ)."""
    try:
        from PIL import Image, ImageDraw, ImageFilter
    except ImportError:
        return False
    im = Image.open(src).convert("RGBA")
    if max(im.size) > 1200:
        im.thumbnail((1200, 1200))
    w, h = im.size
    px = list(im.getdata())
    mask = Image.new("L", im.size, 0)
    mask.putdata([255 if (a < 16 or (r >= thresh and g >= thresh and b >= thresh)) else 0 for r, g, b, a in px])
    step = max(1, min(w, h) // 60)
    seeds = [(x, 0) for x in range(0, w, step)] + [(x, h - 1) for x in range(0, w, step)] + \
            [(0, y) for y in range(0, h, step)] + [(w - 1, y) for y in range(0, h, step)]
    for s in seeds:
        if mask.getpixel(s) == 255:
            ImageDraw.floodfill(mask, s, 128)
    if all_white:
        mask = mask.point(lambda v: 128 if v else 0)
    bg = [v == 128 for v in mask.getdata()]
    if not any(bg):
        return False   # logo không có nền trắng → giữ nguyên
    # Dải viền 2 px quanh nền: "màu sang độ trong" để mép chữ không còn viền trắng
    edge = Image.new("L", im.size, 0); edge.putdata([255 if b else 0 for b in bg])
    edge = list(edge.filter(ImageFilter.MaxFilter(5)).getdata())
    out = []
    for i, (r, g, b, a) in enumerate(px):
        if bg[i]:
            out.append((r, g, b, 0))
        elif edge[i] and min(r, g, b) >= 120:   # điểm ảnh lẫn trắng ở mép (khử răng cưa) — màu đậm giữ nguyên
            m = min(r, g, b)
            al = (255 - m) / 255
            if al < 0.999 and a > 0:
                inv = 1 / max(al, 1e-3)
                out.append((round((r - 255 * (1 - al)) * inv), round((g - 255 * (1 - al)) * inv), round((b - 255 * (1 - al)) * inv),
                            round(a * al)))
            else:
                out.append((r, g, b, a))
        else:
            out.append((r, g, b, a))
    im.putdata([tuple(max(0, min(255, v)) for v in p) for p in out])
    box = im.getchannel("A").getbbox()
    if box: im = im.crop(box)
    tmp = dst + ".tmp.png"
    im.save(tmp, "PNG", optimize=True)
    os.replace(tmp, dst)
    return True


def init(app, ctx):
    H = lambda n: ctx[n]
    BRAND_DIR = ctx["site_brand_dir"]

    def settings(draft=None):
        s = dict(DEFAULTS)
        try:
            s.update({k: v for k, v in ctx["site_get_settings"](KEYS).items() if v not in (None, "")})
        except Exception:
            pass
        if draft:
            s.update({k: v for k, v in draft.items() if k in DEFAULTS and v not in (None, "")})
        return s

    def light_file():
        for ext in LIGHT_EXT:
            p = os.path.join(BRAND_DIR, "logo_light" + ext)
            if os.path.isfile(p): return p
        return None

    def on_color_file():
        """(đường dẫn, mimetype) của logo để đặt trên nền màu chủ đạo, hoặc None."""
        lf = light_file()
        if lf: return lf, LIGHT_EXT[os.path.splitext(lf)[1]]
        main = ctx["site_logo_file"]()
        if not main: return None
        if main.endswith(".svg"): return main, "image/svg+xml"
        all_white = settings().get("ui_logo_clear_all") == "1"
        CLEAR = os.path.join(BRAND_DIR, "_logo_on_color%s.png" % ("_all" if all_white else ""))
        try:
            if not os.path.isfile(CLEAR) or os.path.getmtime(CLEAR) < os.path.getmtime(main):
                if not clear_white_background(main, CLEAR, all_white=all_white):
                    return main, None
            return CLEAR, "image/png"
        except Exception as e:   # ảnh lỗi → dùng nguyên logo
            app.logger.warning("branding: khong xoa duoc nen logo: %s", e)
            return main, None

    def extend(b):
        """Bổ sung vào ctx["site_brand"]() — dùng ở menu, trang đăng nhập, portal, app."""
        s = settings()
        p = palette(s["ui_color"], s["ui_panel"], s["ui_panel_color"])
        mode = s["ui_logo_mode"] if s["ui_logo_mode"] in LOGO_MODES else "auto"
        out = {"color": p["color"], "color_d": p["color_d"], "color_l": p["color_l"],
               "color_custom": p["color"] if p["color"].upper() != COLOR_DEFAULT else "", "logo_mode": mode,
               "logo_on_color_url": None}
        if b.get("logo_url"):
            if mode == "auto":
                f = on_color_file()
                v = "%d%s" % (int(os.path.getmtime(f[0])) if f else 0, "a" if s.get("ui_logo_clear_all") == "1" else "")
                out["logo_on_color_url"] = f"/brand/logo-on-color?v={v}"
            else:
                out["logo_on_color_url"] = b["logo_url"]
        return out
    ctx["ui_brand_extend"] = extend

    def _reset_brand():
        try: ctx["site_put_settings"]({})   # put_settings rỗng chỉ xóa cache brand
        except Exception: pass

    @app.route("/brand/logo-on-color")
    def brand_logo_on_color():
        f = on_color_file()
        if not f: return ("", 404)
        resp = send_file(f[0], mimetype=f[1] or None, max_age=86400)
        resp.headers["X-Content-Type-Options"] = "nosniff"
        if f[0].endswith(".svg"): resp.headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'"
        return resp

    # ── Trang đăng nhập ─────────────────────────────────────────────────
    def features_of(s):
        try:
            arr = json.loads(s.get("login_features") or "[]")
        except ValueError:
            arr = []
        out = []
        for f in arr[:4]:
            if not isinstance(f, dict) or not (f.get("title") or "").strip(): continue
            ic = f.get("icon") if f.get("icon") in ICONS else "box"
            out.append({"icon": ic, "paths": ICONS[ic][1], "title": str(f["title"])[:80], "desc": str(f.get("desc") or "")[:160]})
        return out

    def login_context(error="", draft=None):
        s = settings(draft)
        b = dict(ctx["site_brand"]())
        if draft:   # xem trước: màu / logo theo bản nháp
            b.update(palette(s["ui_color"], s["ui_panel"], s["ui_panel_color"]))
            mode = s["ui_logo_mode"] if s["ui_logo_mode"] in LOGO_MODES else "auto"
            b["logo_mode"] = mode
            if b.get("logo_url"):
                b["logo_on_color_url"] = b["logo_url"] if mode != "auto" else (b.get("logo_on_color_url") or "/brand/logo-on-color")
        pal = palette(s["ui_color"], s["ui_panel"], s["ui_panel_color"])
        company = b.get("company_short") or "LewuTech"
        site = (b.get("company_website") or "").strip()
        footer = (s["login_footer"] or "").replace("{year}", str(_dt.date.today().year)).replace("{company}", company)\
            .replace("{company_name}", b.get("company_name") or company).replace("{website}", re.sub(r"^https?://", "", site).rstrip("/"))
        return {"ui": dict(pal, title=s["login_title"], subtitle=s["login_subtitle"], features=features_of(s) if s["login_show_features"] == "1" else [],
                           form_title=s["login_form_title"], form_sub=s["login_form_sub"], note=s["login_note"], footer=footer,
                           website=site, logo_mode=b.get("logo_mode", "auto"),
                           logo_size=_size(s["login_logo_size"]), logo_pos=s["login_logo_pos"] if s["login_logo_pos"] in LOGO_POS else "top-left",
                           logo_name=s["login_logo_name"] == "1"),
                "brand": b, "error": error or ""}

    def render_login(error="", draft=None):
        return H("render")("login.html", **login_context(error, draft))
    ctx["render_login"] = render_login

    # ── Cấu hình (Quản trị) ─────────────────────────────────────────────
    def _admin():
        return H("logged_in")() and H("is_admin")()

    def _deny():
        return jsonify({"ok": False, "error": "Chỉ quản trị hệ thống"}), 403

    def clean(d):
        """Kiểm tra dữ liệu gửi lên → (dict hợp lệ, lỗi)."""
        out = {}
        for k in ("ui_color", "ui_panel_color"):
            if k in d:
                v = str(d[k] or "").strip()
                if v and not HEX_RE.match(v): return None, "Mã màu phải dạng #RRGGBB"
                out[k] = v.upper()
        if "ui_panel" in d: out["ui_panel"] = d["ui_panel"] if d["ui_panel"] in PANELS else "brand"
        if "ui_logo_mode" in d: out["ui_logo_mode"] = d["ui_logo_mode"] if d["ui_logo_mode"] in LOGO_MODES else "auto"
        if "ui_logo_clear_all" in d: out["ui_logo_clear_all"] = "1" if d["ui_logo_clear_all"] in (True, 1, "1", "true", "on") else "0"
        if "login_logo_size" in d: out["login_logo_size"] = str(_size(d["login_logo_size"]))
        if "login_logo_pos" in d: out["login_logo_pos"] = d["login_logo_pos"] if d["login_logo_pos"] in LOGO_POS else "top-left"
        if "login_logo_name" in d: out["login_logo_name"] = "1" if d["login_logo_name"] in (True, 1, "1", "true", "on") else "0"
        if "login_show_features" in d: out["login_show_features"] = "1" if d["login_show_features"] in (True, 1, "1", "true", "on") else "0"
        lim = {"login_title": 120, "login_subtitle": 300, "login_form_title": 60, "login_form_sub": 160, "login_note": 300, "login_footer": 200}
        for k, n in lim.items():
            if k in d: out[k] = str(d[k] or "").strip()[:n]
        if "login_features" in d:
            arr = d["login_features"] if isinstance(d["login_features"], list) else []
            feats = [{"icon": f.get("icon") if f.get("icon") in ICONS else "box", "title": str(f.get("title") or "").strip()[:80],
                      "desc": str(f.get("desc") or "").strip()[:160]} for f in arr[:4] if isinstance(f, dict) and str(f.get("title") or "").strip()]
            out["login_features"] = json.dumps(feats, ensure_ascii=False)
        return out, None

    @app.route("/wms/api/site/ui", methods=["POST", "DELETE"])
    def api_site_ui():
        if not _admin(): return _deny()
        if request.method == "DELETE":   # khôi phục mặc định
            ctx["site_put_settings"]({k: "" for k in KEYS})
            H("log_action")("Khôi phục giao diện mặc định", "app_settings", None)
            return jsonify({"ok": True})
        d, e = clean(request.json or {})
        if e: return jsonify({"ok": False, "error": e}), 400
        ctx["site_put_settings"](d)
        H("log_action")("Cập nhật giao diện & trang đăng nhập", "app_settings", None)
        return jsonify({"ok": True})

    @app.route("/wms/api/site/ui/preview", methods=["POST"])
    def api_site_ui_preview():
        if not _admin(): return _deny()
        d, e = clean(request.json or {})
        if e: return jsonify({"ok": False, "error": e}), 400
        return render_login("", draft=d or {"ui_color": settings()["ui_color"]})

    @app.route("/wms/api/site/logo-light", methods=["POST", "DELETE"])
    def api_site_logo_light():
        if not _admin(): return _deny()
        os.makedirs(BRAND_DIR, exist_ok=True)
        old = light_file()
        if request.method == "DELETE":
            if old: os.remove(old)
            _reset_brand()
            return jsonify({"ok": True})
        f = request.files.get("file")
        ext = os.path.splitext((f.filename if f else "") or "")[1].lower()
        if not f or ext not in LIGHT_EXT:
            return jsonify({"ok": False, "error": "Chọn ảnh PNG / WEBP nền trong suốt, hoặc SVG"}), 400
        data = f.read(2 * 1024 * 1024 + 1)
        if len(data) > 2 * 1024 * 1024: return jsonify({"ok": False, "error": "Logo tối đa 2 MB"}), 400
        if ext == ".svg" and re.search(rb"<script|on\w+\s*=|javascript:", data, re.I):
            return jsonify({"ok": False, "error": "Tệp SVG chứa mã lệnh, không chấp nhận"}), 400
        sig = {".png": b"\x89PNG", ".webp": b"RIFF"}.get(ext)
        if sig and not data.startswith(sig): return jsonify({"ok": False, "error": "Nội dung tệp không đúng định dạng ảnh"}), 400
        if old: os.remove(old)
        with open(os.path.join(BRAND_DIR, "logo_light" + ext), "wb") as out:
            out.write(data)
        _reset_brand()
        H("log_action")("Cập nhật logo cho nền màu", "app_settings", None)
        return jsonify({"ok": True})

    def view():
        s = settings()
        try: feats = json.loads(s["login_features"])
        except ValueError: feats = []
        feats = (feats + [{"icon": "box", "title": "", "desc": ""}] * 4)[:4]
        return {"ui": s, "ui_features": feats, "ui_logo_pos": LOGO_POS, "ui_icons": {k: v[0] for k, v in ICONS.items()},
                "ui_light_logo": bool(light_file()), "ui_defaults": DEFAULTS, "brand_info": ctx["site_brand"]()}
    ctx["branding_view"] = view
