#!/usr/bin/env python3
"""Điền thông tin dịch vụ & cước còn trống của thuê bao từ bảng giá hợp đồng.
Thuê bao tạo từ WO kinh doanh không chọn "Dịch vụ triển khai" (dòng báo giá) bị trống gói cước,
tốc độ, cước tháng. Script lấy từ dòng cước tháng / trả trước của hợp đồng (gồm phụ lục kèm và phụ lục
đã ký) — CHỈ khi hợp đồng có đúng 1 dòng như vậy, hoặc thuê bao đã được chọn dòng; chỉ điền ô đang
trống (cước tháng = 0 coi là trống), không ghi đè ô đã có. Thuê bao có hợp đồng nhiều dòng: chọn dòng
ở trang thuê bao (↻ Lấy từ hợp đồng).
  python3 tools/fill_subscriber_info.py           # chạy thử: liệt kê thuê bao sẽ điền
  python3 tools/fill_subscriber_info.py --apply   # điền (tự mysqldump bảng subscribers trước)
"""
import argparse, os, re, subprocess, sys, datetime
import mysql.connector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..")))
from lwt.crm.subscribers import ensure, fill_from_contract, contract_lines  # noqa: E402

src = open(os.path.join(HERE, "..", "app.py"), encoding="utf-8").read()
DB = eval("dict(" + re.search(r"^DB = dict\((.*?)\)\n", src, re.S | re.M).group(1) + ")", {"os": os})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    c = mysql.connector.connect(**DB)
    cur = c.cursor(dictionary=True)
    ensure(cur); c.commit()
    cur.execute("""SELECT id, sub_code, contract_id FROM subscribers WHERE contract_id IS NOT NULL AND status<>'terminated'
        AND (COALESCE(package_name,'')='' OR COALESCE(bw_domestic,'')='' OR monthly_fee=0 OR COALESCE(install_address,'')='')
        ORDER BY id""")
    subs = cur.fetchall()
    done, multi = [], []
    for s in subs:
        ch = fill_from_contract(cur, s["id"])
        if ch:
            done.append((s, ch))
        elif len(contract_lines(cur, s["contract_id"])) > 1:
            multi.append(s)
    for s, ch in done:
        cur.execute("SELECT package_name, bw_domestic, bw_intl, monthly_fee FROM subscribers WHERE id=%s", (s["id"],))
        r = cur.fetchone()
        print(f"{s['sub_code']:24} điền: {', '.join(ch):55} → {r['package_name'] or ''} | {r['bw_domestic'] or ''} | {float(r['monthly_fee'] or 0):,.0f} đ")
    if multi:
        print(f"\n{len(multi)} thuê bao có hợp đồng nhiều dòng dịch vụ — chọn dòng ở trang thuê bao (↻ Lấy từ hợp đồng):")
        for s in multi[:50]:
            print("  ", s["sub_code"])
    if not done:
        c.rollback(); print("\nKhông có thuê bao nào điền được tự động."); return
    if not a.apply:
        c.rollback(); print(f"\n→ CHẠY THỬ ({len(done)} thuê bao). Kiểm tra lại rồi chạy với --apply."); return
    c.rollback()
    name = f"backup_subscribers_{datetime.datetime.now():%Y%m%d_%H%M%S}.sql"
    bk, err = None, None
    for d in (os.path.abspath(os.path.join(HERE, "..")), os.path.expanduser("~"), "/tmp"):
        p = os.path.join(d, name)
        try:
            with open(p, "w") as f:
                subprocess.run(["mysqldump", "-h", DB.get("host", "localhost"), "-u", DB["user"], f"-p{DB['password']}", DB["database"],
                                "subscribers"], stdout=f, check=True)
            os.chmod(p, 0o600); bk = p; break
        except Exception as e:
            err = e
            try:
                if os.path.exists(p) and os.path.getsize(p) == 0: os.remove(p)
            except OSError:
                pass
    if not bk:
        print("⚠ Không sao lưu được (", err, ") – DỪNG, chưa sửa gì."); return
    print("Đã sao lưu:", bk)
    n = 0
    for s, _ in done:
        if fill_from_contract(cur, s["id"]): n += 1
    c.commit()
    print(f"\nXONG: đã điền thông tin cho {n} thuê bao.")


if __name__ == "__main__":
    main()
