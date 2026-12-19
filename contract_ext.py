# -*- coding: utf-8 -*-
"""Mo rong Hop dong (11/2026):
  * Ho so phap nhan khach hang (customers.legal_json) - nguon tu dien "Ben A"
    cho hop dong & phu luc; luu hop dong thi dong bo nguoc ve ho so.
  * build_party_a(): ghep thong tin phap nhan (ho so KH > HD gan nhat > thong tin
    co ban KH) + tu dich cac o tieng Anh con trong (contract_i18n).
  * default_install(): nguoi lien he chinh + dia chi lap dat (site/KH).
  * Goi y so hop dong tiep theo theo mau cua hop dong gan nhat.
  * Gia han hop dong: cap nhat ngay het han ngay, luu lich su (contract_renewals).
  * Hop dong vien thong: tu tao "Phu luc 01" di kem (contracts.bundled=1) chua bang
    gia/thiet bi theo mau phu luc; phu luc kem trinh duyet/ky cung hop dong goc.
"""
import calendar
import datetime
import json
import re
import time
from flask import request, jsonify, session

PARTY_A_KEYS = ["org_name", "org_name_en", "legal_rep_name", "legal_rep_name_en", "legal_rep_title", "legal_rep_title_en",
                "legal_rep_dob", "id_number", "biz_reg_no", "biz_reg_issue_place", "biz_reg_issue_place_en",
                "biz_reg_issue_date", "address", "address_en", "phone", "email", "tax_code", "bank_account",
                "bank_name", "bank_name_en", "bank_branch", "bank_branch_en"]
# o tieng Viet -> (o tieng Anh, loai noi dung de dich)
EN_PAIRS = {"org_name": ("org_name_en", "org_name"), "legal_rep_name": ("legal_rep_name_en", "person"),
            "legal_rep_title": ("legal_rep_title_en", "title"), "biz_reg_issue_place": ("biz_reg_issue_place_en", "issue_place"),
            "address": ("address_en", "address"), "bank_name": ("bank_name_en", "bank"), "bank_branch": ("bank_branch_en", "branch")}
RENEW_STATUSES = ("active", "expired")


def add_months(d, n):
    y, m = divmod(d.month - 1 + n, 12)
    y += d.year; m += 1
    return datetime.date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


# ── Gia tri hop dong theo chu ky tinh cuoc tung dong (12/2026) ─────────────────────────────────────
# Bang gia hop dong / phu luc co 3 muc:
#   install  = THU MOT LAN, khong lap lai (phi lap dat, thiet bi, goi tron goi)  -> tinh 1 lan
#   monthly  = cuoc HANG THANG                                                    -> x so thang hieu luc
#   prepaid  = TRA TRUOC THEO CHU KY N thang (nam = 12), thu 1 lan moi chu ky      -> x so chu ky trong thoi han
# Truoc day cong thang Thanh tien moi dong -> cuoc thang, cuoc nam, phi 1 lan bi danh dong nhu nhau.
DEFAULT_TERM = 12


def term_months(start, end):
    """So thang hieu luc tu ngay bat dau -> ngay het han; thieu ngay -> None."""
    if not start or not end: return None
    if isinstance(start, datetime.datetime): start = start.date()
    if isinstance(end, datetime.datetime): end = end.date()
    return max(1, int(round((end - start).days / 30.4375)))


