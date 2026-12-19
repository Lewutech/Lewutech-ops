# -*- coding: utf-8 -*-
"""WO kỹ thuật tự sinh: loại dịch vụ cố định theo nhóm, KTV chỉ do quản lý kỹ thuật gán; happy call (lwt/tech/wo_flow.py)."""
import uuid

import pytest

CID, KTV, WH = 1, 4, 2


def _site(q):
    q("INSERT IGNORE INTO customer_sites (customer_id, site_code, site_name, address, province) VALUES (%s,'S-WF','VP','1 Lê Lợi','Hồ Chí Minh')", (CID,))
    return q("SELECT id FROM customer_sites WHERE customer_id=%s AND site_code='S-WF'", (CID,))[0]["id"]


def test_service_type_mapping_is_deterministic(q, A):
    A.wo_flow_ensure()
    tag = uuid.uuid4().hex[:5].upper()
    q("INSERT INTO service_types (code, name, active) VALUES (%s,'Loại đầu tiên giả',1)", (f"zz{tag}".lower(),))
    q("INSERT INTO crm_service_groups (code, name, active) VALUES (%s,%s,1)", (f"FT{tag}", f"FTTH Doanh nghiệp {tag}"))
    with A.app.test_request_context():
        c = A.get_db(); cur = c.cursor(dictionary=True)
        sid = A.tech_service_type_for(cur, f"FTTH Doanh nghiệp {tag}")
        again = A.tech_service_type_for(cur, f"FTTH Doanh nghiệp {tag}")
        c.commit(); cur.close(); c.close()
    st = q("SELECT code, name FROM service_types WHERE id=%s", (sid,))[0]
    assert st == {"code": f"ft{tag}".lower(), "name": f"FTTH Doanh nghiệp {tag}"} and again == sid
    assert q("SELECT tech_service_type_id FROM crm_service_groups WHERE code=%s", (f"FT{tag}",))[0]["tech_service_type_id"] == sid


def test_crm_wo_creates_tech_wo_same_type_and_sales_cannot_assign(q, A, staff):
    A.wo_flow_ensure()
    site = _site(q)
    q("INSERT IGNORE INTO service_types (code, name, active) VALUES ('khaosat','Khảo sát',1)")
    q("INSERT IGNORE INTO crm_service_groups (code, name, active) VALUES ('KHAOSAT','Khảo sát',1)")
    ks = q("SELECT id FROM service_types WHERE code='khaosat'")[0]["id"]
    sales = staff("sales", 2)
    r = sales.post("/crm/api/work-orders", json={"customer_id": CID, "site_id": site, "service_type": "Khảo sát",
                                                 "technician_user_id": KTV, "team_leader_user_id": KTV}).json
    assert r["ok"], r
    w = q("SELECT w.service_type_id, w.technician_user_id FROM work_orders w JOIN crm_work_orders c ON w.crm_wo_id=c.id WHERE c.id=%s", (r["id"],))[0]
    assert w == {"service_type_id": ks, "technician_user_id": None}
    assert q("SELECT technician_user_id FROM crm_work_orders WHERE id=%s", (r["id"],))[0]["technician_user_id"] is None
    # quản lý kỹ thuật tạo → KTV vào luôn WO kỹ thuật
    r2 = staff("admin", 1).post("/crm/api/work-orders", json={"customer_id": CID, "site_id": site, "service_type": "Khảo sát",
                                                              "technician_user_id": KTV}).json
    assert q("SELECT technician_user_id FROM work_orders WHERE crm_wo_id=%s", (r2["id"],))[0]["technician_user_id"] == KTV
    # Kinh doanh không gán được KTV bên kỹ thuật
    wid = q("SELECT id FROM work_orders WHERE crm_wo_id=%s", (r["id"],))[0]["id"]
    assert staff("sales_manager", 5).put(f"/wms/api/workorders/{wid}/assign", json={"technician_user_id": KTV}).status_code == 403


