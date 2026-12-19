"""Dashboard Kinh doanh: số liệu theo tháng / nhân viên và chỉ tiêu KPI (lwt/crm/sales_kpi.py)."""
import time

CID = 1


def test_sales_kpi_series_targets_and_scope(A, q, staff):
    A.sales_kpi_ensure()
    tag = str(int(time.time() * 1000))[-8:]
    q("INSERT INTO quotations (code, customer_id, created_by, status, grand_total) VALUES (%s,%s,1,'accepted',12000000)", (f"BGK-{tag}", CID))
    qid = q("SELECT id FROM quotations WHERE code=%s", (f"BGK-{tag}",))[0]["id"]
    q("""INSERT INTO crm_work_orders (wo_code, customer_id, created_by, quotation_id, sales_user_id, status, approved_at, created_at)
         VALUES (%s,%s,1,%s,2,'completed','2031-03-05 09:00:00','2031-03-01 09:00:00')""", (f"WOK-{tag}", CID, qid))
    mgr = staff("sales_manager", 5)
    # Quản lý KD đặt chỉ tiêu cho Sales 2 và toàn công ty
    r = mgr.post("/crm/api/sales-targets", json={"year": 2031, "user_id": 2, "targets": {"revenue": [10000000] * 12, "new_customers": [1] * 12}}).json
    assert r["ok"], r
    assert mgr.post("/crm/api/sales-targets", json={"year": 2031, "user_id": 0, "targets": {"revenue": [5] * 11}}).json["ok"] is False
    d = mgr.get("/crm/api/sales-kpi?year=2031").json["data"]
    assert d["can_set_targets"] and d["series"]["revenue"]["2031"]["2"][2] == 12000000
    assert d["targets"]["revenue"]["2"] == [10000000] * 12
    assert any(u["id"] == 2 for u in d["users"])
    # Sales chỉ thấy số của mình, không đặt được chỉ tiêu
    s = staff("sales", 2)
    ds = s.get("/crm/api/sales-kpi?year=2031&sales=5").json["data"]
    assert ds["only"] == 2 and ds["scope_mine"] and not ds["can_set_targets"]
    assert set(ds["series"]["revenue"]["2031"]) <= {"2"}
    assert s.post("/crm/api/sales-targets", json={"year": 2031, "user_id": 2, "targets": {"revenue": [1] * 12}}).status_code == 403
    html = mgr.get("/crm/dashboard").data.decode("utf-8")
    assert "LWSalesDash.init" in html and "sales-dash.js" in html


def test_wo_revenue_from_contract_and_service_line(A, q, staff):
    """Doanh thu WO cùng cách với giá trị HĐ: dòng dịch vụ theo chu kỳ × thời hạn; WO không chọn dòng chia phần còn lại."""
    A.endpoints_ensure(); A.sales_kpi_ensure(); A.contract_ext_ensure()
    tag = str(int(time.time() * 1000))[-8:]
    q("INSERT INTO quotations (code, customer_id, created_by, status) VALUES (%s,%s,1,'accepted')", (f"BGR-{tag}", CID))
    qid = q("SELECT id FROM quotations WHERE code=%s", (f"BGR-{tag}",))[0]["id"]
    q("INSERT INTO quotation_items (quotation_id, service_name, unit_price, quantity, line_total, vat_rate, billing_type) VALUES (%s,'Kênh A',1000000,1,1000000,10,'monthly')", (qid,))
    item = q("SELECT MAX(id) AS id FROM quotation_items")[0]["id"]
    q("""INSERT INTO contracts (contract_no, customer_id, quotation_id, status, total_value, signed_date, start_date, end_date, created_by)
         VALUES (%s,%s,%s,'active',0,'2032-01-10','2032-01-10','2034-01-10',1)""", (f"HDR-{tag}", CID, qid))
    ct = q("SELECT id FROM contracts WHERE contract_no=%s", (f"HDR-{tag}",))[0]["id"]
    # 24 tháng: lắp đặt 6tr (1 lần) + kênh A 1tr/tháng + hosting 12tr/năm → 6 + 24 + 24 = 54tr
    q("""INSERT INTO contract_pricing_items (contract_id, section, item_name, amount, months) VALUES
         (%s,'install','Lắp đặt',6000000,NULL),(%s,'monthly','Kênh A',1000000,NULL),(%s,'prepaid','Hosting',12000000,12)""", (ct, ct, ct))
    c = A.get_db(); cur = c.cursor(dictionary=True)
    assert A.contract_recalc_value(cur, ct) == 54000000; c.commit()
    for i, (qi, st) in enumerate(((item, "approved"), (None, "completed"), (None, "in_progress"), (None, "cancelled"))):
        q("""INSERT INTO crm_work_orders (wo_code, customer_id, created_by, contract_id, quote_item_id, sales_user_id, status, approved_at, created_at)
             VALUES (%s,%s,1,%s,%s,2,%s,'2032-02-03 09:00:00','2032-02-03 09:00:00')""", (f"WOR-{tag}-{i}", CID, ct, qi, st))
    rows = A.crm_wo_revenue_rows(cur, " AND w.contract_id=%s", [ct])
    cur.close(); c.close()
    assert sorted(r["value"] for r in rows) == [15000000, 15000000, 24000000]   # dòng tháng × 24; còn 30tr chia 2 WO
    mgr = staff("sales_manager", 5)
    d = mgr.get("/crm/api/sales-kpi?year=2032").json["data"]
    assert d["series"]["revenue"]["2032"]["2"][1] == 54000000
    assert d["series"]["signed"]["2032"][str(q("SELECT sales_user_id FROM customers WHERE id=%s", (CID,))[0]["sales_user_id"] or 0)][0] >= 54000000
    html = mgr.get("/crm/revenue?year=2032").data.decode("utf-8")
    assert f"WOR-{tag}-1" in html and "54,000,000" in html
    assert mgr.get("/crm/api/analytics?year=2032").json["data"]["kpi"]["revenue"] == 54000000
