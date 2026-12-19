# -*- coding: utf-8 -*-
"""Mã thuê bao theo dịch vụ khi nghiệm thu / điều chuyển (lwt/crm/subscribers.py — resolve_wo_subscriber)."""
import uuid

KTV, WH, CID = 4, 2, 1


def _setup(q, n_serial=1):
    tag = uuid.uuid4().hex[:6]
    q("INSERT IGNORE INTO service_types (code, name) VALUES ('trienkhai', 'Triển khai mới')")
    st = q("SELECT id FROM service_types WHERE code='trienkhai'")[0]["id"]
    q("INSERT IGNORE INTO products (code, name, group_type, uom, active) VALUES ('ONT-SUB', 'ONT thuê bao', 'A', 'cái', 1)")
    pid = q("SELECT id FROM products WHERE code='ONT-SUB'")[0]["id"]
    q("UPDATE serial_items SET status='installed' WHERE product_id=%s AND warehouse_id=%s AND status IN ('in_stock','allocated')", (pid, WH))
    for i in range(n_serial):
        q("INSERT INTO serial_items (product_id, serial, warehouse_id, status) VALUES (%s,%s,%s,'allocated')", (pid, f"SUB-{tag}-{i}", WH))
    q("INSERT INTO crm_work_orders (wo_code, customer_id, created_by, service_type) VALUES (%s,%s,1,'Internet kênh riêng')", (f"KD-{tag}", CID))
    cw = q("SELECT id FROM crm_work_orders WHERE wo_code=%s", (f"KD-{tag}",))[0]["id"]
    q("""INSERT INTO work_orders (wo_code, service_type_id, customer_name, technician_user_id, status, crm_wo_id)
         VALUES (%s,%s,'KH',%s,'in_progress',%s)""", (f"WO-SUB-{tag}", st, KTV, cw))
    wo = q("SELECT id FROM work_orders WHERE wo_code=%s", (f"WO-SUB-{tag}",))[0]["id"]
    q("INSERT INTO wo_attachments (wo_id, kind, file_path, original_name) VALUES (%s,'photo','x.jpg','x.jpg'),(%s,'handover','b.pdf','b.pdf')", (wo, wo))
    return tag, pid, cw, wo


def _m(q, pid, tag, i=0):
    """Dòng thiết bị serial khi nghiệm thu: chọn đúng serial thực tế (SUB-<tag>-i trong kho KTV)."""
    sid = q("SELECT id FROM serial_items WHERE serial=%s", (f"SUB-{tag}-{i}",))[0]["id"]
    return [{"product_id": pid, "serial_item_ids": [sid]}]


def test_accept_requires_code_declared_by_sales(q, staff):
    """Triển khai dịch vụ: Kinh doanh khai báo mã trước; KTV không tự cấp / tự đặt mã, phải chọn đúng mã của dịch vụ."""
    tag, pid, cw, wo = _setup(q)
    ktv = staff("technician", KTV, warehouse_id=WH)
    q("INSERT IGNORE INTO subscribers (sub_code, customer_id, service_name, status) VALUES ('TB-OTHER-1', %s, 'FTTH chi nhánh', 'active')", (CID,))
    o = ktv.get(f"/wms/api/workorders/{wo}/subscriber-options").json
    assert o["ok"] and o["required"] and o["missing"] and not o["can_auto"] and not o["can_new"] and o["crm_wo_code"] == f"KD-{tag}"
    mat = _m(q, pid, tag)
    for v in ("", "__auto__", f"__new__:KTV-{tag}", "TB-OTHER-1"):
        bad = ktv.post(f"/wms/api/workorders/{wo}/complete", json={"subscriber_id": v, "materials": mat}).json
        assert not bad["ok"] and ("chưa có mã thuê bao" in bad["error"] or "không tự tạo" in bad["error"]), (v, bad)
    assert q("SELECT nghiem_thu_at FROM work_orders WHERE id=%s", (wo,))[0]["nghiem_thu_at"] is None
    assert not q("SELECT 1 FROM subscribers WHERE sub_code=%s", (f"KTV-{tag}",))
    # Kinh doanh khai báo → KTV phải chọn đúng mã đó
    code = f"KD-{tag}".upper()
    assert staff("sales_manager", 5).post(f"/crm/api/work-orders/{cw}/subscriber", json={"sub_code": code}).json["ok"]
    o2 = ktv.get(f"/wms/api/workorders/{wo}/subscriber-options").json
    assert o2["own"] == code and not o2["missing"]
    wrong = ktv.post(f"/wms/api/workorders/{wo}/complete", json={"subscriber_id": "TB-OTHER-1", "materials": mat}).json
    assert not wrong["ok"] and code in wrong["error"]
    r = ktv.post(f"/wms/api/workorders/{wo}/complete", json={"subscriber_id": code, "materials": mat}).json
    assert r["ok"], r
    assert q("SELECT subscriber_id FROM serial_items WHERE serial=%s", (f"SUB-{tag}-0",))[0]["subscriber_id"] == code
    assert q("SELECT status FROM subscribers WHERE sub_code=%s", (code,))[0]["status"] == "active"


