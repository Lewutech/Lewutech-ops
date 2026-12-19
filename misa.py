# -*- coding: utf-8 -*-
"""Ket noi MISA SME: ghep ma + khai bao tai khoan + xuat chung tu ra Excel
de ke toan "Nhap tu Excel" vao MISA (buoc Ghep du lieu cua MISA tu khop cot
theo ten tieu de).

Loai chung tu xuat:
  mua_hang   Chung tu mua hang nhap kho (tu Hoa don NCC: hang tien + thue GTGT)
  xuat_kho   Phieu xuat kho: vat tu WO ky thuat da nghiem thu + phieu xuat
             tieu hao/thanh ly (khong co kho nhan, khong phai tra NCC)
  kiem_ke    Dieu chinh kiem ke: sheet Nhap (thua, Co 3381) + Xuat (thieu, No 1381)
  chuyen_kho Dieu chuyen giua 2 kho co MA KHO MISA khac nhau

Ma tren MISA: neu da khai bao "Ma MISA" thi dung, khong thi dung ma WMS.
Ma kho MISA: theo nhom hang (neu khai bao) -> theo kho WMS -> kho cha (kho
KTV) -> ten kho WMS. Don gia phieu xuat de trong: MISA tu tinh gia xuat kho
(binh quan gia quyen). Don gia nhap thua kiem ke = don gia binh quan (costing.py, theo phuong phap da cau hinh).
"""
import datetime, io
from flask import request, jsonify, session, redirect, send_file

MISA_ROLES = ["admin", "director", "accountant"]
DOC_TYPES = {"mua_hang": "Chứng từ mua hàng (hóa đơn NCC)", "xuat_kho": "Phiếu xuất kho",
             "kiem_ke": "Điều chỉnh kiểm kê", "chuyen_kho": "Chuyển kho nội bộ"}
DEFAULTS = {"tk_cong_no": "331", "tk_thue": "1331", "nhom_hhdv": "1", "tk_kho_mac_dinh": "1561",
            "tk_no_xuat_wo": "632", "tk_no_xuat_khac": "632", "tk_thieu": "1381", "tk_thua": "3381",
            "tk_no_hong": "811", "mau_so_hd": "", "prefix_mh": "NK-WMS", "prefix_xk": "XK-WMS",
            "prefix_ck": "CK-WMS"}
SETTING_LABELS = {
    "tk_kho_mac_dinh": "TK kho mặc định (khi nhóm hàng chưa khai báo)",
    "tk_cong_no": "TK công nợ NCC", "tk_thue": "TK thuế GTGT đầu vào", "nhom_hhdv": "Nhóm HHDV mua vào",
    "mau_so_hd": "Mẫu số HĐ mặc định (nếu có)",
    "tk_no_xuat_wo": "TK Nợ khi xuất lắp đặt cho khách (WO)", "tk_no_xuat_khac": "TK Nợ khi xuất dùng / tiêu hao khác",
    "tk_thieu": "TK Nợ khi thiếu kiểm kê (chờ xử lý)", "tk_no_hong": "TK Nợ khi hỏng / thanh lý (kiểm kê)",
    "tk_thua": "TK Có khi thừa kiểm kê (chờ xử lý)",
    "prefix_mh": "Tiền tố số chứng từ mua hàng", "prefix_xk": "Tiền tố số phiếu xuất", "prefix_ck": "Tiền tố số phiếu chuyển kho",
}


