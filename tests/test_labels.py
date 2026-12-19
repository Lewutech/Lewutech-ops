# -*- coding: utf-8 -*-
"""Tem QR thiết bị serial (lwt/wms/labels.py) + quét QR khi kiểm kê."""
import pytest


_DEV = {}


@pytest.fixture
def dev(q, staff):
    if _DEV: return _DEV
    q("INSERT INTO products (code, name, group_type, uom, active) VALUES ('MD-QR','Modem QR thử','A','cái',1)")
    pid = q("SELECT id FROM products WHERE code='MD-QR'")[0]["id"]
    kho = staff("warehouse_central", 3, warehouse_id=1)
    r = kho.post("/wms/api/inbound", json={"warehouse_id": 1, "ref_doc": "PO-QR",
                                           "lines": [{"product_id": pid, "group": "A",
                                                      "serials": [{"serial": "QRSN0001", "mac": "AA:BB:CC:00:00:01"},
                                                                  {"serial": "QRSN0002"}]}]}).json
    assert r["ok"] and r.get("movement_id")
    ids = {x["serial"]: x["id"] for x in q("SELECT id, serial FROM serial_items WHERE serial LIKE 'QRSN%%'")}
    _DEV.update(pid=pid, mov=r["movement_id"], ids=ids)
    return _DEV


def test_serial_from_code(A):
    f = A.serial_from_code
    assert f("https://ops.lewutech.vn/wms/s/QRSN0001") == "QRSN0001"
    assert f("http://10.0.0.5:5000/wms/s/AB%2FC-1?x=1") == "AB/C-1"
    assert f("  qrsn0001 ") == "qrsn0001"
    assert A.normalize_serial("https://x.vn/wms/s/qrsn0001") == "QRSN0001"


def test_labels_page_sources(staff, dev):
    kho = staff("warehouse_central", 3, warehouse_id=1)
    for url in (f"/wms/labels?movement_id={dev['mov']}&from=inbound",
                f"/wms/labels?serial_ids={dev['ids']['QRSN0001']}",
                f"/wms/labels?warehouse_id=1&product_id={dev['pid']}"):
        r = kho.get(url)
        assert r.status_code == 200, url
        html = r.get_data(as_text=True)
        assert "QRSN0001" in html and "/wms/s/QRSN0001" in html and "qrcode.js" in html
    assert kho.get("/wms/assets/qrcode.js").status_code == 200
    n = kho.get(f"/wms/api/labels/count?warehouse_id=1&product_id={dev['pid']}").json
    assert n["ok"] and n["count"] >= 2


def test_internal_url_used_in_qr(A, staff, dev):
    put = A.site_put_settings
    with A.app.test_request_context():
        put({"internal_url": "https://ops.example.vn/"})
    try:
        html = staff("admin", 1).get(f"/wms/labels?serial_ids={dev['ids']['QRSN0002']}").get_data(as_text=True)
        assert "https://ops.example.vn/wms/s/QRSN0002" in html
    finally:
        with A.app.test_request_context():
            put({"internal_url": ""})


def test_sales_blocked(staff):
    assert staff("sales", 2).get("/wms/labels").status_code in (302, 403)


def test_serial_card_and_login_redirect(client, staff, dev):
    r = client.get("/wms/s/QRSN0001")
    assert r.status_code == 302
    with client.session_transaction() as s:
        assert s.get("login_next") == "/wms/s/QRSN0001"
    html = staff("warehouse_central", 3, warehouse_id=1).get("/wms/s/QRSN0001").get_data(as_text=True)
    assert "Modem QR thử" in html and "AA:BB:CC:00:00:01" in html
    assert staff("admin", 1).get("/wms/s/KHONGCO999").status_code == 404


def test_stocktake_scan_accepts_qr_link(staff, dev, q):
    kho = staff("warehouse_central", 3, warehouse_id=1)
    r = kho.post("/wms/api/stocktakes", json={"warehouse_id": 1, "group_types": ["A"]}).json
    assert r["ok"], r
    sid = r["id"]
    try:
        res = kho.post(f"/wms/api/stocktakes/{sid}/scan",
                       json={"serial": "https://ops.lewutech.vn/wms/s/QRSN0001"}).json
        assert res["ok"] and res["results"][0]["serial"] == "QRSN0001"
        assert res["results"][0]["result"] == "ok"
        html = kho.get("/wms/s/QRSN0001").get_data(as_text=True)
        assert r.get("st_no", "") in html
        lab = kho.get(f"/wms/labels?stocktake_id={sid}&only=missing").get_data(as_text=True)
        assert "QRSN0002" in lab and "QRSN0001" not in lab
    finally:
        kho.post(f"/wms/api/stocktakes/{sid}/cancel", json={"reason": "test"})
