# -*- coding: utf-8 -*-
"""Trang khách hàng dạng tab + liên kết chéo WO / ticket / khách hàng (đợt UX 12/2026)."""


def test_customer_tabs_and_tech_wos(q, staff):
    cid = q("SELECT id FROM customers ORDER BY id LIMIT 1")[0]["id"]
    st = q("SELECT id FROM service_types LIMIT 1")[0]["id"]
    q("INSERT INTO tickets (ticket_no, customer_id, title, description, priority, status, created_by) "
      "VALUES ('C360-TK1', %s, 'Mất kết nối', 'x', 'P2', 'open', 1)", (cid,))
    tid = q("SELECT id FROM tickets WHERE ticket_no='C360-TK1'")[0]["id"]
    q("INSERT INTO work_orders (wo_code, service_type_id, customer_name, status, ticket_id) "
      "VALUES ('C360-WO1', %s, 'KH', 'pending', %s)", (st, tid))
    wid = q("SELECT id FROM work_orders WHERE wo_code='C360-WO1'")[0]["id"]
    html = staff("admin", 1).get(f"/crm/customers/{cid}").data.decode("utf-8")
    for k in ("overview", "sales", "sites", "subs", "support"):
        assert f'data-panel="{k}"' in html and f'data-tab="{k}"' in html
    assert 'class="cu-kpis"' in html
    assert f'href="/wms/workorders/{wid}">C360-WO1</a>' in html          # WO kỹ thuật của khách (qua ticket)
    assert f'href="/ticket/{tid}">C360-TK1</a>' in html
    # WO kỹ thuật → hồ sơ khách hàng; ticket → hồ sơ khách hàng
    wo_html = staff("admin", 1).get(f"/wms/workorders/{wid}").data.decode("utf-8")
    assert f'href="/crm/customers/{cid}"' in wo_html
    tk_html = staff("admin", 1).get(f"/ticket/{tid}").data.decode("utf-8")
    assert f'href="/crm/customers/{cid}"' in tk_html
