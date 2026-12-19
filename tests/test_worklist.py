# -*- coding: utf-8 -*-
"""Việc chờ xử lý: badge menu + Trang chủ (lwt/system/worklist.py)."""


def test_worklist_requires_login(client):
    assert client.get("/wms/api/worklist").status_code == 401


def test_worklist_counts_by_role(q, staff):
    st = q("SELECT id FROM service_types LIMIT 1")[0]["id"]
    q("INSERT INTO work_orders (wo_code, service_type_id, customer_name, technician_user_id, status) VALUES "
      "('WL-0001', %s, 'KH WL', NULL, 'pending'), ('WL-0002', %s, 'KH WL', 4, 'in_progress')", (st, st))
    adm = staff("admin", 1).get("/wms/api/worklist?fresh=1").json
    keys = {i["key"]: i for i in adm["items"]}
    assert adm["ok"] and keys["wo_unassigned"]["count"] >= 1
    assert adm["nav"].get("/wms/workorders", 0) >= 1
    assert "wo_mine" not in keys                       # quản trị không được giao WO
    ktv = staff("technician", 4).get("/wms/api/worklist?fresh=1").json
    kk = {i["key"]: i for i in ktv["items"]}
    assert kk["wo_mine"]["count"] >= 1 and kk["wo_mine"]["href"] == "/wms/workorders?mine=1"
    assert "wo_unassigned" not in kk and "quote_approve" not in kk   # KTV không gán WO, không duyệt báo giá
    sales = staff("sales", 2).get("/wms/api/worklist?fresh=1").json
    sk = {i["key"] for i in sales["items"]}
    assert "wo_mine" not in sk and "stock_req" not in sk


def test_nav_has_badge_script_and_tooltips(staff):
    html = staff("admin", 1).get("/crm/customers").data.decode("utf-8")
    assert "Thuê bao &amp; cước" in html or "Thuê bao & cước" in html
    assert 'title="Thuê bao — Kênh / đường truyền · chặn mở"' in html


def test_home_my_work_and_quick_create(staff):
    html = staff("admin", 1).get("/home").data.decode("utf-8")
    assert "Việc của tôi" in html and "WO chưa gán KTV" in html
    assert "/wms/movements?do=showInbound" in html and "/crm/quotations?open=mAddQuoteNew" in html
    assert "Chăm sóc khách hàng" in html and "Thuê bao &amp; cước" in html
    ktv = staff("technician", 4).get("/home").data.decode("utf-8")
    assert "WO của tôi đang mở" in ktv
    assert "do=showInbound" not in ktv and "open=mAddQuoteNew" not in ktv   # KTV không có nút tạo phiếu kho / báo giá
    assert "Tạo nhanh" not in staff("viewer", 1).get("/home").data.decode("utf-8")
