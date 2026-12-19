#!/usr/bin/env python3
"""Sửa các dòng phiếu nhập/xuất bị số lượng lẻ với hàng đếm được (vd 0.01 / 0.09 "Cái").

Nguyên nhân: ô "Số lượng" trên web từng có bước nhảy 0.01 – bấm mũi tên ▲ một
lần ra 0.01 thay vì 1, bấm 9 lần ra 0.09 thay vì 9. Số đúng = số đã lưu × 100.

  python3 tools/fix_fraction_qty.py            # chạy thử: liệt kê dòng sai + số đề xuất
  python3 tools/fix_fraction_qty.py --apply    # sửa: dòng phiếu + tồn kho xuất/nhận theo chênh lệch
  Tùy chọn: --only OUT-20261117-013626,IN-...  (chỉ sửa các phiếu này)
            --set 123=5,124=2                 (tự chỉ định số đúng cho dòng id 123, 124)
"""
import argparse, os, re, sys
import mysql.connector

HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "..", "app.py"), encoding="utf-8").read()
DB = eval("dict(" + re.search(r"^DB = dict\((.*?)\)\n", src, re.S | re.M).group(1) + ")", {"os": os})
DECIMAL_UOMS = eval(re.search(r"^DECIMAL_UOMS = (\{.*?\})\n", src, re.S | re.M).group(1))


def adjust(cur, pid, wh, lot, delta):
    if not wh or not delta:
        return
    cur.execute("UPDATE stock_balance SET quantity=quantity+%s WHERE product_id=%s AND warehouse_id=%s AND COALESCE(lot_no,'')=%s LIMIT 1",
                (delta, pid, wh, lot or ""))
    if cur.rowcount:
        return
    cur.execute("UPDATE stock_balance SET quantity=quantity+%s WHERE product_id=%s AND warehouse_id=%s LIMIT 1", (delta, pid, wh))
    if not cur.rowcount:
        cur.execute("INSERT INTO stock_balance (product_id,warehouse_id,lot_no,quantity) VALUES (%s,%s,%s,%s)", (pid, wh, lot or "", delta))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--only", default="")
    ap.add_argument("--set", default="")
    a = ap.parse_args()
    only = {x.strip() for x in a.only.split(",") if x.strip()}
    manual = {int(k): float(v) for k, v in (x.split("=") for x in a.set.split(",") if "=" in x)}
    c = mysql.connector.connect(**DB)
    cur = c.cursor(dictionary=True)
    cur.execute("""SELECT ml.id, ml.product_id, ml.quantity, ml.lot_no, sm.doc_no, sm.type, sm.status,
            sm.from_warehouse_id, sm.to_warehouse_id, sm.created_at, p.code, p.name, p.uom
        FROM movement_lines ml JOIN stock_movements sm ON sm.id=ml.movement_id JOIN products p ON p.id=ml.product_id
        LEFT JOIN product_groups pg ON pg.code=p.group_type
        WHERE ml.serial_item_id IS NULL AND ml.cable_roll_id IS NULL AND ml.subscription_id IS NULL
          AND ml.quantity <> FLOOR(ml.quantity) AND COALESCE(pg.stock_mode,'qty') <> 'cable' AND p.group_type <> 'C'
          AND sm.type IN ('inbound','outbound','transfer') AND sm.status NOT IN ('rejected','cancelled')
        ORDER BY sm.created_at""")
    rows = [r for r in cur.fetchall() if (r["uom"] or "").strip().lower() not in DECIMAL_UOMS and (not only or r["doc_no"] in only)]
    if not rows:
        print("Không còn dòng phiếu nào bị số lượng lẻ với hàng đếm được."); return
    print(f"{'ID':>6}  {'Phiếu':22} {'Ngày':16} {'Mã hàng':12} {'ĐVT':6} {'Đang lưu':>9} → {'Đề xuất':>8}  Tên hàng")
    plan = []
    for r in rows:
        old = float(r["quantity"]); new = manual.get(r["id"], round(old * 100))
        plan.append((r, old, new))
        print(f"{r['id']:>6}  {r['doc_no']:22} {str(r['created_at'])[:16]:16} {r['code']:12} {r['uom'] or '':6} {old:>9g} → {new:>8g}  {r['name']}")
    if not a.apply:
        print("\n→ CHẠY THỬ. Nếu số đề xuất đúng: chạy lại với --apply."
              "\n  Dòng nào sai đề xuất: --set <ID>=<số đúng>,...  hoặc sửa từng dòng bằng nút ✏ trên web.")
        return
    for r, old, new in plan:
        if new <= 0:
            print(f"Bỏ qua dòng {r['id']} (số mới {new})"); continue
        d = new - old; lot = r["lot_no"] or ""
        if r["type"] == "inbound":
            if r["status"] == "confirmed": adjust(cur, r["product_id"], r["to_warehouse_id"], lot, d)
        else:
            adjust(cur, r["product_id"], r["from_warehouse_id"], lot, -d)
            if r["to_warehouse_id"] and r["status"] == "confirmed": adjust(cur, r["product_id"], r["to_warehouse_id"], lot, d)
        cur.execute("UPDATE movement_lines SET quantity=%s WHERE id=%s", (new, r["id"]))
        cur.execute("INSERT INTO audit_log (user_id, action, table_name, record_id) SELECT id, %s, 'movement_lines', %s FROM users WHERE role='admin' ORDER BY id LIMIT 1",
                    (f"Sửa SL dòng phiếu {r['doc_no']}: {old:g} → {new:g} (script fix_fraction_qty – bấm ▲ ra 0.01)", r["id"]))
    c.commit()
    print(f"\nXONG: đã sửa {len(plan)} dòng và điều chỉnh tồn kho tương ứng.")


if __name__ == "__main__":
    main()