def item_value(section, amount, months, term):
    """Gia tri 1 dong bang gia trong thoi han `term` thang (chua VAT)."""
    a = float(amount or 0)
    if section == "monthly": return a * term
    if section == "prepaid":
        n = int(months or 0) or 12
        return a * max(1, -(-term // n))          # so chu ky bat dau trong thoi han (lam tron len)
    return a                                         # install / thu mot lan


def _rows(cur, sql, params):
    cur.execute(sql, params)
    rows = cur.fetchall()
    if rows and not isinstance(rows[0], dict):
        cols = [d[0] for d in cur.description]
        rows = [dict(zip(cols, r)) for r in rows]
    return rows


def contract_breakdown(cur, cid, has_bundled=True):
    """Gia tri hop dong / phu luc → {one_time, mrc, term, estimated, total, n}.
    HD goc: gom ca PL01 kem + phu luc da ky (moi phu luc theo thoi han rieng, khong co thi theo HD goc).
    mrc = cuoc dinh ky quy ra 1 thang (cuoc thang + goi chu ky / so thang)."""
    bcol = "bundled" if has_bundled else "0 AS bundled"
    ct = _rows(cur, f"SELECT id, parent_contract_id, start_date, end_date, status, {bcol} FROM contracts WHERE id=%s", (cid,))
    if not ct: return None
    ct = ct[0]
    members = [ct]
    if not ct["parent_contract_id"]:
        members += _rows(cur, f"""SELECT id, parent_contract_id, start_date, end_date, status, {bcol} FROM contracts
            WHERE parent_contract_id=%s AND ({'bundled=1 OR ' if has_bundled else ''}status IN ('active','expired'))""", (cid,))
        parent = ct
    else:
        parent = (_rows(cur, "SELECT id, start_date, end_date FROM contracts WHERE id=%s", (ct["parent_contract_id"],)) or [ct])[0]
    out = {"one_time": 0.0, "mrc": 0.0, "total": 0.0, "n": 0, "term": None, "estimated": False}
    for m in members:
        own = None if m.get("bundled") else term_months(m.get("start_date"), m.get("end_date"))
        t = own or term_months(parent.get("start_date"), parent.get("end_date"))
        if m["id"] == cid: out["term"] = t
        items = _rows(cur, "SELECT section, amount, months FROM contract_pricing_items WHERE contract_id=%s", (m["id"],))
        if not items: continue
        if not t and any(i["section"] in ("monthly", "prepaid") for i in items): out["estimated"] = True
        tt = t or DEFAULT_TERM
        for i in items:
            out["n"] += 1
            a = float(i["amount"] or 0)
            out["total"] += item_value(i["section"], a, i.get("months"), tt)
            if i["section"] == "monthly": out["mrc"] += a
            elif i["section"] == "prepaid": out["mrc"] += a / (int(i.get("months") or 0) or 12)
            else: out["one_time"] += a
    if out["term"] is None: out["term"] = term_months(parent.get("start_date"), parent.get("end_date"))
    for k in ("one_time", "mrc", "total"): out[k] = round(out[k])
    return out


def init(app, ctx):
    H = lambda n: ctx[n]
    st = {"ok": False}

    def get_db():
        return H("get_db")()

    def ensure():
        """Them cot/bang neu thieu; True khi san sang. lock_wait_timeout ngan de khong treo request."""
        if st["ok"]:
            return True
        if time.time() < st.get("retry", 0):
            return False
        c = get_db(); cur = c.cursor()
        ok = True
        try:
            cur.execute("SET SESSION lock_wait_timeout=5")
        except Exception:
            pass
        try:
            cur.execute("SHOW COLUMNS FROM customers LIKE 'legal_json'")
            if not cur.fetchall():
                cur.execute("ALTER TABLE customers ADD COLUMN legal_json TEXT NULL")
        except Exception as e:
            ok = False
            app.logger.warning("Khong them duoc cot customers.legal_json: %s", e)
        cur.execute("""CREATE TABLE IF NOT EXISTS contract_renewals (
            id INT AUTO_INCREMENT PRIMARY KEY, contract_id INT NOT NULL, old_end_date DATE NULL, new_end_date DATE NOT NULL,
            months INT NULL, notes VARCHAR(500), created_by INT, created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            KEY idx_ct (contract_id)) DEFAULT CHARSET=utf8mb4""")
        try:
            for col, ddl in (("value_one_time", "DECIMAL(18,2) DEFAULT NULL COMMENT 'Thu mot lan'"),
                             ("value_mrc", "DECIMAL(18,2) DEFAULT NULL COMMENT 'Cuoc dinh ky quy thang'"),
                             ("value_term", "INT DEFAULT NULL COMMENT 'So thang tinh gia tri'"),
                             ("value_estimated", "TINYINT(1) NOT NULL DEFAULT 0 COMMENT '1 = chua co ngay, tam tinh 12 thang'")):
                cur.execute("SHOW COLUMNS FROM contracts LIKE %s", (col,))
                if not cur.fetchall():
                    cur.execute(f"ALTER TABLE contracts ADD COLUMN {col} {ddl}")
        except Exception as e:
            ok = False
            app.logger.warning("Khong them duoc cot gia tri hop dong: %s", e)
        try:
            cur.execute("SHOW COLUMNS FROM contracts LIKE 'bundled'")
            if not cur.fetchall():
                cur.execute("ALTER TABLE contracts ADD COLUMN bundled TINYINT(1) NOT NULL DEFAULT 0")
        except Exception as e:
            ok = False
            app.logger.warning("Khong them duoc cot contracts.bundled: %s", e)
        c.commit(); cur.close(); c.close()
        st["ok"] = ok
        if not ok: st["retry"] = time.time() + 300
        return ok

    def _json(v):
        try:
            d = json.loads(v or "{}")
            return d if isinstance(d, dict) else {}
        except Exception:
            return {}

    # ── Ben A ────────────────────────────────────────────────────────────
    def customer_legal(cur, customer_id):
        ensure()
        cur.execute("SELECT * FROM customers WHERE id=%s", (customer_id,))
        cu = cur.fetchone() or {}
        return cu, _json(cu.get("legal_json"))

    def fill_en(cur, pa):
        """Dich cac o tieng Anh con trong (khong ghi de o da co)."""
        todo = [(vi, en, kind) for vi, (en, kind) in EN_PAIRS.items() if (pa.get(vi) or "").strip() and not (pa.get(en) or "").strip()]
        if not todo or "I18N_TRANSLATE_MANY" not in ctx:
            return pa
        res = ctx["I18N_TRANSLATE_MANY"](cur, [(kind, pa[vi]) for vi, en, kind in todo])
        for (vi, en, kind), (txt, method) in zip(todo, res):
            if txt:
                pa[en] = txt
        return pa

    def build_party_a(cur, customer_id, base=None, exclude_contract_id=None):
        """Ho so KH (uu tien) > base (vd HD goc cua phu luc) > HD gan nhat cung KH > thong tin co ban KH."""
        cu, legal = customer_legal(cur, customer_id)
        pa = {}
        prev = {}
        if base is None:
            cur.execute("""SELECT party_a_json FROM contracts WHERE customer_id=%s AND id<>%s
                AND party_a_json IS NOT NULL AND party_a_json NOT IN ('', '{}') ORDER BY id DESC LIMIT 1""",
                        (customer_id, exclude_contract_id or 0))
            r = cur.fetchone()
            prev = _json(r["party_a_json"]) if r else {}
        else:
            prev = dict(base)
        basic = {"org_name": cu.get("name") or "", "tax_code": cu.get("tax_code") or "", "address": cu.get("address") or ""}
        for k in PARTY_A_KEYS:
            for src in (legal, prev, basic):
                v = src.get(k)
                if v not in (None, ""):
                    pa[k] = v
                    break
            pa.setdefault(k, "")
        # tieng Anh cu khong con khop ban tieng Viet moi (vd KH doi ten) -> dich lai
        for vi, (en, kind) in EN_PAIRS.items():
            src_vi = next((s.get(vi) for s in (legal, prev) if s.get(vi)), None)
            if src_vi and pa.get(vi) and src_vi != pa.get(vi) and not legal.get(en):
                pa[en] = ""
        return fill_en(cur, pa)

    def default_install(cur, customer_id):
        cur.execute("""SELECT full_name, phone, email FROM contacts WHERE customer_id=%s
            ORDER BY is_primary DESC, id LIMIT 1""", (customer_id,))
        ct = cur.fetchone() or {}
        addr = ""
        try:
            cur.execute("SELECT address FROM customer_sites WHERE customer_id=%s AND COALESCE(address,'')<>'' ORDER BY id LIMIT 1", (customer_id,))
            s = cur.fetchone()
            addr = (s or {}).get("address") or ""
        except Exception:
            pass
        if not addr:
            cur.execute("SELECT COALESCE(NULLIF(install_address,''), address) a FROM customers WHERE id=%s", (customer_id,))
            r = cur.fetchone() or {}
            addr = r.get("a") or ""
        addr_en = ""
        if addr and "I18N_TRANSLATE_MANY" in ctx:
            addr_en = ctx["I18N_TRANSLATE_MANY"](cur, [("address", addr)])[0][0] or ""
        return {"install_contact_name": ct.get("full_name") or "", "install_contact_phone": ct.get("phone") or "",
                "install_contact_email": ct.get("email") or "", "install_address": addr, "install_address_en": addr_en}

    def save_legal_from_party_a(cur, customer_id, pa):
        """Dong bo nguoc: Ben A vua luu tren hop dong -> ho so phap nhan KH (de lan sau tu dien)."""
        ensure()
        _, legal = customer_legal(cur, customer_id)
        changed = False
        for k in PARTY_A_KEYS:
            v = (pa.get(k) or "").strip() if isinstance(pa.get(k), str) else pa.get(k)
            if v not in (None, "") and legal.get(k) != v:
                legal[k] = v; changed = True
        if changed:
            cur.execute("UPDATE customers SET legal_json=%s WHERE id=%s", (json.dumps(legal, ensure_ascii=False), customer_id))
        return changed

    def learn_contract(cur, pa, d):
        if "I18N_LEARN" not in ctx:
            return 0
        pairs = [(kind, pa.get(vi), pa.get(en)) for vi, (en, kind) in EN_PAIRS.items() if kind != "person"]
        pairs.append(("address", d.get("install_address"), d.get("install_address_en")))
        for key in ("install_items", "monthly_items", "prepaid_items"):
            for it in d.get(key) or []:
                pairs += [("item", it.get("item_name"), it.get("item_name_en")), ("unit", it.get("unit"), it.get("unit_en")),
                          ("note", it.get("note"), it.get("note_en")), ("address", it.get("site_address"), it.get("site_address_en"))]
        for eq in d.get("equipment") or []:
            pairs += [("item", eq.get("device_name"), eq.get("device_name_en")), ("note", eq.get("description"), eq.get("description_en")),
                      ("unit", eq.get("unit"), eq.get("unit_en")), ("note", eq.get("note"), eq.get("note_en"))]
        return ctx["I18N_LEARN"](cur, pairs, session.get("user_id"))

    def suggest_contract_no(cur):
        cur.execute("SELECT contract_no FROM contracts WHERE parent_contract_id IS NULL AND COALESCE(contract_no,'')<>'' ORDER BY id DESC LIMIT 1")
        r = cur.fetchone()
        last = (r or {}).get("contract_no") or ""
        y = datetime.date.today().year
        if not last:
            return f"001/{y}/HĐDV-LWT"
        m = list(re.finditer(r"\d+", last))
        if not m:
            return ""
        # so thu tu: cum so dau tien khong phai nam; neu nam trong so cu khac nam nay -> reset ve 1
        seq = next((x for x in m if not (len(x.group()) == 4 and 2000 <= int(x.group()) <= 2100)), None)
        if not seq:
            return ""
        yr = next((x for x in m if len(x.group()) == 4 and 2000 <= int(x.group()) <= 2100), None)
        n = int(seq.group()) + 1
        if yr and int(yr.group()) != y:
            n = 1
        out = last[:seq.start()] + str(n).zfill(len(seq.group())) + last[seq.end():]
        if yr and int(yr.group()) != y:
            off = len(str(n).zfill(len(seq.group()))) - len(seq.group()) if yr.start() > seq.start() else 0
            out = out[:yr.start() + off] + str(y) + out[yr.end() + off:]
        return out

    def addendum_no_for(cur, parent):
        cur.execute("SELECT COUNT(*) AS n FROM contracts WHERE parent_contract_id=%s", (parent["id"],))
        r = cur.fetchone()
        n = (r["n"] if isinstance(r, dict) else r[0]) + 1
        nn = str(n).zfill(2)
        base = (parent.get("contract_no") or "").strip()
        return nn, (f"{base}/PL{nn}" if base else f"PL{nn}")

    def get_bundled(cur, main_id):
        if not ensure(): return None
        cur.execute("SELECT id, contract_no, addendum_no, status FROM contracts WHERE parent_contract_id=%s AND bundled=1 ORDER BY id LIMIT 1", (main_id,))
        return cur.fetchone()

    def create_bundled_appendix(cur, main_id, user_id, move_items=True):
        """Tao Phu luc 01 di kem hop dong vien thong (cung trang thai, trinh duyet/ky cung).
        move_items: chuyen bang gia + thiet bi cua HD goc sang phu luc (mau phu luc moi in bang gia)."""
        if not ensure(): raise ValueError("CSDL chưa sẵn sàng (đang cập nhật cột), thử lại sau ít phút")
        cur.execute("SELECT * FROM contracts WHERE id=%s", (main_id,))
        m = cur.fetchone()
        if not m: raise ValueError("Không tìm thấy hợp đồng")
        if m.get("parent_contract_id"): raise ValueError("Đây là phụ lục, không tạo phụ lục kèm")
        ex = get_bundled(cur, main_id)
        if ex: return ex["id"]
        nn, no = addendum_no_for(cur, m)
        cols = ["contract_no", "addendum_no", "parent_contract_id", "customer_id", "quotation_id", "site_id", "status",
                "template_lang", "party_a_json", "install_contact_name", "install_address", "install_address_en",
                "install_contact_phone", "install_contact_email", "payment_cycle", "sla_uptime", "signed_date",
                "start_date", "end_date", "created_by", "bundled"]
        vals = [no, nn, main_id, m["customer_id"], m.get("quotation_id"), m.get("site_id"), m["status"],
                m.get("template_lang") or "bilingual", m.get("party_a_json"), m.get("install_contact_name"),
                m.get("install_address"), m.get("install_address_en") or "", m.get("install_contact_phone"),
                m.get("install_contact_email"), m.get("payment_cycle"), m.get("sla_uptime"), m.get("signed_date"),
                m.get("start_date"), m.get("end_date"), user_id, 1]
        cur.execute(f"INSERT INTO contracts ({','.join(cols)}) VALUES ({','.join(['%s'] * len(cols))})", vals)
        pid = cur.lastrowid
        if move_items:
            cur.execute("UPDATE contract_pricing_items SET contract_id=%s WHERE contract_id=%s", (pid, main_id))
            cur.execute("UPDATE contract_equipment SET contract_id=%s WHERE contract_id=%s", (pid, main_id))
        recalc_value(cur, pid)   # PL01 = bang gia vua chuyen sang; HD goc tinh lai (goc + PL01)
        return pid

    def recalc_value(cur, cid):
        """Tinh lai gia tri hop dong / phu luc theo chu ky tung dong (contract_breakdown): thu 1 lan + cuoc thang x so thang
        + goi chu ky x so chu ky. HD goc gom PL01 kem + phu luc da ky. Chua co dong bang gia nao (HD cu go tay) -> giu nguyen.
        Phu luc doi -> HD goc tinh lai. Tra ve gia tri moi / None."""
        b = contract_breakdown(cur, cid, ensure())
        if not b: return None
        if b["n"]:
            cur.execute("""UPDATE contracts SET total_value=%s, value_one_time=%s, value_mrc=%s, value_term=%s, value_estimated=%s
                WHERE id=%s""", (b["total"], b["one_time"], b["mrc"], b["term"], 1 if b["estimated"] else 0, cid))
        _p = _rows(cur, "SELECT parent_contract_id FROM contracts WHERE id=%s", (cid,))
        if _p and _p[0]["parent_contract_id"]:
            recalc_value(cur, _p[0]["parent_contract_id"])
        return b["total"] if b["n"] else None

    ctx["contract_recalc_value"] = recalc_value
    ctx["contract_breakdown"] = lambda cur, cid: contract_breakdown(cur, cid, ensure())
    ctx["contract_item_value"] = item_value
    ctx["contract_term_months"] = term_months
    ctx["contract_ext_ensure"] = ensure
    ctx["get_bundled_appendix"] = get_bundled
    ctx["create_bundled_appendix"] = create_bundled_appendix
    ctx["addendum_no_for"] = addendum_no_for
    ctx["build_party_a"] = build_party_a
    ctx["default_install"] = default_install
    ctx["save_legal_from_party_a"] = save_legal_from_party_a
    ctx["learn_contract_translations"] = learn_contract
    ctx["suggest_contract_no"] = suggest_contract_no

    # ── API ──────────────────────────────────────────────────────────────
    def _crm_ok():
        return H("logged_in")() and H("has_module")("crm")

    @app.route("/crm/api/customers/<int:cid>/legal", methods=["GET", "PUT"])
    def api_customer_legal(cid):
        if not _crm_ok(): return jsonify({"ok": False}), 401
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            cu, legal = customer_legal(cur, cid)
            if not cu: return jsonify({"ok": False, "error": "Không tìm thấy khách hàng"}), 404
            if request.method == "PUT":
                if H("is_readonly")(): return jsonify({"ok": False, "error": "Tài khoản chỉ xem"}), 403
                d = request.json or {}
                new = {k: (str(d.get(k) or "").strip()) for k in PARTY_A_KEYS if k in d}
                legal.update(new)
                cur.execute("UPDATE customers SET legal_json=%s WHERE id=%s", (json.dumps(legal, ensure_ascii=False), cid))
                learn_contract(cur, legal, {})
                c.commit()
                H("log_action")("Cập nhật hồ sơ pháp nhân KH", "customers", cid)
            pa = build_party_a(cur, cid)
            return jsonify({"ok": True, "legal": legal, "party_a": pa, "install": default_install(cur, cid)})
        finally:
            cur.close(); c.close()

    @app.route("/crm/api/contracts/next-no")
    def api_contract_next_no():
        if not _crm_ok(): return jsonify({"ok": False}), 401
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            return jsonify({"ok": True, "contract_no": suggest_contract_no(cur)})
        finally:
            cur.close(); c.close()

    @app.route("/crm/api/contracts/<int:cid>/renew", methods=["POST"])
    def api_contract_renew(cid):
        if not _crm_ok(): return jsonify({"ok": False}), 401
        if H("is_readonly")(): return jsonify({"ok": False, "error": "Tài khoản chỉ xem"}), 403
        ensure()
        d = request.json or {}
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            cur.execute("SELECT id, contract_no, status, start_date, end_date, customer_id, parent_contract_id FROM contracts WHERE id=%s", (cid,))
            ct = cur.fetchone()
            if not ct: return jsonify({"ok": False, "error": "Không tìm thấy hợp đồng"}), 404
            if ct.get("parent_contract_id"):
                return jsonify({"ok": False, "error": "Gia hạn trên hợp đồng gốc, không gia hạn phụ lục"})
            if ct["status"] not in RENEW_STATUSES:
                return jsonify({"ok": False, "error": "Chỉ gia hạn hợp đồng đang hiệu lực hoặc đã hết hạn"})
            if "_qv_sales_ok" in ctx and not ctx["_qv_sales_ok"](cur, ct["customer_id"]):
                return jsonify({"ok": False, "error": "Không có quyền với khách hàng này"}), 403
            old_end = ct.get("end_date")
            if isinstance(old_end, datetime.datetime): old_end = old_end.date()
            months = None
            if d.get("new_end_date"):
                try:
                    new_end = datetime.date.fromisoformat(str(d["new_end_date"])[:10])
                except ValueError:
                    return jsonify({"ok": False, "error": "Ngày hết hạn mới không hợp lệ"})
            else:
                try:
                    months = int(d.get("months") or 0)
                except (TypeError, ValueError):
                    months = 0
                if months <= 0 or months > 120:
                    return jsonify({"ok": False, "error": "Chọn số tháng gia hạn (1–120)"})
                base = old_end or datetime.date.today()
                new_end = add_months(base, months)
            if old_end and new_end <= old_end:
                return jsonify({"ok": False, "error": f"Ngày hết hạn mới phải sau ngày hết hạn hiện tại ({old_end:%d/%m/%Y})"})
            notes = (d.get("notes") or "").strip()[:500]
            cur.execute("""INSERT INTO contract_renewals (contract_id, old_end_date, new_end_date, months, notes, created_by)
                VALUES (%s,%s,%s,%s,%s,%s)""", (cid, old_end, new_end, months, notes, session.get("user_id")))
            cur.execute("UPDATE contracts SET end_date=%s, status='active' WHERE id=%s", (new_end, cid))
            recalc_value(cur, cid)          # thoi han dai hon -> cuoc thang / goi chu ky tinh them
            c.commit()
        finally:
            cur.close(); c.close()
        msg = f"Gia hạn HĐ {ct['contract_no']}: {old_end:%d/%m/%Y} → {new_end:%d/%m/%Y}" if old_end else f"Gia hạn HĐ {ct['contract_no']} đến {new_end:%d/%m/%Y}"
        H("log_action")(msg, "contracts", cid)
        try:
            H("notify_roles")(["admin", "director", "sales_manager"], "contract", "Hợp đồng được gia hạn",
                              msg + (f" — {notes}" if notes else ""), f"/crm/contracts/{cid}", exclude_user_id=session.get("user_id"))
        except Exception:
            pass
        return jsonify({"ok": True, "new_end_date": new_end.isoformat()})

    @app.route("/crm/api/contracts/<int:cid>/bundle-appendix", methods=["POST"])
    def api_contract_bundle_appendix(cid):
        """HD vien thong cu (nhap) chua co Phu luc 01 kem: tao phu luc va chuyen bang gia/thiet bi sang."""
        if not _crm_ok(): return jsonify({"ok": False}), 401
        if H("is_readonly")(): return jsonify({"ok": False, "error": "Tài khoản chỉ xem"}), 403
        ensure()
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            cur.execute("SELECT id, status, customer_id, quotation_id, parent_contract_id FROM contracts WHERE id=%s", (cid,))
            ct = cur.fetchone()
            if not ct: return jsonify({"ok": False, "error": "Không tìm thấy hợp đồng"}), 404
            if ct.get("parent_contract_id"): return jsonify({"ok": False, "error": "Đây là phụ lục"})
            if ct["status"] != "draft": return jsonify({"ok": False, "error": "Chỉ tạo phụ lục kèm khi hợp đồng còn Nháp"})
            if H("quotation_contract_kind")(cur, ct.get("quotation_id")) != "telecom":
                return jsonify({"ok": False, "error": "Chỉ hợp đồng dịch vụ viễn thông có phụ lục kèm"})
            if "_qv_sales_ok" in ctx and not ctx["_qv_sales_ok"](cur, ct["customer_id"]):
                return jsonify({"ok": False, "error": "Không có quyền với khách hàng này"}), 403
            try:
                pid = create_bundled_appendix(cur, cid, session.get("user_id"))
            except ValueError as e:
                return jsonify({"ok": False, "error": str(e)})
            c.commit()
        finally:
            cur.close(); c.close()
        H("log_action")(f"Tạo phụ lục kèm cho HĐ {cid}", "contracts", pid)
        return jsonify({"ok": True, "id": pid})

    @app.route("/crm/api/contracts/<int:cid>/renewals")
    def api_contract_renewals(cid):
        if not _crm_ok(): return jsonify({"ok": False}), 401
        ensure()
        c = get_db(); cur = c.cursor(dictionary=True)
        try:
            cur.execute("""SELECT r.*, u.full_name as created_by_name FROM contract_renewals r
                LEFT JOIN users u ON r.created_by=u.id WHERE r.contract_id=%s ORDER BY r.id DESC""", (cid,))
            rows = cur.fetchall()
        finally:
            cur.close(); c.close()
        for r in rows:
            for k in ("old_end_date", "new_end_date", "created_at"):
                if r.get(k) is not None: r[k] = r[k].strftime("%Y-%m-%d %H:%M" if k == "created_at" else "%Y-%m-%d")
        return jsonify({"ok": True, "data": rows})
