# -*- coding: utf-8 -*-
"""Dich vu theo dia diem lap dat (11/2026, sua 12/2026).

  * crm_service_groups.endpoint_mode: 'none' | 'single' (1 dia diem lap dat: ILL/Leased Line, FTTH,
    Internet) | 'two' (2 dau A-B: quang trang P2P, MPLS, MetroWAN...). two_endpoints giu de tuong thich
    (= endpoint_mode='two').
  * quotation_items.billing_type: 'monthly' | 'one_time' | 'prepaid' (+ prepaid_months) -> xep dung muc
    Phi lap dat / Cuoc hang thang / Cuoc goi tra truoc khi tao hop dong.
  * contract_pricing_items.point_a(_en) / point_b(_en) / bandwidth(_en) / months: diem dau, diem cuoi,
    bang thong rieng cho mau Word (cot Starting Point / Ending Point / Bandwidth).

  * crm_service_groups.two_endpoints: nhom dich vu can Diem dau (A) / Diem cuoi (B).
    Lan dau them cot: tu bat cho nhom co ten/ma giong dich vu kenh.
  * quotation_items.site_a_id / site_b_id: lien ket toi diem lap dat (customer_sites)
    cua khach hang; point_a / point_b: ban chup "Ten diem - dia chi" luc bao gia.
  * crm_work_orders.quote_item_id: WO kinh doanh trien khai kenh nao (tuy chon).
  * channel_text(): chuoi "A: ... ↔ B: ..." (Viet + Anh) cho bang gia hop dong.
  * API: kenh truyen theo khach hang / hop dong / diem lap dat.
"""
import re
import time
import unicodedata
from flask import request, jsonify

# Dich vu 1 diem lap dat (Internet kenh rieng ILL / "Leased Line", FTTH, Internet)
SINGLE_RE = re.compile(r"leased\s*-?\s*line|\bill\b|internet|ftth|\bdia\b|cap\s*quang|kenh\s*thue\s*rieng|thue\s*kenh\s*rieng")
# Dich vu 2 dau A-B
TWO_RE = re.compile(r"quang\s*trang|dark\s*fib|p2p|point\s*to\s*point|metro\s*-?\s*(wan|net|e\b|ethernet)|mpls|"
                    r"truyen\s*dan|truyen\s*so\s*lieu|kenh\s*truyen|l2\s*vpn|l3\s*vpn|\bepl\b|\bevpl\b|\bipvpn|ip\s*vpn")
CHANNEL_RE = re.compile(r"quang\s*trang|dark\s*fib|p2p|point\s*to\s*point|metro\s*-?\s*(wan|net|e\b|ethernet)|mpls|"
                        r"leased\s*-?\s*line|kenh\s*rieng|kenh\s*thue|thue\s*kenh|truyen\s*dan|truyen\s*so\s*lieu|l2\s*vpn|l3\s*vpn|\bepl\b|\bevpl\b|\bipvpn|ip\s*vpn")


def unaccent(s):
    s = (s or "").replace("đ", "d").replace("Đ", "D")
    return "".join(ch for ch in unicodedata.normalize("NFD", s) if unicodedata.category(ch) != "Mn").lower()


def looks_like_channel(name):
    return bool(CHANNEL_RE.search(unaccent(name)))


def guess_mode(name):
    """Kieu dia diem mac dinh theo ten/ma nhom dich vu."""
    p = unaccent(name)
    if TWO_RE.search(p): return "two"
    if SINGLE_RE.search(p): return "single"
    return "none"


def bw_text(dom, intl, mpls=False):
    """Bang thong (Viet, Anh) tu cac o bang thong cua dong bao gia."""
    vi, en = [], []
    if (dom or "").strip(): vi.append(f"Trong nước: {dom.strip()}"); en.append(f"Domestic: {dom.strip()}")
    if (intl or "").strip(): vi.append(f"Quốc tế: {intl.strip()}"); en.append(f"International: {intl.strip()}")
    if mpls: vi.append("MPLS"); en.append("MPLS")
    return " / ".join(vi), " / ".join(en)


