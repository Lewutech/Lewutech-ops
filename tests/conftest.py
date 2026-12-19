# -*- coding: utf-8 -*-
"""Khung test chung.

Mỗi lần chạy tạo một CSDL MariaDB/MySQL tạm (wms_test_<pid>), nạp tests/schema.sql + dữ liệu mẫu tối thiểu,
rồi import app.py trỏ vào CSDL đó. Chạy xong xóa CSDL.

Biến môi trường (mặc định hợp với máy dev có MariaDB cài sẵn, đăng nhập root qua socket):
    WMS_TEST_DB_HOST (localhost)  WMS_TEST_DB_PORT (3306)  WMS_TEST_DB_USER (root)  WMS_TEST_DB_PASSWORD ("")
Tài khoản phải có quyền CREATE / DROP DATABASE.

Ứng dụng còn đọc template / tệp theo đường dẫn cố định /opt/wms → máy chạy test cần /opt/wms trỏ tới thư mục repo
(CI tự tạo symlink; máy dev: sudo ln -s "$PWD" /opt/wms). Sẽ bỏ khi chuyển cấu hình đường dẫn vào lwt/core.

    pytest -q                  # toàn bộ
    pytest -q tests/test_portal_api.py -k login
"""
import os
import pathlib
import re
import sys
import time

import mysql.connector
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCHEMA = pathlib.Path(__file__).with_name("schema.sql")
DBNAME = f"wms_test_{os.getpid()}"
CONN = dict(host=os.environ.get("WMS_TEST_DB_HOST", "localhost"), port=int(os.environ.get("WMS_TEST_DB_PORT", "3306")),
            user=os.environ.get("WMS_TEST_DB_USER", "root"), password=os.environ.get("WMS_TEST_DB_PASSWORD", ""))

ADMIN_PW = "Admin12345"


def _statements(sql):
    sql = re.sub(r"^--.*$", "", sql, flags=re.M)
    return [s.strip() for s in sql.split(";\n") if s.strip()]


@pytest.fixture(scope="session")
def A():
    """Module app.py đã import, trỏ vào CSDL test có dữ liệu mẫu."""
    c = mysql.connector.connect(**CONN)
    cur = c.cursor()
    cur.execute(f"DROP DATABASE IF EXISTS `{DBNAME}`")
    cur.execute(f"CREATE DATABASE `{DBNAME}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
    cur.execute(f"USE `{DBNAME}`")
    for st in _statements(SCHEMA.read_text(encoding="utf-8")):
        cur.execute(st)
    c.commit()

    os.environ.update(WMS_DB_HOST=CONN["host"], WMS_DB_USER=CONN["user"], WMS_DB_PASSWORD=CONN["password"], WMS_DB_NAME=DBNAME,
                      WMS_WARM_TEMPLATES="0", WMS_FX_AUTO="0", WMS_BACKUP_AUTO="0", WMS_SECRET_KEY="test-secret")
    os.environ.pop("WMS_PORTAL_HOSTS", None)
    sys.path.insert(0, str(ROOT))
    import app as A
    A.DB["port"] = CONN["port"]
    A.app.config.update(TESTING=True)
    _seed(A)
    yield A
    cur.execute(f"DROP DATABASE IF EXISTS `{DBNAME}`")
    cur.close(); c.close()


def _seed(A):
    c = A.get_db(); cur = c.cursor()
    pw = A.hash_pass(ADMIN_PW)
    cur.executemany("INSERT INTO users (id, username, full_name, role, active, warehouse_id, password_hash) VALUES (%s,%s,%s,%s,1,%s,%s)", [
        (1, "admin", "Quản trị", "admin", None, pw),
        (2, "sales1", "Nhân viên KD", "sales", None, pw),
        (3, "kho1", "Thủ kho", "warehouse_central", 1, pw),
        (4, "ktv1", "Kỹ thuật viên", "technician", 2, pw),
        (5, "qlkd", "Quản lý KD", "sales_manager", None, pw),
    ])
    cur.executemany("INSERT INTO warehouses (id, code, name, type, active) VALUES (%s,%s,%s,%s,1)",
                    [(1, "KT", "Kho tổng", "central"), (2, "KTV1", "Kho KTV 1", "technician")])
    cur.execute("INSERT INTO customers (id, code, name, tax_code, type, status, sales_user_id) VALUES (1,'KH-0001','Công ty ABC','0312345678','sme','active',2)")
    cur.executemany("INSERT INTO sla_rules (priority, label, response_hours, resolve_hours) VALUES (%s,%s,%s,%s)",
                    [("P1", "Khẩn cấp", 1, 4), ("P2", "Cao", 2, 8), ("P3", "Thường", 4, 24), ("P4", "Thấp", 8, 72)])
    c.commit(); cur.close(); c.close()
    # Các bảng do module tự tạo khi khởi động
    for fn in ("contract_ext_ensure", "endpoints_ensure", "ticket_ext_ensure", "combo_ensure", "fx_bank_ensure",
               "site_config_ensure", "portal_ensure", "portal_api_ensure", "movement_drafts_ensure"):
        if fn in A.__dict__:
            A.__dict__[fn]()


@pytest.fixture(scope="session")
def q(A):
    """q(sql, params) → danh sách dict (tự commit)."""
    def run(sql, params=()):
        c = A.get_db(); cur = c.cursor(dictionary=True)
        try:
            cur.execute(sql, params)
            rows = cur.fetchall() if cur.with_rows else []
            c.commit()
            return rows
        finally:
            cur.close(); c.close()
    return run


@pytest.fixture
def staff(A):
    """staff(role, user_id) → test client đã đăng nhập nhân viên."""
    def make(role="admin", user_id=1, **extra):
        cl = A.app.test_client()
        with cl.session_transaction() as s:
            s.update(logged_in=True, user_id=user_id, role=role, username=role, full_name=role, _la=time.time(), **extra)
        return cl
    return make


@pytest.fixture
def client(A):
    return A.app.test_client()