def init(app, ctx):
    H = lambda n: ctx[n]
    _st = {"tables": False}

    def get_db():
        return H("get_db")()

    def _ensure():
        if _st["tables"]:
            return
        c = get_db(); cur = c.cursor()
        cur.execute("""CREATE TABLE IF NOT EXISTS misa_settings (k VARCHAR(60) PRIMARY KEY, v VARCHAR(255))""")
        cur.execute("""CREATE TABLE IF NOT EXISTS misa_map (entity VARCHAR(20) NOT NULL, entity_key VARCHAR(60) NOT NULL,
            misa_code VARCHAR(80), tk_kho VARCHAR(20), PRIMARY KEY (entity, entity_key))""")
        cur.execute("""CREATE TABLE IF NOT EXISTS misa_exports (doc_type VARCHAR(20) NOT NULL, doc_key VARCHAR(80) NOT NULL,
            exported_at DATETIME DEFAULT CURRENT_TIMESTAMP, exported_by INT, PRIMARY KEY (doc_type, doc_key))""")
        c.commit(); cur.close(); c.close()
        _st["tables"] = True

    def _ok():
        return H("logged_in")() and H("get_role")() in MISA_ROLES

    def _can_write():
        return _ok() and not H("is_readonly")()

    def _deny():
        return jsonify({"ok": False, "error": "Chỉ Admin / Ban Giám đốc / Kế toán"}), 403

    # ── cau hinh ─────────────────────────────────────────────────────────
    def _settings(cur):
        cur.execute("SELECT k, v FROM misa_settings")
        s = dict(DEFAULTS)
        for r in cur.fetchall():
            if r["v"] not in (None, ""):
                s[r["k"]] = r["v"]
        return s

    def _maps(cur):
        cur.execute("SELECT entity, entity_key, misa_code, tk_kho FROM misa_map")
        m = {}
        for r in cur.fetchall():
            m[(r["entity"], str(r["entity_key"]))] = r
        return m

    class Ctx:
        """Tra cuu ma MISA / tai khoan cho 1 lan xuat."""
        def __init__(self, cur):
            self.s = _settings(cur); self.m = _maps(cur)
            cur.execute("SELECT id, code, name, uom, group_type FROM products")
            self.prod = {r["id"]: r for r in cur.fetchall()}
            cur.execute("SELECT id, code, name FROM suppliers")
            self.sup = {r["id"]: r for r in cur.fetchall()}
            cur.execute("SELECT id, name, type, parent_id FROM warehouses")
            self.wh = {r["id"]: r for r in cur.fetchall()}
            self.missing = {"product": set(), "supplier": set()}

        def code(self, entity, key, fallback):
            r = self.m.get((entity, str(key)))
            if r and r.get("misa_code"):
                return r["misa_code"]
            if entity in self.missing:
                self.missing[entity].add(fallback)
            return fallback

        def p(self, pid):
            return self.prod.get(pid) or {"code": f"#{pid}", "name": "", "uom": "", "group_type": ""}

        def p_code(self, pid):
            return self.code("product", pid, self.p(pid)["code"])

        def tk_kho(self, pid):
            g = self.p(pid).get("group_type") or ""
            r = self.m.get(("group", g))
            return (r and r.get("tk_kho")) or self.s["tk_kho_mac_dinh"]

        def kho(self, wh_id, pid=None):
            if pid is not None:
                g = self.p(pid).get("group_type") or ""
                r = self.m.get(("group", g))
                if r and r.get("misa_code"):
                    return r["misa_code"]
            seen = 0
            w = wh_id
            last = wh_id
            while w and seen < 5:
                r = self.m.get(("warehouse", str(w)))
                if r and r.get("misa_code"):
                    return r["misa_code"]
                last = w
                ww = self.wh.get(w)
                if not ww or ww.get("type") != "mobile" or not ww.get("parent_id"):
                    break
                w = ww["parent_id"]; seen += 1
            return (self.wh.get(last) or {}).get("name") or ""

        def sup_code(self, sid):
            s = self.sup.get(sid) or {}
            return self.code("supplier", sid, s.get("code") or s.get("name") or "")

    def _d(v):
        if isinstance(v, datetime.datetime):
            return v.date()
        if isinstance(v, str) and len(v) >= 10:
            try: return datetime.date.fromisoformat(v[:10])
            except ValueError: return v
        return v

    def _exported(cur, dtype):
        cur.execute("SELECT doc_key FROM misa_exports WHERE doc_type=%s", (dtype,))
        return {r["doc_key"] for r in cur.fetchall()}

    def _avg_cost(cur, upto):
        """Binh quan gia mua (hoa don NCC chua huy) den ngay 'upto' cho moi san pham."""
        cur.execute("""SELECT il.product_id, SUM(il.quantity) q, SUM(il.amount) a FROM invoice_lines il
            JOIN supplier_invoices si ON il.invoice_id=si.id
            WHERE si.status<>'cancelled' AND si.invoice_date<=%s GROUP BY il.product_id""", (upto,))
        return {r["product_id"]: (float(r["a"] or 0) / float(r["q"])) for r in cur.fetchall() if r["q"]}

    # ── du lieu tung loai chung tu ───────────────────────────────────────
    def build_mua_hang(cur, X, dfrom, dto):
        cur.execute("""SELECT si.*, po.warehouse_id as po_wh, s.name as sup_name FROM supplier_invoices si
            LEFT JOIN purchase_orders po ON si.po_id=po.id LEFT JOIN suppliers s ON si.supplier_id=s.id
            WHERE si.status NOT IN ('cancelled','draft') AND si.invoice_date BETWEEN %s AND %s ORDER BY si.invoice_date, si.id""", (dfrom, dto))
        invs = cur.fetchall()
        cur.execute("SELECT id FROM warehouses WHERE type='central' ORDER BY id LIMIT 1")
        cw = cur.fetchone(); central = cw["id"] if cw else None
        docs = []
        for inv in invs:
            cur.execute("SELECT * FROM invoice_lines WHERE invoice_id=%s ORDER BY id", (inv["id"],))
            wh = inv.get("po_wh") or central
            no = f"{X.s['prefix_mh']}-{inv['id']}"
            rows = []
            for l in cur.fetchall():
                p = X.p(l["product_id"]); qty = float(l["quantity"]); price = float(l["unit_price"]); amt = float(l["amount"] or qty * price)
                vr = float(l.get("vat_rate") or 0)
                rows.append({
                    "Ngày hạch toán (*)": _d(inv["invoice_date"]), "Ngày chứng từ (*)": _d(inv["invoice_date"]), "Số chứng từ (*)": no,
                    "Mã nhà cung cấp": X.sup_code(inv["supplier_id"]), "Tên nhà cung cấp": inv.get("sup_name") or "",
                    "Diễn giải": f"Mua hàng của {inv.get('sup_name') or ''} theo hóa đơn {inv['invoice_no']}",
                    "Mẫu số HĐ": inv.get("invoice_template") or X.s.get("mau_so_hd") or "", "Ký hiệu HĐ": inv.get("invoice_series") or inv.get("series") or "",
                    "Số hóa đơn": inv["invoice_no"], "Ngày hóa đơn": _d(inv["invoice_date"]),
                    "Mã hàng (*)": X.p_code(l["product_id"]), "Tên hàng": p["name"], "Mã kho": X.kho(wh, l["product_id"]),
                    "TK kho": X.tk_kho(l["product_id"]), "TK công nợ": X.s["tk_cong_no"], "ĐVT": p.get("uom") or "",
                    "Số lượng": qty, "Đơn giá": price, "Thành tiền": amt, "% thuế GTGT": vr,
                    "Tiền thuế GTGT": round(amt * vr / 100), "TK thuế GTGT": X.s["tk_thue"], "Nhóm HHDV mua vào": X.s["nhom_hhdv"],
                    "Tham chiếu WMS": f"HĐ NCC #{inv['id']}" + (f" / PO {inv.get('po_id')}" if inv.get("po_id") else ""),
                })
            if rows:
                docs.append({"key": str(inv["id"]), "no": no, "date": _d(inv["invoice_date"]), "desc": f"HĐ {inv['invoice_no']} – {inv.get('sup_name') or ''}", "rows": rows})
        return {"Mua hàng": docs}

    def _xk_row(X, date, no, desc, obj, pid, wh, qty, tk_no, serial="", ref=""):
        p = X.p(pid)
        return {"Ngày hạch toán (*)": date, "Ngày chứng từ (*)": date, "Số chứng từ (*)": no, "Diễn giải": desc,
                "Tên đối tượng": obj, "Mã hàng (*)": X.p_code(pid), "Tên hàng": p["name"], "Mã kho (*)": X.kho(wh, pid),
                "TK Nợ": tk_no, "TK Có": X.tk_kho(pid), "ĐVT": p.get("uom") or "", "Số lượng": qty,
                "Đơn giá": None, "Thành tiền": None, "Mã quy cách": serial, "Tham chiếu WMS": ref}

    def build_xuat_kho(cur, X, dfrom, dto):
        docs = []
        # 1) Vat tu WO ky thuat da nghiem thu (khong tinh nhom D - thue bao)
        cur.execute("""SELECT wo.id, wo.wo_code, wo.customer_name, COALESCE(wo.nghiem_thu_at, wo.completed_at) as done_at,
                u.warehouse_id as ktv_wh, u.full_name as ktv
            FROM work_orders wo LEFT JOIN users u ON wo.technician_user_id=u.id
            WHERE wo.status='completed' AND DATE(COALESCE(wo.nghiem_thu_at, wo.completed_at)) BETWEEN %s AND %s
            ORDER BY done_at, wo.id""", (dfrom, dto))
        for wo in cur.fetchall():
            cur.execute("""SELECT wm.id, wm.product_id, wm.quantity, wm.length_used, p.group_type,
                    COALESCE(pg.stock_mode, CASE p.group_type WHEN 'A' THEN 'serial' WHEN 'C' THEN 'cable' WHEN 'D' THEN 'subscription' ELSE 'qty' END) as mode
                FROM wo_materials wm JOIN products p ON wm.product_id=p.id LEFT JOIN product_groups pg ON p.group_type=pg.code
                WHERE wm.wo_id=%s AND wm.status='allocated' AND wm.action='used'""", (wo["id"],))
            mats = cur.fetchall()
            no = f"{X.s['prefix_xk']}-{wo['wo_code']}"
            date = _d(wo["done_at"])
            desc = f"Xuất kho lắp đặt WO {wo['wo_code']}" + (f" – {wo['customer_name']}" if wo.get("customer_name") else "")
            rows = []
            for m in mats:
                if m["mode"] == "subscription":
                    continue
                if m["mode"] == "serial":
                    cur.execute("""SELECT si.serial, si.warehouse_id FROM wo_material_serials ws JOIN serial_items si ON ws.serial_item_id=si.id
                        WHERE ws.wo_material_id=%s""", (m["id"],))
                    sers = cur.fetchall()
                    for s in sers:
                        rows.append(_xk_row(X, date, no, desc, wo.get("customer_name") or "", m["product_id"], s["warehouse_id"] or wo["ktv_wh"], 1,
                                            X.s["tk_no_xuat_wo"], s["serial"], f"WO {wo['wo_code']}"))
                    if not sers and float(m["quantity"] or 0):
                        rows.append(_xk_row(X, date, no, desc, wo.get("customer_name") or "", m["product_id"], wo["ktv_wh"], float(m["quantity"]),
                                            X.s["tk_no_xuat_wo"], "", f"WO {wo['wo_code']}"))
                else:
                    q = float((m["length_used"] if m["mode"] == "cable" else m["quantity"]) or 0)
                    if q:
                        rows.append(_xk_row(X, date, no, desc, wo.get("customer_name") or "", m["product_id"], wo["ktv_wh"], q,
                                            X.s["tk_no_xuat_wo"], "", f"WO {wo['wo_code']}"))
            if rows:
                docs.append({"key": f"WO:{wo['id']}", "no": no, "date": date, "desc": desc, "rows": rows})
        # 2) Phieu xuat tieu hao / thanh ly (khong co kho nhan, khong phai tra NCC, khong phai ADJ kiem ke)
        cur.execute("""SELECT sm.* FROM stock_movements sm
            WHERE sm.type='outbound' AND sm.to_warehouse_id IS NULL AND sm.supplier_id IS NULL AND sm.status='confirmed'
              AND sm.doc_no NOT LIKE 'ADJ-%%' AND DATE(sm.created_at) BETWEEN %s AND %s ORDER BY sm.created_at, sm.id""", (dfrom, dto))
        for mv in cur.fetchall():
            docs.append(_mv_doc(cur, X, mv, X.s["tk_no_xuat_khac"], f"{X.s['prefix_xk']}-{mv['doc_no']}",
                                f"Xuất kho {mv['doc_no']}" + (f" – {mv['notes']}" if mv.get("notes") else ""), "MV"))
        return {"Xuất kho": [d for d in docs if d["rows"]]}

    def _mv_lines(cur, mv_id):
        cur.execute("""SELECT ml.*, si.serial FROM movement_lines ml LEFT JOIN serial_items si ON ml.serial_item_id=si.id
            WHERE ml.movement_id=%s ORDER BY ml.id""", (mv_id,))
        return cur.fetchall()

    def _mv_doc(cur, X, mv, tk_no, no, desc, prefix, wh_field="from_warehouse_id"):
        date = _d(mv["created_at"])
        rows = []
        for l in _mv_lines(cur, mv["id"]):
            q = float((l.get("length_used") if l.get("cable_roll_id") else l.get("quantity")) or 0) or (1 if l.get("serial_item_id") else 0)
            if not q:
                continue
            rows.append(_xk_row(X, date, no, desc, "", l["product_id"], mv[wh_field], q, tk_no, l.get("serial") or "", mv["doc_no"]))
        return {"key": f"{prefix}:{mv['id']}", "no": no, "date": date, "desc": desc, "rows": rows}

    def build_kiem_ke(cur, X, dfrom, dto):
        try:
            cur.execute("""SELECT st.*, mi.created_at as in_at FROM stocktakes st LEFT JOIN stock_movements mi ON st.adj_in_id=mi.id
                WHERE st.status='approved' AND DATE(st.approved_at) BETWEEN %s AND %s ORDER BY st.approved_at""", (dfrom, dto))
            sts = cur.fetchall()
        except Exception:
            return {"Nhập thừa kiểm kê": [], "Xuất thiếu kiểm kê": []}
        comp = ctx.get("COST_COMPUTE")
        cres = comp(cur, dto) if comp else None
        fallback = _avg_cost(cur, dto)
        cost_at = lambda pid, d: (cres["unit"](pid, d) if cres else 0) or fallback.get(pid, 0)
        nhap, xuat = [], []
        for st in sts:
            date = _d(st["approved_at"])
            cur.execute("SELECT id, product_id, reason FROM stocktake_lines WHERE stocktake_id=%s", (st["id"],))
            reason_of = {}
            for l in cur.fetchall():
                reason_of[l["product_id"]] = l["reason"]
            if st.get("adj_in_id"):
                cur.execute("SELECT * FROM stock_movements WHERE id=%s", (st["adj_in_id"],))
                mv = cur.fetchone()
                no = f"{X.s['prefix_xk'].replace('XK', 'NK')}-{st['st_no']}"
                rows = []
                for l in _mv_lines(cur, mv["id"]):
                    q = float((l.get("length_used") if l.get("cable_roll_id") else l.get("quantity")) or 0) or 1
                    p = X.p(l["product_id"]); price = round(cost_at(l["product_id"], date))
                    rows.append({"Ngày hạch toán (*)": date, "Ngày chứng từ (*)": date, "Số chứng từ (*)": no,
                                 "Diễn giải": f"Nhập thừa theo kiểm kê {st['st_no']}", "Mã hàng (*)": X.p_code(l["product_id"]), "Tên hàng": p["name"],
                                 "Mã kho (*)": X.kho(mv["to_warehouse_id"], l["product_id"]), "TK Nợ": X.tk_kho(l["product_id"]), "TK Có": X.s["tk_thua"],
                                 "ĐVT": p.get("uom") or "", "Số lượng": q, "Đơn giá": price, "Thành tiền": round(price * q),
                                 "Mã quy cách": l.get("serial") or "", "Tham chiếu WMS": f"{st['st_no']} / {mv['doc_no']}"})
                if rows:
                    nhap.append({"key": f"IN:{st['id']}", "no": no, "date": date, "desc": f"Thừa kiểm kê {st['st_no']}", "rows": rows})
            if st.get("adj_out_id"):
                cur.execute("SELECT * FROM stock_movements WHERE id=%s", (st["adj_out_id"],))
                mv = cur.fetchone()
                no = f"{X.s['prefix_xk']}-{st['st_no']}"
                rows = []
                for l in _mv_lines(cur, mv["id"]):
                    q = float((l.get("length_used") if l.get("cable_roll_id") else l.get("quantity")) or 0) or 1
                    tk_no = X.s["tk_no_hong"] if reason_of.get(l["product_id"]) == "damaged" else X.s["tk_thieu"]
                    rows.append(_xk_row(X, date, no, f"Xuất thiếu theo kiểm kê {st['st_no']}", "", l["product_id"], mv["from_warehouse_id"], q,
                                        tk_no, l.get("serial") or "", f"{st['st_no']} / {mv['doc_no']}"))
                if rows:
                    xuat.append({"key": f"OUT:{st['id']}", "no": no, "date": date, "desc": f"Thiếu kiểm kê {st['st_no']}", "rows": rows})
        return {"Nhập thừa kiểm kê": nhap, "Xuất thiếu kiểm kê": xuat}

    def build_chuyen_kho(cur, X, dfrom, dto):
        cur.execute("""SELECT sm.* FROM stock_movements sm WHERE sm.type='outbound' AND sm.to_warehouse_id IS NOT NULL
            AND sm.status='confirmed' AND DATE(sm.created_at) BETWEEN %s AND %s ORDER BY sm.created_at, sm.id""", (dfrom, dto))
        docs = []
        for mv in cur.fetchall():
            date = _d(mv["created_at"]); no = f"{X.s['prefix_ck']}-{mv['doc_no']}"
            fw, tw = X.wh.get(mv["from_warehouse_id"], {}).get("name", ""), X.wh.get(mv["to_warehouse_id"], {}).get("name", "")
            rows = []
            for l in _mv_lines(cur, mv["id"]):
                k_from, k_to = X.kho(mv["from_warehouse_id"], l["product_id"]), X.kho(mv["to_warehouse_id"], l["product_id"])
                if k_from == k_to:
                    continue      # cung 1 kho tren MISA -> khong can chung tu
                q = float((l.get("length_used") if l.get("cable_roll_id") else l.get("quantity")) or 0) or (1 if l.get("serial_item_id") else 0)
                if not q:
                    continue
                p = X.p(l["product_id"])
                rows.append({"Ngày hạch toán (*)": date, "Ngày chứng từ (*)": date, "Số chứng từ (*)": no,
                             "Diễn giải": f"Chuyển kho {fw} → {tw} ({mv['doc_no']})", "Mã hàng (*)": X.p_code(l["product_id"]), "Tên hàng": p["name"],
                             "Xuất tại kho (*)": k_from, "Nhập tại kho (*)": k_to, "TK Nợ": X.tk_kho(l["product_id"]), "TK Có": X.tk_kho(l["product_id"]),
                             "ĐVT": p.get("uom") or "", "Số lượng": q, "Mã quy cách": l.get("serial") or "", "Tham chiếu WMS": mv["doc_no"]})
            if rows:
                docs.append({"key": f"MV:{mv['id']}", "no": no, "date": date, "desc": f"{mv['doc_no']}: {fw} → {tw}", "rows": rows})
        return {"Chuyển kho": docs}

    BUILDERS = {"mua_hang": build_mua_hang, "xuat_kho": build_xuat_kho, "kiem_ke": build_kiem_ke, "chuyen_kho": build_chuyen_kho}

    def _collect(cur, dtype, dfrom, dto, only_new):
        X = Ctx(cur)
        sheets = BUILDERS[dtype](cur, X, dfrom, dto)
        done = _exported(cur, dtype)
        out = {}
        for name, docs in sheets.items():
            for d in docs:
                d["exported"] = d["key"] in done
            out[name] = [d for d in docs if not (only_new and d["exported"])]
        return out, X

    def _params():
        a = request.args if request.method == "GET" else (request.json or {})
        dtype = a.get("type") or "mua_hang"
        if dtype not in BUILDERS:
            dtype = "mua_hang"
        today = datetime.date.today()
        dfrom = a.get("from") or today.replace(day=1).isoformat()
        dto = a.get("to") or today.isoformat()
        only_new = str(a.get("only_new", "1")) in ("1", "true", "True")
        return dtype, dfrom, dto, only_new

    # ── TRANG & API ──────────────────────────────────────────────────────
    @app.route("/wms/misa")
    def misa_page():
        if not H("logged_in")(): return redirect("/wms/login")
        if not _ok(): return redirect("/wms/dashboard")
        _ensure()
        return H("render")("main.html", page="misa", misa_doc_types=DOC_TYPES, misa_can_write=_can_write(), **H("base_ctx")(), error=None)

    @app.route("/wms/api/misa/preview")
    def misa_preview():
        if not _ok(): return _deny()
        _ensure()
        dtype, dfrom, dto, only_new = _params()
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            sheets, X = _collect(cur, dtype, dfrom, dto, only_new)
        except Exception as e:
            return jsonify({"ok": False, "error": f"Lỗi đọc dữ liệu: {e}"})
        finally:
            cur.close(); c.close()
        res = {name: [{"key": d["key"], "no": d["no"], "date": str(d["date"]), "desc": d["desc"], "lines": len(d["rows"]), "exported": d["exported"]} for d in docs]
               for name, docs in sheets.items()}
        return jsonify({"ok": True, "sheets": res,
                        "missing": {"product": sorted(X.missing["product"])[:200], "supplier": sorted(X.missing["supplier"])[:200]}})

    @app.route("/wms/api/misa/export")
    def misa_export():
        if not _ok(): return _deny()
        _ensure()
        dtype, dfrom, dto, only_new = _params()
        mark = request.args.get("mark") == "1" and _can_write()
        import openpyxl
        from openpyxl.styles import Font, PatternFill
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            sheets, X = _collect(cur, dtype, dfrom, dto, only_new)
            wb = openpyxl.Workbook(); wb.remove(wb.active)
            total = 0
            for name, docs in sheets.items():
                ws = wb.create_sheet(name[:31])
                rows = [r for d in docs for r in d["rows"]]
                cols = list(rows[0].keys()) if rows else ["Không có chứng từ trong khoảng ngày đã chọn"]
                ws.append(cols)
                for cell in ws[1]:
                    cell.font = Font(bold=True); cell.fill = PatternFill("solid", fgColor="DDEBF7")
                for r in rows:
                    ws.append([r.get(k) for k in cols])
                for i, col in enumerate(ws.columns, 1):
                    mx = max((len(str(x.value)) for x in col if x.value not in (None, "")), default=8)
                    ws.column_dimensions[col[0].column_letter].width = min(mx + 3, 48)
                    if cols[i - 1].startswith("Ngày"):
                        for x in col[1:]:
                            x.number_format = "DD/MM/YYYY"
                    if cols[i - 1] in ("Đơn giá", "Thành tiền", "Tiền thuế GTGT", "Số lượng"):
                        for x in col[1:]:
                            x.number_format = "#,##0.###"
                ws.freeze_panes = "A2"
                total += len(docs)
            if mark:
                for docs in sheets.values():
                    for d in docs:
                        cur.execute("""INSERT INTO misa_exports (doc_type, doc_key, exported_by) VALUES (%s,%s,%s)
                            ON DUPLICATE KEY UPDATE exported_at=NOW(), exported_by=VALUES(exported_by)""", (dtype, d["key"], session.get("user_id")))
                c.commit()
        finally:
            cur.close(); c.close()
        buf = io.BytesIO(); wb.save(buf); buf.seek(0)
        H("log_action")(f"Xuất MISA {dtype} {dfrom}→{dto} ({total} chứng từ)", "misa_exports", None)
        return send_file(buf, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                         as_attachment=True, download_name=f"MISA_{dtype}_{dfrom}_{dto}.xlsx")

    @app.route("/wms/api/misa/unmark", methods=["POST"])
    def misa_unmark():
        if not _can_write(): return _deny()
        d = request.json or {}
        c = get_db(); cur = c.cursor()
        cur.execute("DELETE FROM misa_exports WHERE doc_type=%s AND doc_key=%s", (d.get("type"), d.get("key")))
        c.commit(); cur.close(); c.close()
        return jsonify({"ok": True})

    @app.route("/wms/api/misa/settings", methods=["GET", "POST"])
    def misa_settings():
        if not _ok(): return _deny()
        _ensure()
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            if request.method == "POST":
                if not _can_write(): return _deny()
                for k, v in (request.json or {}).items():
                    if k in DEFAULTS:
                        cur.execute("INSERT INTO misa_settings (k, v) VALUES (%s,%s) ON DUPLICATE KEY UPDATE v=VALUES(v)", (k, (str(v or "")).strip()[:255]))
                c.commit()
                H("log_action")("Cập nhật cấu hình MISA", "misa_settings", None)
            s = _settings(cur)
            m = _maps(cur)
            cur.execute("SELECT code, name FROM product_groups ORDER BY code")
            groups = [{"code": g["code"], "name": g["name"], "misa_code": (m.get(("group", g["code"])) or {}).get("misa_code") or "",
                       "tk_kho": (m.get(("group", g["code"])) or {}).get("tk_kho") or ""} for g in cur.fetchall()]
            cur.execute("""SELECT w.id, w.name, w.type, p.name as parent_name FROM warehouses w LEFT JOIN warehouses p ON w.parent_id=p.id
                WHERE w.active=1 ORDER BY w.type='mobile', w.name""")
            whs = [{**w, "misa_code": (m.get(("warehouse", str(w["id"]))) or {}).get("misa_code") or ""} for w in cur.fetchall()]
            return jsonify({"ok": True, "settings": s, "labels": [[k, v] for k, v in SETTING_LABELS.items()], "groups": groups, "warehouses": whs})
        finally:
            cur.close(); c.close()

    @app.route("/wms/api/misa/map", methods=["GET", "POST"])
    def misa_map():
        """GET ?entity=product|supplier&q=&missing=1 ; POST {entity, items:[{key, misa_code, tk_kho}]}"""
        if not _ok(): return _deny()
        _ensure()
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            if request.method == "POST":
                if not _can_write(): return _deny()
                d = request.json or {}
                ent = d.get("entity")
                if ent not in ("product", "supplier", "warehouse", "group"):
                    return jsonify({"ok": False, "error": "Loại không hợp lệ"})
                n = 0
                for it in d.get("items", []):
                    key = str(it.get("key") or "").strip()
                    if not key: continue
                    code = (it.get("misa_code") or "").strip()[:80] or None
                    tk = (it.get("tk_kho") or "").strip()[:20] or None
                    if not code and not tk:
                        cur.execute("DELETE FROM misa_map WHERE entity=%s AND entity_key=%s", (ent, key))
                    else:
                        cur.execute("""INSERT INTO misa_map (entity, entity_key, misa_code, tk_kho) VALUES (%s,%s,%s,%s)
                            ON DUPLICATE KEY UPDATE misa_code=VALUES(misa_code), tk_kho=VALUES(tk_kho)""", (ent, key, code, tk))
                    n += 1
                c.commit()
                return jsonify({"ok": True, "saved": n})
            ent = request.args.get("entity", "product")
            q = (request.args.get("q") or "").strip()
            par = [f"%{q}%", f"%{q}%"] if q else []
            if ent == "supplier":
                cur.execute(f"""SELECT s.id, s.code, s.name FROM suppliers s
                    WHERE 1=1 {"AND (s.code LIKE %s OR s.name LIKE %s)" if q else ""} ORDER BY s.name LIMIT 500""", par)
            else:
                ent = "product"
                cur.execute(f"""SELECT p.id, p.code, p.name, p.uom, p.group_type FROM products p
                    WHERE p.active=1 {"AND (p.code LIKE %s OR p.name LIKE %s)" if q else ""} ORDER BY p.code LIMIT 500""", par)
            rows = cur.fetchall()
            mm = _maps(cur)
            for r in rows:
                r["misa_code"] = (mm.get((ent, str(r["id"]))) or {}).get("misa_code")
            if request.args.get("missing") == "1":
                rows = [r for r in rows if not r.get("misa_code")]
            return jsonify({"ok": True, "data": rows})
        finally:
            cur.close(); c.close()

    @app.route("/wms/api/misa/map/export")
    def misa_map_export():
        """File Excel de ke toan dien Ma MISA roi nhap lai."""
        if not _ok(): return _deny()
        _ensure()
        ent = request.args.get("entity", "product")
        c = get_db(); cur = c.cursor(dictionary=True)
        if ent == "supplier":
            cur.execute("SELECT s.id, s.code as wms, s.name, s.tax_code as extra FROM suppliers s ORDER BY s.name")
            cols = [("Mã WMS", "wms"), ("Tên nhà cung cấp", "name"), ("Mã số thuế", "extra"), ("Mã MISA", "misa_code")]
        else:
            ent = "product"
            cur.execute("SELECT p.id, p.code as wms, p.name, p.uom as extra FROM products p WHERE p.active=1 ORDER BY p.code")
            cols = [("Mã WMS", "wms"), ("Tên vật tư/thiết bị", "name"), ("ĐVT", "extra"), ("Mã MISA", "misa_code")]
        rows = cur.fetchall()
        mm = _maps(cur)
        for r in rows:
            r["misa_code"] = (mm.get((ent, str(r["id"]))) or {}).get("misa_code")
        cur.close(); c.close()
        return H("export_xlsx_response")("Ghép mã MISA", cols, rows, f"GhepMa_MISA_{ent}.xlsx")

    @app.route("/wms/api/misa/map/import", methods=["POST"])
    def misa_map_import():
        """Nhap file da dien (cot 'Mã WMS' + 'Mã MISA')."""
        if not _can_write(): return _deny()
        _ensure()
        ent = request.form.get("entity", "product")
        f = request.files.get("file")
        if not f: return jsonify({"ok": False, "error": "Chọn file Excel"})
        import openpyxl
        try:
            ws = openpyxl.load_workbook(f, data_only=True).active
        except Exception as e:
            return jsonify({"ok": False, "error": f"Không đọc được file: {e}"})
        rows = list(ws.iter_rows(values_only=True))
        if not rows: return jsonify({"ok": False, "error": "File trống"})
        hdr = [str(h or "").strip().lower() for h in rows[0]]
        try:
            iw = hdr.index("mã wms"); im = hdr.index("mã misa")
        except ValueError:
            return jsonify({"ok": False, "error": "File cần có cột 'Mã WMS' và 'Mã MISA' (dùng file tải từ nút Tải danh sách)"})
        c = get_db(); cur = c.cursor(dictionary=True)
        if ent == "supplier":
            cur.execute("SELECT id, code FROM suppliers"); idx = {str(r["code"]).strip().upper(): r["id"] for r in cur.fetchall() if r["code"]}
        else:
            cur.execute("SELECT id, code FROM products"); idx = {str(r["code"]).strip().upper(): r["id"] for r in cur.fetchall() if r["code"]}
        n, notfound = 0, []
        for r in rows[1:]:
            w = str(r[iw] or "").strip(); m = str(r[im] or "").strip() if im < len(r) else ""
            if not w: continue
            pid = idx.get(w.upper())
            if not pid:
                notfound.append(w); continue
            if m:
                cur.execute("""INSERT INTO misa_map (entity, entity_key, misa_code) VALUES (%s,%s,%s)
                    ON DUPLICATE KEY UPDATE misa_code=VALUES(misa_code)""", (ent, str(pid), m[:80]))
            else:
                cur.execute("DELETE FROM misa_map WHERE entity=%s AND entity_key=%s AND tk_kho IS NULL", (ent, str(pid)))
            n += 1
        c.commit(); cur.close(); c.close()
        return jsonify({"ok": True, "saved": n, "not_found": notfound[:50]})