def test_accept_requires_real_serial_and_account_resolves(q, staff):
    """Thiết bị serial: KTV phải chọn serial thực tế trong kho mình; không tự gán, không còn bước chờ điều chuyển."""
    tag, pid, cw, wo = _setup(q, n_serial=2)
    q("INSERT INTO subscribers (sub_code, customer_id, service_name, status, account, crm_wo_id) VALUES (%s, %s, 'ILL', 'active', %s, %s)",
      (f"TB-ALLOC-{tag}", CID, f"ACC-{tag}", cw))
    ktv = staff("technician", KTV, warehouse_id=WH)
    no_serial = ktv.post(f"/wms/api/workorders/{wo}/complete", json={"subscriber_id": f"TB-ALLOC-{tag}", "materials": [{"product_id": pid, "quantity": 1}]}).json
    assert not no_serial["ok"] and "serial thực tế" in no_serial["error"]
    q("INSERT INTO serial_items (product_id, serial, warehouse_id, status) VALUES (%s,%s,%s,'in_stock')", (pid, f"OTHER-{tag}", 1))
    other = q("SELECT id FROM serial_items WHERE serial=%s", (f"OTHER-{tag}",))[0]["id"]
    bad = ktv.post(f"/wms/api/workorders/{wo}/complete", json={"subscriber_id": f"TB-ALLOC-{tag}", "materials": [{"product_id": pid, "serial_item_ids": [other]}]}).json
    assert not bad["ok"] and "không còn trong kho của KTV" in bad["error"]
    r = ktv.post(f"/wms/api/workorders/{wo}/complete", json={"subscriber_id": f"acc-{tag}", "materials": _m(q, pid, tag, 1)}).json
    assert r["ok"] and r["wo_completed"], r                       # nhập account → đúng thuê bao; WO xong luôn
    s1 = q("SELECT status, subscriber_id FROM serial_items WHERE serial=%s", (f"SUB-{tag}-1",))[0]
    assert s1["status"] == "installed" and s1["subscriber_id"] == f"TB-ALLOC-{tag}"
    assert q("SELECT status FROM serial_items WHERE serial=%s", (f"SUB-{tag}-0",))[0]["status"] == "allocated"   # serial không chọn: còn trong kho


