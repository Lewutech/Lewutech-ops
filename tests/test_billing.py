# -*- coding: utf-8 -*-
"""Cước & công nợ khách hàng (lwt/crm/billing.py)."""
import datetime
import uuid

from lwt.crm import billing as B


def test_charge_for_prorate_prepaid_suspended():
    p = datetime.date(2026, 10, 1)
    sub = {"monthly_fee": 3100000, "billing_type": "monthly", "status": "active", "activated_at": datetime.date(2026, 10, 21)}
    amt, days, dim, kind, note = B.charge_for(sub, p)
    assert (days, dim, kind) == (11, 31, "monthly") and round(amt) == 1100000 and "11/31" in note
    assert B.charge_for(dict(sub, activated_at=datetime.date(2026, 11, 2)), p) is None          # chưa đấu nối
    full = B.charge_for(dict(sub, activated_at=datetime.date(2026, 1, 1)), p)
    assert full[0] == 3100000 and full[4] == ""
    term = B.charge_for(dict(sub, activated_at=datetime.date(2026, 1, 1), terminated_at=datetime.date(2026, 10, 10)), p)
    assert term[1] == 10
    pre = dict(sub, billing_type="prepaid", prepaid_months=6, activated_at=datetime.date(2026, 4, 5))
    assert B.charge_for(pre, p)[0] == 3100000 * 6 and B.charge_for(pre, datetime.date(2026, 9, 1)) is None
    susp = dict(sub, activated_at=datetime.date(2026, 1, 1), status="suspended", status_changed_at=datetime.datetime(2026, 9, 3))
    assert B.charge_for(susp, p) is None
    assert B.charge_for(dict(sub, billing_type="one_time"), p) is None


def test_allocate_fifo_contract_and_general():
    items = [{"key": 1, "contract_id": 10, "amount": 100}, {"key": 2, "contract_id": 20, "amount": 50},
             {"key": 3, "contract_id": 10, "amount": 100}]
    pays = [{"id": 1, "contract_id": None, "pay_date": datetime.date(2026, 1, 5), "amount": 120},
            {"id": 2, "contract_id": 10, "pay_date": datetime.date(2026, 2, 1), "amount": 250}]
    alloc, rem, credit = B.allocate(items, pays)
    # thanh toán gắn HĐ 10 trả trước cho cước HĐ 10, dư 50; thanh toán chung trả cho HĐ 20
    assert rem == {1: 0, 2: 0, 3: 0} and credit == {2: 50, 1: 70}


def _setup(q, A, staff, tag):
    adm = staff("admin", 1)
    q("INSERT INTO customers (code, name, status) VALUES (%s,%s,'active')", (f"KH-B-{tag}", f"KH cước {tag}"))
    cid = q("SELECT id FROM customers WHERE code=%s", (f"KH-B-{tag}",))[0]["id"]
    q("INSERT INTO contracts (contract_no, customer_id, created_by) VALUES (%s,%s,1)", (f"HD-B-{tag}", cid))
    ct = q("SELECT id FROM contracts WHERE contract_no=%s", (f"HD-B-{tag}",))[0]["id"]
    return adm, cid, ct


