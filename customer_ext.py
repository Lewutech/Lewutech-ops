# -*- coding: utf-8 -*-
"""Khach hang - kiem tra trung lap (12/2026).

  * Ma so thue (MST) trung -> CHAN khi tao / sua (chuan hoa: bo khoang trang, dau cham;
    MST chi nhanh co hau to -001 la MST khac).
  * Ten phap ly gan giong (bo "Cong ty", "TNHH", "Co phan"..., bo dau) -> CANH BAO, nguoi tao
    xac nhan moi luu (confirm_duplicate).
  * Canh bao chi hien ma KH + ten + Sales dang phu trach (khong lo chi tiet KH cua nguoi khac).
  * Bao cao "khach hang nghi trung" cho quan ly.
  * Xoa KH (12/2026): Sales phu trach KH, Quan ly KD / BGD / Admin, chi khi KH CHUA phat sinh chung tu nao
    (bao gia, hop dong, ticket, WO...). Lien he + dia diem cua KH bi xoa theo. Bang tham chieu
    duoc do tu dong qua information_schema (cot *customer_id* / *site_id*) nen bang moi them
    sau nay cung duoc kiem tra.
"""
import re
import unicodedata
from difflib import SequenceMatcher
from flask import request, jsonify

LEGAL_WORDS = [
    "cong ty", "cty", "trach nhiem huu han", "tnhh", "co phan", "cp", "jsc", "mtv", "mot thanh vien",
    "hai thanh vien tro len", "2 thanh vien", "doanh nghiep tu nhan", "dntn", "tap doan", "tong cong ty",
    "chi nhanh", "van phong dai dien", "vpdd", "company", "co ltd", "co., ltd", "limited", "ltd", "corporation",
    "corp", "joint stock", "inc", "viet nam", "vietnam", "vn",
]


def unaccent(s):
    s = (s or "").replace("đ", "d").replace("Đ", "D")
    return "".join(ch for ch in unicodedata.normalize("NFD", s) if unicodedata.category(ch) != "Mn").lower()


def norm_tax(t):
    return re.sub(r"[\s.]", "", (t or "").strip()).upper()


