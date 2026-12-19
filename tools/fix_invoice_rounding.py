#!/usr/bin/env python3
"""Làm tròn tiền hóa đơn NCC bị lẻ xu (vd tổng 2.079.999,93 đ).
Nguyên nhân: trước bản sửa, thành tiền từng dòng = SL × đơn giá không làm tròn
(đơn giá lẻ như 90.909,09 đ/thẻ) → tổng hóa đơn lẻ xu, ô thanh toán điền sẵn
"2.079.999.93" và báo "Số tiền vượt quá còn nợ".
Cách sửa: thành tiền dòng = làm tròn tới đồng; tạm tính = tổng thành tiền;
tổng = tạm tính + thuế (làm tròn); cập nhật lại trạng thái đã thanh toán.
  python3 tools/fix_invoice_rounding.py           # chạy thử: liệt kê hóa đơn sẽ sửa
  python3 tools/fix_invoice_rounding.py --apply   # sửa (tự mysqldump 2 bảng trước khi sửa)
"""
import argparse, os, re, subprocess, datetime
import mysql.connector

HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "..", "app.py"), encoding="utf-8").read()
DB = eval("dict(" + re.search(r"^DB = dict\((.*?)\)\n", src, re.S | re.M).group(1) + ")", {"os": os})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    c = mysql.connector.connect(**DB)
    cur = c.cursor(dictionary=True)
    cur.execute("""SELECT id, invoice_no, status, subtotal, vat_amount, total_amount, paid_amount FROM supplier_invoices
        WHERE subtotal<>ROUND(subtotal) OR vat_amount<>ROUND(vat_amount) OR total_amount<>ROUND(total_amount)
           OR id IN (SELECT invoice_id FROM invoice_lines WHERE amount<>ROUND(amount))
        ORDER BY id""")
    invs = cur.fetchall()
    if not invs:
        print("Không có hóa đơn NCC nào bị lẻ xu."); return
    plan = []
    print(f"{'ID':>6}  {'Số HĐ':14} {'Tổng đang lưu':>18} → {'Tổng mới':>14}  {'Đã trả':>14}  Trạng thái")
    for inv in invs:
        cur.execute("SELECT id, amount FROM invoice_lines WHERE invoice_id=%s", (inv["id"],))
        lines = cur.fetchall()
        sub = sum(round(float(l["amount"] or 0)) for l in lines) if lines else round(float(inv["subtotal"] or 0))
        vat = round(float(inv["vat_amount"] or 0))
        tot = sub + vat
        paid = float(inv["paid_amount"] or 0)
        st = inv["status"]
        if st in ("approved", "partial_paid", "paid") and paid > 0:
            st = "paid" if round(paid) >= tot else "partial_paid"
        plan.append((inv, lines, sub, vat, tot, st))
        print(f"{inv['id']:>6}  {str(inv['invoice_no'])[:14]:14} {float(inv['total_amount']):>18,.2f} → {tot:>14,.0f}  {paid:>14,.0f}  {inv['status']} → {st}")
    if not a.apply:
        print("\n→ CHẠY THỬ. Kiểm tra lại rồi chạy với --apply."); return
    # Ghi ban sao luu vao thu muc ung dung (/opt/wms, giong fix_timezone.py; .gitignore
    # da chan backup_*.sql), khong duoc thi thu thu muc nha / tmp.
    name = f"backup_invoice_rounding_{datetime.datetime.now():%Y%m%d_%H%M%S}.sql"
    bk, err = None, None
    for d in (os.path.abspath(os.path.join(HERE, "..")), os.path.expanduser("~"), "/tmp"):
        p = os.path.join(d, name)
        try:
            with open(p, "w") as f:
                subprocess.run(["mysqldump", "-h", DB.get("host", "localhost"), "-u", DB["user"], f"-p{DB['password']}", DB["database"],
                                "supplier_invoices", "invoice_lines"], stdout=f, check=True)
            os.chmod(p, 0o600)
            bk = p
            break
        except Exception as e:
            err = e
            try:
                if os.path.exists(p) and os.path.getsize(p) == 0: os.remove(p)
            except OSError:
                pass
    if not bk:
        print("⚠ Không sao lưu được (", err, ") – DỪNG, chưa sửa gì. Tự sao lưu 2 bảng supplier_invoices, invoice_lines rồi chạy lại."); return
    print("Đã sao lưu:", bk)
    for inv, lines, sub, vat, tot, st in plan:
        for l in lines:
            cur.execute("UPDATE invoice_lines SET amount=%s WHERE id=%s", (round(float(l["amount"] or 0)), l["id"]))
        cur.execute("UPDATE supplier_invoices SET subtotal=%s, vat_amount=%s, total_amount=%s, status=%s WHERE id=%s",
                    (sub, vat, tot, st, inv["id"]))
        cur.execute("INSERT INTO audit_log (user_id, action, table_name, record_id) SELECT id, %s, 'supplier_invoices', %s FROM users WHERE role='admin' ORDER BY id LIMIT 1",
                    (f"Làm tròn tiền HĐ {inv['invoice_no']}: {float(inv['total_amount']):,.2f} → {tot:,.0f} (script fix_invoice_rounding)", inv["id"]))
    c.commit()
    print(f"\nXONG: đã làm tròn {len(plan)} hóa đơn.")


if __name__ == "__main__":
    main()
