# -*- coding: utf-8 -*-
"""Xoa chung tu NHAP boi nguoi tao (12/2026).

  * Bao gia (quotations) trang thai 'draft'           -> DELETE /crm/api/quotations/<id>
  * WO kinh doanh (crm_work_orders) 'draft'    -> DELETE /crm/api/work-orders/<id>
  * Hop dong 'draft': route cu trong app.py, chi them kiem tra quyen qua ctx["draft_can_delete"].

Ai duoc xoa: nguoi tao chung tu, Sales phu trach KH / WO, Quan ly KD, BGD, Admin.
Chan xoa neu chung tu da duoc chung tu khac tham chieu (vd bao gia da tao HD / WO): do tu dong qua
information_schema cac cot quotation_id / quote_item_id / crm_wo_id... nen bang moi cung duoc kiem tra.
"""
from flask import jsonify, session

MANAGER_ROLES = ("admin", "director", "sales_manager")
LABELS = {
    "contracts": "hợp đồng", "crm_work_orders": "WO KD", "work_orders": "WO kỹ thuật",
    "tickets": "ticket", "serial_items": "thiết bị", "quotations": "báo giá",
}
_COLS = {}


def _ref_cols(cur, names, own_tables):
    key = (tuple(names), tuple(own_tables))
    if key in _COLS: return _COLS[key]
    cur.execute("""SELECT c.TABLE_NAME AS t, c.COLUMN_NAME AS col FROM information_schema.COLUMNS c
        JOIN information_schema.TABLES tb ON tb.TABLE_SCHEMA=c.TABLE_SCHEMA AND tb.TABLE_NAME=c.TABLE_NAME
        WHERE c.TABLE_SCHEMA=DATABASE() AND tb.TABLE_TYPE='BASE TABLE' AND c.COLUMN_NAME IN (%s)"""
                % ",".join(["%s"] * len(names)), tuple(names))
    out = [(r["t"], r["col"]) for r in cur.fetchall() if r["t"] not in own_tables]
    _COLS[key] = out
    return out


def _refs(cur, names, own_tables, ids):
    if not ids: return []
    counts = {}
    ph = ",".join(["%s"] * len(ids))
    for t, col in _ref_cols(cur, names, own_tables):
        cur.execute(f"SELECT COUNT(*) AS n FROM `{t}` WHERE `{col}` IN ({ph})", tuple(ids))
        n = int(cur.fetchone()["n"] or 0)
        if n: counts[t] = counts.get(t, 0) + n
    return [{"table": t, "label": LABELS.get(t, t), "count": n} for t, n in counts.items()]


def _txt(refs):
    return ", ".join(f"{r['count']} {r['label']}" for r in refs)


def init(app, ctx):
    H = lambda n: ctx[n]

    def can_delete(*owner_ids):
        """Nguoi tao / Sales phu trach (owner_ids) hoac Quan ly KD / BGD / Admin."""
        if H("is_readonly")(): return False
        if H("get_role")() in MANAGER_ROLES or H("is_super")(): return True
        uid = session.get("user_id")
        return uid is not None and uid in [o for o in owner_ids if o]
    ctx["draft_can_delete"] = can_delete

    def _guard():
        if not (H("logged_in")() and H("has_module")("crm")): return jsonify({"ok": False}), 401
        if H("is_readonly")(): return jsonify({"ok": False, "error": "Tài khoản chỉ xem"}), 403
        return None

    def _fail(c, msg, code):
        try: c.rollback()
        except Exception: pass
        return jsonify({"ok": False, "error": msg}), code

    @app.route("/crm/api/quotations/<int:qid>", methods=["DELETE"])
    def api_quotation_delete_draft(qid):
        g = _guard()
        if g: return g
        c = H("get_db")(); cur = c.cursor(dictionary=True)
        try:
            c.start_transaction()
            cur.execute("""SELECT q.id, q.code, q.status, q.created_by, cu.sales_user_id
                FROM quotations q LEFT JOIN customers cu ON q.customer_id=cu.id WHERE q.id=%s FOR UPDATE""", (qid,))
            q = cur.fetchone()
            if not q: return _fail(c, "Không tìm thấy báo giá", 404)
            if (q["status"] or "draft") != "draft":
                return _fail(c, f"Chỉ xóa được báo giá Nháp — {q['code']} đang ở trạng thái khác. Dùng Từ chối / Hủy thay vì xóa.", 409)
            if not can_delete(q["created_by"], q["sales_user_id"]):
                return _fail(c, "Chỉ người tạo báo giá, Sales phụ trách KH hoặc Quản lý KD được xóa", 403)
            cur.execute("SELECT id FROM quotation_items WHERE quotation_id=%s", (qid,))
            item_ids = [r["id"] for r in cur.fetchall()]
            refs = _refs(cur, ["quotation_id"], ("quotations", "quotation_items"), [qid]) + \
                _refs(cur, ["quote_item_id"], ("quotation_items", "quotation_item_components"), item_ids)
            if refs:
                return _fail(c, f"Không thể xóa {q['code']} — báo giá đã được dùng ở {_txt(refs)}.", 409)
            if item_ids:
                ph = ",".join(["%s"] * len(item_ids))
                try:
                    cur.execute(f"DELETE FROM quotation_item_components WHERE item_id IN ({ph})", tuple(item_ids))
                except Exception:
                    pass  # bang thanh phan combo chua co tren CSDL cu
                cur.execute("DELETE FROM quotation_items WHERE quotation_id=%s", (qid,))
            cur.execute("DELETE FROM quotations WHERE id=%s", (qid,))
            c.commit()
        except Exception as e:
            return _fail(c, str(e), 500)
        finally:
            cur.close(); c.close()
        try: H("log_action")(f"Delete draft quotation {q['code']}", "quotations", qid)
        except Exception: pass
        return jsonify({"ok": True, "code": q["code"]})

    @app.route("/crm/api/work-orders/<int:wid>", methods=["DELETE"])
    def api_crm_wo_delete_draft(wid):
        g = _guard()
        if g: return g
        c = H("get_db")(); cur = c.cursor(dictionary=True)
        try:
            c.start_transaction()
            cur.execute("SELECT * FROM crm_work_orders WHERE id=%s FOR UPDATE", (wid,))
            w = cur.fetchone()
            if not w: return _fail(c, "Không tìm thấy WO", 404)
            code = w.get("code") or w.get("wo_code") or f"#{wid}"
            if w.get("status") != "draft":
                return _fail(c, f"Chỉ xóa được WO Nháp — {code} đã trình duyệt / thực hiện. Dùng Hủy thay vì xóa.", 409)
            if not can_delete(w.get("created_by"), w.get("sales_user_id")):
                return _fail(c, "Chỉ người tạo WO, Sales phụ trách hoặc Quản lý KD được xóa", 403)
            refs = _refs(cur, ["crm_wo_id"], ("crm_work_orders",), [wid])
            if refs:
                return _fail(c, f"Không thể xóa {code} — WO đã có {_txt(refs)}.", 409)
            cur.execute("DELETE FROM crm_work_orders WHERE id=%s", (wid,))
            c.commit()
        except Exception as e:
            return _fail(c, str(e), 500)
        finally:
            cur.close(); c.close()
        try: H("log_action")(f"Delete draft CRM WO {code}", "crm_work_orders", wid)
        except Exception: pass
        return jsonify({"ok": True, "code": code})
