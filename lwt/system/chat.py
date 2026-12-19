# -*- coding: utf-8 -*-
"""Trao đổi nội bộ (Chat) — nhắn riêng 1-1 và nhóm giữa các bộ phận (12/2026).

* Phòng chat: 'direct' (2 người, khóa duy nhất "id_nhỏ:id_lớn") hoặc 'group' (tên, mô tả, nhiều thành viên).
* Thành viên nhóm: owner (người tạo) / admin / member. Owner, admin, Quản trị thêm / bớt người, đổi tên.
  Ai cũng tự rời nhóm được; owner rời thì quyền owner chuyển cho thành viên lâu nhất.
* Tin nhắn: chữ (≤ 4000 ký tự), tệp đính kèm (≤ 20 MB, lưu /opt/wms/uploads/chat/<phòng>/), trả lời tin khác,
  thu hồi tin của mình (Quản trị thu hồi được mọi tin). Tin hệ thống ghi việc tạo nhóm / thêm / bớt người.
* Tag tên (@): tin lưu danh sách người được tag (chat_messages.mentions = "1,4" hoặc "all" = cả nhóm).
  Người được tag nhận thông báo (chuông + điện thoại) kể cả khi đã tắt thông báo cuộc trò chuyện.
* Cảm xúc (react): mỗi người thả / bỏ được từng emoji trong bộ REACTIONS lên mọi tin (chat_reactions).
  chat_rooms.rx_ver tăng mỗi lần đổi → máy khác hỏi lại định kỳ thấy rx_ver đổi thì tải lại cảm xúc các tin đang xem.
* Trả lời có trích dẫn: reply_to → tin hiển thị đoạn trích tin gốc, bấm đoạn trích để cuộn tới tin gốc.
* Đã đọc: chat_members.last_read_id → số tin chưa đọc theo phòng và tổng (badge trên thanh tiêu đề).
* Cập nhật gần thời gian thực bằng hỏi lại định kỳ (polling) — không cần websocket, chạy được với gunicorn hiện tại.
Mọi API kiểm tra người gọi là thành viên phòng.
"""
import os
import re
import uuid

from flask import jsonify, request, send_file, session, redirect, abort

CHAT_DIR = "/opt/wms/uploads/chat"
MAX_FILE = 20 * 1024 * 1024
MAX_BODY = 4000
ALLOWED_EXT = {"png", "jpg", "jpeg", "gif", "webp", "heic", "pdf", "doc", "docx", "xls", "xlsx", "csv", "ppt", "pptx",
               "txt", "zip", "rar", "7z", "kmz", "kml", "dwg", "vsd", "vsdx", "mp4", "mov", "m4a", "mp3"}
IMAGE_EXT = {"png", "jpg", "jpeg", "gif", "webp"}
REACTIONS = ["👍", "❤️", "😂", "😮", "😢", "🙏", "✅"]


def ensure(cur):
    cur.execute("""CREATE TABLE IF NOT EXISTS chat_rooms (
        id INT AUTO_INCREMENT PRIMARY KEY,
        kind VARCHAR(10) NOT NULL DEFAULT 'group',
        name VARCHAR(120) DEFAULT NULL,
        description VARCHAR(255) DEFAULT NULL,
        direct_key VARCHAR(40) DEFAULT NULL,
        created_by INT DEFAULT NULL,
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        last_msg_id BIGINT NOT NULL DEFAULT 0,
        last_msg_at DATETIME DEFAULT NULL,
        UNIQUE KEY uq_chat_direct (direct_key)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci""")
    cur.execute("""CREATE TABLE IF NOT EXISTS chat_members (
        room_id INT NOT NULL,
        user_id INT NOT NULL,
        role VARCHAR(10) NOT NULL DEFAULT 'member',
        joined_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        last_read_id BIGINT NOT NULL DEFAULT 0,
        muted TINYINT(1) NOT NULL DEFAULT 0,
        PRIMARY KEY (room_id, user_id),
        KEY idx_chat_mem_user (user_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci""")
    cur.execute("""CREATE TABLE IF NOT EXISTS chat_messages (
        id BIGINT AUTO_INCREMENT PRIMARY KEY,
        room_id INT NOT NULL,
        user_id INT DEFAULT NULL,
        kind VARCHAR(10) NOT NULL DEFAULT 'text',
        body TEXT,
        file_path VARCHAR(255) DEFAULT NULL,
        file_name VARCHAR(255) DEFAULT NULL,
        file_size INT DEFAULT NULL,
        reply_to BIGINT DEFAULT NULL,
        mentions VARCHAR(500) DEFAULT NULL,
        deleted TINYINT(1) NOT NULL DEFAULT 0,
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        KEY idx_chat_msg_room (room_id, id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci""")
    cur.execute("""CREATE TABLE IF NOT EXISTS chat_reactions (
        message_id BIGINT NOT NULL,
        user_id INT NOT NULL,
        emoji VARCHAR(16) NOT NULL,
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (message_id, user_id, emoji),
        KEY idx_chat_rx_msg (message_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin""")
    cur.execute("SHOW COLUMNS FROM chat_rooms LIKE 'rx_ver'")
    if not cur.fetchone():
        cur.execute("ALTER TABLE chat_rooms ADD COLUMN rx_ver INT NOT NULL DEFAULT 0")
    cur.execute("SHOW COLUMNS FROM chat_messages LIKE 'mentions'")
    if not cur.fetchone():
        cur.execute("ALTER TABLE chat_messages ADD COLUMN mentions VARCHAR(500) DEFAULT NULL AFTER reply_to")


