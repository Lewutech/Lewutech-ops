# -*- coding: utf-8 -*-
"""Cấu hình chung cho quản trị (12/2026): Danh mục ngân hàng + Tỷ giá ngoại tệ (USD) cho báo giá.

Bảng:
  banks           danh mục ngân hàng (tên viết tắt, tên tiếng Việt / tiếng Anh, SWIFT) — gợi ý khi nhập
                  ngân hàng ở Hồ sơ pháp nhân KH / Bên A hợp đồng, tự điền tên tiếng Anh.
  exchange_rates  lịch sử tỷ giá (mua tiền mặt, mua chuyển khoản, bán) theo nguồn (vcb | manual).
  app_settings    khóa / giá trị cấu hình chung (fx_*).
  quotations      thêm currency, fx_rate, fx_date, fx_source (báo giá bằng USD; số tiền lưu vẫn là VND).

Tự cập nhật tỷ giá: một luồng nền (chạy trong tiến trình chính của Gunicorn khi preload_app) kiểm tra mỗi
10 phút; quá `fx_interval_hours` kể từ lần lấy gần nhất thì tải tỷ giá Vietcombank. GET_LOCK của MySQL
bảo đảm chỉ 1 tiến trình tải. Tắt luồng: biến môi trường WMS_FX_AUTO=0. Chạy tay: `python3 fx_bank.py update`.
"""
import datetime as _dt
import json
import os
import re
import threading
import time
import urllib.request
import xml.etree.ElementTree as ET

from flask import jsonify, request, session

VCB_XML = "https://portal.vietcombank.com.vn/Usercontrols/TVPortal.TyGia/pXML.aspx?b=10"
RATE_TYPES = {"buy_transfer": "Mua chuyển khoản", "sell": "Bán ra", "buy_cash": "Mua tiền mặt"}
DEFAULTS = {
    "fx_source": "vcb",            # vcb | manual
    "fx_rate_type": "buy_transfer",  # cột tỷ giá dùng cho báo giá
    "fx_auto": "1",
    "fx_interval_hours": "4",
    "fx_adjust": "0",              # cộng / trừ (VND) vào tỷ giá áp dụng
    "fx_url": VCB_XML,
    "usd_decimals": "2",
}