def test_repair_existing_mismatched_tech_wo(q, A):
    A.wo_flow_ensure()
    tag = uuid.uuid4().hex[:5]
    wrong = q("SELECT id FROM service_types WHERE code='suco'")
    q("INSERT IGNORE INTO service_types (code, name, active) VALUES ('khaosat','Khảo sát',1)")
    wrong = q("SELECT id FROM service_types WHERE code<>'khaosat' AND code<>'suco' ORDER BY id LIMIT 1") or wrong
    q("INSERT INTO crm_work_orders (wo_code, customer_id, service_type, created_by) VALUES (%s,%s,'Khảo sát',1)", (f"KD-R-{tag}", CID))
    cw = q("SELECT id FROM crm_work_orders WHERE wo_code=%s", (f"KD-R-{tag}",))[0]["id"]
    q("INSERT INTO work_orders (wo_code, service_type_id, customer_name, status, crm_wo_id) VALUES (%s,%s,'KH','pending',%s)",
      (f"WO-R-{tag}", wrong[0]["id"], cw))
    from lwt.tech import wo_flow
    with A.app.test_request_context():
        c = A.get_db(); cur = c.cursor(dictionary=True)
        n = wo_flow.repair_service_types(cur); c.commit(); cur.close(); c.close()
    assert n >= 1
    assert q("SELECT st.code FROM work_orders w JOIN service_types st ON w.service_type_id=st.id WHERE w.wo_code=%s", (f"WO-R-{tag}",))[0]["code"] == "khaosat"


@pytest.fixture
def inc_wo(q, A):
    A.ticket_ext_ensure(); A.wo_flow_ensure()
    st = q("SELECT id FROM service_types WHERE code='suco'")[0]["id"]
    tag = uuid.uuid4().hex[:6]
    q("INSERT INTO tickets (ticket_no, customer_id, title, description, created_by, status) VALUES (%s,%s,'Mất mạng','x',1,'in_progress')",
      (f"TK-HC-{tag}", CID))
    tid = q("SELECT id FROM tickets WHERE ticket_no=%s", (f"TK-HC-{tag}",))[0]["id"]
    q("""INSERT INTO work_orders (wo_code, service_type_id, customer_name, technician_user_id, status, ticket_id)
         VALUES (%s,%s,'KH',%s,'in_progress',%s)""", (f"WO-HC-{tag}", st, KTV, tid))
    wid = q("SELECT id FROM work_orders WHERE wo_code=%s", (f"WO-HC-{tag}",))[0]["id"]
    q("INSERT INTO wo_attachments (wo_id, kind, file_path, original_name) VALUES (%s,'photo','x.jpg','x.jpg')", (wid,))
    return {"wo": wid, "ticket": tid}


def _complete(staff, w):
    r = staff("technician", KTV, warehouse_id=WH).post(f"/wms/api/workorders/{w}/incident-complete", json={"result": "Khởi động lại ONT"}).json
    assert r["ok"], r


def test_incident_needs_happy_call_kpi_unchanged_and_ticket_closed(q, staff, inc_wo):
    _complete(staff, inc_wo["wo"])
    w = q("SELECT status, completed_at, happy_call_status, closed_at FROM work_orders WHERE id=%s", (inc_wo["wo"],))[0]
    assert w["status"] == "completed" and w["completed_at"] and w["happy_call_status"] == "pending" and w["closed_at"] is None
    assert q("SELECT status FROM tickets WHERE id=%s", (inc_wo["ticket"],))[0]["status"] == "resolved"
    # KTV không gọi được; trang chi tiết có nút cho người khác
    assert staff("technician", KTV).post(f"/tech/api/happy-calls/{inc_wo['wo']}", json={"outcome": "reached"}).status_code == 403
    noc = staff("noc", 3)
    assert "📞 Happy call" in noc.get(f"/wms/workorders/{inc_wo['wo']}").get_data(as_text=True)
    assert noc.post(f"/tech/api/happy-calls/{inc_wo['wo']}", json={"outcome": "reached", "satisfaction": 0}).json["ok"] is False
    r = noc.post(f"/tech/api/happy-calls/{inc_wo['wo']}", json={"outcome": "reached", "satisfaction": 5, "service_ok": 1,
                                                                "on_time": 1, "tech_attitude": 1, "note": "Khách ok"}).json
    assert r["ok"] and r["closed"] and r["satisfied"] and r["ticket_status"] == "closed"
    w = q("SELECT status, completed_at, happy_call_status, happy_call_result, closed_at FROM work_orders WHERE id=%s", (inc_wo["wo"],))[0]
    assert w["status"] == "completed" and w["happy_call_status"] == "done" and w["happy_call_result"] == "satisfied" and w["closed_at"]
    t = q("SELECT status, csat_score FROM tickets WHERE id=%s", (inc_wo["ticket"],))[0]
    assert t == {"status": "closed", "csat_score": 5}
    assert noc.post(f"/tech/api/happy-calls/{inc_wo['wo']}", json={"outcome": "reached"}).json["ok"] is False   # đã đóng


