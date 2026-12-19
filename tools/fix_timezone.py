#!/usr/bin/env python3
"""Chuyển các mốc thời gian TỰ GHI (created_at, confirmed_at, ...) từ giờ UTC sang giờ Việt Nam (+7).

Bối cảnh: máy chủ chạy giờ UTC nên mọi phiếu / chứng từ lưu giờ chậm 7 tiếng
(phiếu lập 08:47 hiển thị 01:47). Từ bản cập nhật này app.py dùng giờ Việt Nam
cho cả Python và phiên MySQL; script này sửa DỮ LIỆU CŨ cho khớp.

Nguyên tắc:
  • Chỉ cộng 7 giờ cho cột DATETIME do hệ thống tự ghi (tên kết thúc bằng _at,
    và hạn SLA ticket tính tự động). Cột TIMESTAMP được MySQL tự đổi theo
    múi giờ phiên nên KHÔNG đụng tới.
  • Không đụng cột người dùng tự nhập (hạn hoàn thành, ngày dự kiến...).
  • Chỉ sửa bản ghi lập TRƯỚC thời điểm chạy (so với UTC hiện tại), nên chạy
    trước hay sau khi cập nhật code đều đúng, miễn là trong vòng vài giờ.
  • Ghi dấu đã chạy -> chạy lại lần 2 sẽ tự dừng, không cộng 7 giờ lần nữa.

Cách dùng (trên VPS, trong /opt/wms):
  python3 tools/fix_timezone.py            # chạy thử: chỉ in danh sách cột + số dòng sẽ sửa
  python3 tools/fix_timezone.py --apply    # sao lưu CSDL (mysqldump) rồi sửa thật
Tùy chọn: --exclude bang.cot,bang2.cot2  (bỏ qua thêm cột)   --no-backup
"""
import argparse, datetime, os, re, subprocess, sys
import mysql.connector

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(HERE, "..", "app.py")


def load_db_config():
    src = open(APP, encoding="utf-8").read()
    m = re.search(r"^DB = dict\((.*?)\)\n", src, re.S | re.M)
    if not m:
        sys.exit("Không đọc được cấu hình DB trong app.py")
    return eval("dict(" + m.group(1) + ")", {"os": os})


