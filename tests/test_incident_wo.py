# -*- coding: utf-8 -*-
"""WO sự cố (tạo từ ticket SLA): hoàn tất kèm lắp thêm thiết bị, vật tư tiêu hao, cáp từ kho KTV (ticket_ext.py)."""
import uuid

import pytest

KTV, WH = 4, 2   # dữ liệu mẫu: KTV user 4 có kho 2


@pytest.fixture
def wo(q, A):
    A.ticket_ext_ensure()
    st = q("SELECT id FROM service_types WHERE code='suco'")[0]["id"]
    for code, name, g, uom in (("ONT-X", "ONT thử", "A", "cái"), ("DAU-X", "Đầu nối thử", "B", "cái"), ("CAP-X", "Cáp drop thử", "C", "m")):
        q("INSERT IGNORE INTO products (code, name, group_type, uom, active) VALUES (%s,%s,%s,%s,1)", (code, name, g, uom))
    pid = {r["code"]: r["id"] for r in q("SELECT id, code FROM products WHERE code IN ('ONT-X','DAU-X','CAP-X')")}
    tag = uuid.uuid4().hex[:6]
    s1, s2 = f"INC-SN-1-{tag}", f"INC-SN-2-{tag}"
    q("UPDATE serial_items SET status='disposed' WHERE serial LIKE 'INC-SN-%%' AND status IN ('in_stock','allocated')")
    q("INSERT INTO serial_items (product_id, serial, warehouse_id, status) VALUES (%s,%s,%s,'in_stock'),(%s,%s,1,'in_stock')",
      (pid["ONT-X"], s1, WH, pid["ONT-X"], s2))
    q("DELETE FROM stock_balance WHERE product_id=%s AND warehouse_id=%s", (pid["DAU-X"], WH))
    q("INSERT INTO stock_balance (product_id, warehouse_id, quantity) VALUES (%s,%s,10)", (pid["DAU-X"], WH))
    q("UPDATE cable_rolls SET status='empty' WHERE roll_code LIKE 'INC-R%%'")
    q("""INSERT INTO cable_rolls (roll_code, product_id, warehouse_id, length_initial, length_remaining)
         VALUES (%s,%s,%s,100,30),(%s,%s,%s,100,50)""", (f"INC-R1-{tag}", pid["CAP-X"], WH, f"INC-R2-{tag}", pid["CAP-X"], WH))
    q("""INSERT INTO work_orders (wo_code, service_type_id, customer_name, technician_user_id, status)
         VALUES (CONCAT('WO-INC-', FLOOR(RAND()*1000000)), %s, 'Công ty ABC', %s, 'in_progress')""", (st, KTV))
    wid = q("SELECT MAX(id) AS id FROM work_orders")[0]["id"]
    q("INSERT INTO wo_attachments (wo_id, kind, file_path, original_name) VALUES (%s,'photo','x.jpg','x.jpg')", (wid,))
    sid = {r["serial"].rsplit("-", 1)[0]: r["id"] for r in q("SELECT id, serial FROM serial_items WHERE serial IN (%s,%s)", (s1, s2))}
    return {"id": wid, "pid": pid, "sid": sid, "tag": tag}


def test_devices_lists_ktv_stock(staff, wo):
    d = staff("technician", KTV, warehouse_id=WH).get(f"/wms/api/workorders/{wo['id']}/incident-devices").json
    assert [x["serial"] for x in d["stock"] if x["serial"].startswith("INC")] == [f"INC-SN-1-{wo['tag']}"]   # chỉ kho KTV
    assert any(c["product_id"] == wo["pid"]["CAP-X"] and float(c["length"]) == 80 for c in d["cables"])
    assert any(c["product_id"] == wo["pid"]["DAU-X"] for c in d["consumables"])


def test_complete_with_new_device_consumable_and_cable(q, staff, wo):
    ktv = staff("technician", KTV, warehouse_id=WH)
    q("INSERT IGNORE INTO subscribers (sub_code, customer_id, service_name, status) VALUES ('TB-001', 1, 'Internet', 'active')")
    r = ktv.post(f"/wms/api/workorders/{wo['id']}/incident-complete", json={
        "result": "Thay dây, lắp thêm ONT", "new_devices": [{"serial_id": wo["sid"]["INC-SN-1"], "subscriber_id": "TB-001"}],
        "consumables": [{"product_id": wo["pid"]["DAU-X"], "quantity": 2}],
        "cables": [{"product_id": wo["pid"]["CAP-X"], "length": 60}]}).json
    assert r["ok"], r
    assert f"INC-SN-1-{wo['tag']} (lắp thêm)" in r["summary"] and "60 m" in r["summary"]
    si = q("SELECT status, subscriber_id, technician_user_id FROM serial_items WHERE id=%s", (wo["sid"]["INC-SN-1"],))[0]
    assert si == {"status": "installed", "subscriber_id": "TB-001", "technician_user_id": KTV}
    assert float(q("SELECT quantity FROM stock_balance WHERE product_id=%s AND warehouse_id=%s", (wo["pid"]["DAU-X"], WH))[0]["quantity"]) == 8
    rolls = {r["roll_code"].rsplit("-", 1)[0]: float(r["length_remaining"])
             for r in q("SELECT roll_code, length_remaining FROM cable_rolls WHERE roll_code LIKE %s", (f"INC-R%-{wo['tag']}",))}
    assert rolls == {"INC-R2": 0, "INC-R1": 20}                     # trừ cuộn còn nhiều trước (50) rồi 10 m cuộn kia
    mv = q("""SELECT m.id, m.type, m.from_warehouse_id, COUNT(l.id) AS n FROM stock_movements m JOIN movement_lines l ON l.movement_id=m.id
              WHERE m.notes LIKE %s GROUP BY m.id""", (f"%xử lý sự cố%",))
    assert mv and mv[-1]["type"] == "outbound" and mv[-1]["from_warehouse_id"] == WH and mv[-1]["n"] == 4   # 1 TB + 1 VT + 2 cuộn
    assert q("SELECT status FROM work_orders WHERE id=%s", (wo["id"],))[0]["status"] == "completed"


