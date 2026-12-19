# -*- coding: utf-8 -*-
"""Thuê bao khách hàng + chặn / mở (lwt/crm/subscribers.py)."""
import uuid

CID = 1


def _svc(q, code, name):
    q("INSERT IGNORE INTO service_types (code, name, active) VALUES (%s,%s,1)", (code, name))
    return q("SELECT id FROM service_types WHERE code=%s", (code,))[0]["id"]


def _crm_wo(q, tag, svc="trienkhai", accepted=True, billing="monthly", status="completed"):
    """WO kinh doanh + WO kỹ thuật đi kèm (loại `svc`), nghiệm thu hay chưa."""
    q("""INSERT INTO quotations (code, customer_id, created_by) VALUES (%s,%s,1)""", (f"BG-{tag}", CID))
    qid = q("SELECT id FROM quotations WHERE code=%s", (f"BG-{tag}",))[0]["id"]
    q("""INSERT INTO quotation_items (quotation_id, service_name, unit_price, quantity, discount_pct, vat_rate, billing_type,
            leasedline_bw_domestic, leasedline_bw_intl, leasedline_install_address)
         VALUES (%s,'Leased line Internet',5000000,1,10,10,%s,'100 Mbps','10 Mbps','118 Phan Huy Ích, Tân Bình')""", (qid, billing))
    qi = q("SELECT MAX(id) AS id FROM quotation_items")[0]["id"]
    q("""INSERT INTO crm_work_orders (wo_code, customer_id, quote_item_id, account_code, status, completed_at, created_by, service_type)
         VALUES (%s,%s,%s,%s,%s,NOW(),1,%s)""", (f"KD-{tag}", CID, qi, f"hcm_ll_{tag}", status,
                                                 "Khảo sát" if svc == "khaosat" else "Triển khai"))
    wid = q("SELECT id FROM crm_work_orders WHERE wo_code=%s", (f"KD-{tag}",))[0]["id"]
    st = _svc(q, svc, "Khảo sát" if svc == "khaosat" else "Triển khai")
    q("""INSERT INTO work_orders (wo_code, service_type_id, customer_name, status, crm_wo_id, nghiem_thu_at)
         VALUES (%s,%s,'KH',%s,%s,%s)""", (f"WO-{tag}", st, "completed" if accepted else "in_progress", wid,
                                          "2026-11-20 09:00:00" if accepted else None))
    return wid


def test_auto_create_only_accepted_monthly_services(q, staff):
    tag = uuid.uuid4().hex[:6]
    wid = _crm_wo(q, tag)
    survey = _crm_wo(q, tag + "s", svc="khaosat")              # khảo sát (đã trả kết quả) → không tạo
    pending = _crm_wo(q, tag + "p", accepted=False)            # chưa nghiệm thu → không tạo
    onetime = _crm_wo(q, tag + "o", billing="one_time")        # không tính cước tháng → không tạo
    prepaid = _crm_wo(q, tag + "t", billing="prepaid")         # trả trước → không tạo
    adm = staff("admin", 1)
    html = adm.get(f"/crm/customers/{CID}").get_data(as_text=True)
    assert f"hcm_ll_{tag}" in html and "Thuê bao (" in html
    s = q("SELECT * FROM subscribers WHERE crm_wo_id=%s", (wid,))[0]
    assert s["status"] == "active" and s["bw_domestic"] == "100 Mbps" and float(s["monthly_fee"]) == 4500000
    assert str(s["activated_at"]) == "2026-11-20"              # ngày đấu nối = ngày nghiệm thu
    assert s["sub_code"].startswith("TB-") and "Phan Huy Ích" in s["install_address"]
    for w in (survey, pending, onetime, prepaid):
        assert not q("SELECT id FROM subscribers WHERE crm_wo_id=%s", (w,))
    adm.get("/crm/subscribers")                                 # chạy lại không tạo trùng
    assert len(q("SELECT id FROM subscribers WHERE crm_wo_id=%s", (wid,))) == 1
    # nghiệm thu WO đang chờ → lần mở sau mới tạo thuê bao
    q("UPDATE work_orders SET nghiem_thu_at='2026-12-01 10:00:00' WHERE crm_wo_id=%s", (pending,))
    adm.get("/crm/subscribers")
    assert str(q("SELECT activated_at FROM subscribers WHERE crm_wo_id=%s", (pending,))[0]["activated_at"]) == "2026-12-01"
    page = adm.get(f"/crm/subscribers/{s['id']}").get_data(as_text=True)
    assert s["sub_code"] in page and "Chặn 1 chiều" in page and "Thông tin liên hệ khảo sát" in page


def test_cleanup_old_rule_subscribers(q, A, staff):
    """Thuê bao tạo theo quy tắc cũ từ WO khảo sát được dọn; thuê bao đúng thì sửa ngày đấu nối."""
    tag = uuid.uuid4().hex[:6]
    survey = _crm_wo(q, tag + "s", svc="khaosat")
    good = _crm_wo(q, tag + "g")
    for w, code in ((survey, f"TB-OLD-{tag}S"), (good, f"TB-OLD-{tag}G")):
        q("""INSERT INTO subscribers (sub_code, customer_id, crm_wo_id, service_name, monthly_fee, activated_at, status)
             VALUES (%s,%s,%s,'Khảo sát',0,'2026-11-25','active')""", (code, CID, w))
        sid = q("SELECT id FROM subscribers WHERE sub_code=%s", (code,))[0]["id"]
        q("""INSERT INTO subscriber_events (subscriber_id, action, to_status, reason)
             VALUES (%s,'create','active','Tạo tự động từ WO kinh doanh đã hoàn tất')""", (sid,))
    with A.app.test_request_context():
        c = A.get_db(); cur = c.cursor(dictionary=True)
        removed, fixed = A.subscribers_cleanup(cur); c.commit(); cur.close(); c.close()
    assert removed >= 1 and fixed >= 1
    assert not q("SELECT id FROM subscribers WHERE crm_wo_id=%s", (survey,))
    assert str(q("SELECT activated_at FROM subscribers WHERE crm_wo_id=%s", (good,))[0]["activated_at"]) == "2026-11-20"