# Cột người dùng tự nhập hoặc là ngày (không phải mốc hệ thống ghi) -> bỏ qua
SKIP_NAME = re.compile(r"(deadline|expected|planned|(^|_)scheduled|due_date|valid_until|(^|_)start_|(^|_)end_|_date$|birth)", re.I)
# Cột không có đuôi _at nhưng do hệ thống tự tính từ giờ hiện tại
EXTRA_AUTO = {"sla_response_due", "sla_resolve_due", "created", "updated", "last_login"}
MARK_TABLE = "_tz_migration"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--no-backup", action="store_true")
    ap.add_argument("--exclude", default="")
    args = ap.parse_args()
    excl = {x.strip().lower() for x in args.exclude.split(",") if x.strip()}

    cfg = load_db_config()
    conn = mysql.connector.connect(**cfg)
    cur = conn.cursor(dictionary=True)
    cur.execute("SET time_zone='+00:00'")
    cur.execute(f"CREATE TABLE IF NOT EXISTS {MARK_TABLE} (id INT PRIMARY KEY, done_at DATETIME, cutoff_utc DATETIME, note TEXT)")
    cur.execute(f"SELECT * FROM {MARK_TABLE} WHERE id=1")
    done = cur.fetchone()
    if done:
        print(f"ĐÃ CHẠY trước đó lúc {done['done_at']} (mốc UTC {done['cutoff_utc']}). Không chạy lại để tránh cộng 7 giờ lần nữa.")
        return
    cur.execute("SELECT UTC_TIMESTAMP() u")
    cutoff = cur.fetchone()["u"]

    cur.execute("""SELECT TABLE_NAME t, COLUMN_NAME c FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA=%s AND DATA_TYPE='datetime' ORDER BY TABLE_NAME, ORDINAL_POSITION""", (cfg["database"],))
    cols = {}
    for r in cur.fetchall():
        t, c = r["t"], r["c"]
        if t == MARK_TABLE or f"{t}.{c}".lower() in excl:
            continue
        auto = c.lower().endswith("_at") or c.lower() in EXTRA_AUTO
        if not auto or (SKIP_NAME.search(c) and c.lower() not in EXTRA_AUTO):
            continue
        cols.setdefault(t, []).append(c)

    cur.execute("""SELECT TABLE_NAME t, COLUMN_NAME c FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA=%s AND DATA_TYPE='datetime' ORDER BY TABLE_NAME""", (cfg["database"],))
    skipped = [f"{r['t']}.{r['c']}" for r in cur.fetchall() if r["c"] not in cols.get(r["t"], []) and r["t"] != MARK_TABLE]

    plan = []
    for t, cs in cols.items():
        has_created = "created_at" in cs
        if has_created:
            cur.execute(f"SELECT COUNT(*) n FROM `{t}` WHERE created_at <= %s", (cutoff,))
            n = cur.fetchone()["n"]
        else:
            cur.execute(f"SELECT COUNT(*) n FROM `{t}` WHERE " + " OR ".join(f"`{c}` <= %s" for c in cs), [cutoff] * len(cs))
            n = cur.fetchone()["n"]
        plan.append((t, cs, has_created, n))

    print(f"Mốc: sửa bản ghi lập trước {cutoff} (UTC).\n")
    print("SẼ CỘNG 7 GIỜ cho các cột:")
    for t, cs, hc, n in plan:
        print(f"  {t:32s} {n:7d} dòng  ← {', '.join(cs)}")
    print("\nGIỮ NGUYÊN (người dùng tự nhập / không phải mốc hệ thống):")
    for x in skipped:
        print("  " + x)
    if not args.apply:
        print("\n→ Đây là CHẠY THỬ. Kiểm tra danh sách trên rồi chạy lại với --apply.")
        print("  Nếu có cột cần bỏ qua: --exclude bang.cot,bang2.cot2")
        return

    if not args.no_backup:
        fn = os.path.join(HERE, "..", f"backup_before_tz_{datetime.datetime.now():%Y%m%d_%H%M%S}.sql")
        env = dict(os.environ, MYSQL_PWD=cfg.get("password", ""))
        print(f"\nSao lưu CSDL vào {os.path.abspath(fn)} ...")
        with open(fn, "w") as f:
            rc = subprocess.call(["mysqldump", "-h", cfg.get("host", "localhost"), "-u", cfg["user"], "--single-transaction",
                                  "--routines", cfg["database"]], stdout=f, env=env)
        if rc != 0:
            sys.exit("Sao lưu thất bại → DỪNG, chưa sửa gì. (Dùng --no-backup nếu đã tự sao lưu.)")

    total = 0
    for t, cs, hc, n in plan:
        sets = ", ".join(f"`{c}` = `{c}` + INTERVAL 7 HOUR" for c in cs)
        if hc:
            cur.execute(f"UPDATE `{t}` SET {sets} WHERE created_at <= %s", (cutoff,))
            total += cur.rowcount
            for c in cs:   # dòng không có created_at: xét riêng từng cột
                if c == "created_at":
                    continue
                cur.execute(f"UPDATE `{t}` SET `{c}` = `{c}` + INTERVAL 7 HOUR WHERE created_at IS NULL AND `{c}` <= %s", (cutoff,))
                total += cur.rowcount
        else:
            for c in cs:
                cur.execute(f"UPDATE `{t}` SET `{c}` = `{c}` + INTERVAL 7 HOUR WHERE `{c}` <= %s", (cutoff,))
                total += cur.rowcount
    cur.execute(f"INSERT INTO {MARK_TABLE} (id, done_at, cutoff_utc, note) VALUES (1, UTC_TIMESTAMP() + INTERVAL 7 HOUR, %s, %s)",
                (cutoff, "; ".join(f"{t}:{','.join(cs)}" for t, cs, _, _ in plan)))
    conn.commit()
    print(f"\nXONG: đã chuyển {total} dòng sang giờ Việt Nam. Khởi động lại app web.")


if __name__ == "__main__":
    main()