def norm_name(n):
    s = " " + re.sub(r"[^a-z0-9]+", " ", unaccent(n)) + " "
    for w in sorted(LEGAL_WORDS, key=len, reverse=True):
        s = re.sub(r"\s" + re.escape(re.sub(r"[^a-z0-9]+", " ", w)) + r"(?=\s)", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def similar(a, b):
    if not a or not b: return 0.0
    if a == b: return 1.0
    if len(a) >= 5 and len(b) >= 5 and (a in b or b in a):
        return 0.92
    return SequenceMatcher(None, a, b).ratio()


# Bang con "thuoc ve" KH -> xoa theo KH. Moi bang khac co cot customer_id/site_id -> chan xoa.
OWNED_TABLES = ("customers", "contacts", "customer_sites")
REF_LABELS = {
    "quotations": "báo giá", "quotation_items": "kênh/dòng báo giá", "contracts": "hợp đồng",
    "contract_equipment": "thiết bị hợp đồng", "contract_renewals": "gia hạn hợp đồng",
    "tickets": "ticket", "ticket_appointments": "lịch hẹn ticket", "crm_work_orders": "WO CRM",
    "work_orders": "WO", "serial_items": "thiết bị lắp đặt", "rma_tickets": "phiếu RMA",
    "invoice_lines": "dòng hóa đơn", "input_subscriptions": "thuê bao",
}
_REF_COLS = {}


def _ref_columns(cur):
    """[(bang, cot, loai)] - loai 'cust' | 'site'. Cache theo tien trinh."""
    cur.execute("SELECT DATABASE() AS db")
    row = cur.fetchone(); db = row["db"] if isinstance(row, dict) else row[0]
    if db in _REF_COLS: return _REF_COLS[db]
    cur.execute("""SELECT c.TABLE_NAME AS t, c.COLUMN_NAME AS col FROM information_schema.COLUMNS c
        JOIN information_schema.TABLES tb ON tb.TABLE_SCHEMA=c.TABLE_SCHEMA AND tb.TABLE_NAME=c.TABLE_NAME
        WHERE c.TABLE_SCHEMA=DATABASE() AND tb.TABLE_TYPE='BASE TABLE'
          AND (c.COLUMN_NAME LIKE '%%customer\\_id%%' OR c.COLUMN_NAME LIKE '%%site\\_id%%'
               OR c.COLUMN_NAME IN ('site_a_id','site_b_id'))
          AND c.DATA_TYPE IN ('int','bigint','mediumint','smallint')""")
    out = []
    for r in cur.fetchall():
        t, col = (r["t"], r["col"]) if isinstance(r, dict) else (r[0], r[1])
        if t in OWNED_TABLES: continue
        out.append((t, col, "cust" if "customer" in col else "site"))
    _REF_COLS[db] = out
    return out


def customer_references(cur, cid):
    """Liet ke chung tu dang tham chieu KH (truc tiep hoac qua dia diem). [] = xoa duoc."""
    cur.execute("SELECT id FROM customer_sites WHERE customer_id=%s", (cid,))
    sites = [(r["id"] if isinstance(r, dict) else r[0]) for r in cur.fetchall()]
    counts = {}
    for t, col, kind in _ref_columns(cur):
        if kind == "cust":
            cur.execute(f"SELECT COUNT(*) AS n FROM `{t}` WHERE `{col}`=%s", (cid,))
        elif sites:
            cur.execute(f"SELECT COUNT(*) AS n FROM `{t}` WHERE `{col}` IN ({','.join(['%s'] * len(sites))})", tuple(sites))
        else:
            continue
        r = cur.fetchone(); n = r["n"] if isinstance(r, dict) else r[0]
        if n: counts[t] = counts.get(t, 0) + int(n)
    return [{"table": t, "label": REF_LABELS.get(t, t), "count": n} for t, n in counts.items()]


def refs_text(refs):
    return ", ".join(f"{r['count']} {r['label']}" for r in refs)


def init(app, ctx):
    H = lambda n: ctx[n]

    def find_duplicates(cur, name, tax_code, exclude_id=None, threshold=0.88):
        """{'tax': {...} | None, 'names': [{...}]} - KH trung MST / ten gan giong."""
        out = {"tax": None, "names": []}
        t = norm_tax(tax_code)
        if t:
            cur.execute("""SELECT cu.id, cu.code, cu.name, cu.tax_code, u.full_name AS sales_name FROM customers cu
                LEFT JOIN users u ON cu.sales_user_id=u.id
                WHERE REPLACE(REPLACE(UPPER(COALESCE(cu.tax_code,'')),' ',''),'.','')=%s AND cu.id<>%s LIMIT 1""",
                        (t, exclude_id or 0))
            out["tax"] = cur.fetchone()
        nn = norm_name(name)
        if len(nn) >= 2:
            cur.execute("""SELECT cu.id, cu.code, cu.name, cu.tax_code, u.full_name AS sales_name FROM customers cu
                LEFT JOIN users u ON cu.sales_user_id=u.id WHERE cu.id<>%s""", (exclude_id or 0,))
            for r in cur.fetchall():
                sc = similar(nn, norm_name(r["name"]))
                if sc >= threshold and (not out["tax"] or r["id"] != out["tax"]["id"]):
                    r["score"] = round(sc, 2)
                    out["names"].append(r)
            out["names"].sort(key=lambda r: -r["score"])
            out["names"] = out["names"][:5]
        return out

    def tax_block_message(dup):
        r = dup.get("tax")
        if not r: return None
        return (f"Mã số thuế {r.get('tax_code')} đã có trên hệ thống: {r['code']} — {r['name']}"
                f" (Sales phụ trách: {r.get('sales_name') or 'chưa phân công'}). Liên hệ Sales / Quản lý KD thay vì tạo trùng.")

    ctx["customer_find_duplicates"] = find_duplicates
    ctx["customer_tax_block_message"] = tax_block_message

    def _slim(r):
        return {k: r.get(k) for k in ("id", "code", "name", "tax_code", "sales_name", "score") if k in r}

    @app.route("/crm/api/customers/check-duplicate")
    def api_customer_check_duplicate():
        if not (H("logged_in")() and H("has_module")("crm")): return jsonify({"ok": False}), 401
        c = H("get_db")(); cur = c.cursor(dictionary=True)
        try:
            dup = find_duplicates(cur, request.args.get("name", ""), request.args.get("tax_code", ""),
                                  request.args.get("exclude_id", type=int))
        finally:
            cur.close(); c.close()
        return jsonify({"ok": True, "tax": _slim(dup["tax"]) if dup["tax"] else None,
                        "names": [_slim(r) for r in dup["names"]], "tax_message": tax_block_message(dup)})

    def _can_delete_role(owner_id=None):
        """Quan ly KD / BGD / Admin; hoac Sales dang phu trach KH (nguoi tao / so huu KH)."""
        if H("is_readonly")(): return False
        if H("get_role")() in ("admin", "director", "sales_manager") or H("is_super")(): return True
        from flask import session
        return owner_id is not None and owner_id == session.get("user_id")

    @app.route("/crm/api/customers/<int:cid>/delete-check")
    def api_customer_delete_check(cid):
        if not (H("logged_in")() and H("has_module")("crm")): return jsonify({"ok": False}), 401
        c = H("get_db")(); cur = c.cursor(dictionary=True)
        try:
            cur.execute("SELECT id, code, name, sales_user_id FROM customers WHERE id=%s", (cid,))
            cu = cur.fetchone()
            if not cu: return jsonify({"ok": False, "error": "Không tìm thấy khách hàng"}), 404
            owner = cu.pop("sales_user_id", None)
            refs = customer_references(cur, cid)
            cur.execute("SELECT COUNT(*) AS n FROM contacts WHERE customer_id=%s", (cid,)); nct = cur.fetchone()["n"]
            cur.execute("SELECT COUNT(*) AS n FROM customer_sites WHERE customer_id=%s", (cid,)); nst = cur.fetchone()["n"]
        finally:
            cur.close(); c.close()
        return jsonify({"ok": True, "customer": cu, "allowed": _can_delete_role(owner), "can_delete": not refs,
                        "refs": refs, "refs_text": refs_text(refs), "contacts": nct, "sites": nst})

    @app.route("/crm/api/customers/<int:cid>", methods=["DELETE"])
    def api_customer_delete(cid):
        if not (H("logged_in")() and H("has_module")("crm")): return jsonify({"ok": False}), 401
        if H("is_readonly")(): return jsonify({"ok": False, "error": "Tài khoản chỉ xem"}), 403
        c = H("get_db")(); cur = c.cursor(dictionary=True)
        try:
            c.start_transaction()
            cur.execute("SELECT id, code, name, tax_code, sales_user_id FROM customers WHERE id=%s FOR UPDATE", (cid,))
            cu = cur.fetchone()
            if not cu:
                c.rollback(); return jsonify({"ok": False, "error": "Không tìm thấy khách hàng"}), 404
            if not _can_delete_role(cu.pop("sales_user_id", None)):
                c.rollback()
                return jsonify({"ok": False, "error": "Chỉ Sales phụ trách khách hàng, Quản lý KD hoặc BGĐ được xóa"}), 403
            refs = customer_references(cur, cid)
            if refs:
                c.rollback()
                return jsonify({"ok": False, "refs": refs, "error": f"Không thể xóa {cu['code']} — khách hàng đã có "
                                f"{refs_text(refs)}. Hãy chuyển trạng thái Ngừng giao dịch thay vì xóa."}), 409
            cur.execute("DELETE FROM contacts WHERE customer_id=%s", (cid,)); nct = cur.rowcount
            cur.execute("DELETE FROM customer_sites WHERE customer_id=%s", (cid,)); nst = cur.rowcount
            cur.execute("DELETE FROM customers WHERE id=%s", (cid,))
            c.commit()
        except Exception as e:
            try: c.rollback()
            except Exception: pass
            return jsonify({"ok": False, "error": str(e)}), 500
        finally:
            cur.close(); c.close()
        try:
            H("log_action")(f"Delete customer {cu['code']} {cu['name']} (contacts {nct}, sites {nst})",
                            "customers", cid, old=cu)
        except Exception:
            pass
        return jsonify({"ok": True, "deleted": cu, "contacts": nct, "sites": nst})

    @app.route("/crm/api/customers/duplicates")
    def api_customer_duplicates_report():
        """Bao cao KH nghi trung (quan ly): nhom theo MST trung hoac ten chuan hoa gan giong."""
        if not (H("logged_in")() and H("has_module")("crm")): return jsonify({"ok": False}), 401
        if H("get_role")() not in ("admin", "director", "sales_manager") and not H("is_super")():
            return jsonify({"ok": False, "error": "Chỉ Quản lý KD / BGĐ"}), 403
        c = H("get_db")(); cur = c.cursor(dictionary=True)
        try:
            cur.execute("""SELECT cu.id, cu.code, cu.name, cu.tax_code, cu.status, u.full_name AS sales_name,
                    (SELECT COUNT(*) FROM quotations q WHERE q.customer_id=cu.id) AS quotes,
                    (SELECT COUNT(*) FROM contracts ct WHERE ct.customer_id=cu.id) AS contracts
                FROM customers cu LEFT JOIN users u ON cu.sales_user_id=u.id ORDER BY cu.id""")
            rows = cur.fetchall()
        finally:
            cur.close(); c.close()
        for r in rows:
            r["_t"] = norm_tax(r.get("tax_code")); r["_n"] = norm_name(r.get("name"))
        parent = list(range(len(rows)))

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]; i = parent[i]
            return i
        for i in range(len(rows)):
            for j in range(i + 1, len(rows)):
                a, b = rows[i], rows[j]
                if (a["_t"] and a["_t"] == b["_t"]) or similar(a["_n"], b["_n"]) >= 0.9:
                    ri, rj = find(i), find(j)
                    if ri != rj: parent[rj] = ri
        groups = {}
        for i in range(len(rows)):
            groups.setdefault(find(i), []).append(i)
        out = []
        c = H("get_db")(); cur = c.cursor(dictionary=True)
        try:
            for root, idx in groups.items():
                if len(idx) < 2: continue
                for i in idx:
                    refs = customer_references(cur, rows[i]["id"])
                    rows[i]["can_delete"] = not refs; rows[i]["refs_text"] = refs_text(refs)
        finally:
            cur.close(); c.close()
        for root, idx in groups.items():
            if len(idx) < 2: continue
            taxes = [rows[i]["_t"] for i in idx if rows[i]["_t"]]
            out.append({"reason": "Trùng MST" if len(taxes) != len(set(taxes)) else "Tên gần giống",
                        "customers": [{k: rows[i][k] for k in ("id", "code", "name", "tax_code", "status", "sales_name", "quotes", "contracts", "can_delete", "refs_text")} for i in idx]})
        return jsonify({"ok": True, "groups": out, "can_delete_role": _can_delete_role()})
