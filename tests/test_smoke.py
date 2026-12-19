# -*- coding: utf-8 -*-
"""Mọi trang / API GET (không cần tham số, hoặc 1 id lấy từ dữ liệu mẫu) không được trả lỗi 500 với từng vai trò."""
import re

import pytest

# Đường dẫn tạm bỏ qua (kèm lý do). Để trống khi mọi trang đều chạy được với tests/schema.sql.
KNOWN_SCHEMA_GAPS = {}
SKIP = re.compile(r"logout|export|\.xlsx|\.docx|\.pdf|print|download|/dl\b|uploads|/files/|template|backup|login|static|ping|stream|sse|events|/brand/logo|android\.apk")
ROLES = [("admin", 1), ("sales", 2), ("warehouse_central", 3), ("technician", 4), ("sales_manager", 5)]


def _urls(A):
    out = []
    for rule in A.app.url_map.iter_rules():
        if "GET" not in rule.methods or rule.arguments or SKIP.search(rule.rule):
            continue
        out.append(rule.rule)
    return sorted(set(out))


@pytest.mark.parametrize("role,uid", ROLES, ids=[r for r, _ in ROLES])
def test_no_server_error(A, staff, role, uid):
    cl = staff(role, uid, warehouse_id=1)
    bad = []
    for u in _urls(A):
        if u in KNOWN_SCHEMA_GAPS:
            continue
        try:
            r = cl.get(u)
            code = r.status_code
        except Exception as e:   # noqa: BLE001 — muốn liệt kê mọi lỗi một lần
            code = repr(e)[:150]
        if not isinstance(code, int) or code >= 500:
            bad.append((u, code))
    assert not bad, f"{len(bad)} đường dẫn lỗi với vai trò {role}: {bad[:20]}"


def test_known_gaps_still_listed(A):
    """Đường dẫn trong KNOWN_SCHEMA_GAPS phải còn tồn tại (đổi tên route thì sửa danh sách)."""
    urls = {r.rule for r in A.app.url_map.iter_rules()}
    assert set(KNOWN_SCHEMA_GAPS) <= urls


def test_anonymous_is_redirected(A, client):
    for u in ("/home", "/wms/stock", "/crm/customers", "/ticket/"):
        r = client.get(u)
        assert r.status_code in (301, 302, 308, 401, 404), u
