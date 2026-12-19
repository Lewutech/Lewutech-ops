# -*- coding: utf-8 -*-
"""Sao lưu & phục hồi (12/2026) — Hệ thống › Sao lưu & phục hồi (chỉ Quản trị).

Một bản sao lưu = 1 tệp `lewutech_YYYYmmdd_HHMMSS.tar` gồm:
    manifest.json      phiên bản, thời điểm, CSDL, số bảng, commit git, người tạo
    database.sql.gz    mysqldump --single-transaction (không khóa bảng, hệ thống vẫn chạy)
    uploads.tar.gz     tệp đính kèm (/opt/wms/uploads) — tùy chọn

Nơi lưu: thư mục trên VPS (luôn có) + tùy chọn SFTP (máy chủ khác, dùng khóa SSH) + Google Drive (Shared Drive,
tài khoản dịch vụ). Giữ N bản gần nhất ở mỗi nơi.

Trạng thái KHÔNG nằm trong CSDL (phục hồi CSDL sẽ ghi đè): cấu hình ở `settings.json`, nhật ký ở `jobs.jsonl`
trong thư mục sao lưu. Bí mật không lưu trong CSDL: SFTP dùng khóa SSH trên VPS, Google Drive dùng tệp
tài khoản dịch vụ trên VPS.

Phục hồi: kiểm tra tệp → tự sao lưu an toàn trước → nạp CSDL (+ tệp đính kèm nếu chọn). Cần gõ "PHUC HOI" và
nhập lại mật khẩu quản trị.

Dòng lệnh (cron / khi web không chạy):
    python3 backup_mgr.py backup            sao lưu ngay (đẩy lên SFTP / Drive theo cấu hình)
    python3 backup_mgr.py list
    python3 backup_mgr.py restore <tệp.tar> [--files]
"""
import datetime as _dt
import fcntl
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import threading
import time

from flask import jsonify, request, send_file, session

NAME_RE = re.compile(r"^lewutech_\d{8}_\d{6}(_[a-z-]+)?\.tar$")
DEFAULTS = {
    "auto": True, "time": "02:30", "keep_local": 14, "include_files": True,
    "sftp_enabled": False, "sftp_host": "", "sftp_port": 22, "sftp_user": "", "sftp_dir": "lewutech-backups",
    "sftp_key": "~/.ssh/id_ed25519", "sftp_keep": 30,
    "gdrive_enabled": False, "gdrive_folder": "", "gdrive_credentials": "/opt/wms/gdrive-service-account.json", "gdrive_keep": 30,
}
CHUNK = 8 * 1024 * 1024


def _app_dir():
    return "/opt/wms" if os.path.isdir("/opt/wms") else os.path.dirname(os.path.abspath(__file__))


def backup_dir():
    d = os.environ.get("WMS_BACKUP_DIR") or os.path.join(_app_dir(), "backups")
    os.makedirs(d, mode=0o700, exist_ok=True)
    return d


def load_settings():
    s = dict(DEFAULTS)
    try:
        with open(os.path.join(backup_dir(), "settings.json"), encoding="utf-8") as f:
            s.update(json.load(f))
    except (OSError, ValueError):
        pass
    return s


def save_settings(s):
    p = os.path.join(backup_dir(), "settings.json")
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(s, f, ensure_ascii=False, indent=1)
    os.chmod(tmp, 0o600)
    os.replace(tmp, p)


