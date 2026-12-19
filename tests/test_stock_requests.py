# -*- coding: utf-8 -*-
"""Yêu cầu xuất kho theo WO kỹ thuật (lwt/wms/stock_requests.py) + bỏ bước duyệt WO kinh doanh."""
import uuid

import pytest

KTV, KHO = 4, 3


@pytest.fixture
def setup(q, A):
    A.stock_requests_ensure(); A.wo_flow_ensure()
    q("UPDATE warehouses SET parent_id=1 WHERE id=2")
    q("UPDATE users SET warehouse_id=2 WHERE id=%s", (KTV,))
    q("UPDATE users SET warehouse_id=1 WHERE id=%s", (KHO,))
    tag = uuid.uuid4().hex[:6]
    for code, name, g, uom in ((f"ONT-SR{tag}", "ONT yêu cầu", "A", "cái"), (f"DAU-SR{tag}", "Đầu nối yêu cầu", "B", "cái")):
        q("INSERT INTO products (code, name, group_type, uom, active) VALUES (%s,%s,%s,%s,1)", (code, name, g, uom))
    pid = {r["group_type"]: r["id"] for r in q("SELECT id, group_type FROM products WHERE code LIKE %s", (f"%SR{tag}",))}
    q("INSERT INTO serial_items (product_id, serial, warehouse_id, status) VALUES (%s,%s,1,'in_stock'),(%s,%s,1,'in_stock')",
      (pid["A"], f"SR-{tag}-1", pid["A"], f"SR-{tag}-2"))
    q("INSERT INTO stock_balance (product_id, warehouse_id, quantity) VALUES (%s,1,50)", (pid["B"],))
    q("INSERT IGNORE INTO service_types (code, name, active) VALUES ('ftth','FTTH',1)")
    st = q("SELECT id FROM service_types WHERE code='ftth'")[0]["id"]
    q("INSERT INTO work_orders (wo_code, service_type_id, customer_name, technician_user_id, status) VALUES (%s,%s,'KH',%s,'pending')",
      (f"WO-SR-{tag}", st, KTV))
    wid = q("SELECT id FROM work_orders WHERE wo_code=%s", (f"WO-SR-{tag}",))[0]["id"]
    sids = [r["id"] for r in q("SELECT id FROM serial_items WHERE serial LIKE %s ORDER BY id", (f"SR-{tag}-%",))]
    return {"wo": wid, "pid": pid, "sids": sids, "code": f"WO-SR-{tag}"}


def test_prompt_skip_and_permissions(q, staff, setup):
    ktv = staff("technician", KTV, warehouse_id=2)
    html = ktv.get(f"/wms/workorders/{setup['wo']}").get_data(as_text=True)
    assert "Đề xuất vật tư / thiết bị cho WO này?" in html and "Bỏ qua" in html
    assert staff("technician", 99).post(f"/wms/api/workorders/{setup['wo']}/stock-requests", json={"skip": True}).status_code == 403
    assert staff("warehouse_central", KHO, warehouse_id=1).post(f"/wms/api/workorders/{setup['wo']}/stock-requests", json={"skip": True}).status_code == 403
    assert ktv.post(f"/wms/api/workorders/{setup['wo']}/stock-requests", json={"skip": True}).json["skipped"]
    assert "Đề xuất vật tư / thiết bị cho WO này?" not in ktv.get(f"/wms/workorders/{setup['wo']}").get_data(as_text=True)


