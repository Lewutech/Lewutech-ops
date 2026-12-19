# -*- coding: utf-8 -*-
"""Phiếu nhập / xuất kho nháp: lưu không ghi kho, mở lại, sửa, gửi, xóa (lwt/wms/movement_drafts.py)."""
import pytest


@pytest.fixture(scope="module")
def prod(q):
    q("INSERT INTO products (code, name, group_type, uom, active) VALUES ('VT-DRAFT','Dây nhảy quang','B','sợi',1)")
    q("INSERT INTO products (code, name, group_type, uom, active) VALUES ('MD-DRAFT','Modem thử','A','cái',1)")
    rows = q("SELECT id, code FROM products WHERE code IN ('VT-DRAFT','MD-DRAFT')")
    return {r["code"]: r["id"] for r in rows}


def bal(q, pid, wh=1):
    r = q("SELECT COALESCE(SUM(quantity),0) AS n FROM stock_balance WHERE product_id=%s AND warehouse_id=%s", (pid, wh))
    return float(r[0]["n"])


def test_inbound_draft_does_not_touch_stock_then_send(q, staff, prod):
    kho = staff("warehouse_central", 3, warehouse_id=1)
    pid, mid_ = prod["VT-DRAFT"], prod["MD-DRAFT"]
    before = bal(q, pid)
    r = kho.post("/wms/api/inbound", json={"warehouse_id": 1, "status": "draft", "ref_doc": "PO-1", "notes": "nháp",
                                           "lines": [{"product_id": pid, "quantity": 10, "product_name": "Dây nhảy quang", "group": "B"},
                                                     {"product_id": mid_, "serials": [{"serial": "DRAFTSN001"}], "group": "A"}]}).json
    assert r["ok"] and r["draft"]
    did, doc = r["id"], r["doc_no"]
    assert bal(q, pid) == before                                                    # không cộng tồn
    assert not q("SELECT id FROM serial_items WHERE serial='DRAFTSN001'")           # chưa tạo serial
    assert not q("SELECT id FROM movement_lines WHERE movement_id=%s", (did,))

    g = kho.get(f"/wms/api/movements/{did}/draft").json
    assert g["kind"] == "inbound" and g["data"]["lines"][0]["quantity"] == 10 and not g["legacy"]
    det = kho.get(f"/wms/api/movements/{did}").json
    assert det["movement"]["status"] == "draft" and "draft_data" not in det["movement"]
    assert any(l.get("draft") for l in det["lines"])

    # sửa nháp: giữ số phiếu
    r2 = kho.post("/wms/api/inbound", json={"draft_id": did, "warehouse_id": 1, "status": "draft",
                                            "lines": [{"product_id": pid, "quantity": 12}]}).json
    assert r2["doc_no"] == doc and r2["id"] == did
    # gửi đi: ghi tồn trên chính phiếu đó
    r3 = kho.post("/wms/api/inbound", json={"draft_id": did, "warehouse_id": 1, "status": "confirmed",
                                            "lines": [{"product_id": pid, "quantity": 12}]}).json
    assert r3["ok"] and r3["doc_no"] == doc
    assert bal(q, pid) == before + 12
    row = q("SELECT status, draft_data FROM stock_movements WHERE id=%s", (did,))[0]
    assert row == {"status": "confirmed", "draft_data": None}
    # không gửi lần 2 được
    assert kho.post("/wms/api/inbound", json={"draft_id": did, "warehouse_id": 1, "status": "confirmed",
                                              "lines": [{"product_id": pid, "quantity": 12}]}).status_code == 409


def test_outbound_draft_no_deduction_until_sent(q, staff, prod):
    kho = staff("warehouse_central", 3, warehouse_id=1)
    pid = prod["VT-DRAFT"]
    kho.post("/wms/api/inbound", json={"warehouse_id": 1, "lines": [{"product_id": pid, "quantity": 20}]})
    before = bal(q, pid)
    r = kho.post("/wms/api/outbound", json={"from_warehouse_id": 1, "status": "draft",
                                            "lines": [{"product_id": pid, "quantity": 5, "_pname": "Dây", "_type": "B"}]}).json
    assert r["draft"] and bal(q, pid) == before
    r2 = kho.post("/wms/api/outbound", json={"draft_id": r["id"], "from_warehouse_id": 1, "status": "confirmed",
                                             "lines": [{"product_id": pid, "quantity": 5}]}).json
    assert r2["ok"] and r2["doc_no"] == r["doc_no"] and bal(q, pid) == before - 5


def test_permissions_and_remove(q, staff, prod):
    q("INSERT IGNORE INTO users (id, username, full_name, role, active, password_hash) VALUES (6,'dp','Điều phối','coordinator',1,'x')")
    kho = staff("warehouse_central", 3, warehouse_id=1)
    r = kho.post("/wms/api/inbound", json={"warehouse_id": 1, "status": "draft", "lines": []}).json
    other = staff("coordinator", 6)
    assert other.get(f"/wms/api/movements/{r['id']}/draft").json["can_edit"] is False
    assert other.post("/wms/api/inbound", json={"draft_id": r["id"], "warehouse_id": 1, "status": "draft"}).status_code == 403
    assert other.delete(f"/wms/api/movements/{r['id']}/draft").status_code == 403
    assert kho.post("/wms/api/outbound", json={"draft_id": r["id"], "from_warehouse_id": 1, "status": "draft"}).status_code == 404  # sai loại
    assert kho.delete(f"/wms/api/movements/{r['id']}/draft").json["ok"]
    assert not q("SELECT id FROM stock_movements WHERE id=%s", (r["id"],))


def test_legacy_draft(q, staff):
    q("INSERT INTO stock_movements (doc_no, type, to_warehouse_id, status, created_by) VALUES ('IN-LEGACY-1','inbound',1,'draft',3)")
    mid = q("SELECT id FROM stock_movements WHERE doc_no='IN-LEGACY-1'")[0]["id"]
    kho = staff("warehouse_central", 3, warehouse_id=1)
    g = kho.get(f"/wms/api/movements/{mid}/draft").json
    assert g["legacy"] and g["data"] is None
    assert kho.post("/wms/api/inbound", json={"draft_id": mid, "warehouse_id": 1, "status": "confirmed"}).status_code == 409
    assert kho.delete(f"/wms/api/movements/{mid}/draft").status_code == 409
    assert kho.post(f"/wms/api/movements/{mid}/draft/confirm-legacy").json["ok"]
    assert q("SELECT status FROM stock_movements WHERE id=%s", (mid,))[0]["status"] == "confirmed"


def test_movements_page_shows_draft_buttons(staff):
    kho = staff("warehouse_central", 3, warehouse_id=1)
    kho.post("/wms/api/inbound", json={"warehouse_id": 1, "status": "draft", "lines": []})
    h = kho.get("/wms/movements").get_data(as_text=True)
    assert "openMovementDraft(" in h and "Mở nháp" in h