def log_job(rec):
    with open(os.path.join(backup_dir(), "jobs.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")


def read_jobs(limit=100):
    p = os.path.join(backup_dir(), "jobs.jsonl")
    try:
        with open(p, encoding="utf-8") as f:
            lines = f.readlines()[-2000:]
    except OSError:
        return []
    out = []
    for ln in lines:
        try: out.append(json.loads(ln))
        except ValueError: pass
    # gộp theo id: bản ghi sau ghi đè bản ghi trước (running → done)
    by = {}
    for r in out:
        by.setdefault(r.get("id"), {}).update(r)
    jobs = sorted(by.values(), key=lambda r: r.get("started") or "", reverse=True)
    return jobs[:limit]


class Busy(Exception):
    pass


class _Lock:
    """Khóa liên tiến trình (Gunicorn nhiều worker + luồng hẹn giờ + dòng lệnh)."""
    def __init__(self):
        self.f = None

    def __enter__(self):
        self.f = open(os.path.join(backup_dir(), ".lock"), "w")
        try:
            fcntl.flock(self.f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.f.close()
            raise Busy("Đang có một lần sao lưu / phục hồi khác chạy")
        return self

    def __exit__(self, *a):
        try:
            fcntl.flock(self.f, fcntl.LOCK_UN); self.f.close()
        except Exception:
            pass


def _mysql_args(db, tool):
    args = [tool, "--default-character-set=utf8mb4", "-h", str(db.get("host") or "localhost")]
    if db.get("port"): args += ["-P", str(db["port"])]
    if db.get("unix_socket"): args += ["-S", db["unix_socket"]]
    args += ["-u", str(db.get("user") or "")]
    env = dict(os.environ, MYSQL_PWD=str(db.get("password") or ""))
    return args, env


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(CHUNK), b""):
            h.update(b)
    return h.hexdigest()


def _git_commit():
    try:
        return subprocess.run(["git", "-C", _app_dir(), "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                              timeout=5).stdout.strip()
    except Exception:
        return ""


def list_local():
    d = backup_dir()
    out = []
    for n in os.listdir(d):
        if NAME_RE.match(n):
            p = os.path.join(d, n)
            st = os.stat(p)
            out.append({"name": n, "size": st.st_size, "mtime": _dt.datetime.fromtimestamp(st.st_mtime)})
    return sorted(out, key=lambda x: x["name"], reverse=True)


def read_manifest(path):
    with tarfile.open(path, "r:") as t:
        m = t.extractfile("manifest.json")
        if not m: raise ValueError("Thiếu manifest.json")
        man = json.load(m)
        names = t.getnames()
    if "database.sql.gz" not in names: raise ValueError("Thiếu database.sql.gz")
    man["has_files"] = "uploads.tar.gz" in names
    return man


# ── SFTP (dùng lệnh sftp của OpenSSH, không cần thư viện thêm) ───────────────
def _sftp(s, batch, timeout=600):
    key = os.path.expanduser(s.get("sftp_key") or "")
    if not (s.get("sftp_host") and s.get("sftp_user")): raise RuntimeError("Chưa nhập máy chủ / người dùng SFTP")
    if not os.path.isfile(key): raise RuntimeError(f"Không thấy khóa SSH {key} — bấm 'Tạo khóa SSH' rồi thêm khóa công khai vào máy đích")
    cmd = ["sftp", "-i", key, "-P", str(int(s.get("sftp_port") or 22)), "-o", "BatchMode=yes",
           "-o", "StrictHostKeyChecking=accept-new", "-o", "ConnectTimeout=15", "-b", "-",
           f"{s['sftp_user']}@{s['sftp_host']}"]
    r = subprocess.run(cmd, input=batch, capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout or "SFTP lỗi").strip()[-400:])
    return r.stdout


def _q(p):
    return '"' + str(p).replace('"', '') + '"'


def sftp_upload(s, path):
    d = (s.get("sftp_dir") or ".").rstrip("/")
    _sftp(s, f"-mkdir {_q(d)}\nput {_q(path)} {_q(d + '/' + os.path.basename(path))}\n", timeout=3600)
    keep = int(s.get("sftp_keep") or 0)
    if keep > 0:
        out = _sftp(s, f"ls -1 {_q(d)}\n")
        names = sorted({os.path.basename(x.strip()) for x in out.splitlines() if NAME_RE.match(os.path.basename(x.strip()))}, reverse=True)
        old = names[keep:]
        if old:
            _sftp(s, "".join(f"-rm {_q(d + '/' + n)}\n" for n in old))
        return len(old)
    return 0


def sftp_test(s):
    d = (s.get("sftp_dir") or ".").rstrip("/")
    _sftp(s, f"-mkdir {_q(d)}\nls -1 {_q(d)}\n", timeout=60)
    return True


# ── Google Drive (tài khoản dịch vụ, nên đặt thư mục trong Shared Drive) ─────
def _gdrive(s):
    from google.oauth2 import service_account
    from google.auth.transport.requests import AuthorizedSession
    p = s.get("gdrive_credentials") or ""
    if not os.path.isfile(p): raise RuntimeError(f"Không thấy tệp tài khoản dịch vụ {p}")
    if not s.get("gdrive_folder"): raise RuntimeError("Chưa nhập ID thư mục Google Drive")
    cred = service_account.Credentials.from_service_account_file(p, scopes=["https://www.googleapis.com/auth/drive"])
    return AuthorizedSession(cred)


def _gd_list(sess, folder):
    q = f"'{folder}' in parents and name contains 'lewutech_' and trashed=false"
    r = sess.get("https://www.googleapis.com/drive/v3/files", params={
        "q": q, "fields": "files(id,name,size,createdTime)", "orderBy": "name desc", "pageSize": 1000,
        "supportsAllDrives": "true", "includeItemsFromAllDrives": "true"}, timeout=60)
    if r.status_code != 200: raise RuntimeError(f"Drive {r.status_code}: {r.text[:300]}")
    return [f for f in r.json().get("files", []) if NAME_RE.match(f["name"])]


def gdrive_upload(s, path):
    sess = _gdrive(s)
    size = os.path.getsize(path)
    r = sess.post("https://www.googleapis.com/upload/drive/v3/files",
                  params={"uploadType": "resumable", "supportsAllDrives": "true"},
                  json={"name": os.path.basename(path), "parents": [s["gdrive_folder"]]},
                  headers={"X-Upload-Content-Type": "application/x-tar", "X-Upload-Content-Length": str(size)}, timeout=60)
    if r.status_code != 200: raise RuntimeError(f"Drive {r.status_code}: {r.text[:300]}")
    url = r.headers["Location"]
    with open(path, "rb") as f:
        pos = 0
        while pos < size:
            buf = f.read(CHUNK)
            end = pos + len(buf) - 1
            rr = sess.put(url, data=buf, headers={"Content-Range": f"bytes {pos}-{end}/{size}"}, timeout=600)
            if rr.status_code not in (200, 201, 308):
                raise RuntimeError(f"Drive {rr.status_code}: {rr.text[:300]}")
            pos = end + 1
    keep = int(s.get("gdrive_keep") or 0)
    removed = 0
    if keep > 0:
        for f in _gd_list(sess, s["gdrive_folder"])[keep:]:
            sess.delete(f"https://www.googleapis.com/drive/v3/files/{f['id']}", params={"supportsAllDrives": "true"}, timeout=60)
            removed += 1
    return removed


def gdrive_test(s):
    return len(_gd_list(_gdrive(s), s["gdrive_folder"]))


# ── Sao lưu / phục hồi ─────────────────────────────────────────────────────
def make_backup(db, trigger="manual", user=None, include_files=None, push=True, suffix=""):
    s = load_settings()
    if include_files is None: include_files = bool(s.get("include_files"))
    jid = _dt.datetime.now().strftime("%Y%m%d%H%M%S") + "-" + os.urandom(2).hex()
    stamp = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    name = f"lewutech_{stamp}{('_' + suffix) if suffix else ''}.tar"
    d = backup_dir()
    final = os.path.join(d, name)
    rec = {"id": jid, "type": "backup", "trigger": trigger, "user": user, "file": name, "status": "running",
           "started": _dt.datetime.now().isoformat(timespec="seconds")}
    with _Lock():
        log_job(rec)
        work = tempfile.mkdtemp(prefix="lwtbk_", dir=d)
        try:
            # 1) CSDL
            sqlgz = os.path.join(work, "database.sql.gz")
            args, env = _mysql_args(db, "mysqldump")
            args += ["--single-transaction", "--quick", "--triggers", "--no-tablespaces", "--hex-blob", str(db["database"])]
            p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
            with gzip.open(sqlgz, "wb", compresslevel=6) as gz:
                for b in iter(lambda: p.stdout.read(CHUNK), b""):
                    gz.write(b)
            err = p.stderr.read().decode("utf-8", "replace")
            if p.wait() != 0:
                raise RuntimeError("mysqldump lỗi: " + err.strip()[-400:])
            with gzip.open(sqlgz, "rb") as gz:
                tail = b""
                for b in iter(lambda: gz.read(CHUNK), b""):
                    tail = (tail + b)[-4096:]
            if b"Dump completed" not in tail:
                raise RuntimeError("Tệp sao lưu CSDL không trọn vẹn (thiếu dòng 'Dump completed')")
            # 2) Tệp đính kèm
            up = os.path.join(_app_dir(), "uploads")
            nfiles = 0
            if include_files and os.path.isdir(up):
                with tarfile.open(os.path.join(work, "uploads.tar.gz"), "w:gz") as t:
                    for root, _dirs, files in os.walk(up):
                        for fn in files:
                            fp = os.path.join(root, fn)
                            t.add(fp, arcname=os.path.relpath(fp, up)); nfiles += 1
            # 3) Manifest + đóng gói
            man = {"app": "LewuTech Ops", "format": 1, "created": rec["started"], "database": db["database"],
                   "commit": _git_commit(), "trigger": trigger, "user": user, "files": nfiles,
                   "db_gz_size": os.path.getsize(sqlgz)}
            with open(os.path.join(work, "manifest.json"), "w", encoding="utf-8") as f:
                json.dump(man, f, ensure_ascii=False, indent=1)
            tmp = final + ".part"
            with tarfile.open(tmp, "w:") as t:
                for n in ("manifest.json", "database.sql.gz", "uploads.tar.gz"):
                    if os.path.exists(os.path.join(work, n)): t.add(os.path.join(work, n), arcname=n)
            os.chmod(tmp, 0o600)
            os.replace(tmp, final)
            rec.update(size=os.path.getsize(final), sha256=_sha256(final), files=nfiles)
        except Exception as e:
            rec.update(status="failed", error=str(e)[:600], finished=_dt.datetime.now().isoformat(timespec="seconds"))
            log_job(rec)
            raise
        finally:
            shutil.rmtree(work, ignore_errors=True)
        # 4) Giữ N bản trên VPS
        keep = int(s.get("keep_local") or 0)
        if keep > 0:
            for old in [x for x in list_local() if not x["name"].endswith("_pre-restore.tar")][keep:]:
                try: os.remove(os.path.join(d, old["name"]))
                except OSError: pass
    # 5) Đẩy ra ngoài (ngoài khóa để không chặn thao tác khác quá lâu)
    dest = {}
    if push:
        if s.get("sftp_enabled"):
            try: dest["sftp"] = {"ok": True, "removed": sftp_upload(s, final)}
            except Exception as e: dest["sftp"] = {"ok": False, "error": str(e)[:300]}
        if s.get("gdrive_enabled"):
            try: dest["gdrive"] = {"ok": True, "removed": gdrive_upload(s, final)}
            except Exception as e: dest["gdrive"] = {"ok": False, "error": str(e)[:300]}
    rec.update(status="ok" if all(v.get("ok") for v in dest.values()) else "partial", dest=dest,
               finished=_dt.datetime.now().isoformat(timespec="seconds"))
    log_job(rec)
    return rec


def _safe_members(t):
    for m in t.getmembers():
        n = m.name
        if n.startswith("/") or ".." in n.split("/") or not (m.isfile() or m.isdir()):
            raise ValueError(f"Tệp nén có đường dẫn không an toàn: {n}")
        yield m


def restore_backup(db, path, user=None, with_files=False, safety=True):
    man = read_manifest(path)
    jid = _dt.datetime.now().strftime("%Y%m%d%H%M%S") + "-" + os.urandom(2).hex()
    rec = {"id": jid, "type": "restore", "user": user, "file": os.path.basename(path), "with_files": with_files,
           "status": "running", "started": _dt.datetime.now().isoformat(timespec="seconds"), "source_created": man.get("created")}
    pre = None
    if safety:
        pre = make_backup(db, trigger="pre-restore", user=user, include_files=with_files, push=False, suffix="pre-restore")
        rec["safety_backup"] = pre["file"]
    with _Lock():
        log_job(rec)
        try:
            with tarfile.open(path, "r:") as t:
                sqlf = t.extractfile("database.sql.gz")
                args, env = _mysql_args(db, "mysql")
                args += [str(db["database"])]
                p = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
                errbuf = io.BytesIO()

                def _drain():
                    for b in iter(lambda: p.stderr.read(4096), b""): errbuf.write(b)
                th = threading.Thread(target=_drain, daemon=True); th.start()
                with gzip.GzipFile(fileobj=sqlf) as gz:
                    for b in iter(lambda: gz.read(CHUNK), b""):
                        p.stdin.write(b)
                p.stdin.close()
                rc = p.wait(); th.join(5)
                if rc != 0:
                    raise RuntimeError("mysql lỗi: " + errbuf.getvalue().decode("utf-8", "replace").strip()[-400:])
                if with_files and man.get("has_files"):
                    up = os.path.join(_app_dir(), "uploads")
                    inner = t.extractfile("uploads.tar.gz")
                    with tarfile.open(fileobj=inner, mode="r:gz") as ut:
                        ut.extractall(up, members=list(_safe_members(ut)))
            rec.update(status="ok", finished=_dt.datetime.now().isoformat(timespec="seconds"))
        except Exception as e:
            rec.update(status="failed", error=str(e)[:600], finished=_dt.datetime.now().isoformat(timespec="seconds"))
            log_job(rec)
            raise
        log_job(rec)
    return rec


def ensure_ssh_key(s):
    key = os.path.expanduser(s.get("sftp_key") or "~/.ssh/id_ed25519")
    if not os.path.isfile(key):
        os.makedirs(os.path.dirname(key), mode=0o700, exist_ok=True)
        r = subprocess.run(["ssh-keygen", "-t", "ed25519", "-N", "", "-C", "lewutech-backup", "-f", key],
                           capture_output=True, text=True, timeout=30)
        if r.returncode != 0: raise RuntimeError(r.stderr.strip()[-300:])
    with open(key + ".pub", encoding="utf-8") as f:
        return f.read().strip()


# ── Gắn vào web ─────────────────────────────────────────────────────────────
def init(app, ctx):
    H = lambda n: ctx[n]
    state = {"running": None}

    def _db():
        return dict(H("DB"))

    def _admin():
        return H("logged_in")() and H("is_admin")()

    def _deny():
        return jsonify({"ok": False, "error": "Chỉ quản trị hệ thống"}), 403

    def _notify_fail(title, msg):
        try: H("notify_roles")(["admin"], "system", title, msg, "/wms/backups")
        except Exception: pass

    def _run_bg(kind, fn):
        if state["running"]:
            return False
        state["running"] = kind

        def run():
            try:
                rec = fn()
                if rec and rec.get("status") == "partial":
                    bad = ", ".join(k for k, v in (rec.get("dest") or {}).items() if not v.get("ok"))
                    _notify_fail("Sao lưu: không đẩy được bản sao ra ngoài", f"{rec.get('file')} — lỗi ở: {bad}")
            except Busy:
                pass
            except Exception as e:
                app.logger.warning("backup %s: %s", kind, e)
                _notify_fail("Sao lưu / phục hồi THẤT BẠI" if kind == "backup" else "Phục hồi THẤT BẠI", str(e)[:250])
            finally:
                state["running"] = None
        threading.Thread(target=run, name=f"lwt-{kind}", daemon=True).start()
        return True

    # Hẹn giờ tự sao lưu (chạy trong tiến trình chính khi Gunicorn preload_app)
    def _loop():
        time.sleep(45)
        while True:
            try:
                s = load_settings()
                if s.get("auto"):
                    now = _dt.datetime.now()
                    hh, mm = (int(x) for x in str(s.get("time") or "02:30").split(":")[:2])
                    due = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
                    today = now.strftime("%Y-%m-%d")
                    done_today = any(j.get("type") == "backup" and j.get("trigger") == "auto" and (j.get("started") or "").startswith(today)
                                     for j in read_jobs(50))
                    if now >= due and not done_today:
                        try:
                            rec = make_backup(_db(), trigger="auto")
                            if rec.get("status") == "partial":
                                _notify_fail("Sao lưu tự động: không đẩy được bản sao ra ngoài", rec.get("file", ""))
                        except Busy:
                            pass
                        except Exception as e:
                            app.logger.warning("auto backup: %s", e)
                            _notify_fail("Sao lưu tự động THẤT BẠI", str(e)[:250])
            except Exception as e:
                app.logger.warning("backup scheduler: %s", e)
            time.sleep(60)
    if os.environ.get("WMS_BACKUP_AUTO", "1") != "0" and not ctx.get("_backup_thread"):
        ctx["_backup_thread"] = threading.Thread(target=_loop, name="backup-auto", daemon=True)
        ctx["_backup_thread"].start()

    @app.route("/wms/backups")
    def backups_page():
        from flask import redirect
        if not H("logged_in")(): return redirect("/wms/login")
        if not H("is_admin")(): return redirect("/home")
        s = load_settings()
        files = list_local()
        jobs = read_jobs(40)
        last_ok = next((j for j in jobs if j.get("type") == "backup" and j.get("status") in ("ok", "partial")), None)
        try:
            du = shutil.disk_usage(backup_dir())
            disk = {"free": du.free, "total": du.total}
        except OSError:
            disk = None
        pub = None
        key = os.path.expanduser(s.get("sftp_key") or "")
        if key and os.path.isfile(key + ".pub"):
            try: pub = open(key + ".pub", encoding="utf-8").read().strip()
            except OSError: pub = None
        return H("render")("main.html", page="backups", bk=s, bk_files=files, bk_jobs=jobs, bk_last=last_ok,
                           bk_dir=backup_dir(), bk_disk=disk, bk_pub=pub, bk_running=state["running"],
                           bk_gd_ok=os.path.isfile(s.get("gdrive_credentials") or ""), **H("base_ctx")())

    @app.route("/wms/api/backups/settings", methods=["POST"])
    def api_backup_settings():
        if not _admin(): return _deny()
        d = request.json or {}
        s = load_settings()
        try:
            for k in ("auto", "include_files", "sftp_enabled", "gdrive_enabled"):
                if k in d: s[k] = bool(d[k])
            if "time" in d:
                if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(d["time"])): raise ValueError("Giờ sao lưu dạng HH:MM")
                s["time"] = d["time"]
            for k, lo, hi in (("keep_local", 1, 365), ("sftp_keep", 0, 3650), ("gdrive_keep", 0, 3650), ("sftp_port", 1, 65535)):
                if k in d: s[k] = min(hi, max(lo, int(d[k])))
            for k in ("sftp_host", "sftp_user", "sftp_dir", "sftp_key", "gdrive_folder", "gdrive_credentials"):
                if k in d:
                    v = str(d[k] or "").strip()
                    if re.search(r"[\"'`;|&$<>\r\n]", v) or (k != "sftp_dir" and " " in v):
                        raise ValueError(f"Giá trị {k} có ký tự không hợp lệ")
                    s[k] = v
        except (TypeError, ValueError) as e:
            return jsonify({"ok": False, "error": str(e)}), 400
        save_settings(s)
        H("log_action")("Cập nhật cấu hình sao lưu", "backups", None)
        return jsonify({"ok": True})

    @app.route("/wms/api/backups/run", methods=["POST"])
    def api_backup_run():
        if not _admin(): return _deny()
        inc = (request.json or {}).get("include_files")
        user = session.get("username")
        if not _run_bg("backup", lambda: make_backup(_db(), trigger="manual", user=user, include_files=inc)):
            return jsonify({"ok": False, "error": "Đang có tác vụ sao lưu / phục hồi chạy"}), 409
        H("log_action")("Sao lưu thủ công", "backups", None)
        return jsonify({"ok": True})

    @app.route("/wms/api/backups/status")
    def api_backup_status():
        if not _admin(): return _deny()
        return jsonify({"ok": True, "running": state["running"], "jobs": read_jobs(5)})

    def _file(name):
        if not NAME_RE.match(name or ""): return None
        p = os.path.join(backup_dir(), name)
        return p if os.path.isfile(p) else None

    @app.route("/wms/backups/<name>/download")
    def backup_download(name):
        if not _admin(): return _deny()
        p = _file(name)
        if not p: return jsonify({"ok": False, "error": "Không tìm thấy"}), 404
        H("log_action")(f"Tải bản sao lưu {name}", "backups", None)
        return send_file(p, as_attachment=True, download_name=name, mimetype="application/x-tar")

    @app.route("/wms/api/backups/<name>", methods=["DELETE"])
    def api_backup_delete(name):
        if not _admin(): return _deny()
        p = _file(name)
        if not p: return jsonify({"ok": False, "error": "Không tìm thấy"}), 404
        os.remove(p)
        H("log_action")(f"Xóa bản sao lưu {name}", "backups", None)
        return jsonify({"ok": True})

    @app.route("/wms/api/backups/<name>/info")
    def api_backup_info(name):
        if not _admin(): return _deny()
        p = _file(name)
        if not p: return jsonify({"ok": False, "error": "Không tìm thấy"}), 404
        try:
            return jsonify({"ok": True, "manifest": read_manifest(p)})
        except Exception as e:
            return jsonify({"ok": False, "error": f"Tệp không hợp lệ: {e}"}), 400

    @app.route("/wms/api/backups/upload", methods=["POST"])
    def api_backup_upload():
        if not _admin(): return _deny()
        f = request.files.get("file")
        if not f or not (f.filename or "").endswith(".tar"):
            return jsonify({"ok": False, "error": "Chọn tệp .tar do hệ thống sao lưu tạo ra"}), 400
        name = "lewutech_" + _dt.datetime.now().strftime("%Y%m%d_%H%M%S") + "_uploaded.tar"
        dst = os.path.join(backup_dir(), name)
        f.save(dst + ".part")
        try:
            man = read_manifest(dst + ".part")
        except Exception as e:
            os.remove(dst + ".part")
            return jsonify({"ok": False, "error": f"Tệp không phải bản sao lưu hợp lệ: {e}"}), 400
        os.replace(dst + ".part", dst); os.chmod(dst, 0o600)
        H("log_action")(f"Tải lên bản sao lưu {name}", "backups", None)
        return jsonify({"ok": True, "name": name, "manifest": man})

    @app.route("/wms/api/backups/<name>/restore", methods=["POST"])
    def api_backup_restore(name):
        if not _admin(): return _deny()
        d = request.json or {}
        if (d.get("confirm") or "").strip().upper() != "PHUC HOI":
            return jsonify({"ok": False, "error": 'Gõ đúng "PHUC HOI" để xác nhận'}), 400
        c = H("get_db")(); cur = c.cursor(dictionary=True)
        try:
            cur.execute("SELECT password_hash FROM users WHERE id=%s", (session.get("user_id"),))
            u = cur.fetchone()
        finally:
            cur.close(); c.close()
        if not u or u["password_hash"] != H("hash_pass")(d.get("password") or ""):
            return jsonify({"ok": False, "error": "Mật khẩu quản trị không đúng"}), 403
        p = _file(name)
        if not p: return jsonify({"ok": False, "error": "Không tìm thấy bản sao lưu"}), 404
        try:
            read_manifest(p)
        except Exception as e:
            return jsonify({"ok": False, "error": f"Tệp không hợp lệ: {e}"}), 400
        user = session.get("username")
        H("log_action")(f"PHỤC HỒI từ {name} (kèm tệp: {bool(d.get('with_files'))})", "backups", None)
        if not _run_bg("restore", lambda: restore_backup(_db(), p, user=user, with_files=bool(d.get("with_files")))):
            return jsonify({"ok": False, "error": "Đang có tác vụ sao lưu / phục hồi chạy"}), 409
        return jsonify({"ok": True})

    @app.route("/wms/api/backups/test/<dest>", methods=["POST"])
    def api_backup_test(dest):
        if not _admin(): return _deny()
        s = load_settings()
        try:
            if dest == "sftp":
                sftp_test(s); return jsonify({"ok": True, "message": "Kết nối SFTP thành công"})
            if dest == "gdrive":
                n = gdrive_test(s); return jsonify({"ok": True, "message": f"Kết nối Google Drive thành công ({n} bản sao lưu trong thư mục)"})
        except Exception as e:
            return jsonify({"ok": False, "error": str(e)[:400]}), 502
        return jsonify({"ok": False}), 404

    @app.route("/wms/api/backups/ssh-key", methods=["POST"])
    def api_backup_sshkey():
        if not _admin(): return _deny()
        try:
            return jsonify({"ok": True, "public_key": ensure_ssh_key(load_settings())})
        except Exception as e:
            return jsonify({"ok": False, "error": str(e)}), 500


if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    os.environ.setdefault("WMS_FX_AUTO", "0"); os.environ.setdefault("WMS_BACKUP_AUTO", "0")
    os.environ.setdefault("WMS_WARM_TEMPLATES", "0"); os.environ.setdefault("WMS_SKIP_STARTUP_SCHEMA", "1")
    import app as A  # noqa: E402
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "backup":
        r = make_backup(dict(A.DB), trigger="cli")
        print(r["status"], r["file"], r.get("size"), r.get("dest"))
    elif cmd == "list":
        for f in list_local(): print(f["name"], f["size"])
    elif cmd == "restore" and len(sys.argv) > 2:
        r = restore_backup(dict(A.DB), sys.argv[2], user="cli", with_files="--files" in sys.argv)
        print(r["status"], "bản an toàn:", r.get("safety_backup"))
    else:
        print(__doc__)