def test_request_issue_partial_then_full(q, staff, setup):
    ktv = staff("technician", KTV, warehouse_id=2)
    url = f"/wms/api/workorders/{setup['wo']}/stock-requests"
    assert ktv.post(url, json={"from_warehouse_id": 1, "to_warehouse_id": 2, "lines": []}).json["ok"] is False
    r = ktv.post(url, json={"from_warehouse_id": 1, "to_warehouse_id": 2, "note": "Gấp",
                            "lines": [{"product_id": setup["pid"]["A"], "quantity": 2}, {"product_id": setup["pid"]["B"], "quantity": 10}]}).json
    assert r["ok"] and r["req_no"].startswith("YC-")
    rid = r["id"]
    assert q("SELECT COUNT(*) n FROM notifications WHERE user_id=%s AND title LIKE %s", (KHO, f"%{r['req_no']}%"))[0]["n"] >= 1
    kho = staff("warehouse_central", KHO, warehouse_id=1)
    page = kho.get("/wms/stock-requests").get_data(as_text=True)
    assert r["req_no"] in page and f"/wms/movements?stock_request={rid}" in page
    g = kho.get(f"/wms/api/stock-requests/{rid}").json
    assert g["request"]["wo_code"] == setup["code"] and len(g["lines"]) == 2
    # lần 1: xuất 1 serial + 10 đầu nối → một phần
    o = kho.post("/wms/api/outbound", json={"from_warehouse_id": 1, "to_warehouse_id": 2, "ref_doc": setup["code"], "stock_request_id": rid,
                                             "lines": [{"product_id": setup["pid"]["A"], "serial_ids": [setup["sids"][0]]},
                                                       {"product_id": setup["pid"]["B"], "quantity": 10}]}).json
    assert o["ok"], o
    assert q("SELECT status FROM stock_requests WHERE id=%s", (rid,))[0]["status"] == "partial"
    # lần 2: serial còn lại → đủ
    o2 = kho.post("/wms/api/outbound", json={"from_warehouse_id": 1, "to_warehouse_id": 2, "ref_doc": setup["code"], "stock_request_id": rid,
                                              "lines": [{"product_id": setup["pid"]["A"], "serial_ids": [setup["sids"][1]]}]}).json
    assert o2["ok"], o2
    assert q("SELECT status FROM stock_requests WHERE id=%s", (rid,))[0]["status"] == "issued"
    assert {float(x["issued_qty"]) for x in q("SELECT issued_qty FROM stock_request_lines WHERE request_id=%s", (rid,))} == {2.0, 10.0}
    assert len(q("SELECT * FROM stock_request_movements WHERE request_id=%s", (rid,))) == 2
    html = ktv.get(f"/wms/workorders/{setup['wo']}").get_data(as_text=True)
    assert r["req_no"] in html and "Đã xuất đủ" in html


def test_reject_cancel(q, staff, setup):
    ktv = staff("technician", KTV, warehouse_id=2)
    url = f"/wms/api/workorders/{setup['wo']}/stock-requests"
    mk = lambda: ktv.post(url, json={"from_warehouse_id": 1, "lines": [{"product_id": setup["pid"]["B"], "quantity": 3}]}).json["id"]
    a, b = mk(), mk()
    kho = staff("warehouse_central", KHO, warehouse_id=1)
    assert ktv.post(f"/wms/api/stock-requests/{a}/status", json={"action": "reject", "reason": "x"}).status_code == 403
    assert kho.post(f"/wms/api/stock-requests/{a}/status", json={"action": "reject", "reason": ""}).json["ok"] is False
    assert kho.post(f"/wms/api/stock-requests/{a}/status", json={"action": "reject", "reason": "Hết hàng"}).json["status"] == "rejected"
    assert ktv.post(f"/wms/api/stock-requests/{b}/status", json={"action": "cancel"}).json["status"] == "cancelled"
    assert "Hết hàng" in kho.get("/wms/stock-requests?tab=rejected").get_data(as_text=True)


def test_crm_wo_no_approval_step(q, A, staff):
    A.wo_flow_ensure()
    q("INSERT IGNORE INTO customer_sites (customer_id, site_code, site_name, address, province) VALUES (1,'S-NA','VP','1 Lê Lợi','Hồ Chí Minh')")
    site = q("SELECT id FROM customer_sites WHERE site_code='S-NA'")[0]["id"]
    q("INSERT IGNORE INTO crm_service_groups (code, name, active) VALUES ('KHAOSAT','Khảo sát',1)")
    sales = staff("sales", 2)
    r = sales.post("/crm/api/work-orders", json={"customer_id": 1, "site_id": site, "service_type": "Khảo sát"}).json
    assert r["ok"], r
    w = q("SELECT status, approved_at FROM crm_work_orders WHERE id=%s", (r["id"],))[0]
    assert w["status"] == "approved" and w["approved_at"]
    assert "Chờ bắt đầu" in sales.get(f"/crm/work-orders/{r['id']}").get_data(as_text=True)
    assert sales.put(f"/crm/api/work-orders/{r['id']}/status", json={"status": "pending_approval"}).json["ok"] is False
    assert sales.put(f"/crm/api/work-orders/{r['id']}/status", json={"status": "in_progress"}).json["ok"]
