#!/usr/bin/env python3
"""Kiểm tra (chỉ đọc) vì sao 1 WO kỹ thuật nghiệm thu được: kho KTV, tồn serial từng mã đã khai,
serial đã giữ cho WO khác, yêu cầu xuất kho của WO, thuê bao của dịch vụ.
  python3 tools/check_wo_stock.py WO-20261214-080941
"""
import os, re, sys
import mysql.connector

HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "..", "app.py"), encoding="utf-8").read()
DB = eval("dict(" + re.search(r"^DB = dict\((.*?)\)\n", src, re.S | re.M).group(1) + ")", {"os": os})


def main():
    if len(sys.argv) < 2:
        print(__doc__); return
    c = mysql.connector.connect(**DB); cur = c.cursor(dictionary=True)
    cur.execute("""SELECT wo.id, wo.wo_code, wo.status, wo.nghiem_thu_at, wo.subscriber_code, wo.crm_wo_id, u.full_name, u.warehouse_id, w.name AS wh
        FROM work_orders wo LEFT JOIN users u ON wo.technician_user_id=u.id LEFT JOIN warehouses w ON u.warehouse_id=w.id
        WHERE wo.wo_code=%s""", (sys.argv[1],))
    wo = cur.fetchone()
    if not wo:
        print("Không tìm thấy WO", sys.argv[1]); return
    print(f"WO {wo['wo_code']} · {wo['status']} · nghiệm thu {wo['nghiem_thu_at']} · thuê bao {wo['subscriber_code']}")
    print(f"KTV {wo['full_name']} · kho tính tồn khi nghiệm thu: #{wo['warehouse_id']} {wo['wh']}")
    cur.execute("""SELECT wm.id, wm.status, wm.quantity, p.id AS pid, p.code, p.name FROM wo_materials wm JOIN products p ON wm.product_id=p.id
        WHERE wm.wo_id=%s""", (wo["id"],))
    for m in cur.fetchall():
        print(f"\n• {m['code']} {m['name']} × {float(m['quantity'] or 0):g} — {m['status']}")
        cur.execute("""SELECT si.serial, si.status, si.warehouse_id, si.subscriber_id FROM serial_items si
            WHERE si.product_id=%s AND si.warehouse_id=%s ORDER BY si.status, si.serial""", (m["pid"], wo["warehouse_id"]))
        rows = cur.fetchall()
        print(f"  serial của mã này trong kho KTV: {len(rows)}")
        for r in rows[:20]:
            print(f"    {r['serial']:28} {r['status']:12} thuê bao {r['subscriber_id'] or '—'}")
        cur.execute("""SELECT w2.wo_code, wm.quantity FROM wo_materials wm JOIN work_orders w2 ON wm.wo_id=w2.id
            JOIN users u2 ON w2.technician_user_id=u2.id
            WHERE wm.status='declared' AND wm.product_id=%s AND u2.warehouse_id=%s AND wm.wo_id<>%s""", (m["pid"], wo["warehouse_id"], wo["id"]))
        for r in cur.fetchall():
            print(f"  đang giữ cho WO khác (chờ điều chuyển): {r['wo_code']} × {float(r['quantity']):g}")
    try:
        cur.execute("""SELECT r.req_no, r.status, p.code, l.quantity, l.issued_qty FROM stock_requests r
            JOIN stock_request_lines l ON l.request_id=r.id JOIN products p ON l.product_id=p.id WHERE r.wo_id=%s""", (wo["id"],))
        rq = cur.fetchall()
        if rq: print("\nYêu cầu xuất kho của WO:")
        for r in rq:
            print(f"  {r['req_no']} {r['status']:10} {r['code']} đã xuất {float(r['issued_qty']):g}/{float(r['quantity']):g}")
    except mysql.connector.Error:
        pass
    cur.close(); c.close()


if __name__ == "__main__":
    main()
