# -*- coding: utf-8 -*-
"""Cước & công nợ khách hàng (12/2026) — tham khảo "Giải trình TT / Biến động tài khoản / XM tồn thu cước" của BCCS.

- Kỳ cước (`sub_charges`): mỗi tháng lập từ cước tháng của thuê bao (lwt/crm/subscribers.py),
  tính theo ngày khi đấu nối / thanh lý giữa tháng; trả trước tính 1 lần cho N tháng.
  Lập ra ở trạng thái nháp → kế toán xem, sửa, rồi Xác nhận. Chỉ dòng đã xác nhận vào công nợ.
- Khuyến mại (số âm) / điều chỉnh (âm hoặc dương): cũng là dòng `sub_charges` (kind promo / adjust).
- Thanh toán (`customer_payments`): kế toán nhập tay; gắn hợp đồng (trả cho HĐ đó) hoặc để trống (trả chung).
- Giải trình theo tháng (HĐ / thuê bao / khách hàng):
      Nợ đầu kỳ (1), Tiền khách trả (2), Cước PS + VAT (4), KM (5), Điều chỉnh (6),
      Tiền phải trả (4+5+6), Nợ cuối kỳ = (1) − (2) + (4+5+6).
  Tiền trả được phân bổ vào cước cũ nhất trước (FIFO) để biết thuê bao nào còn nợ, nợ từ kỳ nào.
- Tồn thu: nợ quá hạn theo HĐ; thuê bao quá hạn ≥ N ngày → gợi ý chặn, người duyệt bấm Chặn.
"""
import calendar
import datetime
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP

from flask import jsonify, redirect, request, session

VIEW_ROLES = ("admin", "director", "accountant", "sales_manager", "sales")
EDIT_ROLES = ("admin", "director", "accountant")
KIND = {"monthly": "Cước tháng", "prepaid": "Cước trả trước", "promo": "Khuyến mại", "adjust": "Điều chỉnh", "one_time": "Phí một lần"}
METHOD = {"transfer": "Chuyển khoản / UNC", "cash": "Tiền mặt", "offset": "Bù trừ", "other": "Khác"}
DEFAULTS = {"bill_due_days": "15", "bill_block_days": "30"}
DUST = 1000      # còn nợ < 1.000 đ (lệch làm tròn) không tính quá hạn / không gợi ý chặn