def test_block_unblock_terminate_with_history(q, staff):
    adm, acc, sales = staff("admin", 1), staff("accountant", 1), staff("sales", 2)
    r = adm.post("/crm/api/subscribers", json={"customer_id": CID, "service_name": "FTTH", "account": "hcm_ftth_t1"}).json
    assert r["ok"], r
    sid = r["id"]
    assert acc.post(f"/crm/api/subscribers/{sid}/status", json={"action": "block_1", "reason": ""}).json["ok"] is False
    r = acc.post(f"/crm/api/subscribers/{sid}/status", json={"action": "block_1", "reason": "Nợ cước quá hạn"}).json
    assert r["ok"] and r["status"] == "blocked_1"
    assert acc.post(f"/crm/api/subscribers/{sid}/status", json={"action": "block_1", "reason": "lại"}).json["ok"] is False
    assert acc.post(f"/crm/api/subscribers/{sid}/status", json={"action": "block_2", "reason": "Quá 60 ngày"}).json["status"] == "blocked_2"
    assert sales.post(f"/crm/api/subscribers/{sid}/status", json={"action": "unblock", "reason": "đã trả"}).status_code == 403
    assert acc.post(f"/crm/api/subscribers/{sid}/status", json={"action": "terminate", "reason": "x khách"}).status_code == 403
    assert acc.post(f"/crm/api/subscribers/{sid}/status", json={"action": "unblock", "reason": "Đã thanh toán"}).json["status"] == "active"
    assert adm.post(f"/crm/api/subscribers/{sid}/status", json={"action": "terminate", "reason": "Khách hủy dịch vụ"}).json["ok"]
    s = q("SELECT status, terminated_at FROM subscribers WHERE id=%s", (sid,))[0]
    assert s["status"] == "terminated" and s["terminated_at"]
    ev = [e["action"] for e in q("SELECT action FROM subscriber_events WHERE subscriber_id=%s ORDER BY id", (sid,))]
    assert ev == ["create", "block_1", "block_2", "unblock", "terminate"]
    page = adm.get(f"/crm/subscribers/{sid}").get_data(as_text=True)
    assert "Nợ cước quá hạn" in page and "Đã thanh lý" in page


def test_edit_permissions(q, staff):
    adm = staff("admin", 1)
    sid = adm.post("/crm/api/subscribers", json={"customer_id": CID, "service_name": "MPLS"}).json["id"]
    r = adm.put(f"/crm/api/subscribers/{sid}", json={"bw_domestic": "200 Mbps", "monthly_fee": "3.000.000".replace(".", ""),
                                                      "technology": "GPON", "activated_at": "2026-11-01"}).json
    assert r["ok"], r
    # KTV / NOC chỉ sửa thông số kỹ thuật, không sửa được cước
    noc = staff("noc", 4)
    assert noc.put(f"/crm/api/subscribers/{sid}", json={"infra_port": "0/1/7", "monthly_fee": 1, "service_name": "X"}).json["ok"]
    s = q("SELECT * FROM subscribers WHERE id=%s", (sid,))[0]
    assert s["infra_port"] == "0/1/7" and float(s["monthly_fee"]) == 3000000 and s["service_name"] == "MPLS"
    assert str(s["activated_at"]) == "2026-11-01" and s["bw_domestic"] == "200 Mbps"
    assert q("SELECT COUNT(*) AS n FROM subscriber_events WHERE subscriber_id=%s AND action='update'", (sid,))[0]["n"] == 2
    # Hợp đồng của khách khác bị từ chối
    q("INSERT INTO customers (code, name, status) VALUES ('KH-OTHER-SUB','KH khác','active')")
    oc = q("SELECT id FROM customers WHERE code='KH-OTHER-SUB'")[0]["id"]
    q("INSERT INTO contracts (contract_no, customer_id, created_by) VALUES ('HD-OTHER-SUB',%s,1)", (oc,))
    ocid = q("SELECT id FROM contracts WHERE contract_no='HD-OTHER-SUB'")[0]["id"]
    assert adm.put(f"/crm/api/subscribers/{sid}", json={"contract_id": ocid}).json["ok"] is False


def test_list_filter_export_and_sales_scope(q, staff):
    adm = staff("admin", 1)
    assert adm.get("/crm/subscribers?status=blocked").status_code == 200
    html = adm.get("/crm/subscribers?q=MPLS&status=").get_data(as_text=True)
    assert "MPLS" in html
    assert adm.get("/crm/api/subscribers/export?status=").status_code == 200
    owner = q("SELECT sales_user_id FROM customers WHERE id=%s", (CID,))[0]["sales_user_id"]
    other = 5 if owner != 5 else 3
    sid = q("SELECT MAX(id) AS id FROM subscribers WHERE customer_id=%s", (CID,))[0]["id"]
    r = staff("sales", other).get(f"/crm/subscribers/{sid}")
    assert r.status_code == 302                                 # sales không phụ trách KH → không xem được
    lst = staff("sales", other).get("/crm/subscribers?q=MPLS&status=").get_data(as_text=True)
    assert f"/crm/subscribers/{sid}'" not in lst