def test_equipment_option_on_crm_wo(q, staff):
    """Kinh doanh chọn Có / Không có thiết bị; nghiệm thu theo đúng lựa chọn."""
    tag, pid, cw, wo = _setup(q)
    mgr = staff("sales_manager", 5)
    assert mgr.post(f"/crm/api/work-orders/{cw}/subscriber", json={"sub_code": f"EQ-{tag}"}).json["ok"]
    assert mgr.post(f"/crm/api/work-orders/{cw}/equipment", json={"has_equipment": 0}).json["ok"]
    ktv = staff("technician", KTV, warehouse_id=WH)
    code = f"EQ-{tag}".upper()
    o = ktv.get(f"/wms/api/workorders/{wo}/subscriber-options").json
    assert o["has_equipment"] == 0 and o["ktv_warehouse_id"] == WH
    bad = ktv.post(f"/wms/api/workorders/{wo}/complete", json={"subscriber_id": code, "materials": _m(q, pid, tag)}).json
    assert not bad["ok"] and "KHÔNG có thiết bị" in bad["error"]
    assert mgr.post(f"/crm/api/work-orders/{cw}/equipment", json={"has_equipment": 1}).json["ok"]
    bad2 = ktv.post(f"/wms/api/workorders/{wo}/complete", json={"subscriber_id": code, "materials": []}).json
    assert not bad2["ok"] and "serial" in bad2["error"]
    assert mgr.post(f"/crm/api/work-orders/{cw}/equipment", json={"has_equipment": 0}).json["ok"]
    r = ktv.post(f"/wms/api/workorders/{wo}/complete", json={"subscriber_id": code, "materials": []}).json
    assert r["ok"] and r["wo_completed"], r                       # chỉ đấu nối: không cần vật tư
    assert not mgr.post(f"/crm/api/work-orders/{cw}/equipment", json={"has_equipment": 1}).json["ok"]   # đã nghiệm thu: khóa


def test_custom_code_create_and_rename(q, staff):
    tag, pid, cw, wo = _setup(q)
    code = f"HCM-LL-{tag}".upper()
    adm = staff("admin", 1)
    r = adm.post(f"/crm/api/work-orders/{cw}/subscriber", json={"sub_code": code}).json
    assert r["ok"], r
    ktv = staff("technician", KTV, warehouse_id=WH)
    assert ktv.post(f"/wms/api/workorders/{wo}/complete", json={"subscriber_id": code, "materials": _m(q, pid, tag)}).json["ok"]
    s = q("SELECT id, sub_code, crm_wo_id, status FROM subscribers WHERE sub_code=%s", (code,))[0]
    assert s["crm_wo_id"] == cw and s["status"] == "active"
    # Trùng mã → từ chối; tạo với mã tự đặt; đổi mã → thiết bị / WO theo mã mới
    dup = adm.post("/crm/api/subscribers", json={"customer_id": 1, "service_name": "x", "sub_code": code.lower()}).json
    assert not dup["ok"] and "đã được dùng" in dup["error"]
    new2 = f"FTTH/{tag}/01"
    c2 = adm.post("/crm/api/subscribers", json={"customer_id": 1, "service_name": "FTTH", "sub_code": new2}).json
    assert c2["ok"] and c2["sub_code"] == new2
    code3 = f"HCM-LL-{tag}-NEW"
    assert adm.put(f"/crm/api/subscribers/{s['id']}", json={"sub_code": code3}).json["ok"]
    assert q("SELECT subscriber_id FROM serial_items WHERE serial=%s", (f"SUB-{tag}-0",))[0]["subscriber_id"] == code3
    assert q("SELECT subscriber_code FROM work_orders WHERE id=%s", (wo,))[0]["subscriber_code"] == code3