def test_generate_confirm_pay_statement_and_block(q, A, staff):
    tag = uuid.uuid4().hex[:6]
    adm, cid, ct = _setup(q, A, staff, tag)
    today = datetime.date.today()
    p0 = B.add_months(today.replace(day=1), -4)          # kỳ cách đây 4 tháng
    p1 = B.add_months(p0, 1)
    act = p0.replace(day=11)
    r = adm.post("/crm/api/subscribers", json={"customer_id": cid, "contract_id": ct, "service_name": "Leased line",
                                               "monthly_fee": 3000000, "vat_rate": 10, "activated_at": act.isoformat()}).json
    assert r["ok"], r
    sid = r["id"]
    acc = staff("accountant", 1)
    assert staff("sales_manager", 5).post("/crm/api/billing/generate", json={"period": p0.isoformat()}).status_code == 403
    assert acc.post("/crm/api/billing/generate", json={"period": B.add_months(today.replace(day=1), 1).isoformat()}).json["ok"] is False
    for p in (p0, p1):
        assert acc.post("/crm/api/billing/generate", json={"period": p.isoformat()}).json["ok"]
    rows = q("SELECT * FROM sub_charges WHERE subscriber_id=%s ORDER BY period", (sid,))
    dim = B.month_end(p0).day
    first = B.vnd(3000000 * (dim - 10) / dim)
    assert [int(x["amount"]) for x in rows] == [first, 3000000] and all(x["status"] == "draft" for x in rows)
    # lập lại không tạo trùng
    acc.post("/crm/api/billing/generate", json={"period": p1.isoformat()})
    assert len(q("SELECT id FROM sub_charges WHERE subscriber_id=%s", (sid,))) == 2
    # trả trước theo chu kỳ (3 tháng): lập 1 lần đầu mỗi chu kỳ = cước tháng × 3; thu một lần: không lập cước
    for bt in ("prepaid", "one_time"):
        x = adm.post("/crm/api/subscribers", json={"customer_id": cid, "contract_id": ct, "service_name": bt, "monthly_fee": 1000000,
                                                   "billing_type": bt, "prepaid_months": 3, "activated_at": act.isoformat()}).json["id"]
        for p in (p0, p1):
            acc.post("/crm/api/billing/generate", json={"period": p.isoformat()})
        got = q("SELECT kind, amount FROM sub_charges WHERE subscriber_id=%s ORDER BY period", (x,))
        if bt == "prepaid":
            assert [(g["kind"], int(g["amount"])) for g in got] == [("prepaid", 3000000)], got
            q("DELETE FROM sub_charges WHERE subscriber_id=%s", (x,)); q("UPDATE subscribers SET billing_type='free' WHERE id=%s", (x,))   # không ảnh hưởng phần công nợ bên dưới
        else:
            assert not got
    pend = adm.post("/crm/api/subscribers", json={"customer_id": cid, "service_name": "Chờ", "monthly_fee": 1000000,
                                                  "status": "pending"}).json["id"]
    acc.post("/crm/api/billing/generate", json={"period": p1.isoformat()})
    assert not q("SELECT id FROM sub_charges WHERE subscriber_id=%s", (pend,))
    # chưa xác nhận → chưa có công nợ
    assert "Giải trình thanh toán" not in adm.get(f"/crm/customers/{cid}").get_data(as_text=True)
    for p in (p0, p1):
        assert acc.post("/crm/api/billing/confirm", json={"period": p.isoformat()}).json["confirmed"] >= 1
    # khuyến mại 100.000 (chưa VAT) kỳ p1, thanh toán cước kỳ p0 trong tháng p1
    assert acc.post("/crm/api/billing/adjust", json={"subscriber_id": sid, "kind": "promo", "period": p1.isoformat(),
                                                     "amount": 100000, "vat_rate": 10, "note": "Giảm do mất kết nối"}).json["ok"]
    t0 = first + B.vnd(first * 0.1)
    pay_day = p1.replace(day=5)
    assert acc.post("/crm/api/billing/payments", json={"customer_id": cid, "contract_id": ct, "pay_date": pay_day.isoformat(),
                                                       "amount": t0, "method": "transfer", "ref_no": "UNC-1"}).json["ok"]
    st = adm.get(f"/crm/api/billing/statement?customer_id={cid}&contract_id={ct}").json["rows"]
    by = {r["period"][:7]: r for r in st}
    a0, a1 = by[p0.isoformat()[:7]], by[p1.isoformat()[:7]]
    assert a0 == dict(a0, opening=0, paid=0, charge=t0, promo=0, closing=t0)
    assert a1["opening"] == t0 and a1["paid"] == t0 and a1["charge"] == 3300000 and a1["promo"] == -110000
    assert a1["closing"] == 3300000 - 110000
    ss = adm.get(f"/crm/api/billing/statement?subscriber_id={sid}").json["rows"]
    assert {r["period"][:7]: r for r in ss}[p1.isoformat()[:7]]["paid"] == t0
    html = adm.get(f"/crm/customers/{cid}").get_data(as_text=True)
    assert "Giải trình thanh toán" in html and "Nợ đầu kỳ (1)" in html
    assert "Biến động tài khoản" in adm.get(f"/crm/subscribers/{sid}").get_data(as_text=True)
    # kỳ p1 hạn = 15 ngày sau → quá hạn > 30 ngày (p1 cách đây 3 tháng) → gợi ý chặn
    page = acc.get("/crm/billing?tab=debt").get_data(as_text=True)
    assert f"/crm/subscribers/{sid}" in page and f"HD-B-{tag}" in page
    r = acc.post("/crm/api/billing/block-suggested", json={"ids": [sid], "action": "block_1"}).json
    assert r["ok"] and r["blocked"] == 1
    ev = q("SELECT reason FROM subscriber_events WHERE subscriber_id=%s AND action='block_1'", (sid,))[0]["reason"]
    assert ev.startswith("Nợ cước quá hạn")
    # trả hết → hết nợ
    assert acc.post("/crm/api/billing/payments", json={"customer_id": cid, "pay_date": today.isoformat(), "amount": 3190000}).json["ok"]
    rows = adm.get(f"/crm/api/billing/statement?customer_id={cid}").json["rows"]
    assert rows[0]["closing"] == 0
    for t in ("charges", "payments", "debt"):
        assert acc.get(f"/crm/billing?tab={t}&period={p1.strftime('%Y-%m')}").status_code == 200
    assert acc.get(f"/crm/api/billing/export?tab=charges&period={p1.strftime('%Y-%m')}").status_code == 200
    assert acc.get("/crm/api/billing/export?tab=debt").status_code == 200


def test_permissions_and_void(q, A, staff):
    tag = uuid.uuid4().hex[:6]
    adm, cid, ct = _setup(q, A, staff, tag)
    assert staff("technician", 4).get("/crm/billing").status_code == 302
    assert staff("sales_manager", 5).post("/crm/api/billing/payments", json={"customer_id": cid, "amount": 1}).status_code == 403
    acc = staff("accountant", 1)
    future = (datetime.date.today() + datetime.timedelta(days=3)).isoformat()
    assert acc.post("/crm/api/billing/payments", json={"customer_id": cid, "pay_date": future, "amount": 5}).json["ok"] is False
    pid = acc.post("/crm/api/billing/payments", json={"customer_id": cid, "pay_date": datetime.date.today().isoformat(),
                                                      "amount": 500000}).json["id"]
    assert acc.post(f"/crm/api/billing/payments/{pid}/void", json={"reason": ""}).json["ok"] is False
    assert acc.post(f"/crm/api/billing/payments/{pid}/void", json={"reason": "Nhập nhầm"}).json["ok"]
    assert q("SELECT voided FROM customer_payments WHERE id=%s", (pid,))[0]["voided"] == 1
    assert acc.post("/crm/api/billing/settings", json={"bill_due_days": 10, "bill_block_days": 45}).json["ok"]
    assert "45 ngày" in acc.get("/crm/billing?tab=debt").get_data(as_text=True)
    acc.post("/crm/api/billing/settings", json={"bill_due_days": 15, "bill_block_days": 30})
