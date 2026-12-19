# -*- coding: utf-8 -*-
"""Kiem ke & Dieu chinh ton kho (phieu KK-...).

Quy trinh:
  1. Tao phieu kiem ke cho 1 kho -> he thong CHOT so ton so sach (snapshot):
     serial dang trong kho, so luong vat tu, chieu dai tung cuon cap.
  2. Thu kho nhap so dem thuc te / quet serial (web hoac app). Serial thua
     (khong co trong so sach kho nay) duoc ghi nhan rieng.
  3. Gui duyet -> moi dong lech bat buoc co ly do.
  4. Admin / Ban Giam Doc duyet -> sinh phieu ADJ (nhap kho cho phan thua,
     xuat kho cho phan thieu) va cap nhat ton. Khong sua thang so ton.
     Tu choi -> tra ve trang thai dang kiem ke de dem lai.

Chenh lech = so dem - so so sach TAI THOI DIEM CHOT, cong/tru vao ton hien
tai khi duyet (dung ca khi kho co phat sinh nhap/xuat sau luc dem).
Bang duoc tao tu dong (CREATE TABLE IF NOT EXISTS) o lan goi dau tien.
"""
import datetime
from flask import request, jsonify, session, redirect

ST_ALL_ROLES = ["admin", "director", "warehouse_central"]      # moi kho
ST_SCOPED_ROLES = ["warehouse_branch", "team_leader"]           # kho minh + kho con
ST_VIEW_ROLES = ["accountant"]                                  # chi xem
ST_APPROVE_ROLES = ["admin", "director"]
REASONS = {"lost": "Mất", "damaged": "Hỏng / thanh lý", "surplus": "Thừa chưa ghi nhận",
           "data_error": "Sai số liệu trước đây", "other": "Khác"}
ST_STATUS = {"counting": "Đang kiểm kê", "reviewing": "Chờ duyệt", "approved": "Đã duyệt & điều chỉnh",
             "cancelled": "Đã hủy"}
BOOK_SERIAL_STATUSES = ("in_stock", "allocated")
BLOCK_SERIAL_STATUSES = ("installed", "rma", "in_transit")


