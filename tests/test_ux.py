# -*- coding: utf-8 -*-
"""Đợt chuẩn hoá giao diện (12/2026): tài nguyên dùng chung + thanh tab lọc WO."""


def test_ux_assets_served(client):
    r = client.get("/wms/assets/ux.js")
    assert r.status_code == 200 and b"actionBar" in r.data
    css = client.get("/wms/assets/theme.css").data.decode("utf-8")
    assert ".lw-tabs" in css and ".lw-dd-menu" in css and ".app-layout,.main{min-width:0}" in css


def test_nav_loads_ux_script(staff):
    adm = staff("admin", 1)
    html = adm.get("/wms/stock").data.decode("utf-8")
    assert "/wms/assets/ux.js" in html


def test_workorders_status_tabs(staff):
    adm = staff("admin", 1)
    html = adm.get("/wms/workorders").data.decode("utf-8")
    assert 'class="lw-tabs"' in html
    assert "/wms/workorders?status=pending" in html and "Đang thực hiện" in html
    html2 = adm.get("/wms/workorders?status=completed").data.decode("utf-8")
    assert 'href="/wms/workorders?status=completed" class="active"' in html2


def test_procurement_tabbar(staff):
    adm = staff("admin", 1)
    html = adm.get("/wms/procurement").data.decode("utf-8")
    assert 'id="tabPR"' in html and 'class="lw-tabs"' in html