def test_unsatisfied_reopens_ticket(q, staff, inc_wo):
    _complete(staff, inc_wo["wo"])
    r = staff("coordinator", 3).post(f"/tech/api/happy-calls/{inc_wo['wo']}", json={
        "outcome": "reached", "satisfaction": 2, "service_ok": 0, "note": "Vẫn chập chờn"}).json
    assert r["ok"] and r["satisfied"] is False and r["ticket_status"] == "in_progress"
    assert q("SELECT happy_call_result FROM work_orders WHERE id=%s", (inc_wo["wo"],))[0]["happy_call_result"] == "unsatisfied"


def test_unreachable_needs_three_attempts_and_manager(q, staff, inc_wo):
    _complete(staff, inc_wo["wo"])
    noc, tl = staff("noc", 3), staff("team_leader", 3)
    url = f"/tech/api/happy-calls/{inc_wo['wo']}"
    assert tl.post(url, json={"close_unreachable": True, "note": "Không gọi được"}).json["ok"] is False   # chưa đủ 3 lần
    for o in ("no_answer", "busy", "no_answer"):
        r = noc.post(url, json={"outcome": o}).json
        assert r["ok"] and not r["closed"]
    assert q("SELECT happy_call_status FROM work_orders WHERE id=%s", (inc_wo["wo"],))[0]["happy_call_status"] == "pending"
    assert noc.post(url, json={"close_unreachable": True, "note": "Không gọi được"}).status_code == 403
    assert tl.post(url, json={"close_unreachable": True, "note": "Gọi 3 lần không nghe"}).json["closed"]
    w = q("SELECT happy_call_status, closed_at FROM work_orders WHERE id=%s", (inc_wo["wo"],))[0]
    assert w["happy_call_status"] == "unreachable" and w["closed_at"]


def test_pages(q, A, staff, inc_wo):
    _complete(staff, inc_wo["wo"])
    code = q("SELECT wo_code FROM work_orders WHERE id=%s", (inc_wo["wo"],))[0]["wo_code"]
    adm = staff("admin", 1)
    assert code in adm.get("/tech/happy-calls").get_data(as_text=True)
    assert code in adm.get("/tech/happy-calls?kind=incident").get_data(as_text=True)
    assert code in adm.get("/wms/workorders?status=happy_call").get_data(as_text=True)
    assert staff("technician", KTV).get("/tech/happy-calls").status_code == 302
    assert adm.get("/crm/service-groups").status_code == 200
    # nghiệm thu WO triển khai cũng chuyển chờ happy call
    q("INSERT INTO work_orders (wo_code, service_type_id, customer_name, status) VALUES (%s,%s,'KH','completed')",
      (f"WO-D-{uuid.uuid4().hex[:6]}", q("SELECT id FROM service_types WHERE code='khaosat'")[0]["id"]))
    wid = q("SELECT MAX(id) AS id FROM work_orders")[0]["id"]
    with A.app.test_request_context():
        c = A.get_db(); cur = c.cursor(dictionary=True)
        A.happy_call_require(cur, wid); c.commit(); cur.close(); c.close()
    assert q("SELECT happy_call_status FROM work_orders WHERE id=%s", (wid,))[0]["happy_call_status"] == "pending"
