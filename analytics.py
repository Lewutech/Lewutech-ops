"""Tinh toan so lieu cho Dashboard Kinh doanh va Dashboard Ky thuat.

Tach rieng khoi app.py: cac ham o day chi nhan list cac dict (ket qua SELECT)
va tra ve dict JSON-safe, KHONG truy cap DB -> de kiem thu va de doi cong thuc.

Muc tieu SLA (sua tai day neu cong ty doi chinh sach):
- SLA_QUOTE_APPROVE_HOURS : bao gia phai duoc duyet trong N gio ke tu luc tao
- SLA_QUOTE_SEND_HOURS    : bao gia phai gui KH trong N gio ke tu luc tao
- SLA_CONTRACT_SIGN_DAYS  : hop dong phai ky trong N ngay ke tu luc KH chap nhan BG
- SLA_WO_DUE_SOON_HOURS   : WO con han duoi N gio thi xep vao "Sap den han"
WO ky thuat dung han rieng tung WO (work_orders.sla_deadline, neu chua doi thi
lay theo han cua WO kinh doanh lien ket) - khong co hang so chung.
"""
import datetime
import decimal

SLA_QUOTE_APPROVE_HOURS = 24
SLA_QUOTE_SEND_HOURS = 48
SLA_CONTRACT_SIGN_DAYS = 14
SLA_WO_DUE_SOON_HOURS = 24


def _f(v):
    if v is None:
        return 0.0
    if isinstance(v, decimal.Decimal):
        return float(v)
    try:
        return float(v)
    except Exception:
        return 0.0


def _dt(v):
    """date/datetime/str -> datetime (None neu khong co)."""
    if v is None or v == "":
        return None
    if isinstance(v, datetime.datetime):
        return v
    if isinstance(v, datetime.date):
        return datetime.datetime(v.year, v.month, v.day)
    try:
        return datetime.datetime.fromisoformat(str(v))
    except Exception:
        return None


def _hours(a, b):
    a, b = _dt(a), _dt(b)
    if not a or not b:
        return None
    return (b - a).total_seconds() / 3600.0


def _median(xs):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    n = len(xs)
    m = n // 2
    return round(xs[m] if n % 2 else (xs[m - 1] + xs[m]) / 2, 1)


def _pct(a, b):
    return round(100.0 * a / b, 1) if b else None


def month_keys(year):
    return [f"{year}-{m:02d}" for m in range(1, 13)]


def last_month_keys(n, today=None):
    today = today or datetime.date.today()
    y, m = today.year, today.month
    keys = []
    for _ in range(n):
        keys.append(f"{y}-{m:02d}")
        m -= 1
        if m == 0:
            m, y = 12, y - 1
    return list(reversed(keys))


def _ym(v):
    d = _dt(v)
    return d.strftime("%Y-%m") if d else None


