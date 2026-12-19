# -*- coding: utf-8 -*-
"""Bao gia - goi Combo nhieu dich vu thanh phan (12/2026).

  * quotation_items.is_combo: dong bao gia la goi Combo; gia tinh chung cho ca goi.
  * quotation_item_components: tung dich vu thanh phan (vai tro Chinh / Du phong / Khac, ten, nhom dich vu,
    nha cung cap ISP, bang thong trong nuoc / quoc te, MPLS, dia diem lap dat theo kieu nhom: 1 diem / A-B).
  * Hop dong: dong gia cua goi ghi tom tat thanh phan vao Bang thong (VI/EN) va dia diem.
  * WO kinh doanh: chon tung thanh phan de trien khai (crm_work_orders.quote_component_id).
"""
import time
from flask import request, jsonify

ROLES = {"main": ("Chính", "Main"), "backup": ("Dự phòng", "Backup"), "other": ("Thành phần", "Component")}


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
        if st["ok"]:
            return True
        if time.time() < st.get("retry", 0):
            return False
        c = get_db(); cur = c.cursor()
        ok = True
        try:
            cur.execute("SET SESSION lock_wait_timeout=5")
            _col(cur, "quotation_items", "is_combo", "TINYINT(1) NOT NULL DEFAULT 0")
            _col(cur, "crm_work_orders", "quote_component_id", "INT NULL")
            cur.execute("""CREATE TABLE IF NOT EXISTS quotation_item_components (
                id INT AUTO_INCREMENT PRIMARY KEY,
                item_id INT NOT NULL,
                sort_order INT NOT NULL DEFAULT 0,
                role VARCHAR(10) NOT NULL DEFAULT 'main',
                name VARCHAR(255) NOT NULL,
                service_group VARCHAR(150) NULL,
                isp VARCHAR(100) NULL,
                bw_domestic VARCHAR(50) NULL,
                bw_intl VARCHAR(50) NULL,
                mpls TINYINT(1) NOT NULL DEFAULT 0,
                site_a_id INT NULL, site_b_id INT NULL,
                point_a VARCHAR(500) NULL, point_b VARCHAR(500) NULL,
                notes VARCHAR(500) NULL,
                KEY idx_item (item_id)) DEFAULT CHARSET=utf8mb4""")
            c.commit()
        except Exception as e:
            ok = False
            app.logger.warning("Combo: khong cap nhat duoc CSDL: %s", e)
        finally:
            try:
                cur.close(); c.close()
            except Exception:
                pass
        st["ok"] = ok
        if not ok: st["retry"] = time.time() + 300
        return ok

    def _one(cur, sql, args):
        cur.execute(sql, args)
        r = cur.fetchone()
        if r is None: return None
        return r if isinstance(r, dict) else {d[0]: v for d, v in zip(cur.description, r)}

    def save_components(cur, qid, item_id, d):
        """Ghi goi Combo cua dong bao gia (neu body co is_combo / components). ValueError neu sai."""
        if not ensure() or ("is_combo" not in d and "components" not in d):
            return
        is_combo = bool(d.get("is_combo"))
        comps = d.get("components") or []
        cur.execute("UPDATE quotation_items SET is_combo=%s WHERE id=%s", (1 if is_combo else 0, item_id))
        cur.execute("DELETE FROM quotation_item_components WHERE item_id=%s", (item_id,))
        if not is_combo:
            return
        if len(comps) < 2:
            raise ValueError("Gói Combo cần ít nhất 2 dịch vụ thành phần")
        q = _one(cur, "SELECT customer_id FROM quotations WHERE id=%s", (qid,))
        mode_of = ctx.get("group_mode")
        label = ctx.get("site_label_of")
        for i, cp in enumerate(comps):
            name = (cp.get("name") or "").strip()
            if not name:
                raise ValueError(f"Thành phần {i + 1}: nhập tên dịch vụ")
            grp = (cp.get("service_group") or "").strip()
            mode = mode_of(cur, grp) if mode_of and grp else "none"
            a = int(cp.get("site_a_id") or 0) or None
            b = int(cp.get("site_b_id") or 0) or None
            if mode == "single":
                b = None
                if not a: raise ValueError(f"Thành phần “{name}”: chọn địa điểm lắp đặt")
            elif mode == "two":
                if not a or not b: raise ValueError(f"Thành phần “{name}”: chọn Điểm đầu (A) và Điểm cuối (B)")
                if a == b: raise ValueError(f"Thành phần “{name}”: Điểm đầu và Điểm cuối phải khác nhau")
            pts = {}
            for k, sid in (("a", a), ("b", b)):
                if not sid:
                    pts[k] = None; continue
                s = _one(cur, "SELECT id, customer_id, site_name, address, province FROM customer_sites WHERE id=%s", (sid,))
                if not s or int(s["customer_id"]) != int(q["customer_id"]):
                    raise ValueError(f"Thành phần “{name}”: địa điểm không thuộc khách hàng")
                pts[k] = (label(s) if label else s.get("site_name") or s.get("address"))[:500]
            role = cp.get("role") if cp.get("role") in ROLES else ("main" if i == 0 else "backup")
            cur.execute("""INSERT INTO quotation_item_components (item_id, sort_order, role, name, service_group, isp, bw_domestic, bw_intl,
                mpls, site_a_id, site_b_id, point_a, point_b, notes) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (item_id, i, role, name[:255], grp[:150] or None, (cp.get("isp") or "").strip()[:100] or None,
                 (cp.get("bw_domestic") or "").strip()[:50] or None, (cp.get("bw_intl") or "").strip()[:50] or None,
                 1 if cp.get("mpls") else 0, a, b, pts["a"], pts["b"], (cp.get("notes") or "").strip()[:500] or None))

    def components_of(cur, item_ids):
        """{item_id: [components]}"""
        if not item_ids or not ensure():
            return {}
        cur.execute(f"SELECT * FROM quotation_item_components WHERE item_id IN ({','.join(['%s'] * len(item_ids))}) ORDER BY item_id, sort_order, id",
                    list(item_ids))
        out = {}
        for r in cur.fetchall():
            r = r if isinstance(r, dict) else {d[0]: v for d, v in zip(cur.description, r)}
            out.setdefault(r["item_id"], []).append(r)
        return out

    def combo_text(cur, comps):
        """Tom tat goi Combo cho hop dong: dict bandwidth/bandwidth_en/point_a/point_b (Viet + Anh)."""
        bw_text = ctx.get("bw_text") or (lambda d, i, m=False: ("", ""))
        vi, en, pa, pb = [], [], [], []
        for cp in comps:
            r_vi, r_en = ROLES.get(cp.get("role"), ROLES["other"])
            b_vi, b_en = bw_text(cp.get("bw_domestic"), cp.get("bw_intl"), cp.get("mpls"))
            isp = f" ({cp['isp']})" if cp.get("isp") else ""
            vi.append(f"{r_vi}{isp}: {b_vi}" if b_vi else f"{r_vi}{isp}: {cp.get('name')}")
            en.append(f"{r_en}{isp}: {b_en}" if b_en else f"{r_en}{isp}: {cp.get('name')}")
            if cp.get("point_a") and cp["point_a"] not in pa: pa.append(cp["point_a"])
            if cp.get("point_b") and cp["point_b"] not in pb: pb.append(cp["point_b"])
        return {"bandwidth": "; ".join(vi)[:600], "bandwidth_en": "; ".join(en)[:600],
                "point_a": " / ".join(pa)[:500], "point_b": " / ".join(pb)[:500]}

    # Thanh phan -> dict gon (JSON) cho form sua dong bao gia
    app.jinja_env.filters["combo_js"] = lambda cp: {k: cp.get(k) for k in (
        "role", "name", "service_group", "isp", "bw_domestic", "bw_intl", "mpls", "site_a_id", "site_b_id", "notes")}

    ctx["combo_ensure"] = ensure
    ctx["combo_save"] = save_components
    ctx["combo_components_of"] = components_of
    ctx["combo_text"] = combo_text
    ctx["COMBO_ROLES"] = ROLES
