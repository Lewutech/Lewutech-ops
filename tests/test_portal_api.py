# -*- coding: utf-8 -*-
"""API app khách hàng (/portal/api/v1)."""
import io
import uuid

import pytest

P = "/portal/api/v1"


def bearer(tok):
    return {"Authorization": "Bearer " + tok}


@pytest.fixture
def acct(client):
    email = f"app-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(P + "/auth/register", json={"email": email, "full_name": "Khách App", "password": "abc12345", "agree": True},
                    headers={"X-Real-IP": "10.0.0." + str(uuid.uuid4().int % 250)})
    assert r.status_code == 200 and r.json["verify"] is False
    return {"email": email, "token": r.json["token"], "user": r.json["user"]}


def test_config(client):
    j = client.get(P + "/config").json
    assert [x["code"] for x in j["request_types"]] == ["purchase", "trial", "incident", "complaint", "feedback"]
    assert j["strings"]["req.type.purchase"] and j["brand"]["company_short"]
    assert client.get(P + "/config", headers={"X-Lang": "en"}).json["request_types"][0]["label"] == "Order a service"


def test_register_requires_agree(client):
    r = client.post(P + "/auth/register", json={"email": "noagree@x.vn", "full_name": "X", "password": "abc12345"})
    assert r.status_code == 400 and not r.json["ok"]


def test_user_payload_has_no_secrets(acct):
    assert set(acct["user"]) >= {"id", "email", "full_name"}
    assert not {"password_hash", "verify_token", "reset_token"} & set(acct["user"])


def test_auth_errors(client):
    assert client.get(P + "/me").status_code == 401
    assert client.get(P + "/me", headers=bearer("xyz")).json["code"] == "auth"
    r = client.post(P + "/auth/login", json={"email": "khong-co@x.vn", "password": "x"}, headers={"X-Real-IP": "10.9.9.1"})
    assert r.status_code == 401 and r.json["code"] == "invalid"


def test_portal_token_not_valid_on_staff_api(client, acct):
    assert client.get("/api/v1/me", headers=bearer(acct["token"])).status_code == 401


def test_requests_flow(A, client, acct, staff, monkeypatch):
    h = bearer(acct["token"])
    r = client.post(P + "/requests", headers=h, content_type="multipart/form-data",
                    data={"type": "purchase", "subject": "Lắp mạng", "content": "x", "attachment": (io.BytesIO(b"%PDF-1.4"), "yc.pdf")})
    rid = r.json["id"]
    assert r.json["code"].startswith("YC-")
    assert client.post(P + "/requests", headers=h, json={"type": "feedback", "subject": ""}).status_code == 400
    items = client.get(P + "/requests", headers=h).json["items"]
    assert [x["id"] for x in items] == [rid]
    d = client.get(P + f"/requests/{rid}", headers=h).json["item"]
    assert client.get(d["attachment_url"]).status_code == 200
    assert client.get(d["attachment_url"].split("?")[0] + "?s=gia-mao").status_code == 403
    assert client.post(P + f"/requests/{rid}/rating", headers=h, json={"rating": 5}).status_code == 400   # chưa xử lý xong

    sent = []
    monkeypatch.setitem(A.__dict__, "PORTAL_PUSH", lambda *a: sent.append(a))
    assert staff("sales_manager", 5).post(f"/crm/api/portal-requests/{rid}", json={"status": "done", "reply": "Xong"}).json["ok"]
    assert sent and sent[0][0] == acct["user"]["id"] and sent[0][3] == f"/requests/{rid}"
    assert client.post(P + f"/requests/{rid}/rating", headers=h, json={"rating": 4}).json["item"]["rating"] == 4


def test_other_customer_cannot_read(client, acct):
    h = bearer(acct["token"])
    rid = client.post(P + "/requests", headers=h, json={"type": "feedback", "subject": "Góp ý", "content": "x"}).json["id"]
    r2 = client.post(P + "/auth/register", json={"email": f"o-{uuid.uuid4().hex[:6]}@x.vn", "full_name": "Khác", "password": "abc12345", "agree": True},
                     headers={"X-Real-IP": "10.1.1.1"})
    assert client.get(P + f"/requests/{rid}", headers=bearer(r2.json["token"])).status_code == 404


def test_password_change_rotates_tokens(client, acct):
    h = bearer(acct["token"])
    assert client.post(P + "/me/password", headers=h, json={"current_password": "sai", "new_password": "xyz12345"}).status_code == 400
    new = client.post(P + "/me/password", headers=h, json={"current_password": "abc12345", "new_password": "xyz12345"}).json["token"]
    assert client.get(P + "/me", headers=h).status_code == 401
    assert client.get(P + "/me", headers=bearer(new)).status_code == 200


def test_push_register_and_logout(client, q, acct):
    h = bearer(acct["token"])
    assert client.post(P + "/push/register", headers=h, json={"token": "fcm-" + acct["email"], "platform": "android"}).json["ok"]
    assert q("SELECT COUNT(*) n FROM portal_push_tokens WHERE token=%s", ("fcm-" + acct["email"],))[0]["n"] == 1
    client.post(P + "/auth/logout", headers=h, json={"push_token": "fcm-" + acct["email"]})
    assert client.get(P + "/me", headers=h).status_code == 401
    assert q("SELECT COUNT(*) n FROM portal_push_tokens WHERE token=%s", ("fcm-" + acct["email"],))[0]["n"] == 0


def test_rate_limit(client):
    h = {"X-Real-IP": "10.200.0.1"}
    codes = [client.post(P + "/auth/forgot", json={"email": "z@x.vn"}, headers=h).status_code for _ in range(6)]
    assert codes[:5] == [200] * 5 and codes[5] == 429


def test_apk_publish(staff, client):
    s = staff("admin", 1)
    assert s.post("/wms/api/portal-app", content_type="multipart/form-data",
                  data={"file": (io.BytesIO(b"hello"), "x.apk")}).status_code == 400
    r = s.post("/wms/api/portal-app", content_type="multipart/form-data",
               data={"file": (io.BytesIO(b"PK\x03\x04" + b"0" * 100), "LewuTech-CSKH-1.2.3-b9.apk")})
    assert r.json["apk"]["version"] == "1.2.3 (build 9)"
    assert client.get("/portal/app/android.apk").status_code == 200
    assert "Tải app Android" in client.get("/portal").get_data(as_text=True)
    assert staff("sales", 2).delete("/wms/api/portal-app").status_code == 403
    assert s.delete("/wms/api/portal-app").json["ok"]
    assert client.get("/portal/app/android.apk").status_code == 404