# ─────────────────────────── KINH DOANH ───────────────────────────
def crm_summary(year, revenue_rows, pipeline_rows, contract_rows, quote_rows,
                pending_quotes, now=None, prev_revenue_rows=None, crm_wo_rows=None,
                customer_rows=None, quote_value_rows=None, expiring_rows=None):
    """
    revenue_rows : WO kinh doanh da duyet/dang lam/xong: {approved_at|created_at, grand_total, sales_name}
    pipeline_rows: WO kinh doanh nhap/cho duyet: {grand_total}
    contract_rows: HD da ky trong nam: {signed_date, total_value}
    quote_rows   : BG tao trong nam: {id, code, status, created_at, approved_at, sent_at,
                   accepted_at, grand_total, signed_date (HD ky som nhat theo BG)}
    pending_quotes: BG dang cho duyet (moi nam): {code, customer_name, created_at, id}
    """
    now = _dt(now) or datetime.datetime.now()
    months = month_keys(year)
    rev = {k: 0.0 for k in months}
    signed = {k: 0.0 for k in months}
    by_sales = {}
    for r in revenue_rows:
        k = _ym(r.get("approved_at") or r.get("created_at"))
        v = _f(r.get("grand_total"))
        if k in rev:
            rev[k] += v
        name = r.get("sales_name") or "(Chưa gán)"
        by_sales[name] = by_sales.get(name, 0.0) + v
    for r in contract_rows:
        k = _ym(r.get("signed_date"))
        if k in signed:
            signed[k] += _f(r.get("total_value"))

    # Pheu bao gia
    funnel = {"created": 0, "approved": 0, "sent": 0, "accepted": 0, "signed": 0}
    q_month = {k: {"n": 0, "appr_n": 0, "appr_ok": 0, "send_n": 0, "send_ok": 0} for k in months}
    appr_hours, send_hours, sign_days = [], [], []
    sign_bucket = {"on_time": 0, "late": 0, "open_ok": 0, "open_late": 0}
    for q in quote_rows:
        st = q.get("status")
        funnel["created"] += 1
        if q.get("approved_at") or st in ("approved", "sent", "accepted"):
            funnel["approved"] += 1
        if q.get("sent_at") or st in ("sent", "accepted"):
            funnel["sent"] += 1
        if q.get("accepted_at") or st == "accepted":
            funnel["accepted"] += 1
        if q.get("signed_date"):
            funnel["signed"] += 1
        k = _ym(q.get("created_at"))
        bucket = q_month.get(k)
        h = _hours(q.get("created_at"), q.get("approved_at"))
        if h is not None:
            appr_hours.append(h)
            if bucket:
                bucket["appr_n"] += 1
                bucket["appr_ok"] += 1 if h <= SLA_QUOTE_APPROVE_HOURS else 0
        h2 = _hours(q.get("created_at"), q.get("sent_at"))
        if h2 is not None:
            send_hours.append(h2)
            if bucket:
                bucket["send_n"] += 1
                bucket["send_ok"] += 1 if h2 <= SLA_QUOTE_SEND_HOURS else 0
        if bucket:
            bucket["n"] += 1
        acc = _dt(q.get("accepted_at"))
        if acc:
            sd = _dt(q.get("signed_date"))
            if sd:
                days = max((sd - acc).total_seconds() / 86400.0, 0)
                sign_days.append(days)
                sign_bucket["on_time" if days <= SLA_CONTRACT_SIGN_DAYS else "late"] += 1
            else:
                waited = (now - acc).total_seconds() / 86400.0
                sign_bucket["open_late" if waited > SLA_CONTRACT_SIGN_DAYS else "open_ok"] += 1

    appr_ok = sum(b["appr_ok"] for b in q_month.values())
    appr_n = sum(b["appr_n"] for b in q_month.values())
    send_ok = sum(b["send_ok"] for b in q_month.values())
    send_n = sum(b["send_n"] for b in q_month.values())
    signed_n = sign_bucket["on_time"] + sign_bucket["late"]

    overdue = []
    for q in pending_quotes:
        h = _hours(q.get("created_at"), now)
        if h is not None and h > SLA_QUOTE_APPROVE_HOURS:
            overdue.append({"id": q.get("id"), "code": q.get("code"),
                            "customer_name": q.get("customer_name"), "hours": round(h, 1)})
    overdue.sort(key=lambda x: -x["hours"])

    sales_sorted = sorted(by_sales.items(), key=lambda kv: -kv[1])
    if len(sales_sorted) > 8:
        other = sum(v for _, v in sales_sorted[7:])
        sales_sorted = sales_sorted[:7] + [("Khác", other)]

    # Luy ke doanh thu so voi cung ky nam truoc
    prev = {f"{year-1}-{m:02d}": 0.0 for m in range(1, 13)}
    for r in prev_revenue_rows or []:
        k = _ym(r.get("approved_at") or r.get("created_at"))
        if k in prev:
            prev[k] += _f(r.get("grand_total"))
    cum, cum_prev, a, b = [], [], 0.0, 0.0
    cur_ym = now.strftime("%Y-%m")
    for i, k in enumerate(months):
        a += rev[k]; b += prev[f"{year-1}-{i+1:02d}"]
        cum.append(round(a) if k <= cur_ym else None)
        cum_prev.append(round(b))

    # Doanh thu theo loai dich vu
    by_service = {}
    for r in revenue_rows:
        sname = r.get("service_type") or "Khác"
        by_service[sname] = by_service.get(sname, 0.0) + _f(r.get("grand_total"))
    svc_sorted = sorted(by_service.items(), key=lambda kv: -kv[1])
    if len(svc_sorted) > 8:
        svc_sorted = svc_sorted[:7] + [("Khác", sum(v for _, v in svc_sorted[7:]))]

    # SLA trien khai WO kinh doanh (hoan thanh truoc han?) theo thang hoan thanh
    wo_m = {k: {"on_time": 0, "late": 0, "no_deadline": 0} for k in months}
    wo_open = {"overdue": 0, "on_track": 0, "no_deadline": 0}
    for w in crm_wo_rows or []:
        dl = _dt(w.get("sla_deadline"))
        st = w.get("status")
        if st == "completed":
            done = _dt(w.get("completed_at"))
            k = done.strftime("%Y-%m") if done else None
            if k in wo_m:
                wo_m[k]["no_deadline" if not dl else ("on_time" if done <= dl else "late")] += 1
        elif st in ("approved", "in_progress"):
            if not dl: wo_open["no_deadline"] += 1
            elif dl < now: wo_open["overdue"] += 1
            else: wo_open["on_track"] += 1
    wo_on = sum(v["on_time"] for v in wo_m.values()); wo_late = sum(v["late"] for v in wo_m.values())

    # Khach hang moi theo thang
    cust_new = {k: 0 for k in months}
    for r in customer_rows or []:
        k = _ym(r.get("created_at"))
        if k in cust_new: cust_new[k] += 1

    # Gia tri bao gia theo trang thai hien tai (BG tao trong nam)
    QST = [("draft", "Nháp"), ("pending_approval", "Chờ duyệt"), ("approved", "Đã duyệt"), ("sent", "Đã gửi KH"),
           ("accepted", "KH chấp nhận"), ("rejected", "Từ chối"), ("expired", "Hết hạn")]
    qv = {k: [0, 0.0] for k, _ in QST}
    for q in (quote_value_rows if quote_value_rows is not None else quote_rows):
        st = q.get("status")
        if st in qv:
            qv[st][0] += 1; qv[st][1] += _f(q.get("grand_total"))

    # Hop dong het han 6 thang toi
    exp_keys = last_month_keys(6, (now.date().replace(day=1) + datetime.timedelta(days=31 * 5)).replace(day=1))
    exp = {k: [0, 0.0] for k in exp_keys}
    for r in expiring_rows or []:
        k = _ym(r.get("end_date"))
        if k in exp:
            exp[k][0] += 1; exp[k][1] += _f(r.get("total_value"))

    return {
        "year": year,
        "cum_revenue": cum, "cum_revenue_prev": cum_prev,
        "by_service": [{"name": n, "value": round(v)} for n, v in svc_sorted],
        "crm_wo_on_time_by_month": [wo_m[k]["on_time"] for k in months],
        "crm_wo_late_by_month": [wo_m[k]["late"] for k in months],
        "crm_wo_no_deadline_by_month": [wo_m[k]["no_deadline"] for k in months],
        "crm_wo_open": [
            {"key": "overdue", "label": "Đang triển khai – quá hạn", "value": wo_open["overdue"], "status": "critical"},
            {"key": "on_track", "label": "Đang triển khai – còn hạn", "value": wo_open["on_track"], "status": "good"},
            {"key": "no_deadline", "label": "Chưa đặt hạn", "value": wo_open["no_deadline"], "status": "neutral"},
        ],
        "customers_by_month": [cust_new[k] for k in months],
        "quote_status": [{"key": k, "label": lb, "count": qv[k][0], "value": round(qv[k][1])} for k, lb in QST],
        "expiring": {"months": exp_keys, "count": [exp[k][0] for k in exp_keys], "value": [round(exp[k][1]) for k in exp_keys]},
        "sla": {"quote_approve_hours": SLA_QUOTE_APPROVE_HOURS,
                "quote_send_hours": SLA_QUOTE_SEND_HOURS,
                "contract_sign_days": SLA_CONTRACT_SIGN_DAYS},
        "kpi": {
            "revenue": round(sum(rev.values())),
            "signed_value": round(sum(signed.values())),
            "pipeline": round(sum(_f(r.get("grand_total")) for r in pipeline_rows)),
            "quotes": funnel["created"],
            "win_rate": _pct(funnel["accepted"], funnel["sent"]),
            "approve_sla_pct": _pct(appr_ok, appr_n),
            "approve_median_h": _median(appr_hours),
            "send_sla_pct": _pct(send_ok, send_n),
            "send_median_h": _median(send_hours),
            "sign_sla_pct": _pct(sign_bucket["on_time"], signed_n),
            "sign_median_d": _median(sign_days),
            "pending_overdue": len(overdue),
            "revenue_prev_ytd": cum_prev[min(now.month, 12) - 1] if now.year == year else cum_prev[-1],
            "crm_wo_sla_pct": _pct(wo_on, wo_on + wo_late),
            "crm_wo_overdue": wo_open["overdue"],
            "new_customers": sum(cust_new.values()),
        },
        "months": months,
        "revenue_by_month": [round(rev[k]) for k in months],
        "signed_by_month": [round(signed[k]) for k in months],
        "approve_sla_by_month": [_pct(q_month[k]["appr_ok"], q_month[k]["appr_n"]) for k in months],
        "send_sla_by_month": [_pct(q_month[k]["send_ok"], q_month[k]["send_n"]) for k in months],
        "quotes_by_month": [q_month[k]["n"] for k in months],
        "funnel": [
            {"key": "created", "label": "Báo giá đã tạo", "value": funnel["created"]},
            {"key": "approved", "label": "Đã duyệt", "value": funnel["approved"]},
            {"key": "sent", "label": "Đã gửi KH", "value": funnel["sent"]},
            {"key": "accepted", "label": "KH chấp nhận", "value": funnel["accepted"]},
            {"key": "signed", "label": "Đã ký HĐ", "value": funnel["signed"]},
        ],
        "sign_buckets": [
            {"key": "on_time", "label": f"Ký đúng hạn (≤{SLA_CONTRACT_SIGN_DAYS} ngày)", "value": sign_bucket["on_time"], "status": "good"},
            {"key": "late", "label": "Ký trễ hạn", "value": sign_bucket["late"], "status": "serious"},
            {"key": "open_ok", "label": "Chưa ký – còn hạn", "value": sign_bucket["open_ok"], "status": "neutral"},
            {"key": "open_late", "label": "Chưa ký – quá hạn", "value": sign_bucket["open_late"], "status": "critical"},
        ],
        "by_sales": [{"name": n, "value": round(v)} for n, v in sales_sorted],
        "pending_overdue": overdue[:10],
    }