# (mã, tên viết tắt, tên tiếng Việt, tên tiếng Anh, SWIFT)
SEED_BANKS = [
    ("VCB", "Vietcombank", "Ngân hàng TMCP Ngoại thương Việt Nam", "Joint Stock Commercial Bank for Foreign Trade of Vietnam (Vietcombank)", "BFTVVNVX"),
    ("CTG", "VietinBank", "Ngân hàng TMCP Công thương Việt Nam", "Vietnam Joint Stock Commercial Bank for Industry and Trade (VietinBank)", "ICBVVNVX"),
    ("BIDV", "BIDV", "Ngân hàng TMCP Đầu tư và Phát triển Việt Nam", "Joint Stock Commercial Bank for Investment and Development of Vietnam (BIDV)", "BIDVVNVX"),
    ("AGR", "Agribank", "Ngân hàng Nông nghiệp và Phát triển Nông thôn Việt Nam", "Vietnam Bank for Agriculture and Rural Development (Agribank)", "VBAAVNVX"),
    ("TCB", "Techcombank", "Ngân hàng TMCP Kỹ thương Việt Nam", "Vietnam Technological and Commercial Joint Stock Bank (Techcombank)", "VTCBVNVX"),
    ("ACB", "ACB", "Ngân hàng TMCP Á Châu", "Asia Commercial Joint Stock Bank (ACB)", "ASCBVNVX"),
    ("MB", "MB", "Ngân hàng TMCP Quân đội", "Military Commercial Joint Stock Bank (MB)", "MSCBVNVX"),
    ("VPB", "VPBank", "Ngân hàng TMCP Việt Nam Thịnh Vượng", "Vietnam Prosperity Joint Stock Commercial Bank (VPBank)", "VPBKVNVX"),
    ("STB", "Sacombank", "Ngân hàng TMCP Sài Gòn Thương Tín", "Saigon Thuong Tin Commercial Joint Stock Bank (Sacombank)", "SGTTVNVX"),
    ("TPB", "TPBank", "Ngân hàng TMCP Tiên Phong", "Tien Phong Commercial Joint Stock Bank (TPBank)", "TPBVVNVX"),
    ("HDB", "HDBank", "Ngân hàng TMCP Phát triển Thành phố Hồ Chí Minh", "Ho Chi Minh City Development Joint Stock Commercial Bank (HDBank)", "HDBCVNVX"),
    ("VIB", "VIB", "Ngân hàng TMCP Quốc tế Việt Nam", "Vietnam International Commercial Joint Stock Bank (VIB)", "VNIBVNVX"),
    ("SHB", "SHB", "Ngân hàng TMCP Sài Gòn - Hà Nội", "Saigon - Hanoi Commercial Joint Stock Bank (SHB)", "SHBAVNVX"),
    ("OCB", "OCB", "Ngân hàng TMCP Phương Đông", "Orient Commercial Joint Stock Bank (OCB)", "ORCOVNVX"),
    ("MSB", "MSB", "Ngân hàng TMCP Hàng Hải Việt Nam", "Vietnam Maritime Commercial Joint Stock Bank (MSB)", "MCOBVNVX"),
    ("EIB", "Eximbank", "Ngân hàng TMCP Xuất Nhập khẩu Việt Nam", "Vietnam Export Import Commercial Joint Stock Bank (Eximbank)", "EBVIVNVX"),
    ("SSB", "SeABank", "Ngân hàng TMCP Đông Nam Á", "Southeast Asia Commercial Joint Stock Bank (SeABank)", "SEAVVNVX"),
    ("LPB", "LPBank", "Ngân hàng TMCP Lộc Phát Việt Nam", "Loc Phat Vietnam Joint Stock Commercial Bank (LPBank)", "LVBKVNVX"),
    ("NAB", "Nam A Bank", "Ngân hàng TMCP Nam Á", "Nam A Commercial Joint Stock Bank (Nam A Bank)", "NAMAVNVX"),
]


def _num(s):
    """'25,981.00' → 25981.0 ; '-' / '' → None"""
    if s is None: return None
    s = str(s).strip().replace(",", "")
    try:
        v = float(s)
        return v if v > 0 else None
    except ValueError:
        return None


def parse_rates(body):
    """Đọc tỷ giá Vietcombank: XML (pXML.aspx) hoặc JSON (api/exchangerates). → (thời điểm, {mã: {...}})"""
    text = body.decode("utf-8", "replace") if isinstance(body, (bytes, bytearray)) else str(body)
    out, when = {}, None
    t = text.lstrip("﻿ \r\n\t")
    if t.startswith("<"):
        root = ET.fromstring(t)
        dt = root.findtext("DateTime")
        if dt:
            for fmt in ("%m/%d/%Y %I:%M:%S %p", "%d/%m/%Y %H:%M:%S", "%m/%d/%Y %H:%M:%S"):
                try:
                    when = _dt.datetime.strptime(dt.strip(), fmt); break
                except ValueError:
                    pass
        for e in root.iter("Exrate"):
            code = (e.get("CurrencyCode") or "").strip().upper()
            if code:
                out[code] = {"buy_cash": _num(e.get("Buy")), "buy_transfer": _num(e.get("Transfer")), "sell": _num(e.get("Sell")),
                             "name": (e.get("CurrencyName") or "").strip()}
    else:
        j = json.loads(t)
        rows = j.get("Data") or j.get("data") or (j if isinstance(j, list) else [])
        for r in rows:
            low = {str(k).lower(): v for k, v in r.items()}
            code = str(low.get("currencycode") or "").strip().upper()
            if code:
                out[code] = {"buy_cash": _num(low.get("cash") or low.get("buy")), "buy_transfer": _num(low.get("transfer")),
                             "sell": _num(low.get("sell")), "name": str(low.get("currencyname") or "")}
        d = j.get("UpdatedDate") or j.get("Date") if isinstance(j, dict) else None
        if d:
            try: when = _dt.datetime.fromisoformat(str(d)[:19])
            except ValueError: pass
    if not out:
        raise ValueError("Không đọc được tỷ giá từ phản hồi")
    return when, out


