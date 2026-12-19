# -*- coding: utf-8 -*-
"""Dashboard Kinh doanh — số liệu theo tháng / quý / năm và Chỉ tiêu KPI (12/2026).

* Bảng sales_targets: chỉ tiêu theo (năm, tháng, nhân viên, chỉ số). user_id = 0 là chỉ tiêu
  toàn công ty; không đặt thì chỉ tiêu công ty = tổng chỉ tiêu các nhân viên.
  Chỉ số: revenue (doanh thu), signed (giá trị HĐ ký mới), new_customers (khách hàng mới).
* GET /crm/api/sales-kpi?year=&sales= → số liệu từng tháng của năm và năm trước, tách theo
  nhân viên kinh doanh; giao diện (ui/sales_dash.js) tự cộng theo tháng / quý / năm.
  - Doanh thu: tổng báo giá của WO kinh doanh đã duyệt / đang làm / xong, theo tháng duyệt
    (giống báo cáo doanh thu, nhân viên = Sales của WO).
  - HĐ ký mới: giá trị hợp đồng gốc (đã gồm phụ lục) đã ký, theo ngày ký, nhân viên = Sales phụ trách KH.
  - KH mới: khách hàng tạo trong tháng, theo Sales phụ trách.
  - Báo giá đang chào: báo giá chờ duyệt / đã duyệt / đã gửi KH (chưa chốt), theo tháng tạo.
  - Báo giá gửi / KH chấp nhận: theo tháng tạo báo giá, Sales phụ trách KH → tỷ lệ chốt.
* Sales chỉ xem số của mình; Quản lý KD / Ban Giám đốc / Quản trị xem tất cả, đặt chỉ tiêu.

Giá trị doanh thu của 1 WO kinh doanh (wo_revenue_rows, dùng chung cho dashboard và báo cáo
doanh thu) — CHƯA VAT, ghi nhận theo ngày tạo / bắt đầu WO:
  1. WO chọn "Dịch vụ triển khai" (quote_item_id) → thành tiền dòng báo giá đó;
  2. WO cũ gắn thẳng báo giá (quotation_id) → tổng báo giá trước thuế;
  3. còn lại WO gắn hợp đồng → phần giá trị hợp đồng (đã gồm phụ lục đã ký) chưa thuộc WO nào ở
     cách 1–2, chia đều cho các WO như vậy của cùng hợp đồng → tổng các WO không vượt giá trị HĐ;
  4. WO khảo sát / không hợp đồng → 0.
Trước đây chỉ có cách 2 → WO mới (gắn hợp đồng) có doanh thu 0.
"""
from flask import jsonify, request, session

METRICS = ("revenue", "signed", "new_customers")
MANAGE_ROLES = ("admin", "director", "sales_manager")
SALES_ROLES = ("sales", "sales_manager", "director", "team_leader", "admin")


def ensure(cur):
    cur.execute("""CREATE TABLE IF NOT EXISTS sales_targets (
        id INT AUTO_INCREMENT PRIMARY KEY,
        year SMALLINT NOT NULL,
        month TINYINT NOT NULL,
        user_id INT NOT NULL DEFAULT 0,
        metric VARCHAR(20) NOT NULL,
        value DECIMAL(18,2) NOT NULL DEFAULT 0,
        updated_by INT DEFAULT NULL,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        UNIQUE KEY uq_target (year, month, user_id, metric)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci""")


WO_REV_STATUSES = ("approved", "in_progress", "completed")


def _has_col(cur, table, col, cache={}):
    k = (table, col)
    if not cache.get(k):
        cur.execute(f"SHOW COLUMNS FROM {table} LIKE %s", (col,))
        cache[k] = bool(cur.fetchall())
    return cache[k]


_VAL = {}   # ham dung chung, nap trong init(): term_months, item_value (contract_ext), billing_of (service_endpoints)


def _term(start, end):
    f = _VAL.get("term")
    return (f(start, end) if f else None) or 12


def _qi_value(it, term):
    """Gia tri 1 dong bao gia trong thoi han hop dong: thu 1 lan / cuoc thang x so thang / goi chu ky x so chu ky."""
    bo = _VAL.get("billing_of")
    if bo:
        sec, months = bo(it)
    else:
        bt = it.get("billing_type") or "monthly"
        sec, months = {"one_time": "install", "prepaid": "prepaid"}.get(bt, "monthly"), it.get("prepaid_months")
    iv = _VAL.get("item")
    a = float(it.get("line_total") or 0)
    return iv(sec, a, months, term) if iv else a