# ─────────────────────────── KY THUAT ───────────────────────────
OPEN_WO_STATUSES = ("pending", "in_progress")


def tech_summary(wo_rows, reschedule_rows, months=6, now=None):
    """
    wo_rows: {id, wo_code, status, created_at, completed_at, nghiem_thu_at,
              sla_deadline, crm_sla_deadline, tech_name, service_name, customer_name}
    reschedule_rows: {rescheduled_at}
    WO "xong thi cong" = nghiem_thu_at (neu co) hoac completed_at. Dung han khi
    thoi diem do <= han hieu luc (sla_deadline, neu khong co thi han WO kinh doanh).
    """
    now = _dt(now) or datetime.datetime.now()
    keys = last_month_keys(months, now.date())
    mon = {k: {"on_time": 0, "late": 0, "no_deadline": 0} for k in keys}
    by_tech = {}
    durations = []
    open_state = {"overdue": 0, "due_soon": 0, "on_track": 0, "no_deadline": 0}
    overdue_list = []
    by_service = {}
    for w in wo_rows:
        st = w.get("status")
        deadline = _dt(w.get("sla_deadline") or w.get("crm_sla_deadline"))
        if st in OPEN_WO_STATUSES:
            if not deadline:
                open_state["no_deadline"] += 1
            elif deadline < now:
                open_state["overdue"] += 1
                overdue_list.append({"id": w.get("id"), "wo_code": w.get("wo_code"),
                                     "customer_name": w.get("customer_name"),
                                     "tech_name": w.get("tech_name") or "(Chưa gán)",
                                     "status": st, "deadline": deadline.strftime("%d/%m/%Y %H:%M"),
                                     "late_hours": round((now - deadline).total_seconds() / 3600.0, 1)})
            elif (deadline - now).total_seconds() <= SLA_WO_DUE_SOON_HOURS * 3600:
                open_state["due_soon"] += 1
            else:
                open_state["on_track"] += 1
            continue
        if st == "cancelled":
            continue
        done = _dt(w.get("nghiem_thu_at") or w.get("completed_at"))
        if not done:
            continue
        k = done.strftime("%Y-%m")
        if k not in mon:
            continue
        if not deadline:
            cls = "no_deadline"
        else:
            cls = "on_time" if done <= deadline else "late"
        mon[k][cls] += 1
        t = w.get("tech_name") or "(Chưa gán)"
        by_tech.setdefault(t, {"on_time": 0, "late": 0, "no_deadline": 0})[cls] += 1
        s = w.get("service_name") or "Khác"
        by_service.setdefault(s, {"on_time": 0, "late": 0, "no_deadline": 0})[cls] += 1
        durations.append(_hours(w.get("created_at"), done))

    on_time = sum(m["on_time"] for m in mon.values())
    late = sum(m["late"] for m in mon.values())
    no_dl = sum(m["no_deadline"] for m in mon.values())
    resch = {k: 0 for k in keys}
    for r in reschedule_rows:
        k = _ym(r.get("rescheduled_at"))
        if k in resch:
            resch[k] += 1
    overdue_list.sort(key=lambda x: -x["late_hours"])

    def ranked(d, limit=10):
        items = sorted(d.items(), key=lambda kv: -(kv[1]["on_time"] + kv[1]["late"] + kv[1]["no_deadline"]))
        return [{"name": n, **v, "pct": _pct(v["on_time"], v["on_time"] + v["late"])} for n, v in items[:limit]]

    return {
        "months": keys,
        "kpi": {
            "done": on_time + late + no_dl,
            "on_time_pct": _pct(on_time, on_time + late),
            "late": late,
            "open_overdue": open_state["overdue"],
            "due_soon": open_state["due_soon"],
            "median_hours": _median(durations),
            "reschedules": sum(resch.values()),
        },
        "on_time_by_month": [mon[k]["on_time"] for k in keys],
        "late_by_month": [mon[k]["late"] for k in keys],
        "no_deadline_by_month": [mon[k]["no_deadline"] for k in keys],
        "pct_by_month": [_pct(mon[k]["on_time"], mon[k]["on_time"] + mon[k]["late"]) for k in keys],
        "reschedules_by_month": [resch[k] for k in keys],
        "open_state": [
            {"key": "overdue", "label": "Quá hạn", "value": open_state["overdue"], "status": "critical"},
            {"key": "due_soon", "label": f"Sắp đến hạn (≤{SLA_WO_DUE_SOON_HOURS}h)", "value": open_state["due_soon"], "status": "warning"},
            {"key": "on_track", "label": "Còn hạn", "value": open_state["on_track"], "status": "good"},
            {"key": "no_deadline", "label": "Chưa đặt hạn", "value": open_state["no_deadline"], "status": "neutral"},
        ],
        "by_tech": ranked(by_tech),
        "by_service": ranked(by_service, 8),
        "overdue_list": overdue_list[:15],
    }
