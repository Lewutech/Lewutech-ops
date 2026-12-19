# -*- coding: utf-8 -*-
"""Gia von (binh quan gia quyen) & bao cao loi nhuan gop.

Phuong phap (cau hinh tai trang Gia von & loi nhuan, mac dinh giong MISA):
  periodic  Binh quan cuoi ky (thang): don gia = (gia tri ton dau thang + gia
            tri nhap trong thang) / (SL ton dau + SL nhap). Moi lan xuat trong
            thang deu tinh theo don gia nay.
  moving    Binh quan tuc thoi: tinh lai don gia sau moi lan nhap co gia.

Nguon du lieu (toan cong ty, theo tung mat hang - giong MISA khi khong tinh gia theo kho):
  Nhap co gia : dong hoa don NCC (khong tinh nhap/huy) - ngay hoa don.
  Nhap khong lam doi gia: thu hoi tu khach (phieu recovery), nhap thua kiem ke (ADJ-IN).
  Xuat        : vat tu WO ky thuat da nghiem thu, phieu xuat khong co kho nhan
                (tieu hao, thanh ly, tra NCC, thieu kiem ke ADJ-OUT).
  Dieu chuyen noi bo giua cac kho khong anh huong gia von.
  Ton dau ky  : nhap tu Excel (lay tu bao cao Tong hop ton kho cua MISA) - neu
                khong co, tinh tu dau lich su du lieu.
Doanh thu   : bao gia (truoc VAT) cua WO kinh doanh da duyet - ngay duyet,
              giong trang Doanh thu CRM. Gia von cua 1 WO kinh doanh = vat tu
              cac WO ky thuat gan voi no (crm_wo_id).
"""
import datetime, io
from collections import defaultdict
from flask import request, jsonify, session, redirect

COST_ROLES = ["admin", "director", "accountant"]
METHODS = {"periodic": "Bình quân cuối kỳ (tháng)", "moving": "Bình quân tức thời"}
MODE_SQL = ("COALESCE(pg.stock_mode, CASE p.group_type WHEN 'A' THEN 'serial' WHEN 'C' THEN 'cable' "
            "WHEN 'D' THEN 'subscription' ELSE 'qty' END)")


def _ym(d):
    return f"{d.year:04d}-{d.month:02d}"


def _next_ym(ym):
    y, m = int(ym[:4]), int(ym[5:7])
    return f"{y + (m == 12):04d}-{(m % 12) + 1:02d}"


def _date(v):
    if isinstance(v, datetime.datetime):
        return v.date()
    if isinstance(v, datetime.date):
        return v
    try:
        return datetime.date.fromisoformat(str(v)[:10])
    except Exception:
        return None


