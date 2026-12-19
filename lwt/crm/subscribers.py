# -*- coding: utf-8 -*-
"""Thuê bao khách hàng (12/2026) — tham khảo màn hình "Thông tin thuê bao" của BCCS.

Mỗi thuê bao = 1 kênh / đường truyền / dịch vụ đang cung cấp cho khách hàng:
  - gắn khách hàng, hợp đồng, địa điểm, WO kinh doanh triển khai, dòng báo giá;
  - dịch vụ, gói cước, tốc độ trong nước / quốc tế, IP tĩnh;
  - hạ tầng: công nghệ, thiết bị đầu nối (OLT / DSLAM / switch), port, VLAN;
  - account đường dây / PPPoE (không lưu mật khẩu);
  - tuyến nhà cung cấp đầu vào (input_subscriptions);
  - cước tháng (trước VAT), VAT, hình thức tính cước — dùng cho kỳ cước (PR sau);
  - trạng thái + lịch sử chặn / mở (subscriber_events).

Thuê bao được tự tạo từ WO kinh doanh đã hoàn tất (account_code của WO) khi mở
danh sách / trang khách hàng — không cần nhập lại dữ liệu cũ.
"""
import datetime
import re

from flask import jsonify, redirect, request, session

STATUS = {
    "pending":    ("Chờ đấu nối", "blue"),
    "active":     ("Đang hoạt động", "green"),
    "blocked_1":  ("Chặn 1 chiều", "amber"),
    "blocked_2":  ("Chặn 2 chiều", "red"),
    "suspended":  ("Tạm ngưng", "gray"),
    "terminated": ("Đã thanh lý", "gray"),
}
# action → (trạng thái đích, nhãn, trạng thái được phép làm)
ACTIONS = {
    "activate":  ("active",     "Đấu nối / kích hoạt", ("pending",)),
    "block_1":   ("blocked_1",  "Chặn 1 chiều",        ("active",)),
    "block_2":   ("blocked_2",  "Chặn 2 chiều",        ("active", "blocked_1")),
    "unblock":   ("active",     "Mở chặn",             ("blocked_1", "blocked_2")),
    "suspend":   ("suspended",  "Tạm ngưng",           ("active", "blocked_1", "blocked_2")),
    "resume":    ("active",     "Khôi phục",           ("suspended",)),
    "terminate": ("terminated", "Thanh lý",            ("pending", "active", "blocked_1", "blocked_2", "suspended")),
}
TECHNOLOGIES = ["GPON", "AON / quang trực tiếp", "Metro Ethernet", "MPLS", "Leased line SDH", "Wireless / vô tuyến", "4G/5G", "Khác"]
BILLING = {"monthly": "Hàng tháng", "prepaid": "Trả trước", "one_time": "Một lần", "free": "Miễn phí"}

EDIT_FIELDS = ("account", "customer_id", "contract_id", "site_id", "service_name", "package_name", "bw_domestic", "bw_intl",
               "static_ip", "technology", "infra_device", "infra_port", "vlan", "pppoe_account", "input_subscription_id",
               "install_address", "tech_contact_name", "tech_contact_phone", "activated_at", "notes", "pop",
               "monthly_fee", "vat_rate", "billing_type", "prepaid_months")
BILLING_FIELDS = ("monthly_fee", "vat_rate", "billing_type", "prepaid_months")
INT_FIELDS = ("customer_id", "contract_id", "site_id", "input_subscription_id", "prepaid_months")

BLOCK_ROLES = ("admin", "director", "accountant", "sales_manager")      # chặn / mở / tạm ngưng
TERMINATE_ROLES = ("admin", "director", "sales_manager")
BILLING_ROLES = ("admin", "director", "accountant", "sales_manager", "sales")
TECH_ROLES = ("noc", "team_leader", "coordinator", "technician")
# Nhóm ô được sửa theo quyền (Cấu hình chung › Phân quyền › Chức năng Thuê bao, lwt/system/permissions.py)
SERVICE_EDIT = ("account", "contract_id", "site_id", "service_name", "package_name", "bw_domestic", "bw_intl",
                "install_address", "activated_at", "notes", "tech_contact_name", "tech_contact_phone")
TECH_EDIT = ("technology", "infra_device", "infra_port", "vlan", "pppoe_account", "pop", "static_ip", "input_subscription_id",
             "tech_contact_name", "tech_contact_phone", "notes")


