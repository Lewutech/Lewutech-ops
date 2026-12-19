# -*- coding: utf-8 -*-
"""Danh mục thiết bị & vật tư đã triển khai trên trang khách hàng (lwt/crm/deployed.py)."""
import uuid

KTV, WH, CID = 4, 2, 1


def test_customer_sees_install_and_incident_items(q, A, staff):
    A.ticket_ext_ensure()
    tag = uuid.uuid4().hex[:6]
    st = q("SELECT id FROM service_types WHERE code='suco'")[0]["id"]
    for code, name, g, uom in (("ONT-D", "ONT triển khai", "A", "cái"), ("DAU-D", "Đầu nối triển khai", "B", "cái"),
                               ("CAP-D", "Cáp drop triển khai", "C", "m")):
        q("INSERT IGNORE INTO products (code, name, group_type, uom, active) VALUES (%s,%s,%s,%s,1)", (code, name, g, uom))
    pid = {r["code"]: r["id"] for r in q("SELECT id, code FROM products WHERE code IN ('ONT-D','DAU-D','CAP-D')")}
    s_inst, s_inc, s_supp = f"DEP-I-{tag}", f"DEP-S-{tag}", f"DEP-B-{tag}"
    q("INSERT INTO serial_items (product_id, serial, warehouse_id, status) VALUES (%s,%s,%s,'installed'),(%s,%s,%s,'in_stock'),(%s,%s,1,'in_stock')",
      (pid["ONT-D"], s_inst, WH, pid["ONT-D"], s_inc, WH, pid["ONT-D"], s_supp))
    sid = {r["serial"]: r["id"] for r in q("SELECT id, serial FROM serial_items WHERE serial LIKE %s", (f"DEP-%-{tag}",))}
    q("DELETE FROM stock_balance WHERE product_id=%s AND warehouse_id=%s", (pid["DAU-D"], WH))
    q("INSERT INTO stock_balance (product_id, warehouse_id, quantity) VALUES (%s,%s,10)", (pid["DAU-D"], WH))
    q("INSERT INTO cable_rolls (roll_code, product_id, warehouse_id, length_initial, length_remaining) VALUES (%s,%s,%s,100,100)",
      (f"DEP-R-{tag}", pid["CAP-D"], WH))

    # 1. WO triển khai mới (CRM WO, không có hợp đồng) đã nghiệm thu
    q("INSERT INTO crm_work_orders (wo_code, customer_id, created_by) VALUES (%s,%s,1)", (f"KD-{tag}", CID))
    cw = q("SELECT id FROM crm_work_orders WHERE wo_code=%s", (f"KD-{tag}",))[0]["id"]
    q("""INSERT INTO work_orders (wo_code, service_type_id, customer_name, technician_user_id, status, crm_wo_id)
         VALUES (%s,%s,'KH',%s,'completed',%s)""", (f"WO-I-{tag}", st, KTV, cw))
    wi = q("SELECT id FROM work_orders WHERE wo_code=%s", (f"WO-I-{tag}",))[0]["id"]
    q("INSERT INTO wo_materials (wo_id, product_id, quantity, action, status) VALUES (%s,%s,1,'used','allocated')", (wi, pid["ONT-D"]))
    wm = q("SELECT MAX(id) AS id FROM wo_materials")[0]["id"]
    q("INSERT INTO wo_material_serials (wo_material_id, serial_item_id) VALUES (%s,%s)", (wm, sid[s_inst]))
    q("INSERT INTO wo_materials (wo_id, product_id, quantity, action, status) VALUES (%s,%s,3,'used','allocated')", (wi, pid["DAU-D"]))

    # 2. WO ứng cứu từ ticket không gắn hợp đồng: lắp thêm + vật tư + cáp, rồi Admin bổ sung
    q("INSERT INTO tickets (ticket_no, customer_id, title, description, created_by) VALUES (%s,%s,'Mất mạng','x',1)", (f"TK-{tag}", CID))
    tid = q("SELECT id FROM tickets WHERE ticket_no=%s", (f"TK-{tag}",))[0]["id"]
    q("""INSERT INTO work_orders (wo_code, service_type_id, customer_name, technician_user_id, status, ticket_id)
         VALUES (%s,%s,'KH',%s,'in_progress',%s)""", (f"WO-S-{tag}", st, KTV, tid))
    ws = q("SELECT id FROM work_orders WHERE wo_code=%s", (f"WO-S-{tag}",))[0]["id"]
    q("INSERT INTO wo_attachments (wo_id, kind, file_path, original_name) VALUES (%s,'photo','x.jpg','x.jpg')", (ws,))
    # Mã thuê bao phải là thuê bao có thật của khách hàng (12/2026)
    q("DELETE FROM subscribers WHERE sub_code='TB-9'")
    q("INSERT INTO subscribers (sub_code, customer_id, service_name, status) VALUES ('TB-9', %s, 'Internet', 'active')", (CID,))
    r = staff("technician", KTV, warehouse_id=WH).post(f"/wms/api/workorders/{ws}/incident-complete", json={
        "result": "Lắp thêm", "new_devices": [{"serial_id": sid[s_inc], "subscriber_id": "TB-9"}],
        "consumables": [{"product_id": pid["DAU-D"], "quantity": 2}],
        "cables": [{"product_id": pid["CAP-D"], "length": 25}]}).json
    assert r["ok"], r
    r = staff("admin", 1).post(f"/wms/api/workorders/{ws}/incident-complete", json={
        "supplement": True, "result": "Bổ sung", "warehouse_id": 1, "new_devices": [{"serial_id": sid[s_supp]}]}).json
    assert r["ok"], r

    d = staff("admin", 1).get(f"/crm/api/customers/{CID}/deployed").json
    assert d["ok"]
    mine = [x for x in d["items"] if (x["wo_code"] or "").endswith(tag)]
    by = {(x["kind"], x["serial"] or x["product_code"]): x for x in mine}
    assert by[("install", s_inst)]["action"] == "Lắp đặt" and by[("install", s_inst)]["state"] == "Đang sử dụng"
    assert by[("install", "DAU-D")]["qty"] == "3 cái"
    assert by[("incident", s_inc)]["action"] == "Lắp thêm" and by[("incident", s_inc)]["ticket_no"] == f"TK-{tag}"
    assert by[("incident", s_supp)]["state"] == "Đang sử dụng"                       # phần Admin bổ sung
    assert by[("incident", "DAU-D")]["qty"] == "2 cái"
    assert by[("incident", "CAP-D")]["qty"] == "25 m"
    assert d["summary"]["devices_in_use"] >= 3

    html = staff("admin", 1).get(f"/crm/customers/{CID}").get_data(as_text=True)
    assert s_inc in html and s_supp in html and "Ứng cứu sự cố" in html and f"WO-S-{tag}" in html
    assert staff("admin", 1).get(f"/crm/api/customers/{CID}/deployed/export").status_code == 200


def test_sales_not_owner_blocked(staff, q):
    owner = q("SELECT sales_user_id FROM customers WHERE id=%s", (CID,))[0]["sales_user_id"]
    other = 5 if owner != 5 else 3
    assert staff("sales", other).get(f"/crm/api/customers/{CID}/deployed").status_code == 403
