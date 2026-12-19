# -*- coding: utf-8 -*-
"""App nhân viên (/api/v1): đăng nhập bằng token, không lẫn với token app khách hàng."""
from conftest import ADMIN_PW


def _login(client, username="admin", pw=ADMIN_PW):
    return client.post("/api/v1/auth/login", json={"username": username, "password": pw})


def test_login_and_me(client):
    r = _login(client)
    assert r.status_code == 200 and r.json["token"]
    me = client.get("/api/v1/me", headers={"Authorization": "Bearer " + r.json["token"]})
    assert me.status_code == 200
    assert me.json["user"]["username"] == "admin"
    assert "Set-Cookie" not in me.headers     # token không cấp cookie phiên web


def test_wrong_password(client):
    assert _login(client, pw="sai-mat-khau").status_code in (400, 401, 403)


def test_bad_token(client):
    r = client.get("/api/v1/me", headers={"Authorization": "Bearer abc"})
    assert r.status_code == 401


def test_staff_token_not_valid_on_portal_api(client):
    tok = _login(client).json["token"]
    assert client.get("/portal/api/v1/me", headers={"Authorization": "Bearer " + tok}).status_code == 401