def wo_revenue_rows(cur, where="", params=()):
    """WO kinh doanh đã bắt đầu (Chờ bắt đầu / Đang làm / Xong) + giá trị doanh thu `value` (chưa VAT).
    Cùng cách tính với giá trị hợp đồng: dòng thu 1 lần tính 1 lần, cước tháng x số tháng hiệu lực HĐ,
    gói chu kỳ (năm = 12 tháng) x số chu kỳ; HĐ chưa có ngày → tạm 12 tháng.
    where: điều kiện thêm, ví dụ " AND YEAR(COALESCE(w.approved_at,w.created_at))=%s"."""
    has_qi = _has_col(cur, "crm_work_orders", "quote_item_id")
    qi_sel = "w.quote_item_id AS qi_id" if has_qi else "NULL AS qi_id"
    st = ",".join(["%s"] * len(WO_REV_STATUSES))
    sql = f"""SELECT w.id, w.wo_code, w.status, w.approved_at, w.created_at, w.completed_at,
        w.service_type, w.service_detail, w.customer_id, w.contract_id, w.quotation_id, w.sales_user_id,
        u.full_name AS sales_name, cu.name AS customer_name, cu.code AS customer_code,
        ct.contract_no, ct.start_date AS ct_start, ct.end_date AS ct_end, q.code AS quote_code,
        COALESCE(NULLIF(q.total_amount,0), q.grand_total) AS q_val, {qi_sel}
        FROM crm_work_orders w JOIN customers cu ON w.customer_id=cu.id
        LEFT JOIN users u ON w.sales_user_id=u.id
        LEFT JOIN contracts ct ON w.contract_id=ct.id
        LEFT JOIN quotations q ON w.quotation_id=q.id
        WHERE w.status IN ({st})"""
    cur.execute(sql + where + " ORDER BY COALESCE(w.approved_at,w.created_at) DESC", list(WO_REV_STATUSES) + list(params))
    rows = cur.fetchall()

    cache_qi, cache_q = {}, {}

    def own(r):
        """(giá trị, nguồn) của WO tự xác định được, hoặc (None, None) → lấy phần còn lại của hợp đồng."""
        term = _term(r.get("ct_start"), r.get("ct_end"))
        if r.get("qi_id"):
            k = int(r["qi_id"])
            if k not in cache_qi:
                cur.execute("SELECT * FROM quotation_items WHERE id=%s", (k,))
                cache_qi[k] = cur.fetchone()
            if cache_qi[k]: return _qi_value(cache_qi[k], term), "item"
        if r.get("quotation_id"):
            k = int(r["quotation_id"])
            if k not in cache_q:
                cur.execute("SELECT * FROM quotation_items WHERE quotation_id=%s", (k,))
                cache_q[k] = cur.fetchall()
            if cache_q[k]: return sum(_qi_value(it, term) for it in cache_q[k]), "quote"
            if r.get("q_val") is not None: return float(r["q_val"] or 0), "quote"   # bao gia cu khong co dong chi tiet
        return None, None

    need = set()
    for r in rows:
        v, src = own(r)
        r["value"], r["value_src"] = (v, src) if v is not None else (0.0, "none")
        if v is None and r.get("contract_id"):
            need.add(int(r["contract_id"]))
    if need:
        ids = sorted(need); ph = ",".join(["%s"] * len(ids))
        cur.execute(f"SELECT id, total_value FROM contracts WHERE id IN ({ph})", ids)
        tv = {int(x["id"]): float(x["total_value"] or 0) for x in cur.fetchall()}
        cur.execute(sql + f" AND w.contract_id IN ({ph})", list(WO_REV_STATUSES) + ids)
        used = {i: 0.0 for i in ids}; free = {i: 0 for i in ids}
        for x in cur.fetchall():
            v, _ = own(x)
            if v is None: free[int(x["contract_id"])] += 1
            else: used[int(x["contract_id"])] += v
        for r in rows:
            if r["value_src"] == "none" and r.get("contract_id"):
                k = int(r["contract_id"])
                r["value"] = max(tv.get(k, 0.0) - used[k], 0.0) / max(free[k], 1)
                r["value_src"] = "contract"
    for r in rows:
        r["value"] = round(r["value"])
        r["grand_total"] = r["value"]   # ten cot cu cho cac bao cao / analytics.crm_summary
    return rows