def test_subscriber_permissions_default_and_config(A, q, staff):
    """Mặc định: tạo / đổi mã = Kinh doanh, QLKD, BGĐ, Quản trị; kỹ thuật chỉ sửa thông số kỹ thuật; RMA / Kế toán không đổi mã."""
    tag = uuid.uuid4().hex[:6]
    q("INSERT INTO subscribers (sub_code, customer_id, service_name, status) VALUES (%s,%s,'ILL','active')", (f"PM-{tag}", CID))
    sid = q("SELECT id FROM subscribers WHERE sub_code=%s", (f"PM-{tag}",))[0]["id"]
    for r, uid in (("technician", KTV), ("noc", 1), ("rma", 1), ("accountant", 1), ("coordinator", 1)):
        c = staff(r, uid, warehouse_id=WH)
        assert c.post("/crm/api/subscribers", json={"customer_id": CID, "service_name": "x"}).status_code == 403, r
        c.put(f"/crm/api/subscribers/{sid}", json={"sub_code": f"X-{tag}-{r}", "service_name": f"đổi {r}", "pop": f"POP-{r}"})
        row = q("SELECT sub_code, service_name, pop FROM subscribers WHERE id=%s", (sid,))[0]
        assert row["sub_code"] == f"PM-{tag}" and row["service_name"] == "ILL", r
        assert (row["pop"] == f"POP-{r}") == (r in ("technician", "noc", "coordinator")), r
    assert staff("viewer", 1).get(f"/crm/subscribers/{sid}").status_code == 200
    assert staff("warehouse_branch", 3, warehouse_id=WH).get("/crm/subscribers/lookup?q=PM").status_code == 302
    # Quản trị cấu hình: cho Kế toán tạo thuê bao, bỏ quyền xem của RMA
    adm = staff("admin", 1)
    view = A.permissions_view()["perm"]["sub"]
    sub = dict(view); sub["sub_create"] = sub["sub_create"] + ["accountant"]; sub["sub_view"] = [x for x in sub["sub_view"] if x != "rma"]
    assert adm.post("/wms/api/site/permissions", json={"role_modules": {}, "cskh": {}, "sub": sub}).json["ok"]
    try:
        assert staff("accountant", 1).post("/crm/api/subscribers", json={"customer_id": CID, "service_name": "KT tạo"}).json["ok"]
        assert staff("rma", 1).get("/crm/subscribers/lookup?q=PM").status_code == 302
        assert "Chức năng Thuê bao" in adm.get("/wms/settings?tab=perm").data.decode("utf-8")
    finally:
        adm.post("/wms/api/site/permissions/reset", json={})


def test_sales_declares_on_crm_wo_then_accept_activates_and_lookup(q, staff):
    tag, pid, cw, wo = _setup(q)
    code = f"KD-{tag}".upper()
    sales_mgr = staff("sales_manager", 5)
    g = sales_mgr.get(f"/crm/api/work-orders/{cw}/subscriber").json
    assert g["ok"] and g["can_declare"] and g["subscriber"] is None
    assert staff("technician", KTV, warehouse_id=WH).post(f"/crm/api/work-orders/{cw}/subscriber", json={"sub_code": "X1"}).status_code == 403
    r = sales_mgr.post(f"/crm/api/work-orders/{cw}/subscriber", json={"sub_code": code, "pppoe_account": f"ppp_{tag}"}).json
    assert r["ok"] and r["sub_code"] == code
    s = q("SELECT id, status, activated_at FROM subscribers WHERE sub_code=%s", (code,))[0]
    assert s["status"] == "pending" and s["activated_at"] is None          # Chờ đấu nối, chưa tính cước
    again = sales_mgr.post(f"/crm/api/work-orders/{cw}/subscriber", json={"sub_code": "OTHER-1"}).json
    assert not again["ok"] and code in again["error"]
    # Kỹ thuật nghiệm thu: mặc định chọn sẵn thuê bao Kinh doanh đã khai → tự kích hoạt
    ktv = staff("technician", KTV, warehouse_id=WH)
    o = ktv.get(f"/wms/api/workorders/{wo}/subscriber-options").json
    assert o["current"] == code and not o["can_auto"]
    r2 = ktv.post(f"/wms/api/workorders/{wo}/complete", json={"subscriber_id": o["current"], "materials": _m(q, pid, tag)}).json
    assert r2["ok"], r2
    s2 = q("SELECT status, activated_at FROM subscribers WHERE id=%s", (s["id"],))[0]
    assert s2["status"] == "active" and s2["activated_at"] is not None
    # CSKH / kỹ thuật tra cứu theo mã, PPPoE, serial thiết bị
    for term in (code.lower(), f"ppp_{tag}", f"SUB-{tag}-0"):
        html = ktv.get("/crm/subscribers/lookup?q=" + term).data.decode("utf-8")
        assert code in html and "Thiết bị kết cuối" in html, term
    qf = staff("noc", 1).get("/wms/api/quick-find?q=" + code).json["data"]
    assert any(x["type"] == "subscriber" and x["url"] == f"/crm/subscribers/{s['id']}" for x in qf)


