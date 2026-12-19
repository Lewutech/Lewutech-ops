# -*- coding: utf-8 -*-
"""Phiếu nhập / xuất kho NHÁP (12/2026).

Trước đây "Lưu nháp" vẫn ghi tồn kho ngay (tạo serial, cộng / trừ số lượng, cắt cuộn cáp...) và chỉ gắn nhãn
'draft' — phiếu nháp không mở lại được, không sửa được. Nay:

  * Lưu nháp: chỉ lưu nội dung form (JSON trong stock_movements.draft_data), status='draft', KHÔNG đụng tồn kho.
  * Mở lại (GET /wms/api/movements/<id>/draft) → form Nhập / Xuất kho điền sẵn → sửa → Lưu nháp tiếp hoặc
    Xác nhận / Gửi: lúc đó mới chạy đúng quy trình nhập / xuất (kiểm tra serial, tồn kho...) trên CHÍNH phiếu đó
    (giữ số phiếu, người tạo, ngày tạo).
  * Xóa nháp (DELETE /wms/api/movements/<id>/draft).
  * Phiếu "nháp" kiểu cũ (đã ghi tồn kho, draft_data rỗng): không sửa được; Xác nhận (POST .../draft/confirm-legacy)
    chỉ đổi trạng thái sang Đã xác nhận cho khớp tồn kho thực tế.
Ai được sửa / gửi / xóa nháp: người tạo, Admin / BGD / Thủ kho tổng.

Dùng trong app.py (api_inbound / api_outbound):  r = movement_draft("inbound", d) → trả response (đã lưu nháp / lỗi)
hoặc None (đi tiếp quy trình xác nhận; d["_draft_mov_id"], d["_draft_doc_no"] = phiếu nháp cần ghi đè).
"""
import json
import time

from flask import jsonify, request, session

MANAGERS = ("admin", "director", "warehouse_central")
PREFIX = {"inbound": "IN", "outbound": "OUT"}