def _ext(name):
    return (name.rsplit(".", 1)[-1] if "." in (name or "") else "").lower()


def init(app, ctx):
    H = ctx.__getitem__
    _ready = {"ok": False}

    def db():
        c = H("get_db")(); return c, c.cursor(dictionary=True)

    def ready(cur):
        if not _ready["ok"]:
            ensure(cur); _ready["ok"] = True

    def chat_ensure():
        c, cur = db()
        try:
            ready(cur); c.commit(); return True
        except Exception as e:
            app.logger.warning("chat: %s", e); return False
        finally:
            cur.close(); c.close()

    ctx["chat_ensure"] = chat_ensure

    def uid():
        return session.get("user_id")

    def staff():
        return H("logged_in")() and uid()

    def membership(cur, room_id):
        cur.execute("""SELECT r.*, m.role AS my_role, m.last_read_id FROM chat_rooms r
            JOIN chat_members m ON m.room_id=r.id AND m.user_id=%s WHERE r.id=%s""", (uid(), room_id))
        return cur.fetchone()

    def can_manage(room):
        return room["kind"] == "group" and (room["my_role"] in ("owner", "admin") or H("is_admin")())

    def post_message(cur, room_id, user_id, body, kind="text", file=None, reply_to=None, mentions=None):
        f = file or {}
        cur.execute("""INSERT INTO chat_messages (room_id, user_id, kind, body, file_path, file_name, file_size, reply_to, mentions)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (room_id, user_id, kind, body, f.get("path"), f.get("name"), f.get("size"), reply_to, mentions or None))
        mid = cur.lastrowid
        cur.execute("UPDATE chat_rooms SET last_msg_id=%s, last_msg_at=NOW() WHERE id=%s", (mid, room_id))
        if user_id:
            cur.execute("UPDATE chat_members SET last_read_id=%s WHERE room_id=%s AND user_id=%s", (mid, room_id, user_id))
        return mid

    def user_names(cur, ids):
        ids = [int(i) for i in ids if str(i).isdigit()]
        if not ids: return {}
        cur.execute("SELECT id, full_name, username FROM users WHERE id IN (%s)" % ",".join(["%s"] * len(ids)), ids)
        return {r["id"]: r["full_name"] or r["username"] for r in cur.fetchall()}

    def me_name():
        return session.get("full_name") or session.get("username") or "?"

    def msg_row(r):
        out = dict(id=r["id"], room_id=r["room_id"], user_id=r["user_id"], kind=r["kind"],
                   body="" if r["deleted"] else (r["body"] or ""), deleted=bool(r["deleted"]),
                   reply_to=r.get("reply_to"), created_at=r["created_at"].strftime("%Y-%m-%d %H:%M:%S") if r["created_at"] else "",
                   sender=r.get("sender") or "")
        mm = (r.get("mentions") or "").strip()
        if mm and not r["deleted"]:
            out["mentions"] = "all" if mm == "all" else [int(x) for x in mm.split(",") if x.isdigit()]
            out["mention_me"] = mm == "all" or str(uid()) in mm.split(",")
        if r.get("file_name") and not r["deleted"]:
            out.update(file_name=r["file_name"], file_size=r["file_size"], file_url=f"/chat/file/{r['id']}",
                       is_image=_ext(r["file_name"]) in IMAGE_EXT)
        if r.get("reply_to"):
            out["reply"] = dict(id=r["reply_to"], sender=r.get("r_sender") or "",
                                body=("Tin đã thu hồi" if r.get("r_deleted") else (r.get("r_body") or r.get("r_file") or ""))[:160])
        return out

    def reactions_for(cur, ids):
        """{message_id: [{e, n, me, names}]} theo thứ tự bộ REACTIONS."""
        ids = [int(i) for i in ids]
        if not ids: return {}
        cur.execute("""SELECT r.message_id, r.emoji, r.user_id, u.full_name FROM chat_reactions r LEFT JOIN users u ON u.id=r.user_id
            WHERE r.message_id IN (%s) ORDER BY r.created_at""" % ",".join(["%s"] * len(ids)), ids)
        tmp = {}
        for r in cur.fetchall():
            d = tmp.setdefault(r["message_id"], {}).setdefault(r["emoji"], {"e": r["emoji"], "n": 0, "me": False, "names": []})
            d["n"] += 1; d["names"].append(r["full_name"] or "?")
            if r["user_id"] == uid(): d["me"] = True
        order = {e: i for i, e in enumerate(REACTIONS)}
        return {mid: sorted(v.values(), key=lambda x: order.get(x["e"], 99)) for mid, v in tmp.items()}

    # ── Trang ──
    @app.route("/chat")
    def chat_page():
        if not staff(): return redirect("/wms/login")
        return H("render")("main.html", page="chat", **H("base_ctx")(), error=None)

    # ── Danh sách phòng của tôi ──
    @app.route("/chat/api/rooms")
    def chat_rooms():
        if not staff(): return jsonify({"ok": False}), 401
        c, cur = db()
        try:
            ready(cur)
            cur.execute("""SELECT r.id, r.kind, r.name, r.description, r.last_msg_id, r.last_msg_at, r.created_by,
                    m.role AS my_role, m.last_read_id, m.muted,
                    (SELECT COUNT(*) FROM chat_messages x WHERE x.room_id=r.id AND x.id>m.last_read_id
                        AND (x.user_id IS NULL OR x.user_id<>%s)) AS unread,
                    (SELECT COUNT(*) FROM chat_messages x WHERE x.room_id=r.id AND x.id>m.last_read_id AND x.deleted=0
                        AND x.user_id<>%s AND (x.mentions='all' OR FIND_IN_SET(%s, x.mentions))) AS mention_unread,
                    (SELECT COUNT(*) FROM chat_members y WHERE y.room_id=r.id) AS n_members,
                    lm.body AS last_body, lm.kind AS last_kind, lm.file_name AS last_file, lm.deleted AS last_deleted,
                    lu.full_name AS last_sender, lm.user_id AS last_user_id
                FROM chat_rooms r JOIN chat_members m ON m.room_id=r.id AND m.user_id=%s
                LEFT JOIN chat_messages lm ON lm.id=r.last_msg_id
                LEFT JOIN users lu ON lu.id=lm.user_id
                ORDER BY COALESCE(r.last_msg_at, r.created_at) DESC LIMIT 300""", (uid(), uid(), uid(), uid()))
            rooms = cur.fetchall()
            directs = [r["id"] for r in rooms if r["kind"] == "direct"]
            peers = {}
            if directs:
                cur.execute("""SELECT m.room_id, u.id, u.full_name, u.username, u.role FROM chat_members m JOIN users u ON u.id=m.user_id
                    WHERE m.room_id IN (%s) AND m.user_id<>%%s""" % ",".join(["%s"] * len(directs)), directs + [uid()])
                for p in cur.fetchall(): peers[p["room_id"]] = p
            out = []
            for r in rooms:
                peer = peers.get(r["id"])
                title = r["name"] if r["kind"] == "group" else ((peer or {}).get("full_name") or (peer or {}).get("username") or "(đã rời)")
                last = ""
                if r["last_msg_id"]:
                    if r["last_deleted"]: last = "Tin đã thu hồi"
                    elif r["last_kind"] == "system": last = r["last_body"] or ""
                    else:
                        last = r["last_body"] or ("📎 " + (r["last_file"] or ""))
                        who = "Bạn" if r["last_user_id"] == uid() else (r["last_sender"] or "")
                        if r["kind"] == "group" and who: last = who + ": " + last
                out.append(dict(id=r["id"], kind=r["kind"], title=title, description=r["description"] or "",
                                peer_id=(peer or {}).get("id"), peer_role=(peer or {}).get("role"),
                                my_role=r["my_role"], unread=int(r["unread"] or 0), muted=bool(r["muted"]),
                                mention_unread=int(r["mention_unread"] or 0),
                                n_members=int(r["n_members"] or 0), last=last[:120],
                                last_at=(r["last_msg_at"].strftime("%Y-%m-%d %H:%M:%S") if r["last_msg_at"] else "")))
            c.commit()
            return jsonify({"ok": True, "rooms": out, "me": uid()})
        finally:
            cur.close(); c.close()

    @app.route("/chat/api/unread")
    def chat_unread():
        if not staff(): return jsonify({"ok": False}), 401
        c, cur = db()
        try:
            ready(cur)
            cond = """FROM chat_members m JOIN chat_messages x ON x.room_id=m.room_id AND x.id>m.last_read_id
                WHERE m.user_id=%s AND x.deleted=0 AND (x.user_id IS NULL OR x.user_id<>%s)
                  AND (m.muted=0 OR x.mentions='all' OR FIND_IN_SET(%s, x.mentions))"""
            cur.execute("SELECT COUNT(*) AS n, COUNT(DISTINCT x.room_id) AS rooms, MAX(x.id) AS last_id, "
                        "SUM(x.mentions='all' OR FIND_IN_SET(%s, x.mentions)) AS mentions " + cond, (uid(), uid(), uid(), uid()))
            r = cur.fetchone() or {}
            latest = None
            if r.get("last_id"):
                cur.execute("""SELECT x.id, x.room_id, x.body, x.file_name, x.kind, x.mentions, u.full_name AS sender, cr.kind AS room_kind, cr.name AS room_name
                    FROM chat_messages x JOIN chat_rooms cr ON cr.id=x.room_id LEFT JOIN users u ON u.id=x.user_id WHERE x.id=%s""", (r["last_id"],))
                lm = cur.fetchone()
                if lm:
                    mm = (lm["mentions"] or "").split(",")
                    latest = dict(id=lm["id"], room_id=lm["room_id"], sender=lm["sender"] or "",
                                  room=lm["room_name"] if lm["room_kind"] == "group" else "",
                                  text=(lm["body"] or ("📎 " + (lm["file_name"] or "")))[:140],
                                  mention_me=lm["mentions"] == "all" or str(uid()) in mm)
            c.commit()
            return jsonify({"ok": True, "unread": int(r.get("n") or 0), "rooms": int(r.get("rooms") or 0),
                            "last_id": int(r.get("last_id") or 0), "mentions": int(r.get("mentions") or 0), "latest": latest})
        finally:
            cur.close(); c.close()

    @app.route("/chat/api/users")
    def chat_users():
        if not staff(): return jsonify({"ok": False}), 401
        c, cur = db()
        try:
            cur.execute("""SELECT u.id, u.full_name, u.username, u.role, w.name AS warehouse_name
                FROM users u LEFT JOIN warehouses w ON w.id=u.warehouse_id WHERE u.active=1 ORDER BY u.full_name""")
            rows = [dict(id=r["id"], name=r["full_name"] or r["username"], username=r["username"], role=r["role"],
                         warehouse=r["warehouse_name"] or "") for r in cur.fetchall()]
            return jsonify({"ok": True, "users": rows, "me": uid()})
        finally:
            cur.close(); c.close()

    # ── Tạo phòng ──
    @app.route("/chat/api/direct", methods=["POST"])
    def chat_direct():
        if not staff(): return jsonify({"ok": False}), 401
        other = int((request.get_json(silent=True) or {}).get("user_id") or 0)
        if not other or other == uid(): return jsonify({"ok": False, "error": "Chọn người cần nhắn"}), 400
        c, cur = db()
        try:
            ready(cur)
            cur.execute("SELECT id FROM users WHERE id=%s AND active=1", (other,))
            if not cur.fetchone(): return jsonify({"ok": False, "error": "Người dùng không tồn tại hoặc đã khóa"}), 404
            key = "%d:%d" % (min(uid(), other), max(uid(), other))
            cur.execute("SELECT id FROM chat_rooms WHERE direct_key=%s", (key,))
            r = cur.fetchone()
            if r:
                rid = r["id"]
            else:
                cur.execute("INSERT INTO chat_rooms (kind, direct_key, created_by) VALUES ('direct', %s, %s)", (key, uid()))
                rid = cur.lastrowid
            for u in (uid(), other):
                cur.execute("INSERT IGNORE INTO chat_members (room_id, user_id, role) VALUES (%s,%s,'member')", (rid, u))
            c.commit()
            return jsonify({"ok": True, "room_id": rid})
        finally:
            cur.close(); c.close()

    @app.route("/chat/api/groups", methods=["POST"])
    def chat_group_create():
        if not staff(): return jsonify({"ok": False}), 401
        if H("is_readonly")(): return jsonify({"ok": False, "error": "Tài khoản chỉ xem không tạo được nhóm"}), 403
        d = request.get_json(silent=True) or {}
        name = (d.get("name") or "").strip()[:120]
        if not name: return jsonify({"ok": False, "error": "Nhập tên nhóm"}), 400
        members = {int(x) for x in (d.get("members") or []) if str(x).isdigit()} - {uid()}
        c, cur = db()
        try:
            ready(cur)
            if members:
                cur.execute("SELECT id FROM users WHERE active=1 AND id IN (%s)" % ",".join(["%s"] * len(members)), list(members))
                members = {r["id"] for r in cur.fetchall()}
            cur.execute("INSERT INTO chat_rooms (kind, name, description, created_by) VALUES ('group', %s, %s, %s)",
                        (name, (d.get("description") or "").strip()[:255] or None, uid()))
            rid = cur.lastrowid
            cur.execute("INSERT INTO chat_members (room_id, user_id, role) VALUES (%s,%s,'owner')", (rid, uid()))
            for u in members:
                cur.execute("INSERT IGNORE INTO chat_members (room_id, user_id, role) VALUES (%s,%s,'member')", (rid, u))
            post_message(cur, rid, None, "%s đã tạo nhóm “%s”%s" % (me_name(), name, (" với %d thành viên" % (len(members) + 1)) if members else ""), "system")
            c.commit()
            return jsonify({"ok": True, "room_id": rid})
        finally:
            cur.close(); c.close()

    # ── Chi tiết phòng, thành viên ──
    @app.route("/chat/api/rooms/<int:rid>")
    def chat_room(rid):
        if not staff(): return jsonify({"ok": False}), 401
        c, cur = db()
        try:
            ready(cur)
            room = membership(cur, rid)
            if not room: return jsonify({"ok": False, "error": "Bạn không ở trong cuộc trò chuyện này"}), 404
            cur.execute("""SELECT m.user_id AS id, m.role, u.full_name, u.username, u.role AS user_role
                FROM chat_members m JOIN users u ON u.id=m.user_id WHERE m.room_id=%s
                ORDER BY FIELD(m.role,'owner','admin','member'), u.full_name""", (rid,))
            mem = [dict(id=r["id"], name=r["full_name"] or r["username"], role=r["role"], user_role=r["user_role"]) for r in cur.fetchall()]
            title = room["name"]
            if room["kind"] == "direct":
                o = [m for m in mem if m["id"] != uid()]
                title = o[0]["name"] if o else "(đã rời)"
            return jsonify({"ok": True, "me": uid(), "room": dict(id=rid, kind=room["kind"], title=title, description=room["description"] or "",
                                                     my_role=room["my_role"], can_manage=can_manage(room), members=mem)})
        finally:
            cur.close(); c.close()

    @app.route("/chat/api/rooms/<int:rid>", methods=["POST"])
    def chat_room_update(rid):
        if not staff(): return jsonify({"ok": False}), 401
        d = request.get_json(silent=True) or {}
        c, cur = db()
        try:
            room = membership(cur, rid)
            if not room: return jsonify({"ok": False}), 404
            if not can_manage(room): return jsonify({"ok": False, "error": "Chỉ trưởng nhóm / quản trị nhóm được sửa"}), 403
            name = (d.get("name") or room["name"] or "").strip()[:120]
            if not name: return jsonify({"ok": False, "error": "Nhập tên nhóm"}), 400
            cur.execute("UPDATE chat_rooms SET name=%s, description=%s WHERE id=%s", (name, (d.get("description") or "").strip()[:255] or None, rid))
            if name != room["name"]:
                post_message(cur, rid, None, "%s đã đổi tên nhóm thành “%s”" % (me_name(), name), "system")
            c.commit()
            return jsonify({"ok": True})
        finally:
            cur.close(); c.close()

    @app.route("/chat/api/rooms/<int:rid>/members", methods=["POST"])
    def chat_members(rid):
        if not staff(): return jsonify({"ok": False}), 401
        d = request.get_json(silent=True) or {}
        add = {int(x) for x in (d.get("add") or []) if str(x).isdigit()}
        rem = {int(x) for x in (d.get("remove") or []) if str(x).isdigit()} - {uid()}
        admin_set = {int(x) for x in (d.get("admins") or []) if str(x).isdigit()}
        c, cur = db()
        try:
            room = membership(cur, rid)
            if not room: return jsonify({"ok": False}), 404
            if not can_manage(room): return jsonify({"ok": False, "error": "Chỉ trưởng nhóm / quản trị nhóm được thêm, bớt thành viên"}), 403
            added, removed = [], []
            if add:
                cur.execute("SELECT id FROM users WHERE active=1 AND id IN (%s)" % ",".join(["%s"] * len(add)), list(add))
                for r in cur.fetchall():
                    cur.execute("INSERT IGNORE INTO chat_members (room_id, user_id, role, last_read_id) VALUES (%s,%s,'member',%s)",
                                (rid, r["id"], 0))
                    if cur.rowcount: added.append(r["id"])
            for u in rem:
                cur.execute("DELETE FROM chat_members WHERE room_id=%s AND user_id=%s AND role<>'owner'", (rid, u))
                if cur.rowcount: removed.append(u)
            if "admins" in d and (room["my_role"] == "owner" or H("is_admin")()):
                cur.execute("UPDATE chat_members SET role='member' WHERE room_id=%s AND role='admin'", (rid,))
                for u in admin_set:
                    cur.execute("UPDATE chat_members SET role='admin' WHERE room_id=%s AND user_id=%s AND role<>'owner'", (rid, u))
            names = user_names(cur, added + removed)
            if added: post_message(cur, rid, None, "%s đã thêm %s vào nhóm" % (me_name(), ", ".join(names.get(u, "?") for u in added)), "system")
            if removed: post_message(cur, rid, None, "%s đã mời %s ra khỏi nhóm" % (me_name(), ", ".join(names.get(u, "?") for u in removed)), "system")
            c.commit()
            return jsonify({"ok": True, "added": added, "removed": removed})
        finally:
            cur.close(); c.close()

    @app.route("/chat/api/rooms/<int:rid>/leave", methods=["POST"])
    def chat_leave(rid):
        if not staff(): return jsonify({"ok": False}), 401
        c, cur = db()
        try:
            room = membership(cur, rid)
            if not room: return jsonify({"ok": False}), 404
            if room["kind"] != "group": return jsonify({"ok": False, "error": "Không rời được cuộc trò chuyện riêng"}), 400
            cur.execute("DELETE FROM chat_members WHERE room_id=%s AND user_id=%s", (rid, uid()))
            if room["my_role"] == "owner":
                cur.execute("SELECT user_id FROM chat_members WHERE room_id=%s ORDER BY FIELD(role,'admin','member'), joined_at LIMIT 1", (rid,))
                nxt = cur.fetchone()
                if nxt: cur.execute("UPDATE chat_members SET role='owner' WHERE room_id=%s AND user_id=%s", (rid, nxt["user_id"]))
            post_message(cur, rid, None, "%s đã rời nhóm" % me_name(), "system")
            c.commit()
            return jsonify({"ok": True})
        finally:
            cur.close(); c.close()

    @app.route("/chat/api/rooms/<int:rid>/mute", methods=["POST"])
    def chat_mute(rid):
        if not staff(): return jsonify({"ok": False}), 401
        on = 1 if (request.get_json(silent=True) or {}).get("muted") else 0
        c, cur = db()
        try:
            cur.execute("UPDATE chat_members SET muted=%s WHERE room_id=%s AND user_id=%s", (on, rid, uid()))
            c.commit()
            return jsonify({"ok": True, "muted": bool(on)})
        finally:
            cur.close(); c.close()

    # ── Tin nhắn ──
    MSG_SQL = """SELECT x.*, u.full_name AS sender, r.body AS r_body, r.file_name AS r_file, r.deleted AS r_deleted, ru.full_name AS r_sender
        FROM chat_messages x LEFT JOIN users u ON u.id=x.user_id
        LEFT JOIN chat_messages r ON r.id=x.reply_to LEFT JOIN users ru ON ru.id=r.user_id
        WHERE x.room_id=%s"""

    @app.route("/chat/api/rooms/<int:rid>/messages")
    def chat_messages(rid):
        if not staff(): return jsonify({"ok": False}), 401
        after = request.args.get("after", type=int)
        before = request.args.get("before", type=int)
        limit = max(1, min(request.args.get("limit", 50, type=int), 200))
        c, cur = db()
        try:
            ready(cur)
            room = membership(cur, rid)
            if not room: return jsonify({"ok": False, "error": "Bạn không ở trong cuộc trò chuyện này"}), 404
            if after is not None:
                cur.execute(MSG_SQL + " AND x.id>%s ORDER BY x.id LIMIT %s", (rid, after, limit))
                rows = cur.fetchall()
            else:
                q = MSG_SQL + (" AND x.id<%s" if before else "") + " ORDER BY x.id DESC LIMIT %s"
                cur.execute(q, (rid, before, limit) if before else (rid, limit))
                rows = list(reversed(cur.fetchall()))
            # Ai đã xem đến đâu (để hiện "Đã xem" ở tin cuối)
            cur.execute("SELECT m.user_id, m.last_read_id, u.full_name FROM chat_members m JOIN users u ON u.id=m.user_id WHERE m.room_id=%s AND m.user_id<>%s", (rid, uid()))
            reads = [dict(user_id=r["user_id"], name=r["full_name"], last_read_id=int(r["last_read_id"] or 0)) for r in cur.fetchall()]
            out = [msg_row(r) for r in rows]
            rx = reactions_for(cur, [m["id"] for m in out])
            for m in out: m["reactions"] = rx.get(m["id"], [])
            res = {"ok": True, "messages": out, "reads": reads, "has_more": (after is None and len(rows) == limit),
                   "rx_ver": int(room.get("rx_ver") or 0), "emojis": REACTIONS}
            # Cảm xúc thay đổi trên các tin máy khách đang xem (từ rx_from trở đi)
            cv, rx_from = request.args.get("rx_ver", type=int), request.args.get("rx_from", type=int)
            if cv is not None and rx_from and cv != res["rx_ver"]:
                cur.execute("SELECT id FROM chat_messages WHERE room_id=%s AND id>=%s ORDER BY id DESC LIMIT 500", (rid, rx_from))
                ids = [r["id"] for r in cur.fetchall()]
                allrx = reactions_for(cur, ids)
                res["reactions"] = {str(i): allrx.get(i, []) for i in ids}
            return jsonify(res)
        finally:
            cur.close(); c.close()

    def push_chat(room, rid, text, skip):
        """Đẩy tin nhắn mới xuống điện thoại thành viên (trừ người gửi, người đã tắt thông báo phòng,
        người được nhắc tên — họ đã nhận thông báo riêng). Bật / tắt ở Cấu hình chung › Thông báo đẩy."""
        send = ctx.get("send_push"); fa = ctx.get("fcm_app")
        if not send or not fa or not fa(): return
        try:
            opt = ctx["push_settings"]() if ctx.get("push_settings") else {}
            if not opt.get("push_chat_group" if room["kind"] == "group" else "push_chat_direct", True): return
            c2, cu2 = db()
            try:
                cu2.execute("SELECT user_id FROM chat_members WHERE room_id=%s AND user_id<>%s AND muted=0", (rid, uid()))
                to = [r["user_id"] for r in cu2.fetchall() if r["user_id"] not in skip]
            finally:
                cu2.close(); c2.close()
            if not to: return
            title = room["name"] if room["kind"] == "group" else me_name()
            body = ("%s: %s" % (me_name(), text)) if room["kind"] == "group" else text
            import threading
            threading.Thread(target=send, args=(to, "💬 " + (title or "Tin nhắn"), body[:300], "/chat?room=%d" % rid, "chat"), daemon=True).start()
        except Exception as e:
            app.logger.warning("chat push: %s", e)

    @app.route("/chat/api/rooms/<int:rid>/messages", methods=["POST"])
    def chat_send(rid):
        if not staff(): return jsonify({"ok": False}), 401
        if H("is_readonly")(): return jsonify({"ok": False, "error": "Tài khoản chỉ xem không gửi được tin"}), 403
        is_form = request.content_type and request.content_type.startswith("multipart/")
        d = request.form if is_form else (request.get_json(silent=True) or {})
        body = (d.get("body") or "").strip()
        reply_to = int(d.get("reply_to")) if str(d.get("reply_to") or "").isdigit() else None
        raw_m = d.get("mentions")
        if isinstance(raw_m, str): raw_m = [x for x in raw_m.split(",") if x]
        raw_m = raw_m or []
        f = request.files.get("file") if is_form else None
        if len(body) > MAX_BODY: return jsonify({"ok": False, "error": "Tin quá dài (tối đa %d ký tự)" % MAX_BODY}), 400
        if not body and not f: return jsonify({"ok": False, "error": "Tin nhắn trống"}), 400
        c, cur = db()
        try:
            ready(cur)
            room = membership(cur, rid)
            if not room: return jsonify({"ok": False, "error": "Bạn không ở trong cuộc trò chuyện này"}), 404
            if reply_to:
                cur.execute("SELECT id FROM chat_messages WHERE id=%s AND room_id=%s", (reply_to, rid))
                if not cur.fetchone(): reply_to = None
            info = None
            if f and f.filename:
                ext = _ext(f.filename)
                if ext not in ALLOWED_EXT: return jsonify({"ok": False, "error": "Loại tệp .%s không được gửi" % ext}), 400
                data = f.read(MAX_FILE + 1)
                if len(data) > MAX_FILE: return jsonify({"ok": False, "error": "Tệp tối đa 20 MB"}), 400
                folder = os.path.join(CHAT_DIR, str(rid)); os.makedirs(folder, exist_ok=True)
                stored = "%s.%s" % (uuid.uuid4().hex, ext)
                with open(os.path.join(folder, stored), "wb") as fh: fh.write(data)
                safe_name = re.sub(r'[\\/:*?"<>|\r\n]+', "_", f.filename)[-200:]
                info = dict(path="%d/%s" % (rid, stored), name=safe_name, size=len(data))
            # Tag: chỉ nhận thành viên của phòng; "all" = cả nhóm (chỉ nhóm)
            mentions, notify_ids = None, []
            if raw_m and body:
                cur.execute("SELECT user_id FROM chat_members WHERE room_id=%s AND user_id<>%s", (rid, uid()))
                mem = {x["user_id"] for x in cur.fetchall()}
                if "all" in [str(x) for x in raw_m] and room["kind"] == "group":
                    mentions, notify_ids = "all", sorted(mem)
                else:
                    ids = sorted({int(x) for x in raw_m if str(x).isdigit()} & mem)
                    if ids: mentions, notify_ids = ",".join(map(str, ids)), ids
            mid = post_message(cur, rid, uid(), body or None, "file" if info else "text", info, reply_to, mentions)
            c.commit()
            push_chat(room, rid, body or ("📎 " + info["name"] if info else ""), set(notify_ids))
            if notify_ids:
                where = ("nhóm “%s”" % room["name"]) if room["kind"] == "group" else "tin nhắn riêng"
                for u in notify_ids:
                    try:
                        H("notify")(u, "chat_mention", "%s nhắc đến bạn trong %s" % (me_name(), where), body[:200], "/chat?room=%d" % rid)
                    except Exception:
                        pass
            cur.execute(MSG_SQL + " AND x.id=%s", (rid, mid))
            out = msg_row(cur.fetchone()); out["reactions"] = []
            return jsonify({"ok": True, "message": out})
        finally:
            cur.close(); c.close()

    @app.route("/chat/api/messages/<int:mid>/react", methods=["POST"])
    def chat_react(mid):
        """Thả / bỏ 1 cảm xúc của mình trên tin (bấm lần nữa để bỏ)."""
        if not staff(): return jsonify({"ok": False}), 401
        if H("is_readonly")(): return jsonify({"ok": False, "error": "Tài khoản chỉ xem không thả cảm xúc được"}), 403
        emoji = ((request.get_json(silent=True) or {}).get("emoji") or "").strip()
        if emoji not in REACTIONS: return jsonify({"ok": False, "error": "Cảm xúc không hợp lệ"}), 400
        c, cur = db()
        try:
            ready(cur)
            cur.execute("SELECT id, room_id, kind, deleted FROM chat_messages WHERE id=%s", (mid,))
            m = cur.fetchone()
            if not m or not membership(cur, m["room_id"]): return jsonify({"ok": False}), 404
            if m["kind"] == "system" or m["deleted"]: return jsonify({"ok": False, "error": "Không thả cảm xúc lên tin này được"}), 400
            cur.execute("DELETE FROM chat_reactions WHERE message_id=%s AND user_id=%s AND emoji=%s", (mid, uid(), emoji))
            if not cur.rowcount:
                cur.execute("INSERT INTO chat_reactions (message_id, user_id, emoji) VALUES (%s,%s,%s)", (mid, uid(), emoji))
            cur.execute("UPDATE chat_rooms SET rx_ver=rx_ver+1 WHERE id=%s", (m["room_id"],))
            c.commit()
            cur.execute("SELECT rx_ver FROM chat_rooms WHERE id=%s", (m["room_id"],))
            ver = int((cur.fetchone() or {}).get("rx_ver") or 0)
            return jsonify({"ok": True, "reactions": reactions_for(cur, [mid]).get(mid, []), "rx_ver": ver})
        finally:
            cur.close(); c.close()

    @app.route("/chat/api/rooms/<int:rid>/read", methods=["POST"])
    def chat_read(rid):
        if not staff(): return jsonify({"ok": False}), 401
        last = int((request.get_json(silent=True) or {}).get("last_id") or 0)
        c, cur = db()
        try:
            if not last:
                cur.execute("SELECT last_msg_id FROM chat_rooms WHERE id=%s", (rid,)); r = cur.fetchone(); last = (r or {}).get("last_msg_id") or 0
            cur.execute("UPDATE chat_members SET last_read_id=GREATEST(last_read_id,%s) WHERE room_id=%s AND user_id=%s", (last, rid, uid()))
            c.commit()
            return jsonify({"ok": True})
        finally:
            cur.close(); c.close()

    @app.route("/chat/api/messages/<int:mid>/delete", methods=["POST"])
    def chat_delete(mid):
        if not staff(): return jsonify({"ok": False}), 401
        c, cur = db()
        try:
            cur.execute("SELECT * FROM chat_messages WHERE id=%s", (mid,))
            m = cur.fetchone()
            if not m or not membership(cur, m["room_id"]): return jsonify({"ok": False}), 404
            if m["user_id"] != uid() and not H("is_admin")(): return jsonify({"ok": False, "error": "Chỉ thu hồi được tin của mình"}), 403
            cur.execute("UPDATE chat_messages SET deleted=1 WHERE id=%s", (mid,))
            if m.get("file_path"):
                try: os.remove(os.path.join(CHAT_DIR, m["file_path"]))
                except OSError: pass
            c.commit()
            return jsonify({"ok": True})
        finally:
            cur.close(); c.close()

    @app.route("/chat/file/<int:mid>")
    def chat_file(mid):
        if not staff(): return redirect("/wms/login")
        c, cur = db()
        try:
            cur.execute("SELECT * FROM chat_messages WHERE id=%s AND deleted=0", (mid,))
            m = cur.fetchone()
            if not m or not m.get("file_path") or not membership(cur, m["room_id"]): abort(404)
        finally:
            cur.close(); c.close()
        path = os.path.realpath(os.path.join(CHAT_DIR, m["file_path"]))
        if not path.startswith(os.path.realpath(CHAT_DIR) + os.sep) or not os.path.isfile(path): abort(404)
        inline = _ext(m["file_name"]) in IMAGE_EXT | {"pdf"} and request.args.get("dl") != "1"
        return send_file(path, as_attachment=not inline, download_name=m["file_name"])