def init(app, ctx):
    H = lambda n: ctx[n]
    _state = {"tables": False, "lost": None}

    def get_db():
        return H("get_db")()

    def _ensure_tables():
        if _state["tables"]:
            return
        c = get_db(); cur = c.cursor()
        cur.execute("""CREATE TABLE IF NOT EXISTS stocktakes (
            id INT AUTO_INCREMENT PRIMARY KEY, st_no VARCHAR(40) NOT NULL, warehouse_id INT NOT NULL,
            status VARCHAR(20) NOT NULL DEFAULT 'counting', scope VARCHAR(255), notes TEXT,
            created_by INT, created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            submitted_by INT, submitted_at DATETIME, approved_by INT, approved_at DATETIME,
            reject_reason VARCHAR(500), adj_in_id INT, adj_out_id INT,
            KEY idx_wh (warehouse_id), KEY idx_status (status))""")
        cur.execute("""CREATE TABLE IF NOT EXISTS stocktake_lines (
            id INT AUTO_INCREMENT PRIMARY KEY, stocktake_id INT NOT NULL, product_id INT NOT NULL,
            mode VARCHAR(12) NOT NULL, cable_roll_id INT NULL, lot_no VARCHAR(60),
            book_qty DECIMAL(16,3) NOT NULL DEFAULT 0, counted_qty DECIMAL(16,3) NULL,
            reason VARCHAR(20), note VARCHAR(500), KEY idx_st (stocktake_id))""")
        cur.execute("""CREATE TABLE IF NOT EXISTS stocktake_serials (
            id INT AUTO_INCREMENT PRIMARY KEY, stocktake_id INT NOT NULL, line_id INT NOT NULL,
            product_id INT NOT NULL, serial VARCHAR(120) NOT NULL, serial_item_id INT NULL,
            expected TINYINT(1) NOT NULL DEFAULT 0, found TINYINT(1) NOT NULL DEFAULT 0,
            found_at DATETIME NULL, found_by INT NULL, note VARCHAR(255),
            KEY idx_st (stocktake_id), KEY idx_serial (stocktake_id, serial))""")
        c.commit(); cur.close(); c.close()
        _state["tables"] = True

    def _lost_status(cur):
        """Serial thieu khi kiem ke -> trang thai 'lost' (Da mat). Neu cot
        status la ENUM chua co 'lost' thi bo sung; khong duoc thi dung
        'disposed' (Da thanh ly) va ghi chu ro 'mat' o dong phieu."""
        if _state["lost"]:
            return _state["lost"]
        st = "lost"
        try:
            cur.execute("SHOW COLUMNS FROM serial_items LIKE 'status'")
            col = cur.fetchone() or {}
            if not isinstance(col, dict):
                col = dict(zip(("Field", "Type", "Null", "Key", "Default", "Extra"), col))
            ctype = col.get("Type") or ""
            if isinstance(ctype, bytes): ctype = ctype.decode()
            if ctype.lower().startswith("enum(") and "'lost'" not in ctype:
                null_sql = "NULL" if col.get("Null") == "YES" else "NOT NULL"
                dflt = col.get("Default")
                if isinstance(dflt, bytes): dflt = dflt.decode()
                dflt_sql = f" DEFAULT '{dflt}'" if dflt else ""
                try:
                    cur.execute(f"ALTER TABLE serial_items MODIFY COLUMN status {ctype[:-1]},'lost') {null_sql}{dflt_sql}")
                except Exception:
                    st = "disposed"
        except Exception:
            pass
        _state["lost"] = st
        return st

    # ── quyen ────────────────────────────────────────────────────────────
    def _role():
        return H("get_role")()

    def _can_view():
        return _role() in ST_ALL_ROLES + ST_SCOPED_ROLES + ST_VIEW_ROLES

    def _can_edit():
        return _role() in ST_ALL_ROLES + ST_SCOPED_ROLES and not H("is_readonly")()

    def _can_approve():
        return _role() in ST_APPROVE_ROLES and not H("is_readonly")()

    def _allowed_wh():
        """None = moi kho; list = cac kho duoc phep."""
        if _role() in ST_SCOPED_ROLES:
            return H("get_team_leader_warehouse_ids")()
        return None

    def _wh_ok(wh_id):
        ids = _allowed_wh()
        return ids is None or int(wh_id) in ids

    def _deny(msg="Không có quyền", code=403):
        return jsonify({"ok": False, "error": msg}), code

    def _num(v):
        return None if v is None else float(v)

    # ── doc phieu ────────────────────────────────────────────────────────
    def _load(cur, st_id):
        cur.execute("""SELECT st.*, w.name as warehouse_name, cu.full_name as creator_name,
                su.full_name as submitter_name, au.full_name as approver_name,
                mi.doc_no as adj_in_no, mo.doc_no as adj_out_no
            FROM stocktakes st JOIN warehouses w ON st.warehouse_id=w.id
            LEFT JOIN users cu ON st.created_by=cu.id LEFT JOIN users su ON st.submitted_by=su.id
            LEFT JOIN users au ON st.approved_by=au.id
            LEFT JOIN stock_movements mi ON st.adj_in_id=mi.id LEFT JOIN stock_movements mo ON st.adj_out_id=mo.id
            WHERE st.id=%s""", (st_id,))
        return cur.fetchone()

    def _detail(cur, st):
        st_id = st["id"]
        cur.execute("""SELECT l.*, p.code as product_code, p.name as product_name, p.uom, p.group_type,
                cr.roll_code
            FROM stocktake_lines l JOIN products p ON l.product_id=p.id
            LEFT JOIN cable_rolls cr ON l.cable_roll_id=cr.id
            WHERE l.stocktake_id=%s ORDER BY FIELD(l.mode,'serial','qty','cable'), p.code, cr.roll_code""", (st_id,))
        lines = cur.fetchall()
        cur.execute("""SELECT s.*, si.status as cur_status, si.warehouse_id as cur_wh, w.name as cur_wh_name
            FROM stocktake_serials s LEFT JOIN serial_items si ON s.serial_item_id=si.id
            LEFT JOIN warehouses w ON si.warehouse_id=w.id
            WHERE s.stocktake_id=%s ORDER BY s.serial""", (st_id,))
        sers = cur.fetchall()
        by_line = {}
        for s in sers:
            s["kind"] = ("ok" if s["expected"] and s["found"] else "missing" if s["expected"]
                         else "new" if not s["serial_item_id"] else "misplaced")
            by_line.setdefault(s["line_id"], []).append(s)
        tot = {"lines": len(lines), "diff_lines": 0, "uncounted": 0, "missing": 0, "surplus": 0, "blocked": 0}
        for l in lines:
            l["book_qty"] = _num(l["book_qty"]); l["counted_qty"] = _num(l["counted_qty"])
            l["reason_label"] = REASONS.get(l.get("reason") or "", "")
            if l["mode"] == "serial":
                ss = by_line.get(l["id"], [])
                l["serials"] = ss
                l["counted_qty"] = float(sum(1 for s in ss if s["found"]))
                l["missing"] = [s["serial"] for s in ss if s["kind"] == "missing"]
                l["surplus"] = [s["serial"] for s in ss if s["kind"] in ("new", "misplaced")]
                l["blocked"] = [s["serial"] for s in ss if s["kind"] == "misplaced" and s.get("cur_status") in BLOCK_SERIAL_STATUSES]
                tot["missing"] += len(l["missing"]); tot["surplus"] += len(l["surplus"]); tot["blocked"] += len(l["blocked"])
                l["diff"] = l["counted_qty"] - l["book_qty"]
                l["has_diff"] = bool(l["missing"] or l["surplus"])
            else:
                if l["counted_qty"] is None:
                    tot["uncounted"] += 1; l["diff"] = None; l["has_diff"] = False
                else:
                    l["diff"] = round(l["counted_qty"] - l["book_qty"], 3); l["has_diff"] = abs(l["diff"]) > 1e-9
            if l["has_diff"]:
                tot["diff_lines"] += 1
        st = dict(st)
        st["status_label"] = ST_STATUS.get(st["status"], st["status"])
        return {"stocktake": st, "lines": lines, "totals": tot, "reasons": REASONS,
                "can_edit": _can_edit() and st["status"] == "counting" and _wh_ok(st["warehouse_id"]),
                "can_approve": _can_approve() and st["status"] == "reviewing",
                "can_cancel": (_can_edit() and st["status"] in ("counting", "reviewing") and _wh_ok(st["warehouse_id"]))
                              or (_can_approve() and st["status"] in ("counting", "reviewing"))}

    def _jsonable(o):
        if isinstance(o, dict):
            return {k: _jsonable(v) for k, v in o.items()}
        if isinstance(o, list):
            return [_jsonable(v) for v in o]
        if isinstance(o, (datetime.datetime, datetime.date)):
            return o.strftime("%Y-%m-%d %H:%M:%S") if isinstance(o, datetime.datetime) else o.isoformat()
        if hasattr(o, "is_finite"):   # Decimal
            return float(o)
        return o

    def _get_editable(cur, st_id):
        st = _load(cur, st_id)
        if not st:
            return None, ("Không tìm thấy phiếu kiểm kê", 404)
        if not _can_edit() or not _wh_ok(st["warehouse_id"]):
            return None, ("Không có quyền với kho này", 403)
        if st["status"] != "counting":
            return None, ("Phiếu không còn ở trạng thái đang kiểm kê", 400)
        return st, None

    # ── TRANG WEB ────────────────────────────────────────────────────────
    @app.route("/wms/stocktakes")
    def stocktakes_page():
        if not H("logged_in")(): return redirect("/wms/login")
        if not _can_view(): return redirect("/wms/dashboard")
        _ensure_tables()
        c = get_db(); cur = c.cursor(dictionary=True)
        ids = _allowed_wh()
        if ids is not None and not ids:
            whs = []
        elif ids is not None:
            cur.execute(f"SELECT id, name FROM warehouses WHERE active=1 AND id IN ({','.join(['%s']*len(ids))}) ORDER BY name", ids)
            whs = cur.fetchall()
        else:
            cur.execute("SELECT id, name FROM warehouses WHERE active=1 ORDER BY name")
            whs = cur.fetchall()
        cur.execute("SELECT code, name FROM product_groups ORDER BY code")
        groups = cur.fetchall()
        cur.close(); c.close()
        return H("render")("main.html", page="stocktakes", st_warehouses=whs, st_groups=groups,
                           st_can_edit=_can_edit(), st_can_approve=_can_approve(), **H("base_ctx")(), error=None)

    @app.route("/wms/stocktakes/<int:st_id>")
    def stocktake_page(st_id):
        if not H("logged_in")(): return redirect("/wms/login")
        if not _can_view(): return redirect("/wms/dashboard")
        return H("render")("main.html", page="stocktake", st_id=st_id, **H("base_ctx")(), error=None)

    # ── API ──────────────────────────────────────────────────────────────
    @app.route("/wms/api/stocktakes")
    def api_st_list():
        if not H("logged_in")(): return _deny("Chưa đăng nhập", 401)
        if not _can_view(): return _deny()
        _ensure_tables()
        where, params = ["1=1"], []
        ids = _allowed_wh()
        if ids is not None:
            if not ids: return jsonify({"ok": True, "data": []})
            where.append(f"st.warehouse_id IN ({','.join(['%s']*len(ids))})"); params += ids
        if request.args.get("status"):
            where.append("st.status=%s"); params.append(request.args["status"])
        if request.args.get("wh"):
            where.append("st.warehouse_id=%s"); params.append(request.args["wh"])
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute(f"""SELECT st.id, st.st_no, st.status, st.scope, st.created_at, st.approved_at, st.warehouse_id,
                w.name as warehouse_name, u.full_name as creator_name,
                (SELECT COUNT(*) FROM stocktake_lines l WHERE l.stocktake_id=st.id) as line_count
            FROM stocktakes st JOIN warehouses w ON st.warehouse_id=w.id LEFT JOIN users u ON st.created_by=u.id
            WHERE {' AND '.join(where)} ORDER BY st.id DESC LIMIT 200""", params)
        rows = cur.fetchall(); cur.close(); c.close()
        for r in rows:
            r["status_label"] = ST_STATUS.get(r["status"], r["status"])
        return jsonify({"ok": True, "data": _jsonable(rows)})

    @app.route("/wms/api/stocktakes", methods=["POST"])
    def api_st_create():
        if not H("logged_in")(): return _deny("Chưa đăng nhập", 401)
        if not _can_edit(): return _deny("Chỉ thủ kho / quản lý kho được lập phiếu kiểm kê")
        _ensure_tables()
        d = request.json or {}
        try:
            wh = int(d.get("warehouse_id") or 0)
        except (TypeError, ValueError):
            wh = 0
        if not wh: return jsonify({"ok": False, "error": "Chọn kho cần kiểm kê"})
        if not _wh_ok(wh): return _deny("Không có quyền với kho này")
        groups = [g for g in (d.get("group_types") or []) if g]
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            cur.execute("SELECT st_no FROM stocktakes WHERE warehouse_id=%s AND status IN ('counting','reviewing') LIMIT 1", (wh,))
            ex = cur.fetchone()
            if ex:
                return jsonify({"ok": False, "error": f"Kho này đang có phiếu kiểm kê {ex['st_no']} chưa hoàn tất"})
            gsql, gpar = "", []
            if groups:
                gsql = f" AND p.group_type IN ({','.join(['%s']*len(groups))})"; gpar = groups
            mode_sql = "COALESCE(pg.stock_mode, CASE p.group_type WHEN 'A' THEN 'serial' WHEN 'C' THEN 'cable' WHEN 'D' THEN 'subscription' ELSE 'qty' END)"
            st_no = H("gen_doc_no")("KK")
            scope = ("Nhóm: " + ", ".join(groups)) if groups else "Toàn bộ kho"
            cur.execute("""INSERT INTO stocktakes (st_no, warehouse_id, status, scope, notes, created_by)
                VALUES (%s,%s,'counting',%s,%s,%s)""", (st_no, wh, scope, (d.get("notes") or "").strip(), session.get("user_id")))
            st_id = cur.lastrowid
            # Nhom A: serial dang trong kho
            cur.execute(f"""SELECT si.id, si.product_id, si.serial FROM serial_items si
                JOIN products p ON si.product_id=p.id LEFT JOIN product_groups pg ON p.group_type=pg.code
                WHERE si.warehouse_id=%s AND si.status IN ('in_stock','allocated') AND {mode_sql}='serial'{gsql}
                ORDER BY si.product_id, si.serial""", [wh] + gpar)
            sers = cur.fetchall()
            line_of = {}
            for s in sers:
                if s["product_id"] not in line_of:
                    cnt = sum(1 for x in sers if x["product_id"] == s["product_id"])
                    cur.execute("""INSERT INTO stocktake_lines (stocktake_id, product_id, mode, book_qty)
                        VALUES (%s,%s,'serial',%s)""", (st_id, s["product_id"], cnt))
                    line_of[s["product_id"]] = cur.lastrowid
                cur.execute("""INSERT INTO stocktake_serials (stocktake_id, line_id, product_id, serial, serial_item_id, expected)
                    VALUES (%s,%s,%s,%s,%s,1)""", (st_id, line_of[s["product_id"]], s["product_id"], s["serial"], s["id"]))
            # Nhom B: vat tu theo so luong
            cur.execute(f"""SELECT sb.product_id, SUM(sb.quantity) as q FROM stock_balance sb
                JOIN products p ON sb.product_id=p.id LEFT JOIN product_groups pg ON p.group_type=pg.code
                WHERE sb.warehouse_id=%s AND {mode_sql}='qty'{gsql}
                GROUP BY sb.product_id HAVING SUM(sb.quantity)<>0""", [wh] + gpar)
            for r in cur.fetchall():
                cur.execute("""INSERT INTO stocktake_lines (stocktake_id, product_id, mode, book_qty)
                    VALUES (%s,%s,'qty',%s)""", (st_id, r["product_id"], r["q"]))
            # Nhom C: tung cuon cap
            cur.execute(f"""SELECT cr.id, cr.product_id, cr.length_remaining, cr.lot_no FROM cable_rolls cr
                JOIN products p ON cr.product_id=p.id LEFT JOIN product_groups pg ON p.group_type=pg.code
                WHERE cr.warehouse_id=%s AND cr.status='active' AND cr.length_remaining>0{gsql}""", [wh] + gpar)
            for r in cur.fetchall():
                cur.execute("""INSERT INTO stocktake_lines (stocktake_id, product_id, mode, cable_roll_id, lot_no, book_qty)
                    VALUES (%s,%s,'cable',%s,%s,%s)""", (st_id, r["product_id"], r["id"], r.get("lot_no"), r["length_remaining"]))
            c.commit()
            H("log_action")("create_stocktake", "stocktakes", st_id, None, {"st_no": st_no, "warehouse_id": wh})
            return jsonify({"ok": True, "id": st_id, "st_no": st_no})
        except Exception as e:
            c.rollback()
            return jsonify({"ok": False, "error": str(e)})
        finally:
            cur.close(); c.close()

    @app.route("/wms/api/stocktakes/warehouses")
    def api_st_warehouses():
        """Kho tai khoan duoc phep kiem ke (cho app)."""
        if not H("logged_in")(): return _deny("Chưa đăng nhập", 401)
        if not _can_view(): return _deny()
        ids = _allowed_wh()
        c = get_db(); cur = c.cursor(dictionary=True)
        if ids is None:
            cur.execute("SELECT id, name FROM warehouses WHERE active=1 ORDER BY name")
            rows = cur.fetchall()
        elif ids:
            cur.execute(f"SELECT id, name FROM warehouses WHERE active=1 AND id IN ({','.join(['%s']*len(ids))}) ORDER BY name", ids)
            rows = cur.fetchall()
        else:
            rows = []
        cur.close(); c.close()
        return jsonify({"ok": True, "data": rows, "can_edit": _can_edit(), "can_approve": _can_approve()})

    @app.route("/wms/api/stocktakes/products")
    def api_st_products():
        """Tim san pham de them dong thua / gan serial moi: ?q=&mode=serial|qty"""
        if not H("logged_in")(): return _deny("Chưa đăng nhập", 401)
        if not _can_view(): return _deny()
        q = (request.args.get("q") or "").strip()
        mode = request.args.get("mode") or ""
        msql = "COALESCE(pg.stock_mode, CASE p.group_type WHEN 'A' THEN 'serial' WHEN 'C' THEN 'cable' WHEN 'D' THEN 'subscription' ELSE 'qty' END)"
        where, par = ["p.active=1"], []
        if q:
            where.append("(p.code LIKE %s OR p.name LIKE %s)"); par += [f"%{q}%", f"%{q}%"]
        if mode in ("serial", "qty"):
            where.append(f"{msql}=%s"); par.append(mode)
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute(f"""SELECT p.id, p.code, p.name, p.uom, {msql} as mode FROM products p
            LEFT JOIN product_groups pg ON p.group_type=pg.code WHERE {' AND '.join(where)} ORDER BY p.code LIMIT 30""", par)
        rows = cur.fetchall(); cur.close(); c.close()
        return jsonify({"ok": True, "data": rows})

    @app.route("/wms/api/stocktakes/<int:st_id>")
    def api_st_get(st_id):
        if not H("logged_in")(): return _deny("Chưa đăng nhập", 401)
        if not _can_view(): return _deny()
        _ensure_tables()
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            st = _load(cur, st_id)
            if not st: return jsonify({"ok": False, "error": "Không tìm thấy phiếu"}), 404
            if not _wh_ok(st["warehouse_id"]): return _deny("Không có quyền với kho này")
            return jsonify({"ok": True, "data": _jsonable(_detail(cur, st))})
        finally:
            cur.close(); c.close()

    @app.route("/wms/api/stocktakes/<int:st_id>/lines", methods=["PUT"])
    def api_st_save_lines(st_id):
        """Luu so dem / ly do / ghi chu: {lines:[{id, counted_qty, reason, note}]}"""
        if not H("logged_in")(): return _deny("Chưa đăng nhập", 401)
        _ensure_tables()
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            st, err = _get_editable(cur, st_id)
            if err: return jsonify({"ok": False, "error": err[0]}), err[1]
            errs = []
            for item in (request.json or {}).get("lines", []):
                cur.execute("SELECT id, product_id, mode FROM stocktake_lines WHERE id=%s AND stocktake_id=%s", (item.get("id"), st_id))
                ln = cur.fetchone()
                if not ln: continue
                sets, par = [], []
                if "reason" in item:
                    r = item.get("reason") or None
                    if r and r not in REASONS: r = "other"
                    sets.append("reason=%s"); par.append(r)
                if "note" in item:
                    sets.append("note=%s"); par.append((item.get("note") or "")[:500])
                if "counted_qty" in item and ln["mode"] != "serial":
                    v = item.get("counted_qty")
                    if v in (None, ""):
                        q = None
                    else:
                        try:
                            q = float(v)
                        except (TypeError, ValueError):
                            errs.append(f"Dòng {ln['id']}: số đếm không hợp lệ"); continue
                        if q < 0:
                            errs.append(f"Dòng {ln['id']}: số đếm không được âm"); continue
                        if ln["mode"] == "qty":
                            e = H("qty_unit_error")(cur, ln["product_id"], q)
                            if e: errs.append(e); continue
                    sets.append("counted_qty=%s"); par.append(q)
                if sets:
                    cur.execute(f"UPDATE stocktake_lines SET {', '.join(sets)} WHERE id=%s", par + [ln["id"]])
            c.commit()
            if errs:
                return jsonify({"ok": False, "error": "\n".join(errs)})
            return jsonify({"ok": True})
        finally:
            cur.close(); c.close()

    @app.route("/wms/api/stocktakes/<int:st_id>/fill-book", methods=["POST"])
    def api_st_fill_book(st_id):
        """Dong chua dem (vat tu so luong / cap) -> dien so dem = so so sach."""
        if not H("logged_in")(): return _deny("Chưa đăng nhập", 401)
        _ensure_tables()
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            st, err = _get_editable(cur, st_id)
            if err: return jsonify({"ok": False, "error": err[0]}), err[1]
            cur.execute("""UPDATE stocktake_lines SET counted_qty=book_qty
                WHERE stocktake_id=%s AND mode<>'serial' AND counted_qty IS NULL""", (st_id,))
            n = cur.rowcount; c.commit()
            return jsonify({"ok": True, "updated": n})
        finally:
            cur.close(); c.close()

    @app.route("/wms/api/stocktakes/<int:st_id>/add-product", methods=["POST"])
    def api_st_add_product(st_id):
        """Them mat hang (so luong) phat hien thua, chua co ton so sach o kho nay."""
        if not H("logged_in")(): return _deny("Chưa đăng nhập", 401)
        _ensure_tables()
        d = request.json or {}
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            st, err = _get_editable(cur, st_id)
            if err: return jsonify({"ok": False, "error": err[0]}), err[1]
            cur.execute("""SELECT p.id, p.code, p.name, COALESCE(pg.stock_mode, CASE p.group_type WHEN 'A' THEN 'serial'
                    WHEN 'C' THEN 'cable' WHEN 'D' THEN 'subscription' ELSE 'qty' END) as mode
                FROM products p LEFT JOIN product_groups pg ON p.group_type=pg.code WHERE p.id=%s""", (d.get("product_id"),))
            p = cur.fetchone()
            if not p: return jsonify({"ok": False, "error": "Không tìm thấy sản phẩm"})
            if p["mode"] == "serial":
                return jsonify({"ok": False, "error": "Thiết bị có serial: hãy quét/nhập serial, hệ thống tự thêm dòng"})
            if p["mode"] != "qty":
                return jsonify({"ok": False, "error": "Chỉ thêm được vật tư quản lý theo số lượng (cuộn cáp thừa: lập phiếu nhập)"})
            cur.execute("SELECT id FROM stocktake_lines WHERE stocktake_id=%s AND product_id=%s AND mode='qty'", (st_id, p["id"]))
            if cur.fetchone(): return jsonify({"ok": False, "error": f"{p['code']} đã có trong phiếu"})
            q = d.get("counted_qty")
            q = None if q in (None, "") else float(q)
            if q is not None:
                e = H("qty_unit_error")(cur, p["id"], q)
                if e: return jsonify({"ok": False, "error": e})
            cur.execute("""INSERT INTO stocktake_lines (stocktake_id, product_id, mode, book_qty, counted_qty, reason)
                VALUES (%s,%s,'qty',0,%s,'surplus')""", (st_id, p["id"], q))
            c.commit()
            return jsonify({"ok": True, "id": cur.lastrowid})
        finally:
            cur.close(); c.close()

    @app.route("/wms/api/stocktakes/<int:st_id>/scan", methods=["POST"])
    def api_st_scan(st_id):
        """Quet / nhap serial: {serial} hoac {serials:[...]}; serial moi hoan
        toan (chua co trong he thong) can kem product_id."""
        if not H("logged_in")(): return _deny("Chưa đăng nhập", 401)
        _ensure_tables()
        d = request.json or {}
        raw = d.get("serials") or ([d.get("serial")] if d.get("serial") else [])
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            st, err = _get_editable(cur, st_id)
            if err: return jsonify({"ok": False, "error": err[0]}), err[1]
            results = []
            for sn0 in raw:
                sn = H("normalize_serial")(sn0)
                if not sn:
                    results.append({"serial": sn0, "result": "invalid", "message": "Serial sai định dạng"}); continue
                cur.execute("SELECT id, expected, found FROM stocktake_serials WHERE stocktake_id=%s AND serial=%s LIMIT 1", (st_id, sn))
                row = cur.fetchone()
                if row:
                    if row["found"]:
                        results.append({"serial": sn, "result": "duplicate", "message": "Đã quét trước đó"}); continue
                    cur.execute("UPDATE stocktake_serials SET found=1, found_at=NOW(), found_by=%s WHERE id=%s", (session.get("user_id"), row["id"]))
                    results.append({"serial": sn, "result": "ok", "message": "Khớp sổ sách"}); continue
                cur.execute("""SELECT si.id, si.product_id, si.status, w.name as wh_name, p.code, p.name
                    FROM serial_items si JOIN products p ON si.product_id=p.id LEFT JOIN warehouses w ON si.warehouse_id=w.id
                    WHERE si.serial=%s LIMIT 1""", (sn,))
                si = cur.fetchone()
                if si:
                    pid, si_id = si["product_id"], si["id"]
                    vn = H("VN_STATUS").get(si["status"], si["status"])
                    msg = f"Thừa — sổ sách đang ghi: {vn}{(' tại ' + si['wh_name']) if si['wh_name'] else ''}"
                    if si["status"] in BLOCK_SERIAL_STATUSES:
                        msg += " (cần xử lý trước khi duyệt)"
                    kind = "misplaced"
                else:
                    pid, si_id = d.get("product_id"), None
                    if not pid:
                        results.append({"serial": sn, "result": "need_product", "message": "Serial chưa có trong hệ thống — chọn sản phẩm"}); continue
                    cur.execute("""SELECT COALESCE(pg.stock_mode, CASE p.group_type WHEN 'A' THEN 'serial' ELSE 'x' END) as mode
                        FROM products p LEFT JOIN product_groups pg ON p.group_type=pg.code WHERE p.id=%s""", (pid,))
                    pm = cur.fetchone()
                    if not pm or pm["mode"] != "serial":
                        results.append({"serial": sn, "result": "invalid", "message": "Sản phẩm chọn không quản lý theo serial"}); continue
                    msg, kind = "Thừa — serial mới, chưa có trong hệ thống", "new"
                cur.execute("SELECT id FROM stocktake_lines WHERE stocktake_id=%s AND product_id=%s AND mode='serial'", (st_id, pid))
                ln = cur.fetchone()
                if ln:
                    line_id = ln["id"]
                else:
                    cur.execute("INSERT INTO stocktake_lines (stocktake_id, product_id, mode, book_qty, reason) VALUES (%s,%s,'serial',0,'surplus')", (st_id, pid))
                    line_id = cur.lastrowid
                cur.execute("""INSERT INTO stocktake_serials (stocktake_id, line_id, product_id, serial, serial_item_id, expected, found, found_at, found_by, note)
                    VALUES (%s,%s,%s,%s,%s,0,1,NOW(),%s,%s)""", (st_id, line_id, pid, sn, si_id, session.get("user_id"), msg[:255]))
                results.append({"serial": sn, "result": kind, "message": msg})
            c.commit()
            return jsonify({"ok": True, "results": results})
        finally:
            cur.close(); c.close()

    @app.route("/wms/api/stocktakes/<int:st_id>/serials/<int:sid>", methods=["DELETE"])
    def api_st_unscan(st_id, sid):
        if not H("logged_in")(): return _deny("Chưa đăng nhập", 401)
        _ensure_tables()
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            st, err = _get_editable(cur, st_id)
            if err: return jsonify({"ok": False, "error": err[0]}), err[1]
            cur.execute("SELECT id, expected FROM stocktake_serials WHERE id=%s AND stocktake_id=%s", (sid, st_id))
            s = cur.fetchone()
            if not s: return jsonify({"ok": False, "error": "Không tìm thấy"})
            if s["expected"]:
                cur.execute("UPDATE stocktake_serials SET found=0, found_at=NULL, found_by=NULL WHERE id=%s", (sid,))
            else:
                cur.execute("DELETE FROM stocktake_serials WHERE id=%s", (sid,))
            c.commit()
            return jsonify({"ok": True})
        finally:
            cur.close(); c.close()

    def _validate_for_submit(det):
        errs = []
        t = det["totals"]
        if t["uncounted"]:
            errs.append(f"Còn {t['uncounted']} dòng vật tư/cáp chưa nhập số đếm (có thể bấm 'Điền số sổ sách cho dòng chưa đếm').")
        for l in det["lines"]:
            if l["has_diff"] and not l.get("reason"):
                errs.append(f"{l['product_code']}{(' / cuộn ' + l['roll_code']) if l.get('roll_code') else ''}: lệch nhưng chưa chọn lý do.")
            if l["mode"] == "serial" and l.get("blocked"):
                errs.append(f"{l['product_code']}: serial {', '.join(l['blocked'][:5])} đang ở trạng thái lắp đặt/bảo hành/đang chuyển — xử lý (thu hồi/xác nhận phiếu) hoặc bỏ khỏi danh sách đếm.")
        return errs

    @app.route("/wms/api/stocktakes/<int:st_id>/submit", methods=["POST"])
    def api_st_submit(st_id):
        if not H("logged_in")(): return _deny("Chưa đăng nhập", 401)
        _ensure_tables()
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            st, err = _get_editable(cur, st_id)
            if err: return jsonify({"ok": False, "error": err[0]}), err[1]
            det = _detail(cur, st)
            errs = _validate_for_submit(det)
            if errs: return jsonify({"ok": False, "error": "\n".join(errs)})
            cur.execute("""UPDATE stocktakes SET status='reviewing', submitted_by=%s, submitted_at=NOW(), reject_reason=NULL
                WHERE id=%s AND status='counting'""", (session.get("user_id"), st_id))
            c.commit()
        finally:
            cur.close(); c.close()
        t = det["totals"]
        H("notify_roles")(ST_APPROVE_ROLES, "stocktake", f"Phiếu kiểm kê {st['st_no']} chờ duyệt",
                          f"{st['warehouse_name']}: {t['diff_lines']} dòng lệch, thiếu {t['missing']} / thừa {t['surplus']} serial",
                          f"/wms/stocktakes/{st_id}", exclude_user_id=session.get("user_id"))
        H("log_action")("submit_stocktake", "stocktakes", st_id)
        return jsonify({"ok": True})

    @app.route("/wms/api/stocktakes/<int:st_id>/reject", methods=["POST"])
    def api_st_reject(st_id):
        if not H("logged_in")(): return _deny("Chưa đăng nhập", 401)
        if not _can_approve(): return _deny("Chỉ Admin / Ban Giám đốc được duyệt kiểm kê")
        reason = ((request.json or {}).get("reason") or "").strip()
        if not reason: return jsonify({"ok": False, "error": "Nhập lý do trả lại"})
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            st = _load(cur, st_id)
            if not st or st["status"] != "reviewing": return jsonify({"ok": False, "error": "Phiếu không ở trạng thái chờ duyệt"})
            cur.execute("UPDATE stocktakes SET status='counting', reject_reason=%s WHERE id=%s", (reason[:500], st_id))
            c.commit()
        finally:
            cur.close(); c.close()
        H("notify")(st["submitted_by"] or st["created_by"], "stocktake", f"Phiếu kiểm kê {st['st_no']} bị trả lại", reason, f"/wms/stocktakes/{st_id}")
        H("log_action")("reject_stocktake", "stocktakes", st_id, None, {"reason": reason})
        return jsonify({"ok": True})

    @app.route("/wms/api/stocktakes/<int:st_id>/cancel", methods=["POST"])
    def api_st_cancel(st_id):
        if not H("logged_in")(): return _deny("Chưa đăng nhập", 401)
        _ensure_tables()
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            st = _load(cur, st_id)
            if not st: return jsonify({"ok": False, "error": "Không tìm thấy"})
            if not _detail(cur, st)["can_cancel"]: return _deny("Không hủy được phiếu này")
            cur.execute("UPDATE stocktakes SET status='cancelled' WHERE id=%s", (st_id,))
            c.commit()
        finally:
            cur.close(); c.close()
        H("log_action")("cancel_stocktake", "stocktakes", st_id)
        return jsonify({"ok": True})

    @app.route("/wms/api/stocktakes/<int:st_id>/approve", methods=["POST"])
    def api_st_approve(st_id):
        """Duyet -> sinh phieu ADJ va cap nhat ton (1 giao dich)."""
        if not H("logged_in")(): return _deny("Chưa đăng nhập", 401)
        if not _can_approve(): return _deny("Chỉ Admin / Ban Giám đốc được duyệt kiểm kê")
        _ensure_tables()
        c = get_db(); cur = c.cursor(dictionary=True)
        uid = session.get("user_id")
        try:
            st = _load(cur, st_id)
            if not st or st["status"] != "reviewing":
                return jsonify({"ok": False, "error": "Phiếu không ở trạng thái chờ duyệt"})
            det = _detail(cur, st)
            errs = _validate_for_submit(det)
            if errs: return jsonify({"ok": False, "error": "\n".join(errs)})
            wh, st_no = st["warehouse_id"], st["st_no"]
            lost = _lost_status(cur)
            mov = {"in": None, "out": None}
            notes_ = f"Điều chỉnh theo kiểm kê {st_no}"

            def mv(direction):
                if mov[direction] is None:
                    if direction == "in":
                        cur.execute("""INSERT INTO stock_movements (doc_no,type,to_warehouse_id,ref_doc,status,notes,created_by)
                            VALUES (%s,'inbound',%s,%s,'confirmed',%s,%s)""", (H("gen_doc_no")("ADJ-IN"), wh, st_no, notes_ + " (thừa)", uid))
                    else:
                        cur.execute("""INSERT INTO stock_movements (doc_no,type,from_warehouse_id,ref_doc,status,notes,created_by)
                            VALUES (%s,'outbound',%s,%s,'confirmed',%s,%s)""", (H("gen_doc_no")("ADJ-OUT"), wh, st_no, notes_ + " (thiếu)", uid))
                    mov[direction] = cur.lastrowid
                return mov[direction]

            skipped = []
            for l in det["lines"]:
                pid = l["product_id"]
                if l["mode"] == "serial":
                    for s in l["serials"]:
                        if s["kind"] == "missing":
                            cur.execute("SELECT id FROM serial_items WHERE id=%s AND warehouse_id=%s AND status IN ('in_stock','allocated')",
                                        (s["serial_item_id"], wh))
                            if not cur.fetchone():
                                skipped.append(f"{s['serial']} (đã rời kho sau khi chốt sổ)"); continue
                            new_st = "disposed" if l.get("reason") == "damaged" else lost
                            cur.execute("UPDATE serial_items SET status=%s, technician_user_id=NULL WHERE id=%s", (new_st, s["serial_item_id"]))
                            cur.execute("INSERT INTO movement_lines (movement_id,product_id,serial_item_id,quantity) VALUES (%s,%s,%s,1)",
                                        (mv("out"), pid, s["serial_item_id"]))
                        elif s["kind"] == "misplaced":
                            cur.execute("SELECT status FROM serial_items WHERE id=%s", (s["serial_item_id"],))
                            cs = cur.fetchone()
                            if cs and cs["status"] in BLOCK_SERIAL_STATUSES:
                                c.rollback()
                                return jsonify({"ok": False, "error": f"Serial {s['serial']} đang {cs['status']} — trả lại phiếu để xử lý"})
                            cur.execute("UPDATE serial_items SET warehouse_id=%s, status='in_stock', technician_user_id=NULL WHERE id=%s",
                                        (wh, s["serial_item_id"]))
                            cur.execute("INSERT INTO movement_lines (movement_id,product_id,serial_item_id,quantity) VALUES (%s,%s,%s,1)",
                                        (mv("in"), pid, s["serial_item_id"]))
                        elif s["kind"] == "new":
                            cur.execute("""INSERT INTO serial_items (product_id,serial,mac,warehouse_id,status,lot_no)
                                VALUES (%s,%s,'',%s,'in_stock',%s)""", (pid, s["serial"], wh, f"KK {st_no}"[:60]))
                            new_id = cur.lastrowid
                            cur.execute("UPDATE stocktake_serials SET serial_item_id=%s WHERE id=%s", (new_id, s["id"]))
                            cur.execute("INSERT INTO movement_lines (movement_id,product_id,serial_item_id,quantity) VALUES (%s,%s,%s,1)",
                                        (mv("in"), pid, new_id))
                elif l["mode"] == "qty" and l["has_diff"]:
                    delta = l["diff"]
                    H("_sb_adjust")(cur, pid, wh, l.get("lot_no") or "", delta)
                    cur.execute("INSERT INTO movement_lines (movement_id,product_id,quantity) VALUES (%s,%s,%s)",
                                (mv("in" if delta > 0 else "out"), pid, abs(delta)))
                elif l["mode"] == "cable" and l["has_diff"]:
                    delta = l["diff"]
                    cur.execute("""UPDATE cable_rolls SET length_remaining=GREATEST(length_remaining+%s,0),
                        length_initial=GREATEST(length_initial, length_remaining) WHERE id=%s""", (delta, l["cable_roll_id"]))
                    cur.execute("INSERT INTO movement_lines (movement_id,product_id,cable_roll_id,length_used) VALUES (%s,%s,%s,%s)",
                                (mv("in" if delta > 0 else "out"), pid, l["cable_roll_id"], abs(delta)))
            cur.execute("""UPDATE stocktakes SET status='approved', approved_by=%s, approved_at=NOW(), adj_in_id=%s, adj_out_id=%s,
                notes=CONCAT(COALESCE(notes,''), %s) WHERE id=%s""",
                        (uid, mov["in"], mov["out"], ("\nBỏ qua: " + "; ".join(skipped)) if skipped else "", st_id))
            c.commit()
        except Exception as e:
            c.rollback()
            return jsonify({"ok": False, "error": f"Lỗi khi điều chỉnh: {e}"})
        finally:
            cur.close(); c.close()
        H("notify")(st["submitted_by"] or st["created_by"], "stocktake", f"Phiếu kiểm kê {st_no} đã được duyệt",
                    "Tồn kho đã được điều chỉnh theo số đếm", f"/wms/stocktakes/{st_id}")
        H("log_action")("approve_stocktake", "stocktakes", st_id, None, {"adj_in": mov["in"], "adj_out": mov["out"], "skipped": skipped})
        return jsonify({"ok": True, "adj_in_id": mov["in"], "adj_out_id": mov["out"], "skipped": skipped})

    @app.route("/wms/api/stocktakes/<int:st_id>/export")
    def api_st_export(st_id):
        """Bien ban kiem ke (Excel) de in & ky."""
        if not H("logged_in")(): return _deny("Chưa đăng nhập", 401)
        if not _can_view(): return _deny()
        _ensure_tables()
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            st = _load(cur, st_id)
            if not st or not _wh_ok(st["warehouse_id"]): return _deny("Không tìm thấy", 404)
            det = _detail(cur, st)
        finally:
            cur.close(); c.close()
        rows = []
        for l in det["lines"]:
            rows.append({"code": l["product_code"], "name": l["product_name"], "uom": l["uom"],
                         "roll": l.get("roll_code") or "", "book": l["book_qty"], "counted": l["counted_qty"],
                         "diff": l["diff"], "reason": l["reason_label"],
                         "detail": ("Thiếu: " + ", ".join(l["missing"]) if l.get("missing") else "")
                                   + (" | Thừa: " + ", ".join(l["surplus"]) if l.get("surplus") else ""),
                         "note": l.get("note") or ""})
        return H("export_xlsx_response")(f"Kiểm kê {st['st_no']}"[:31],
            [("Mã", "code"), ("Tên vật tư/thiết bị", "name"), ("ĐVT", "uom"), ("Cuộn cáp", "roll"),
             ("Sổ sách", "book"), ("Thực tế", "counted"), ("Chênh lệch", "diff"), ("Lý do", "reason"),
             ("Serial thiếu/thừa", "detail"), ("Ghi chú", "note")],
            rows, f"BienBanKiemKe_{st['st_no']}.xlsx")