def init(app, ctx):
    H = lambda n: ctx[n]
    _st = {"tables": False}

    def get_db():
        return H("get_db")()

    def _ensure():
        if _st["tables"]:
            return
        c = get_db(); cur = c.cursor()
        cur.execute("CREATE TABLE IF NOT EXISTS cost_settings (k VARCHAR(60) PRIMARY KEY, v VARCHAR(255))")
        cur.execute("""CREATE TABLE IF NOT EXISTS cost_opening (product_id INT NOT NULL, ym CHAR(7) NOT NULL,
            qty DECIMAL(16,3) NOT NULL DEFAULT 0, value DECIMAL(18,2) NOT NULL DEFAULT 0,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY (product_id, ym))""")
        c.commit(); cur.close(); c.close()
        _st["tables"] = True

    def _ok():
        return H("logged_in")() and H("get_role")() in COST_ROLES

    def _deny():
        return jsonify({"ok": False, "error": "Chỉ Admin / Ban Giám đốc / Kế toán"}), 403

    def get_method(cur):
        try:
            cur.execute("SELECT v FROM cost_settings WHERE k='method'")
            r = cur.fetchone()
            v = (r["v"] if isinstance(r, dict) else r[0]) if r else None
        except Exception:
            v = None
        return v if v in METHODS else "periodic"

    # ── thu thap su kien ─────────────────────────────────────────────────
    def _events(cur, upto):
        """Tra ve dict product_id -> list (date, kind, qty, value, source). kind: in | nin | out"""
        ev = defaultdict(list)
        cur.execute(f"""SELECT p.id, {MODE_SQL} as mode FROM products p LEFT JOIN product_groups pg ON p.group_type=pg.code""")
        mode = {r["id"]: r["mode"] for r in cur.fetchall()}
        skip = lambda pid: mode.get(pid) == "subscription"
        # Nhap co gia: hoa don NCC
        cur.execute("""SELECT si.invoice_date d, si.id, il.product_id, il.quantity q, il.amount a FROM invoice_lines il
            JOIN supplier_invoices si ON il.invoice_id=si.id
            WHERE si.status NOT IN ('cancelled','draft') AND si.invoice_date<=%s""", (upto,))
        for r in cur.fetchall():
            if skip(r["product_id"]): continue
            ev[r["product_id"]].append((_date(r["d"]), "in", float(r["q"] or 0), float(r["a"] or 0), f"INV:{r['id']}"))
        # Vat tu WO ky thuat
        cur.execute("""SELECT wo.id, wo.crm_wo_id, DATE(COALESCE(wo.nghiem_thu_at, wo.completed_at)) d, wm.id wm_id, wm.product_id,
                wm.quantity, wm.length_used,
                (SELECT COUNT(*) FROM wo_material_serials ws WHERE ws.wo_material_id=wm.id) ns
            FROM work_orders wo JOIN wo_materials wm ON wm.wo_id=wo.id
            WHERE wo.status='completed' AND wm.status='allocated' AND wm.action='used'
              AND DATE(COALESCE(wo.nghiem_thu_at, wo.completed_at))<=%s""", (upto,))
        for r in cur.fetchall():
            pid = r["product_id"]
            if skip(pid): continue
            m = mode.get(pid)
            q = float(r["length_used"] or 0) if m == "cable" else (float(r["ns"]) if m == "serial" and r["ns"] else float(r["quantity"] or 0))
            if q:
                ev[pid].append((_date(r["d"]), "out", q, 0.0, f"WO:{r['id']}"))
        # Phieu kho: xuat khong co kho nhan, thu hoi, nhap thua kiem ke
        cur.execute("""SELECT sm.id, sm.type, sm.doc_no, DATE(sm.created_at) d, ml.product_id, ml.quantity, ml.length_used,
                ml.cable_roll_id, ml.serial_item_id
            FROM stock_movements sm JOIN movement_lines ml ON ml.movement_id=sm.id
            WHERE sm.status='confirmed' AND DATE(sm.created_at)<=%s AND (
                (sm.type='outbound' AND sm.to_warehouse_id IS NULL) OR sm.type='recovery'
                OR (sm.type='inbound' AND sm.doc_no LIKE 'ADJ-IN%%'))""", (upto,))
        for r in cur.fetchall():
            pid = r["product_id"]
            if skip(pid): continue
            q = float((r["length_used"] if r["cable_roll_id"] else r["quantity"]) or 0) or (1.0 if r["serial_item_id"] else 0.0)
            if not q: continue
            kind = "out" if r["type"] == "outbound" else "nin"
            ev[pid].append((_date(r["d"]), kind, q, 0.0, f"MV:{r['id']}"))
        return ev

    def _openings(cur, target_ym):
        """Ton dau ky gan nhat <= thang can tinh, cho tung san pham: pid -> (ym, qty, value)."""
        cur.execute("""SELECT o.product_id, o.ym, o.qty, o.value FROM cost_opening o
            JOIN (SELECT product_id, MAX(ym) ym FROM cost_opening WHERE ym<=%s GROUP BY product_id) x
              ON x.product_id=o.product_id AND x.ym=o.ym""", (target_ym,))
        return {r["product_id"]: (r["ym"], float(r["qty"]), float(r["value"])) for r in cur.fetchall()}

    def compute(cur, upto=None, method=None):
        """Chay tinh gia von den ngay 'upto'. Tra ve:
           months[pid][ym] = {oq, ov, iq, iv, nq, nv, xq, xv, cq, cv, avg}
           source_cost[source] = gia tri xuat (vd 'WO:12', 'MV:5')
           unit(pid, date) -> don gia binh quan ap dung tai ngay do"""
        _ensure()
        upto = _date(upto) or datetime.date.today()
        method = method or get_method(cur)
        target_ym = _ym(upto)
        ev = _events(cur, upto)
        opens = _openings(cur, target_ym)
        months = {}
        source_cost = defaultdict(float)
        moving_marks = {}
        for pid in set(ev) | set(opens):
            ys, Q, V = opens.get(pid, (None, 0.0, 0.0))
            evs = sorted([e for e in ev.get(pid, []) if e[0] and (ys is None or _ym(e[0]) >= ys)],
                         key=lambda e: (e[0], 0 if e[1] == "in" else 1 if e[1] == "nin" else 2))
            start = ys or (_ym(evs[0][0]) if evs else target_ym)
            by_m = defaultdict(list)
            for e in evs:
                by_m[_ym(e[0])].append(e)
            pm = {}
            last_avg = (V / Q) if Q > 0 else 0.0
            ym = start
            marks = []
            guard = 0
            while ym <= target_ym and guard < 600:
                guard += 1
                es = by_m.get(ym, [])
                row = {"oq": Q, "ov": V, "iq": 0.0, "iv": 0.0, "nq": 0.0, "nv": 0.0, "xq": 0.0, "xv": 0.0}
                if method == "periodic":
                    iq = sum(e[2] for e in es if e[1] == "in"); iv = sum(e[3] for e in es if e[1] == "in")
                    den = Q + iq
                    avg = ((V + iv) / den) if den > 1e-9 and (V + iv) > 0 else ((iv / iq) if iq else last_avg)
                    for d, k, q, v, src in es:
                        if k == "in":
                            row["iq"] += q; row["iv"] += v
                        elif k == "nin":
                            row["nq"] += q; row["nv"] += q * avg
                        else:
                            row["xq"] += q; row["xv"] += q * avg; source_cost[src] += q * avg
                    Q = Q + row["iq"] + row["nq"] - row["xq"]
                    V = V + row["iv"] + row["nv"] - row["xv"]
                    marks.append((ym, avg))
                else:
                    avg = last_avg
                    for d, k, q, v, src in es:
                        if k == "in":
                            if Q + q > 1e-9 and V + v > 0:
                                avg = (max(V, 0) + v) / (max(Q, 0) + q) if Q > 0 else v / q
                            Q += q; V += v; row["iq"] += q; row["iv"] += v
                        elif k == "nin":
                            Q += q; V += q * avg; row["nq"] += q; row["nv"] += q * avg
                        else:
                            Q -= q; V -= q * avg; row["xq"] += q; row["xv"] += q * avg; source_cost[src] += q * avg
                        marks.append((d, avg))
                if Q <= 1e-9:
                    V = 0.0 if abs(Q) <= 1e-9 else Q * avg
                last_avg = avg if avg else last_avg
                row.update({"cq": Q, "cv": V, "avg": avg})
                pm[ym] = row
                ym = _next_ym(ym)
            months[pid] = pm
            moving_marks[pid] = marks

        def unit(pid, d=None):
            d = _date(d) or upto
            if method == "periodic":
                r = months.get(pid, {}).get(_ym(d))
                if r: return r["avg"]
                prev = [v for k, v in months.get(pid, {}).items() if k <= _ym(d)]
                return prev[-1]["avg"] if prev else 0.0
            a = 0.0
            for k, v in moving_marks.get(pid, []):
                kd = k if isinstance(k, datetime.date) else datetime.date.fromisoformat(k + "-01")
                if kd <= d: a = v
                else: break
            return a

        return {"months": months, "source_cost": dict(source_cost), "unit": unit, "method": method, "upto": upto}

    ctx["COST_COMPUTE"] = compute     # misa.py dung de dinh gia nhap thua kiem ke

    # ── bao cao ──────────────────────────────────────────────────────────
    def _nxt(cur, ym):
        y, m = int(ym[:4]), int(ym[5:7])
        last = (datetime.date(y + (m == 12), m % 12 + 1, 1) - datetime.timedelta(days=1))
        res = compute(cur, last)
        cur.execute("SELECT id, code, name, uom, group_type FROM products")
        prod = {r["id"]: r for r in cur.fetchall()}
        rows = []
        for pid, pm in res["months"].items():
            r = pm.get(ym)
            if not r:
                prev = [v for k, v in pm.items() if k < ym]
                if not prev: continue
                p = prev[-1]
                r = {"oq": p["cq"], "ov": p["cv"], "iq": 0, "iv": 0, "nq": 0, "nv": 0, "xq": 0, "xv": 0, "cq": p["cq"], "cv": p["cv"], "avg": p["avg"]}
            if not any(abs(r[k]) > 1e-9 for k in ("oq", "iq", "nq", "xq", "cq")):
                continue
            p = prod.get(pid, {"code": f"#{pid}", "name": "", "uom": "", "group_type": ""})
            rows.append({"product_id": pid, "code": p["code"], "name": p["name"], "uom": p["uom"], "group": p["group_type"],
                         **{k: round(v, 3 if k.endswith("q") else 0) for k, v in r.items() if k != "avg"}, "avg": round(r["avg"])})
        rows.sort(key=lambda x: x["code"] or "")
        return rows, res["method"]

    def _profit(cur, dfrom, dto, group_by):
        res = compute(cur, dto)
        sc = res["source_cost"]
        cur.execute("""SELECT w.id, w.wo_code, COALESCE(w.approved_at, w.created_at) d, cu.name customer, cu.code customer_code,
                u.full_name sales, q.code quote_code, COALESCE(q.total_amount, q.grand_total, 0) revenue
            FROM crm_work_orders w JOIN customers cu ON w.customer_id=cu.id
            LEFT JOIN quotations q ON w.quotation_id=q.id LEFT JOIN users u ON w.sales_user_id=u.id
            WHERE w.status IN ('approved','in_progress','completed') AND DATE(COALESCE(w.approved_at, w.created_at)) BETWEEN %s AND %s""",
                    (dfrom, dto))
        crm = cur.fetchall()
        cur.execute("SELECT id, crm_wo_id, wo_code FROM work_orders WHERE status='completed'")
        tech_by_crm = defaultdict(list)
        linked = set()
        for t in cur.fetchall():
            if t["crm_wo_id"]:
                tech_by_crm[t["crm_wo_id"]].append(t); linked.add(t["id"])
        lines = []
        for w in crm:
            cost = sum(sc.get(f"WO:{t['id']}", 0.0) for t in tech_by_crm.get(w["id"], []))
            rev = float(w["revenue"] or 0)
            lines.append({"key": w["wo_code"], "date": str(_date(w["d"])), "customer": w["customer"], "sales": w["sales"] or "",
                          "quote": w["quote_code"] or "", "tech_wo": ", ".join(t["wo_code"] for t in tech_by_crm.get(w["id"], [])),
                          "revenue": round(rev), "cost": round(cost), "profit": round(rev - cost),
                          "margin": round((rev - cost) / rev * 100, 1) if rev else None})
        # Chi phi vat tu khong gan WO kinh doanh (bao tri, ha tang...) trong ky
        cur.execute("""SELECT id, wo_code, customer_name, DATE(COALESCE(nghiem_thu_at, completed_at)) d FROM work_orders
            WHERE status='completed' AND (crm_wo_id IS NULL) AND DATE(COALESCE(nghiem_thu_at, completed_at)) BETWEEN %s AND %s""", (dfrom, dto))
        unlinked = [{"wo": t["wo_code"], "customer": t["customer_name"] or "", "date": str(t["d"]), "cost": round(sc.get(f"WO:{t['id']}", 0.0))}
                    for t in cur.fetchall()]
        unlinked = [u for u in unlinked if u["cost"]]
        cur.execute("""SELECT id, doc_no, notes, DATE(created_at) d FROM stock_movements WHERE status='confirmed' AND type='outbound'
            AND to_warehouse_id IS NULL AND DATE(created_at) BETWEEN %s AND %s""", (dfrom, dto))
        other = [{"doc": m["doc_no"], "note": m["notes"] or "", "date": str(m["d"]), "cost": round(sc.get(f"MV:{m['id']}", 0.0))} for m in cur.fetchall()]
        other = [o for o in other if o["cost"]]
        if group_by in ("customer", "month", "sales"):
            agg = {}
            for l in lines:
                k = l["customer"] if group_by == "customer" else l["date"][:7] if group_by == "month" else (l["sales"] or "(chưa gán)")
                a = agg.setdefault(k, {"key": k, "count": 0, "revenue": 0, "cost": 0})
                a["count"] += 1; a["revenue"] += l["revenue"]; a["cost"] += l["cost"]
            lines = []
            for a in agg.values():
                a["profit"] = a["revenue"] - a["cost"]
                a["margin"] = round(a["profit"] / a["revenue"] * 100, 1) if a["revenue"] else None
                lines.append(a)
            lines.sort(key=lambda x: x["key"] if group_by == "month" else -x["revenue"])
        tot_rev = sum(l["revenue"] for l in lines); tot_cost = sum(l["cost"] for l in lines)
        return {"lines": lines, "unlinked": unlinked, "other": other, "method": res["method"],
                "totals": {"revenue": tot_rev, "cost": tot_cost, "profit": tot_rev - tot_cost,
                           "margin": round((tot_rev - tot_cost) / tot_rev * 100, 1) if tot_rev else None,
                           "unlinked_cost": sum(u["cost"] for u in unlinked), "other_cost": sum(o["cost"] for o in other)}}

    # ── TRANG & API ──────────────────────────────────────────────────────
    @app.route("/wms/costing")
    def costing_page():
        if not H("logged_in")(): return redirect("/wms/login")
        if not _ok(): return redirect("/wms/dashboard")
        _ensure()
        return H("render")("main.html", page="costing", cost_methods=METHODS,
                           cost_can_write=not H("is_readonly")(), **H("base_ctx")(), error=None)

    @app.route("/wms/api/costing/settings", methods=["GET", "POST"])
    def costing_settings():
        if not _ok(): return _deny()
        _ensure()
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            if request.method == "POST":
                if H("is_readonly")(): return _deny()
                m = (request.json or {}).get("method")
                if m not in METHODS: return jsonify({"ok": False, "error": "Phương pháp không hợp lệ"})
                cur.execute("INSERT INTO cost_settings (k, v) VALUES ('method', %s) ON DUPLICATE KEY UPDATE v=VALUES(v)", (m,))
                c.commit()
                H("log_action")(f"Đổi phương pháp tính giá vốn: {METHODS[m]}", "cost_settings", None)
            cur.execute("SELECT ym, COUNT(*) n, SUM(value) v FROM cost_opening GROUP BY ym ORDER BY ym DESC")
            ops = [{"ym": r["ym"], "n": r["n"], "value": float(r["v"] or 0)} for r in cur.fetchall()]
            return jsonify({"ok": True, "method": get_method(cur), "methods": [[k, v] for k, v in METHODS.items()], "openings": ops})
        finally:
            cur.close(); c.close()

    @app.route("/wms/api/costing/nxt")
    def costing_nxt():
        if not _ok(): return _deny()
        ym = request.args.get("ym") or _ym(datetime.date.today())
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            rows, method = _nxt(cur, ym)
        finally:
            cur.close(); c.close()
        if request.args.get("xlsx") == "1":
            return H("export_xlsx_response")(f"NXT {ym}", [
                ("Mã hàng", "code"), ("Tên hàng", "name"), ("ĐVT", "uom"), ("Tồn đầu SL", "oq"), ("Tồn đầu GT", "ov"),
                ("Nhập mua SL", "iq"), ("Nhập mua GT", "iv"), ("Nhập khác SL", "nq"), ("Nhập khác GT", "nv"),
                ("Xuất SL", "xq"), ("Xuất GT", "xv"), ("Tồn cuối SL", "cq"), ("Tồn cuối GT", "cv"), ("Đơn giá BQ", "avg")],
                rows, f"NhapXuatTon_GiaTri_{ym}.xlsx")
        tot = {k: round(sum(r[k] for r in rows)) for k in ("ov", "iv", "nv", "xv", "cv")}
        return jsonify({"ok": True, "ym": ym, "method": method, "method_label": METHODS[method], "rows": rows, "totals": tot})

    @app.route("/wms/api/costing/profit")
    def costing_profit():
        if not _ok(): return _deny()
        today = datetime.date.today()
        dfrom = request.args.get("from") or today.replace(day=1).isoformat()
        dto = request.args.get("to") or today.isoformat()
        g = request.args.get("group") or "wo"
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            r = _profit(cur, dfrom, dto, g)
        finally:
            cur.close(); c.close()
        if request.args.get("xlsx") == "1":
            cols = ([("WO kinh doanh", "key"), ("Ngày duyệt", "date"), ("Khách hàng", "customer"), ("NV kinh doanh", "sales"),
                     ("Báo giá", "quote"), ("WO kỹ thuật", "tech_wo")] if g == "wo" else [("Nhóm", "key"), ("Số WO", "count")]) + [
                ("Doanh thu (trước VAT)", "revenue"), ("Giá vốn vật tư", "cost"), ("Lợi nhuận gộp", "profit"), ("Tỷ suất %", "margin")]
            return H("export_xlsx_response")("Lợi nhuận gộp", cols, r["lines"], f"LoiNhuanGop_{dfrom}_{dto}.xlsx")
        r.update({"ok": True, "method_label": METHODS[r["method"]]})
        return jsonify(r)

    @app.route("/wms/api/costing/opening/template")
    def costing_opening_template():
        """Mau ton dau ky: dien SL & gia tri tu bao cao Tong hop ton kho cua MISA."""
        if not _ok(): return _deny()
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute(f"""SELECT p.code, p.name, p.uom,
                (SELECT COUNT(*) FROM serial_items si WHERE si.product_id=p.id AND si.status IN ('in_stock','allocated','in_transit')) +
                (SELECT COALESCE(SUM(quantity),0) FROM stock_balance sb WHERE sb.product_id=p.id) +
                (SELECT COALESCE(SUM(length_remaining),0) FROM cable_rolls cr WHERE cr.product_id=p.id AND cr.status='active') as wms_qty
            FROM products p LEFT JOIN product_groups pg ON p.group_type=pg.code
            WHERE p.active=1 AND {MODE_SQL}<>'subscription' ORDER BY p.code""")
        rows = cur.fetchall(); cur.close(); c.close()
        for r in rows:
            r["wms_qty"] = float(r["wms_qty"] or 0); r["qty"] = None; r["value"] = None
        return H("export_xlsx_response")("Ton dau ky", [("Mã WMS", "code"), ("Tên hàng", "name"), ("ĐVT", "uom"),
                                                       ("SL tồn WMS hiện tại (tham khảo)", "wms_qty"), ("Số lượng tồn đầu kỳ", "qty"),
                                                       ("Giá trị tồn đầu kỳ", "value")], rows, "Mau_TonDauKy.xlsx")

    @app.route("/wms/api/costing/opening/import", methods=["POST"])
    def costing_opening_import():
        if not _ok() or H("is_readonly")(): return _deny()
        _ensure()
        ym = (request.form.get("ym") or "").strip()
        if len(ym) != 7 or ym[4] != "-":
            return jsonify({"ok": False, "error": "Chọn tháng bắt đầu tính (tồn đầu kỳ của tháng đó)"})
        f = request.files.get("file")
        if not f: return jsonify({"ok": False, "error": "Chọn file Excel"})
        import openpyxl
        try:
            ws = openpyxl.load_workbook(f, data_only=True).active
        except Exception as e:
            return jsonify({"ok": False, "error": f"Không đọc được file: {e}"})
        rows = list(ws.iter_rows(values_only=True))
        hdr = [str(h or "").strip().lower() for h in (rows[0] if rows else [])]
        def col(*names):
            for n in names:
                if n in hdr: return hdr.index(n)
            return None
        ic = col("mã wms", "mã hàng"); iq = col("số lượng tồn đầu kỳ", "số lượng", "sl tồn"); iv = col("giá trị tồn đầu kỳ", "giá trị", "thành tiền")
        if ic is None or iq is None or iv is None:
            return jsonify({"ok": False, "error": "File cần các cột: Mã WMS (hoặc Mã hàng), Số lượng tồn đầu kỳ, Giá trị tồn đầu kỳ"})
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("SELECT id, code FROM products"); idx = {str(r["code"]).strip().upper(): r["id"] for r in cur.fetchall() if r["code"]}
        try:
            cur.execute("SELECT entity_key, misa_code FROM misa_map WHERE entity='product' AND misa_code IS NOT NULL")
            for r in cur.fetchall():
                idx.setdefault(str(r["misa_code"]).strip().upper(), int(r["entity_key"]))
        except Exception:
            pass
        n, bad = 0, []
        for r in rows[1:]:
            code = str(r[ic] or "").strip()
            if not code: continue
            q, v = r[iq] if iq < len(r) else None, r[iv] if iv < len(r) else None
            if q in (None, "") and v in (None, ""): continue
            pid = idx.get(code.upper())
            if not pid:
                bad.append(code); continue
            try:
                q = float(q or 0); v = float(v or 0)
            except (TypeError, ValueError):
                bad.append(code); continue
            cur.execute("""INSERT INTO cost_opening (product_id, ym, qty, value) VALUES (%s,%s,%s,%s)
                ON DUPLICATE KEY UPDATE qty=VALUES(qty), value=VALUES(value), updated_at=NOW()""", (pid, ym, q, v))
            n += 1
        c.commit(); cur.close(); c.close()
        H("log_action")(f"Nhập tồn đầu kỳ giá vốn tháng {ym}: {n} mặt hàng", "cost_opening", None)
        return jsonify({"ok": True, "saved": n, "not_found": bad[:50]})

    @app.route("/wms/api/costing/opening/<ym>", methods=["DELETE"])
    def costing_opening_delete(ym):
        if not _ok() or H("is_readonly")(): return _deny()
        c = get_db(); cur = c.cursor()
        cur.execute("DELETE FROM cost_opening WHERE ym=%s", (ym,))
        c.commit(); cur.close(); c.close()
        return jsonify({"ok": True})
