"""Giá trị hợp đồng theo chu kỳ tính cước từng dòng: thu 1 lần · cước tháng × số tháng · gói chu kỳ (năm) × số chu kỳ."""
import time

CID = 1


def _ensure(A):
    for fn in ("contract_ext_ensure", "endpoints_ensure"):   # như _startup_schema() lúc khởi động
        A.__dict__[fn]()
    c = A.get_db(); cur = c.cursor(dictionary=True)          # bảng bộ nhớ dịch tạo lần đầu dùng
    A.I18N_TRANSLATE_MANY(cur, [("item", "Phí lắp đặt")]); c.commit(); cur.close(); c.close()


def _quote(q, tag):
    q("INSERT INTO quotations (code, customer_id, created_by, status) VALUES (%s,%s,1,'approved')", (f"BGV-{tag}", CID))
    qid = q("SELECT id FROM quotations WHERE code=%s", (f"BGV-{tag}",))[0]["id"]
    for name, price, bt, pm in (("Kênh riêng 100Mbps", 5000000, "monthly", None), ("Phí lắp đặt", 2000000, "one_time", None),
                                ("Tên miền + hosting (năm)", 3000000, "prepaid", 12)):
        q("""INSERT INTO quotation_items (quotation_id, service_name, unit_price, quantity, line_total, vat_rate, billing_type, prepaid_months)
             VALUES (%s,%s,%s,1,%s,10,%s,%s)""", (qid, name, price, price, bt, pm))
    return qid


def test_unit_values():
    import contract_ext as X
    import datetime as d
    assert X.term_months(d.date(2026, 1, 1), d.date(2027, 1, 1)) == 12 and X.term_months(None, d.date(2027, 1, 1)) is None
    assert X.item_value("install", 2e6, None, 24) == 2e6                 # thu 1 lần: không lặp
    assert X.item_value("monthly", 1e6, None, 24) == 24e6                # cước tháng × số tháng
    assert X.item_value("prepaid", 12e6, 12, 24) == 24e6                 # gói năm × 2 năm
    assert X.item_value("prepaid", 12e6, 12, 18) == 24e6                 # năm thứ 2 bắt đầu trong thời hạn → thu
    assert X.item_value("prepaid", 12e6, 12, 6) == 12e6                  # HĐ ngắn hơn 1 chu kỳ: thu 1 lần


def test_contract_value_by_cycle_and_kept_on_save(A, q, staff):
    _ensure(A)
    client = staff("admin", 1)
    tag = str(int(time.time() * 1000))[-8:]
    qid = _quote(q, tag)
    r = client.post("/crm/api/contracts", json={"quotation_id": qid, "contract_no": f"HDV-{tag}", "total_value": 0}).json
    assert r["ok"], r
    cid = r["id"]
    ct = q("SELECT total_value, value_one_time, value_mrc, value_term, value_estimated, service_summary FROM contracts WHERE id=%s", (cid,))[0]
    # chưa có ngày → tạm 12 tháng: 2tr + 5tr×12 + 3tr (năm) = 65tr; quy tháng 5tr + 3tr/12
    assert float(ct["total_value"]) == 65000000 and float(ct["value_one_time"]) == 2000000
    assert float(ct["value_mrc"]) == 5250000 and ct["value_estimated"] == 1 and "Kênh riêng" in ct["service_summary"]
    # Lưu với thời hạn 24 tháng + bảng giá mới (form không gửi total_value / service_summary → không bị xóa)
    target = r.get("appendix_id") or cid
    upd = client.put(f"/crm/api/contracts/{target}", json={
        "contract_no": f"HDV-{tag}" + ("/PL01" if r.get("appendix_id") else ""), "party_a": {},
        "monthly_items": [{"item_name": "Kênh riêng 200Mbps", "qty_channel": 1, "unit_price": 8000000, "amount": 8000000}],
        "install_items": [{"item_name": "Gói triển khai trọn gói", "qty_channel": 1, "unit_price": 1000000, "amount": 1000000}],
        "prepaid_items": [{"item_name": "Hosting năm", "qty_channel": 1, "unit_price": 6000000, "amount": 6000000, "months": 12}],
    }).json
    assert upd["ok"], upd
    q("UPDATE contracts SET start_date='2027-01-01', end_date='2029-01-01' WHERE id=%s", (cid,))
    client.put(f"/crm/api/contracts/{cid}", json={"contract_no": f"HDV-{tag}", "party_a": {}, "start_date": "2027-01-01", "end_date": "2029-01-01",
        **({} if r.get("appendix_id") else {"monthly_items": [{"item_name": "Kênh riêng 200Mbps", "amount": 8000000}],
            "install_items": [{"item_name": "Gói triển khai trọn gói", "amount": 1000000}],
            "prepaid_items": [{"item_name": "Hosting năm", "amount": 6000000, "months": 12}]})})
    ct = q("SELECT total_value, value_term, value_estimated, service_summary FROM contracts WHERE id=%s", (cid,))[0]
    # 24 tháng: 1tr (1 lần) + 8tr×24 + 6tr×2 năm = 205tr
    assert float(ct["total_value"]) == 205000000 and ct["value_term"] == 24 and ct["value_estimated"] == 0, ct
    assert "Kênh riêng" in ct["service_summary"]
    html = client.get(f"/crm/contracts/{cid}").data.decode("utf-8")
    assert "Cước định kỳ quy tháng" in html and "205,000,000" in html


def test_signed_addendum_adds_to_parent_and_renewal(A, q, staff):
    _ensure(A)
    tag = str(int(time.time() * 1000))[-8:]
    client = staff("admin", 1)
    q("INSERT INTO contracts (contract_no, customer_id, status, total_value, created_by, start_date, end_date) VALUES (%s,%s,'active',0,1,'2027-01-01','2028-01-01')",
      (f"HDG-{tag}", CID))
    pid = q("SELECT id FROM contracts WHERE contract_no=%s", (f"HDG-{tag}",))[0]["id"]
    q("INSERT INTO contract_pricing_items (contract_id, section, item_name, qty_channel, unit_price, amount) VALUES (%s,'monthly','Kênh A',1,5000000,5000000)", (pid,))
    r = client.post(f"/crm/contracts/{pid}/addendum", json={"contract_no": ""}).json
    assert r["ok"], r
    pl = r["id"]
    upd = client.put(f"/crm/api/contracts/{pl}", json={"contract_no": f"HDG-{tag}/PL02", "party_a": {},
        "install_items": [{"item_name": "Thiết bị bổ sung", "qty_channel": 1, "unit_price": 3000000, "amount": 3000000}]}).json
    assert upd["ok"], upd
    val = lambda i: float(q("SELECT total_value FROM contracts WHERE id=%s", (i,))[0]["total_value"])
    assert val(pl) == 3000000 and val(pid) == 60000000          # phụ lục nháp: chưa cộng; HĐ 12 tháng × 5tr
    q("UPDATE contracts SET status='approved' WHERE id=%s", (pl,))
    assert client.put(f"/crm/api/contracts/{pl}/status", json={"status": "active", "signed_date": "2027-02-01"}).json["ok"]
    assert val(pid) == 63000000                                   # phụ lục thu 1 lần đã ký: cộng 1 lần
    html = client.get(f"/crm/contracts/{pid}").data.decode("utf-8")
    assert "Tổng giá trị hợp đồng (gồm phụ lục đã ký)" in html and "63,000,000" in html
    # Gia hạn 12 tháng: cước tháng tính thêm, phí 1 lần không lặp lại
    assert client.post(f"/crm/api/contracts/{pid}/renew", json={"months": 12}).json["ok"]
    assert val(pid) == 123000000
