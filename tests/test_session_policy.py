# -*- coding: utf-8 -*-
"""Thời gian tự đăng xuất cấu hình được (lwt/system/session_policy.py)."""
import time

import pytest

from conftest import ADMIN_PW


@pytest.fixture(autouse=True)
def _reset(staff):
    yield
    staff("admin", 1).post("/wms/api/site/session", json={"web": "", "mobile": ""})


def test_default_and_validation(A, staff):
    s = staff("admin", 1)
    assert A.session_idle_web() == 300                      # mặc định (không có WMS_IDLE_TIMEOUT)
    assert s.post("/wms/api/site/session", json={"web": 0}).status_code == 400
    assert s.post("/wms/api/site/session", json={"web": "abc"}).status_code == 400
    assert s.post("/wms/api/site/session", json={"mobile": 99999}).status_code == 400
    assert staff("sales", 2).post("/wms/api/site/session", json={"web": 60}).status_code == 403
    h = s.get("/wms/settings?tab=session").get_data(as_text=True)
    assert "Tự đăng xuất khi không thao tác" in h


def test_web_timeout_applies(A, staff):
    s = staff("admin", 1)
    j = s.post("/wms/api/site/session", json={"web": 60, "mobile": ""}).json
    assert j == {"ok": True, "web_min": 60, "mobile_min": 60}   # app trống → theo web
    assert "LW_IDLE_SECONDS=3600" in s.get("/home").get_data(as_text=True)
    # 30 phút không thao tác: vẫn trong hạn
    cl = staff("admin", 1)
    with cl.session_transaction() as ss: ss["_la"] = time.time() - 1800
    assert cl.get("/home").status_code == 200
    # 61 phút: hết phiên, thông báo đúng số phút
    with cl.session_transaction() as ss: ss["_la"] = time.time() - 3660
    r = cl.get("/home")
    assert r.status_code == 302 and "expired=1" in r.headers["Location"]
    assert "60 phút" in cl.get("/wms/login?expired=1").get_data(as_text=True)


def test_mobile_zero_disables_idle(A, client, staff):
    staff("admin", 1).post("/wms/api/site/session", json={"web": 5, "mobile": 0})
    tok = client.post("/api/v1/auth/login", json={"username": "admin", "password": ADMIN_PW}).json
    assert tok["idle_timeout"] == 0
    h = {"Authorization": "Bearer " + tok["token"]}
    c = A.get_db(); cur = c.cursor()
    cur.execute("UPDATE mobile_activity SET last_at=last_at-86400"); c.commit(); cur.close(); c.close()
    assert client.get("/api/v1/me", headers=h).status_code == 200   # 1 ngày không thao tác vẫn dùng được