def init(app, ctx):
    H = lambda n: ctx[n]
    st = {"ok": False}

    def get_db():
        return H("get_db")()

    def _col(cur, table, col, ddl):
        cur.execute(f"SHOW COLUMNS FROM {table} LIKE %s", (col,))
        if cur.fetchall():
            return False
        cur.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")
        return True

    def ensure():
        """Them cot neu thieu. Tra ve True khi cac cot da san sang.
        lock_wait_timeout ngan: khong bao gio treo request vi cho khoa bang (metadata lock);
        loi thi 5 phut sau moi thu lai."""
        if st["ok"]:
            return True
        if time.time() < st.get("retry", 0):
            return False
        c = get_db(); cur = c.cursor()
        try:
            cur.execute("SET SESSION lock_wait_timeout=5")
            # two_endpoints: cot cu (11/2026), nay di theo endpoint_mode (='two'); kieu duoc gan o duoi
            _col(cur, "crm_service_groups", "two_endpoints", "TINYINT(1) NOT NULL DEFAULT 0")
            _col(cur, "quotation_items", "site_a_id", "INT NULL")
            _col(cur, "quotation_items", "site_b_id", "INT NULL")
            _col(cur, "quotation_items", "point_a", "VARCHAR(500) NULL")
            _col(cur, "quotation_items", "point_b", "VARCHAR(500) NULL")
            _col(cur, "crm_work_orders", "quote_item_id", "INT NULL")
            # Kieu dia diem theo nhom dich vu (12/2026): none / single / two
            if _col(cur, "crm_service_groups", "endpoint_mode", "VARCHAR(10) NOT NULL DEFAULT 'none'"):
                cur.execute("SELECT id, code, name, two_endpoints FROM crm_service_groups")
                for gid, code, name, two in cur.fetchall():
                    g = guess_mode(f"{code or ''} {name or ''}")
                    # Nhom da bat "Kenh 2 dau" nhung ten kieu 1 diem (Leased Line = Internet kenh rieng, FTTH) -> 1 diem
                    mode = ("single" if g == "single" else "two") if two else g
                    cur.execute("UPDATE crm_service_groups SET endpoint_mode=%s, two_endpoints=%s WHERE id=%s",
                                (mode, 1 if mode == "two" else 0, gid))
                c.commit()
            # Hinh thuc tinh cuoc cua dong bao gia
            _col(cur, "quotation_items", "billing_type", "VARCHAR(20) NULL")
            _col(cur, "quotation_items", "prepaid_months", "INT NULL")
            # Diem dau / diem cuoi / bang thong rieng trong bang gia hop dong (mau Word)
            for col, ddl in (("point_a", "VARCHAR(500) NULL"), ("point_a_en", "VARCHAR(500) NULL"),
                             ("point_b", "VARCHAR(500) NULL"), ("point_b_en", "VARCHAR(500) NULL"),
                             ("bandwidth", "VARCHAR(150) NULL"), ("bandwidth_en", "VARCHAR(150) NULL"),
                             ("months", "INT NULL")):
                _col(cur, "contract_pricing_items", col, ddl)
            for col in ("bandwidth", "bandwidth_en"):   # goi Combo: tom tat nhieu thanh phan
                cur.execute("SHOW COLUMNS FROM contract_pricing_items LIKE %s", (col,))
                r = cur.fetchone()
                m = re.match(r"varchar\((\d+)\)", str(r[1]).lower()) if r else None
                if m and int(m.group(1)) < 600:
                    cur.execute(f"ALTER TABLE contract_pricing_items MODIFY {col} VARCHAR(600) NULL")
            # Dia chi 2 dau kenh dai hon 255 ky tu -> noi rong cac cot dia chi lien quan
            for t, col in (("contract_pricing_items", "site_address"), ("contract_pricing_items", "site_address_en"),
                           ("crm_work_orders", "install_address"), ("work_orders", "address")):
                try:
                    cur.execute(f"SHOW COLUMNS FROM {t} LIKE %s", (col,))
                    r = cur.fetchone()
                    m = re.match(r"varchar\((\d+)\)", str(r[1] if r else "").lower()) if r else None
                    if m and int(m.group(1)) < 600:
                        cur.execute(f"ALTER TABLE {t} MODIFY {col} VARCHAR(600) {'NULL' if r[2] == 'YES' else 'NOT NULL'}" +
                                    (" DEFAULT ''" if r[2] != 'YES' and r[4] is not None else ""))
                except Exception as e:
                    app.logger.warning("Khong noi rong cot %s.%s: %s", t, col, e)
            c.commit()
            st["ok"] = True
        except Exception as e:
            st["retry"] = time.time() + 300
            app.logger.warning("Khong them duoc cot diem dau/diem cuoi: %s", e)
        finally:
            try:
                cur.close(); c.close()
            except Exception:
                pass
        return st["ok"]

    def _one(cur, sql, args):
        cur.execute(sql, args)
        r = cur.fetchone()
        if r is None: return None
        return r if isinstance(r, dict) else {d[0]: v for d, v in zip(cur.description, r)}

    def group_mode(cur, group):
        """Kieu dia diem cua nhom dich vu (ten hoac ma): 'none' | 'single' | 'two'."""
        g = (group or "").strip()
        if not g or not ensure(): return "none"
        r = _one(cur, "SELECT endpoint_mode FROM crm_service_groups WHERE LOWER(name)=LOWER(%s) OR LOWER(code)=LOWER(%s) ORDER BY FIELD(endpoint_mode,'two','single','none') LIMIT 1", (g, g))
        if r is None:
            return guess_mode(g)
        return r["endpoint_mode"] or "none"

    def group_two_endpoints(cur, group):
        return group_mode(cur, group) == "two"

    def site_label(site):
        name = (site.get("site_name") or "").strip()
        addr = (site.get("address") or "").strip()
        prov = (site.get("province") or "").strip()
        if prov and unaccent(prov) not in unaccent(addr):
            addr = f"{addr}, {prov}" if addr else prov
        return f"{name} — {addr}" if name and addr else (name or addr)

    def resolve_endpoints(cur, qid, d, existing=None):
        """Tra ve dict cot can ghi cho dong bao gia (hoac None = giu nguyen). ValueError neu sai."""
        if not ensure(): return None
        # Goi Combo: dia diem khai theo tung thanh phan (quote_combo), dong goi khong can
        if d.get("is_combo") or ("is_combo" not in d and (existing or {}).get("is_combo")):
            return {"site_a_id": None, "site_b_id": None, "point_a": None, "point_b": None}
        group = d.get("service_group") if "service_group" in d else (existing or {}).get("service_group")
        mode = group_mode(cur, group)
        has_keys = "site_a_id" in d or "site_b_id" in d
        if mode == "none":
            return {"site_a_id": None, "site_b_id": None, "point_a": None, "point_b": None}
        if not has_keys:
            if existing and existing.get("site_a_id") and (mode == "single" or existing.get("site_b_id")):
                return None
            raise ValueError(("Dịch vụ kênh (P2P / MetroWAN / MPLS…) cần chọn Điểm đầu (A) và Điểm cuối (B)" if mode == "two"
                              else "Dịch vụ này cần chọn Địa điểm lắp đặt của khách hàng") + " — cập nhật ứng dụng hoặc nhập trên web")
        try:
            a = int(d.get("site_a_id") or 0); b = int(d.get("site_b_id") or 0)
        except (TypeError, ValueError):
            a = b = 0
        if mode == "single":
            b = 0
            if not a:
                raise ValueError("Chọn Địa điểm lắp đặt cho dịch vụ")
        else:
            if not a or not b:
                raise ValueError("Chọn Điểm đầu (A) và Điểm cuối (B) cho dịch vụ kênh")
            if a == b:
                raise ValueError("Điểm đầu và Điểm cuối phải là 2 địa điểm khác nhau")
        q = _one(cur, "SELECT customer_id FROM quotations WHERE id=%s", (qid,))
        if not q: raise ValueError("Không tìm thấy báo giá")
        sites = {}
        for sid in [x for x in (a, b) if x]:
            s = _one(cur, "SELECT id, customer_id, site_name, address, province FROM customer_sites WHERE id=%s", (sid,))
            if not s or int(s["customer_id"]) != int(q["customer_id"]):
                raise ValueError("Điểm lắp đặt không thuộc khách hàng của báo giá")
            sites[sid] = s
        return {"site_a_id": a, "site_b_id": b or None, "point_a": site_label(sites[a])[:500],
                "point_b": site_label(sites[b])[:500] if b else None}

    def apply_endpoints(cur, qid, item_id, d, existing=None):
        vals = resolve_endpoints(cur, qid, d, existing)
        if vals is None: return
        cur.execute("UPDATE quotation_items SET site_a_id=%s, site_b_id=%s, point_a=%s, point_b=%s WHERE id=%s",
                    (vals["site_a_id"], vals["site_b_id"], vals["point_a"], vals["point_b"], item_id))

    def _site_en(cur, sid, label):
        """Ban tieng Anh "Ten diem — dia chi" cua 1 dia diem ("" neu khong dich duoc)."""
        if not sid or "I18N_TRANSLATE_MANY" not in ctx: return ""
        s = _one(cur, "SELECT site_name, address, province FROM customer_sites WHERE id=%s", (sid,))
        if not s: return ""
        addr = (s.get("address") or "").strip()
        prov = (s.get("province") or "").strip()
        if prov and unaccent(prov) not in unaccent(addr): addr = f"{addr}, {prov}" if addr else prov
        nm = (s.get("site_name") or "").strip()
        tr = ctx["I18N_TRANSLATE_MANY"](cur, [("address", addr), ("site", nm)])
        a_en = tr[0][0] or ""; n_en = tr[1][0] or nm
        return f"{n_en} — {a_en}" if a_en else ""

    def channel_points(cur, it):
        """Diem dau / diem cuoi (Viet + Anh) cua dong bao gia: dict point_a, point_a_en, point_b, point_b_en."""
        pa, pb = (it.get("point_a") or "").strip(), (it.get("point_b") or "").strip()
        if not pa:
            pa = (it.get("leasedline_install_address") or "").strip()
            pa_en = ""
            if pa and "I18N_TRANSLATE_MANY" in ctx:
                pa_en = ctx["I18N_TRANSLATE_MANY"](cur, [("address", pa)])[0][0] or ""
            return {"point_a": pa, "point_a_en": pa_en, "point_b": "", "point_b_en": ""}
        return {"point_a": pa, "point_a_en": _site_en(cur, it.get("site_a_id"), pa),
                "point_b": pb, "point_b_en": _site_en(cur, it.get("site_b_id"), pb) if pb else ""}

    def channel_text(cur, it):
        """(vi, en) cho cot dia chi gop cua bang gia hop dong: 1 diem -> dia chi; 2 diem -> "A: ... ↔ B: ..."."""
        p = channel_points(cur, it)
        if not p["point_b"]:
            return p["point_a"], p["point_a_en"]
        vi = f"A: {p['point_a']} ↔ B: {p['point_b']}"
        en = f"A: {p['point_a_en']} ↔ B: {p['point_b_en']}" if p["point_a_en"] and p["point_b_en"] else ""
        return vi, en

    def billing_of(it):
        """(section hop dong, so thang tra truoc) cua dong bao gia.
        Uu tien o "Hinh thuc tinh cuoc"; bao gia cu chua co thi doan theo noi dung."""
        bt = (it.get("billing_type") or "").strip()
        months = it.get("prepaid_months")
        txt = unaccent(" ".join(str(it.get(k) or "") for k in ("service_name", "spec", "notes")))
        unit = unaccent(it.get("unit") or "")
        if not bt:
            if "mot lan" in txt or unit in ("lan",):
                bt = "one_time"
            elif "tra truoc" in txt or unit in ("goi", "nam"):
                bt = "prepaid"
            else:
                bt = "monthly"
        if bt == "prepaid" and not months:
            m = re.search(r"(\d+)\s*thang", txt)
            months = int(m.group(1)) if m else (12 if unit == "nam" else None)
        return {"one_time": "install", "prepaid": "prepaid"}.get(bt, "monthly"), months

    ctx["endpoints_ensure"] = ensure
    ctx["group_two_endpoints"] = group_two_endpoints
    ctx["resolve_endpoints"] = resolve_endpoints
    ctx["apply_endpoints"] = apply_endpoints
    ctx["channel_text"] = channel_text
    ctx["channel_points"] = channel_points
    ctx["site_label_of"] = site_label
    ctx["billing_of"] = billing_of
    ctx["group_mode"] = group_mode
    ctx["bw_text"] = bw_text

    # ── API ──────────────────────────────────────────────────────────────
    def _crm_ok():
        return H("logged_in")() and H("has_module")("crm")

    def _fmt(rows):
        for r in rows:
            for k, v in list(r.items()):
                if hasattr(v, "isoformat"): r[k] = v.isoformat()[:10]
                elif v is not None and type(v).__name__ == "Decimal": r[k] = float(v)
        return rows

    @app.route("/crm/api/customers/<int:cid>/channels")
    def api_customer_channels(cid):
        """Kenh truyen (dong bao gia co diem A/B) cua khach hang.
        ?contract_id=: chi kenh cua bao gia goc hop dong do; ?site_id=: kenh di qua diem lap dat."""
        if not _crm_ok(): return jsonify({"ok": False}), 401
        if not ensure(): return jsonify({"ok": True, "data": []})
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            if "_qv_sales_ok" in ctx and not ctx["_qv_sales_ok"](cur, cid):
                return jsonify({"ok": False, "error": "Không có quyền"}), 403
            sql = """SELECT qi.id, qi.quotation_id, q.code AS quote_code, q.status AS quote_status, qi.service_name, qi.service_group,
                    qi.spec, qi.quantity, qi.unit, qi.line_total, qi.leasedline_bw_domestic, qi.leasedline_bw_intl, qi.leasedline_mpls,
                    qi.site_a_id, qi.site_b_id, qi.point_a, qi.point_b,
                    sa.site_code AS site_a_code, sa.site_name AS site_a_name, sb.site_code AS site_b_code, sb.site_name AS site_b_name,
                    (SELECT ct.id FROM contracts ct WHERE ct.quotation_id=q.id AND ct.parent_contract_id IS NULL ORDER BY ct.id LIMIT 1) AS contract_id,
                    (SELECT ct.contract_no FROM contracts ct WHERE ct.quotation_id=q.id AND ct.parent_contract_id IS NULL ORDER BY ct.id LIMIT 1) AS contract_no,
                    (SELECT ct.status FROM contracts ct WHERE ct.quotation_id=q.id AND ct.parent_contract_id IS NULL ORDER BY ct.id LIMIT 1) AS contract_status,
                    (SELECT w.wo_code FROM crm_work_orders w WHERE w.quote_item_id=qi.id ORDER BY w.id DESC LIMIT 1) AS wo_code,
                    (SELECT w.id FROM crm_work_orders w WHERE w.quote_item_id=qi.id ORDER BY w.id DESC LIMIT 1) AS wo_id,
                    (SELECT w.status FROM crm_work_orders w WHERE w.quote_item_id=qi.id ORDER BY w.id DESC LIMIT 1) AS wo_status
                FROM quotation_items qi JOIN quotations q ON qi.quotation_id=q.id
                LEFT JOIN customer_sites sa ON qi.site_a_id=sa.id LEFT JOIN customer_sites sb ON qi.site_b_id=sb.id
                WHERE q.customer_id=%s AND qi.site_a_id IS NOT NULL"""
            args = [cid]
            if request.args.get("contract_id"):
                sql += " AND q.id=(SELECT quotation_id FROM contracts WHERE id=%s)"
                args.append(request.args.get("contract_id"))
            if request.args.get("site_id"):
                sql += " AND (qi.site_a_id=%s OR qi.site_b_id=%s)"
                args += [request.args.get("site_id")] * 2
            if request.args.get("active") == "1":
                sql += " AND q.status IN ('approved','sent','accepted')"
            sql += " ORDER BY q.id DESC, qi.sort_order, qi.id"
            cur.execute(sql, args)
            rows = _fmt(cur.fetchall())
            # Thanh phan goi Combo (moi thanh phan la 1 tuyen trien khai rieng)
            if "combo_ensure" in ctx and ctx["combo_ensure"]():
                csql = """SELECT qi.id, c.id AS component_id, qi.quotation_id, q.code AS quote_code, q.status AS quote_status,
                        CONCAT(qi.service_name, ' — ', c.name) AS service_name, c.service_group, NULL AS spec, qi.quantity, qi.unit, qi.line_total,
                        c.bw_domestic AS leasedline_bw_domestic, c.bw_intl AS leasedline_bw_intl, c.mpls AS leasedline_mpls, c.isp,
                        c.site_a_id, c.site_b_id, c.point_a, c.point_b,
                        sa.site_code AS site_a_code, sa.site_name AS site_a_name, sb.site_code AS site_b_code, sb.site_name AS site_b_name,
                        (SELECT ct.id FROM contracts ct WHERE ct.quotation_id=q.id AND ct.parent_contract_id IS NULL ORDER BY ct.id LIMIT 1) AS contract_id,
                        (SELECT ct.contract_no FROM contracts ct WHERE ct.quotation_id=q.id AND ct.parent_contract_id IS NULL ORDER BY ct.id LIMIT 1) AS contract_no,
                        (SELECT ct.status FROM contracts ct WHERE ct.quotation_id=q.id AND ct.parent_contract_id IS NULL ORDER BY ct.id LIMIT 1) AS contract_status,
                        (SELECT w.wo_code FROM crm_work_orders w WHERE w.quote_component_id=c.id ORDER BY w.id DESC LIMIT 1) AS wo_code,
                        (SELECT w.id FROM crm_work_orders w WHERE w.quote_component_id=c.id ORDER BY w.id DESC LIMIT 1) AS wo_id,
                        (SELECT w.status FROM crm_work_orders w WHERE w.quote_component_id=c.id ORDER BY w.id DESC LIMIT 1) AS wo_status
                    FROM quotation_item_components c JOIN quotation_items qi ON c.item_id=qi.id JOIN quotations q ON qi.quotation_id=q.id
                    LEFT JOIN customer_sites sa ON c.site_a_id=sa.id LEFT JOIN customer_sites sb ON c.site_b_id=sb.id
                    WHERE q.customer_id=%s AND qi.is_combo=1 AND c.site_a_id IS NOT NULL"""
                cargs = [cid]
                if request.args.get("contract_id"):
                    csql += " AND q.id=(SELECT quotation_id FROM contracts WHERE id=%s)"; cargs.append(request.args.get("contract_id"))
                if request.args.get("site_id"):
                    csql += " AND (c.site_a_id=%s OR c.site_b_id=%s)"; cargs += [request.args.get("site_id")] * 2
                if request.args.get("active") == "1":
                    csql += " AND q.status IN ('approved','sent','accepted')"
                cur.execute(csql + " ORDER BY q.id DESC, qi.sort_order, c.sort_order", cargs)
                rows += _fmt(cur.fetchall())
        finally:
            cur.close(); c.close()
        return jsonify({"ok": True, "data": rows})

    @app.route("/crm/api/service-groups/two-endpoints")
    def api_two_endpoint_groups():
        """Ten + ma cac nhom dich vu can diem A/B (cho form bao gia web/app)."""
        if not _crm_ok(): return jsonify({"ok": False}), 401
        if not ensure(): return jsonify({"ok": True, "data": []})
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            cur.execute("SELECT id, code, name, endpoint_mode FROM crm_service_groups WHERE endpoint_mode IN ('single','two')")
            rows = cur.fetchall()
        finally:
            cur.close(); c.close()
        return jsonify({"ok": True, "data": rows})
