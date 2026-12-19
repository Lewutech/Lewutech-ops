# -*- coding: utf-8 -*-
"""Portal khách hàng trên web (/portal) và màn hình xử lý của nhân viên."""
import io
import re

import pytest


def csrf(cl, url):
    m = re.search(r'name="_csrf" value="([^"]+)"', cl.get(url).get_data(as_text=True))
    assert m, url
    return m.group(1)


def register(cl, email, name="Khách Web", pw="abc12345"):
    t = csrf(cl, "/portal/register")
    return cl.post("/portal/register", data={"_csrf": t, "email": email, "full_name": name, "company": "Cty Thử",
                                             "password": pw, "password2": pw, "agree": "1"})


@pytest.fixture
def cust(A, client):
    """Khách hàng đã đăng ký + đăng nhập (chưa cấu hình SMTP → vào thẳng)."""
    import uuid
    email = f"web-{uuid.uuid4().hex[:8]}@example.com"
    r = register(client, email)
    assert r.status_code == 302 and r.headers["Location"].endswith("/portal")
    client.email = email
    return client


def test_landing_and_csrf(client):
    assert client.get("/portal").status_code == 200
    assert client.post("/portal/register", data={"email": "x@y.vn"}).status_code == 400


def test_register_validation(client, cust):
    t = csrf(client, "/portal/register")
    dup = client.post("/portal/register", data={"_csrf": t, "email": cust.email.upper(), "full_name": "X",
                                                 "password": "abc12345", "password2": "abc12345", "agree": "1"})
    assert "đã được đăng ký" in dup.get_data(as_text=True)
    weak = client.post("/portal/register", data={"_csrf": t, "email": "weak@x.vn", "full_name": "X",
                                                  "password": "short", "password2": "short", "agree": "1"})
    assert "tối thiểu 8" in weak.get_data(as_text=True)


def test_request_flow_and_privacy(A, q, cust, staff):
    t = csrf(cust, "/portal/requests/new?type=purchase")
    r = cust.post("/portal/requests/new", content_type="multipart/form-data", data={
        "_csrf": t, "type": "purchase", "service": "Internet", "subject": "Lắp mạng", "content": "20 người",
        "attachment": (io.BytesIO(b"%PDF-1.4 x"), "yc.pdf")})
    assert r.status_code == 302
    rid = int(r.headers["Location"].rsplit("/", 1)[1])
    assert cust.get(f"/portal/requests/{rid}/attachment").status_code == 200
    bad = cust.post("/portal/requests/new", content_type="multipart/form-data", data={
        "_csrf": t, "type": "feedback", "subject": "x", "content": "y", "attachment": (io.BytesIO(b"MZ"), "a.exe")})
    assert "PDF, ảnh" in bad.get_data(as_text=True)

    other = A.app.test_client()
    register(other, "other-" + cust.email)
    assert other.get(f"/portal/requests/{rid}").status_code == 404
    assert other.get(f"/portal/requests/{rid}/attachment").status_code == 404

    s = staff("sales_manager", 5)
    assert s.get("/crm/portal-requests").status_code == 200
    j = s.post(f"/crm/api/portal-requests/{rid}/convert", json={"to": "lead"}).json
    assert j["ok"] and j["customer_id"]
    assert q("SELECT full_name FROM contacts WHERE customer_id=%s", (j["customer_id"],))[0]["full_name"] == "Khách Web"
    assert s.post(f"/crm/api/portal-requests/{rid}", json={"status": "done", "reply": "Đã xong"}).json["ok"]
    t = csrf(cust, f"/portal/requests/{rid}")
    cust.post(f"/portal/requests/{rid}", data={"_csrf": t, "rating": "5", "rating_comment": "Tốt"})
    row = q("SELECT rating, status, staff_reply FROM portal_requests WHERE id=%s", (rid,))[0]
    assert (row["rating"], row["status"], row["staff_reply"]) == (5, "done", "Đã xong")


def test_incident_creates_ticket_when_linked(q, cust):
    q("UPDATE portal_users SET customer_id=1 WHERE email=%s", (cust.email,))
    t = csrf(cust, "/portal/requests/new?type=incident")
    r = cust.post("/portal/requests/new", data={"_csrf": t, "type": "incident", "subject": "Mất mạng", "content": "Từ 8h"})
    rid = int(r.headers["Location"].rsplit("/", 1)[1])
    row = q("""SELECT r.status, t.status AS tstatus, t.channel, t.created_by FROM portal_requests r
        JOIN tickets t ON t.id=r.ticket_id WHERE r.id=%s""", (rid,))[0]
    # created_by bắt buộc trên CSDL thật → ghi cho Sales phụ trách KH (user 2 trong dữ liệu mẫu)
    assert row == {"status": "processing", "tstatus": "open", "channel": "portal", "created_by": 2}
    assert cust.get("/portal/tickets").status_code == 200
    assert cust.get("/portal/contracts").status_code == 200


def test_login_lockout(A, client):
    register(A.app.test_client(), "lock@example.com")
    t = csrf(client, "/portal/login")
    for _ in range(5):
        client.post("/portal/login", data={"_csrf": t, "email": "lock@example.com", "password": "sai"})
    r = client.post("/portal/login", data={"_csrf": t, "email": "lock@example.com", "password": "abc12345"})
    assert "quá nhiều lần" in r.get_data(as_text=True)


def test_profile_update_and_password_change(A, cust):
    t = csrf(cust, "/portal/profile")
    r = cust.post("/portal/profile", data={"_csrf": t, "full_name": "Tên Mới", "phone": "0909",
                                           "current_password": "abc12345", "new_password": "xyz12345"})
    assert r.status_code == 302
    assert "Tên Mới" in cust.get("/portal/profile").get_data(as_text=True)


def test_portal_host_guard(A, client, monkeypatch):
    monkeypatch.setenv("WMS_PORTAL_HOSTS", "cskh.example.vn")
    h = {"Host": "cskh.example.vn"}
    r = client.get("/", headers=h)
    assert r.status_code == 302 and r.headers["Location"].endswith("/portal")
    for u in ("/wms/login", "/home", "/crm/customers", "/api/v1/me"):
        assert client.get(u, headers=h).status_code == 404, u
    assert client.get("/portal", headers=h).status_code == 200
    assert client.get("/portal/api/v1/config", headers=h).status_code == 200