def vnd(x):
    return int(Decimal(str(x or 0)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def month_start(d):
    return d.replace(day=1)


def add_months(d, n):
    m = d.month - 1 + n
    return datetime.date(d.year + m // 12, m % 12 + 1, 1)


def month_end(d):
    return d.replace(day=calendar.monthrange(d.year, d.month)[1])


def parse_period(s):
    """'2026-11' | '2026-11-01' | '11/2026' → date(2026, 11, 1)"""
    s = (s or "").strip()
    if "/" in s:
        m, y = s.split("/")[-2:]
        return datetime.date(int(y), int(m), 1)
    return datetime.date.fromisoformat((s + "-01")[:10]).replace(day=1)


def charge_for(sub, period):
    """Cước của thuê bao cho kỳ `period` (ngày 1 của tháng) → (tiền trước VAT, số ngày, số ngày tháng, kind, ghi chú) | None."""
    fee = float(sub.get("monthly_fee") or 0)
    bt = sub.get("billing_type") or "monthly"
    if fee <= 0 or bt in ("one_time", "free"): return None
    if sub.get("status") == "pending": return None
    start, end = period, month_end(period)
    act = sub.get("activated_at")
    if not act or act > end: return None
    term = sub.get("terminated_at")
    if term and term < start: return None
    # Tạm ngưng từ trước kỳ → không tính cước
    if sub.get("status") == "suspended" and sub.get("status_changed_at") and sub["status_changed_at"].date() < start:
        return None
    dim = end.day
    if bt == "prepaid":
        n = int(sub.get("prepaid_months") or 0) or 1
        months = (period.year - act.year) * 12 + period.month - act.month
        if months % n: return None
        return fee * n, dim, dim, "prepaid", f"Trả trước {n} tháng từ {period.strftime('%m/%Y')}"
    d0 = max(start, act)
    d1 = min(end, term) if term else end
    days = (d1 - d0).days + 1
    if days <= 0: return None
    amt = fee if days == dim else fee * days / dim
    note = "" if days == dim else f"Tính {days}/{dim} ngày ({d0.strftime('%d/%m')}–{d1.strftime('%d/%m')})"
    return amt, days, dim, "monthly", note


def allocate(items, payments):
    """Phân bổ thanh toán FIFO.
    items: list dict(key, contract_id, period, due, amount>0) theo thứ tự cũ → mới.
    payments: list dict(id, contract_id|None, pay_date, amount).
    Trả về (alloc: list (payment, item, amount), remaining: {item key: còn nợ}, credit: {payment id: dư}).
    Thanh toán gắn HĐ chỉ trả cho cước của HĐ đó; thanh toán chung trả cho mọi cước của khách hàng."""
    rem = {it["key"]: it["amount"] for it in items}
    alloc, credit = [], {}
    pays = sorted(payments, key=lambda p: (p["contract_id"] is None, p["pay_date"], p["id"]))
    for p in pays:
        left = p["amount"]
        for it in items:
            if left <= 0: break
            if p["contract_id"] is not None and it["contract_id"] != p["contract_id"]: continue
            r = rem[it["key"]]
            if r <= 0: continue
            x = min(r, left)
            rem[it["key"]] -= x; left -= x
            alloc.append((p, it, x))
        if left > 0: credit[p["id"]] = left
    return alloc, rem, credit


def ensure(cur):
    cur.execute("""CREATE TABLE IF NOT EXISTS sub_charges (
        id INT AUTO_INCREMENT PRIMARY KEY,
        customer_id INT NOT NULL,
        contract_id INT DEFAULT NULL,
        subscriber_id INT DEFAULT NULL,
        period DATE NOT NULL,
        kind VARCHAR(20) NOT NULL DEFAULT 'monthly',
        days_used INT DEFAULT NULL,
        days_in_month INT DEFAULT NULL,
        amount DECIMAL(15,0) NOT NULL DEFAULT 0,
        vat_rate DECIMAL(5,2) NOT NULL DEFAULT 10,
        vat_amount DECIMAL(15,0) NOT NULL DEFAULT 0,
        total DECIMAL(15,0) NOT NULL DEFAULT 0,
        note VARCHAR(500) DEFAULT NULL,
        status VARCHAR(20) NOT NULL DEFAULT 'draft',
        created_by INT DEFAULT NULL,
        created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
        confirmed_by INT DEFAULT NULL,
        confirmed_at DATETIME DEFAULT NULL,
        KEY idx_sc_cust (customer_id, period),
        KEY idx_sc_contract (contract_id, period),
        KEY idx_sc_sub (subscriber_id, period),
        KEY idx_sc_period (period, status)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
    cur.execute("""CREATE TABLE IF NOT EXISTS customer_payments (
        id INT AUTO_INCREMENT PRIMARY KEY,
        customer_id INT NOT NULL,
        contract_id INT DEFAULT NULL,
        pay_date DATE NOT NULL,
        amount DECIMAL(15,0) NOT NULL,
        method VARCHAR(20) NOT NULL DEFAULT 'transfer',
        ref_no VARCHAR(100) DEFAULT NULL,
        note VARCHAR(500) DEFAULT NULL,
        voided TINYINT(1) NOT NULL DEFAULT 0,
        void_reason VARCHAR(255) DEFAULT NULL,
        created_by INT DEFAULT NULL,
        created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
        KEY idx_cp_cust (customer_id, pay_date),
        KEY idx_cp_contract (contract_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")


def init(app, ctx):
    H = ctx.__getitem__
    _ready = {"ok": False}

    def db():
        c = H("get_db")(); return c, c.cursor(dictionary=True)

    def ready(cur):
        if not _ready["ok"]:
            H("subscribers_ensure")(cur); ensure(cur); _ready["ok"] = True

    def role():
        return H("get_role")()

    def can_view():
        return H("logged_in")() and H("has_module")("crm") and role() in VIEW_ROLES

    def can_edit():
        return can_view() and role() in EDIT_ROLES and not H("is_readonly")()

    def own_ok(cur, customer_id):
        if role() != "sales": return True
        cur.execute("SELECT sales_user_id, backup_sales_user_id FROM customers WHERE id=%s", (customer_id,))
        c = cur.fetchone()
        return bool(c) and session.get("user_id") in (c["sales_user_id"], c["backup_sales_user_id"])

    def settings():
        s = dict(DEFAULTS)
        try:
            s.update({k: v for k, v in H("site_get_settings")(list(DEFAULTS)).items() if v not in (None, "")})
        except Exception:
            pass
        return {k: int(v) for k, v in s.items()}

    def due_date(period, due_days):
        return add_months(period, 1) + datetime.timedelta(days=due_days - 1)

    # ── Lập kỳ cước ──
    def generate(cur, period, user_id):
        """Lập (lại) cước nháp cho kỳ. Dòng đã xác nhận giữ nguyên. Trả về số dòng tạo."""
        cur.execute("DELETE FROM sub_charges WHERE period=%s AND status='draft' AND kind IN ('monthly','prepaid')", (period,))
        H("subscribers_cleanup")(cur)
        cur.execute("""SELECT subscriber_id FROM sub_charges WHERE period=%s AND status='confirmed' AND kind IN ('monthly','prepaid')
            AND subscriber_id IS NOT NULL""", (period,))
        done = {r["subscriber_id"] for r in cur.fetchall()}
        # Dịch vụ tính cước HÀNG THÁNG và TRẢ TRƯỚC THEO CHU KỲ (năm = 12 tháng: lập 1 lần đầu mỗi chu kỳ, tính từ tháng
        # đấu nối), đã nghiệm thu / đấu nối, chưa thanh lý trước kỳ. Thu một lần / miễn phí: không lập cước.
        cur.execute("""SELECT * FROM subscribers WHERE billing_type IN ('monthly','prepaid') AND monthly_fee>0
            AND activated_at IS NOT NULL AND status<>'pending'""")
        n = 0
        for s in cur.fetchall():
            if s["id"] in done: continue
            r = charge_for(s, period)
            if not r: continue
            amt, days, dim, kind, note = r
            amt = vnd(amt); vat = vnd(amt * float(s["vat_rate"] or 0) / 100)
            cur.execute("""INSERT INTO sub_charges (customer_id, contract_id, subscriber_id, period, kind, days_used, days_in_month,
                    amount, vat_rate, vat_amount, total, note, status, created_by)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'draft',%s)""",
                (s["customer_id"], s["contract_id"], s["id"], period, kind, days, dim, amt, s["vat_rate"], vat, amt + vat,
                 note or None, user_id))
            n += 1
        return n

    # ── Giải trình ──
    def load_customer(cur, customer_id):
        cur.execute("""SELECT ch.*, s.sub_code, s.account FROM sub_charges ch LEFT JOIN subscribers s ON ch.subscriber_id=s.id
            WHERE ch.customer_id=%s AND ch.status='confirmed' ORDER BY ch.period, ch.id""", (customer_id,))
        charges = cur.fetchall()
        cur.execute("""SELECT * FROM customer_payments WHERE customer_id=%s AND voided=0 ORDER BY pay_date, id""", (customer_id,))
        pays = cur.fetchall()
        return charges, pays

    def compute(charges, pays, due_days, today=None):
        """→ dict với items (cước còn nợ), alloc, credit; dùng cho giải trình + tồn thu."""
        today = today or datetime.date.today()
        net = defaultdict(int)          # (contract, subscriber, period) → tổng cước + KM + điều chỉnh
        meta = {}
        for ch in charges:
            k = (ch["contract_id"], ch["subscriber_id"], ch["period"])
            net[k] += int(ch["total"])
            meta[k] = ch
        items = []
        for k in sorted(net, key=lambda k: (k[2], k[0] or 0, k[1] or 0)):
            if net[k] > 0:
                items.append({"key": k, "contract_id": k[0], "subscriber_id": k[1], "period": k[2],
                              "due": due_date(k[2], due_days), "amount": net[k]})
        plist = [{"id": p["id"], "contract_id": p["contract_id"], "pay_date": p["pay_date"], "amount": int(p["amount"])} for p in pays]
        alloc, rem, credit = allocate(items, plist)
        for it in items:
            it["remaining"] = rem[it["key"]]
            it["overdue_days"] = (today - it["due"]).days if it["remaining"] >= DUST and today > it["due"] else 0
        return {"items": items, "alloc": alloc, "credit": credit}

    def statement(charges, pays, comp, scope, key=None, months=None):
        """Giải trình theo tháng. scope: 'customer' | 'contract' (key = contract_id|None) | 'subscriber' (key = subscriber_id)."""
        def in_scope_charge(ch):
            if scope == "customer": return True
            if scope == "contract": return ch["contract_id"] == key
            return ch["subscriber_id"] == key
        rows = defaultdict(lambda: {"charge": 0, "promo": 0, "adjust": 0, "paid": 0})
        for ch in charges:
            if not in_scope_charge(ch): continue
            m = ch["period"]
            k = "promo" if ch["kind"] == "promo" else "adjust" if ch["kind"] == "adjust" else "charge"
            rows[m][k] += int(ch["total"])
        if scope == "customer":
            for p in pays:
                rows[month_start(p["pay_date"])]["paid"] += int(p["amount"])
        else:
            for p, it, x in comp["alloc"]:
                if (scope == "contract" and it["contract_id"] == key) or (scope == "subscriber" and it["subscriber_id"] == key):
                    rows[month_start(p["pay_date"])]["paid"] += x
            if scope == "contract":       # tiền thừa của thanh toán gắn HĐ này
                for p in pays:
                    if p["contract_id"] == key and comp["credit"].get(p["id"]) and p["contract_id"] is not None:
                        rows[month_start(p["pay_date"])]["paid"] += comp["credit"][p["id"]]
        if not rows: return []
        first = min(rows); last = max(max(rows), month_start(datetime.date.today()))
        out, bal, m = [], 0, first
        while m <= last:
            r = rows.get(m, {"charge": 0, "promo": 0, "adjust": 0, "paid": 0})
            due = r["charge"] + r["promo"] + r["adjust"]
            close = bal - r["paid"] + due
            out.append({"period": m, "opening": bal, "paid": r["paid"], "charge": r["charge"], "promo": r["promo"],
                        "adjust": r["adjust"], "due": due, "closing": close})
            bal = close; m = add_months(m, 1)
        out.reverse()
        return out[:months] if months else out

    def customer_billing(cur, customer_id):
        """Dữ liệu cho trang khách hàng: giải trình theo khách hàng, từng HĐ, tóm tắt nợ."""
        ready(cur)
        charges, pays = load_customer(cur, customer_id)
        if not charges and not pays: return None
        st = settings()
        comp = compute(charges, pays, st["bill_due_days"])
        cur.execute("SELECT id, contract_no FROM contracts WHERE customer_id=%s", (customer_id,))
        cno = {r["id"]: r["contract_no"] for r in cur.fetchall()}
        keys = sorted({ch["contract_id"] for ch in charges} | {p["contract_id"] for p in pays if p["contract_id"]},
                      key=lambda x: (x is None, x or 0))
        per_contract = [{"contract_id": k, "contract_no": cno.get(k) if k else None,
                         "rows": statement(charges, pays, comp, "contract", k, 24)} for k in keys]
        total = statement(charges, pays, comp, "customer", None, 24)
        overdue = sum(it["remaining"] for it in comp["items"] if it["overdue_days"] > 0)
        return {"total": total, "contracts": per_contract, "balance": total[0]["closing"] if total else 0,
                "overdue": overdue, "max_overdue": max([it["overdue_days"] for it in comp["items"]] or [0]),
                "payments": list(reversed(pays))[:50]}

    def subscriber_billing(cur, sub):
        ready(cur)
        charges, pays = load_customer(cur, sub["customer_id"])
        if not any(ch["subscriber_id"] == sub["id"] for ch in charges): return None
        st = settings()
        comp = compute(charges, pays, st["bill_due_days"])
        rows = statement(charges, pays, comp, "subscriber", sub["id"], 24)
        owed = [it for it in comp["items"] if it["subscriber_id"] == sub["id"] and it["remaining"] > 0]
        return {"rows": rows, "remaining": sum(i["remaining"] for i in owed),
                "max_overdue": max([i["overdue_days"] for i in owed] or [0])}

    ctx["customer_billing"] = customer_billing
    ctx["subscriber_billing"] = subscriber_billing

    def debt_report(cur):
        """Tồn thu: theo khách hàng / HĐ + thuê bao gợi ý chặn."""
        ready(cur)
        st = settings()
        cur.execute("SELECT DISTINCT customer_id FROM sub_charges WHERE status='confirmed'")
        cids = [r["customer_id"] for r in cur.fetchall()]
        if role() == "sales" and cids:
            cur.execute(f"""SELECT id FROM customers WHERE id IN ({','.join(['%s'] * len(cids))})
                AND (sales_user_id=%s OR backup_sales_user_id=%s)""", cids + [session.get("user_id")] * 2)
            cids = [r["id"] for r in cur.fetchall()]
        rows, suggest = [], []
        sub_ids = set()
        per_sub = defaultdict(lambda: {"remaining": 0, "max_overdue": 0})
        for cid in cids:
            charges, pays = load_customer(cur, cid)
            comp = compute(charges, pays, st["bill_due_days"])
            byc = defaultdict(lambda: {"debt": 0, "overdue": 0, "max_overdue": 0, "oldest": None})
            for it in comp["items"]:
                if it["remaining"] <= 0: continue
                b = byc[it["contract_id"]]
                b["debt"] += it["remaining"]
                if it["overdue_days"] > 0:
                    b["overdue"] += it["remaining"]
                    b["max_overdue"] = max(b["max_overdue"], it["overdue_days"])
                b["oldest"] = min(b["oldest"], it["period"]) if b["oldest"] else it["period"]
                if it["subscriber_id"]:
                    ps = per_sub[it["subscriber_id"]]
                    ps["remaining"] += it["remaining"]; ps["max_overdue"] = max(ps["max_overdue"], it["overdue_days"])
                    sub_ids.add(it["subscriber_id"])
            for k, b in byc.items():
                rows.append(dict(b, customer_id=cid, contract_id=k))
        if rows:
            cur.execute(f"SELECT id, code, name FROM customers WHERE id IN ({','.join(['%s'] * len(cids))})", cids)
            cmap = {r["id"]: r for r in cur.fetchall()}
            ctids = [r["contract_id"] for r in rows if r["contract_id"]]
            ctmap = {}
            if ctids:
                cur.execute(f"SELECT id, contract_no FROM contracts WHERE id IN ({','.join(['%s'] * len(ctids))})", ctids)
                ctmap = {r["id"]: r["contract_no"] for r in cur.fetchall()}
            for r in rows:
                r["customer_code"] = cmap[r["customer_id"]]["code"]; r["customer_name"] = cmap[r["customer_id"]]["name"]
                r["contract_no"] = ctmap.get(r["contract_id"])
            rows.sort(key=lambda r: (-r["max_overdue"], -r["debt"]))
        if sub_ids:
            cur.execute(f"""SELECT s.id, s.sub_code, s.account, s.status, s.service_name, s.customer_id, c.name AS customer_name
                FROM subscribers s JOIN customers c ON s.customer_id=c.id WHERE s.id IN ({','.join(['%s'] * len(sub_ids))})""", list(sub_ids))
            for s in cur.fetchall():
                ps = per_sub[s["id"]]
                if ps["max_overdue"] >= st["bill_block_days"] and s["status"] in ("active", "blocked_1"):
                    suggest.append(dict(s, **ps))
            suggest.sort(key=lambda s: -s["max_overdue"])
        return rows, suggest, st

    # ── Trang Cước & công nợ ──
    @app.route("/crm/billing")
    def crm_billing():
        if not H("logged_in")(): return redirect("/wms/login")
        if not can_view(): return redirect("/home")
        tab = request.args.get("tab", "charges")
        today = datetime.date.today()
        try:
            period = parse_period(request.args.get("period") or "")
        except (ValueError, TypeError):
            period = month_start(today)
        if not request.args.get("period"):
            period = add_months(month_start(today), -1) if today.day <= 10 else month_start(today)
        c, cur = db()
        try:
            ready(cur)
            data = {}
            sales_where, sp = "", []
            if role() == "sales":
                sales_where = " AND (cu.sales_user_id=%s OR cu.backup_sales_user_id=%s)"; sp = [session.get("user_id")] * 2
            if tab == "charges":
                cur.execute(f"""SELECT ch.*, s.sub_code, s.account, s.service_name, cu.code AS customer_code, cu.name AS customer_name,
                        ct.contract_no
                    FROM sub_charges ch JOIN customers cu ON ch.customer_id=cu.id
                    LEFT JOIN subscribers s ON ch.subscriber_id=s.id LEFT JOIN contracts ct ON ch.contract_id=ct.id
                    WHERE ch.period=%s{sales_where} ORDER BY cu.name, ct.contract_no, s.sub_code, ch.kind""", [period] + sp)
                data["charges"] = cur.fetchall()
                tot = defaultdict(int)
                for r in data["charges"]:
                    tot[r["status"]] += int(r["total"]); tot["all"] += int(r["total"])
                data["totals"] = dict(tot)
            elif tab == "payments":
                cur.execute(f"""SELECT p.*, cu.code AS customer_code, cu.name AS customer_name, ct.contract_no, u.full_name AS creator
                    FROM customer_payments p JOIN customers cu ON p.customer_id=cu.id LEFT JOIN contracts ct ON p.contract_id=ct.id
                    LEFT JOIN users u ON p.created_by=u.id
                    WHERE p.pay_date BETWEEN %s AND %s{sales_where} ORDER BY p.pay_date DESC, p.id DESC""",
                            [period, month_end(period)] + sp)
                data["payments"] = cur.fetchall()
            else:
                tab = "debt"
                data["debt"], data["suggest"], _ = debt_report(cur)
            st = settings()
            c.commit()
        finally:
            cur.close(); c.close()
        return H("render")("crm.html", page="crm_billing", btab=tab, period=period,
                           prev_period=add_months(period, -1), next_period=add_months(period, 1),
                           bill=data, bill_settings=st, bill_kind=KIND, pay_method=METHOD, can_bill_edit=can_edit(),
                           sub_status=H("SUB_STATUS"), **H("base_ctx")())

    @app.route("/crm/api/billing/generate", methods=["POST"])
    def crm_billing_generate():
        if not can_edit(): return jsonify({"ok": False, "error": "Không có quyền"}), 403
        d = request.get_json(silent=True) or {}
        try:
            period = parse_period(d.get("period"))
        except (ValueError, TypeError):
            return jsonify({"ok": False, "error": "Kỳ cước không hợp lệ"})
        if period > month_start(datetime.date.today()):
            return jsonify({"ok": False, "error": "Chưa đến kỳ cước này"})
        c, cur = db()
        try:
            ready(cur)
            n = generate(cur, period, session.get("user_id"))
            c.commit()
            H("log_action")(f"Lập kỳ cước {period.strftime('%m/%Y')}: {n} dòng")
            return jsonify({"ok": True, "created": n})
        finally:
            cur.close(); c.close()

    @app.route("/crm/api/billing/confirm", methods=["POST"])
    def crm_billing_confirm():
        if not can_edit(): return jsonify({"ok": False, "error": "Không có quyền"}), 403
        d = request.get_json(silent=True) or {}
        c, cur = db()
        try:
            ready(cur)
            ids = [int(x) for x in (d.get("ids") or [])]
            if ids:
                cur.execute(f"""UPDATE sub_charges SET status='confirmed', confirmed_by=%s, confirmed_at=NOW()
                    WHERE status='draft' AND id IN ({','.join(['%s'] * len(ids))})""", [session.get("user_id")] + ids)
            else:
                period = parse_period(d.get("period"))
                cur.execute("""UPDATE sub_charges SET status='confirmed', confirmed_by=%s, confirmed_at=NOW()
                    WHERE status='draft' AND period=%s""", (session.get("user_id"), period))
            n = cur.rowcount
            c.commit()
            H("log_action")(f"Xác nhận {n} dòng cước")
            return jsonify({"ok": True, "confirmed": n})
        finally:
            cur.close(); c.close()

    @app.route("/crm/api/billing/charges/<int:cid>", methods=["PUT", "DELETE"])
    def crm_billing_charge(cid):
        if not can_edit(): return jsonify({"ok": False, "error": "Không có quyền"}), 403
        c, cur = db()
        try:
            ready(cur)
            cur.execute("SELECT * FROM sub_charges WHERE id=%s", (cid,))
            ch = cur.fetchone()
            if not ch: return jsonify({"ok": False, "error": "Không tìm thấy"}), 404
            if request.method == "DELETE":
                if ch["status"] == "confirmed" and role() not in ("admin", "director"):
                    return jsonify({"ok": False, "error": "Dòng đã xác nhận — dùng Điều chỉnh, hoặc nhờ BGĐ / Quản trị hủy"})
                cur.execute("DELETE FROM sub_charges WHERE id=%s", (cid,))
                H("log_action")(f"Xóa dòng cước #{cid} ({ch['total']})")
            else:
                if ch["status"] == "confirmed": return jsonify({"ok": False, "error": "Dòng đã xác nhận không sửa được — dùng Điều chỉnh"})
                d = request.get_json(silent=True) or {}
                amt = vnd(str(d.get("amount", ch["amount"])).replace(".", "").replace(",", ""))
                vr = float(d.get("vat_rate", ch["vat_rate"]))
                vat = vnd(amt * vr / 100)
                cur.execute("UPDATE sub_charges SET amount=%s, vat_rate=%s, vat_amount=%s, total=%s, note=%s WHERE id=%s",
                            (amt, vr, vat, amt + vat, (d.get("note") or ch["note"] or "")[:500] or None, cid))
            c.commit()
            return jsonify({"ok": True})
        finally:
            cur.close(); c.close()

    @app.route("/crm/api/billing/adjust", methods=["POST"])
    def crm_billing_adjust():
        """Khuyến mại / điều chỉnh / phí một lần cho thuê bao hoặc hợp đồng."""
        if not can_edit(): return jsonify({"ok": False, "error": "Không có quyền"}), 403
        d = request.get_json(silent=True) or {}
        kind = d.get("kind")
        if kind not in ("promo", "adjust", "one_time"): return jsonify({"ok": False, "error": "Loại không hợp lệ"})
        try:
            period = parse_period(d.get("period"))
            amt = vnd(str(d.get("amount") or "0").replace(".", "").replace(",", ""))
            vr = float(d.get("vat_rate") if d.get("vat_rate") not in (None, "") else 10)
        except (ValueError, TypeError):
            return jsonify({"ok": False, "error": "Số tiền / kỳ không hợp lệ"})
        if not amt: return jsonify({"ok": False, "error": "Nhập số tiền"})
        if kind == "promo": amt = -abs(amt)
        if kind == "one_time": amt = abs(amt)
        note = (d.get("note") or "").strip()
        if len(note) < 3: return jsonify({"ok": False, "error": "Nhập nội dung / lý do"})
        c, cur = db()
        try:
            ready(cur)
            sid = int(d["subscriber_id"]) if d.get("subscriber_id") else None
            if sid:
                cur.execute("SELECT customer_id, contract_id FROM subscribers WHERE id=%s", (sid,))
                s = cur.fetchone()
                if not s: return jsonify({"ok": False, "error": "Không tìm thấy thuê bao"})
                cust, ctr = s["customer_id"], s["contract_id"]
            else:
                ctr = int(d["contract_id"]) if d.get("contract_id") else None
                cust = int(d.get("customer_id") or 0)
                if ctr:
                    cur.execute("SELECT customer_id FROM contracts WHERE id=%s", (ctr,))
                    r = cur.fetchone()
                    if not r: return jsonify({"ok": False, "error": "Không tìm thấy hợp đồng"})
                    cust = r["customer_id"]
                if not cust: return jsonify({"ok": False, "error": "Chọn khách hàng / hợp đồng / thuê bao"})
            vat = vnd(amt * vr / 100)
            cur.execute("""INSERT INTO sub_charges (customer_id, contract_id, subscriber_id, period, kind, amount, vat_rate, vat_amount,
                    total, note, status, created_by, confirmed_by, confirmed_at)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'confirmed',%s,%s,NOW())""",
                (cust, ctr, sid, period, kind, amt, vr, vat, amt + vat, note[:500], session.get("user_id"), session.get("user_id")))
            c.commit()
            H("log_action")(f"{KIND[kind]} {amt + vat} — KH #{cust}: {note[:80]}")
            return jsonify({"ok": True})
        finally:
            cur.close(); c.close()

    @app.route("/crm/api/billing/payments", methods=["POST"])
    def crm_billing_pay():
        if not can_edit(): return jsonify({"ok": False, "error": "Không có quyền"}), 403
        d = request.get_json(silent=True) or {}
        try:
            amt = vnd(str(d.get("amount") or "0").replace(".", "").replace(",", ""))
            pdate = datetime.date.fromisoformat(str(d.get("pay_date"))[:10])
        except (ValueError, TypeError):
            return jsonify({"ok": False, "error": "Ngày / số tiền không hợp lệ"})
        if amt <= 0: return jsonify({"ok": False, "error": "Số tiền phải lớn hơn 0"})
        if pdate > datetime.date.today(): return jsonify({"ok": False, "error": "Ngày thanh toán ở tương lai"})
        method = d.get("method") if d.get("method") in METHOD else "transfer"
        c, cur = db()
        try:
            ready(cur)
            ctr = int(d["contract_id"]) if d.get("contract_id") else None
            cust = int(d.get("customer_id") or 0)
            if ctr:
                cur.execute("SELECT customer_id FROM contracts WHERE id=%s", (ctr,))
                r = cur.fetchone()
                if not r or (cust and r["customer_id"] != cust): return jsonify({"ok": False, "error": "Hợp đồng không thuộc khách hàng"})
                cust = r["customer_id"]
            cur.execute("SELECT id FROM customers WHERE id=%s", (cust,))
            if not cur.fetchone(): return jsonify({"ok": False, "error": "Chọn khách hàng"})
            cur.execute("""INSERT INTO customer_payments (customer_id, contract_id, pay_date, amount, method, ref_no, note, created_by)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""", (cust, ctr, pdate, amt, method, (d.get("ref_no") or "").strip()[:100] or None,
                                                     (d.get("note") or "").strip()[:500] or None, session.get("user_id")))
            c.commit()
            H("log_action")(f"Ghi nhận thanh toán {amt} — KH #{cust}")
            return jsonify({"ok": True, "id": cur.lastrowid})
        finally:
            cur.close(); c.close()

    @app.route("/crm/api/billing/payments/<int:pid>/void", methods=["POST"])
    def crm_billing_pay_void(pid):
        if not can_edit(): return jsonify({"ok": False, "error": "Không có quyền"}), 403
        reason = ((request.get_json(silent=True) or {}).get("reason") or "").strip()
        if len(reason) < 3: return jsonify({"ok": False, "error": "Nhập lý do hủy"})
        c, cur = db()
        try:
            ready(cur)
            cur.execute("UPDATE customer_payments SET voided=1, void_reason=%s WHERE id=%s AND voided=0", (reason[:255], pid))
            if not cur.rowcount: return jsonify({"ok": False, "error": "Không tìm thấy / đã hủy"})
            c.commit()
            H("log_action")(f"Hủy thanh toán #{pid}: {reason[:80]}")
            return jsonify({"ok": True})
        finally:
            cur.close(); c.close()

    @app.route("/crm/api/billing/settings", methods=["POST"])
    def crm_billing_settings():
        if not can_edit(): return jsonify({"ok": False, "error": "Không có quyền"}), 403
        d = request.get_json(silent=True) or {}
        try:
            due, blk = int(d.get("bill_due_days")), int(d.get("bill_block_days"))
        except (TypeError, ValueError):
            return jsonify({"ok": False, "error": "Nhập số ngày"})
        if not (1 <= due <= 90 and 1 <= blk <= 365): return jsonify({"ok": False, "error": "Hạn 1–90 ngày, chặn sau 1–365 ngày"})
        H("site_put_settings")({"bill_due_days": str(due), "bill_block_days": str(blk)})
        return jsonify({"ok": True})

    @app.route("/crm/api/billing/block-suggested", methods=["POST"])
    def crm_billing_block():
        """Người duyệt bấm chặn thuê bao trong danh sách gợi ý (nợ quá hạn)."""
        if not can_edit(): return jsonify({"ok": False, "error": "Không có quyền"}), 403
        d = request.get_json(silent=True) or {}
        ids = [int(x) for x in (d.get("ids") or [])]
        action = d.get("action") if d.get("action") in ("block_1", "block_2") else "block_1"
        c, cur = db()
        try:
            ready(cur)
            _rows, suggest, st = debt_report(cur)
            sug = {s["id"]: s for s in suggest}
            done, errs = 0, []
            for sid in ids:
                s = sug.get(sid)
                if not s: errs.append(f"#{sid}: không còn trong danh sách gợi ý"); continue
                reason = f"Nợ cước quá hạn {s['max_overdue']} ngày, còn nợ {s['remaining']:,} đ".replace(",", ".")
                ok, res = H("subscriber_change_status")(cur, sid, action, reason, session.get("user_id"), "Gợi ý chặn do nợ cước")
                if ok: done += 1
                else: errs.append(f"{s['sub_code']}: {res}")
            c.commit()
            if done: H("log_action")(f"Chặn {done} thuê bao nợ cước")
            return jsonify({"ok": True, "blocked": done, "errors": errs})
        finally:
            cur.close(); c.close()

    @app.route("/crm/api/billing/statement")
    def crm_billing_statement():
        if not can_view(): return jsonify({"ok": False, "error": "Không có quyền"}), 403
        c, cur = db()
        try:
            ready(cur)
            if request.args.get("subscriber_id"):
                cur.execute("SELECT * FROM subscribers WHERE id=%s", (int(request.args["subscriber_id"]),))
                s = cur.fetchone()
                if not s or not own_ok(cur, s["customer_id"]): return jsonify({"ok": False, "error": "Không có quyền"}), 403
                b = subscriber_billing(cur, s) or {"rows": []}
                rows = b["rows"]
            else:
                cid = int(request.args.get("customer_id") or 0)
                if not own_ok(cur, cid): return jsonify({"ok": False, "error": "Không có quyền"}), 403
                b = customer_billing(cur, cid) or {"total": [], "contracts": []}
                if request.args.get("contract_id"):
                    k = int(request.args["contract_id"])
                    rows = next((x["rows"] for x in b["contracts"] if x["contract_id"] == k), [])
                else:
                    rows = b["total"]
        finally:
            cur.close(); c.close()
        return jsonify({"ok": True, "rows": [dict(r, period=r["period"].isoformat()) for r in rows]})

    @app.route("/crm/api/billing/customer-refs")
    def crm_billing_refs():
        if not can_view(): return jsonify({"ok": False}), 403
        cid = int(request.args.get("customer_id") or 0)
        c, cur = db()
        try:
            ready(cur)
            if not own_ok(cur, cid): return jsonify({"ok": False}), 403
            cur.execute("SELECT id, contract_no, status FROM contracts WHERE customer_id=%s ORDER BY id DESC", (cid,))
            cts = cur.fetchall()
            cur.execute("""SELECT id, sub_code, account, service_name, contract_id, status FROM subscribers
                WHERE customer_id=%s ORDER BY status='terminated', id""", (cid,))
            subs = cur.fetchall()
            b = customer_billing(cur, cid)
        finally:
            cur.close(); c.close()
        return jsonify({"ok": True, "contracts": cts, "subscribers": subs, "balance": (b or {}).get("balance", 0)})

    @app.route("/crm/api/billing/export")
    def crm_billing_export():
        if not can_view(): return redirect("/home")
        tab = request.args.get("tab", "debt")
        c, cur = db()
        try:
            ready(cur)
            if tab == "charges":
                period = parse_period(request.args.get("period"))
                cur.execute("""SELECT ch.*, s.sub_code, s.account, cu.code AS customer_code, cu.name AS customer_name, ct.contract_no
                    FROM sub_charges ch JOIN customers cu ON ch.customer_id=cu.id
                    LEFT JOIN subscribers s ON ch.subscriber_id=s.id LEFT JOIN contracts ct ON ch.contract_id=ct.id
                    WHERE ch.period=%s ORDER BY cu.name, ct.contract_no, s.sub_code""", (period,))
                rows = cur.fetchall()
                if role() == "sales":
                    rows = [r for r in rows if own_ok(cur, r["customer_id"])]
                return H("export_xlsx_response")(f"Cước {period.strftime('%m-%Y')}", [
                    ("Mã KH", "customer_code"), ("Khách hàng", "customer_name"), ("Số HĐ", "contract_no"),
                    ("Mã TB", "sub_code"), ("Account", "account"), ("Loại", lambda r: KIND.get(r["kind"], r["kind"])),
                    ("Số ngày", lambda r: f"{r['days_used']}/{r['days_in_month']}" if r.get("days_used") else ""),
                    ("Cước chưa VAT", lambda r: int(r["amount"])), ("VAT %", lambda r: float(r["vat_rate"])),
                    ("Tiền VAT", lambda r: int(r["vat_amount"])), ("Tổng", lambda r: int(r["total"])),
                    ("Ghi chú", "note"), ("Trạng thái", lambda r: "Đã xác nhận" if r["status"] == "confirmed" else "Nháp"),
                ], rows, f"ky_cuoc_{period.strftime('%Y_%m')}.xlsx")
            rows, _s, _st = debt_report(cur)
            return H("export_xlsx_response")("Tồn thu", [
                ("Mã KH", "customer_code"), ("Khách hàng", "customer_name"), ("Số HĐ", "contract_no"),
                ("Còn nợ", "debt"), ("Nợ quá hạn", "overdue"), ("Quá hạn (ngày)", "max_overdue"),
                ("Nợ từ kỳ", lambda r: r["oldest"].strftime("%m/%Y") if r.get("oldest") else ""),
            ], rows, "ton_thu_cuoc.xlsx")
        finally:
            cur.close(); c.close()
