#!/usr/bin/env python3
"""Tính lại "Giá trị" hợp đồng / phụ lục theo CHU KỲ TÍNH CƯỚC từng dòng bảng giá (12/2026).
  - Thu một lần (phí lắp đặt, thiết bị, gói trọn gói): tính 1 lần;
  - Cước hàng tháng: × số tháng hiệu lực (ngày bắt đầu → ngày hết hạn);
  - Cước trả trước theo chu kỳ (năm = 12 tháng): × số chu kỳ trong thời hạn.
  Hợp đồng gốc gồm Phụ lục 01 kèm và các phụ lục đã ký. Chưa có ngày → tạm tính 12 tháng.
  (Trước đây cộng thẳng Thành tiền mọi dòng → cước tháng, cước năm, phí 1 lần bị đánh đồng.)
Lần đầu chạy cũng điền lại ô Dịch vụ bị trống (từ báo giá).
  python3 tools/fix_contract_values.py           # chạy thử: liệt kê hợp đồng sẽ đổi
  python3 tools/fix_contract_values.py --apply   # sửa (tự mysqldump bảng contracts trước khi sửa)
"""
import argparse, os, re, subprocess, sys, datetime
import mysql.connector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..")))
from contract_ext import contract_breakdown  # noqa: E402

src = open(os.path.join(HERE, "..", "app.py"), encoding="utf-8").read()
DB = eval("dict(" + re.search(r"^DB = dict\((.*?)\)\n", src, re.S | re.M).group(1) + ")", {"os": os})
COLS = (("value_one_time", "DECIMAL(18,2) DEFAULT NULL"), ("value_mrc", "DECIMAL(18,2) DEFAULT NULL"),
        ("value_term", "INT DEFAULT NULL"), ("value_estimated", "TINYINT(1) NOT NULL DEFAULT 0"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    c = mysql.connector.connect(**DB)
    cur = c.cursor(dictionary=True)
    cur.execute("SHOW COLUMNS FROM contracts LIKE 'bundled'")
    has_b = bool(cur.fetchall())
    missing = []
    for col, ddl in COLS:
        cur.execute("SHOW COLUMNS FROM contracts LIKE %s", (col,))
        if not cur.fetchall(): missing.append((col, ddl))
    cur.execute("SELECT id, contract_no, parent_contract_id, quotation_id, total_value, service_summary FROM contracts ORDER BY id")
    rows = cur.fetchall()
    plan = []
    print(f"{'ID':>5}  {'Số HĐ':40} {'Đang lưu':>14} → {'Mới':>14}  {'1 lần':>12} {'quy tháng':>11} {'tháng':>5}")
    for r in rows:
        b = contract_breakdown(cur, r["id"], has_b)
        if not b or not b["n"]: continue
        new_s = None
        if not (r["service_summary"] or "").strip() and r["quotation_id"] and not r["parent_contract_id"]:
            cur.execute("SELECT service_name FROM quotation_items WHERE quotation_id=%s ORDER BY sort_order", (r["quotation_id"],))
            new_s = "; ".join(x["service_name"] for x in cur.fetchall() if x.get("service_name")) or None
        if abs(float(r["total_value"] or 0) - b["total"]) >= 0.5 or new_s or missing:
            plan.append((r, b, new_s))
            print(f"{r['id']:>5}  {str(r['contract_no'] or '')[:40]:40} {float(r['total_value'] or 0):>14,.0f} → {b['total']:>14,.0f}  "
                  f"{b['one_time']:>12,.0f} {b['mrc']:>11,.0f} {(b['term'] or 12):>4}{'*' if b['estimated'] else ' '}")
    print("\n* = chưa có ngày bắt đầu / hết hạn, tạm tính 12 tháng")
    if not plan:
        print("Không có hợp đồng nào cần sửa."); return
    if not a.apply:
        print(f"→ CHẠY THỬ ({len(plan)} hợp đồng / phụ lục). Kiểm tra lại rồi chạy với --apply."); return
    name = f"backup_contract_values_{datetime.datetime.now():%Y%m%d_%H%M%S}.sql"
    bk, err = None, None
    for d in (os.path.abspath(os.path.join(HERE, "..")), os.path.expanduser("~"), "/tmp"):
        p = os.path.join(d, name)
        try:
            with open(p, "w") as f:
                subprocess.run(["mysqldump", "-h", DB.get("host", "localhost"), "-u", DB["user"], f"-p{DB['password']}", DB["database"],
                                "contracts"], stdout=f, check=True)
            os.chmod(p, 0o600); bk = p; break
        except Exception as e:
            err = e
            try:
                if os.path.exists(p) and os.path.getsize(p) == 0: os.remove(p)
            except OSError:
                pass
    if not bk:
        print("⚠ Không sao lưu được (", err, ") – DỪNG, chưa sửa gì. Tự sao lưu bảng contracts rồi chạy lại."); return
    print("Đã sao lưu:", bk)
    for col, ddl in missing:
        cur.execute(f"ALTER TABLE contracts ADD COLUMN {col} {ddl}")
    for r, b, ns in plan:
        cur.execute("""UPDATE contracts SET total_value=%s, value_one_time=%s, value_mrc=%s, value_term=%s, value_estimated=%s
            WHERE id=%s""", (b["total"], b["one_time"], b["mrc"], b["term"], 1 if b["estimated"] else 0, r["id"]))
        if ns:
            cur.execute("UPDATE contracts SET service_summary=%s WHERE id=%s", (ns, r["id"]))
        cur.execute("INSERT INTO audit_log (user_id, action, table_name, record_id) SELECT id, %s, 'contracts', %s FROM users WHERE role='admin' ORDER BY id LIMIT 1",
                    (f"Tính lại giá trị HĐ theo chu kỳ: {float(r['total_value'] or 0):,.0f} → {b['total']:,.0f}"[:100], r["id"]))
    c.commit()
    print(f"\nXONG: đã tính lại {len(plan)} hợp đồng / phụ lục.")


if __name__ == "__main__":
    main()
