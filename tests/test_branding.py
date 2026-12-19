# -*- coding: utf-8 -*-
"""Giao diện & trang đăng nhập (lwt/system/branding.py)."""
import io

import pytest
from PIL import Image

from lwt.system import branding


def _png(size=(120, 40), bg=(255, 255, 255), fg=(245, 197, 24)):
    im = Image.new("RGB", size, bg)
    for x in range(30, 90):
        for y in range(10, 30):
            im.putpixel((x, y), fg)
    im.putpixel((60, 20), (255, 255, 255))   # chấm trắng bên trong chữ phải giữ nguyên
    b = io.BytesIO(); im.save(b, "PNG"); return b.getvalue()


def test_palette_contrast():
    p = branding.palette("#F5C518", "brand", "")
    assert p["btn_text"] == "#101828"            # màu sáng → chữ nút tối
    assert branding.palette("#0F172A", "dark", "")["panel_text"] == "#FFFFFF"
    assert branding.palette("#FFFFFF", "custom", "#FFFFFF")["panel_text"] == "#101828"
    assert branding.palette("sai", "brand", "")["color"] == branding.COLOR_DEFAULT


def test_clear_white_background(tmp_path):
    src = tmp_path / "logo.png"; src.write_bytes(_png())
    dst = tmp_path / "out.png"
    assert branding.clear_white_background(str(src), str(dst))
    im = Image.open(dst).convert("RGBA")
    assert im.size == (60, 20)                                     # cắt sát phần logo
    assert im.getpixel((30, 10))[3] == 255                         # chi tiết trắng bên trong giữ nguyên
    assert im.getpixel((5, 5))[:3] == (245, 197, 24)


def test_login_defaults_and_custom(A, client, staff, q):
    h = client.get("/wms/login").get_data(as_text=True)
    assert "Nền tảng vận hành LewuTech Ops" in h and "Kho vật tư" in h
    s = staff("admin", 1)
    r = s.post("/wms/api/site/ui", json={
        "ui_color": "#0f172a", "ui_panel": "dark", "login_title": "Cổng vận hành <b>X</b>", "login_show_features": True,
        "login_features": [{"icon": "shield", "title": "An toàn", "desc": "Mã hóa"}, {"icon": "nope", "title": ""}],
        "login_footer": "© {year} {company}"})
    assert r.json["ok"]
    h = client.get("/wms/login").get_data(as_text=True)
    assert "Cổng vận hành &lt;b&gt;X&lt;/b&gt;" in h            # nội dung được escape
    assert "An toàn" in h and "Kho vật tư" not in h
    assert "--accent:#0F172A" in h and "#0C111D" in h
    assert s.post("/wms/api/site/ui", json={"ui_color": "blue"}).status_code == 400
    # người dùng chưa chọn màu riêng → web nội bộ dùng màu chủ đạo
    assert "--accent:#0F172A" in s.get("/home").get_data(as_text=True)
    assert s.delete("/wms/api/site/ui").json["ok"]
    assert "Nền tảng vận hành LewuTech Ops" in client.get("/wms/login").get_data(as_text=True)


def test_admin_only(staff, client):
    for cl in (client, staff("sales", 2)):
        assert cl.post("/wms/api/site/ui", json={"ui_color": "#000000"}).status_code == 403
        assert cl.post("/wms/api/site/ui/preview", json={}).status_code == 403
    assert staff("admin", 1).get("/wms/settings?tab=ui").status_code == 200


def test_preview_does_not_save(staff, client):
    s = staff("admin", 1)
    h = s.post("/wms/api/site/ui/preview", json={"login_title": "Bản nháp"}).get_data(as_text=True)
    assert "Bản nháp" in h
    assert "Bản nháp" not in client.get("/wms/login").get_data(as_text=True)


def test_logo_on_color(staff, client):
    s = staff("admin", 1)
    assert s.post("/wms/api/site/logo", content_type="multipart/form-data",
                  data={"file": (io.BytesIO(_png()), "logo.png")}).json["ok"]
    r = client.get("/brand/logo-on-color")
    assert r.status_code == 200 and r.mimetype == "image/png"
    assert Image.open(io.BytesIO(r.data)).convert("RGBA").getpixel((0, 0))[3] == 255   # đã cắt nền
    assert "/brand/logo-on-color" in client.get("/wms/login").get_data(as_text=True)
    s.post("/wms/api/site/ui", json={"ui_logo_mode": "plate"})
    assert 'class="plate"' in client.get("/wms/login").get_data(as_text=True)
    assert s.post("/wms/api/site/logo-light", content_type="multipart/form-data",
                  data={"file": (io.BytesIO(b"GIF89a"), "x.png")}).status_code == 400
    s.delete("/wms/api/site/ui"); s.delete("/wms/api/site/logo")


def test_clear_all_white(tmp_path):
    src = tmp_path / "logo.png"; src.write_bytes(_png())
    dst = tmp_path / "out.png"
    assert branding.clear_white_background(str(src), str(dst), all_white=True)
    assert Image.open(dst).convert("RGBA").getpixel((30, 10))[3] == 0   # chấm trắng bên trong cũng bị xóa


@pytest.mark.parametrize("pos,where", [("top-left", "brand-top"), ("top-center", "brand-top center"),
                                       ("middle", "brand-mid"), ("middle-center", "brand-mid center"), ("form", "form")])
def test_logo_position_and_size(staff, pos, where):
    s = staff("admin", 1)
    h = s.post("/wms/api/site/ui/preview", json={"login_logo_pos": pos, "login_logo_size": 300, "login_logo_name": "1"}).get_data(as_text=True)
    assert "--logo-h:160px" in h                    # giới hạn 24–160
    assert f'class="logo-{pos}"' in h
    start, end = {"brand-top": ('class="brand-top', 'class="brand-mid'), "brand-top center": ('class="brand-top center', 'class="brand-mid'),
                  "brand-mid": ('class="brand-mid', "<h1>"), "brand-mid center": ('class="brand-mid center', "<h1>"),
                  "form": ("<form", "<h2>")}[where]
    seg = h[h.index(start):h.index(end, h.index(start))]
    assert '<div class="lg ">' in seg                 # logo hiển thị (không phải bản chỉ-điện-thoại)


def test_logo_settings_saved(staff, client):
    s = staff("admin", 1)
    assert s.post("/wms/api/site/ui", json={"login_logo_pos": "x", "login_logo_size": "abc"}).json["ok"]
    h = client.get("/wms/login").get_data(as_text=True)
    assert 'class="logo-top-left"' in h and "--logo-h:48px" in h
    s.post("/wms/api/site/ui", json={"login_logo_pos": "form", "login_logo_size": 80})
    h = client.get("/wms/login").get_data(as_text=True)
    assert 'class="logo-form"' in h and "--logo-h:80px" in h
    s.delete("/wms/api/site/ui")