def test_rejects_device_not_in_ktv_stock_and_short_cable(q, staff, wo):
    ktv = staff("technician", KTV, warehouse_id=WH)
    r = ktv.post(f"/wms/api/workorders/{wo['id']}/incident-complete", json={
        "result": "x", "new_devices": [{"serial_id": wo["sid"]["INC-SN-2"]}]}).json      # serial ở kho tổng
    assert not r["ok"] and "không có trong kho của KTV" in r["error"]
    r = ktv.post(f"/wms/api/workorders/{wo['id']}/incident-complete", json={
        "result": "x", "cables": [{"product_id": wo["pid"]["CAP-X"], "length": 500}]}).json
    assert not r["ok"] and "không đủ cáp" in r["error"]
    assert q("SELECT status FROM work_orders WHERE id=%s", (wo["id"],))[0]["status"] == "in_progress"   # không ghi gì
    assert q("SELECT status FROM serial_items WHERE id=%s", (wo["sid"]["INC-SN-1"],))[0]["status"] == "in_stock"


def test_admin_supplement_completed_wo(q, staff, wo):
    ktv = staff("technician", KTV, warehouse_id=WH)
    assert ktv.post(f"/wms/api/workorders/{wo['id']}/incident-complete", json={"result": "Đã xử lý"}).json["ok"]
    pid_cab = wo["pid"]["CAP-X"]
    q("INSERT INTO cable_rolls (roll_code, product_id, warehouse_id, length_initial, length_remaining) VALUES (%s,%s,1,100,100)",
      (f"INC-R9-{wo['tag']}", pid_cab))
    body = {"supplement": True, "result": "KTV quên khai", "warehouse_id": 1,
            "new_devices": [{"serial_id": wo["sid"]["INC-SN-2"]}], "cables": [{"product_id": pid_cab, "length": 15}]}
    # chỉ admin
    assert staff("director", 1).post(f"/wms/api/workorders/{wo['id']}/incident-complete", json=body).status_code == 403
    assert ktv.post(f"/wms/api/workorders/{wo['id']}/incident-complete", json=body).status_code == 403
    adm = staff("admin", 1)
    d = adm.get(f"/wms/api/workorders/{wo['id']}/incident-devices?warehouse_id=1").json
    assert d["can_supplement"] and d["warehouse_id"] == 1 and any(x["serial"].startswith("INC-SN-2") for x in d["stock"])
    r = adm.post(f"/wms/api/workorders/{wo['id']}/incident-complete", json=body).json
    assert r["ok"] and r["supplement"]
    row = q("SELECT status, incident_result FROM work_orders WHERE id=%s", (wo["id"],))[0]
    assert row["status"] == "completed" and "[Bổ sung" in row["incident_result"] and "Đã xử lý" in row["incident_result"]
    assert q("SELECT status FROM serial_items WHERE id=%s", (wo["sid"]["INC-SN-2"],))[0]["status"] == "installed"
    assert float(q("SELECT length_remaining FROM cable_rolls WHERE roll_code=%s", (f"INC-R9-{wo['tag']}",))[0]["length_remaining"]) == 85
    # rỗng → lỗi; WO chưa hoàn tất → lỗi
    assert not adm.post(f"/wms/api/workorders/{wo['id']}/incident-complete", json={"supplement": True, "result": "x"}).json["ok"]


def test_supplement_requires_completed(staff, wo):
    r = staff("admin", 1).post(f"/wms/api/workorders/{wo['id']}/incident-complete", json={
        "supplement": True, "result": "x", "consumables": [{"product_id": wo["pid"]["DAU-X"], "quantity": 1}]}).json
    assert not r["ok"] and "đã hoàn tất" in r["error"]


def test_supplement_button_only_admin(q, staff, wo):
    q("UPDATE work_orders SET status='completed' WHERE id=%s", (wo["id"],))
    assert "Bổ sung thiết bị / vật tư" in staff("admin", 1).get(f"/wms/workorders/{wo['id']}").get_data(as_text=True)
    assert "showIncident(" not in staff("technician", KTV, warehouse_id=WH).get(f"/wms/workorders/{wo['id']}").get_data(as_text=True).split("btn-group", 1)[1].split("</div>", 1)[0]