def init(app, ctx):
    H = lambda n: ctx[n]
    st = {"ok": False, "retry": 0}

    def ensure():
        if st["ok"]: return True
        if time.time() < st["retry"]: return False
        c = H("get_db")(); cur = c.cursor()
        try:
            cur.execute("""SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE()
                AND TABLE_NAME='stock_movements' AND COLUMN_NAME='draft_data'""")
            if not cur.fetchone()[0]:
                cur.execute("SET SESSION lock_wait_timeout=5")
                cur.execute("ALTER TABLE stock_movements ADD COLUMN draft_data LONGTEXT NULL COMMENT 'Nội dung form phiếu nháp (JSON)'")
            c.commit()
            st["ok"] = True
        except Exception as e:
            app.logger.warning("movement_drafts: khong them duoc cot draft_data: %s", e)
            st["retry"] = time.time() + 300
        finally:
            cur.close(); c.close()
        return st["ok"]
    ctx["movement_drafts_ensure"] = ensure

    def err(msg, code=400):
        return jsonify({"ok": False, "error": msg}), code

    def can_edit(row):
        return H("get_role")() in MANAGERS or H("is_super")() or row["created_by"] == session.get("user_id")

    def load(cur, mid, lock=False):
        cur.execute("SELECT * FROM stock_movements WHERE id=%s" + (" FOR UPDATE" if lock else ""), (mid,))
        return cur.fetchone()

    def handle(kind, d):
        """Gọi đầu api_inbound / api_outbound (sau kiểm tra quyền). Xem docstring module."""
        draft_id = d.get("draft_id")
        status = d.get("status") or "confirmed"
        if not draft_id and status != "draft":
            return None
        if not ensure():
            return err("Chưa cập nhật được CSDL cho phiếu nháp — thử lại sau ít phút hoặc báo Quản trị")
        c = H("get_db")(); cur = c.cursor(dictionary=True)
        try:
            row = None
            if draft_id:
                row = load(cur, int(draft_id), lock=True)
                if not row or row["type"] != kind:
                    return err("Không tìm thấy phiếu nháp", 404)
                if row["status"] != "draft":
                    return err(f"Phiếu {row['doc_no']} không còn ở trạng thái Nháp (đã gửi / xác nhận)", 409)
                if row.get("draft_data") is None:
                    return err(f"Phiếu {row['doc_no']} là phiếu nháp kiểu cũ (tồn kho đã được ghi khi lưu) — không sửa được, chỉ Xác nhận", 409)
                if not can_edit(row):
                    return err("Chỉ người tạo phiếu, Thủ kho tổng hoặc Quản trị được sửa / gửi phiếu nháp", 403)
            if status != "draft":
                # Gửi đi: app.py chạy quy trình nhập / xuất trên chính phiếu này
                d["_draft_mov_id"], d["_draft_doc_no"] = row["id"], row["doc_no"]
                return None
            # Lưu nháp: chỉ lưu nội dung, không ghi tồn kho
            wh_from = d.get("from_warehouse_id") if kind == "outbound" else None
            wh_to = d.get("to_warehouse_id") if kind == "outbound" else d.get("warehouse_id")
            wh_to = int(wh_to) if wh_to not in (None, "", 0, "0") else None
            wh_from = int(wh_from) if wh_from not in (None, "", 0, "0") else None
            if kind == "inbound" and not wh_to: return err("Chọn kho nhập")
            if kind == "outbound" and not wh_from: return err("Chọn kho xuất")
            payload = {k: d.get(k) for k in ("warehouse_id", "supplier_id", "from_warehouse_id", "to_warehouse_id", "ref_doc", "notes", "lines")
                       if k in d}
            data = json.dumps(payload, ensure_ascii=False, default=str)
            if len(data) > 4 * 1024 * 1024: return err("Phiếu nháp quá lớn")
            sup = d.get("supplier_id") or None
            if row:
                cur.execute("""UPDATE stock_movements SET from_warehouse_id=%s, to_warehouse_id=%s, supplier_id=%s, ref_doc=%s,
                    notes=%s, draft_data=%s WHERE id=%s""",
                            (wh_from, wh_to, sup, (d.get("ref_doc") or "")[:50], d.get("notes") or "", data, row["id"]))
                mid, doc_no = row["id"], row["doc_no"]
            else:
                doc_no = H("gen_doc_no")(PREFIX[kind])
                cur.execute("""INSERT INTO stock_movements (doc_no, type, from_warehouse_id, to_warehouse_id, supplier_id, ref_doc, status,
                    notes, created_by, draft_data) VALUES (%s,%s,%s,%s,%s,%s,'draft',%s,%s,%s)""",
                            (doc_no, kind, wh_from, wh_to, sup, (d.get("ref_doc") or "")[:50], d.get("notes") or "",
                             session["user_id"], data))
                mid = cur.lastrowid
            c.commit()
        except Exception as e:
            c.rollback()
            return err(str(e), 500)
        finally:
            cur.close(); c.close()
        try: H("log_action")(f"Lưu nháp phiếu {doc_no}", "stock_movements", mid)
        except Exception: pass
        return jsonify({"ok": True, "doc_no": doc_no, "id": mid, "draft": True})
    ctx["movement_draft"] = handle

    @app.route("/wms/api/movements/<int:mid>/draft", methods=["GET", "DELETE"])
    def api_movement_draft(mid):
        if not H("logged_in")(): return jsonify({"ok": False}), 401
        ensure()
        c = H("get_db")(); cur = c.cursor(dictionary=True)
        try:
            row = load(cur, mid, lock=request.method == "DELETE")
            if not row or row["status"] != "draft": return err("Không tìm thấy phiếu nháp", 404)
            legacy = row.get("draft_data") is None
            if request.method == "GET":
                return jsonify({"ok": True, "id": row["id"], "doc_no": row["doc_no"], "kind": row["type"], "legacy": legacy,
                                "can_edit": can_edit(row) and not H("is_readonly")(),
                                "data": None if legacy else json.loads(row["draft_data"] or "{}")})
            if H("is_readonly")() or not can_edit(row): return err("Chỉ người tạo phiếu, Thủ kho tổng hoặc Quản trị được xóa", 403)
            if legacy: return err("Phiếu nháp kiểu cũ đã ghi tồn kho — không xóa được, chỉ Xác nhận", 409)
            cur.execute("SELECT COUNT(*) AS n FROM movement_lines WHERE movement_id=%s", (mid,))
            if cur.fetchone()["n"]: return err("Phiếu đã có dòng hàng ghi kho — không xóa được", 409)
            for t in ("movement_attachments",):
                try: cur.execute(f"DELETE FROM {t} WHERE movement_id=%s", (mid,))
                except Exception: pass
            cur.execute("DELETE FROM stock_movements WHERE id=%s AND status='draft'", (mid,))
            c.commit()
        finally:
            cur.close(); c.close()
        try: H("log_action")(f"Xóa phiếu nháp {row['doc_no']}", "stock_movements", mid)
        except Exception: pass
        return jsonify({"ok": True})

    @app.route("/wms/api/movements/<int:mid>/draft/confirm-legacy", methods=["POST"])
    def api_movement_draft_confirm_legacy(mid):
        """Phiếu 'nháp' tạo trước bản sửa (đã ghi tồn kho khi lưu): chỉ đổi trạng thái cho khớp thực tế."""
        if not H("logged_in")(): return jsonify({"ok": False}), 401
        if H("is_readonly")(): return err("Tài khoản chỉ xem", 403)
        ensure()
        c = H("get_db")(); cur = c.cursor(dictionary=True)
        try:
            row = load(cur, mid, lock=True)
            if not row or row["status"] != "draft" or row.get("draft_data") is not None: return err("Không phải phiếu nháp kiểu cũ", 404)
            if not can_edit(row): return err("Chỉ người tạo phiếu, Thủ kho tổng hoặc Quản trị được xác nhận", 403)
            cur.execute("UPDATE stock_movements SET status='confirmed', confirmed_by=%s, confirmed_at=NOW() WHERE id=%s",
                        (session["user_id"], mid))
            c.commit()
        finally:
            cur.close(); c.close()
        try: H("log_action")(f"Xác nhận phiếu nháp cũ {row['doc_no']}", "stock_movements", mid)
        except Exception: pass
        return jsonify({"ok": True, "doc_no": row["doc_no"]})