def init(app, ctx):
    H = lambda n: ctx[n]
    st = {"ok": False, "retry": 0}

    # ── Schema ──────────────────────────────────────────────────────────
    def _col(cur, table, col, ddl):
        cur.execute(f"SHOW COLUMNS FROM {table} LIKE %s", (col,))
        if cur.fetchall(): return
        cur.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")

    def ensure():
        if st["ok"]: return True
        if time.time() < st["retry"]: return False
        c = H("get_db")(); cur = c.cursor()
        try:
            cur.execute("SET SESSION lock_wait_timeout=5")
            cur.execute("""CREATE TABLE IF NOT EXISTS app_settings (
                k VARCHAR(64) PRIMARY KEY, v TEXT NULL, updated_by INT NULL,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP) DEFAULT CHARSET=utf8mb4""")
            cur.execute("""CREATE TABLE IF NOT EXISTS banks (
                id INT AUTO_INCREMENT PRIMARY KEY, code VARCHAR(20) NOT NULL, short_name VARCHAR(60) NOT NULL,
                name_vi VARCHAR(255) NOT NULL, name_en VARCHAR(255) NULL, swift VARCHAR(11) NULL,
                active TINYINT(1) NOT NULL DEFAULT 1, sort_order INT NOT NULL DEFAULT 100,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP, UNIQUE KEY uq_code (code)) DEFAULT CHARSET=utf8mb4""")
            cur.execute("""CREATE TABLE IF NOT EXISTS exchange_rates (
                id INT AUTO_INCREMENT PRIMARY KEY, currency CHAR(3) NOT NULL,
                buy_cash DECIMAL(14,2) NULL, buy_transfer DECIMAL(14,2) NULL, sell DECIMAL(14,2) NULL,
                source VARCHAR(20) NOT NULL, rate_time DATETIME NULL, fetched_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                created_by INT NULL, note VARCHAR(255) NULL,
                KEY idx_cur (currency, fetched_at)) DEFAULT CHARSET=utf8mb4""")
            cur.execute("SELECT COUNT(*) FROM banks")
            if not cur.fetchone()[0]:
                for i, b in enumerate(SEED_BANKS):
                    cur.execute("INSERT INTO banks (code, short_name, name_vi, name_en, swift, sort_order) VALUES (%s,%s,%s,%s,%s,%s)",
                                b + ((i + 1) * 10,))
            _col(cur, "quotations", "currency", "CHAR(3) NOT NULL DEFAULT 'VND'")
            _col(cur, "quotations", "fx_rate", "DECIMAL(14,2) NULL")
            _col(cur, "quotations", "fx_date", "DATETIME NULL")
            _col(cur, "quotations", "fx_source", "VARCHAR(30) NULL")
            c.commit()
            st["ok"] = True
        except Exception as e:
            app.logger.warning("fx_bank: khong cap nhat duoc CSDL: %s", e)
            st["retry"] = time.time() + 300
        finally:
            try: cur.close(); c.close()
            except Exception: pass
        return st["ok"]
    ctx["fx_bank_ensure"] = ensure

    # ── Cấu hình ────────────────────────────────────────────────────────
    def settings(cur=None):
        own = cur is None
        if own:
            c = H("get_db")(); cur = c.cursor(dictionary=True)
        try:
            cur.execute("SELECT k, v FROM app_settings WHERE k LIKE 'fx\\_%%' OR k='usd_decimals'")
            s = dict(DEFAULTS)
            for r in cur.fetchall():
                k, v = (r["k"], r["v"]) if isinstance(r, dict) else r
                if v is not None: s[k] = v
            return s
        except Exception:
            return dict(DEFAULTS)
        finally:
            if own:
                cur.close(); c.close()

    def current_rate(currency="USD", cur=None):
        """Tỷ giá áp dụng cho báo giá: {rate, raw, type, source, time, adjust} hoặc None."""
        own = cur is None
        if own:
            c = H("get_db")(); cur = c.cursor(dictionary=True)
        try:
            s = settings(cur)
            typ = s["fx_rate_type"] if s["fx_rate_type"] in RATE_TYPES else "buy_transfer"
            srcs = ["manual"] if s["fx_source"] == "manual" else ["vcb", "manual"]
            for src in srcs:
                cur.execute("""SELECT * FROM exchange_rates WHERE currency=%s AND source=%s
                    ORDER BY fetched_at DESC, id DESC LIMIT 1""", (currency, src))
                r = cur.fetchone()
                if not r: continue
                raw = r.get(typ) or r.get("buy_transfer") or r.get("sell") or r.get("buy_cash")
                if not raw: continue
                try: adj = float(str(s.get("fx_adjust") or 0).replace(",", ""))
                except ValueError: adj = 0.0
                return {"rate": round(float(raw) + adj, 2), "raw": float(raw), "type": typ, "type_label": RATE_TYPES[typ],
                        "source": src, "time": (r.get("rate_time") or r.get("fetched_at")), "fetched_at": r.get("fetched_at"),
                        "adjust": adj}
            return None
        finally:
            if own:
                cur.close(); c.close()
    ctx["fx_current_rate"] = current_rate

    def fetch_and_store(user_id=None):
        s = settings()
        url = s.get("fx_url") or VCB_XML
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (LewuTech Ops)", "Accept": "application/xml,application/json,*/*"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = resp.read(2_000_000)
        when, rates = parse_rates(body)
        c = H("get_db")(); cur = c.cursor()
        try:
            for code, r in rates.items():
                if not (r["buy_transfer"] or r["sell"] or r["buy_cash"]): continue
                cur.execute("""INSERT INTO exchange_rates (currency, buy_cash, buy_transfer, sell, source, rate_time, created_by)
                    VALUES (%s,%s,%s,%s,'vcb',%s,%s)""", (code[:3], r["buy_cash"], r["buy_transfer"], r["sell"], when, user_id))
            c.commit()
        finally:
            cur.close(); c.close()
        return when, rates

    def _stale(hours):
        c = H("get_db")(); cur = c.cursor()
        try:
            cur.execute("SELECT MAX(fetched_at) FROM exchange_rates WHERE source='vcb'")
            last = cur.fetchone()[0]
            cur.execute("SELECT NOW()")
            now = cur.fetchone()[0]
            return (last is None) or ((now - last).total_seconds() >= hours * 3600)
        finally:
            cur.close(); c.close()

    def auto_tick():
        if not ensure(): return
        s = settings()
        if s.get("fx_auto") != "1" or s.get("fx_source") == "manual": return
        try: hours = max(0.5, float(s.get("fx_interval_hours") or 4))
        except ValueError: hours = 4
        if not _stale(hours): return
        c = H("get_db")(); cur = c.cursor()
        try:
            cur.execute("SELECT GET_LOCK('lwt_fx_update', 0)")
            if cur.fetchone()[0] != 1: return
            try:
                if _stale(hours):
                    fetch_and_store()
                    app.logger.info("fx_bank: da cap nhat ty gia Vietcombank")
            finally:
                cur.execute("SELECT RELEASE_LOCK('lwt_fx_update')"); cur.fetchall()
        except Exception as e:
            app.logger.warning("fx_bank: tu cap nhat ty gia loi: %s", e)
        finally:
            cur.close(); c.close()

    def _loop():
        time.sleep(20)
        while True:
            try: auto_tick()
            except Exception as e: app.logger.warning("fx_bank: %s", e)
            time.sleep(600)
    if os.environ.get("WMS_FX_AUTO", "1") != "0" and not ctx.get("_fx_thread"):
        ctx["_fx_thread"] = threading.Thread(target=_loop, name="fx-auto", daemon=True)
        ctx["_fx_thread"].start()
    ctx["fx_fetch"] = fetch_and_store
    ctx["fx_auto_tick"] = auto_tick

    # Dịch tên ngân hàng trong hợp đồng: ưu tiên Danh mục ngân hàng (admin thêm / sửa được)
    bank_cache = {"t": 0, "rows": []}

    def bank_lookup(plain_text):
        if time.time() - bank_cache["t"] > 300:
            c = H("get_db")(); cur = c.cursor(dictionary=True)
            try:
                cur.execute("SELECT code, short_name, name_vi, name_en FROM banks WHERE active=1 AND name_en IS NOT NULL AND name_en<>''")
                pl = ctx.get("contract_i18n_plain") or (lambda x: str(x or "").lower())
                bank_cache["rows"] = [(pl(r["name_vi"]).strip(" ."), pl(r["short_name"]).strip(), pl(r["code"]).strip(), r["name_en"]) for r in cur.fetchall()]
                bank_cache["t"] = time.time()
            except Exception:
                bank_cache["t"] = time.time()
            finally:
                cur.close(); c.close()
        p = (plain_text or "").strip(" .")
        for vi, short, code, en in bank_cache["rows"]:
            if p == vi or p == short or p == code:
                return en
        for vi, short, code, en in bank_cache["rows"]:
            if len(short) >= 3 and re.search(rf"(^|[^a-z]){re.escape(short)}([^a-z]|$)", p):
                return en
        return None
    try:
        import contract_i18n as _ci
        ctx["contract_i18n_plain"] = _ci.plain
        _ci.BANK_LOOKUP = bank_lookup
    except Exception:
        pass

    # ── Quyền ───────────────────────────────────────────────────────────
    def _admin():
        return H("logged_in")() and H("is_admin")()

    def _deny():
        return jsonify({"ok": False, "error": "Chỉ quản trị hệ thống"}), 403

    # ── Trang cấu hình ──────────────────────────────────────────────────
    @app.route("/wms/settings")
    def settings_page():
        from flask import redirect
        if not H("logged_in")(): return redirect("/wms/login")
        if not H("is_admin")(): return redirect("/home")
        ensure()
        c = H("get_db")(); cur = c.cursor(dictionary=True)
        try:
            cur.execute("SELECT * FROM banks ORDER BY active DESC, sort_order, short_name")
            banks = [{k: v for k, v in b.items() if k != "created_at"} for b in cur.fetchall()]
            s = settings(cur)
            rate = current_rate("USD", cur)
            cur.execute("""SELECT e.*, u.full_name AS by_name FROM exchange_rates e LEFT JOIN users u ON e.created_by=u.id
                WHERE e.currency='USD' ORDER BY e.fetched_at DESC, e.id DESC LIMIT 30""")
            hist = cur.fetchall()
        finally:
            cur.close(); c.close()
        tab = request.args.get("tab", "banks")
        extra = ctx["site_config_view"](tab) if "site_config_view" in ctx else {}
        return H("render")("main.html", page="settings", banks=banks, fx=s, fx_rate=rate, fx_hist=hist,
                           rate_types=RATE_TYPES, tab=tab, **extra, **H("base_ctx")())

    # ── Ngân hàng ───────────────────────────────────────────────────────
    @app.route("/wms/api/banks")
    def api_banks():
        if not H("logged_in")(): return jsonify({"ok": False}), 401
        if not ensure(): return jsonify({"ok": True, "data": []})
        c = H("get_db")(); cur = c.cursor(dictionary=True)
        try:
            cur.execute("SELECT id, code, short_name, name_vi, name_en, swift FROM banks WHERE active=1 ORDER BY sort_order, short_name")
            return jsonify({"ok": True, "data": cur.fetchall()})
        finally:
            cur.close(); c.close()

    def _bank_payload():
        d = request.json or {}
        p = {k: (str(d.get(k) or "").strip() or None) for k in ("code", "short_name", "name_vi", "name_en", "swift")}
        if p["code"]: p["code"] = p["code"].upper()[:20]
        if p["swift"]: p["swift"] = p["swift"].upper().replace(" ", "")[:11]
        try: p["sort_order"] = int(d.get("sort_order") or 100)
        except (TypeError, ValueError): p["sort_order"] = 100
        if not (p["code"] and p["short_name"] and p["name_vi"]):
            return None, "Cần nhập Mã, Tên viết tắt và Tên tiếng Việt"
        if p["swift"] and not re.fullmatch(r"[A-Z]{6}[A-Z0-9]{2}([A-Z0-9]{3})?", p["swift"]):
            return None, "Mã SWIFT gồm 8 hoặc 11 ký tự (vd BFTVVNVX)"
        return p, None

    @app.route("/wms/api/banks", methods=["POST"])
    def api_bank_add():
        if not _admin(): return _deny()
        ensure()
        p, err = _bank_payload()
        if err: return jsonify({"ok": False, "error": err}), 400
        c = H("get_db")(); cur = c.cursor()
        try:
            cur.execute("INSERT INTO banks (code, short_name, name_vi, name_en, swift, sort_order) VALUES (%s,%s,%s,%s,%s,%s)",
                        (p["code"], p["short_name"], p["name_vi"], p["name_en"], p["swift"], p["sort_order"]))
            c.commit(); bid = cur.lastrowid
        except Exception as e:
            return jsonify({"ok": False, "error": "Mã ngân hàng đã tồn tại" if "Duplicate" in str(e) else str(e)}), 400
        finally:
            cur.close(); c.close()
        H("log_action")(f"Thêm ngân hàng {p['code']}", "banks", bid)
        return jsonify({"ok": True, "id": bid})

    @app.route("/wms/api/banks/<int:bid>", methods=["PUT"])
    def api_bank_edit(bid):
        if not _admin(): return _deny()
        d = request.json or {}
        c = H("get_db")(); cur = c.cursor()
        try:
            if "active" in d and len(d) == 1:
                cur.execute("UPDATE banks SET active=%s WHERE id=%s", (1 if d["active"] else 0, bid))
            else:
                p, err = _bank_payload()
                if err: return jsonify({"ok": False, "error": err}), 400
                cur.execute("UPDATE banks SET code=%s, short_name=%s, name_vi=%s, name_en=%s, swift=%s, sort_order=%s WHERE id=%s",
                            (p["code"], p["short_name"], p["name_vi"], p["name_en"], p["swift"], p["sort_order"], bid))
            c.commit()
        except Exception as e:
            return jsonify({"ok": False, "error": "Mã ngân hàng đã tồn tại" if "Duplicate" in str(e) else str(e)}), 400
        finally:
            cur.close(); c.close()
        H("log_action")(f"Cập nhật ngân hàng #{bid}", "banks", bid)
        return jsonify({"ok": True})

    @app.route("/wms/api/banks/<int:bid>", methods=["DELETE"])
    def api_bank_del(bid):
        if not _admin(): return _deny()
        c = H("get_db")(); cur = c.cursor()
        try:
            cur.execute("DELETE FROM banks WHERE id=%s", (bid,)); c.commit()
        finally:
            cur.close(); c.close()
        H("log_action")(f"Xóa ngân hàng #{bid}", "banks", bid)
        return jsonify({"ok": True})

    # ── Tỷ giá ──────────────────────────────────────────────────────────
    def _rate_json(r):
        if not r: return None
        o = dict(r)
        for k in ("time", "fetched_at"):
            if o.get(k): o[k] = o[k].strftime("%d/%m/%Y %H:%M")
        return o

    @app.route("/wms/api/fx")
    def api_fx():
        if not H("logged_in")(): return jsonify({"ok": False}), 401
        if not ensure(): return jsonify({"ok": False, "error": "Chưa sẵn sàng"}), 503
        s = settings()
        return jsonify({"ok": True, "rate": _rate_json(current_rate(request.args.get("currency", "USD").upper()[:3])),
                        "decimals": int(s.get("usd_decimals") or 2)})

    @app.route("/wms/api/fx/settings", methods=["POST"])
    def api_fx_settings():
        if not _admin(): return _deny()
        ensure()
        d = request.json or {}
        clean = {}
        if d.get("fx_source") in ("vcb", "manual"): clean["fx_source"] = d["fx_source"]
        if d.get("fx_rate_type") in RATE_TYPES: clean["fx_rate_type"] = d["fx_rate_type"]
        if "fx_auto" in d: clean["fx_auto"] = "1" if d["fx_auto"] in (True, 1, "1", "true") else "0"
        try:
            if "fx_interval_hours" in d: clean["fx_interval_hours"] = str(min(168.0, max(0.5, float(d["fx_interval_hours"]))))
            if "fx_adjust" in d: clean["fx_adjust"] = str(float(str(d["fx_adjust"] or 0).replace(",", "")))
            if "usd_decimals" in d: clean["usd_decimals"] = str(min(4, max(0, int(d["usd_decimals"]))))
        except (TypeError, ValueError):
            return jsonify({"ok": False, "error": "Giá trị số không hợp lệ"}), 400
        if d.get("fx_url"):
            u = str(d["fx_url"]).strip()
            if not re.match(r"^https://[\w.-]+/", u): return jsonify({"ok": False, "error": "Địa chỉ nguồn phải bắt đầu bằng https://"}), 400
            clean["fx_url"] = u
        c = H("get_db")(); cur = c.cursor()
        try:
            for k, v in clean.items():
                cur.execute("""INSERT INTO app_settings (k, v, updated_by) VALUES (%s,%s,%s)
                    ON DUPLICATE KEY UPDATE v=VALUES(v), updated_by=VALUES(updated_by)""", (k, v, session.get("user_id")))
            c.commit()
        finally:
            cur.close(); c.close()
        H("log_action")("Cập nhật cấu hình tỷ giá: " + ", ".join(f"{k}={v}" for k, v in clean.items()), "app_settings", None)
        return jsonify({"ok": True})

    @app.route("/wms/api/fx/update", methods=["POST"])
    def api_fx_update():
        if not _admin(): return _deny()
        ensure()
        try:
            when, rates = fetch_and_store(session.get("user_id"))
        except Exception as e:
            return jsonify({"ok": False, "error": f"Không tải được tỷ giá từ nguồn: {e}. Kiểm tra máy chủ có ra Internet được không, "
                                                  f"hoặc nhập tỷ giá thủ công."}), 502
        H("log_action")("Cập nhật tỷ giá Vietcombank", "exchange_rates", None)
        return jsonify({"ok": True, "count": len(rates), "usd": rates.get("USD"), "rate": _rate_json(current_rate("USD"))})

    @app.route("/wms/api/fx/manual", methods=["POST"])
    def api_fx_manual():
        if not _admin(): return _deny()
        ensure()
        d = request.json or {}
        vals = {k: _num(d.get(k)) for k in ("buy_cash", "buy_transfer", "sell")}
        if not any(vals.values()): return jsonify({"ok": False, "error": "Nhập ít nhất một tỷ giá"}), 400
        for v in vals.values():
            if v and not (1000 <= v <= 100000): return jsonify({"ok": False, "error": "Tỷ giá USD phải trong khoảng 1.000 – 100.000"}), 400
        c = H("get_db")(); cur = c.cursor()
        try:
            cur.execute("""INSERT INTO exchange_rates (currency, buy_cash, buy_transfer, sell, source, rate_time, created_by, note)
                VALUES ('USD',%s,%s,%s,'manual',NOW(),%s,%s)""",
                        (vals["buy_cash"], vals["buy_transfer"], vals["sell"], session.get("user_id"), (d.get("note") or "")[:250]))
            c.commit()
        finally:
            cur.close(); c.close()
        H("log_action")(f"Nhập tỷ giá USD thủ công {vals}", "exchange_rates", None)
        return jsonify({"ok": True, "rate": _rate_json(current_rate("USD"))})

    # ── Báo giá bằng USD ────────────────────────────────────────────────
    @app.route("/crm/api/quotations/<int:qid>/currency", methods=["PUT"])
    def api_quote_currency(qid):
        if not (H("logged_in")() and H("has_module")("crm")): return jsonify({"ok": False}), 401
        if H("is_readonly")(): return jsonify({"ok": False, "error": "Tài khoản chỉ xem"}), 403
        if not ensure(): return jsonify({"ok": False, "error": "Chưa sẵn sàng, thử lại sau"}), 503
        d = request.json or {}
        cur_code = (d.get("currency") or "VND").upper()
        if cur_code not in ("VND", "USD"): return jsonify({"ok": False, "error": "Chỉ hỗ trợ VND hoặc USD"}), 400
        c = H("get_db")(); cur = c.cursor(dictionary=True)
        try:
            cur.execute("""SELECT q.id, q.code, q.status, q.created_by, cu.sales_user_id FROM quotations q
                LEFT JOIN customers cu ON q.customer_id=cu.id WHERE q.id=%s""", (qid,))
            q = cur.fetchone()
            if not q: return jsonify({"ok": False, "error": "Không tìm thấy báo giá"}), 404
            if (q["status"] or "draft") != "draft":
                return jsonify({"ok": False, "error": "Chỉ đổi tiền tệ / tỷ giá khi báo giá còn Nháp"}), 409
            can = ctx.get("draft_can_delete")
            if can and not can(q["created_by"], q["sales_user_id"]):
                return jsonify({"ok": False, "error": "Chỉ người tạo, Sales phụ trách hoặc Quản lý KD được đổi"}), 403
            if cur_code == "VND":
                cur.execute("UPDATE quotations SET currency='VND', fx_rate=NULL, fx_date=NULL, fx_source=NULL WHERE id=%s", (qid,))
                info = None
            else:
                manual = _num(d.get("fx_rate"))
                if manual:
                    if not (H("get_role")() in ("admin", "director", "sales_manager") or H("is_super")()):
                        return jsonify({"ok": False, "error": "Chỉ Quản lý KD / BGĐ được nhập tỷ giá riêng cho báo giá"}), 403
                    if not (1000 <= manual <= 100000): return jsonify({"ok": False, "error": "Tỷ giá không hợp lệ"}), 400
                    info = {"rate": manual, "source": "manual-quote", "time": _dt.datetime.now()}
                else:
                    info = current_rate("USD", cur)
                    if not info:
                        return jsonify({"ok": False, "error": "Chưa có tỷ giá USD — quản trị cần cập nhật ở Hệ thống › Cấu hình chung"}), 409
                src = info["source"] if info["source"] == "manual-quote" else f"{info['source']}:{info.get('type', '')}"
                cur.execute("UPDATE quotations SET currency='USD', fx_rate=%s, fx_date=%s, fx_source=%s WHERE id=%s",
                            (info["rate"], info.get("time") or _dt.datetime.now(), src[:30], qid))
            c.commit()
        finally:
            cur.close(); c.close()
        H("log_action")(f"Báo giá {q['code']}: tiền tệ {cur_code}" + (f", tỷ giá {info['rate']}" if info else ""), "quotations", qid)
        return jsonify({"ok": True, "currency": cur_code, "fx_rate": info["rate"] if info else None})


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "update":
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        os.environ["WMS_FX_AUTO"] = "0"
        import app as A  # noqa: E402
        A.fx_bank_ensure()
        w, r = A.fx_fetch()
        print("OK", w, "USD:", r.get("USD"))
    else:
        print("Dùng: python3 fx_bank.py update")
