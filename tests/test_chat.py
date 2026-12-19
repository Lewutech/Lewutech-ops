# -*- coding: utf-8 -*-
"""Trao đổi nội bộ (lwt/system/chat.py): nhắn riêng, nhóm, thành viên, chưa đọc, tệp đính kèm, quyền."""
import io

import pytest

from lwt.system import chat as chat_mod


@pytest.fixture(autouse=True)
def _chat_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(chat_mod, "CHAT_DIR", str(tmp_path))


def test_requires_login(client):
    assert client.get("/chat/api/rooms").status_code == 401
    assert client.get("/chat").status_code in (301, 302)


def test_direct_room_send_unread_read(staff):
    adm, ktv, sales = staff("admin", 1), staff("technician", 4), staff("sales", 2)
    r1 = adm.post("/chat/api/direct", json={"user_id": 4}).json
    r2 = ktv.post("/chat/api/direct", json={"user_id": 1}).json
    assert r1["ok"] and r1["room_id"] == r2["room_id"]          # 1 phòng duy nhất cho mỗi cặp
    rid = r1["room_id"]
    base = ktv.get("/chat/api/unread").json["unread"]
    m = adm.post(f"/chat/api/rooms/{rid}/messages", json={"body": "Chào em, mai 9h triển khai nhé"}).json
    assert m["ok"] and m["message"]["body"].startswith("Chào em")
    assert ktv.get("/chat/api/unread").json["unread"] == base + 1
    rooms = ktv.get("/chat/api/rooms").json["rooms"]
    room = [r for r in rooms if r["id"] == rid][0]
    assert room["title"] == "Quản trị" and room["unread"] >= 1 and room["kind"] == "direct"
    msgs = ktv.get(f"/chat/api/rooms/{rid}/messages").json["messages"]
    assert msgs[-1]["sender"] == "Quản trị"
    assert ktv.post(f"/chat/api/rooms/{rid}/read", json={"last_id": msgs[-1]["id"]}).json["ok"]
    assert ktv.get("/chat/api/unread").json["unread"] == base
    # Người ngoài không đọc / gửi được
    assert sales.get(f"/chat/api/rooms/{rid}/messages").status_code == 404
    assert sales.post(f"/chat/api/rooms/{rid}/messages", json={"body": "x"}).status_code == 404
    # Trả lời + thu hồi
    rp = ktv.post(f"/chat/api/rooms/{rid}/messages", json={"body": "Dạ em nhận", "reply_to": m["message"]["id"]}).json["message"]
    assert rp["reply"]["sender"] == "Quản trị"
    assert adm.post(f"/chat/api/messages/{rp['id']}/delete").status_code == 200     # Quản trị thu hồi được
    assert sales.post(f"/chat/api/messages/{m['message']['id']}/delete").status_code == 404
    last = ktv.get(f"/chat/api/rooms/{rid}/messages?after={m['message']['id']}").json["messages"]
    assert last[0]["deleted"] and last[0]["body"] == ""


def test_group_members_and_permissions(staff):
    adm, ktv, sales, ql = staff("admin", 1), staff("technician", 4), staff("sales", 2), staff("sales_manager", 5)
    g = sales.post("/chat/api/groups", json={"name": "Dự án ABC", "members": [4, 3]}).json
    assert g["ok"]; rid = g["room_id"]
    info = sales.get(f"/chat/api/rooms/{rid}").json["room"]
    assert {m["id"] for m in info["members"]} == {2, 3, 4} and info["can_manage"]
    sysmsg = sales.get(f"/chat/api/rooms/{rid}/messages").json["messages"][0]
    assert sysmsg["kind"] == "system" and "Dự án ABC" in sysmsg["body"]
    # Thành viên thường không thêm người được; trưởng nhóm thêm được
    assert ktv.post(f"/chat/api/rooms/{rid}/members", json={"add": [5]}).status_code == 403
    assert ql.get(f"/chat/api/rooms/{rid}").status_code == 404
    assert sales.post(f"/chat/api/rooms/{rid}/members", json={"add": [5]}).json["added"] == [5]
    assert ql.get(f"/chat/api/rooms/{rid}").json["ok"]
    assert sales.post(f"/chat/api/rooms/{rid}/members", json={"remove": [3]}).json["removed"] == [3]
    assert sales.post(f"/chat/api/rooms/{rid}", json={"name": "Dự án ABC – giai đoạn 2"}).json["ok"]
    # Trưởng nhóm rời → quyền trưởng nhóm chuyển cho người khác
    assert sales.post(f"/chat/api/rooms/{rid}/leave").json["ok"]
    roles = {m["id"]: m["role"] for m in ktv.get(f"/chat/api/rooms/{rid}").json["room"]["members"]}
    assert 2 not in roles and "owner" in roles.values()
    assert adm.get(f"/chat/api/rooms/{rid}").status_code == 404      # Quản trị không tự thấy nhóm mình không ở trong