def init(app, ctx):
    H = ctx.__getitem__
    _ready = {"ok": False}
    ctx["crm_wo_revenue_rows"] = wo_revenue_rows
    _VAL.update(term=ctx.get("contract_term_months"), item=ctx.get("contract_item_value"), billing_of=ctx.get("billing_of"))

    def db():
        c = H("get_db")(); return c, c.cursor(dictionary=True)

    def sales_kpi_ensure():
        if _ready["ok"]:
            return True
        c, cur = db()
        try:
            ensure(cur); c.commit(); _ready["ok"] = True; return True
        except Exception as e:
            app.logger.warning("sales_kpi: %s", e); return False
        finally:
            cur.close(); c.close()

    ctx["sales_kpi_ensure"] = sales_kpi_ensure

    def guard():
        if not H("logged_in")():
            return jsonify({"ok": False, "error": "Chưa đăng nhập"}), 401
        if not H("has_module")("crm"):
            return jsonify({"ok": False, "error": "Không có quyền"}), 403
        return None

    def year_arg():
        import datetime
        try:
            y = int(request.args.get("year") or 0)
        except (TypeError, ValueError):
            y = 0
        return y if 2000 <= y <= 2100 else datetime.date.today().year

    def series(cur, sql, params, years):
        """→ {year: {uid: [12 so]}} tu cau SELECT y, m, uid, v."""
        out = {y: {} for y in years}
        cur.execute(sql, params)
        for r in cur.fetchall():
            y, m = int(r["y"] or 0), int(r["m"] or 0)
            if y not in out or not 1 <= m <= 12:
                continue
            uid = int(r["uid"] or 0)
            out[y].setdefault(uid, [0.0] * 12)[m - 1] += float(r["v"] or 0)
        return {str(y): {str(u): [round(x) for x in arr] for u, arr in d.items()} for y, d in out.items()}

    @app.route("/crm/api/sales-kpi")
    def api_sales_kpi():
        g = guard()
        if g: return g
        role = H("get_role")()
        y = year_arg()
        years = (y - 1, y)
        me = session.get("user_id")
        only = me if role == "sales" else (request.args.get("sales") or None)
        try:
            only = int(only) if only else None
        except ValueError:
            only = None
        c, cur = db()
        try:
            sales_kpi_ensure()
            yp = [y - 1, y]
            wo_f, cu_f = ("", "")
            wo_p, cu_p = [], []
            if only:
                wo_f = " AND w.sales_user_id=%s"; wo_p = [only]
                cu_f = " AND cu.sales_user_id=%s"; cu_p = [only]
            rev_rows = wo_revenue_rows(cur, " AND YEAR(COALESCE(w.approved_at,w.created_at)) IN (%s,%s)" + wo_f, yp + wo_p)
            rev_s = {str(x): {} for x in years}; rev_n = {str(x): {} for x in years}
            for r in rev_rows:
                d0 = r["approved_at"] or r["created_at"]
                if not d0 or d0.year not in years: continue
                u = str(int(r["sales_user_id"] or 0))
                rev_s[str(d0.year)].setdefault(u, [0] * 12)[d0.month - 1] += r["value"]
                rev_n[str(d0.year)].setdefault(u, [0] * 12)[d0.month - 1] += 1
            data = {
                "revenue": rev_s, "revenue_n": rev_n,
                # Bao gia dang chao (cho duyet / da duyet / da gui KH, chua chot) theo thang tao
                "pipeline": series(cur, f"""SELECT YEAR(q.created_at) y, MONTH(q.created_at) m, cu.sales_user_id uid,
                    SUM(COALESCE(q.grand_total,0)) v FROM quotations q JOIN customers cu ON q.customer_id=cu.id
                    WHERE q.status IN ('pending_approval','approved','sent') AND YEAR(q.created_at) IN (%s,%s){cu_f}
                    GROUP BY y, m, uid""", yp + cu_p, years),
                "signed": series(cur, f"""SELECT YEAR(ct.signed_date) y, MONTH(ct.signed_date) m, cu.sales_user_id uid,
                    SUM(COALESCE(ct.total_value,0)) v FROM contracts ct JOIN customers cu ON ct.customer_id=cu.id
                    WHERE ct.parent_contract_id IS NULL AND ct.signed_date IS NOT NULL
                    AND ct.status NOT IN ('draft','cancelled') AND YEAR(ct.signed_date) IN (%s,%s){cu_f}
                    GROUP BY y, m, uid""", yp + cu_p, years),
                "signed_n": series(cur, f"""SELECT YEAR(ct.signed_date) y, MONTH(ct.signed_date) m, cu.sales_user_id uid,
                    COUNT(*) v FROM contracts ct JOIN customers cu ON ct.customer_id=cu.id
                    WHERE ct.parent_contract_id IS NULL AND ct.signed_date IS NOT NULL
                    AND ct.status NOT IN ('draft','cancelled') AND YEAR(ct.signed_date) IN (%s,%s){cu_f}
                    GROUP BY y, m, uid""", yp + cu_p, years),
                "new_customers": series(cur, f"""SELECT YEAR(cu.created_at) y, MONTH(cu.created_at) m, cu.sales_user_id uid,
                    COUNT(*) v FROM customers cu WHERE YEAR(cu.created_at) IN (%s,%s){cu_f}
                    GROUP BY y, m, uid""", yp + cu_p, years),
                "quotes_sent": series(cur, f"""SELECT YEAR(q.created_at) y, MONTH(q.created_at) m, cu.sales_user_id uid,
                    COUNT(*) v FROM quotations q JOIN customers cu ON q.customer_id=cu.id
                    WHERE q.status IN ('sent','accepted','rejected','expired') AND YEAR(q.created_at) IN (%s,%s){cu_f}
                    GROUP BY y, m, uid""", yp + cu_p, years),
                "quotes_won": series(cur, f"""SELECT YEAR(q.created_at) y, MONTH(q.created_at) m, cu.sales_user_id uid,
                    COUNT(*) v FROM quotations q JOIN customers cu ON q.customer_id=cu.id
                    WHERE q.status='accepted' AND YEAR(q.created_at) IN (%s,%s){cu_f}
                    GROUP BY y, m, uid""", yp + cu_p, years),
            }
            targets = {m: {} for m in METRICS}
            tp = [y] + ([only] if only else [])
            cur.execute("SELECT month, user_id, metric, value FROM sales_targets WHERE year=%s"
                        + (" AND user_id=%s" if only else ""), tp)
            for r in cur.fetchall():
                if r["metric"] in targets and 1 <= int(r["month"]) <= 12:
                    targets[r["metric"]].setdefault(str(int(r["user_id"])), [0.0] * 12)[int(r["month"]) - 1] = float(r["value"] or 0)
            for m in targets:
                for u in targets[m]:
                    targets[m][u] = [round(x) for x in targets[m][u]]
            users = []
            if role != "sales":
                cur.execute("SELECT id, full_name, role FROM users WHERE active=1 AND role IN ('sales','sales_manager') ORDER BY full_name")
                users = cur.fetchall()
            ids = set()
            for k in data:
                for yy in data[k].values():
                    ids.update(int(u) for u in yy)
            for m in targets:
                ids.update(int(u) for u in targets[m])
            known = {u["id"] for u in users}
            extra = [i for i in ids if i and i not in known]
            if role == "sales":
                extra = [me]
            if extra:
                cur.execute("SELECT id, full_name, role FROM users WHERE id IN (" + ",".join(["%s"] * len(extra)) + ")", extra)
                users += cur.fetchall()
            users = [{"id": u["id"], "name": u["full_name"], "role": u["role"]} for u in users]
        finally:
            cur.close(); c.close()
        return jsonify({"ok": True, "data": {
            "year": y, "series": data, "targets": targets, "users": users,
            "scope_mine": role == "sales", "only": only,
            "can_set_targets": role in MANAGE_ROLES,
        }})

    @app.route("/crm/api/sales-targets", methods=["POST"])
    def api_sales_targets_save():
        g = guard()
        if g: return g
        if H("get_role")() not in MANAGE_ROLES:
            return jsonify({"ok": False, "error": "Chỉ Quản lý KD / Ban Giám đốc / Quản trị đặt chỉ tiêu"}), 403
        d = request.get_json(silent=True) or {}
        try:
            y = int(d.get("year")); uid = int(d.get("user_id") or 0)
        except (TypeError, ValueError):
            return jsonify({"ok": False, "error": "Thiếu năm / nhân viên"})
        if not 2000 <= y <= 2100:
            return jsonify({"ok": False, "error": "Năm không hợp lệ"})
        items = d.get("targets") or {}
        if not isinstance(items, dict) or not any(m in items for m in METRICS):
            return jsonify({"ok": False, "error": "Không có chỉ tiêu nào để lưu"})
        c, cur = db()
        try:
            sales_kpi_ensure()
            if uid:
                cur.execute("SELECT id FROM users WHERE id=%s", (uid,))
                if not cur.fetchone():
                    return jsonify({"ok": False, "error": "Không tìm thấy nhân viên"})
            for m in METRICS:
                vals = items.get(m)
                if vals is None:
                    continue
                if not isinstance(vals, list) or len(vals) != 12:
                    return jsonify({"ok": False, "error": "Chỉ tiêu phải đủ 12 tháng"})
                for i, v in enumerate(vals):
                    try:
                        v = max(0.0, float(v or 0))
                    except (TypeError, ValueError):
                        return jsonify({"ok": False, "error": f"Giá trị tháng {i + 1} không hợp lệ"})
                    cur.execute("""INSERT INTO sales_targets (year, month, user_id, metric, value, updated_by)
                        VALUES (%s,%s,%s,%s,%s,%s) ON DUPLICATE KEY UPDATE value=VALUES(value), updated_by=VALUES(updated_by)""",
                                (y, i + 1, uid, m, round(v), session.get("user_id")))
            c.commit()
        finally:
            cur.close(); c.close()
        try:
            H("log_action")(f"Đặt chỉ tiêu KPI năm {y} cho {'toàn công ty' if not uid else 'nhân viên #' + str(uid)}", "sales_targets", uid)
        except Exception:
            pass
        return jsonify({"ok": True})