def test_service_info_from_contract_and_tech_params_on_accept(A, q, staff):
    """Thuê bao lấy gói cước / tốc độ / cước tháng từ dòng bảng giá hợp đồng; KTV nhập POP, OLT, port, VLAN khi nghiệm thu."""
    A.contract_ext_ensure()
    tag, pid, cw, wo = _setup(q)
    q("INSERT INTO contracts (contract_no, customer_id, status, created_by) VALUES (%s,%s,'active',1)", (f"HD-S-{tag}", CID))
    ct = q("SELECT id FROM contracts WHERE contract_no=%s", (f"HD-S-{tag}",))[0]["id"]
    q("""INSERT INTO contract_pricing_items (contract_id, section, item_name, bandwidth, qty_channel, unit_price, amount, point_b)
         VALUES (%s,'install','Lắp đặt',NULL,1,2000000,2000000,NULL),
                (%s,'monthly','Kênh riêng Internet','Trong nước: 300Mbps / Quốc tế: 10Mbps',1,6500000,6500000,'Tầng 20 Tòa Viettel')""", (ct, ct))
    line = q("SELECT id FROM contract_pricing_items WHERE contract_id=%s AND section='monthly'", (ct,))[0]["id"]
    q("UPDATE crm_work_orders SET contract_id=%s WHERE id=%s", (ct, cw))
    mgr = staff("sales_manager", 5)
    g = mgr.get(f"/crm/api/work-orders/{cw}/subscriber").json
    assert [l["id"] for l in g["lines"]] == [line] and "300Mbps" in g["lines"][0]["label"]
    code = f"HD-{tag}".upper()
    assert mgr.post(f"/crm/api/work-orders/{cw}/subscriber", json={"sub_code": code}).json["ok"]
    s = q("SELECT id, package_name, bw_domestic, bw_intl, monthly_fee, install_address, contract_item_id FROM subscribers WHERE sub_code=%s", (code,))[0]
    assert s["package_name"] == "Kênh riêng Internet" and s["bw_domestic"] == "300Mbps" and s["bw_intl"] == "10Mbps"
    assert float(s["monthly_fee"]) == 6500000 and s["install_address"] == "Tầng 20 Tòa Viettel" and s["contract_item_id"] == line
    # Trang thuê bao: danh sách dòng + lấy lại (ghi đè)
    q("UPDATE subscribers SET monthly_fee=1 WHERE id=%s", (s["id"],))
    assert mgr.get(f"/crm/api/subscribers/{s['id']}/contract-lines").json["current"] == line
    assert "monthly_fee" in mgr.post(f"/crm/api/subscribers/{s['id']}/fill-from-contract", json={"line_id": line}).json["changed"]
    # KTV nghiệm thu: options có sẵn thông số; nhập POP / OLT / port / VLAN → ghi vào thuê bao
    ktv = staff("technician", KTV, warehouse_id=WH)
    o = ktv.get(f"/wms/api/workorders/{wo}/subscriber-options").json
    assert "GPON" in o["technologies"] and next(i for i in o["items"] if i["code"] == code)["tech"]["pop"] == ""
    r = ktv.post(f"/wms/api/workorders/{wo}/complete", json={"subscriber_id": code, "materials": _m(q, pid, tag),
        "tech": {"technology": "GPON", "pop": "POP Q1-01", "infra_device": "OLT-Q1-02", "infra_port": "0/3/12", "vlan": "1205", "static_ip": ""}}).json
    assert r["ok"], r
    t = q("SELECT technology, pop, infra_device, infra_port, vlan, static_ip, status FROM subscribers WHERE id=%s", (s["id"],))[0]
    assert (t["technology"], t["pop"], t["infra_device"], t["infra_port"], t["vlan"]) == ("GPON", "POP Q1-01", "OLT-Q1-02", "0/3/12", "1205")
    assert t["static_ip"] is None and t["status"] == "active"
    html = mgr.get(f"/crm/subscribers/{s['id']}").data.decode("utf-8")
    assert "POP Q1-01" in html and "built-in method" not in html


