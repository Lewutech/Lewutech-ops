# -*- coding: utf-8 -*-
"""Cấu hình chung › Thông báo đẩy (lwt/system/push_admin.py) + đẩy tin nhắn chat."""
import io
import json
import os
import stat
import time


def test_push_tab_admin_only(staff):
    html = staff("admin", 1).get("/wms/settings?tab=push").data.decode("utf-8")
    assert "Thông báo đẩy" in html and "File khóa service account" in html and "vn.lewutech.cskh" in html
    assert "private_key" not in html
    assert staff("sales", 2).post("/wms/api/site/push/reload").status_code == 403
    assert staff("warehouse_central", 3).post("/wms/api/site/push/test", json={"user_id": 1}).status_code == 403


def test_upload_credentials_validates_and_secures(staff, A, tmp_path, monkeypatch):
    path = tmp_path / "fsa.json"
    monkeypatch.setenv("WMS_FIREBASE_CREDENTIALS", str(path))
    adm = staff("admin", 1)
    bad = adm.post("/wms/api/site/push/credentials", data={"file": (io.BytesIO(b'{"type":"x"}'), "a.json")}, content_type="multipart/form-data")
    assert bad.status_code == 400 and not path.exists()
    fake = {"type": "service_account", "project_id": "demo-proj", "private_key_id": "k", "client_email": "svc@demo-proj.iam.gserviceaccount.com",
            "private_key": "-----BEGIN PRIVATE KEY-----\nnot-a-real-key\n-----END PRIVATE KEY-----\n", "client_id": "1",
            "token_uri": "https://oauth2.googleapis.com/token"}
    r = adm.post("/wms/api/site/push/credentials", data={"file": (io.BytesIO(json.dumps(fake).encode()), "sa.json")},
                 content_type="multipart/form-data").json
    assert r["project_id"] == "demo-proj" and "private_key" not in json.dumps(r)
    assert path.exists() and stat.S_IMODE(os.stat(path).st_mode) == 0o600
    html = adm.get("/wms/settings?tab=push").data.decode("utf-8")
    assert "demo-proj" in html and "not-a-real-key" not in html
    A.fcm_reload()   # trả trạng thái về như cũ cho test khác


def test_settings_and_chat_push(staff, A, monkeypatch):
    adm = staff("admin", 1)
    sent = []
    monkeypatch.setitem(A.__dict__, "fcm_app", lambda: object())
    monkeypatch.setitem(A.__dict__, "send_push", lambda to, title, body, link, ntype: sent.append((sorted(to), title, body, link, ntype)) or (1, 0))
    assert adm.post("/wms/api/site/push/settings", json={"push_chat_direct": True, "push_chat_group": False}).json["settings"] == \
        {"push_chat_direct": True, "push_chat_group": False}
    rid = adm.post("/chat/api/direct", json={"user_id": 4}).json["room_id"]
    adm.post(f"/chat/api/rooms/{rid}/messages", json={"body": "Mai 8h nhé"})
    time.sleep(0.3)
    assert sent and sent[-1][0] == [4] and sent[-1][1].startswith("💬 ") and sent[-1][3] == f"/chat?room={rid}"
    g = adm.post("/chat/api/groups", json={"name": "Nhóm push", "members": [4, 2]}).json["room_id"]
    n = len(sent)
    adm.post(f"/chat/api/rooms/{g}/messages", json={"body": "tin nhóm"})
    time.sleep(0.3)
    assert len(sent) == n                                      # tắt đẩy tin nhóm
    adm.post("/wms/api/site/push/settings", json={"push_chat_direct": True, "push_chat_group": True})
    staff("technician", 4).post(f"/chat/api/rooms/{g}/mute", json={"muted": True})
    adm.post(f"/chat/api/rooms/{g}/messages", json={"body": "tin nhóm 2"})
    time.sleep(0.3)
    assert sent[-1][0] == [2] and sent[-1][2].endswith(": tin nhóm 2")   # KTV đã tắt thông báo nhóm
