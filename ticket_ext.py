# -*- coding: utf-8 -*-
"""Ticket su co - hen lich xu ly, WO su co, thay thiet bi / RMA (12/2026).

  * ticket_appointments: lich hen (tai cho / tu xa), KTV, nguoi lien he, dia chi. Doi lich bat buoc
    ly do (dong cu -> 'rescheduled', luu lich su). Hen theo yeu cau KH (customer_requested) ->
    TAM DUNG SLA khac phuc: hen khac phuc duoc lui them dung khoang cho KH (tickets.sla_paused_minutes,
    sla_resolve_due_orig giu han goc). Khong lui khi SLA da vi pham.
  * WO su co (service_types.code='suco', work_orders.ticket_id): tao tu ticket, dien san KH, dia chi,
    KTV, han = han khac phuc cua ticket.
  * Hoan tat WO su co (KTV): ket qua, nguyen nhan, thiet bi thay the (serial cu thu hoi ve kho KTV,
    serial moi xuat tu kho KTV lap cho thue bao), tao RMA cho thiet bi loi, vat tu tieu hao.
    -> phieu REC + OUT, wo_replacements, rma_tickets.support_ticket_id, ticket -> Da khac phuc.
"""
import datetime as dt
import time
from flask import request, jsonify, session


def init(app, ctx):
    H = lambda n: ctx[n]
    st = {"ok": False}

    def get_db():
        return H("get_db")()

    # ── Schema ──────────────────────────────────────────────────────────
    def _col(cur, table, col, ddl):
        cur.execute(f"SHOW COLUMNS FROM {table} LIKE %s", (col,))
        if cur.fetchall():
            return False
        cur.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")
        return True

    def ensure():
        if st["ok"]:
            return True
        if time.time() < st.get("retry", 0):
            return False
        c = get_db(); cur = c.cursor()
        ok = True
        try:
            cur.execute("SET SESSION lock_wait_timeout=5")
            cur.execute("""CREATE TABLE IF NOT EXISTS ticket_appointments (
                id INT AUTO_INCREMENT PRIMARY KEY,
                ticket_id INT NOT NULL,
                starts_at DATETIME NOT NULL,
                ends_at DATETIME NULL,
                mode VARCHAR(10) NOT NULL DEFAULT 'onsite',
                technician_user_id INT NULL,
                contact_name VARCHAR(150) NULL,
                contact_phone VARCHAR(50) NULL,
                address VARCHAR(600) NULL,
                note TEXT NULL,
                customer_requested TINYINT(1) NOT NULL DEFAULT 0,
                sla_paused_minutes INT NOT NULL DEFAULT 0,
                status VARCHAR(15) NOT NULL DEFAULT 'scheduled',
                reason TEXT NULL,
                created_by INT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                KEY idx_tk (ticket_id), KEY idx_start (starts_at)) DEFAULT CHARSET=utf8mb4""")
            cur.execute("""CREATE TABLE IF NOT EXISTS wo_replacements (
                id INT AUTO_INCREMENT PRIMARY KEY,
                wo_id INT NOT NULL,
                ticket_id INT NULL,
                old_serial_id INT NOT NULL,
                new_serial_id INT NULL,
                rec_movement_id INT NULL,
                out_movement_id INT NULL,
                rma_id INT NULL,
                issue TEXT NULL,
                created_by INT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                KEY idx_wo (wo_id), KEY idx_tk (ticket_id)) DEFAULT CHARSET=utf8mb4""")
            _col(cur, "work_orders", "ticket_id", "INT NULL")
            _col(cur, "work_orders", "incident_result", "TEXT NULL")
            _col(cur, "work_orders", "scheduled_at", "DATETIME NULL")   # gio hen tai cho (WO su co)
            _col(cur, "tickets", "sla_paused_minutes", "INT NOT NULL DEFAULT 0")
            _col(cur, "tickets", "sla_resolve_due_orig", "DATETIME NULL")
            try:
                _col(cur, "rma_tickets", "support_ticket_id", "INT NULL")
            except Exception as e:
                app.logger.warning("Khong them cot rma_tickets.support_ticket_id: %s", e)
            cur.execute("SELECT id FROM service_types WHERE code='suco'")
            if not cur.fetchall():
                try:
                    cur.execute("INSERT INTO service_types (code, name, active) VALUES ('suco', 'Xử lý sự cố', 1)")
                except Exception as e:
                    app.logger.warning("Khong tao duoc loai WO 'suco': %s", e)
            c.commit()
        except Exception as e:
            ok = False
            app.logger.warning("Ticket: khong cap nhat duoc CSDL: %s", e)
        finally:
            try:
                cur.close(); c.close()
            except Exception:
                pass
        st["ok"] = ok
        if not ok: st["retry"] = time.time() + 300
        return ok

    ctx["ticket_ext_ensure"] = ensure

    # ── Helpers ─────────────────────────────────────────────────────────
    def _ok_ticket():
        return H("logged_in")() and H("has_module")("ticket")

    def _parse_dt(v):
        if not v: return None
        v = str(v).strip().replace("T", " ")
        for fmt, n in (("%Y-%m-%d %H:%M:%S", 19), ("%Y-%m-%d %H:%M", 16), ("%Y-%m-%d", 10)):
            try:
                return dt.datetime.strptime(v[:n], fmt)
            except ValueError:
                continue
        return None

    def _fmt(rows):
        for r in rows:
            for k, v in list(r.items()):
                if isinstance(v, (dt.datetime, dt.date)): r[k] = v.strftime("%Y-%m-%d %H:%M") if isinstance(v, dt.datetime) else v.isoformat()
                elif v is not None and type(v).__name__ == "Decimal": r[k] = float(v)
        return rows

    def _log(cur, tid, action, content, old=None, new=None):
        cur.execute("""INSERT INTO ticket_logs (ticket_id,action_type,content,old_status,new_status,created_by)
            VALUES (%s,%s,%s,%s,%s,%s)""", (tid, action, content, old, new, session.get("user_id")))

    def _hm(d):
        return d.strftime("%H:%M %d/%m/%Y") if d else ""

    def _pause_sla(cur, t, minutes, why):
        """Lui han khac phuc them `minutes` phut (cho KH). Khong lui khi SLA da vi pham / da xong."""
        if minutes <= 0 or not t.get("sla_resolve_due") or t.get("sla_resolve_breached") \
                or t.get("status") in ("resolved", "closed", "cancelled"):
            return 0
        cur.execute("""UPDATE tickets SET sla_resolve_due_orig=COALESCE(sla_resolve_due_orig, sla_resolve_due),
            sla_resolve_due=DATE_ADD(sla_resolve_due, INTERVAL %s MINUTE),
            sla_paused_minutes=COALESCE(sla_paused_minutes,0)+%s WHERE id=%s""", (minutes, minutes, t["id"]))
        h, m = divmod(minutes, 60)
        _log(cur, t["id"], "sla_pause", f"Tạm dừng SLA khắc phục {h} giờ {m} phút — {why}")
        return minutes

    # ── Lich hen ────────────────────────────────────────────────────────
    @app.route("/ticket/api/tickets/<int:tid>/appointments")
    def api_ticket_appointments(tid):
        if not _ok_ticket(): return jsonify({"ok": False}), 401
        if not ensure(): return jsonify({"ok": True, "data": []})
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            cur.execute("""SELECT a.*, u.full_name AS technician_name, b.full_name AS created_by_name FROM ticket_appointments a
                LEFT JOIN users u ON a.technician_user_id=u.id LEFT JOIN users b ON a.created_by=b.id
                WHERE a.ticket_id=%s ORDER BY a.id DESC""", (tid,))
            rows = _fmt(cur.fetchall())
        finally:
            cur.close(); c.close()
        return jsonify({"ok": True, "data": rows})

    @app.route("/ticket/api/tickets/<int:tid>/appointments", methods=["POST"])
    def api_ticket_appointment_create(tid):
        """Hen lich / doi lich. Da co lich dang hieu luc -> doi lich (bat buoc ly do)."""
        if not _ok_ticket(): return jsonify({"ok": False}), 401
        if "cskh_can" in ctx and not H("cskh_can")("ticket_process"):
            return jsonify({"ok": False, "error": "Không có quyền xử lý ticket (Cấu hình chung › Phân quyền)"}), 403
        if H("is_readonly")(): return jsonify({"ok": False, "error": "Tài khoản chỉ xem"}), 403
        if not ensure(): return jsonify({"ok": False, "error": "CSDL đang cập nhật, thử lại sau ít phút"})
        d = request.json or {}
        starts = _parse_dt(d.get("starts_at"))
        ends = _parse_dt(d.get("ends_at"))
        if not starts:
            return jsonify({"ok": False, "error": "Chọn thời gian hẹn"})
        if ends and ends <= starts:
            return jsonify({"ok": False, "error": "Giờ kết thúc phải sau giờ bắt đầu"})
        mode = d.get("mode") if d.get("mode") in ("onsite", "remote") else "onsite"
        tech = int(d.get("technician_user_id") or 0) or None
        cust_req = 1 if d.get("customer_requested") else 0
        reason = (d.get("reason") or "").strip()
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            cur.execute("SELECT * FROM tickets WHERE id=%s", (tid,))
            t = cur.fetchone()
            if not t: return jsonify({"ok": False, "error": "Không tìm thấy ticket"}), 404
            if t["status"] in ("closed", "cancelled"):
                return jsonify({"ok": False, "error": "Ticket đã đóng"})
            cur.execute("SELECT * FROM ticket_appointments WHERE ticket_id=%s AND status='scheduled' ORDER BY id DESC LIMIT 1", (tid,))
            prev = cur.fetchone()
            if prev and not reason:
                return jsonify({"ok": False, "error": "Đang có lịch hẹn — nhập lý do dời lịch"})
            now = dt.datetime.now()
            paused = 0
            if cust_req:
                base = prev["starts_at"] if prev else now
                mins = int((starts - max(base, now)).total_seconds() // 60) if prev else int((starts - now).total_seconds() // 60)
                paused = _pause_sla(cur, t, mins, ("KH yêu cầu dời lịch: " + reason) if prev else "KH hẹn xử lý vào " + _hm(starts))
            if prev:
                cur.execute("UPDATE ticket_appointments SET status='rescheduled', reason=%s WHERE id=%s", (reason, prev["id"]))
            tech = tech or (prev or {}).get("technician_user_id") or t.get("assigned_to")
            cur.execute("""INSERT INTO ticket_appointments (ticket_id, starts_at, ends_at, mode, technician_user_id, contact_name,
                contact_phone, address, note, customer_requested, sla_paused_minutes, created_by)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (tid, starts, ends, mode, tech, (d.get("contact_name") or "").strip()[:150], (d.get("contact_phone") or "").strip()[:50],
                 (d.get("address") or "").strip()[:600], (d.get("note") or "").strip(), cust_req, paused, session.get("user_id")))
            aid = cur.lastrowid
            if tech and not t.get("assigned_to"):
                cur.execute("""UPDATE tickets SET assigned_to=%s, assigned_by=%s, assigned_at=NOW(), status=IF(status='open','assigned',status),
                    first_response_at=COALESCE(first_response_at, NOW()) WHERE id=%s""", (tech, session.get("user_id"), tid))
            cur.execute("SELECT full_name FROM users WHERE id=%s", (tech,)) if tech else None
            tn = (cur.fetchone() or {}).get("full_name", "") if tech else ""
            what = "Dời lịch hẹn" if prev else "Hẹn lịch xử lý"
            _log(cur, tid, "appointment", f"{what} {'tại chỗ' if mode == 'onsite' else 'từ xa'}: {_hm(starts)}"
                 + (f" – {ends.strftime('%H:%M')}" if ends else "") + (f" · KTV {tn}" if tn else "")
                 + (" · theo yêu cầu KH" if cust_req else "") + (f" · Lý do: {reason}" if prev else "")
                 + (f" · {d.get('note')}" if d.get("note") else ""))
            # WO su co dang mo cua ticket: cap nhat gio hen
            if mode == "onsite":
                cur.execute("""UPDATE work_orders SET scheduled_at=%s WHERE ticket_id=%s AND status IN ('pending','in_progress')""", (starts, tid))
            c.commit()
        finally:
            cur.close(); c.close()
        if tech and tech != session.get("user_id"):
            H("notify")(tech, "ticket_appointment", f"{'Dời lịch' if prev else 'Lịch hẹn'} xử lý {t['ticket_no']}: {_hm(starts)}",
                        (t.get("title") or "") + (f" — {d.get('address')}" if d.get("address") else ""), f"/ticket/{tid}")
        H("log_action")(f"Hẹn lịch ticket {t['ticket_no']}", "tickets", tid)
        return jsonify({"ok": True, "id": aid, "sla_paused_minutes": paused})

    @app.route("/ticket/api/appointments/<int:aid>/status", methods=["PUT"])
    def api_ticket_appointment_status(aid):
        if not _ok_ticket(): return jsonify({"ok": False}), 401
        if H("is_readonly")(): return jsonify({"ok": False, "error": "Tài khoản chỉ xem"}), 403
        if not ensure(): return jsonify({"ok": False, "error": "CSDL đang cập nhật"})
        d = request.json or {}
        stt = d.get("status")
        if stt not in ("done", "cancelled", "missed"):
            return jsonify({"ok": False, "error": "Trạng thái không hợp lệ"})
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            cur.execute("SELECT * FROM ticket_appointments WHERE id=%s", (aid,))
            a = cur.fetchone()
            if not a: return jsonify({"ok": False, "error": "Không tìm thấy lịch hẹn"}), 404
            if a["status"] != "scheduled": return jsonify({"ok": False, "error": "Lịch hẹn đã đóng"})
            cur.execute("UPDATE ticket_appointments SET status=%s, reason=%s WHERE id=%s", (stt, (d.get("note") or "").strip() or a.get("reason"), aid))
            _log(cur, a["ticket_id"], "appointment", {"done": "Đã thực hiện lịch hẹn", "cancelled": "Hủy lịch hẹn", "missed": "Lỡ hẹn"}[stt]
                 + f" {_hm(a['starts_at'])}" + (f" — {d.get('note')}" if d.get("note") else ""))
            c.commit()
        finally:
            cur.close(); c.close()
        return jsonify({"ok": True})

    @app.route("/ticket/api/appointments")
    def api_ticket_appointments_by_day():
        """Lich hen theo ngay (mac dinh hom nay) - dashboard ho tro / KTV."""
        if not _ok_ticket(): return jsonify({"ok": False}), 401
        if not ensure(): return jsonify({"ok": True, "data": []})
        day = request.args.get("date") or dt.date.today().isoformat()
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            q = """SELECT a.*, t.ticket_no, t.title, t.priority, t.status AS ticket_status, cu.name AS customer_name, u.full_name AS technician_name
                FROM ticket_appointments a JOIN tickets t ON a.ticket_id=t.id JOIN customers cu ON t.customer_id=cu.id
                LEFT JOIN users u ON a.technician_user_id=u.id WHERE a.status='scheduled' AND DATE(a.starts_at)=%s"""
            args = [day]
            if H("get_role")() == "technician":
                q += " AND a.technician_user_id=%s"; args.append(session.get("user_id"))
            cur.execute(q + " ORDER BY a.starts_at", args)
            rows = _fmt(cur.fetchall())
        finally:
            cur.close(); c.close()
        return jsonify({"ok": True, "data": rows})

    # ── WO su co ────────────────────────────────────────────────────────
    def _ticket_address(cur, t):
        """Dia chi mac dinh: site cua thiet bi loi -> site cua ticket -> dia chi lap dat / tru so KH."""
        sid = None
        if t.get("serial_item_id"):
            cur.execute("SELECT site_id FROM serial_items WHERE id=%s", (t["serial_item_id"],))
            sid = (cur.fetchone() or {}).get("site_id")
        sid = sid or t.get("site_id")
        if sid:
            cur.execute("SELECT address, province FROM customer_sites WHERE id=%s", (sid,))
            s = cur.fetchone()
            if s and s.get("address"):
                return ", ".join(x for x in (s["address"], s.get("province")) if x)
        cur.execute("SELECT * FROM customers WHERE id=%s", (t["customer_id"],))
        cu = cur.fetchone() or {}
        return cu.get("install_address") or cu.get("address") or ""

    @app.route("/ticket/api/tickets/<int:tid>/workorder", methods=["POST"])
    def api_ticket_create_wo(tid):
        if not _ok_ticket(): return jsonify({"ok": False}), 401
        if "cskh_can" in ctx and not H("cskh_can")("ticket_wo"):
            return jsonify({"ok": False, "error": "Không có quyền tạo WO sự cố (Cấu hình chung › Phân quyền)"}), 403
        if H("is_readonly")(): return jsonify({"ok": False, "error": "Tài khoản chỉ xem"}), 403
        if not ensure(): return jsonify({"ok": False, "error": "CSDL đang cập nhật, thử lại sau ít phút"})
        d = request.json or {}
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            cur.execute("""SELECT t.*, cu.name AS customer_name FROM tickets t JOIN customers cu ON t.customer_id=cu.id WHERE t.id=%s""", (tid,))
            t = cur.fetchone()
            if not t: return jsonify({"ok": False, "error": "Không tìm thấy ticket"}), 404
            if t["status"] in ("resolved", "closed", "cancelled"):
                return jsonify({"ok": False, "error": "Ticket đã khắc phục / đóng"})
            cur.execute("SELECT id FROM service_types WHERE code='suco' LIMIT 1")
            stp = cur.fetchone()
            if not stp: return jsonify({"ok": False, "error": "Chưa có loại WO 'Xử lý sự cố' (service_types.code='suco')"})
            tech = int(d.get("technician_user_id") or 0) or t.get("assigned_to")
            if not tech: return jsonify({"ok": False, "error": "Chọn KTV xử lý"})
            # Mot ticket co the can NHIEU WO (nhieu diem A/B, nhieu KTV, quay lai lan 2...).
            # Chi chan WO TRUNG: cung KTV dang co WO chua xong cho ticket nay (thuong do bam 2 lan).
            # Con WO khac dang mo -> hoi xac nhan (confirm_multi) de tranh tao nham.
            cur.execute("""SELECT wo.wo_code, wo.technician_user_id, u.full_name FROM work_orders wo LEFT JOIN users u ON wo.technician_user_id=u.id
                WHERE wo.ticket_id=%s AND wo.status IN ('pending','in_progress','pending_allocation') ORDER BY wo.id""", (tid,))
            open_wos = cur.fetchall()
            dup = next((w for w in open_wos if w["technician_user_id"] == tech), None)
            if dup:
                return jsonify({"ok": False, "error": f"KTV {dup.get('full_name') or ''} đang có WO {dup['wo_code']} chưa hoàn tất cho ticket này — "
                                                       "cập nhật WO đó hoặc chọn KTV khác"})
            if open_wos and not d.get("confirm_multi"):
                lst = ", ".join(f"{w['wo_code']} ({w.get('full_name') or 'chưa giao'})" for w in open_wos)
                return jsonify({"ok": False, "need_confirm": True, "open_wos": [w["wo_code"] for w in open_wos],
                                "error": f"Ticket đang có WO chưa hoàn tất: {lst}. Vẫn tạo thêm WO cho KTV khác?"})
            cur.execute("""SELECT * FROM ticket_appointments WHERE ticket_id=%s AND status='scheduled' AND mode='onsite' ORDER BY id DESC LIMIT 1""", (tid,))
            ap = cur.fetchone() or {}
            sched = _parse_dt(d.get("scheduled_at")) or ap.get("starts_at")
            addr = (d.get("address") or "").strip() or ap.get("address") or _ticket_address(cur, t)
            phone = (d.get("customer_phone") or "").strip() or ap.get("contact_phone") or ""
            notes = f"[{t['ticket_no']} · {t['priority']}] {t.get('title') or ''}\n{t.get('description') or ''}".strip()
            if d.get("notes"): notes += "\n— " + d["notes"].strip()
            wo_code = H("gen_doc_no")("WO")
            cur.execute("""INSERT INTO work_orders (wo_code, service_type_id, customer_name, customer_phone, address, technician_user_id,
                notes, status, sla_deadline, scheduled_at, ticket_id)
                VALUES (%s,%s,%s,%s,%s,%s,%s,'pending',%s,%s,%s)""",
                (wo_code, stp["id"], t["customer_name"], phone, addr[:600], tech, notes,
                 # han WO (ngay) = ngay han khac phuc SLA cua ticket
                 t["sla_resolve_due"].date() if isinstance(t.get("sla_resolve_due"), dt.datetime) else t.get("sla_resolve_due"), sched, tid))
            wid = cur.lastrowid
            cur.execute("""UPDATE tickets SET assigned_to=COALESCE(assigned_to,%s), status=IF(status IN ('open','assigned'),'in_progress',status),
                first_response_at=COALESCE(first_response_at, NOW()) WHERE id=%s""", (tech, tid))
            cur.execute("SELECT full_name FROM users WHERE id=%s", (tech,))
            tn = (cur.fetchone() or {}).get("full_name", "")
            _log(cur, tid, "onsite", f"Tạo WO sự cố {wo_code} — KTV {tn}" + (f", hẹn {_hm(sched)}" if sched else ""), t["status"],
                 "in_progress" if t["status"] in ("open", "assigned") else t["status"])
            c.commit()
        finally:
            cur.close(); c.close()
        H("notify")(tech, "wo_assigned", f"WO sự cố {wo_code} ({t['ticket_no']})", (t.get("title") or "") + (f" — {addr}" if addr else ""), f"/wms/workorders/{wid}")
        H("log_action")(f"Tạo WO sự cố {wo_code} từ ticket {t['ticket_no']}", "work_orders", wid)
        return jsonify({"ok": True, "id": wid, "wo_code": wo_code})

    @app.route("/ticket/api/tickets/<int:tid>/workorders")
    def api_ticket_wos(tid):
        if not _ok_ticket(): return jsonify({"ok": False}), 401
        if not ensure(): return jsonify({"ok": True, "data": [], "replacements": []})
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            cur.execute("""SELECT wo.id, wo.wo_code, wo.status, wo.scheduled_at, wo.completed_at, wo.incident_result, u.full_name AS technician_name
                FROM work_orders wo LEFT JOIN users u ON wo.technician_user_id=u.id WHERE wo.ticket_id=%s ORDER BY wo.id DESC""", (tid,))
            wos = _fmt(cur.fetchall())
            cur.execute("""SELECT r.*, so.serial AS old_serial, sn.serial AS new_serial, po.name AS old_product, pn.name AS new_product,
                    m1.doc_no AS rec_doc, m2.doc_no AS out_doc, w.wo_code
                FROM wo_replacements r JOIN serial_items so ON r.old_serial_id=so.id LEFT JOIN products po ON so.product_id=po.id
                LEFT JOIN serial_items sn ON r.new_serial_id=sn.id LEFT JOIN products pn ON sn.product_id=pn.id
                LEFT JOIN stock_movements m1 ON r.rec_movement_id=m1.id LEFT JOIN stock_movements m2 ON r.out_movement_id=m2.id
                LEFT JOIN work_orders w ON r.wo_id=w.id WHERE r.ticket_id=%s ORDER BY r.id""", (tid,))
            reps = _fmt(cur.fetchall())
            for r in reps:
                if r.get("rma_id"):
                    cur.execute("SELECT ticket_no, status FROM rma_tickets WHERE id=%s", (r["rma_id"],))
                    x = cur.fetchone() or {}
                    r["rma_no"], r["rma_status"] = x.get("ticket_no"), x.get("status")
        finally:
            cur.close(); c.close()
        return jsonify({"ok": True, "data": wos, "replacements": reps})

    # ── Thiet bi cua KH / kho KTV ──────────────────────────────────────
    @app.route("/wms/api/workorders/<int:wo_id>/incident-devices")
    def api_incident_devices(wo_id):
        """Thiet bi dang lap cho KH cua WO su co + serial kha dung trong kho KTV."""
        if not H("logged_in")(): return jsonify({"ok": False}), 401
        if not ensure(): return jsonify({"ok": True, "installed": [], "stock": []})
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            cur.execute("""SELECT wo.*, t.customer_id, t.serial_item_id FROM work_orders wo LEFT JOIN tickets t ON wo.ticket_id=t.id WHERE wo.id=%s""", (wo_id,))
            wo = cur.fetchone()
            if not wo: return jsonify({"ok": False, "error": "Không tìm thấy WO"}), 404
            installed = []
            if wo.get("customer_id"):
                cur.execute("SELECT contract_no FROM contracts WHERE customer_id=%s AND contract_no IS NOT NULL", (wo["customer_id"],))
                nos = [r["contract_no"] for r in cur.fetchall() if r["contract_no"]]
                cur.execute("SELECT id FROM customer_sites WHERE customer_id=%s", (wo["customer_id"],))
                sids = [r["id"] for r in cur.fetchall()]
                conds, args = [], []
                if nos: conds.append("si.contract_id IN (" + ",".join(["%s"] * len(nos)) + ")"); args += nos
                if sids: conds.append("si.site_id IN (" + ",".join(["%s"] * len(sids)) + ")"); args += sids
                if wo.get("serial_item_id"): conds.append("si.id=%s"); args.append(wo["serial_item_id"])
                if conds:
                    cur.execute(f"""SELECT si.id, si.serial, si.mac, si.subscriber_id, si.status, p.name AS product_name FROM serial_items si
                        JOIN products p ON si.product_id=p.id WHERE si.status='installed' AND ({' OR '.join(conds)}) ORDER BY p.name, si.serial""", args)
                    installed = cur.fetchall()
            stock = []
            cur.execute("SELECT warehouse_id FROM users WHERE id=%s", (wo.get("technician_user_id"),))
            wh = (cur.fetchone() or {}).get("warehouse_id")
            ktv_wh = wh
            # Admin bo sung thiet bi / vat tu cho WO da hoan tat: duoc chon kho xuat khac kho KTV
            warehouses = []
            if H("is_admin")():
                if request.args.get("warehouse_id"):
                    wh = int(request.args["warehouse_id"])
                cur.execute("SELECT id, name FROM warehouses WHERE COALESCE(active,1)=1 ORDER BY name")
                warehouses = cur.fetchall()
            if wh:
                cur.execute("""SELECT si.id, si.serial, si.mac, p.name AS product_name, si.product_id FROM serial_items si JOIN products p ON si.product_id=p.id
                    WHERE si.warehouse_id=%s AND si.status IN ('in_stock','allocated') ORDER BY p.name, si.serial""", (wh,))
                stock = cur.fetchall()
                cur.execute("""SELECT p.id AS product_id, p.name AS product_name, p.uom, sb.quantity FROM stock_balance sb JOIN products p ON sb.product_id=p.id
                    WHERE sb.warehouse_id=%s AND sb.quantity>0 AND p.group_type='B' ORDER BY p.name""", (wh,))
                consumables = _fmt(cur.fetchall())
                # Cap (nhom C): tong chieu dai con lai tren cac cuon trong kho KTV
                cur.execute("""SELECT p.id AS product_id, p.name AS product_name, p.uom, SUM(cr.length_remaining) AS length
                    FROM cable_rolls cr JOIN products p ON cr.product_id=p.id
                    WHERE cr.warehouse_id=%s AND cr.status='active' AND cr.length_remaining>0 GROUP BY p.id, p.name, p.uom ORDER BY p.name""", (wh,))
                cables = _fmt(cur.fetchall())
            else:
                consumables, cables = [], []
            contract_no = None
            if wo.get("ticket_id"):
                cur.execute("SELECT c.contract_no FROM tickets t JOIN contracts c ON t.contract_id=c.id WHERE t.id=%s", (wo["ticket_id"],))
                contract_no = (cur.fetchone() or {}).get("contract_no")
            other_open = []
            if wo.get("ticket_id"):
                cur.execute("""SELECT wo_code FROM work_orders WHERE ticket_id=%s AND id<>%s
                    AND status IN ('pending','in_progress','pending_allocation') ORDER BY id""", (wo["ticket_id"], wo_id))
                other_open = [r["wo_code"] for r in cur.fetchall()]
        finally:
            cur.close(); c.close()
        return jsonify({"ok": True, "installed": installed, "stock": stock, "consumables": consumables, "cables": cables,
                        "contract_no": contract_no, "has_warehouse": bool(wh),
                        "other_open_wos": other_open, "status": wo.get("status"), "warehouse_id": wh, "ktv_warehouse_id": ktv_wh,
                        "warehouses": warehouses, "can_supplement": H("is_admin")() and wo.get("status") == "completed"})

    @app.route("/wms/api/workorders/<int:wo_id>/incident-complete", methods=["POST"])
    def api_incident_complete(wo_id):
        """Hoan tat WO su co: ket qua + thay thiet bi (thu hoi / xuat) + RMA + vat tu tieu hao -> ticket Da khac phuc."""
        if not H("logged_in")(): return jsonify({"ok": False}), 401
        if H("is_readonly")(): return jsonify({"ok": False, "error": "Tài khoản chỉ xem"}), 403
        if not ensure(): return jsonify({"ok": False, "error": "CSDL đang cập nhật, thử lại sau ít phút"})
        d = request.json or {}
        result = (d.get("result") or "").strip()
        root = (d.get("root_cause") or "").strip()
        reps = [r for r in (d.get("replacements") or []) if r.get("old_serial_id")]
        cons = [m for m in (d.get("consumables") or []) if m.get("product_id") and float(m.get("quantity") or 0) > 0]
        # Lap THEM thiet bi moi (khong thay the thiet bi cu) va cap (nhom C) dung khi xu ly su co
        adds = [x for x in (d.get("new_devices") or []) if x.get("serial_id")]
        cabs = [x for x in (d.get("cables") or []) if x.get("product_id") and float(x.get("length") or 0) > 0]
        supplement = bool(d.get("supplement"))
        if not result:
            return jsonify({"ok": False, "error": "Nhập lý do bổ sung" if supplement else "Nhập kết quả xử lý"})
        c = get_db(); cur = c.cursor(dictionary=True)
        uid = session.get("user_id")
        try:
            cur.execute("""SELECT wo.*, st.code AS svc_code FROM work_orders wo JOIN service_types st ON wo.service_type_id=st.id WHERE wo.id=%s""", (wo_id,))
            wo = cur.fetchone()
            if not wo: return jsonify({"ok": False, "error": "Không tìm thấy WO"}), 404
            if wo["svc_code"] != "suco" and not wo.get("ticket_id"):
                return jsonify({"ok": False, "error": "Không phải WO sự cố"})
            if supplement:
                # Admin bo sung thiet bi / vat tu KTV quen khai cho WO su co DA HOAN TAT (khong doi trang thai WO / ticket)
                if not H("is_admin")():
                    return jsonify({"ok": False, "error": "Chỉ Quản trị (admin) được bổ sung thiết bị / vật tư cho WO đã hoàn tất"}), 403
                if wo["status"] != "completed":
                    return jsonify({"ok": False, "error": "Chỉ bổ sung cho WO đã hoàn tất — WO đang xử lý thì KTV khai khi bấm Hoàn tất"})
                if not (reps or adds or cons or cabs):
                    return jsonify({"ok": False, "error": "Chưa khai thiết bị / vật tư / cáp nào để bổ sung"})
            else:
                if wo["status"] != "in_progress":
                    return jsonify({"ok": False, "error": "Bấm Bắt đầu thực hiện trước khi hoàn tất"})
                if not (H("is_super")() or H("get_role")() in ("team_leader", "coordinator") or uid == wo["technician_user_id"]):
                    return jsonify({"ok": False, "error": "Chỉ KTV được phân công (hoặc Trưởng nhóm/Điều phối/Admin) mới hoàn tất WO này"}), 403
                cur.execute("SELECT COUNT(*) AS n FROM wo_attachments WHERE wo_id=%s AND kind IN ('photo','handover')", (wo_id,))
                if not cur.fetchone()["n"]:
                    return jsonify({"ok": False, "error": "Tải lên ít nhất 1 ảnh hiện trường / biên bản trước khi hoàn tất"})
            wh = None
            if reps or cons or adds or cabs:
                cur.execute("SELECT warehouse_id FROM users WHERE id=%s", (wo["technician_user_id"],))
                wh = (cur.fetchone() or {}).get("warehouse_id")
                if supplement and d.get("warehouse_id"):
                    wh = int(d["warehouse_id"])   # admin chon kho xuat khac kho KTV
                if not wh:
                    return jsonify({"ok": False, "error": "KTV chưa được gán kho — báo Admin gán kho trước khi khai thiết bị / vật tư"})
            t = None
            if wo.get("ticket_id"):
                cur.execute("SELECT * FROM tickets WHERE id=%s", (wo["ticket_id"],))
                t = cur.fetchone()
            ref = t["ticket_no"] if t else wo["wo_code"]
            done = []
            seen = set()
            for r in reps:
                oid = int(r["old_serial_id"]); nid = int(r.get("new_serial_id") or 0) or None
                if oid in seen or (nid and nid in seen):
                    return jsonify({"ok": False, "error": "Một serial bị khai 2 lần"})
                seen.update([oid] + ([nid] if nid else []))
                cur.execute("SELECT * FROM serial_items WHERE id=%s", (oid,))
                old = cur.fetchone()
                if not old or old["status"] != "installed":
                    return jsonify({"ok": False, "error": f"Thiết bị cũ {old['serial'] if old else oid} không ở trạng thái Đã lắp đặt"})
                new = None
                if nid:
                    cur.execute("SELECT * FROM serial_items WHERE id=%s", (nid,))
                    new = cur.fetchone()
                    if not new or new["warehouse_id"] != wh or new["status"] not in ("in_stock", "allocated"):
                        return jsonify({"ok": False, "error": f"Thiết bị thay mới {new['serial'] if new else nid} không có trong kho của KTV"})
                # 1. Thu hoi thiet bi cu ve kho KTV
                rec_no = H("gen_doc_no")("REC")
                cur.execute("""INSERT INTO stock_movements (doc_no,type,to_warehouse_id,ref_doc,status,notes,created_by)
                    VALUES (%s,'recovery',%s,%s,'confirmed',%s,%s)""",
                    (rec_no, wh, f"{ref}/{wo['wo_code']}", f"Thu hồi thiết bị lỗi {old['serial']} ({wo['wo_code']})", uid))
                rec_id = cur.lastrowid
                cur.execute("INSERT INTO movement_lines (movement_id,product_id,serial_item_id,quantity) VALUES (%s,%s,%s,1)", (rec_id, old["product_id"], oid))
                cur.execute("UPDATE serial_items SET status='recovered', warehouse_id=%s, technician_user_id=%s WHERE id=%s", (wh, wo["technician_user_id"], oid))
                out_id = None
                if new:
                    # 2. Xuat thiet bi moi lap cho dung thue bao / hop dong / dia diem cua thiet bi cu
                    out_no = H("gen_doc_no")("OUT")
                    cur.execute("""INSERT INTO stock_movements (doc_no,type,from_warehouse_id,ref_doc,status,notes,created_by)
                        VALUES (%s,'outbound',%s,%s,'confirmed',%s,%s)""",
                        (out_no, wh, f"{ref}/{wo['wo_code']}", f"Thay thế {old['serial']} → {new['serial']} ({wo['wo_code']})", uid))
                    out_id = cur.lastrowid
                    cur.execute("INSERT INTO movement_lines (movement_id,product_id,serial_item_id,quantity) VALUES (%s,%s,%s,1)", (out_id, new["product_id"], nid))
                    sets, args = ["status='installed'", "subscriber_id=%s", "contract_id=%s", "technician_user_id=%s"], [old.get("subscriber_id"), old.get("contract_id"), wo["technician_user_id"]]
                    if "site_id" in old:
                        sets.append("site_id=%s"); args.append(old.get("site_id"))
                    cur.execute(f"UPDATE serial_items SET {', '.join(sets)} WHERE id=%s", args + [nid])
                    cur.execute("UPDATE serial_items SET subscriber_id=NULL WHERE id=%s", (oid,))
                # 3. RMA cho thiet bi loi
                rma_id = None
                if r.get("rma"):
                    issue = (r.get("issue") or "").strip() or result
                    rma_no = H("gen_doc_no")("RMA")
                    cur.execute("SHOW COLUMNS FROM rma_tickets LIKE 'support_ticket_id'")
                    has_link = bool(cur.fetchall())
                    cur.execute(f"""INSERT INTO rma_tickets (ticket_no,serial_item_id,issue_description,created_by{',support_ticket_id' if has_link else ''})
                        VALUES (%s,%s,%s,%s{',%s' if has_link else ''})""",
                        (rma_no, oid, f"[{ref}] {issue}", uid) + ((t["id"] if t else None,) if has_link else ()))
                    rma_id = cur.lastrowid
                    cur.execute("UPDATE serial_items SET status='rma' WHERE id=%s", (oid,))
                cur.execute("""INSERT INTO wo_replacements (wo_id,ticket_id,old_serial_id,new_serial_id,rec_movement_id,out_movement_id,rma_id,issue,created_by)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""", (wo_id, t["id"] if t else None, oid, nid, rec_id, out_id, rma_id, (r.get("issue") or "").strip(), uid))
                done.append(f"{old['serial']}" + (f" → {new['serial']}" if new else " (thu hồi)") + (" · RMA" if rma_id else ""))
            # Xuat dung tu kho KTV (thiet bi lap them, vat tu tieu hao, cap): 1 phieu xuat cho ca WO
            used = []
            mov = {"id": None}

            def out_mov():
                if not mov["id"]:
                    no = H("gen_doc_no")("OUT")
                    cur.execute("""INSERT INTO stock_movements (doc_no,type,from_warehouse_id,ref_doc,status,notes,created_by)
                        VALUES (%s,'outbound',%s,%s,'confirmed',%s,%s)""",
                        (no, wh, (f"{ref}/{wo['wo_code']}" if ref != wo["wo_code"] else ref)[:50], f"Xuất dùng xử lý sự cố {wo['wo_code']}", uid))
                    mov["id"] = cur.lastrowid
                return mov["id"]
            cno = None
            if t and t.get("contract_id"):
                cur.execute("SELECT contract_no FROM contracts WHERE id=%s", (t["contract_id"],))
                cno = (cur.fetchone() or {}).get("contract_no")
            for x in adds:
                sid = int(x["serial_id"])
                if sid in seen:
                    return jsonify({"ok": False, "error": "Một serial bị khai 2 lần"})
                seen.add(sid)
                cur.execute("SELECT si.*, p.name AS pname FROM serial_items si JOIN products p ON si.product_id=p.id WHERE si.id=%s FOR UPDATE", (sid,))
                si = cur.fetchone()
                if not si or si["warehouse_id"] != wh or si["status"] not in ("in_stock", "allocated"):
                    return jsonify({"ok": False, "error": f"Thiết bị {si['serial'] if si else sid} không có trong kho của KTV"})
                sub, sub_err = ctx["resolve_wo_subscriber"](cur, wo_id, x.get("subscriber_id"), session.get("user_id"))
                if sub_err:
                    return jsonify({"ok": False, "error": sub_err})
                cur.execute("""UPDATE serial_items SET status='installed', subscriber_id=%s, contract_id=%s, technician_user_id=%s WHERE id=%s""",
                            (sub, cno, wo["technician_user_id"], sid))
                cur.execute("INSERT INTO movement_lines (movement_id,product_id,serial_item_id,quantity) VALUES (%s,%s,%s,1)", (out_mov(), si["product_id"], sid))
                cur.execute("INSERT INTO wo_materials (wo_id,product_id,serial_item_id,quantity,action,status) VALUES (%s,%s,%s,1,'used','allocated')",
                            (wo_id, si["product_id"], sid))
                used.append(f"{si['pname']} {si['serial']} (lắp thêm)")
            for x in cabs:
                pid = int(x["product_id"]); need = float(x["length"])
                cur.execute("SELECT name, group_type FROM products WHERE id=%s", (pid,))
                p = cur.fetchone()
                if not p or p["group_type"] != "C":
                    return jsonify({"ok": False, "error": "Cáp không hợp lệ"})
                cur.execute("""SELECT id, length_remaining FROM cable_rolls WHERE product_id=%s AND warehouse_id=%s AND status='active'
                    AND length_remaining>0 ORDER BY length_remaining DESC FOR UPDATE""", (pid, wh))
                rolls = cur.fetchall()
                have = sum(float(r["length_remaining"]) for r in rolls)
                if have < need:
                    return jsonify({"ok": False, "error": f"Kho KTV không đủ cáp '{p['name']}' (cần {need:g} m, còn {have:g} m)"})
                left = need
                for r in rolls:
                    if left <= 0: break
                    take = min(float(r["length_remaining"]), left)
                    cur.execute("UPDATE cable_rolls SET length_remaining=length_remaining-%s WHERE id=%s", (take, r["id"]))
                    cur.execute("INSERT INTO movement_lines (movement_id,product_id,cable_roll_id,length_used) VALUES (%s,%s,%s,%s)",
                                (out_mov(), pid, r["id"], take))
                    left -= take
                cur.execute("INSERT INTO wo_materials (wo_id,product_id,quantity,length_used,action,status) VALUES (%s,%s,%s,%s,'used','allocated')",
                            (wo_id, pid, need, need))
                used.append(f"{p['name']} {need:g} m")
            # Vat tu tieu hao (nhom B) tu kho KTV
            for m in cons:
                pid = int(m["product_id"]); qty = float(m["quantity"])
                cur.execute("SELECT name, group_type FROM products WHERE id=%s", (pid,))
                p = cur.fetchone()
                if not p or p["group_type"] != "B":
                    return jsonify({"ok": False, "error": "Vật tư tiêu hao không hợp lệ"})
                cur.execute("SELECT COALESCE(quantity,0) AS q FROM stock_balance WHERE product_id=%s AND warehouse_id=%s", (pid, wh))
                have = float((cur.fetchone() or {}).get("q") or 0)
                if have < qty:
                    return jsonify({"ok": False, "error": f"Kho KTV không đủ '{p['name']}' (cần {qty:g}, còn {have:g})"})
                cur.execute("UPDATE stock_balance SET quantity=quantity-%s WHERE product_id=%s AND warehouse_id=%s", (qty, pid, wh))
                cur.execute("INSERT INTO movement_lines (movement_id,product_id,quantity) VALUES (%s,%s,%s)", (out_mov(), pid, qty))
                cur.execute("INSERT INTO wo_materials (wo_id,product_id,quantity,action,status) VALUES (%s,%s,%s,'used','allocated')", (wo_id, pid, qty))
                used.append(f"{p['name']} × {qty:g}")
            summary = result + (f"\nThiết bị: {'; '.join(done)}" if done else "") + (f"\nVật tư: {', '.join(used)}" if used else "")
            if supplement:
                note = f"[Bổ sung {dt.datetime.now():%d/%m/%Y %H:%M} — {session.get('full_name') or 'Admin'}] {summary}"
                cur.execute("UPDATE work_orders SET incident_result=CONCAT(COALESCE(incident_result,''), %s) WHERE id=%s", ("\n" + note, wo_id))
                if t:
                    _log(cur, t["id"], "note", f"Bổ sung thiết bị / vật tư cho WO {wo['wo_code']}: {summary}", t["status"], t["status"])
            else:
                cur.execute("UPDATE work_orders SET status='completed', nghiem_thu_at=NOW(), completed_at=NOW(), incident_result=%s WHERE id=%s",
                            (summary, wo_id))
                # 12/2026: WO su co chi DONG sau happy call (KPI xu ly tinh theo completed_at nhu cu)
                if "happy_call_require" in ctx: H("happy_call_require")(cur, wo_id)
            if not supplement and t:
                cur.execute("UPDATE ticket_appointments SET status='done' WHERE ticket_id=%s AND status='scheduled' AND starts_at<=NOW()+INTERVAL 1 DAY", (t["id"],))
                _log(cur, t["id"], "onsite", f"Hoàn tất WO sự cố {wo['wo_code']}: {summary}", t["status"], t["status"])
                cur.execute("""SELECT wo_code FROM work_orders WHERE ticket_id=%s AND id<>%s
                    AND status IN ('pending','in_progress','pending_allocation')""", (t["id"], wo_id))
                still_open = [r["wo_code"] for r in cur.fetchall()]
                if still_open:
                    _log(cur, t["id"], "note", "Ticket chưa chuyển Đã khắc phục: còn WO chưa hoàn tất " + ", ".join(still_open), t["status"], t["status"])
                if d.get("resolve_ticket", True) and not still_open and t["status"] not in ("resolved", "closed", "cancelled"):
                    cur.execute("""UPDATE tickets SET status='resolved', resolved_at=NOW(), root_cause=%s, resolution=%s,
                        sla_resolve_breached=IF(sla_resolve_due IS NOT NULL AND sla_resolve_due<NOW(),1,COALESCE(sla_resolve_breached,0))
                        WHERE id=%s""", (root or t.get("root_cause") or "", summary, t["id"]))
                    _log(cur, t["id"], "resolved", "Đã khắc phục (từ WO sự cố) — chờ KH xác nhận để đóng ticket", t["status"], "resolved")
            c.commit()
        except Exception:
            c.rollback()
            raise
        finally:
            cur.close(); c.close()
        if supplement:
            H("log_action")(f"Bổ sung thiết bị / vật tư WO sự cố {wo['wo_code']}", "work_orders", wo_id)
            return jsonify({"ok": True, "summary": summary, "supplement": True})
        if t and t.get("created_by") and t["created_by"] != uid:
            H("notify")(t["created_by"], "ticket_resolved", f"{t['ticket_no']} đã khắc phục ({wo['wo_code']})", summary[:200], f"/ticket/{t['id']}")
        H("log_action")(f"Hoàn tất WO sự cố {wo['wo_code']}", "work_orders", wo_id)
        return jsonify({"ok": True, "summary": summary})
