# -*- coding: utf-8 -*-
"""Module Chăm sóc khách hàng + cấu hình phân quyền (lwt/system/permissions.py)."""
import pytest


@pytest.fixture
def reset(staff):
    yield
    staff("admin", 1).post("/wms/api/site/permissions/reset", json={})


def test_nav_has_cskh_section_and_settings_tab(staff):
    html = staff("noc", 3).get("/ticket/dashboard").get_data(as_text=True)
    assert "Chăm sóc khách hàng" in html and "Dashboard CSKH" in html and "/tech/happy-calls" in html
    adm = staff("admin", 1)
    page = adm.get("/wms/settings?tab=perm").get_data(as_text=True)
    assert "Module theo vai trò" in page and "Chức năng Chăm sóc khách hàng" in page and "Happy call" in page
    assert staff("noc", 3).post("/wms/api/site/permissions", json={}).status_code == 403


def test_role_modules_and_cskh_functions_configurable(q, A, staff, reset):
    adm = staff("admin", 1)
    rm = {r: list(m) for r, m in A.ROLE_MODULES.items()}
    rm["sales"] = rm["sales"] + ["ticket"]                       # cho Kinh doanh vào CSKH
    ck = {"ticket_create": ["sales", "noc"], "ticket_assign": ["coordinator"], "ticket_close": ["noc"],
          "happy_call": ["sales"], "happy_call_close": []}
    assert adm.post("/wms/api/site/permissions", json={"role_modules": rm, "cskh": ck}).json["ok"]
    sales, noc = staff("sales", 2), staff("noc", 3)
    assert "Chăm sóc khách hàng" in sales.get("/home").get_data(as_text=True)
    assert sales.get("/tech/happy-calls").status_code == 200
    # NOC mất quyền happy call, đóng WO không liên hệ được tắt với mọi người
    assert noc.get("/tech/happy-calls").status_code == 302
    r = noc.post("/ticket/api/tickets/1/assign", json={"user_id": 3})
    assert r.status_code == 403                                   # phân công: chỉ Điều phối
    assert staff("technician", 4).post("/ticket/api/tickets", json={"customer_id": 1, "title": "x"}).status_code == 403
    assert staff("coordinator", 3).post("/ticket/api/tickets/1/close", json={}).status_code == 403
    # bỏ module CSKH của NOC
    rm["noc"] = ["wms"]
    adm.post("/wms/api/site/permissions", json={"role_modules": rm, "cskh": ck})
    assert staff("noc", 3).get("/ticket/list").status_code in (302, 403)


def test_reset_restores_defaults(A, staff):
    adm = staff("admin", 1)
    adm.post("/wms/api/site/permissions", json={"role_modules": {"noc": ["wms"]}, "cskh": {"happy_call": []}})
    adm.post("/wms/api/site/permissions/reset", json={})
    assert staff("noc", 3).get("/tech/happy-calls").status_code == 200
    assert staff("noc", 3).get("/ticket/list").status_code == 200