def test_file_upload_download_and_readonly(staff):
    adm, ktv, viewer = staff("admin", 1), staff("technician", 4), staff("viewer", 3)
    rid = adm.post("/chat/api/direct", json={"user_id": 4}).json["room_id"]
    r = adm.post(f"/chat/api/rooms/{rid}/messages", data={"body": "Biên bản", "file": (io.BytesIO(b"%PDF-1.4 x"), "bien ban.pdf")},
                 content_type="multipart/form-data").json
    assert r["ok"] and r["message"]["file_name"] == "bien ban.pdf"
    url = r["message"]["file_url"]
    assert ktv.get(url).status_code == 200
    assert staff("sales", 2).get(url).status_code == 404
    bad = adm.post(f"/chat/api/rooms/{rid}/messages", data={"file": (io.BytesIO(b"MZ"), "virus.exe")}, content_type="multipart/form-data")
    assert bad.status_code == 400
    assert viewer.post("/chat/api/groups", json={"name": "x"}).status_code == 403


def test_chat_page_and_nav(staff):
    html = staff("technician", 4).get("/chat").data.decode("utf-8")
    assert 'id="cht"' in html and 'href="/chat"' in html and "Trao đổi nội bộ" in html


def test_mentions_notify_and_muted(staff, q):
    sales, ktv, kho = staff("sales", 2), staff("technician", 4), staff("warehouse_central", 3)
    rid = sales.post("/chat/api/groups", json={"name": "Tag thử", "members": [3, 4]}).json["room_id"]
    assert kho.post(f"/chat/api/rooms/{rid}/mute", json={"muted": True}).json["muted"]
    base_kho = kho.get("/chat/api/unread").json["unread"]
    n0 = q("SELECT COUNT(*) AS n FROM notifications WHERE user_id=3 AND type='chat_mention'")[0]["n"]
    # Tin thường: phòng tắt thông báo → không tính chưa đọc
    sales.post(f"/chat/api/rooms/{rid}/messages", json={"body": "Chào cả nhóm"})
    assert kho.get("/chat/api/unread").json["unread"] == base_kho
    # Tag kho (và id lạ không thuộc nhóm bị bỏ qua) → vẫn tính + thông báo chuông
    m = sales.post(f"/chat/api/rooms/{rid}/messages", json={"body": "@Thủ kho xuất 2 ONT nhé", "mentions": [3, 99]}).json["message"]
    assert m["mentions"] == [3]
    u = kho.get("/chat/api/unread").json
    assert u["unread"] == base_kho + 1 and u["mentions"] >= 1 and u["latest"]["mention_me"]
    assert q("SELECT COUNT(*) AS n FROM notifications WHERE user_id=3 AND type='chat_mention'")[0]["n"] == n0 + 1
    room = [r for r in kho.get("/chat/api/rooms").json["rooms"] if r["id"] == rid][0]
    assert room["mention_unread"] == 1
    got = kho.get(f"/chat/api/rooms/{rid}/messages?after={m['id'] - 1}").json["messages"][0]
    assert got["mention_me"] and not ktv.get(f"/chat/api/rooms/{rid}/messages?after={m['id'] - 1}").json["messages"][0]["mention_me"]
    # @Tất cả
    a = sales.post(f"/chat/api/rooms/{rid}/messages", json={"body": "@Tất cả họp 15h", "mentions": ["all"]}).json["message"]
    assert a["mentions"] == "all"
    assert ktv.get(f"/chat/api/rooms/{rid}/messages?after={a['id'] - 1}").json["messages"][0]["mention_me"]


def test_widget_assets(client, staff):
    js = client.get("/wms/assets/chat-widget.js").data.decode("utf-8")
    assert "attachMention" in js and "lwcw" in js
    assert "/wms/assets/chat-widget.js" in staff("admin", 1).get("/wms/stock").data.decode("utf-8")


def test_reactions_toggle_and_sync(staff):
    adm, ktv, sales = staff("admin", 1), staff("technician", 4), staff("sales", 2)
    rid = adm.post("/chat/api/direct", json={"user_id": 4}).json["room_id"]
    m = adm.post(f"/chat/api/rooms/{rid}/messages", json={"body": "Mai 8h nhé"}).json["message"]
    first = ktv.get(f"/chat/api/rooms/{rid}/messages").json
    ver0 = first["rx_ver"]
    assert first["emojis"][0] == "👍"
    r = ktv.post(f"/chat/api/messages/{m['id']}/react", json={"emoji": "👍"}).json
    assert r["ok"] and r["reactions"] == [{"e": "👍", "n": 1, "me": True, "names": ["Kỹ thuật viên"]}] and r["rx_ver"] == ver0 + 1
    adm.post(f"/chat/api/messages/{m['id']}/react", json={"emoji": "👍"})
    # Máy khác hỏi lại với rx_ver cũ → nhận cảm xúc mới của các tin đang xem
    poll = adm.get(f"/chat/api/rooms/{rid}/messages?after={m['id']}&rx_ver={ver0}&rx_from={m['id']}").json
    got = poll["reactions"][str(m["id"])][0]
    assert got["n"] == 2 and got["me"]
    # Bấm lần nữa = bỏ
    assert ktv.post(f"/chat/api/messages/{m['id']}/react", json={"emoji": "👍"}).json["reactions"][0]["n"] == 1
    assert ktv.post(f"/chat/api/messages/{m['id']}/react", json={"emoji": "💩"}).status_code == 400
    assert sales.post(f"/chat/api/messages/{m['id']}/react", json={"emoji": "👍"}).status_code == 404   # không phải thành viên
    msgs = ktv.get(f"/chat/api/rooms/{rid}/messages").json["messages"]
    assert [x for x in msgs if x["id"] == m["id"]][0]["reactions"][0]["names"] == ["Quản trị"]