def test_accept_blocked_until_requested_stock_arrives(q, staff):
    """Yêu cầu xuất kho của WO còn chờ → chưa nghiệm thu được."""
    tag, pid, cw, wo = _setup(q)
    code = f"ST-{tag}".upper()
    assert staff("sales_manager", 5).post(f"/crm/api/work-orders/{cw}/subscriber", json={"sub_code": code}).json["ok"]
    ktv = staff("technician", KTV, warehouse_id=WH)
    q("INSERT INTO stock_requests (req_no, wo_id, status) VALUES (%s,%s,'pending')", (f"YC-{tag}", wo))
    rid = q("SELECT id FROM stock_requests WHERE req_no=%s", (f"YC-{tag}",))[0]["id"]
    q("INSERT INTO stock_request_lines (request_id, product_id, quantity, issued_qty) VALUES (%s,%s,1,0)", (rid, pid))
    mat = _m(q, pid, tag)
    r = ktv.post(f"/wms/api/workorders/{wo}/complete", json={"subscriber_id": code, "materials": mat}).json
    assert not r["ok"] and f"YC-{tag}" in r["error"] and "0/1" in r["error"]
    q("UPDATE stock_requests SET status='cancelled' WHERE id=%s", (rid,))
    assert ktv.post(f"/wms/api/workorders/{wo}/complete", json={"subscriber_id": code, "materials": mat}).json["ok"]


def test_create_crm_wo_declares_subscriber_and_equipment(A, q, staff):
    """Tạo WO kinh doanh triển khai: Kinh doanh khai mã thuê bao + chọn Có / Không có thiết bị ngay khi tạo."""
    A.subscribers_wo_ensure()
    tag = uuid.uuid4().hex[:5]
    q("INSERT IGNORE INTO crm_province_codes (province_name, code) VALUES ('Hồ Chí Minh','hcm')")
    q("INSERT IGNORE INTO crm_service_groups (code, name, active) VALUES ('ll','Kênh riêng TEST',1)")
    q("INSERT IGNORE INTO customer_sites (customer_id, site_code, site_name, address, province) VALUES (%s,'S-SUB','VP','1 Lê Lợi','Hồ Chí Minh')", (CID,))
    site = q("SELECT id FROM customer_sites WHERE customer_id=%s AND site_code='S-SUB'", (CID,))[0]["id"]
    q("INSERT INTO contracts (contract_no, customer_id, status, created_by) VALUES (%s,%s,'active',1)", (f"HD-CW-{tag}", CID))
    ct = q("SELECT id FROM contracts WHERE contract_no=%s", (f"HD-CW-{tag}",))[0]["id"]
    base = {"customer_id": CID, "site_id": site, "service_type": "Kênh riêng TEST", "contract_id": ct, "account_name": f"cty{tag}"}
    mgr = staff("sales_manager", 5)
    r0 = mgr.post("/crm/api/work-orders", json=base).json
    assert not r0["ok"] and "thiết bị" in r0["error"]
    bad = mgr.post("/crm/api/work-orders", json=dict(base, has_equipment=1, sub_code="có dấu")).json
    assert not bad["ok"] and "2–30" in bad["error"]
    assert staff("coordinator", 1).post("/crm/api/work-orders", json=dict(base, has_equipment=1)).json["ok"] is False
    code = f"HCM-CW-{tag}".upper()
    r = mgr.post("/crm/api/work-orders", json=dict(base, has_equipment=0, sub_code=code)).json
    assert r["ok"] and r["sub_code"] == code, r
    assert q("SELECT has_equipment FROM crm_work_orders WHERE id=%s", (r["id"],))[0]["has_equipment"] == 0
    s = q("SELECT status, crm_wo_id FROM subscribers WHERE sub_code=%s", (code,))[0]
    assert s["status"] == "pending" and s["crm_wo_id"] == r["id"]
    assert mgr.post("/crm/api/work-orders", json=dict(base, has_equipment=1, sub_code=code)).json["ok"] is False   # trùng mã