def ensure(cur):
    cur.execute("""CREATE TABLE IF NOT EXISTS subscribers (
        id INT AUTO_INCREMENT PRIMARY KEY,
        sub_code VARCHAR(30) NOT NULL,
        account VARCHAR(150) DEFAULT NULL,
        customer_id INT NOT NULL,
        contract_id INT DEFAULT NULL,
        site_id INT DEFAULT NULL,
        crm_wo_id INT DEFAULT NULL,
        quote_item_id INT DEFAULT NULL,
        service_name VARCHAR(200) DEFAULT NULL,
        package_name VARCHAR(200) DEFAULT NULL,
        bw_domestic VARCHAR(50) DEFAULT NULL,
        bw_intl VARCHAR(50) DEFAULT NULL,
        static_ip VARCHAR(255) DEFAULT NULL,
        technology VARCHAR(50) DEFAULT NULL,
        infra_device VARCHAR(150) DEFAULT NULL,
        infra_port VARCHAR(50) DEFAULT NULL,
        vlan VARCHAR(50) DEFAULT NULL,
        pppoe_account VARCHAR(100) DEFAULT NULL,
        input_subscription_id INT DEFAULT NULL,
        install_address VARCHAR(500) DEFAULT NULL,
        tech_contact_name VARCHAR(150) DEFAULT NULL,
        tech_contact_phone VARCHAR(50) DEFAULT NULL,
        monthly_fee DECIMAL(15,2) NOT NULL DEFAULT 0,
        vat_rate DECIMAL(5,2) NOT NULL DEFAULT 10,
        billing_type VARCHAR(20) NOT NULL DEFAULT 'monthly',
        prepaid_months INT DEFAULT NULL,
        activated_at DATE DEFAULT NULL,
        terminated_at DATE DEFAULT NULL,
        status VARCHAR(20) NOT NULL DEFAULT 'active',
        status_changed_at DATETIME DEFAULT NULL,
        notes TEXT DEFAULT NULL,
        created_by INT DEFAULT NULL,
        created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        UNIQUE KEY uq_sub_code (sub_code),
        UNIQUE KEY uq_sub_crm_wo (crm_wo_id),
        KEY idx_sub_customer (customer_id),
        KEY idx_sub_contract (contract_id),
        KEY idx_sub_account (account)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
    cur.execute("SHOW COLUMNS FROM subscribers LIKE 'pop'")
    if not cur.fetchone():
        cur.execute("ALTER TABLE subscribers ADD COLUMN pop VARCHAR(100) DEFAULT NULL COMMENT 'POP / điểm tập trung' AFTER infra_port")
    cur.execute("SHOW COLUMNS FROM crm_work_orders LIKE 'has_equipment'")
    if not cur.fetchone():
        cur.execute("ALTER TABLE crm_work_orders ADD COLUMN has_equipment TINYINT(1) DEFAULT NULL COMMENT '1 có thiết bị lắp đặt, 0 chỉ đấu nối dịch vụ'")
    cur.execute("SHOW COLUMNS FROM subscribers LIKE 'contract_item_id'")
    if not cur.fetchone():
        cur.execute("ALTER TABLE subscribers ADD COLUMN contract_item_id INT DEFAULT NULL COMMENT 'Dòng bảng giá hợp đồng (contract_pricing_items.id)' AFTER quote_item_id")
    cur.execute("""CREATE TABLE IF NOT EXISTS subscriber_events (
        id INT AUTO_INCREMENT PRIMARY KEY,
        subscriber_id INT NOT NULL,
        action VARCHAR(20) NOT NULL,
        from_status VARCHAR(20) DEFAULT NULL,
        to_status VARCHAR(20) DEFAULT NULL,
        reason VARCHAR(500) DEFAULT NULL,
        detail TEXT DEFAULT NULL,
        user_id INT DEFAULT NULL,
        created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
        KEY idx_se_sub (subscriber_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")


CODE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/\-]{1,29}$")


def check_code(cur, code, exclude_id=None):
    """Mã thuê bao tự khai báo: 2–30 ký tự chữ, số, . _ / -; không trùng (không phân biệt hoa thường). Trả về lỗi | None."""
    if not CODE_RE.match(code or ""):
        return "Mã thuê bao 2–30 ký tự, chỉ gồm chữ không dấu, số và . _ / - (VD: HCM-LL-0012, FTTH/ABC/01)"
    q, a = "SELECT id FROM subscribers WHERE UPPER(sub_code)=UPPER(%s)", [code]
    if exclude_id: q += " AND id<>%s"; a.append(exclude_id)
    cur.execute(q, a)
    return ("Mã thuê bao %s đã được dùng cho thuê bao khác" % code) if cur.fetchone() else None


def next_code(cur):
    y = datetime.date.today().year
    cur.execute("SELECT sub_code FROM subscribers WHERE sub_code LIKE %s ORDER BY id DESC LIMIT 1", (f"TB-{y}-%",))
    r = cur.fetchone()
    n = int(r["sub_code"].rsplit("-", 1)[1]) + 1 if r and re.match(r"TB-\d{4}-\d+$", r["sub_code"]) else 1
    while True:
        code = f"TB-{y}-{n:05d}"
        cur.execute("SELECT 1 FROM subscribers WHERE sub_code=%s", (code,))
        if not cur.fetchone(): return code
        n += 1


# WO kinh doanh được tạo thuê bao khi:
#   - WO kỹ thuật đi kèm đã NGHIỆM THU (work_orders.nghiem_thu_at) và không phải Khảo sát / Xử lý sự cố;
#   - dịch vụ tính cước HÀNG THÁNG (quotation_items.billing_type = monthly; WO không gắn dòng báo giá
#     thì vẫn tạo, cước tháng = 0 để kế toán điền).
# Ngày đấu nối = ngày nghiệm thu.
NON_SERVICE_CODES = ("khaosat", "suco")
QUALIFY_SQL = """FROM crm_work_orders w
        JOIN work_orders wo ON (wo.id=w.wms_wo_id OR wo.crm_wo_id=w.id)
        JOIN service_types stp ON wo.service_type_id=stp.id
        LEFT JOIN quotation_items qi ON w.quote_item_id=qi.id
        WHERE wo.nghiem_thu_at IS NOT NULL
          AND stp.code NOT IN ('khaosat','suco')
          AND COALESCE(w.service_type,'') NOT LIKE '%%hảo sát%%' AND COALESCE(w.service_type,'') NOT LIKE '%%hao sat%%'
          AND COALESCE(qi.billing_type,'monthly')='monthly'"""


def sync_from_crm_wos(cur, customer_id=None, user_id=None):
    """Tạo thuê bao cho WO kinh doanh đủ điều kiện (xem QUALIFY_SQL) chưa có thuê bao. Trả về số thuê bao tạo mới."""
    sql = f"""SELECT w.id, MIN(wo.nghiem_thu_at) AS accepted_at
        {QUALIFY_SQL} AND NOT EXISTS (SELECT 1 FROM subscribers s WHERE s.crm_wo_id=w.id)"""
    args = []
    if customer_id:
        sql += " AND w.customer_id=%s"; args.append(customer_id)
    cur.execute(sql + " GROUP BY w.id ORDER BY accepted_at, w.id LIMIT 500", args)
    todo = {r["id"]: r["accepted_at"] for r in cur.fetchall()}
    activate_pending(cur, customer_id=customer_id, user_id=user_id)
    if not todo: return 0
    cur.execute(f"""SELECT w.id, w.customer_id, w.contract_id, w.site_id, w.quote_item_id, w.account_code, w.account_name,
            w.service_type, w.install_address,
            qi.service_name, qi.leasedline_bw_domestic, qi.leasedline_bw_intl, qi.leasedline_install_address,
            qi.point_b, qi.unit_price, qi.quantity, qi.discount_pct, qi.vat_rate,
            st.address AS site_address, st.contact_name, st.contact_phone
        FROM crm_work_orders w
        LEFT JOIN quotation_items qi ON w.quote_item_id=qi.id
        LEFT JOIN customer_sites st ON w.site_id=st.id
        WHERE w.id IN ({','.join(['%s'] * len(todo))})""", list(todo))
    n = 0
    for w in cur.fetchall():
        fee = 0
        if w.get("unit_price") is not None:
            fee = float(w["unit_price"] or 0) * float(w["quantity"] or 1) * (1 - float(w["discount_pct"] or 0) / 100)
        acc = todo[w["id"]]
        code = next_code(cur)
        cur.execute("""INSERT IGNORE INTO subscribers (sub_code, account, customer_id, contract_id, site_id, crm_wo_id, quote_item_id,
                service_name, bw_domestic, bw_intl, install_address, tech_contact_name, tech_contact_phone,
                monthly_fee, vat_rate, billing_type, activated_at, status, status_changed_at, created_by)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'monthly',%s,'active',NOW(),%s)""",
            (code, w.get("account_code") or w.get("account_name"), w["customer_id"], w.get("contract_id"), w.get("site_id"),
             w["id"], w.get("quote_item_id"), w.get("service_name") or w.get("service_type"),
             w.get("leasedline_bw_domestic"), w.get("leasedline_bw_intl"),
             w.get("leasedline_install_address") or w.get("point_b") or w.get("install_address") or w.get("site_address"),
             w.get("contact_name"), w.get("contact_phone"), round(fee, 2),
             w.get("vat_rate") if w.get("vat_rate") is not None else 10, acc.date() if acc else None, user_id))
        if cur.rowcount:
            cur.execute("SELECT id FROM subscribers WHERE crm_wo_id=%s", (w["id"],))
            sid = cur.fetchone()["id"]
            cur.execute("""INSERT INTO subscriber_events (subscriber_id, action, to_status, reason, user_id)
                VALUES (%s,'create','active','Tạo tự động khi dịch vụ nghiệm thu (ngày đấu nối = ngày nghiệm thu)',%s)""", (sid, user_id))
            n += 1
            if not w.get("quote_item_id"):
                try: fill_from_contract(cur, sid, user_id=user_id)
                except Exception: pass
    return n


def activate_pending(cur, crm_wo_id=None, customer_id=None, user_id=None):
    """Thuê bao Kinh doanh khai báo trước (Chờ đấu nối) → Đang hoạt động khi WO kỹ thuật của dịch vụ được nghiệm thu.
    Ngày đấu nối = ngày nghiệm thu. Không áp dụng WO khảo sát / sự cố."""
    q = """SELECT s.id, MIN(wo.nghiem_thu_at) AS acc FROM subscribers s
        JOIN crm_work_orders w ON s.crm_wo_id=w.id
        JOIN work_orders wo ON (wo.id=w.wms_wo_id OR wo.crm_wo_id=w.id)
        JOIN service_types stp ON wo.service_type_id=stp.id
        WHERE s.status='pending' AND wo.nghiem_thu_at IS NOT NULL AND stp.code NOT IN ('khaosat','suco')"""
    a = []
    if crm_wo_id: q += " AND s.crm_wo_id=%s"; a.append(crm_wo_id)
    if customer_id: q += " AND s.customer_id=%s"; a.append(customer_id)
    cur.execute(q + " GROUP BY s.id", a)
    rows = cur.fetchall()
    for r in rows:
        cur.execute("""UPDATE subscribers SET status='active', status_changed_at=NOW(), activated_at=COALESCE(activated_at,%s)
            WHERE id=%s AND status='pending'""", (r["acc"].date() if r["acc"] else datetime.date.today(), r["id"]))
        cur.execute("""INSERT INTO subscriber_events (subscriber_id, action, from_status, to_status, reason, user_id)
            VALUES (%s,'activate','pending','active','Đấu nối: WO kỹ thuật đã nghiệm thu (ngày đấu nối = ngày nghiệm thu)',%s)""", (r["id"], user_id))
    return len(rows)


def cleanup_unqualified(cur):
    """Sửa dữ liệu tạo theo quy tắc cũ (12/2026: tạo từ mọi WO kinh doanh hoàn tất, kể cả Khảo sát):
    - Xóa thuê bao tự tạo từ WO không đủ điều kiện (khảo sát, chưa nghiệm thu, không tính cước tháng)
      nếu chưa có cước đã xác nhận; xóa luôn cước nháp của chúng.
    - Thuê bao tự tạo chưa ai sửa và chưa có cước xác nhận: ngày đấu nối = ngày nghiệm thu.
    Trả về (số xóa, số sửa ngày)."""
    cur.execute(f"SELECT w.id, MIN(wo.nghiem_thu_at) AS accepted_at {QUALIFY_SQL} GROUP BY w.id")
    ok = {r["id"]: r["accepted_at"] for r in cur.fetchall()}
    cur.execute("""SELECT s.id, s.crm_wo_id, s.activated_at,
            EXISTS(SELECT 1 FROM sub_charges ch WHERE ch.subscriber_id=s.id AND ch.status='confirmed') AS billed,
            EXISTS(SELECT 1 FROM subscriber_events e WHERE e.subscriber_id=s.id AND e.action<>'create') AS touched
        FROM subscribers s
        WHERE s.crm_wo_id IS NOT NULL
          AND EXISTS(SELECT 1 FROM subscriber_events e WHERE e.subscriber_id=s.id AND e.action='create' AND e.reason LIKE 'Tạo tự động%%')""")
    removed = fixed = 0
    for s in cur.fetchall():
        if s["billed"]: continue
        if s["crm_wo_id"] not in ok:
            cur.execute("DELETE FROM sub_charges WHERE subscriber_id=%s AND status='draft'", (s["id"],))
            cur.execute("DELETE FROM subscriber_events WHERE subscriber_id=%s", (s["id"],))
            cur.execute("DELETE FROM subscribers WHERE id=%s", (s["id"],))
            removed += 1
        elif not s["touched"] and ok[s["crm_wo_id"]] and s["activated_at"] != ok[s["crm_wo_id"]].date():
            cur.execute("UPDATE subscribers SET activated_at=%s WHERE id=%s", (ok[s["crm_wo_id"]].date(), s["id"]))
            fixed += 1
    return removed, fixed


# ── Thông tin dịch vụ & cước lấy từ bảng giá hợp đồng (12/2026) ──
# WO kinh doanh thường chỉ gắn hợp đồng, không chọn "Dịch vụ triển khai" (dòng báo giá) → thuê bao trống
# gói cước / tốc độ / cước tháng. Nay lấy từ dòng cước tháng / trả trước của hợp đồng (gồm phụ lục kèm
# và phụ lục đã ký): dòng chọn trên WO KD / thuê bao, hoặc tự lấy khi hợp đồng chỉ có 1 dòng như vậy.
COMMERCIAL_FIELDS = ("package_name", "bw_domestic", "bw_intl", "monthly_fee", "billing_type", "prepaid_months", "install_address")
TECH_PARAM_FIELDS = ("technology", "pop", "infra_device", "infra_port", "vlan", "static_ip", "pppoe_account")


def contract_lines(cur, contract_id):
    """Dòng cước tháng / trả trước của hợp đồng + phụ lục kèm + phụ lục đã ký."""
    if not contract_id: return []
    cur.execute("SHOW COLUMNS FROM contracts LIKE 'bundled'")
    b = "c.bundled=1 OR " if cur.fetchall() else ""
    cur.execute(f"""SELECT p.id, p.contract_id, c.contract_no, c.addendum_no, p.section, p.item_name, p.bandwidth,
            p.qty_channel, p.unit_price, p.amount, p.months, p.point_a, p.point_b, p.site_address
        FROM contract_pricing_items p JOIN contracts c ON p.contract_id=c.id
        WHERE (c.id=%s OR (c.parent_contract_id=%s AND ({b}c.status IN ('active','expired'))))
          AND p.section IN ('monthly','prepaid')
        ORDER BY c.id, p.sort_order, p.id""", (contract_id, contract_id))
    return cur.fetchall()


def _bw_split(text):
    import re as _re
    t = (text or "").strip()
    if not t: return None, None
    d = _re.search(r"(?:Trong nước|Domestic)\s*:\s*([^/;\n]+)", t, _re.I)
    i = _re.search(r"(?:Quốc tế|International)\s*:\s*([^/;\n]+)", t, _re.I)
    if d or i:
        return (d.group(1).strip()[:50] if d else None), (i.group(1).strip()[:50] if i else None)
    return t[:50], None


def line_fields(p):
    """Dòng bảng giá hợp đồng → các ô thuê bao (cước tháng chưa VAT)."""
    amount = float(p.get("amount") or 0) or float(p.get("unit_price") or 0) * float(p.get("qty_channel") or 1)
    prepaid = p.get("section") == "prepaid"
    months = int(p.get("months") or 0) or (12 if prepaid else None)   # goi chu ky: chua ghi so thang = nam
    dom, intl = _bw_split(p.get("bandwidth"))
    return {
        "package_name": (p.get("item_name") or "")[:200] or None,
        "bw_domestic": dom, "bw_intl": intl,
        "monthly_fee": round(amount / months, 2) if prepaid and months else round(amount, 2),
        "billing_type": "prepaid" if prepaid else "monthly",
        "prepaid_months": months if prepaid else None,
        "install_address": ((p.get("point_b") or p.get("point_a") or p.get("site_address") or "")[:500]) or None,
    }


def line_label(p):
    f = line_fields(p)
    pl = ("PL" + p["addendum_no"] + " · ") if p.get("addendum_no") else ""
    bw = " · ".join(x for x in (f["bw_domestic"], ("QT " + f["bw_intl"]) if f["bw_intl"] else None) if x)
    fee = f"{f['monthly_fee']:,.0f} đ/tháng".replace(",", ".")
    return f"{pl}{p.get('item_name') or 'Dịch vụ'}" + (f" ({bw})" if bw else "") + f" — {fee}" + \
        (f" · {f['install_address'][:50]}" if f["install_address"] else "")


def fill_from_contract(cur, sid, line_id=None, overwrite=False, user_id=None):
    """Điền gói cước / tốc độ / cước tháng / địa chỉ của thuê bao từ dòng bảng giá hợp đồng.
    line_id rỗng: dùng dòng đã lưu trên thuê bao, không có thì chỉ tự lấy khi HĐ có đúng 1 dòng.
    overwrite=False: chỉ điền ô đang trống (cước tháng = 0 coi là trống). Trả về danh sách ô đã đổi."""
    cur.execute("SELECT * FROM subscribers WHERE id=%s", (sid,))
    s = cur.fetchone()
    if not s or not s.get("contract_id"): return []
    lines = contract_lines(cur, s["contract_id"])
    want = line_id or s.get("contract_item_id")
    p = next((x for x in lines if want and int(x["id"]) == int(want)), None)
    if not p:
        if want and line_id: raise ValueError("Dòng dịch vụ không thuộc hợp đồng của thuê bao")
        if len(lines) != 1: return []
        p = lines[0]
    f = line_fields(p)
    sets, vals, changed = [], [], []
    for k in COMMERCIAL_FIELDS:
        v = f.get(k)
        if v in (None, ""): continue
        cur_v = s.get(k)
        empty = cur_v in (None, "") or (k == "monthly_fee" and not float(cur_v or 0)) or (k == "billing_type" and not overwrite)
        if (overwrite or empty) and str(cur_v) != str(v):
            sets.append(f"{k}=%s"); vals.append(v); changed.append(k)
    if s.get("contract_item_id") != p["id"]:
        sets.append("contract_item_id=%s"); vals.append(p["id"])
    if sets:
        cur.execute(f"UPDATE subscribers SET {', '.join(sets)} WHERE id=%s", vals + [sid])
    if changed:
        cur.execute("""INSERT INTO subscriber_events (subscriber_id, action, from_status, to_status, reason, detail, user_id)
            VALUES (%s,'update',%s,%s,'Lấy thông tin dịch vụ & cước từ hợp đồng',%s,%s)""",
                    (sid, s["status"], s["status"], line_label(p) + " → " + ", ".join(changed), user_id))
    return changed


def set_tech_params(cur, code, params, user_id=None, reason=None):
    """Ghi thông số kỹ thuật (công nghệ, POP, thiết bị kết cuối, port, VLAN, IP, PPPoE) — chỉ ô có giá trị."""
    if not code or not isinstance(params, dict): return []
    vals = {k: str(params.get(k) or "").strip() for k in TECH_PARAM_FIELDS}
    vals = {k: v for k, v in vals.items() if v}
    if not vals: return []
    cur.execute("SELECT id, status FROM subscribers WHERE sub_code=%s", (code,))
    s = cur.fetchone()
    if not s: return []
    lim = {"technology": 50, "pop": 100, "infra_device": 150, "infra_port": 50, "vlan": 50, "static_ip": 255, "pppoe_account": 100}
    cur.execute("UPDATE subscribers SET " + ", ".join(f"{k}=%s" for k in vals) + " WHERE id=%s",
                [v[:lim[k]] for k, v in vals.items()] + [s["id"]])
    cur.execute("""INSERT INTO subscriber_events (subscriber_id, action, from_status, to_status, reason, detail, user_id)
        VALUES (%s,'update',%s,%s,%s,%s,%s)""", (s["id"], s["status"], s["status"], (reason or "Cập nhật thông số kỹ thuật")[:250],
                                              "; ".join(f"{k}: {v}" for k, v in vals.items())[:5000], user_id))
    return list(vals)


def init(app, ctx):
    H = ctx.__getitem__

    def db():
        c = H("get_db")(); return c, c.cursor(dictionary=True)

    _ready = {"ok": False}

    def ready(cur):
        if not _ready["ok"]:
            ensure(cur); _ready["ok"] = True

    _cleaned = {"ok": False}

    def cleanup_once(cur):
        """Dọn thuê bao tạo theo quy tắc cũ — 1 lần / tiến trình (người gọi commit)."""
        if _cleaned["ok"]: return
        from lwt.crm import billing as _b
        _b.ensure(cur)
        removed, fixed = cleanup_unqualified(cur)
        _cleaned["ok"] = True
        if removed or fixed:
            try: H("log_action")(f"Dọn thuê bao: xóa {removed} thuê bao không đủ điều kiện, sửa ngày đấu nối {fixed}")
            except Exception: pass

    def cleanup_now(cur):
        from lwt.crm import billing as _b
        _b.ensure(cur)
        return cleanup_unqualified(cur)

    ctx["subscribers_cleanup"] = cleanup_now

    ctx["subscribers_ensure"] = lambda cur: ready(cur)

    def role():
        return H("get_role")()

    def P(func):
        """Quyền chức năng Thuê bao (Cấu hình chung › Phân quyền); chưa nạp module phân quyền thì theo mặc định cũ."""
        if not H("logged_in")(): return False
        f = ctx.get("sub_can")
        if f: return f(func)
        r = role()
        if r == "admin": return True
        if func == "sub_view": return H("has_module")("crm") or H("has_module")("ticket") or r in TECH_ROLES + ("rma",)
        if H("is_readonly")(): return False
        return r in {"sub_create": ("director", "sales_manager", "sales"), "sub_edit": ("director", "sales_manager", "sales"),
                     "sub_billing": BILLING_ROLES, "sub_tech": TECH_ROLES, "sub_block": BLOCK_ROLES,
                     "sub_terminate": TERMINATE_ROLES}.get(func, ())

    def can_view():
        """Xem / tra cứu thuê bao (mặc định: Kinh doanh, CSKH, Kỹ thuật, RMA, Kế toán)."""
        return P("sub_view")

    def can_edit():
        """Có ít nhất một quyền sửa thuê bao."""
        return can_view() and any(P(f) for f in ("sub_edit", "sub_billing", "sub_tech", "sub_create"))

    def editable_fields():
        out = set()
        if P("sub_edit"): out |= set(SERVICE_EDIT)
        if P("sub_tech"): out |= set(TECH_EDIT)
        if P("sub_billing"): out |= set(BILLING_FIELDS)
        return out

    def own_ok(cur, customer_id):
        """Sales chỉ xem / sửa thuê bao của khách hàng mình phụ trách."""
        if role() != "sales": return True
        cur.execute("SELECT sales_user_id, backup_sales_user_id FROM customers WHERE id=%s", (customer_id,))
        c = cur.fetchone()
        return bool(c) and session.get("user_id") in (c["sales_user_id"], c["backup_sales_user_id"])

    def status_label(s):
        return STATUS.get(s, (s or "—", "gray"))

    def _load(cur, sid):
        cur.execute("""SELECT s.*, c.name AS customer_name, c.code AS customer_code, c.sales_user_id,
                ct.contract_no, ct.status AS contract_status, ct.start_date AS contract_start, ct.payment_cycle,
                st.site_name, st.site_code, st.address AS site_address,
                w.wo_code AS crm_wo_code, w.wms_wo_id,
                isub.contract_no AS input_contract_no, sp.name AS input_supplier, ip.name AS input_product,
                uc.full_name AS creator_name
            FROM subscribers s JOIN customers c ON s.customer_id=c.id
            LEFT JOIN contracts ct ON s.contract_id=ct.id
            LEFT JOIN customer_sites st ON s.site_id=st.id
            LEFT JOIN crm_work_orders w ON s.crm_wo_id=w.id
            LEFT JOIN input_subscriptions isub ON s.input_subscription_id=isub.id
            LEFT JOIN suppliers sp ON isub.supplier_id=sp.id
            LEFT JOIN products ip ON isub.product_id=ip.id
            LEFT JOIN users uc ON s.created_by=uc.id
            WHERE s.id=%s""", (sid,))
        return cur.fetchone()

    def customer_subscribers(cur, customer_id):
        ready(cur)
        cleanup_once(cur)
        sync_from_crm_wos(cur, customer_id, session.get("user_id"))
        cur.execute("""SELECT s.*, ct.contract_no FROM subscribers s LEFT JOIN contracts ct ON s.contract_id=ct.id
            WHERE s.customer_id=%s ORDER BY s.status='terminated', s.activated_at DESC, s.id DESC""", (customer_id,))
        return cur.fetchall()

    ctx["customer_subscribers"] = customer_subscribers
    ctx["SUB_STATUS"] = STATUS

    def contract_subscribers(cur, contract_id):
        ready(cur)
        cur.execute("""SELECT s.* FROM subscribers s WHERE s.contract_id=%s
            ORDER BY s.status='terminated', s.id""", (contract_id,))
        return cur.fetchall()

    ctx["contract_subscribers"] = contract_subscribers

    # ── Mã thuê bao khi nghiệm thu / lắp thiết bị (12/2026) ─────────────────────────────────────────
    # Mỗi dịch vụ của khách hàng = 1 thuê bao (mã TB-năm-số do hệ thống cấp). Khi nghiệm thu WO kỹ thuật,
    # điều chuyển serial, hoàn tất sự cố có lắp thiết bị: KTV CHỌN thuê bao trong danh sách thuê bao của khách
    # hàng (không gõ tay tự do); WO triển khai dịch vụ tính cước tháng chưa có thuê bao → "Tự cấp mã mới khi
    # nghiệm thu". Thuê bao đã chọn lưu ở work_orders.subscriber_code để bước điều chuyển sau dùng lại.
    AUTO = "__auto__"
    NEW = "__new__:"   # "__new__:<mã>" = khai báo mã thuê bao mới cho dịch vụ của WO

    def create_for_wo(cur, w, code, user_id, status="active", activated="today", reason=None, extra=None):
        """Tạo thuê bao cho dịch vụ của WO với mã người dùng khai báo (thông tin dịch vụ lấy từ WO KD / báo giá nếu có)."""
        info = {}
        if w["crm_wo_id"]:
            cur.execute("""SELECT w.contract_id, w.site_id, w.quote_item_id, w.account_code, w.account_name, w.service_type, w.install_address,
                    qi.service_name, qi.leasedline_bw_domestic, qi.leasedline_bw_intl, qi.leasedline_install_address, qi.point_b,
                    qi.unit_price, qi.quantity, qi.discount_pct, qi.vat_rate, COALESCE(qi.billing_type,'monthly') AS billing_type,
                    st.address AS site_address, st.contact_name, st.contact_phone
                FROM crm_work_orders w LEFT JOIN quotation_items qi ON w.quote_item_id=qi.id
                LEFT JOIN customer_sites st ON w.site_id=st.id WHERE w.id=%s""", (w["crm_wo_id"],))
            info = cur.fetchone() or {}
        elif w.get("id"):
            cur.execute("SELECT wo.address, st.name AS st_name FROM work_orders wo JOIN service_types st ON wo.service_type_id=st.id WHERE wo.id=%s", (w["id"],))
            r = cur.fetchone() or {}
            info = {"install_address": r.get("address"), "service_type": r.get("st_name")}
        fee = 0
        if info.get("unit_price") is not None:
            fee = float(info["unit_price"] or 0) * float(info.get("quantity") or 1) * (1 - float(info.get("discount_pct") or 0) / 100)
        bt = info.get("billing_type") or "monthly"
        if bt not in BILLING: bt = "monthly"
        ex = extra or {}
        cur.execute("""INSERT INTO subscribers (sub_code, account, pppoe_account, customer_id, contract_id, site_id, crm_wo_id, quote_item_id,
                service_name, bw_domestic, bw_intl, install_address, tech_contact_name, tech_contact_phone,
                monthly_fee, vat_rate, billing_type, activated_at, status, status_changed_at, created_by)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,NOW(),%s)""",
            (code, ex.get("account") or info.get("account_code") or info.get("account_name"), ex.get("pppoe_account"),
             w["customer_id"], info.get("contract_id"), info.get("site_id"),
             w["crm_wo_id"], info.get("quote_item_id"), info.get("service_name") or info.get("service_type") or w.get("crm_service_type"),
             info.get("leasedline_bw_domestic"), info.get("leasedline_bw_intl"),
             info.get("leasedline_install_address") or info.get("point_b") or info.get("install_address") or info.get("site_address"),
             info.get("contact_name"), info.get("contact_phone"), round(fee, 2),
             info.get("vat_rate") if info.get("vat_rate") is not None else 10, bt,
             datetime.date.today() if activated == "today" else activated, status, user_id))
        sid = cur.lastrowid
        cur.execute("""INSERT INTO subscriber_events (subscriber_id, action, to_status, reason, user_id)
            VALUES (%s,'create',%s,%s,%s)""", (sid, status, reason or ("Khai báo mã thuê bao khi nghiệm thu / lắp thiết bị (WO #%s)" % w["id"]), user_id))
        if not info.get("quote_item_id") or ex.get("contract_item_id"):
            # WO KD không chọn dòng báo giá → gói cước / tốc độ / cước tháng lấy từ dòng bảng giá hợp đồng
            fill_from_contract(cur, sid, line_id=ex.get("contract_item_id"), overwrite=bool(ex.get("contract_item_id")), user_id=user_id)
        return code
    _wo_col = {"ok": False}

    def _ensure_wo_col(cur):
        if _wo_col["ok"]: return
        ready(cur)
        cur.execute("SHOW COLUMNS FROM work_orders LIKE 'subscriber_code'")
        if not cur.fetchone():
            cur.execute("ALTER TABLE work_orders ADD COLUMN subscriber_code VARCHAR(30) DEFAULT NULL COMMENT 'Mã thuê bao (subscribers.sub_code)'")
        _wo_col["ok"] = True

    def _wo_ctx(cur, wo_id):
        _ensure_wo_col(cur)
        cur.execute("""SELECT wo.id, wo.crm_wo_id, wo.subscriber_code, wo.nghiem_thu_at, stp.code AS svc_code,
                COALESCE(cw.customer_id, t.customer_id) AS customer_id, cw.service_type AS crm_service_type, cw.wo_code AS crm_wo_code,
                cw.has_equipment, (SELECT u.warehouse_id FROM users u WHERE u.id=wo.technician_user_id) AS ktv_warehouse_id,
                COALESCE(qi.billing_type,'monthly') AS billing_type, qi.service_name
            FROM work_orders wo JOIN service_types stp ON wo.service_type_id=stp.id
            LEFT JOIN crm_work_orders cw ON wo.crm_wo_id=cw.id
            LEFT JOIN quotation_items qi ON cw.quote_item_id=qi.id
            LEFT JOIN tickets t ON wo.ticket_id=t.id
            WHERE wo.id=%s""", (wo_id,))
        return cur.fetchone()

    def wo_subscriber_options(cur, wo_id):
        w = _wo_ctx(cur, wo_id)
        if not w: return None
        own = None
        if w["crm_wo_id"]:
            cur.execute("SELECT sub_code FROM subscribers WHERE crm_wo_id=%s", (w["crm_wo_id"],))
            r = cur.fetchone(); own = r["sub_code"] if r else None
        st = (w.get("crm_service_type") or "").lower()
        # Dịch vụ triển khai từ WO kinh doanh (không phải khảo sát / sự cố / bán thiết bị thu 1 lần): BẮT BUỘC có mã thuê bao
        # do Kinh doanh khai báo trước — Kỹ thuật chỉ chọn đúng mã đó, không tự cấp / tự đặt mã (12/2026).
        required = bool(w["crm_wo_id"] and w["svc_code"] not in NON_SERVICE_CODES and w["billing_type"] in ("monthly", "prepaid")
                        and "hảo sát" not in st and "hao sat" not in st)
        can_auto = False
        items = []
        if w["customer_id"]:
            cur.execute("""SELECT s.sub_code, s.account, s.service_name, s.bw_domestic, s.install_address, s.status, ct.contract_no,
                    s.technology, s.pop, s.infra_device, s.infra_port, s.vlan, s.static_ip, s.pppoe_account
                FROM subscribers s LEFT JOIN contracts ct ON s.contract_id=ct.id
                WHERE s.customer_id=%s AND s.status<>'terminated' ORDER BY s.sub_code=%s DESC, s.id DESC""", (w["customer_id"], own or ""))
            items = cur.fetchall()
        return {"customer_id": w["customer_id"], "own": own, "current": w["subscriber_code"] or own,
                "can_auto": can_auto, "can_new": bool(w["customer_id"] and not own and P("sub_create")),
                "required": required, "missing": bool(required and not own), "crm_wo_code": w.get("crm_wo_code"),
                "has_equipment": w.get("has_equipment"), "ktv_warehouse_id": w.get("ktv_warehouse_id"), "auto_label": (w.get("service_name") or w.get("crm_service_type") or "dịch vụ của WO này"),
                "items": [dict(code=i["sub_code"], account=i["account"] or "", service=i["service_name"] or "",
                               bw=i["bw_domestic"] or "", address=i["install_address"] or "", status=i["status"],
                               status_label=status_label(i["status"])[0], contract=i["contract_no"] or "",
                               tech={k: i.get(k) or "" for k in TECH_PARAM_FIELDS}) for i in items],
                "technologies": TECHNOLOGIES}

    def resolve_wo_subscriber(cur, wo_id, value, user_id=None):
        """Chuẩn hóa mã thuê bao gửi lên cho WO → (sub_code | None, lỗi | None).
        '' = không gắn; '__auto__' = tự cấp (WO phải đã ghi nghiem_thu_at trong cùng giao dịch);
        còn lại phải là mã TB / account / PPPoE của một thuê bao (cùng khách hàng nếu WO gắn khách hàng)."""
        v = (value or "").strip()
        if not v: return None, None
        w = _wo_ctx(cur, wo_id)
        if not w: return None, "Không tìm thấy WO"
        if v.startswith(NEW) and not P("sub_create"):
            return None, "Mã thuê bao do Kinh doanh khai báo trên WO kinh doanh — Kỹ thuật không tự tạo mã thuê bao"
        if v.startswith(NEW):
            code = v[len(NEW):].strip()
            if not w["customer_id"]:
                return None, "WO này không gắn khách hàng nên không khai báo thuê bao mới được"
            cur.execute("SELECT sub_code, customer_id FROM subscribers WHERE UPPER(sub_code)=UPPER(%s)", (code,))
            ex = cur.fetchone()
            if ex and ex["customer_id"] == w["customer_id"]:
                return ex["sub_code"], None          # đã có (vd khai cùng mã cho 2 thiết bị) → dùng luôn
            err = check_code(cur, code)
            if err: return None, err
            if w["crm_wo_id"]:
                cur.execute("SELECT sub_code FROM subscribers WHERE crm_wo_id=%s", (w["crm_wo_id"],))
                r = cur.fetchone()
                if r: return None, "Dịch vụ của WO này đã có thuê bao %s — chọn trong danh sách (đổi mã ở trang thuê bao nếu cần)" % r["sub_code"]
            return create_for_wo(cur, w, code, user_id), None
        if v == AUTO:
            opt = wo_subscriber_options(cur, wo_id)
            if opt["own"]: return opt["own"], None
            if opt["required"]:
                return None, "Dịch vụ chưa có mã thuê bao — Kinh doanh phải khai báo mã trên WO kinh doanh trước khi nghiệm thu"
            if not opt["can_auto"]:
                return None, "WO này không tự cấp mã thuê bao được (không phải dịch vụ tính cước tháng / không gắn WO kinh doanh) — chọn thuê bao có sẵn hoặc để trống"
            sync_from_crm_wos(cur, w["customer_id"], user_id)
            cur.execute("SELECT sub_code FROM subscribers WHERE crm_wo_id=%s", (w["crm_wo_id"],))
            r = cur.fetchone()
            return (r["sub_code"], None) if r else (None, "Chưa cấp được mã thuê bao cho dịch vụ này — liên hệ Kinh doanh / Kế toán")
        q = """SELECT sub_code, customer_id, status FROM subscribers
            WHERE (UPPER(sub_code)=UPPER(%s) OR UPPER(account)=UPPER(%s) OR UPPER(pppoe_account)=UPPER(%s))"""
        a = [v, v, v]
        if w["customer_id"]:
            q += " AND customer_id=%s"; a.append(w["customer_id"])
        cur.execute(q + " ORDER BY status='terminated', id DESC LIMIT 1", a)
        r = cur.fetchone()
        if not r:
            return None, ("Mã thuê bao “%s” không có trong danh sách thuê bao của khách hàng — chọn trong danh sách, "
                          "hoặc nhờ Kinh doanh tạo thuê bao (Thuê bao & cước › Thuê bao) rồi thử lại" % v)
        if r["status"] == "terminated":
            return None, "Thuê bao %s đã thanh lý — chọn thuê bao khác" % r["sub_code"]
        return r["sub_code"], None

    def wo_subscriber_required_error(cur, wo_id, code):
        """Nghiệm thu WO triển khai dịch vụ: phải có thuê bao Kinh doanh đã khai báo cho dịch vụ và chọn đúng mã đó."""
        o = wo_subscriber_options(cur, wo_id)
        if not o or not o["required"]: return None
        if not o["own"]:
            return ("Dịch vụ của WO kinh doanh %s chưa có mã thuê bao — Kinh doanh phụ trách phải khai báo mã thuê bao "
                    "trên WO kinh doanh trước, sau đó mới nghiệm thu được" % (o.get("crm_wo_code") or ""))
        if (code or "") != o["own"]:
            return "Phải chọn đúng thuê bao %s của dịch vụ này khi nghiệm thu" % o["own"]
        return None

    def remember_wo_subscriber(cur, wo_id, code, tech=None, user_id=None):
        """Lưu mã thuê bao trên WO; tech = thông số kỹ thuật KTV nhập khi nghiệm thu → ghi vào thuê bao."""
        _ensure_wo_col(cur)
        if code: cur.execute("UPDATE work_orders SET subscriber_code=%s WHERE id=%s", (code, wo_id))
        if code and tech:
            cur.execute("SELECT wo_code FROM work_orders WHERE id=%s", (wo_id,))
            r = cur.fetchone() or {}
            set_tech_params(cur, code, tech, user_id, "Thông số kỹ thuật khi nghiệm thu WO %s" % (r.get("wo_code") or wo_id))

    def startup_ensure():
        c, cur = db()
        try:
            _ensure_wo_col(cur); c.commit(); return True
        except Exception as e:
            app.logger.warning("subscribers wo col: %s", e); return False
        finally:
            cur.close(); c.close()

    ctx["subscribers_wo_ensure"] = startup_ensure
    ctx["subscriber_wo_prepare"] = _ensure_wo_col   # gọi TRƯỚC khi ghi dữ liệu trong giao dịch (DDL tự commit)
    ctx["wo_subscriber_options"] = wo_subscriber_options
    ctx["resolve_wo_subscriber"] = resolve_wo_subscriber
    ctx["remember_wo_subscriber"] = remember_wo_subscriber
    ctx["wo_subscriber_required_error"] = wo_subscriber_required_error

    ctx["subscribers_activate_for_crm_wo"] = lambda cur, crm_wo_id, user_id=None: activate_pending(cur, crm_wo_id=crm_wo_id, user_id=user_id)

    # ── Kinh doanh khai báo mã thuê bao trên WO kinh doanh (trước khi triển khai) ─────────────────────
    def declare_for_crm_wo(cur, w, code, d, user_id):
        """Tạo thuê bao (Chờ đấu nối, hoặc Đang hoạt động nếu đã nghiệm thu) cho dịch vụ của WO kinh doanh w.
        code trống = hệ thống cấp. d: account, pppoe_account, contract_item_id. → (mã, lỗi)."""
        ready(cur)
        wid = w["id"]
        cur.execute("SELECT sub_code FROM subscribers WHERE crm_wo_id=%s", (wid,))
        ex = cur.fetchone()
        if ex: return None, "Dịch vụ của WO này đã có thuê bao %s — đổi mã ở trang thuê bao" % ex["sub_code"]
        code = (code or "").strip()
        if code:
            err = check_code(cur, code)
            if err: return None, err
        else:
            code = next_code(cur)
        lines = contract_lines(cur, w.get("contract_id"))
        line_id = int(d["contract_item_id"]) if str(d.get("contract_item_id") or "").isdigit() else None
        if len(lines) > 1 and not line_id:
            return None, "Hợp đồng có nhiều dòng dịch vụ — chọn dòng dịch vụ của thuê bao này"
        if line_id and not any(int(p["id"]) == line_id for p in lines):
            return None, "Dòng dịch vụ không thuộc hợp đồng của WO"
        cur.execute("""SELECT MIN(wo.nghiem_thu_at) AS acc FROM work_orders wo JOIN service_types st ON wo.service_type_id=st.id
            WHERE (wo.id=%s OR wo.crm_wo_id=%s) AND wo.nghiem_thu_at IS NOT NULL AND st.code NOT IN ('khaosat','suco')""",
                    (w.get("wms_wo_id") or 0, wid))
        acc = (cur.fetchone() or {}).get("acc")
        info = {"crm_wo_id": wid, "customer_id": w["customer_id"], "id": 0, "crm_service_type": w.get("service_type")}
        create_for_wo(cur, info, code, user_id, status="active" if acc else "pending",
                      activated=acc.date() if acc else None,
                      reason="Kinh doanh khai báo mã thuê bao trên WO kinh doanh %s" % w["wo_code"],
                      extra=dict({k: (d.get(k) or "").strip() or None for k in ("account", "pppoe_account")}, contract_item_id=line_id))
        return code, None

    ctx["subscriber_declare_for_crm_wo"] = declare_for_crm_wo
    ctx["subscriber_check_code"] = check_code
    ctx["subscriber_contract_lines"] = lambda cur, cid: [{"id": p["id"], "label": line_label(p)} for p in contract_lines(cur, cid)]


    def _crm_wo(cur, wid):
        cur.execute("""SELECT w.*, c.sales_user_id, c.backup_sales_user_id FROM crm_work_orders w
            JOIN customers c ON w.customer_id=c.id WHERE w.id=%s""", (wid,))
        return cur.fetchone()

    @app.route("/crm/api/work-orders/<int:wid>/subscriber")
    def crm_wo_subscriber_get(wid):
        if not can_view(): return jsonify({"ok": False}), 403
        c, cur = db()
        try:
            ready(cur)
            w = _crm_wo(cur, wid)
            if not w: return jsonify({"ok": False, "error": "Không tìm thấy WO"}), 404
            cur.execute("""SELECT id, sub_code, account, pppoe_account, status, service_name, bw_domestic, pop, infra_device, infra_port, vlan, activated_at
                FROM subscribers WHERE crm_wo_id=%s""", (wid,))
            sub = cur.fetchone()
            if sub:
                sub["status_label"] = status_label(sub["status"])[0]
                sub["activated_at"] = sub["activated_at"].strftime("%d/%m/%Y") if sub["activated_at"] else ""
            can = (P("sub_create") and w["status"] != "cancelled"
                   and (role() != "sales" or session.get("user_id") in (w["sales_user_id"], w["backup_sales_user_id"], w.get("created_by"))))
            lines = [{"id": p["id"], "label": line_label(p)} for p in contract_lines(cur, w.get("contract_id"))]
            if sub:
                cur.execute("SELECT package_name, monthly_fee, contract_item_id FROM subscribers WHERE id=%s", (sub["id"],))
                x = cur.fetchone() or {}
                sub["package_name"] = x.get("package_name"); sub["monthly_fee"] = float(x.get("monthly_fee") or 0)
                sub["contract_item_id"] = x.get("contract_item_id")
            return jsonify({"ok": True, "subscriber": sub, "can_declare": bool(can and not sub), "can_edit": bool(can and sub), "lines": lines,
                            "has_equipment": w.get("has_equipment"), "can_set_equipment": bool(can)})
        finally:
            cur.close(); c.close()

    @app.route("/crm/api/work-orders/<int:wid>/subscriber", methods=["POST"])
    def crm_wo_subscriber_declare(wid):
        """Tạo thuê bao (Chờ đấu nối) cho dịch vụ của WO kinh doanh với mã Kinh doanh nhập (trống = hệ thống cấp).
        Nghiệm thu WO kỹ thuật → tự chuyển Đang hoạt động."""
        if not P("sub_create"):
            return jsonify({"ok": False, "error": "Không có quyền khai báo mã thuê bao (Cấu hình chung › Phân quyền)"}), 403
        d = request.get_json(silent=True) or {}
        code = (d.get("sub_code") or "").strip()
        c, cur = db()
        try:
            ready(cur)
            w = _crm_wo(cur, wid)
            if not w: return jsonify({"ok": False, "error": "Không tìm thấy WO"}), 404
            if role() == "sales" and session.get("user_id") not in (w["sales_user_id"], w["backup_sales_user_id"], w.get("created_by")):
                return jsonify({"ok": False, "error": "Không có quyền với khách hàng này"}), 403
            code, err = declare_for_crm_wo(cur, w, code, d, session.get("user_id"))
            if err: return jsonify({"ok": False, "error": err})
            if "has_equipment" in d and str(d.get("has_equipment")) in ("0", "1", "True", "False", "true", "false"):
                cur.execute("UPDATE crm_work_orders SET has_equipment=%s WHERE id=%s", (1 if str(d["has_equipment"]).lower() in ("1", "true") else 0, wid))
            c.commit()
            H("log_action")(f"Khai báo thuê bao {code} cho WO kinh doanh {w['wo_code']}")
            return jsonify({"ok": True, "sub_code": code})
        finally:
            cur.close(); c.close()

    @app.route("/crm/api/contracts/<int:cid>/service-lines")
    def crm_contract_service_lines(cid):
        if not can_view(): return jsonify({"ok": False}), 403
        c, cur = db()
        try:
            return jsonify({"ok": True, "lines": [{"id": p["id"], "label": line_label(p)} for p in contract_lines(cur, cid)]})
        finally:
            cur.close(); c.close()

    @app.route("/crm/api/work-orders/<int:wid>/equipment", methods=["POST"])
    def crm_wo_set_equipment(wid):
        """Kinh doanh chọn dịch vụ có thiết bị lắp đặt hay chỉ đấu nối (trước khi kỹ thuật nghiệm thu)."""
        if not P("sub_create"): return jsonify({"ok": False, "error": "Không có quyền"}), 403
        d = request.get_json(silent=True) or {}
        v = str(d.get("has_equipment")).lower()
        if v not in ("0", "1", "true", "false"): return jsonify({"ok": False, "error": "Chọn Có / Không có thiết bị"})
        c, cur = db()
        try:
            ready(cur)
            w = _crm_wo(cur, wid)
            if not w: return jsonify({"ok": False, "error": "Không tìm thấy WO"}), 404
            if role() == "sales" and session.get("user_id") not in (w["sales_user_id"], w["backup_sales_user_id"], w.get("created_by")):
                return jsonify({"ok": False, "error": "Không có quyền với khách hàng này"}), 403
            cur.execute("SELECT COUNT(*) AS n FROM work_orders WHERE crm_wo_id=%s AND nghiem_thu_at IS NOT NULL", (wid,))
            if cur.fetchone()["n"]: return jsonify({"ok": False, "error": "Kỹ thuật đã nghiệm thu — không đổi được"})
            cur.execute("UPDATE crm_work_orders SET has_equipment=%s WHERE id=%s", (1 if v in ("1", "true") else 0, wid))
            c.commit()
            return jsonify({"ok": True})
        finally:
            cur.close(); c.close()

    @app.route("/crm/api/subscribers/<int:sid>/contract-lines")
    def crm_subscriber_contract_lines(sid):
        if not can_view(): return jsonify({"ok": False}), 403
        c, cur = db()
        try:
            ready(cur)
            cur.execute("SELECT contract_id, contract_item_id FROM subscribers WHERE id=%s", (sid,))
            s = cur.fetchone()
            if not s: return jsonify({"ok": False, "error": "Không tìm thấy thuê bao"}), 404
            return jsonify({"ok": True, "current": s["contract_item_id"],
                            "lines": [{"id": p["id"], "label": line_label(p)} for p in contract_lines(cur, s["contract_id"])]})
        finally:
            cur.close(); c.close()

    @app.route("/crm/api/subscribers/<int:sid>/fill-from-contract", methods=["POST"])
    def crm_subscriber_fill_from_contract(sid):
        """Lấy gói cước / tốc độ / cước tháng / địa chỉ từ dòng bảng giá hợp đồng (ghi đè)."""
        if not P("sub_billing"):
            return jsonify({"ok": False, "error": "Không có quyền sửa cước thuê bao (Cấu hình chung › Phân quyền)"}), 403
        d = request.get_json(silent=True) or {}
        c, cur = db()
        try:
            ready(cur)
            cur.execute("SELECT customer_id FROM subscribers WHERE id=%s", (sid,))
            s = cur.fetchone()
            if not s: return jsonify({"ok": False, "error": "Không tìm thấy thuê bao"}), 404
            if not own_ok(cur, s["customer_id"]): return jsonify({"ok": False, "error": "Không có quyền"}), 403
            try:
                ch = fill_from_contract(cur, sid, line_id=int(d.get("line_id") or 0) or None, overwrite=True, user_id=session.get("user_id"))
            except ValueError as e:
                return jsonify({"ok": False, "error": str(e)})
            c.commit()
            return jsonify({"ok": True, "changed": ch})
        finally:
            cur.close(); c.close()

    # ── Tra cứu thuê bao (CSKH, Kỹ thuật, Kinh doanh) ─────────────────────────────────────────────────
    def lookup(cur, q):
        rows = _list(cur, {"q": q, "status": ""})[:30]
        if not rows: return []
        ids = [r["id"] for r in rows]
        codes = [r["sub_code"] for r in rows]
        ph = ",".join(["%s"] * len(codes))
        cur.execute(f"""SELECT si.subscriber_id, si.serial, si.mac, si.status, p.name AS product_name, w.name AS wh_name
            FROM serial_items si JOIN products p ON si.product_id=p.id LEFT JOIN warehouses w ON si.warehouse_id=w.id
            WHERE si.subscriber_id IN ({ph}) ORDER BY si.status='installed' DESC, si.id""", codes)
        dev = {}
        for r in cur.fetchall(): dev.setdefault(r["subscriber_id"], []).append(r)
        cur.execute(f"""SELECT s.id, s.pppoe_account, s.static_ip, s.pop, s.infra_device, s.infra_port, s.vlan, s.technology,
                s.bw_domestic, s.bw_intl, s.package_name, s.tech_contact_name, s.tech_contact_phone, s.notes,
                isub.contract_no AS input_contract_no, sp.name AS input_supplier,
                (SELECT COUNT(*) FROM tickets t WHERE t.customer_id=s.customer_id AND t.status NOT IN ('closed','cancelled','resolved')) AS open_tickets
            FROM subscribers s LEFT JOIN input_subscriptions isub ON s.input_subscription_id=isub.id
            LEFT JOIN suppliers sp ON isub.supplier_id=sp.id WHERE s.id IN ({",".join(["%s"] * len(ids))})""", ids)
        more = {r["id"]: r for r in cur.fetchall()}
        out = []
        for r in rows:
            x = dict(r); x.update(more.get(r["id"], {}))
            x["devices"] = dev.get(r["sub_code"], [])
            x["status_label"], x["status_tone"] = status_label(r["status"])
            out.append(x)
        return out

    @app.route("/crm/subscribers/lookup")
    def crm_subscriber_lookup():
        if not H("logged_in")(): return redirect("/wms/login")
        if not can_view(): return redirect("/home")
        q = (request.args.get("q") or "").strip()
        c, cur = db()
        try:
            ready(cur)
            res = lookup(cur, q) if len(q) >= 2 else []
        finally:
            cur.close(); c.close()
        return H("render")("crm.html", page="crm_sub_lookup", lk_q=q, lk_rows=res, technologies=TECHNOLOGIES, **H("base_ctx")())

    ctx["subscriber_quick_find"] = lambda cur, q: (_list(cur, {"q": q, "status": ""})[:6] if can_view() else [])

    @app.route("/wms/api/workorders/<int:wo_id>/subscriber-options")
    def wo_subscriber_options_api(wo_id):
        if not H("logged_in")(): return jsonify({"ok": False}), 401
        c, cur = db()
        try:
            if not can_view():
                cur.execute("SELECT technician_user_id FROM work_orders WHERE id=%s", (wo_id,))
                r = cur.fetchone()
                if not r or r["technician_user_id"] != session.get("user_id"):
                    return jsonify({"ok": False, "error": "Không có quyền"}), 403
            o = wo_subscriber_options(cur, wo_id)
            c.commit()
        finally:
            cur.close(); c.close()
        if o is None: return jsonify({"ok": False, "error": "Không tìm thấy WO"}), 404
        return jsonify(dict(ok=True, **o))

    # ── Danh sách ──
    def _list(cur, args):
        where, p = ["1=1"], []
        stt = args.get("status", "")
        if stt == "blocked":
            where.append("s.status IN ('blocked_1','blocked_2')")
        elif stt == "open":
            where.append("s.status<>'terminated'")
        elif stt in STATUS:
            where.append("s.status=%s"); p.append(stt)
        if args.get("customer_id"):
            where.append("s.customer_id=%s"); p.append(int(args["customer_id"]))
        if args.get("contract_id"):
            where.append("s.contract_id=%s"); p.append(int(args["contract_id"]))
        if args.get("technology"):
            where.append("s.technology=%s"); p.append(args["technology"])
        qq = (args.get("q") or "").strip()
        if qq:
            like = f"%{qq}%"
            where.append("""(s.sub_code LIKE %s OR s.account LIKE %s OR s.pppoe_account LIKE %s OR c.name LIKE %s
                OR c.code LIKE %s OR s.install_address LIKE %s OR ct.contract_no LIKE %s OR s.static_ip LIKE %s
                OR s.service_name LIKE %s OR s.pop LIKE %s OR s.infra_device LIKE %s OR s.vlan LIKE %s
                OR EXISTS (SELECT 1 FROM serial_items si WHERE CONVERT(si.subscriber_id USING utf8mb4) COLLATE utf8mb4_unicode_ci=CONVERT(s.sub_code USING utf8mb4) COLLATE utf8mb4_unicode_ci AND (si.serial LIKE %s OR si.mac LIKE %s)))""")
            p += [like] * 14
        if role() == "sales":
            where.append("(c.sales_user_id=%s OR c.backup_sales_user_id=%s)"); p += [session.get("user_id")] * 2
        cur.execute(f"""SELECT s.*, c.name AS customer_name, c.code AS customer_code, ct.contract_no
            FROM subscribers s JOIN customers c ON s.customer_id=c.id LEFT JOIN contracts ct ON s.contract_id=ct.id
            WHERE {' AND '.join(where)} ORDER BY s.id DESC LIMIT 2000""", p)
        return cur.fetchall()

    @app.route("/crm/subscribers")
    def crm_subscribers():
        if not H("logged_in")(): return redirect("/wms/login")
        if not can_view(): return redirect("/home")
        c, cur = db()
        try:
            ready(cur)
            cleanup_once(cur)
            sync_from_crm_wos(cur, None, session.get("user_id"))
            c.commit()
            args = request.args.to_dict()
            if "status" not in args: args["status"] = "open"
            rows = _list(cur, args)
            counts_sql = "SELECT s.status, COUNT(*) AS n FROM subscribers s JOIN customers c ON s.customer_id=c.id"
            cp = []
            if role() == "sales":
                counts_sql += " WHERE c.sales_user_id=%s OR c.backup_sales_user_id=%s"; cp = [session.get("user_id")] * 2
            cur.execute(counts_sql + " GROUP BY s.status", cp)
            counts = {r["status"]: r["n"] for r in cur.fetchall()}
        finally:
            cur.close(); c.close()
        return H("render")("crm.html", page="crm_subscribers", subs=rows, sub_counts=counts, sub_status=STATUS,
                           sub_args=args, technologies=TECHNOLOGIES, billing_types=BILLING, **H("base_ctx")())

    @app.route("/crm/api/subscribers/export")
    def crm_subscribers_export():
        if not can_view(): return redirect("/home")
        c, cur = db()
        try:
            ready(cur)
            rows = _list(cur, request.args.to_dict())
        finally:
            cur.close(); c.close()
        d = lambda k: (lambda r: r[k].strftime("%d/%m/%Y") if r.get(k) else "")
        return H("export_xlsx_response")("Thuê bao", [
            ("Mã thuê bao", "sub_code"), ("Account", "account"), ("Mã KH", "customer_code"), ("Khách hàng", "customer_name"),
            ("Số HĐ", "contract_no"), ("Dịch vụ", "service_name"), ("Gói cước", "package_name"),
            ("Tốc độ trong nước", "bw_domestic"), ("Tốc độ quốc tế", "bw_intl"), ("IP tĩnh", "static_ip"),
            ("Công nghệ", "technology"), ("Thiết bị đầu nối", "infra_device"), ("Port", "infra_port"), ("VLAN", "vlan"),
            ("PPPoE", "pppoe_account"), ("Địa chỉ lắp đặt", "install_address"),
            ("Liên hệ kỹ thuật", "tech_contact_name"), ("SĐT", "tech_contact_phone"),
            ("Cước tháng (chưa VAT)", lambda r: float(r["monthly_fee"] or 0)), ("VAT %", lambda r: float(r["vat_rate"] or 0)),
            ("Tính cước", lambda r: BILLING.get(r["billing_type"], r["billing_type"])),
            ("Ngày đấu nối", d("activated_at")), ("Ngày thanh lý", d("terminated_at")),
            ("Trạng thái", lambda r: status_label(r["status"])[0]),
        ], rows, "thue_bao.xlsx")

    # ── Chi tiết ──
    @app.route("/crm/subscribers/<int:sid>")
    def crm_subscriber_detail(sid):
        if not H("logged_in")(): return redirect("/wms/login")
        if not can_view(): return redirect("/home")
        c, cur = db()
        try:
            ready(cur)
            s = _load(cur, sid)
            if not s or not own_ok(cur, s["customer_id"]): return redirect("/crm/subscribers")
            cur.execute("""SELECT e.*, u.full_name FROM subscriber_events e LEFT JOIN users u ON e.user_id=u.id
                WHERE e.subscriber_id=%s ORDER BY e.id DESC""", (sid,))
            events = cur.fetchall()
            # Thiết bị đang lắp cho thuê bao: serial gắn mã TB / account, hoặc do WO triển khai của TB xuất
            keys = [k for k in (s["sub_code"], s.get("account"), s.get("pppoe_account")) if k]
            devices = []
            if keys or s.get("wms_wo_id"):
                ph = ",".join(["%s"] * len(keys)) or "''"
                cur.execute(f"""SELECT DISTINCT si.id, si.serial, si.mac, si.status, si.subscriber_id, p.name AS product_name, p.code AS product_code
                    FROM serial_items si JOIN products p ON si.product_id=p.id
                    WHERE si.subscriber_id IN ({ph})
                       OR si.id IN (SELECT COALESCE(wms.serial_item_id, wm.serial_item_id) FROM wo_materials wm
                                    LEFT JOIN wo_material_serials wms ON wms.wo_material_id=wm.id WHERE wm.wo_id=%s)
                    ORDER BY si.status='installed' DESC, si.id""", keys + [s.get("wms_wo_id") or 0])
                devices = [d for d in cur.fetchall() if d["id"]]
            # Lịch sử CSKH: ticket của khách hàng gắn WO / HĐ của thuê bao (hoặc nhắc tới mã TB / account)
            cond, p = ["t.customer_id=%s"], [s["customer_id"]]
            sub_cond = []
            if s.get("crm_wo_id"): sub_cond.append("t.crm_wo_id=%s"); p.append(s["crm_wo_id"])
            for k in keys:
                sub_cond.append("(t.title LIKE %s OR t.description LIKE %s)"); p += [f"%{k}%", f"%{k}%"]
            if s.get("contract_id"):
                sub_cond.append("t.contract_id=%s"); p.append(s["contract_id"])
            tickets = []
            if sub_cond:
                cur.execute(f"""SELECT t.id, t.ticket_no, t.title, t.status, t.priority, t.channel, t.created_at, t.resolved_at,
                        t.csat_score, u.full_name AS assignee
                    FROM tickets t LEFT JOIN users u ON t.assigned_to=u.id
                    WHERE {cond[0]} AND ({' OR '.join(sub_cond)}) ORDER BY t.id DESC LIMIT 100""", p)
                tickets = cur.fetchall()
            cur.execute("SELECT id, contract_no FROM contracts WHERE customer_id=%s ORDER BY id DESC", (s["customer_id"],))
            contracts = cur.fetchall()
            cur.execute("SELECT id, site_code, site_name, address FROM customer_sites WHERE customer_id=%s ORDER BY id", (s["customer_id"],))
            sites = cur.fetchall()
            cur.execute("""SELECT i.id, i.contract_no, sp.name AS supplier, p.name AS product
                FROM input_subscriptions i LEFT JOIN suppliers sp ON i.supplier_id=sp.id LEFT JOIN products p ON i.product_id=p.id
                WHERE i.status='active' ORDER BY sp.name, i.contract_no""")
            inputs = cur.fetchall()
            sub_bill = None
            if P("sub_billing") and "subscriber_billing" in ctx:
                sub_bill = ctx["subscriber_billing"](cur, s)
        finally:
            cur.close(); c.close()
        perms = {
            "edit": can_edit(),
            "billing": P("sub_billing"),
            "block": P("sub_block"),
            "terminate": P("sub_terminate"),
            "code": P("sub_create"),
            "fields": sorted(editable_fields()),
        }
        acts = {k: v for k, v in ACTIONS.items() if s["status"] in v[2]
                and (perms["terminate"] if k == "terminate" else perms["block"])}
        return H("render")("crm.html", page="crm_subscriber", sub=s, sub_events=events, sub_devices=devices,
                           sub_tickets=tickets, sub_status=STATUS, sub_actions=acts, sub_perms=perms,
                           sub_contracts=contracts, sub_sites=sites, sub_inputs=inputs, technologies=TECHNOLOGIES,
                           billing_types=BILLING, action_labels={k: v[1] for k, v in ACTIONS.items()}, sub_bill=sub_bill,
                           **H("base_ctx")())

    # ── Tạo / sửa ──
    def _clean(d, allow_billing):
        out = {}
        for k in EDIT_FIELDS:
            if k not in d: continue
            if k in BILLING_FIELDS and not allow_billing: continue
            v = d[k]
            if isinstance(v, str): v = v.strip()
            if v in ("", None):
                v = None
            elif k in INT_FIELDS:
                v = int(v)
            elif k in ("monthly_fee", "vat_rate"):
                v = float(str(v).replace(",", ""))
                if v < 0: raise ValueError("Số tiền / VAT không được âm")
            elif k == "activated_at":
                v = datetime.date.fromisoformat(str(v)[:10])
            elif k == "billing_type" and v not in BILLING:
                raise ValueError("Hình thức tính cước không hợp lệ")
            out[k] = v
        if "monthly_fee" in out and out["monthly_fee"] is None: out["monthly_fee"] = 0
        if "vat_rate" in out and out["vat_rate"] is None: out["vat_rate"] = 10
        if "billing_type" in out and out["billing_type"] is None: out["billing_type"] = "monthly"
        return out

    def _check_refs(cur, f, customer_id):
        if f.get("contract_id"):
            cur.execute("SELECT customer_id FROM contracts WHERE id=%s", (f["contract_id"],))
            r = cur.fetchone()
            if not r or r["customer_id"] != customer_id: return "Hợp đồng không thuộc khách hàng này"
        if f.get("site_id"):
            cur.execute("SELECT customer_id FROM customer_sites WHERE id=%s", (f["site_id"],))
            r = cur.fetchone()
            if not r or r["customer_id"] != customer_id: return "Địa điểm không thuộc khách hàng này"
        return None

    def _diff_text(old, new):
        parts = []
        for k, v in new.items():
            ov = old.get(k)
            if str(ov if ov is not None else "") != str(v if v is not None else ""):
                parts.append(f"{k}: {ov if ov not in (None, '') else '—'} → {v if v not in (None, '') else '—'}")
        return "; ".join(parts)

    @app.route("/crm/api/subscribers", methods=["POST"])
    def crm_subscriber_create():
        if not P("sub_create"): return jsonify({"ok": False, "error": "Không có quyền tạo thuê bao (Cấu hình chung › Phân quyền)"}), 403
        d = request.get_json(silent=True) or {}
        c, cur = db()
        try:
            ready(cur)
            try:
                f = _clean(d, P("sub_billing"))
            except (ValueError, TypeError) as e:
                return jsonify({"ok": False, "error": str(e) or "Dữ liệu không hợp lệ"})
            allow = editable_fields() | set(SERVICE_EDIT) | {"customer_id"}   # người tạo khai báo đủ thông tin dịch vụ
            f = {k: v for k, v in f.items() if k in allow}
            if not f.get("customer_id"): return jsonify({"ok": False, "error": "Chọn khách hàng"})
            if not (f.get("service_name") or f.get("account")):
                return jsonify({"ok": False, "error": "Nhập dịch vụ hoặc account thuê bao"})
            if not own_ok(cur, f["customer_id"]): return jsonify({"ok": False, "error": "Không có quyền với khách hàng này"}), 403
            err = _check_refs(cur, f, f["customer_id"])
            if err: return jsonify({"ok": False, "error": err})
            st = "active" if (d.get("status") or "active") == "active" else "pending"
            want = (d.get("sub_code") or "").strip()
            if want:
                err = check_code(cur, want)
                if err: return jsonify({"ok": False, "error": err})
            f["sub_code"] = want or next_code(cur)
            f.update(status=st, created_by=session.get("user_id"))
            cols = list(f.keys())
            cur.execute(f"INSERT INTO subscribers ({','.join(cols)}, status_changed_at) VALUES ({','.join(['%s'] * len(cols))}, NOW())",
                        [f[k] for k in cols])
            sid = cur.lastrowid
            cur.execute("INSERT INTO subscriber_events (subscriber_id, action, to_status, reason, user_id) VALUES (%s,'create',%s,'Tạo thuê bao',%s)",
                        (sid, st, session.get("user_id")))
            c.commit()
            H("log_action")(f"Tạo thuê bao {f['sub_code']}")
            return jsonify({"ok": True, "id": sid, "sub_code": f["sub_code"]})
        finally:
            cur.close(); c.close()

    @app.route("/crm/api/subscribers/<int:sid>", methods=["PUT"])
    def crm_subscriber_update(sid):
        if not can_edit(): return jsonify({"ok": False, "error": "Không có quyền"}), 403
        d = request.get_json(silent=True) or {}
        c, cur = db()
        try:
            ready(cur)
            cur.execute("SELECT * FROM subscribers WHERE id=%s", (sid,))
            old = cur.fetchone()
            if not old: return jsonify({"ok": False, "error": "Không tìm thấy thuê bao"}), 404
            if not own_ok(cur, old["customer_id"]): return jsonify({"ok": False, "error": "Không có quyền"}), 403
            try:
                f = _clean(d, P("sub_billing"))
            except (ValueError, TypeError) as e:
                return jsonify({"ok": False, "error": str(e) or "Dữ liệu không hợp lệ"})
            f.pop("customer_id", None)          # không chuyển thuê bao sang khách hàng khác
            allow = editable_fields()           # chỉ ô thuộc quyền: dịch vụ / thông số kỹ thuật / cước
            f = {k: v for k, v in f.items() if k in allow}
            err = _check_refs(cur, f, old["customer_id"])
            if err: return jsonify({"ok": False, "error": err})
            new_code = (d.get("sub_code") or "").strip()
            if new_code and new_code != old["sub_code"] and P("sub_create"):
                err = check_code(cur, new_code, sid)
                if err: return jsonify({"ok": False, "error": err})
                f["sub_code"] = new_code
                # Đổi mã: cập nhật luôn thiết bị và WO đang gắn mã cũ
                cur.execute("UPDATE serial_items SET subscriber_id=%s WHERE subscriber_id=%s", (new_code, old["sub_code"]))
                try:
                    cur.execute("UPDATE work_orders SET subscriber_code=%s WHERE subscriber_code=%s", (new_code, old["sub_code"]))
                except Exception:
                    pass
            if not f: return jsonify({"ok": True})
            diff = _diff_text(old, f)
            cur.execute(f"UPDATE subscribers SET {', '.join(k + '=%s' for k in f)} WHERE id=%s", list(f.values()) + [sid])
            if diff:
                cur.execute("""INSERT INTO subscriber_events (subscriber_id, action, from_status, to_status, reason, detail, user_id)
                    VALUES (%s,'update',%s,%s,'Sửa thông tin',%s,%s)""", (sid, old["status"], old["status"], diff[:5000], session.get("user_id")))
            c.commit()
            return jsonify({"ok": True})
        finally:
            cur.close(); c.close()

    # ── Chặn / mở / tạm ngưng / thanh lý ──
    def change_status(cur, sid, action, reason, user_id, detail=None):
        """Dùng chung cho nút trên web và (PR sau) gợi ý chặn do nợ cước. Trả về (ok, lỗi | trạng thái mới)."""
        if action not in ACTIONS: return False, "Thao tác không hợp lệ"
        to, label, allowed = ACTIONS[action]
        cur.execute("SELECT id, sub_code, status FROM subscribers WHERE id=%s FOR UPDATE", (sid,))
        s = cur.fetchone()
        if not s: return False, "Không tìm thấy thuê bao"
        if s["status"] not in allowed:
            return False, f"Không thể {label.lower()} khi thuê bao đang ở trạng thái {status_label(s['status'])[0]}"
        extra = ""
        if action == "terminate": extra = ", terminated_at=CURDATE()"
        if action == "activate": extra = ", activated_at=COALESCE(activated_at, CURDATE())"
        cur.execute(f"UPDATE subscribers SET status=%s, status_changed_at=NOW(){extra} WHERE id=%s", (to, sid))
        cur.execute("""INSERT INTO subscriber_events (subscriber_id, action, from_status, to_status, reason, detail, user_id)
            VALUES (%s,%s,%s,%s,%s,%s,%s)""", (sid, action, s["status"], to, reason, detail, user_id))
        return True, to

    ctx["subscriber_change_status"] = change_status

    @app.route("/crm/api/subscribers/<int:sid>/status", methods=["POST"])
    def crm_subscriber_status(sid):
        d = request.get_json(silent=True) or {}
        action = d.get("action")
        if not P("sub_terminate" if action == "terminate" else "sub_block"):
            return jsonify({"ok": False, "error": "Không có quyền (Cấu hình chung › Phân quyền)"}), 403
        reason = (d.get("reason") or "").strip()
        if len(reason) < 3: return jsonify({"ok": False, "error": "Nhập lý do"})
        c, cur = db()
        try:
            ready(cur)
            cur.execute("SELECT customer_id, sub_code FROM subscribers WHERE id=%s", (sid,))
            s = cur.fetchone()
            if not s: return jsonify({"ok": False, "error": "Không tìm thấy thuê bao"}), 404
            if not own_ok(cur, s["customer_id"]): return jsonify({"ok": False, "error": "Không có quyền"}), 403
            ok, res = change_status(cur, sid, action, reason[:500], session.get("user_id"))
            if not ok: return jsonify({"ok": False, "error": res})
            c.commit()
            H("log_action")(f"Thuê bao {s['sub_code']}: {ACTIONS[action][1]} — {reason[:100]}")
            return jsonify({"ok": True, "status": res, "label": status_label(res)[0]})
        finally:
            cur.close(); c.close()

    @app.route("/crm/api/subscribers/sync", methods=["POST"])
    def crm_subscribers_sync():
        if not P("sub_create"): return jsonify({"ok": False, "error": "Không có quyền"}), 403
        d = request.get_json(silent=True) or {}
        c, cur = db()
        try:
            ready(cur)
            n = sync_from_crm_wos(cur, d.get("customer_id") or None, session.get("user_id"))
            c.commit()
            return jsonify({"ok": True, "created": n})
        finally:
            cur.close(); c.close()
