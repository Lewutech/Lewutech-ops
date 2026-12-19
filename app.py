from copy import deepcopy
from flask import Flask, render_template_string, request, jsonify, session, redirect, Response, send_file
import hashlib, json, os, csv, io, datetime, re, unicodedata
import mysql.connector
from docxtpl import DocxTemplate
from werkzeug.utils import secure_filename
from docx import Document as WordDocument

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATE_DIR = os.path.join(BASE_DIR, "templates")
# Mẫu hợp đồng
CONTRACT_TEMPLATES = {
    "vi": "/opt/wms/templates/contract_template_vi.docx",
    "bilingual": os.path.join(TEMPLATE_DIR,"contract_template_bilingual.docx"),
}
# Mẫu phụ lục hợp đồng
APPENDIX_TEMPLATES = {
    "bilingual": os.path.join(
        TEMPLATE_DIR,"appendix_template_bilingual.docx"),
}
# Thu muc luu chung tu dinh kem cho phieu nhap/xuat (hotfix60, muc I.5) - moi
# phieu co 1 thu muc con rieng dat theo movement_id.
ATTACH_DIR = "/opt/wms/uploads/movements"
ALLOWED_ATTACH_EXT = {'.pdf', '.jpg', '.jpeg', '.png', '.webp'}
try:
    os.makedirs(ATTACH_DIR, exist_ok=True)
    os.chmod(ATTACH_DIR, 0o775)
except Exception:
    pass

# hotfix75: thu muc dinh kem cho WO ky thuat - dung chung cho 3 muc
# dich (cot "kind" trong wo_attachments phan biet): 'photo' (anh hien truong
# khi Nghiem thu dich vu thuong), 'handover' (Bien ban ban giao thiet bi/
# dich vu, cung bat buoc khi Nghiem thu dich vu thuong), 'survey_photo'
# (anh hien truong rieng cho WO Khao sat - xem api_submit_survey_result).
WO_ATTACH_DIR = "/opt/wms/uploads/workorders"
try:
    os.makedirs(WO_ATTACH_DIR, exist_ok=True)
    os.chmod(WO_ATTACH_DIR, 0o775)
except Exception:
    pass

app = Flask(__name__)
# Menu trai moi (ui/nav.html, nam trong repo) duoc uu tien hon templates/nav.html
# cu tren VPS; cac template khac van tim trong templates/ nhu truoc.
import jinja2 as _jinja2
app.jinja_loader = _jinja2.ChoiceLoader([
    _jinja2.FileSystemLoader(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui")),
    app.jinja_loader,
])
# Uu tien doc tu bien moi truong; gia tri cu chi con la du phong de khong
# lam mat phien dang nhap hien tai khi chua cau hinh env.
app.secret_key = os.environ.get("WMS_SECRET_KEY", "lewutech-wms-2026-xK9mN3pQ")
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'

# ── Tu dong dang xuat khi khong su dung (12/2026) ──
# Phien web het han sau WMS_IDLE_TIMEOUT giay (mac dinh 300 = 5 phut) KHONG CO THAO TAC.
# Cac request chay ngam (chuong thong bao poll 30s, file tinh) khong tinh la thao tac, nen
# de trang mo khong dung van bi dang xuat. Trang web gui /wms/api/keepalive khi nguoi dung
# dang go / bam chuot ma chua goi may chu (vd dang dien form dai).
# Khong ap dung cho app di dong (xac thuc bang token Bearer).
import time as _time
from flask import g as _g
IDLE_TIMEOUT = int(os.environ.get("WMS_IDLE_TIMEOUT", "300") or 300)


def _idle_seconds():
    """Số giây không thao tác trước khi hết phiên web — Quản trị chỉnh ở Cấu hình chung › Phiên đăng nhập
    (lwt/system/session_policy.py); chưa chỉnh thì theo WMS_IDLE_TIMEOUT."""
    f = globals().get("session_idle_web")
    try:
        return f() if f else IDLE_TIMEOUT
    except Exception:
        return IDLE_TIMEOUT
_IDLE_PASSIVE = ("/api/notifications", "/wms/assets/", "/static/", "/favicon", "/wms/api/resolve-codes")
_IDLE_API = ("/wms/api/", "/crm/api/", "/ticket/api/", "/tech/api/", "/api/")

@app.before_request
def _idle_guard():
    if request.headers.get("Authorization", "").startswith("Bearer "):
        return None
    if not session.get("logged_in"):
        return None
    now = _time.time()
    last = session.get("_la")
    idle = _idle_seconds()
    if last and now - float(last) > idle:
        session.clear()
        if request.path.startswith(_IDLE_API) or request.is_json:
            return jsonify({"ok": False, "code": "session_idle",
                            "error": "Phiên làm việc đã hết hạn do không thao tác %d phút. Vui lòng đăng nhập lại." % max(1, idle // 60)}), 401
        return redirect("/wms/login?expired=1")
    passive = (request.method == "GET" or request.path == "/wms/api/resolve-codes") and request.path.startswith(_IDLE_PASSIVE)
    if not passive or not last:
        session["_la"] = now
    return None

@app.route("/wms/api/keepalive", methods=["POST"])
def api_keepalive():
    if not session.get("logged_in"):
        return jsonify({"ok": False, "code": "session_idle"}), 401
    return jsonify({"ok": True, "timeout": _idle_seconds()})

# hotfix93: nhan tieng Viet dung chung cho cac gia tri trang thai (status)
# dang hien THO trong nhieu bang (work_orders, crm_work_orders,
# crm_customers, crm_quotations, crm_contracts, tickets, stock_items...).
# Dung 1 filter Jinja {{x.status|vnst}} thay vi sua tung noi rieng le.
# Status nao chua co trong dict se TU DONG fallback ve hien thi nguyen gia
# tri cu (khong bao gio loi, khong bao gio hien trang).
VN_STATUS = {
    'draft': 'Bản nháp',
    'pending': 'Chờ xử lý',
    'pending_approval': 'Chờ duyệt',
    'pending_allocation': 'Chờ điều chuyển',
    'in_progress': 'Đang thực hiện',
    'approved': 'Đã duyệt',
    'completed': 'Hoàn thành',
    'cancelled': 'Đã hủy',
    'rejected': 'Từ chối',
    'sent': 'Đã gửi',
    'accepted': 'Đã chấp nhận',
    'expired': 'Hết hạn',
    'suspended': 'Tạm ngừng',
    'lead': 'Khách hàng tiềm năng',
    'prospect': 'Tiềm năng',
    'active': 'Đang hoạt động',
    'inactive': 'Ngừng hoạt động',
    'lost': 'Đã mất',
    'in_stock': 'Tồn kho',
    'allocated': 'Đang giữ',
    'installed': 'Đã lắp đặt',
    'recovered': 'Đã thu hồi',
    'rma': 'Đang bảo hành',
    'disposed': 'Đã thanh lý',
    'open': 'Đang mở',
    'assigned': 'Đã phân công',
    'resolved': 'Đã khắc phục',
    'closed': 'Đã đóng',
    'planned': 'Dự kiến',
    'submitted': 'Đã nộp',
    'converted': 'Đã chuyển đổi',
    'received': 'Đã nhận',
    'sent_to_supplier': 'Đã gửi NCC',
    'repaired': 'Đã sửa xong',
    'replaced': 'Đã thay thế',
    'partial_received': 'Nhận một phần',
    'confirmed': 'Đã xác nhận',
    'counting': 'Đang kiểm kê',
    'reviewing': 'Đang soát xét',
    'verified': 'Đã xác minh',
    'partial_paid': 'Đã trả một phần',
    'paid': 'Đã thanh toán',
    'empty': 'Trống',
    'transferred': 'Đã chuyển kho',
}
app.jinja_env.filters['vnst'] = lambda s: '—' if s is None or s == '' else VN_STATUS.get(s, s)
# Nhan tieng Viet cho cac gia tri ma (uu tien, loai gia, vai tro, vai tro lien he...) - chuan hoa thuat ngu 12/2026
VN_LABEL = {
    'normal': 'Thường', 'urgent': 'Khẩn', 'critical': 'Nghiêm trọng', 'low': 'Thấp', 'high': 'Cao',
    'listed': 'Niêm yết', 'negotiated': 'Thỏa thuận',
    'decision': 'Quyết định', 'technical': 'Kỹ thuật', 'accounting': 'Kế toán', 'other': 'Khác',
    'main': 'Chính', 'backup': 'Dự phòng',
    'admin': 'Quản trị', 'director': 'Ban Giám đốc', 'sales': 'Kinh doanh', 'sales_manager': 'Quản lý KD',
    'warehouse_central': 'Thủ kho tổng', 'warehouse_branch': 'Thủ kho chi nhánh', 'coordinator': 'Điều phối',
    'technician': 'Kỹ thuật viên', 'team_leader': 'Trưởng nhóm KT', 'noc': 'NOC', 'rma': 'RMA', 'accountant': 'Kế toán',
    'viewer': 'Chỉ xem', 'remote': 'Từ xa', 'onsite': 'Tại hiện trường',
}
app.jinja_env.filters['vnl'] = lambda s: '—' if s is None or s == '' else VN_LABEL.get(s, VN_STATUS.get(s, s))
# Han (DATE hoac DATETIME) -> date de so sanh voi now (date.today()) trong template
app.jinja_env.filters['as_date'] = lambda v: v.date() if isinstance(v, datetime.datetime) else v

def _vnnum(v, decimals=3):
    """So kieu Viet Nam cho mau in: 1.234.567 / 2,5 (bo so 0 thua)."""
    try:
        f = float(v or 0)
    except (TypeError, ValueError):
        return v
    txt = f"{f:,.{decimals}f}"
    if "." in txt: txt = txt.rstrip("0").rstrip(".")
    return txt.replace(",", "\x00").replace(".", ",").replace("\x00", ".")
app.jinja_env.filters['vnnum'] = _vnnum

def _vndt(v, fmt="%d/%m/%Y %H:%M"):
    if v is None or v == "": return ""
    if hasattr(v, "strftime"): return v.strftime(fmt if hasattr(v, "hour") else "%d/%m/%Y")
    try: return datetime.datetime.fromisoformat(str(v)).strftime(fmt)
    except Exception: return str(v)
app.jinja_env.filters['vndt'] = _vndt

# ── Mui gio: toan he thong dung gio Viet Nam ─────────────────────────────
# Truoc day may chu chay gio UTC -> phieu luu 01:47 trong khi thuc te 08:47.
# Dat mui gio cho Python (datetime.now, so phieu) va cho moi phien MySQL
# (NOW(), CURRENT_TIMESTAMP). Du lieu cu chuyen bang tools/fix_timezone.py.
APP_TZ = os.environ.get("WMS_TZ", "Asia/Ho_Chi_Minh")
DB_TZ_OFFSET = os.environ.get("WMS_DB_TZ", "+07:00")
os.environ["TZ"] = APP_TZ
try:
    import time as _time
    _time.tzset()
except Exception:
    pass

DB = dict(host=os.environ.get("WMS_DB_HOST", "localhost"),
          user=os.environ.get("WMS_DB_USER", "wms"),
          password=os.environ.get("WMS_DB_PASSWORD", "WMS@LewuTech2026"),
          database=os.environ.get("WMS_DB_NAME", "wms"))

def get_db():
    conn = mysql.connector.connect(**DB)
    try:
        _tzc = conn.cursor(); _tzc.execute("SET time_zone=%s", (DB_TZ_OFFSET,)); _tzc.close()
    except Exception:
        pass
    # Ghi nho moi ket noi mo trong request de dong tu dong o teardown - tranh
    # ro ri ket noi khi route return som (vd "Khong tim thay") ma quen
    # cur.close()/c.close(). Ket noi chua commit se tu rollback khi dong.
    try:
        from flask import g, has_app_context
        if has_app_context():
            g.setdefault('_db_conns', []).append(conn)
    except Exception:
        pass
    return conn

@app.teardown_appcontext
def _close_leaked_db(exc):
    from flask import g
    for conn in g.pop('_db_conns', []):
        try:
            if conn.is_connected():
                conn.close()
        except Exception:
            pass

def hash_pass(p):
    return hashlib.sha256(p.encode()).hexdigest()

def logged_in():
    return session.get("logged_in")

def get_role():
    return session.get("role", "viewer")

def is_admin():
    return get_role() == "admin"

def is_super():
    """Admin HOAC Ban Giam Doc - toan quyen thao tac (them/sua/xoa) tren
    TAT CA cac module nghiep vu (Kho vat tu/CRM/Ticket). Rieng khu vuc
    He thong (Nguoi dung, Activity Log, Thue VAT, Import nguoi dung) van
    CHI danh cho admin - nhung route do tiep tuc dung is_admin() nguyen ban,
    KHONG dung is_super()."""
    return get_role() in ("admin", "director")

def get_scoped_warehouse():
    """Tra ve warehouse_id ma user HIEN TAI chi duoc phep thao tac (nhap/
    xuat kho nguon), hoac None neu KHONG bi gioi han theo 1 kho cu the.
    Admin/Ban Giam Doc/Thu kho tong duoc toan quyen tren MOI kho; rieng
    'warehouse_branch' (Thu kho chi nhanh) va 'team_leader' (Truong nhom
    Ky thuat - phu trach kho cua phong/doi ky thuat minh quan ly) chi duoc
    thao tac dung kho da duoc gan cho tai khoan cua ho (users.warehouse_id),
    KHONG con thay/chon duoc Kho tong hay kho cua phong/doi khac."""
    if is_super() or get_role() == 'warehouse_central':
        return None
    if get_role() in ('warehouse_branch', 'team_leader'):
        return session.get('warehouse_id')
    return None

def get_team_leader_warehouse_ids():
    """Danh sach warehouse_id ma Truong nhom Ky thuat (team_leader) duoc xem
    du lieu tren Dashboard/Ton kho/Thiet bi Serial: gom CA kho duoc gan cho
    tai khoan cua ho (kho chung cua phong/doi) VA tat ca kho con cua kho do
    (kho ca nhan cua tung KTV thuoc doi, xac dinh qua warehouses.parent_id) -
    de Truong nhom theo doi duoc TONG ton kho ca doi minh quan ly, khong chi
    rieng kho chung. Tra ve [] neu chua duoc gan kho nao."""
    wh = session.get('warehouse_id')
    if not wh:
        return []
    c = get_db(); cur = c.cursor(dictionary=True)
    cur.execute("SELECT id FROM warehouses WHERE id=%s OR parent_id=%s", (wh, wh))
    ids = [r["id"] for r in cur.fetchall()]
    cur.close(); c.close()
    return ids

def _tech_for_mobile_warehouse(cur, wh_id):
    """Tra ve user_id cua KTV/NOC/RMA dang duoc gan lam chu cua 1 kho di dong
    (warehouses.type='mobile') cu the, de gan dung serial_items.technician_user_id
    = nguoi THUC SU dang giu thiet bi - truoc day truong nay khong bao gio
    duoc ghi nhan trong luong xuat kho/nhan hang thuc te (ca luong xuat thang
    VA luong qua in_transit roi Chap nhan), khien bao cao "Theo doi KTV" va
    muc III.2 (phan quyen thiet bi theo KTV) khong co du lieu dung de dua
    vao (xem hotfix60). Tra ve None neu khong phai kho di dong hoac khong
    tim thay dung 1 KTV duoc gan kho do. Chap nhan ca 2 loai cursor (dict/
    thuong) vi ham nay duoc goi tu nhieu noi khac nhau."""
    if not wh_id:
        return None
    cur.execute("SELECT type FROM warehouses WHERE id=%s", (wh_id,))
    wh = cur.fetchone()
    if not wh:
        return None
    wh_type = wh["type"] if isinstance(wh, dict) else wh[0]
    if wh_type != "mobile":
        return None
    cur.execute("""SELECT id FROM users WHERE warehouse_id=%s
        AND role IN ('technician','noc','rma') AND active=1 LIMIT 1""", (wh_id,))
    row = cur.fetchone()
    if not row:
        return None
    return row["id"] if isinstance(row, dict) else row[0]

def log_action(action, table=None, record_id=None, old=None, new=None):
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("""INSERT INTO audit_log (user_id, action, table_name, record_id, old_value, new_value, ip_address)
            VALUES (%s,%s,%s,%s,%s,%s,%s)""",
            (session.get("user_id",1), action, table, record_id,
             json.dumps(old) if old else None,
             json.dumps(new) if new else None,
             request.remote_addr))
        c.commit(); cur.close(); c.close()
    except: pass

ROLE_MODULES = {
    # hotfix87: them 'procurement' vao danh sach mac dinh cua admin/director/
    # accountant - dung chinh xac danh sach Role ma procurement_role_ok() da
    # hard-code tu truoc (xem dinh nghia procurement_role_ok() o duoi), de
    # giu nguyen hanh vi mac dinh khi chuyen qua dung has_module().
    'admin':             ['wms','crm','ticket','procurement'],
    'director':          ['wms','crm','ticket','procurement'],
    'sales':             ['wms','crm'],
    'sales_manager':     ['wms','crm'],
    'warehouse_central': ['wms','procurement'],   # Thu kho tong: them phan he Mua hang
    'warehouse_branch':  ['wms'],
    'coordinator':       ['wms','ticket'],
    'technician':        ['wms','ticket'],
    'team_leader':       ['wms','ticket'],
    'noc':               ['wms','ticket'],
    'rma':               ['wms','ticket'],
    'accountant':        ['wms','crm','procurement'],
    'viewer':            ['wms','crm','ticket'],
}

# Roles chỉ được xem, không được sửa/xóa
READONLY_ROLES = ['viewer']

# hotfix86: Phan quyen Module theo TUNG USER (override tren mac dinh theo
# Role). ALL_MODULES = danh sach module hop le duy nhat dung o moi noi
# (checkbox UI, validate input, export...) de tranh viet lap/lech nhau.
ALL_MODULES = ['wms', 'crm', 'ticket', 'procurement']  # hotfix87: them Mua hang

def has_module(module):
    # session["module_override"] duoc nap tu users.module_access luc dang
    # nhap (xem login()). None = user nay KHONG tuy chinh gi - dung dung
    # mac dinh theo Role nhu truoc gio het hotfix85. Chuoi (ke ca chuoi
    # rong "") = co tuy chinh rieng - CHI dung dung danh sach da luu, du
    # la rong (nghia la bi khoa het module, khong fallback ve Role).
    override = session.get("module_override")
    if override is not None:
        return module in [m for m in override.split(",") if m]
    role = get_role()
    # 12/2026: module theo vai tro cau hinh duoc (Cau hinh chung › Phan quyen, lwt/system/permissions.py)
    _rm = globals().get("perm_role_modules")
    return module in (_rm() if _rm else ROLE_MODULES).get(role, ['wms'])

def is_readonly():
    return get_role() in READONLY_ROLES

def require_module(module):
    """Trả về redirect nếu không có quyền"""
    if not logged_in(): return redirect("/wms/login")
    if not has_module(module):
        return redirect("/wms/dashboard?error=no_permission")
    return None

# ── Kiem tra so luong theo don vi tinh ───────────────────────────────────
# Hang dem duoc (cai, bo, chiec, hop...) bat buoc so NGUYEN: truoc day nhap
# nham 0.09 "Cai" van luu duoc, lam sai so ton va phieu xuat. Chi cho phep so
# le voi don vi do luong (m, kg, lit...) va hang theo doi kieu cap (theo met).
DECIMAL_UOMS = {"m", "mét", "met", "km", "cm", "mm", "kg", "g", "gam", "gram", "tấn", "tan", "lít", "lit", "l", "ml",
                "m2", "m²", "m3", "m³", "md", "giờ", "gio", "h", "tháng", "thang"}

def qty_unit_error(cur, product_id, qty):
    try:
        qty = float(qty)
    except (TypeError, ValueError):
        return "Số lượng không hợp lệ"
    if qty <= 0:
        return None
    cur.execute("""SELECT p.code, p.name, p.uom,
            COALESCE(pg.stock_mode, CASE p.group_type WHEN 'C' THEN 'cable' ELSE 'qty' END)
        FROM products p LEFT JOIN product_groups pg ON p.group_type=pg.code WHERE p.id=%s""", (product_id,))
    r = cur.fetchone()
    if not r:
        return None
    if isinstance(r, dict):
        r = list(r.values())
    code, name, uom, mode = r
    if mode == "cable" or (uom or "").strip().lower() in DECIMAL_UOMS:
        return None
    if abs(qty - round(qty)) > 1e-9:
        return f"{code} — {name}: đơn vị \"{uom}\" phải nhập số nguyên (đang nhập {qty:g})"
    return None

def base_ctx():
    return dict(
        username=session.get("username",""),
        user_id=session.get("user_id"),
        my_warehouse_id=session.get("warehouse_id"),
        role=get_role(),
        is_admin=is_admin(),
        is_super=is_super(),
        is_readonly=is_readonly(),
        theme=session.get("theme","light"),
        # Màu riêng người dùng chọn; chưa chọn → màu chủ đạo công ty (Cấu hình chung › Giao diện)
        accent=session.get("accent", "") or (_brand_safe().get("color_custom") or ""),
        has_wms=has_module('wms'),
        has_crm=has_module('crm'),
        has_ticket=has_module('ticket'),
        has_procurement=has_module('procurement'),
        cskh=cskh_perms() if "cskh_perms" in globals() and has_module('ticket') else {},
        full_name=session.get("full_name") or session.get("username",""),
        now=datetime.date.today(),
        idle_timeout=_idle_seconds(),
        brand=_brand_safe(),
    )

def _brand_safe():
    try:
        return site_brand() if "site_brand" in globals() else {"initials": "LW", "company_short": "LEWUTECH", "company_tagline": "Ops Platform"}
    except Exception:
        return {"initials": "LW", "company_short": "LEWUTECH", "company_tagline": "Ops Platform"}

# hotfix80: he thong Thong bao (chuong o goc man hinh, dung chung WMS+CRM).
# notify()/notify_roles() la 2 ham dung chung de tao thong bao - goi o bat
# ky route nao can bao cho 1 nguoi/1 nhom role cu the. Luon boc trong
# try/except va KHONG BAO GIO raise loi ra ngoai - tao thong bao that bai
# (vi du mat ket noi DB tam thoi) khong duoc phep lam hong hanh dong chinh
# dang thuc hien (gan KTV, duyet PR, ...).
def notify(user_id, ntype, title, message="", link_url=None):
    if not user_id:
        return
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("""INSERT INTO notifications (user_id,type,title,message,link_url)
            VALUES (%s,%s,%s,%s,%s)""", (user_id, ntype, title, message, link_url))
        c.commit(); cur.close(); c.close()
    except Exception:
        return
    # Day thong bao xuong dien thoai (Firebase) - mobile_api dang ky PUSH_HOOK;
    # chay nen, loi gi cung khong anh huong hanh dong chinh.
    hook = globals().get("PUSH_HOOK")
    if hook:
        try:
            hook(user_id, ntype, title, message, link_url)
        except Exception:
            pass

def notify_roles(roles, ntype, title, message="", link_url=None, exclude_user_id=None):
    if not roles:
        return
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        ph = ",".join(["%s"] * len(roles))
        cur.execute(f"SELECT id FROM users WHERE active=1 AND role IN ({ph})", tuple(roles))
        ids = [r["id"] for r in cur.fetchall() if not exclude_user_id or r["id"] != exclude_user_id]
        cur.close(); c.close()
    except Exception:
        return
    for uid in ids:
        notify(uid, ntype, title, message, link_url)

@app.route("/api/notifications")
def api_list_notifications():
    if not logged_in(): return jsonify({"ok":False}), 401
    uid = session["user_id"]
    role = get_role()
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("""SELECT id,type,title,message,link_url,is_read,created_at
            FROM notifications WHERE user_id=%s ORDER BY created_at DESC LIMIT 30""", (uid,))
        rows = cur.fetchall()
        for r in rows:
            r["created_at"] = r["created_at"].strftime("%Y-%m-%d %H:%M:%S") if r["created_at"] else None
            r["live"] = False
        cur.execute("SELECT COUNT(*) as n FROM notifications WHERE user_id=%s AND is_read=0", (uid,))
        unread = cur.fetchone()["n"]

        # Canh bao "song" (khong luu bang notifications, tinh lai moi lan goi,
        # dung chung logic voi canh bao Ton kho thap da co san o trang
        # Dashboard va o trang Hop dong sap het han cua CRM).
        live = []
        if role not in ('technician','noc','rma'):
            cur.execute("""SELECT p.id, p.code, p.name, sb.warehouse_id, w.name as wh_name, sb.quantity, p.min_stock
                FROM stock_balance sb JOIN products p ON sb.product_id=p.id
                JOIN warehouses w ON sb.warehouse_id=w.id
                WHERE sb.quantity <= p.min_stock AND p.min_stock > 0
                ORDER BY sb.quantity LIMIT 10""")
            for r in cur.fetchall():
                live.append({"id": f"lowstock-{r['id']}-{r['warehouse_id']}", "type": "low_stock",
                    "title": f"Tồn kho thấp: {r['code']} — {r['name']}",
                    "message": f"Kho {r['wh_name']}: còn {r['quantity']} (tối thiểu {r['min_stock']})",
                    "link_url": "/wms/stock", "is_read": 0, "created_at": None, "live": True})
        if role in ('admin','director','sales_manager'):
            cur.execute("""SELECT id, contract_no, end_date FROM contracts
                WHERE status='active' AND end_date IS NOT NULL
                AND end_date <= DATE_ADD(CURDATE(), INTERVAL 60 DAY) AND end_date >= CURDATE()
                ORDER BY end_date LIMIT 10""")
            for r in cur.fetchall():
                live.append({"id": f"contractexp-{r['id']}", "type": "contract_expiring",
                    "title": f"Hợp đồng sắp hết hạn: {r['contract_no']}",
                    "message": f"Hết hạn {r['end_date']}",
                    "link_url": f"/crm/contracts/{r['id']}", "is_read": 0, "created_at": None, "live": True})
        cur.close(); c.close()
        return jsonify({"ok":True, "unread_count": unread + len(live), "items": live + rows})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})

@app.route("/api/notifications/<path:nid>/read", methods=["POST"])
def api_mark_notification_read(nid):
    if not logged_in(): return jsonify({"ok":False}), 401
    if not str(nid).isdigit():
        return jsonify({"ok":True})  # thong bao "song" (vd lowstock-12-3) khong luu DB, khong co gi de danh dau
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("UPDATE notifications SET is_read=1 WHERE id=%s AND user_id=%s", (int(nid), session["user_id"]))
        c.commit(); cur.close(); c.close()
        return jsonify({"ok":True})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})

@app.route("/api/notifications/read-all", methods=["POST"])
def api_mark_all_notifications_read():
    if not logged_in(): return jsonify({"ok":False}), 401
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("UPDATE notifications SET is_read=1 WHERE user_id=%s AND is_read=0", (session["user_id"],))
        c.commit(); cur.close(); c.close()
        return jsonify({"ok":True})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})

_DOC_NO_LOCK = __import__('threading').Lock()
_DOC_NO_LAST = {}
# Chay nhieu tien trinh (Gunicorn) -> bo dem trong bo nho khong du: dung file khoa dung chung
# giua cac tien trinh tren cung may (fcntl). Khong co fcntl (Windows) thi quay ve khoa luong.
_DOC_NO_FILE = os.environ.get("WMS_DOCNO_LOCK", "/tmp/lewutech-docno.json")

def gen_doc_no(prefix):
    # Truoc day sinh ma theo giay -> 2 phieu tao cung 1 giay bi trung so.
    # Gio them hau to -2, -3... khi trung giay (giu nguyen dinh dang cu cho truong hop binh thuong).
    now = datetime.datetime.now()
    base = f"{prefix}-{now.strftime('%Y%m%d-%H%M%S')}"
    with _DOC_NO_LOCK:
        try:
            import fcntl, json as _json
            fd = os.open(_DOC_NO_FILE, os.O_RDWR | os.O_CREAT, 0o600)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX)
                raw = b""
                while True:
                    chunk = os.read(fd, 65536)
                    if not chunk: break
                    raw += chunk
                try:
                    state = _json.loads(raw.decode() or "{}")
                except Exception:
                    state = {}
                last_base, n = (state.get(prefix) or [None, 0])
                n = n + 1 if last_base == base else 1
                # chi giu muc cua giay hien tai -> file luon nho
                state = {k: v for k, v in state.items() if v and v[0][-15:] == base[-15:]}
                state[prefix] = [base, n]
                os.lseek(fd, 0, 0); os.ftruncate(fd, 0)
                os.write(fd, _json.dumps(state).encode())
            finally:
                os.close(fd)   # dong file -> nha khoa
        except Exception:
            last_base, n = _DOC_NO_LAST.get(prefix, (None, 0))
            n = n + 1 if last_base == base else 1
        _DOC_NO_LAST[prefix] = (base, n)
    return base if n == 1 else f"{base}-{n}"

# Serial thiet bi: chi cho phep chu cai (A-Z, tu dong chuan hoa in hoa), chu
# so va dau "-", va PHAI bat dau bang chu cai hoac chu so (khong duoc bat
# dau bang "-"). Ap dung o backend lam lop bao ve thu 2, phong khi front-end
# (JS) bi bo qua (goi API truc tiep, du lieu import...).
SERIAL_FORMAT_RE = re.compile(r'^[A-Z0-9][A-Z0-9-]*$')

def serial_from_code(s):
    """Noi dung quet duoc -> serial. Tem QR thiet bi (lwt/wms/labels.py) chua lien ket
    https://<web noi bo>/wms/s/<SERIAL>; may quet / app gui nguyen chuoi -> lay phan serial."""
    s = (s or "").strip()
    m = re.search(r"/wms/s/([^/?#\s]+)", s)
    if m:
        from urllib.parse import unquote
        return unquote(m.group(1))
    return s

def normalize_serial(s):
    """Chuan hoa 1 serial ve dang in hoa, tra ve None neu sai dinh dang
    (co ky tu dac biet ngoai dau '-', hoac bat dau bang '-'). Nhan ca noi dung tem QR."""
    s = serial_from_code(s).upper()
    if not s or not SERIAL_FORMAT_RE.match(s):
        return None
    return s

# Script dung chung cho WMS/CRM/Ticket (nam canh app.py, nap qua route rieng
# vi thu muc static/ khong nam trong repo):
#   searchable-select.js : bien o <select> nhieu lua chon thanh o go-de-tim
#   dashboard-charts.js  : bieu do Dashboard Kinh doanh / Ky thuat
_ASSET_FILES = {
    "searchable-select.js": "searchable_select.js",
    "dashboard-charts.js": "dashboard_charts.js",
    "sales-dash.js": "ui/sales_dash.js",   # Dashboard Kinh doanh: thang / quy / nam, KPI nhan vien (12/2026)
    "ui-shell.js": "ui_shell.js",
    "icons.js": "ui_icons.js",          # bo icon net manh (Lucide) + thanh tieu de
    "theme.css": "ui/theme.css",         # he thong giao dien dung chung (12/2026)
    "ux.js": "ui/ux.js",
    "chat-widget.js": "ui/chat_widget.js",   # cua so chat noi o moi trang + tag @ (12/2026)                 # thanh thao tac gon: 1 nut chinh + menu Tao moi / ... (12/2026)
    "qrcode.js": "vendor/qrcode.js",     # ve ma QR tren tem thiet bi (MIT, xem vendor/README.md)
}

@app.route("/wms/assets/<name>")
def asset_js(name):
    fn = _ASSET_FILES.get(name)
    if not fn:
        return "Not found", 404
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), fn), encoding="utf-8") as f:
            js = f.read()
    except Exception:
        js = f"/* {fn} not found */"
    resp = Response(js, mimetype="text/css" if fn.endswith(".css") else "application/javascript")
    resp.headers["Cache-Control"] = "public, max-age=300"
    return resp

def _recovery_warehouses():
    # Dropdown "Kho thu hoi thiet bi cu" cua modal Thay the thiet bi (truoc
    # day khong route nao truyen bien nay -> dropdown luon rong).
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("SELECT id,code,name FROM warehouses WHERE active=1 AND type='recovery' ORDER BY name")
        rows = cur.fetchall()
        if not rows:
            cur.execute("SELECT id,code,name FROM warehouses WHERE active=1 ORDER BY name")
            rows = cur.fetchall()
        cur.close(); c.close()
        return rows
    except Exception:
        return []

# Cache template da bien dich (12/2026): main.html ~400KB, bien dich Jinja moi request mat
# 200-400ms CPU -> nguyen nhan chinh khien trang cham. Giu ban da bien dich theo
# (duong dan, mtime): `git pull` doi file thi lan render ke tiep tu bien dich lai, khong can restart.
_TPL_CACHE = {}
_TPL_LOCK = __import__('threading').Lock()

def _compiled_template(path):
    mt = os.path.getmtime(path)
    ent = _TPL_CACHE.get(path)
    if ent and ent[0] == mt:
        return ent[1]
    with _TPL_LOCK:
        ent = _TPL_CACHE.get(path)
        if ent and ent[0] == mt:
            return ent[1]
        with open(path, encoding="utf-8") as f:
            tmpl = app.jinja_env.from_string(f.read())
        _TPL_CACHE[path] = (mt, tmpl)
        return tmpl

def render(tpl, **kw):
    if tpl == "main.html" and "recovery_warehouses" not in kw and kw.get("page") in ("stock", "serials"):
        kw["recovery_warehouses"] = _recovery_warehouses()
    try:
        tmpl = _compiled_template(f"/opt/wms/{tpl}")
    except OSError:
        return render_template_string(open(f"/opt/wms/{tpl}").read(), **kw)
    app.update_template_context(kw)
    return tmpl.render(kw)

# Chuan hoa phan "ten account" Sales tu go khi tao WO Kinh doanh
# (hotfix69, muc "giao dien chua lien ket day du / account"): quy uoc
# account = <ma_tinh>_<ma_dich_vu>_<ten_account>, vd hcm_ll_congty. Ham nay
# chi chuan hoa PHAN CUOI (ten_account) ma Sales tu nhap - bo dau tieng Viet,
# chu thuong, chi giu a-z0-9, khoang trang/ky tu khac doi thanh dau "_", gop
# nhieu dau "_" lien tiep va cat dau "_" o dau/cuoi.
ACCOUNT_PART_INVALID_RE = re.compile(r'[^a-z0-9]+')

def normalize_account_part(s):
    """Tra ve chuoi da chuan hoa (co the rong neu sau khi loc khong con ky tu
    hop le nao)."""
    s = (s or "").strip()
    s = s.replace("đ", "d").replace("Đ", "D")
    s = unicodedata.normalize("NFD", s)
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    s = s.lower()
    s = ACCOUNT_PART_INVALID_RE.sub("_", s).strip("_")
    s = re.sub(r"_+", "_", s)
    return s

# ── AUTH ─────────────────────────────────────────────

@app.route("/")
def root(): return redirect("/wms")

@app.route("/wms")
def index():
    if not logged_in(): return redirect("/wms/login")
    return redirect("/home")

@app.route("/home")
def home_page():
    """Trang chu: loi chao, viec can lam (so lieu nhanh) va luoi icon cac module theo quyen (12/2026)."""
    if not logged_in(): return redirect("/wms/login")
    role = get_role(); uid = session.get("user_id")
    kpis = []
    c = get_db(); cur = c.cursor()
    def one(sql, params=()):
        try:
            cur.execute(sql, params); r = cur.fetchone()
            return int((r[0] if r else 0) or 0)
        except Exception:
            return None
    try:
        if has_module('wms') and role not in ('sales', 'sales_manager'):
            if role in TECH_ROLES:
                kpis.append(dict(label="WO của tôi đang mở", icon="wrench", href="/wms/workorders?mine=1",
                    value=one("SELECT COUNT(*) FROM work_orders WHERE technician_user_id=%s AND status IN ('pending','in_progress')", (uid,))))
            else:
                kpis.append(dict(label="WO kỹ thuật đang mở", icon="wrench", href="/wms/workorders",
                    value=one("SELECT COUNT(*) FROM work_orders WHERE status IN ('pending','in_progress')")))
            kpis.append(dict(label="Phiếu đang chuyển kho", icon="truck", href="/wms/movements?status=in_transit",
                value=one("SELECT COUNT(*) FROM stock_movements WHERE status='in_transit'")))
        if has_module('crm'):
            if role == 'sales':
                kpis.append(dict(label="Báo giá đang xử lý", icon="file-text", href="/crm/quotations",
                    value=one("""SELECT COUNT(*) FROM quotations q JOIN customers cu ON q.customer_id=cu.id
                        WHERE q.status IN ('draft','pending_approval','approved','sent') AND cu.sales_user_id=%s""", (uid,))))
            else:
                kpis.append(dict(label="Báo giá chờ duyệt", icon="file-text", href="/crm/quotations?status=pending_approval",
                    value=one("SELECT COUNT(*) FROM quotations WHERE status='pending_approval'")))
        if has_module('ticket'):
            kpis.append(dict(label="Ticket đang mở", icon="ticket", href="/ticket/list",
                value=one("SELECT COUNT(*) FROM tickets WHERE status NOT IN ('closed','resolved')")))
        unread = one("SELECT COUNT(*) FROM notifications WHERE user_id=%s AND is_read=0", (uid,))
    finally:
        cur.close(); c.close()
    kpis = [k for k in kpis if k["value"] is not None]
    try:
        worklist = worklist_items(force=True)   # lwt/system/worklist.py — khoi "Viec cua toi"
        _tr = {"red": 0, "amber": 1, "purple": 2, "teal": 3, "blue": 4, "gray": 5}
        worklist = sorted(worklist, key=lambda it: (not it["count"], _tr.get(it["tone"], 9)))
    except Exception:
        worklist = []
    return render("main.html", page="home", kpis=kpis, worklist=worklist, unread=unread or 0, **base_ctx(), error=None)

@app.route("/wms/login", methods=["GET","POST"])
def login():
    error = ""
    if request.method == "GET" and logged_in() and not request.args.get("expired") and not request.args.get("preview"):
        return redirect("/home")   # ?preview=1: Quản trị xem trang đăng nhập (Cấu hình chung › Giao diện)
    if request.method == "POST":
        u = request.form.get("username","").strip()
        p = request.form.get("password","")
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("SELECT * FROM users WHERE username=%s AND active=1", (u,))
        user = cur.fetchone(); cur.close(); c.close()
        if user and user["password_hash"] == hash_pass(p):
            session["logged_in"] = True
            session["username"] = u
            session["user_id"] = user["id"]
            session["role"] = user["role"]
            session["warehouse_id"] = user["warehouse_id"]
            session["full_name"] = user.get("full_name") or u
            # hotfix86: nap override module (None = dung mac dinh theo Role)
            session["module_override"] = user.get("module_access")
            session["_la"] = _time.time()
            log_action("Login")
            nxt = session.pop("login_next", None)   # quet tem QR thiet bi khi chua dang nhap (lwt/wms/labels.py)
            return redirect(nxt if nxt and nxt.startswith("/wms/s/") else "/home")
        error = "Sai tên đăng nhập hoặc mật khẩu"
    elif request.args.get("expired"):
        error = "Phiên làm việc đã hết hạn do không thao tác %d phút. Vui lòng đăng nhập lại." % max(1, _idle_seconds() // 60)
    return render_login(error)   # lwt/system/branding.py — nội dung / màu / logo cấu hình ở Cấu hình chung › Giao diện

@app.route("/wms/logout")
def logout():
    if session.get("logged_in"):
        log_action("Logout (idle)" if request.args.get("idle") else "Logout")
    session.clear()
    return redirect("/wms/login?expired=1" if request.args.get("idle") else "/wms/login")

# ── DASHBOARD ─────────────────────────────────────────

# hotfix88: cac role Ky thuat thuan (khong quan ly kho) co Dashboard rieng
# tai /wms/tech-dashboard (xem ham tech_dashboard() o duoi) - Dashboard
# chung o day (/wms/dashboard) voi cac role nay se CHI con hien phan "Tong
# quan kho vat tu", khong hien lai phan "Dashboard WO" (tranh trung
# lap voi trang Dashboard Ky thuat moi).
TECH_ROLES = ['technician', 'noc', 'rma', 'team_leader', 'coordinator']

@app.route("/wms/dashboard")
def dashboard():
    if not logged_in(): return redirect("/wms/login")
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        role = get_role()
        # hotfix88: xem comment TECH_ROLES o tren.
        show_wo_summary = role not in TECH_ROLES
        user_wh = session.get('warehouse_id')
        # Truong nhom Ky thuat (team_leader): gom kho duoc gan + kho con (kho
        # ca nhan cua tung KTV trong doi) de xem TONG ton kho ca doi, khong
        # chi rieng kho chung cua doi (truoc day team_leader bi lo xem duoc
        # SO LIEU TOAN CONG TY tren Dashboard, giong het Admin - sai).
        tl_wh_ids = get_team_leader_warehouse_ids() if role == 'team_leader' else []
        # Phieu dang cho KTV/kho cua minh xac nhan da nhan hang (trang thai
        # 'in_transit' - hang da xuat khoi kho nguon nhung CHUA duoc ghi nhan
        # vao ton kho dich cho den khi ben nhan bam Chap nhan). Cac vai tro
        # quan ly kho (admin/warehouse_central/...) xac nhan tai trang
        # "Phieu nhap/xuat" rieng, nen o day chi hien cho KTV/noc/rma.
        pending_receipts = []
        if role in ['technician','noc','rma'] and user_wh:
            cur.execute("""SELECT sm.id, sm.doc_no, sm.created_at, u.full_name as creator,
                fw.name as from_wh
                FROM stock_movements sm
                JOIN users u ON sm.created_by=u.id
                LEFT JOIN warehouses fw ON sm.from_warehouse_id=fw.id
                WHERE sm.to_warehouse_id=%s AND sm.status='in_transit'
                ORDER BY sm.created_at DESC""", [user_wh])
            pending_receipts = cur.fetchall()
        if role in ['technician','noc','rma'] and user_wh:
            wh_filter = " AND warehouse_id=%s"; wh_params = [user_wh]
        elif role == 'team_leader':
            # team_leader chua duoc gan kho nao (tl_wh_ids rong) -> KHONG
            # duoc roi xuong nhanh khong-loc (se lo du lieu toan cong ty),
            # phai loc "1=0" de hien 0 giong nhu chua co kho.
            if tl_wh_ids:
                wh_filter = " AND warehouse_id IN (%s)" % ",".join(["%s"]*len(tl_wh_ids))
                wh_params = list(tl_wh_ids)
            else:
                wh_filter = " AND 1=0"; wh_params = []
        else:
            wh_filter = ""; wh_params = []
        # KTV: đếm allocated (thiết bị đang giữ); Trưởng nhóm: đếm CẢ in_stock
        # (kho chung) VÀ allocated (đang ở kho cá nhân của KTV trong đội);
        # admin/khác: đếm in_stock toàn công ty.
        if role in ['technician','noc','rma']:
            ktv_status = "'allocated'"
        elif role == 'team_leader':
            ktv_status = "'in_stock','allocated'"
        else:
            ktv_status = "'in_stock'"
        cur.execute(f"SELECT COUNT(*) as v FROM serial_items WHERE status IN ({ktv_status})" + wh_filter, wh_params)
        stock_serial = cur.fetchone()["v"]
        cur.execute("SELECT COUNT(*) as v FROM serial_items WHERE status='installed'" + wh_filter, wh_params)
        installed = cur.fetchone()["v"]
        cur.execute("SELECT COUNT(*) as v FROM serial_items WHERE status='rma'" + wh_filter, wh_params)
        rma_count = cur.fetchone()["v"]
        # WO ky thuat theo trang thai - KTV chi xem WO cua chinh minh (technician_user_id),
        # cac vai tro quan ly (admin/team_leader/coordinator...) xem toan bo cong ty.
        wo_scope_mine = (role == 'technician')
        wo_mine_filter = " AND technician_user_id=%s" if wo_scope_mine else ""
        wo_mine_params = [session["user_id"]] if wo_scope_mine else []
        # Truoc day danh sach nay THIEU trang thai 'pending_allocation' (WO da
        # nghiem thu, dang cho dieu chuyen tung dong vat tu - xem
        # api_complete_wo) - nen 1 WO vua duoc KTV bam "Nghiem thu" xong se
        # BIEN MAT hoan toan khoi 4 o so lieu Dashboard (khong roi vao o nao
        # ca, kho tinh la 'completed' vi day la buoc chua xong, cung khong
        # con la 'in_progress'), khien Dashboard WO hien sai tong so va KTV
        # tuong nhu viec nghiem thu "khong duoc ghi nhan". Nay them
        # 'pending_allocation' thanh 1 o rieng.
        wo_counts = {}
        for st in ['pending', 'in_progress', 'pending_allocation', 'completed', 'cancelled']:
            cur.execute(f"SELECT COUNT(*) as v FROM work_orders WHERE status=%s{wo_mine_filter}", [st] + wo_mine_params)
            wo_counts[st] = cur.fetchone()["v"]
        pending_wo = wo_counts['pending']
        cur.execute("SELECT COUNT(*) as v FROM serial_items WHERE status='recovered'")
        recovered = cur.fetchone()["v"]
        # Top stock — KTV chỉ xem kho của mình; Trưởng nhóm xem kho của mình + kho con
        if role in ['technician','noc','rma'] and user_wh:
            # p.id duoc lay kem de Dashboard co the bam vao tung dong, mo
            # sang /wms/serials?product_id=... xem chi tiet tung serial
            # (ten, SN, MAC, trang thai...) dung nhu KTV yeu cau.
            cur.execute("""SELECT p.id as product_id, p.name, w.name as warehouse, COUNT(*) as qty
                FROM serial_items si JOIN products p ON si.product_id=p.id
                JOIN warehouses w ON si.warehouse_id=w.id
                WHERE si.status IN ('in_stock','allocated') AND si.warehouse_id=%s
                GROUP BY p.id, w.id ORDER BY qty DESC LIMIT 8""", [user_wh])
            top_stock = cur.fetchall()
            # Truoc day KTV KHONG BAO GIO thay "Thue bao input" (goi thue
            # bao) da duoc Truong nhom dieu chuyen ve dung kho cua minh, vi
            # top_stock chi truy van serial_items (nhom A) - nay them nhom D
            # (input_subscriptions dang 'active') vao cung danh sach. p.id
            # duoc lay kem (product_id) de dong nay CUNG bam vao xem chi tiet
            # duoc nhu Nhom A - truoc day thieu cot nay nen dong "Thue bao
            # input" tren Dashboard KHONG BAM VAO DUOC (mat "cursor:pointer"
            # va onclick vi template chi kich hoat khi co r.product_id).
            cur.execute("""SELECT p.id as product_id, p.name, w.name as warehouse, COUNT(s.id) as qty
                FROM input_subscriptions s JOIN products p ON s.product_id=p.id
                JOIN warehouses w ON s.warehouse_id=w.id
                WHERE s.status='active' AND s.warehouse_id=%s
                GROUP BY p.id, s.warehouse_id LIMIT 8""", [user_wh])
            top_stock += list(cur.fetchall())
        elif role == 'team_leader' and not tl_wh_ids:
            # team_leader chua duoc gan kho -> khong duoc roi xuong nhanh
            # "else" ben duoi (se lo ton kho toan cong ty).
            top_stock = []
        elif role == 'team_leader' and tl_wh_ids:
            # Truoc day team_leader roi vao nhanh "else" ben duoi nen thay
            # TOAN BO ton kho cong ty tren Dashboard (sai) - nay gioi han
            # dung theo kho duoc gan + kho con (ca doi), gom du 4 nhom hang
            # (Serial/Vat tu-so luong/Cuon cap/Thue bao input) giong trang
            # "Ton kho" chi tiet, moi nhom lay toi da 8 dong.
            wh_in = ",".join(["%s"]*len(tl_wh_ids))
            cur.execute(f"""SELECT p.id as product_id, p.name, w.name as warehouse, COUNT(*) as qty
                FROM serial_items si JOIN products p ON si.product_id=p.id
                JOIN warehouses w ON si.warehouse_id=w.id
                WHERE si.status IN ('in_stock','allocated') AND si.warehouse_id IN ({wh_in})
                GROUP BY p.id, w.id ORDER BY qty DESC LIMIT 8""", tl_wh_ids)
            rows_top = list(cur.fetchall())
            # Cung them p.id (product_id) vao Nhom B/C/D o day - giong ly do
            # da sua o nhanh KTV phia tren - de moi dong tren Dashboard cua
            # Truong nhom cung bam vao xem chi tiet duoc dong nhat, khong chi
            # rieng Nhom A.
            cur.execute(f"""SELECT p.id as product_id, p.name, w.name as warehouse, sb.quantity as qty
                FROM stock_balance sb JOIN products p ON sb.product_id=p.id
                JOIN warehouses w ON sb.warehouse_id=w.id
                WHERE sb.quantity > 0 AND sb.warehouse_id IN ({wh_in})
                ORDER BY sb.quantity DESC LIMIT 8""", tl_wh_ids)
            rows_top += list(cur.fetchall())
            cur.execute(f"""SELECT p.id as product_id, p.name, w.name as warehouse,
                CONCAT(COUNT(cr.id),' cuon / ',ROUND(SUM(cr.length_remaining),1),'m') as qty
                FROM cable_rolls cr JOIN products p ON cr.product_id=p.id
                JOIN warehouses w ON cr.warehouse_id=w.id
                WHERE cr.status='active' AND cr.length_remaining > 0 AND cr.warehouse_id IN ({wh_in})
                GROUP BY p.id, cr.warehouse_id LIMIT 8""", tl_wh_ids)
            rows_top += list(cur.fetchall())
            cur.execute(f"""SELECT p.id as product_id, p.name, w.name as warehouse, COUNT(s.id) as qty
                FROM input_subscriptions s JOIN products p ON s.product_id=p.id
                JOIN warehouses w ON s.warehouse_id=w.id
                WHERE s.status='active' AND s.warehouse_id IN ({wh_in})
                GROUP BY p.id, s.warehouse_id LIMIT 8""", tl_wh_ids)
            rows_top += list(cur.fetchall())
            top_stock = rows_top
        else:
            cur.execute("""SELECT p.name, w.name as warehouse, COUNT(*) as qty
                FROM serial_items si JOIN products p ON si.product_id=p.id
                JOIN warehouses w ON si.warehouse_id=w.id
                WHERE si.status='in_stock' GROUP BY p.id, w.id ORDER BY qty DESC LIMIT 5""")
            rows_top = list(cur.fetchall())
            cur.execute("""SELECT p.name, w.name as warehouse, sb.quantity as qty
                FROM stock_balance sb JOIN products p ON sb.product_id=p.id
                JOIN warehouses w ON sb.warehouse_id=w.id
                WHERE sb.quantity > 0 ORDER BY sb.quantity DESC LIMIT 5""")
            rows_top += list(cur.fetchall())
            cur.execute("""SELECT p.name, w.name as warehouse,
                CONCAT(COUNT(cr.id),' cuon / ',ROUND(SUM(cr.length_remaining),1),'m') as qty
                FROM cable_rolls cr JOIN products p ON cr.product_id=p.id
                JOIN warehouses w ON cr.warehouse_id=w.id
                WHERE cr.status='active' AND cr.length_remaining > 0
                GROUP BY p.id, cr.warehouse_id LIMIT 5""")
            top_stock = rows_top + list(cur.fetchall())

        # Recent movements — KTV chỉ xem phiếu kho của mình; Trưởng nhóm xem
        # phiếu của kho mình quản lý (kho chung + kho con của cả đội).
        if role in ['technician','noc','rma'] and user_wh:
            cur.execute("""SELECT sm.doc_no, sm.type, sm.created_at, u.full_name
                FROM stock_movements sm JOIN users u ON sm.created_by=u.id
                WHERE sm.from_warehouse_id=%s OR sm.to_warehouse_id=%s
                ORDER BY sm.created_at DESC LIMIT 8""", [user_wh, user_wh])
        elif role == 'team_leader':
            if tl_wh_ids:
                wh_in2 = ",".join(["%s"]*len(tl_wh_ids))
                cur.execute(f"""SELECT sm.doc_no, sm.type, sm.created_at, u.full_name
                    FROM stock_movements sm JOIN users u ON sm.created_by=u.id
                    WHERE sm.from_warehouse_id IN ({wh_in2}) OR sm.to_warehouse_id IN ({wh_in2})
                    ORDER BY sm.created_at DESC LIMIT 8""", tl_wh_ids + tl_wh_ids)
            else:
                cur.execute("SELECT NULL as doc_no LIMIT 0")
        else:
            cur.execute("""SELECT sm.doc_no, sm.type, sm.created_at, u.full_name
                FROM stock_movements sm JOIN users u ON sm.created_by=u.id
                ORDER BY sm.created_at DESC LIMIT 8""")
        recent_movements = cur.fetchall()

        # Low stock — KTV không cần xem; Trưởng nhóm chỉ xem cảnh báo của kho mình quản lý
        if role == 'team_leader':
            if tl_wh_ids:
                wh_in3 = ",".join(["%s"]*len(tl_wh_ids))
                cur.execute(f"""SELECT p.name, p.name as product, p.min_stock, sb.warehouse_id, w.name as wh_name, sb.quantity
                    FROM stock_balance sb JOIN products p ON sb.product_id=p.id
                    JOIN warehouses w ON sb.warehouse_id=w.id
                    WHERE sb.quantity <= p.min_stock AND p.min_stock > 0 AND sb.warehouse_id IN ({wh_in3})
                    ORDER BY sb.quantity LIMIT 5""", tl_wh_ids)
                low_stock = cur.fetchall()
            else:
                low_stock = []
        elif role not in ['technician','noc','rma']:
            cur.execute("""SELECT p.name, p.name as product, p.min_stock, sb.warehouse_id, w.name as wh_name, sb.quantity
                FROM stock_balance sb JOIN products p ON sb.product_id=p.id
                JOIN warehouses w ON sb.warehouse_id=w.id
                WHERE sb.quantity <= p.min_stock AND p.min_stock > 0
                ORDER BY sb.quantity LIMIT 5""")
            low_stock = cur.fetchall()
        else:
            low_stock = []
        # Thong ke vi tri thiet bi (Kho Tong / da xuat / theo kho) - chi cho
        # vai tro xem toan cong ty (KTV/Truong nhom da co so lieu rieng).
        dev_loc = None
        if role not in ['technician','noc','rma','team_leader']:
            try:
                dev_loc = device_location_stats(cur)
            except Exception:
                dev_loc = None
        cur.close(); c.close()
        return render("main.html", page="dashboard", dev_loc=dev_loc,
            stock_serial=stock_serial, installed=installed,
            rma_count=rma_count, pending_wo=pending_wo, recovered=recovered,
            top_stock=top_stock, recent_movements=recent_movements,
            low_stock=low_stock, wo_counts=wo_counts, wo_scope_mine=wo_scope_mine,
            pending_receipts=pending_receipts, show_wo_summary=show_wo_summary,
            **base_ctx(), error=None)
    except Exception as e:
        return render("main.html", page="dashboard", dev_loc=None,
            stock_serial=0, installed=0, rma_count=0, pending_wo=0, recovered=0,
            top_stock=[], recent_movements=[], low_stock=[],
            wo_counts={'pending':0,'in_progress':0,'pending_allocation':0,'completed':0,'cancelled':0}, wo_scope_mine=False,
            pending_receipts=[], show_wo_summary=(get_role() not in TECH_ROLES),
            **base_ctx(), error=str(e))

# hotfix88: Dashboard rieng cho cac role Ky thuat thuan (xem TECH_ROLES o
# tren) - chi hien phan "Dashboard WO" + phieu dang cho xac nhan
# nhan hang, khong hien phan "Tong quan kho vat tu" (phan do da co o
# /wms/dashboard rieng). Dung lai dung logic truy van nhu dashboard() o
# tren (khong doi logic nghiep vu, chi tach phan hien thi).
@app.route("/wms/tech-dashboard")
def tech_dashboard_old_url():
    # URL cu (nam duoi /wms - phan he Kho). Giu de link cu/thong bao van chay.
    qs = request.query_string.decode()
    return redirect("/tech/dashboard" + (("?" + qs) if qs else ""), code=301)

@app.route("/tech/dashboard")
def tech_dashboard():
    """Dashboard Ky thuat (SLA thuc hien WO) - thuoc phan he Ky thuat,
    khong nam duoi Kho vat tu."""
    if not logged_in(): return redirect("/wms/login")
    if get_role() in ['sales','sales_manager']: return redirect("/crm/dashboard")
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        role = get_role()
        user_wh = session.get('warehouse_id')
        pending_receipts = []
        if role in ['technician','noc','rma'] and user_wh:
            cur.execute("""SELECT sm.id, sm.doc_no, sm.created_at, u.full_name as creator,
                fw.name as from_wh
                FROM stock_movements sm
                JOIN users u ON sm.created_by=u.id
                LEFT JOIN warehouses fw ON sm.from_warehouse_id=fw.id
                WHERE sm.to_warehouse_id=%s AND sm.status='in_transit'
                ORDER BY sm.created_at DESC""", [user_wh])
            pending_receipts = cur.fetchall()
        wo_scope_mine = (role == 'technician')
        wo_mine_filter = " AND technician_user_id=%s" if wo_scope_mine else ""
        wo_mine_params = [session["user_id"]] if wo_scope_mine else []
        wo_counts = {}
        for st in ['pending', 'in_progress', 'pending_allocation', 'completed', 'cancelled']:
            cur.execute(f"SELECT COUNT(*) as v FROM work_orders WHERE status=%s{wo_mine_filter}", [st] + wo_mine_params)
            wo_counts[st] = cur.fetchone()["v"]
        cur.close(); c.close()
        return render("main.html", page="tech_dashboard",
            wo_counts=wo_counts, wo_scope_mine=wo_scope_mine,
            pending_receipts=pending_receipts,
            **base_ctx(), error=None)
    except Exception as e:
        return render("main.html", page="tech_dashboard",
            wo_counts={'pending':0,'in_progress':0,'pending_allocation':0,'completed':0,'cancelled':0},
            wo_scope_mine=False, pending_receipts=[],
            **base_ctx(), error=str(e))

# ── WAREHOUSES ────────────────────────────────────────

@app.route("/wms/warehouses")
def warehouses():
    if not logged_in(): return redirect("/wms/login")
    if get_role() in ['technician','noc','rma','team_leader']: return redirect("/wms/dashboard")
    c = get_db(); cur = c.cursor(dictionary=True)
    cur.execute("""SELECT w.*, p.name as parent_name, u.full_name as owner_name
        FROM warehouses w
        LEFT JOIN warehouses p ON w.parent_id=p.id
        LEFT JOIN users u ON w.owner_user_id=u.id
        ORDER BY w.type, w.name""")
    rows = cur.fetchall()
    # hotfix70: danh sach Loai kho (tu bang warehouse_types moi) - dung de
    # dien dropdown "Loai kho" o modal Them/Sua kho VA de dich ma loai
    # (vd "central") sang nhan tieng Viet (vd "Kho tong") khi hien thi cot
    # LOAI. Xem them warehouse_types_page()/api_*_warehouse_type() ben duoi.
    cur.execute("SELECT id, code, label, is_system FROM warehouse_types ORDER BY sort_order, label")
    warehouse_types = cur.fetchall()
    type_labels = {t["code"]: t["label"] for t in warehouse_types}
    cur.close(); c.close()
    return render("main.html", page="warehouses", rows=rows,
        warehouse_types=warehouse_types, type_labels=type_labels, **base_ctx(), error=None)


@app.route("/wms/api/warehouses/export")
def api_export_warehouses():
    if not logged_in(): return jsonify({"ok":False}), 401
    c = get_db(); cur = c.cursor(dictionary=True)
    cur.execute("""SELECT w.*, p.name as parent_name, u.full_name as owner_name
        FROM warehouses w
        LEFT JOIN warehouses p ON w.parent_id=p.id
        LEFT JOIN users u ON w.owner_user_id=u.id
        WHERE w.active=1
        ORDER BY w.type, w.name""")
    rows = cur.fetchall()
    cur.execute("SELECT code, label FROM warehouse_types")
    type_labels = {t["code"]: t["label"] for t in cur.fetchall()}
    cur.close(); c.close()
    return export_xlsx_response("Kho", [
        ("Mã","code"), ("Tên kho","name"),
        ("Loại", lambda r: type_labels.get(r.get("type"), r.get("type") or "")),
        ("Kho cha","parent_name"), ("Người phụ trách","owner_name"),
        ("Địa chỉ","address"),
        ("Ngày tạo", lambda r: str(r.get("created_at") or "")),
    ], rows, "kho.xlsx")

# ── PRODUCTS ──────────────────────────────────────────

@app.route("/wms/categories")
def categories():
    if not logged_in(): return redirect("/wms/login")
    if get_role() in ['technician','noc','rma','sales','sales_manager','team_leader']: return redirect("/wms/dashboard")
    c = get_db(); cur = c.cursor(dictionary=True)
    cur.execute("SELECT * FROM product_categories ORDER BY group_type, code")
    rows = cur.fetchall()
    cur.execute("SELECT code,name,stock_mode FROM product_groups WHERE active=1 ORDER BY sort_order, code")
    product_groups = cur.fetchall()
    cur.close(); c.close()
    return render("main.html", page="categories", rows=rows, product_groups=product_groups, **base_ctx(), error=None)


@app.route("/wms/api/categories", methods=["POST"])
def api_add_category():
    if not logged_in(): return jsonify({"ok":False}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    d = request.json
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("INSERT INTO product_categories (code,name,group_type,description) VALUES (%s,%s,%s,%s)",
            (d["code"].strip().upper(), d["name"].strip(), d["group_type"], d.get("description","")))
        c.commit(); cur.close(); c.close()
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/categories/<int:cid>", methods=["PUT"])
def api_edit_category(cid):
    if not logged_in(): return jsonify({"ok":False}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    d = request.json
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("UPDATE product_categories SET code=%s,name=%s,group_type=%s,description=%s WHERE id=%s",
            (d["code"].strip().upper(), d["name"].strip(), d["group_type"], d.get("description",""), cid))
        c.commit(); cur.close(); c.close()
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/categories/<int:cid>", methods=["DELETE"])
def api_del_category(cid):
    if not logged_in(): return jsonify({"ok":False}), 401
    if get_role() not in ['admin','director','accountant']: return jsonify({"ok":False,"error":"Không có quyền"}), 403
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("UPDATE product_categories SET active=0 WHERE id=%s", (cid,))
        c.commit(); cur.close(); c.close()
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

# hotfix73: ham dung chung de xuat Excel cho CAC TRANG DANH SACH trong he
# thong (anh Joshua yeu cau: "Thêm chức năng xuất báo cáo Excel cho toàn bộ
# các module"). Lam dan theo tung dot (xem ghi chu o tung route /export ben
# duoi) - moi route /export CHAY LAI dung truy van loc cua trang danh sach
# tuong ung (cung WHERE, bo LIMIT neu co) de file xuat ra KHOP voi bo loc
# dang ap dung tren man hinh (quyet dinh cua anh Joshua qua AskUserQuestion:
# "Chỉ xuất đúng những dòng đang hiển thị theo bộ lọc hiện tại"), nhung
# KHONG bi gioi han so dong hien thi tren 1 trang (vd LIMIT 100 cua trang
# WO) - xuat HET cac dong khop bo loc. Cot trong file xuat ra day
# du hon bang tren man hinh, co them vai cot noi bo (ngay tao, nguoi tao...
# - quyet dinh cua anh Joshua: "Đầy đủ hơn bảng trên màn hình").
def export_xlsx_response(sheet_title, columns, rows, download_name):
    """columns: list [(ten_cot_tieng_Viet, key_trong_row_HOAC_ham(row)->value), ...].
    rows: danh sach dict (tu cursor(dictionary=True))."""
    import openpyxl, io
    from flask import send_file
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = sheet_title[:31]
    ws.append([h for h, _ in columns])
    for r in rows:
        line = []
        for _, key in columns:
            v = key(r) if callable(key) else r.get(key)
            line.append("" if v is None else v)
        ws.append(line)
    for col in ws.columns:
        mx = max((len(str(cell.value)) for cell in col if cell.value not in (None, "")), default=0)
        ws.column_dimensions[col[0].column_letter].width = min(mx + 4, 50)
    buf = io.BytesIO(); wb.save(buf); buf.seek(0)
    return send_file(buf, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True, download_name=download_name)


@app.route("/wms/api/categories/export")
def api_export_categories():
    if not logged_in(): return jsonify({"ok":False}), 401
    c = get_db(); cur = c.cursor(dictionary=True)
    cur.execute("SELECT code, name, group_type, description FROM product_categories WHERE active=1 ORDER BY group_type, code")
    rows = cur.fetchall(); cur.close(); c.close()
    return export_xlsx_response("Danh mục SP",
        [("Mã","code"),("Tên danh mục","name"),("Nhóm","group_type"),("Mô tả","description")],
        rows, "danh_muc_san_pham.xlsx")
@app.route("/wms/products")
def products():
    if not logged_in(): return redirect("/wms/login")
    if get_role() in ['technician','noc','rma','team_leader']: return redirect("/wms/dashboard")
    search = request.args.get("q","")
    group = request.args.get("group","")
    c = get_db(); cur = c.cursor(dictionary=True)
    q = "SELECT p.*, s.name as supplier_name, pc.name as category_name, pc.code as category_code FROM products p LEFT JOIN suppliers s ON p.supplier_id=s.id LEFT JOIN product_categories pc ON p.category_id=pc.id WHERE p.active=1"
    params = []
    if search: q += " AND (p.code LIKE %s OR p.name LIKE %s)"; params += [f"%{search}%"]*2
    if group: q += " AND p.group_type=%s"; params.append(group)
    q += " ORDER BY p.group_type, p.name"
    cur.execute(q, params)
    rows = cur.fetchall()
    cur.execute("SELECT id, name FROM suppliers WHERE active=1")
    suppliers = cur.fetchall()
    cur.execute("SELECT id, code, name, group_type FROM product_categories WHERE active=1 ORDER BY group_type, code")
    categories = cur.fetchall()
    cur.execute("SELECT code,name,stock_mode FROM product_groups WHERE active=1 ORDER BY sort_order, code")
    product_groups = cur.fetchall()
    cur.execute("SELECT id,name FROM units_of_measure WHERE active=1 ORDER BY sort_order, name")
    uoms = cur.fetchall()
    cur.close(); c.close()
    return render("main.html", page="products", rows=rows, suppliers=suppliers,
        categories=categories, product_groups=product_groups, uoms=uoms, search=search, group=group, hl_code=request.args.get("hl",""), **base_ctx(), error=None)


@app.route("/wms/api/products/export")
def api_export_products():
    if not logged_in(): return jsonify({"ok":False}), 401
    if get_role() in ['technician','noc','rma','team_leader']: return jsonify({"ok":False}), 403
    search = request.args.get("q",""); group = request.args.get("group","")
    c = get_db(); cur = c.cursor(dictionary=True)
    q = "SELECT p.*, s.name as supplier_name, pc.name as category_name, pc.code as category_code FROM products p LEFT JOIN suppliers s ON p.supplier_id=s.id LEFT JOIN product_categories pc ON p.category_id=pc.id WHERE p.active=1"
    params = []
    if search: q += " AND (p.code LIKE %s OR p.name LIKE %s)"; params += [f"%{search}%"]*2
    if group: q += " AND p.group_type=%s"; params.append(group)
    q += " ORDER BY p.group_type, p.name"
    cur.execute(q, params)
    rows = cur.fetchall(); cur.close(); c.close()
    gt_label = {"A":"A - Serial","C":"C - Cáp","D":"D - Thuê bao"}
    return export_xlsx_response("Sản phẩm", [
        ("Mã","code"), ("Tên sản phẩm","name"),
        ("Nhóm", lambda r: gt_label.get(r.get("group_type"), r.get("group_type") or "")),
        ("ĐVT","uom"), ("ĐVT phụ","uom_secondary"),
        ("Danh mục","category_name"), ("Nhà cung cấp","supplier_name"),
        ("Tồn tối thiểu","min_stock"), ("Tồn tối đa","max_stock"),
        ("Ngày tạo", lambda r: str(r.get("created_at") or "")),
    ], rows, "san_pham.xlsx")


# ── SUPPLIERS ─────────────────────────────────────────

@app.route("/wms/suppliers")
def suppliers():
    if not logged_in(): return redirect("/wms/login")
    if get_role() in ['technician','noc','rma','team_leader']: return redirect("/wms/dashboard")
    c = get_db(); cur = c.cursor(dictionary=True)
    cur.execute("SELECT * FROM suppliers WHERE active=1 ORDER BY name")
    rows = cur.fetchall(); cur.close(); c.close()
    return render("main.html", page="suppliers", rows=rows, **base_ctx(), error=None)


@app.route("/wms/api/suppliers/export")
def api_export_suppliers():
    if not logged_in(): return jsonify({"ok":False}), 401
    c = get_db(); cur = c.cursor(dictionary=True)
    cur.execute("SELECT * FROM suppliers WHERE active=1 ORDER BY name")
    rows = cur.fetchall(); cur.close(); c.close()
    return export_xlsx_response("Nhà cung cấp", [
        ("Mã","code"), ("Tên NCC","name"), ("Mã số thuế","tax_code"),
        ("Điện thoại","phone"), ("Email","email"), ("Người liên hệ","contact_person"),
        ("Website","website"), ("Địa chỉ","address"),
        ("Ngày tạo", lambda r: str(r.get("created_at") or "")),
    ], rows, "nha_cung_cap.xlsx")

# ── SERIAL ITEMS (da gop vao Ton kho theo yeu cau nguoi dung) ────
# Trang "Thiet bi Serial" rieng da bi xoa - noi dung (tung dong SN/MAC/trang
# thai) nay hien thi truc tiep ngay trong "Ton kho" (xem serial_detail_map o
# route stock() ben duoi). Route nay CHI con lai de giu tuong thich nguoc cho
# cac lien ket/bookmark cu (vi du link "Ton kho theo san pham" tu Dashboard da
# tro tu truoc) - tu dong chuyen huong sang /wms/stock, giu nguyen query string
# (vd /wms/serials?product_id=5 -> /wms/stock?product_id=5).
@app.route("/wms/serials")
def serials():
    if not logged_in(): return redirect("/wms/login")
    qs = request.query_string.decode()
    return redirect("/wms/stock" + (("?" + qs) if qs else ""))

# ── STOCK ─────────────────────────────────────────────

# Kho Tong = warehouses.type='central' (neu chua khai bao thi lay kho goc
# khong co parent). "Da xuat" (feedback 11/2026): thiet bi da ROI Kho Tong -
# dang chuyen, dang o kho chi nhanh/kho KTV - nhung chua lap dat/thu hoi.
CENTRAL_WH_SQL = ("(SELECT id FROM warehouses WHERE type='central' UNION "
                  "SELECT id FROM warehouses WHERE parent_id IS NULL AND type<>'mobile' "
                  "AND NOT EXISTS (SELECT 1 FROM warehouses WHERE type='central'))")
SERIAL_CENTRAL_SQL = "(si.status='in_stock' AND si.warehouse_id IN " + CENTRAL_WH_SQL + ")"
SERIAL_EXPORTED_SQL = ("(si.status IN ('allocated','in_transit') OR (si.status='in_stock' "
                       "AND si.warehouse_id NOT IN " + CENTRAL_WH_SQL + "))")

def device_location_stats(cur):
    """Thong ke thiet bi serial theo vi tri (feedback 11/2026 - Dashboard kho):
    tra ve dict {central, exported, installed, in_transit, by_location:[...]}.
    by_location: moi kho (kem ten KTV neu la kho ca nhan) dang giu bao nhieu
    thiet bi, tach rieng Kho Tong / kho chi nhanh / kho KTV / dang chuyen."""
    cur.execute("SELECT COUNT(*) as v FROM serial_items si WHERE " + SERIAL_CENTRAL_SQL)
    central = cur.fetchone()["v"]
    cur.execute("SELECT COUNT(*) as v FROM serial_items si WHERE " + SERIAL_EXPORTED_SQL)
    exported = cur.fetchone()["v"]
    cur.execute("SELECT COUNT(*) as v FROM serial_items si WHERE si.status='in_transit'")
    in_transit = cur.fetchone()["v"]
    cur.execute("""SELECT w.id as warehouse_id, w.name as warehouse, w.type as wh_type,
            u.full_name as owner, si.status, COUNT(*) as qty
        FROM serial_items si JOIN warehouses w ON si.warehouse_id=w.id
        LEFT JOIN users u ON w.owner_user_id=u.id
        WHERE si.status IN ('in_stock','allocated','in_transit','rma')
        GROUP BY w.id, w.name, w.type, u.full_name, si.status""")
    cur_rows = cur.fetchall()
    cur.execute("SELECT id FROM warehouses WHERE id IN " + CENTRAL_WH_SQL)
    central_ids = {r["id"] for r in cur.fetchall()}
    loc = {}
    for r in cur_rows:
        k = r["warehouse_id"]
        d = loc.setdefault(k, {"warehouse_id": k, "warehouse": r["warehouse"], "owner": r["owner"],
                               "kind": ("Kho Tổng" if k in central_ids else "Kho KTV" if r["wh_type"] == "mobile" else "Kho chi nhánh/đội"),
                               "in_stock": 0, "allocated": 0, "in_transit": 0, "rma": 0, "total": 0})
        d[r["status"]] = d.get(r["status"], 0) + int(r["qty"] or 0)
        d["total"] += int(r["qty"] or 0)
    by_location = sorted(loc.values(), key=lambda d: (d["kind"] != "Kho Tổng", -d["total"]))
    return {"central": central, "exported": exported, "in_transit": in_transit, "by_location": by_location}


def serial_location_text(r):
    """Mo ta vi tri hien tai cua 1 serial bang tieng Viet (dung cho tra cuu)."""
    st = r.get("status")
    wh = r.get("warehouse_name") or ""
    if st == "installed":
        who = r.get("customer_name") or r.get("subscriber_code") or ""
        return "Đã lắp đặt" + (f" tại KH {who}" if who else "")
    if st == "in_transit":
        return f"Đang chuyển{(' từ ' + wh) if wh else ''}"
    if st == "allocated":
        return f"KTV đang giữ{(' – ' + (r.get('owner_name') or wh)) if (r.get('owner_name') or wh) else ''}"
    if st == "rma":
        return f"Đang bảo hành{(' – ' + wh) if wh else ''}"
    if st == "recovered":
        return f"Đã thu hồi{(' về ' + wh) if wh else ''}"
    if st == "disposed":
        return "Đã thanh lý"
    return f"Tồn tại {wh}" if wh else "Trong kho"


@app.route("/wms/stock")
def stock():
    if not logged_in(): return redirect("/wms/login")
    role = get_role()
    if role in ['sales','sales_manager']: return redirect("/wms/dashboard")
    wh_id = request.args.get("wh","")
    product_id = request.args.get("product_id","")
    # Bo loc theo TRANG THAI thiet bi (vd tu cac o so lieu Dashboard "Thiet
    # bi dang giu"=allocated / "Da lap dat"=installed / "Da thu hoi"=recovered
    # / "Dang bao hanh"=rma) - day la khai niem RIENG cua serial_items (Nhom
    # A), Nhom B/C/D khong co. Truoc day cac o nay tro sang "/wms/serials?
    # status=..." nhung tu khi /wms/serials chi con la redirect sang
    # /wms/stock (khong truyen tiep status), bam vao "Da lap dat" hay "Da thu
    # hoi" deu chi ra trang Ton kho mac dinh GIONG HET nhau (khong loc gi ca,
    # va "installed"/"recovered"/"rma" con khong nam trong dieu kien mac dinh
    # cua Nhom A - WHERE si.status IN ('in_stock','allocated') - nen se
    # KHONG BAO GIO hien ra du co filter). Nay ho tro ?status=... rieng: khi
    # co, trang chuyen sang che do "xem serial theo dung trang thai do" (chi
    # Nhom A, bo qua B/C/D vi khong co trang thai tuong ung).
    status_filter = request.args.get("status","")
    if status_filter not in ('in_stock','allocated','installed','recovered','rma','disposed','lost','exported','central'):
        status_filter = ""
    c = get_db(); cur = c.cursor(dictionary=True)

    # visible_wh_ids: None = khong gioi han (Admin/BGD/Thu kho tong/Dieu
    # phoi/Ke toan xem duoc MOI kho); [] = bi gioi han nhung CHUA duoc gan
    # kho nao (phai hien trang trong); [id,...] = danh sach kho cu the duoc
    # phep xem. KTV (technician/noc/rma): truoc day trang nay CHAN han (dead-
    # code ben duoi khong bao gio chay toi) - nay mo cho KTV xem dung kho cua
    # minh, vi trang "Thiet bi Serial" rieng da GOP vao day theo yeu cau
    # nguoi dung ("bo muc Thiet bi Serial, dua no vao Ton kho"). team_leader:
    # kho duoc gan + kho con (tu hotfix50).
    if role in ['technician','noc','rma']:
        user_wh = session.get('warehouse_id')
        visible_wh_ids = [user_wh] if user_wh else []
    elif role == 'team_leader':
        visible_wh_ids = get_team_leader_warehouse_ids()
    else:
        visible_wh_ids = None

    if visible_wh_ids is not None and wh_id and (not wh_id.isdigit() or int(wh_id) not in visible_wh_ids):
        wh_id = ""
    if visible_wh_ids is not None and not visible_wh_ids:
        # Chua duoc gan kho nao - KHONG duoc chay tiep cac truy van ben duoi
        # (se lo ton kho toan cong ty do khong con dieu kien loc nao ap
        # dung), tra ve trang trong ngay tai day.
        cur.close(); c.close()
        return render("main.html", page="stock", rows=[], warehouses=[],
            sel_wh="", sel_product=product_id, sel_status=status_filter, rma_wh_id=get_rma_warehouse_id(),
            **base_ctx(), error=None)

    def scope_clause(col):
        if wh_id:
            return f" AND {col}=%s", [wh_id]
        if visible_wh_ids:
            ph = ",".join(["%s"]*len(visible_wh_ids))
            return f" AND {col} IN ({ph})", list(visible_wh_ids)
        return "", []

    if status_filter:
        # Che do "xem theo trang thai thiet bi" (tu o so lieu Dashboard) - bo
        # qua Nhom B/C/D hoan toan, chi Nhom A la co y nghia.
        rows_b, rows_c, rows_d = [], [], []
    else:
        # Nhóm B: stock_balance
        q = """SELECT sb.product_id, p.name as product_name, p.code as product_code,
            p.group_type, p.uom, p.min_stock,
            CASE WHEN u.full_name IS NOT NULL THEN CONCAT(w.name,' (',u.full_name,')') ELSE w.name END as warehouse_name,
            sb.quantity, sb.lot_no, NULL as length_remaining
            FROM stock_balance sb
            JOIN products p ON sb.product_id=p.id
            JOIN warehouses w ON sb.warehouse_id=w.id
            LEFT JOIN users u ON w.owner_user_id=u.id
            WHERE sb.quantity > 0"""
        params = []
        if product_id: q += " AND sb.product_id=%s"; params.append(product_id)
        extra, extra_p = scope_clause("sb.warehouse_id"); q += extra; params += extra_p
        q += " ORDER BY w.name, p.group_type, p.name"
        cur.execute(q, params)
        rows_b = cur.fetchall()

        # Nhóm C: cable_rolls — gom theo product + warehouse
        q2 = """SELECT cr.product_id, p.name as product_name, p.code as product_code,
            p.group_type, p.uom, p.min_stock,
            CASE WHEN u2.full_name IS NOT NULL THEN CONCAT(w.name,' (',u2.full_name,')') ELSE w.name END as warehouse_name,
            COUNT(cr.id) as quantity, NULL as lot_no,
            SUM(cr.length_remaining) as length_remaining
            FROM cable_rolls cr
            JOIN products p ON cr.product_id=p.id
            JOIN warehouses w ON cr.warehouse_id=w.id
            LEFT JOIN users u2 ON w.owner_user_id=u2.id
            WHERE cr.status='active' AND cr.length_remaining > 0"""
        params2 = []
        if product_id: q2 += " AND cr.product_id=%s"; params2.append(product_id)
        extra, extra_p = scope_clause("cr.warehouse_id"); q2 += extra; params2 += extra_p
        q2 += " GROUP BY cr.product_id, cr.warehouse_id ORDER BY w.name, p.name"
        cur.execute(q2, params2)
        rows_c = cur.fetchall()

        # Nhom D: input_subscriptions dang 'active' — gom theo product + warehouse.
        q4 = """SELECT s.product_id, p.name as product_name, p.code as product_code,
            p.group_type, p.uom, p.min_stock,
            CASE WHEN u4.full_name IS NOT NULL THEN CONCAT(w.name,' (',u4.full_name,')') ELSE w.name END as warehouse_name,
            COUNT(s.id) as quantity, NULL as lot_no, NULL as length_remaining
            FROM input_subscriptions s
            JOIN products p ON s.product_id=p.id
            JOIN warehouses w ON s.warehouse_id=w.id
            LEFT JOIN users u4 ON w.owner_user_id=u4.id
            WHERE s.status='active'"""
        params4 = []
        if product_id: q4 += " AND s.product_id=%s"; params4.append(product_id)
        extra, extra_p = scope_clause("s.warehouse_id"); q4 += extra; params4 += extra_p
        q4 += " GROUP BY s.product_id, s.warehouse_id ORDER BY w.name, p.name"
        cur.execute(q4, params4)
        rows_d = cur.fetchall()

    # Nhom A: serial_items — gom theo product + warehouse de trang Ton kho
    # phan anh DUNG buc tranh tong the (khong chi rieng B/C). Mac dinh (khong
    # co ?status=...) tinh CA 'in_stock' (con tren gia) LAN 'allocated' (dang
    # o kho ca nhan cua 1 KTV cu the, type='mobile' - xem hotfix44/47) - truoc
    # day chi tinh 'in_stock' nen thiet bi da dieu chuyen xuong kho KTV bi
    # "mat tich" khoi trang Ton kho chung. Khi CO ?status=... (tu o so lieu
    # Dashboard) thi loc DUNG 1 trang thai do thay vi 2 trang thai mac dinh -
    # day la cach duy nhat de "Da lap dat"/"Da thu hoi"/"Dang bao hanh" (cac
    # trang thai KHONG nam trong 'in_stock'/'allocated') co the hien ra duoc.
    # si.warehouse_id duoc lay kem de gop voi chi tiet tung serial ben duoi
    # (thay the trang "Thiet bi Serial" da bo).
    if status_filter == 'exported':
        # "Da xuat" = moi thiet bi da roi Kho Tong nhung chua lap dat
        status_clause = " AND " + SERIAL_EXPORTED_SQL; status_params = []
    elif status_filter == 'central':
        status_clause = " AND " + SERIAL_CENTRAL_SQL; status_params = []
    elif status_filter:
        status_clause = " AND si.status=%s"; status_params = [status_filter]
    else:
        status_clause = " AND si.status IN ('in_stock','allocated')"; status_params = []
    q3 = """SELECT si.product_id, si.warehouse_id, p.name as product_name, p.code as product_code,
        p.group_type, p.uom, p.min_stock,
        CASE WHEN u3.full_name IS NOT NULL THEN CONCAT(w.name,' (',u3.full_name,')') ELSE w.name END as warehouse_name,
        COUNT(si.id) as quantity, NULL as lot_no, NULL as length_remaining
        FROM serial_items si
        JOIN products p ON si.product_id=p.id
        JOIN warehouses w ON si.warehouse_id=w.id
        LEFT JOIN users u3 ON w.owner_user_id=u3.id
        WHERE 1=1""" + status_clause
    params3 = list(status_params)
    if product_id: q3 += " AND si.product_id=%s"; params3.append(product_id)
    extra, extra_p = scope_clause("si.warehouse_id"); q3 += extra; params3 += extra_p
    q3 += " GROUP BY si.product_id, si.warehouse_id ORDER BY w.name, p.name"
    cur.execute(q3, params3)
    rows_a = cur.fetchall()

    # Chi tiet tung serial (SN/MAC/trang thai/thue bao) cho moi dong nhom A -
    # thay cho trang "Thiet bi Serial" rieng da bi go bo theo yeu cau nguoi
    # dung ("bo muc Thiet bi Serial, dua no vao Ton kho"). Dung LAI dung dieu
    # kien loc nhu tren (khong GROUP BY) de lay danh sach tung serial.
    qa2 = """SELECT si.id, si.product_id, si.warehouse_id, si.serial, si.mac, si.status, si.subscriber_id
        FROM serial_items si WHERE 1=1""" + status_clause
    paramsA2 = list(status_params)
    if product_id: qa2 += " AND si.product_id=%s"; paramsA2.append(product_id)
    extra, extra_p = scope_clause("si.warehouse_id"); qa2 += extra; paramsA2 += extra_p
    qa2 += " ORDER BY si.serial"
    cur.execute(qa2, paramsA2)
    serial_detail_map = {}
    for sr in cur.fetchall():
        serial_detail_map.setdefault((sr["product_id"], sr["warehouse_id"]), []).append(sr)
    for r in rows_a:
        r["serials"] = serial_detail_map.get((r["product_id"], r["warehouse_id"]), [])

    rows = rows_a + rows_b + rows_c + rows_d
    if visible_wh_ids is not None:
        # Danh sach kho hien trong bo loc "wh" tren trang cung phai gioi han
        # dung theo quyen cua tai khoan (khong lo ten/kho cua phong/doi khac).
        if visible_wh_ids:
            ph2 = ",".join(["%s"]*len(visible_wh_ids))
            cur.execute(f"SELECT id, name FROM warehouses WHERE active=1 AND id IN ({ph2}) ORDER BY name", visible_wh_ids)
            whs = cur.fetchall()
        else:
            whs = []
    else:
        cur.execute("SELECT id, name FROM warehouses WHERE active=1 ORDER BY name")
        whs = cur.fetchall()
    cur.close(); c.close()
    return render("main.html", page="stock", rows=rows, warehouses=whs,
        sel_wh=wh_id, sel_product=product_id, sel_status=status_filter, rma_wh_id=get_rma_warehouse_id(),
        **base_ctx(), error=None)


@app.route("/wms/api/stock/export")
def api_export_stock():
    """Xuat Excel trang Ton kho - LAP LAI dung logic loc (wh/product_id/
    status) + dung phan quyen theo kho cua stock() o tren, nhung bo phan chi
    tiet tung serial (khong can cho file Excel tong hop theo product+kho)."""
    if not logged_in(): return jsonify({"ok":False}), 401
    role = get_role()
    if role in ['sales','sales_manager']: return jsonify({"ok":False}), 403
    wh_id = request.args.get("wh","")
    product_id = request.args.get("product_id","")
    status_filter = request.args.get("status","")
    if status_filter not in ('in_stock','allocated','installed','recovered','rma','disposed'):
        status_filter = ""
    c = get_db(); cur = c.cursor(dictionary=True)

    if role in ['technician','noc','rma']:
        user_wh = session.get('warehouse_id')
        visible_wh_ids = [user_wh] if user_wh else []
    elif role == 'team_leader':
        visible_wh_ids = get_team_leader_warehouse_ids()
    else:
        visible_wh_ids = None

    if visible_wh_ids is not None and wh_id and (not wh_id.isdigit() or int(wh_id) not in visible_wh_ids):
        wh_id = ""
    if visible_wh_ids is not None and not visible_wh_ids:
        cur.close(); c.close()
        return export_xlsx_response("Tồn kho", [
            ("Nhóm","group_type"), ("Mã SP","product_code"), ("Sản phẩm","product_name"),
            ("ĐVT","uom"), ("Kho","warehouse_name"), ("Số lượng","quantity"),
            ("Chiều dài còn lại (m)","length_remaining"), ("Tồn tối thiểu","min_stock"),
        ], [], "ton_kho.xlsx")

    def scope_clause(col):
        if wh_id:
            return f" AND {col}=%s", [wh_id]
        if visible_wh_ids:
            ph = ",".join(["%s"]*len(visible_wh_ids))
            return f" AND {col} IN ({ph})", list(visible_wh_ids)
        return "", []

    if status_filter:
        rows_b, rows_c, rows_d = [], [], []
    else:
        q = """SELECT sb.product_id, p.name as product_name, p.code as product_code,
            p.group_type, p.uom, p.min_stock,
            CASE WHEN u.full_name IS NOT NULL THEN CONCAT(w.name,' (',u.full_name,')') ELSE w.name END as warehouse_name,
            sb.quantity, sb.lot_no, NULL as length_remaining
            FROM stock_balance sb
            JOIN products p ON sb.product_id=p.id
            JOIN warehouses w ON sb.warehouse_id=w.id
            LEFT JOIN users u ON w.owner_user_id=u.id
            WHERE sb.quantity > 0"""
        params = []
        if product_id: q += " AND sb.product_id=%s"; params.append(product_id)
        extra, extra_p = scope_clause("sb.warehouse_id"); q += extra; params += extra_p
        q += " ORDER BY w.name, p.group_type, p.name"
        cur.execute(q, params)
        rows_b = cur.fetchall()

        q2 = """SELECT cr.product_id, p.name as product_name, p.code as product_code,
            p.group_type, p.uom, p.min_stock,
            CASE WHEN u2.full_name IS NOT NULL THEN CONCAT(w.name,' (',u2.full_name,')') ELSE w.name END as warehouse_name,
            COUNT(cr.id) as quantity, NULL as lot_no,
            SUM(cr.length_remaining) as length_remaining
            FROM cable_rolls cr
            JOIN products p ON cr.product_id=p.id
            JOIN warehouses w ON cr.warehouse_id=w.id
            LEFT JOIN users u2 ON w.owner_user_id=u2.id
            WHERE cr.status='active' AND cr.length_remaining > 0"""
        params2 = []
        if product_id: q2 += " AND cr.product_id=%s"; params2.append(product_id)
        extra, extra_p = scope_clause("cr.warehouse_id"); q2 += extra; params2 += extra_p
        q2 += " GROUP BY cr.product_id, cr.warehouse_id ORDER BY w.name, p.name"
        cur.execute(q2, params2)
        rows_c = cur.fetchall()

        q4 = """SELECT s.product_id, p.name as product_name, p.code as product_code,
            p.group_type, p.uom, p.min_stock,
            CASE WHEN u4.full_name IS NOT NULL THEN CONCAT(w.name,' (',u4.full_name,')') ELSE w.name END as warehouse_name,
            COUNT(s.id) as quantity, NULL as lot_no, NULL as length_remaining
            FROM input_subscriptions s
            JOIN products p ON s.product_id=p.id
            JOIN warehouses w ON s.warehouse_id=w.id
            LEFT JOIN users u4 ON w.owner_user_id=u4.id
            WHERE s.status='active'"""
        params4 = []
        if product_id: q4 += " AND s.product_id=%s"; params4.append(product_id)
        extra, extra_p = scope_clause("s.warehouse_id"); q4 += extra; params4 += extra_p
        q4 += " GROUP BY s.product_id, s.warehouse_id ORDER BY w.name, p.name"
        cur.execute(q4, params4)
        rows_d = cur.fetchall()

    if status_filter:
        status_clause = " AND si.status=%s"; status_params = [status_filter]
    else:
        status_clause = " AND si.status IN ('in_stock','allocated')"; status_params = []
    q3 = """SELECT si.product_id, si.warehouse_id, p.name as product_name, p.code as product_code,
        p.group_type, p.uom, p.min_stock,
        CASE WHEN u3.full_name IS NOT NULL THEN CONCAT(w.name,' (',u3.full_name,')') ELSE w.name END as warehouse_name,
        COUNT(si.id) as quantity, NULL as lot_no, NULL as length_remaining
        FROM serial_items si
        JOIN products p ON si.product_id=p.id
        JOIN warehouses w ON si.warehouse_id=w.id
        LEFT JOIN users u3 ON w.owner_user_id=u3.id
        WHERE 1=1""" + status_clause
    params3 = list(status_params)
    if product_id: q3 += " AND si.product_id=%s"; params3.append(product_id)
    extra, extra_p = scope_clause("si.warehouse_id"); q3 += extra; params3 += extra_p
    q3 += " GROUP BY si.product_id, si.warehouse_id ORDER BY w.name, p.name"
    cur.execute(q3, params3)
    rows_a = cur.fetchall()

    rows = rows_a + rows_b + rows_c + rows_d
    cur.close(); c.close()
    return export_xlsx_response("Tồn kho", [
        ("Nhóm","group_type"), ("Mã SP","product_code"), ("Sản phẩm","product_name"),
        ("ĐVT","uom"), ("Kho","warehouse_name"), ("Số lượng","quantity"),
        ("Chiều dài còn lại (m)","length_remaining"), ("Tồn tối thiểu","min_stock"),
    ], rows, "ton_kho.xlsx")

# ── MOVEMENTS ─────────────────────────────────────────

# ── Loc / tim kiem danh sach phieu nhap-xuat (phan anh user 17/11) ─────────
# q: so phieu, tham chieu, ghi chu, MA/TEN thiet bi, serial, MAC (tim ca trong
# dong hang). type/status/wh/date_from/date_to. Dung chung cho trang danh
# sach, Excel va API mobile.
MOVEMENT_PAGE_SIZE = 50

def movement_filters(args, own_wh=None):
    where, params = [], []
    if own_wh:
        where.append("(sm.from_warehouse_id=%s OR sm.to_warehouse_id=%s)"); params += [own_wh, own_wh]
    q = (args.get("q") or "").strip()
    if q:
        like = f"%{q}%"
        where.append("""(sm.doc_no LIKE %s OR sm.ref_doc LIKE %s OR sm.notes LIKE %s OR EXISTS (
            SELECT 1 FROM movement_lines ml JOIN products p ON p.id=ml.product_id
            LEFT JOIN serial_items si ON si.id=ml.serial_item_id
            WHERE ml.movement_id=sm.id AND (p.code LIKE %s OR p.name LIKE %s OR si.serial LIKE %s OR si.mac LIKE %s)))""")
        params += [like] * 7
    t = args.get("type") or ""
    if t == "transfer_out":
        where.append("sm.type='outbound' AND sm.to_warehouse_id IS NOT NULL")
    elif t == "consume":
        where.append("sm.type='outbound' AND sm.to_warehouse_id IS NULL")
    elif t:
        where.append("sm.type=%s"); params.append(t)
    if args.get("status"):
        where.append("sm.status=%s"); params.append(args.get("status"))
    if args.get("wh"):
        where.append("(sm.from_warehouse_id=%s OR sm.to_warehouse_id=%s)"); params += [args.get("wh"), args.get("wh")]
    if args.get("date_from"):
        where.append("sm.created_at >= %s"); params.append(args.get("date_from"))
    if args.get("date_to"):
        where.append("sm.created_at < DATE_ADD(%s, INTERVAL 1 DAY)"); params.append(args.get("date_to"))
    return (" WHERE " + " AND ".join(where)) if where else "", params

def movement_matched_lines(cur, mov_ids, q):
    """Dong hang khop tu khoa trong tung phieu -> hien ngay tren danh sach."""
    q = (q or "").strip()
    if not q or not mov_ids:
        return {}
    like = f"%{q}%"
    ph = ",".join(["%s"] * len(mov_ids))
    cur.execute(f"""SELECT ml.movement_id, p.code, p.name, p.uom, ml.quantity, ml.length_used, si.serial
        FROM movement_lines ml JOIN products p ON p.id=ml.product_id LEFT JOIN serial_items si ON si.id=ml.serial_item_id
        WHERE ml.movement_id IN ({ph}) AND (p.code LIKE %s OR p.name LIKE %s OR si.serial LIKE %s OR si.mac LIKE %s)
        ORDER BY ml.id""", list(mov_ids) + [like] * 4)
    out = {}
    for r in cur.fetchall():
        if r.get("serial"):
            txt = f"{r['code']} {r['name']} — SN {r['serial']}"
        elif r.get("length_used"):
            txt = f"{r['code']} {r['name']} — {float(r['length_used']):g} m"
        else:
            txt = f"{r['code']} {r['name']} × {float(r['quantity'] or 0):g} {r.get('uom') or ''}"
        out.setdefault(r["movement_id"], []).append(txt.strip())
    return out

@app.route("/wms/movements")
def movements():
    if not logged_in(): return redirect("/wms/login")
    if get_role() in ['technician','noc','rma','sales','sales_manager']: return redirect("/crm/dashboard")
    c = get_db(); cur = c.cursor(dictionary=True)
    role = get_role()
    user_wh = session.get('warehouse_id')
    own = user_wh if (role in ['technician','noc','rma'] and user_wh) else None
    where_sql, wparams = movement_filters(request.args, own)
    try:
        mv_page = max(1, int(request.args.get("page") or 1))
    except ValueError:
        mv_page = 1
    cur.execute("SELECT COUNT(*) n FROM stock_movements sm" + where_sql, wparams)
    mv_total = cur.fetchone()["n"]
    cur.execute("""SELECT sm.*, u.full_name as creator,
        fw.name as from_wh, tw.name as to_wh
        FROM stock_movements sm
        JOIN users u ON sm.created_by=u.id
        LEFT JOIN warehouses fw ON sm.from_warehouse_id=fw.id
        LEFT JOIN warehouses tw ON sm.to_warehouse_id=tw.id""" + where_sql +
        " ORDER BY sm.created_at DESC LIMIT %s OFFSET %s", wparams + [MOVEMENT_PAGE_SIZE, (mv_page - 1) * MOVEMENT_PAGE_SIZE])
    rows = cur.fetchall()
    mv_matches = movement_matched_lines(cur, [r["id"] for r in rows], request.args.get("q"))
    for r in rows:
        r["matched_lines"] = mv_matches.get(r["id"], [])
    mv_filter = {k: request.args.get(k, "") for k in ("q", "type", "status", "wh", "date_from", "date_to")}
    mv_pages = max(1, (mv_total + MOVEMENT_PAGE_SIZE - 1) // MOVEMENT_PAGE_SIZE)
    cur.execute("SELECT id, name FROM warehouses WHERE active=1 ORDER BY name")
    whs = cur.fetchall()
    # my_warehouses: danh sach kho duoc phep chon lam "Tu kho"/"Kho nhap"
    # (kho NGUON) - chi gioi han con 1 kho duy nhat neu tai khoan bi
    # get_scoped_warehouse() rang buoc (Thu kho chi nhanh); moi vai tro con
    # lai (Admin/BGD/Thu kho tong/Dieu phoi/Truong nhom/Ke toan) van thay
    # day du nhu "warehouses" - "Den kho" luon dung du list "warehouses".
    scoped_wh = get_scoped_warehouse()
    my_warehouses = [w for w in whs if w["id"] == scoped_wh] if scoped_wh else whs
    cur.execute("SELECT id, name FROM suppliers WHERE active=1")
    suppliers = cur.fetchall()
    c2 = get_db(); cur2 = c2.cursor(dictionary=True)
    cur2.execute("SELECT id, code, name, group_type FROM product_categories WHERE active=1 ORDER BY group_type, code")
    categories = cur2.fetchall(); cur2.close(); c2.close()
    # Lay kem stock_mode (serial/qty/cable/subscription) tu product_groups de
    # man hinh Xuat kho phan loai theo CACH THEO DOI thuc te - khong con gioi
    # han cung theo 3 ma nhom co dinh A/B/C nua (moi nhom moi (D, E...) co
    # stock_mode='qty' hoac 'serial'/'cable' se tu dong xuat hien dung muc).
    cur.execute("""SELECT p.id, p.code, p.name, p.group_type, pg.stock_mode
        FROM products p LEFT JOIN product_groups pg ON p.group_type=pg.code
        WHERE p.active=1 ORDER BY p.group_type, p.name""")
    products = cur.fetchall()
    cur.execute("SELECT id, full_name FROM users WHERE active=1 ORDER BY full_name")
    technicians = cur.fetchall()
    # PO dang cho nhan hang (da xac nhan / nhan 1 phan) de lap phieu nhap theo PO
    open_pos = []
    if can_receive_po():
        q_po = """SELECT po.id, po.po_no, po.status, po.warehouse_id, s.name as supplier_name, w.name as warehouse_name,
            (SELECT COALESCE(SUM(quantity),0) FROM po_lines WHERE po_id=po.id) as total_ordered,
            (SELECT COALESCE(SUM(qty_received),0) FROM po_lines WHERE po_id=po.id) as total_received
            FROM purchase_orders po LEFT JOIN suppliers s ON po.supplier_id=s.id
            LEFT JOIN warehouses w ON po.warehouse_id=w.id
            WHERE EXISTS (SELECT 1 FROM goods_receipts gr WHERE gr.po_id=po.id
                AND (gr.movement_id IS NULL OR gr.movement_id=0))"""
        p_po = []
        if get_role() == 'warehouse_branch' and not procurement_role_ok():
            q_po += " AND po.warehouse_id=%s"; p_po.append(session.get('warehouse_id'))
        cur.execute(q_po + " ORDER BY po.created_at DESC", p_po)
        open_pos = cur.fetchall()
    cur.close(); c.close()
    return render("main.html", page="movements", rows=rows,
        warehouses=whs, my_warehouses=my_warehouses, suppliers=suppliers, products=products,
        technicians=technicians, svc_types=[], open_pos=open_pos, can_receive_po=can_receive_po(),
        mv_filter=mv_filter, mv_qs=__import__('urllib.parse').parse.urlencode({k: v for k, v in mv_filter.items() if v}), mv_total=mv_total, mv_page=mv_page, mv_pages=mv_pages,
        **base_ctx(), error=None)


MOVEMENT_STATUS_LABEL = {"confirmed":"Đã xác nhận","in_transit":"Đang chuyển - chờ nhận","cancelled":"Đã hủy","draft":"Nháp"}


@app.route("/wms/api/movements/export")
def api_export_movements():
    if not logged_in(): return jsonify({"ok":False}), 401
    if get_role() in ['technician','noc','rma','sales','sales_manager']: return jsonify({"ok":False}), 403
    c = get_db(); cur = c.cursor(dictionary=True)
    role = get_role()
    user_wh = session.get('warehouse_id')
    own = user_wh if (role in ['technician','noc','rma'] and user_wh) else None
    where_sql, wparams = movement_filters(request.args, own)   # xuat dung danh sach dang loc
    cur.execute("""SELECT sm.*, u.full_name as creator,
        fw.name as from_wh, tw.name as to_wh, cb.full_name as confirmer
        FROM stock_movements sm
        JOIN users u ON sm.created_by=u.id
        LEFT JOIN warehouses fw ON sm.from_warehouse_id=fw.id
        LEFT JOIN warehouses tw ON sm.to_warehouse_id=tw.id
        LEFT JOIN users cb ON sm.confirmed_by=cb.id""" + where_sql + " ORDER BY sm.created_at DESC", wparams)
    rows = cur.fetchall(); cur.close(); c.close()
    return export_xlsx_response("Phieu nhap xuat", [
        ("Số phiếu","doc_no"), ("Tham chiếu PO/WO","ref_doc"), ("Loại","type"),
        ("Từ kho","from_wh"), ("Đến kho","to_wh"),
        ("Trạng thái", lambda r: MOVEMENT_STATUS_LABEL.get(r.get("status"), r.get("status") or "")),
        ("Người tạo","creator"), ("Người xác nhận","confirmer"),
        ("Thời gian", lambda r: str(r.get("created_at") or "")),
    ], rows, "phieu_nhap_xuat.xlsx")


def _get_movement_detail(mov_id):
    """Lay day du 1 phieu nhap/xuat + tat ca dong chi tiet (serial/so
    luong/cap/thue bao), dung chung cho ca modal xem nhanh va trang in PDF."""
    c = get_db(); cur = c.cursor(dictionary=True)
    cur.execute("""SELECT sm.*, u.full_name as creator,
        fw.name as from_wh, tw.name as to_wh,
        fo.full_name as from_wh_owner, tou.full_name as to_wh_owner,
        cb.full_name as confirmer, s.name as supplier_name
        FROM stock_movements sm
        JOIN users u ON sm.created_by=u.id
        LEFT JOIN warehouses fw ON sm.from_warehouse_id=fw.id
        LEFT JOIN warehouses tw ON sm.to_warehouse_id=tw.id
        LEFT JOIN users fo ON fw.owner_user_id=fo.id
        LEFT JOIN users tou ON tw.owner_user_id=tou.id
        LEFT JOIN users cb ON sm.confirmed_by=cb.id
        LEFT JOIN suppliers s ON sm.supplier_id=s.id
        WHERE sm.id=%s""", (mov_id,))
    mov = cur.fetchone()
    if not mov:
        cur.close(); c.close()
        return None, None
    # Tham chieu PO/WO (ref_doc) cua phieu thuong la wo_code cua 1 WO ky
    # thuat - neu khop, lay them Ten KH + So HD lien quan de hien tren
    # phieu/danh sach xuat kho (truoc day hoan toan khong co 2 truong nay,
    # nguoi dung phai tu tra cuu rieng WO moi biet xuat cho khach nao/HD nao).
    mov["ref_customer_name"] = None
    mov["ref_contract_no"] = None
    mov["ref_technician"] = None
    if mov.get("ref_doc"):
        cur.execute("""SELECT wo.customer_name, ct.contract_no, tu.full_name as technician
            FROM work_orders wo
            LEFT JOIN crm_work_orders cw ON wo.crm_wo_id=cw.id
            LEFT JOIN contracts ct ON cw.contract_id=ct.id
            LEFT JOIN users tu ON wo.technician_user_id=tu.id
            WHERE wo.wo_code=%s LIMIT 1""", (mov["ref_doc"],))
        wo_ref = cur.fetchone()
        if wo_ref:
            mov["ref_customer_name"] = wo_ref["customer_name"]
            mov["ref_contract_no"] = wo_ref["contract_no"]
            mov["ref_technician"] = wo_ref["technician"]
    # Chung tu dinh kem (hoa don, phieu de nghi, anh chup...) - muc I.5: lien
    # ket phieu nhap-xuat da co qua "Phieu nhap goc"/ref_doc o tren, phan nay
    # la "cho phep dinh kem va tra cuu chung tu tuong ung" (xem hotfix60).
    cur.execute("""SELECT ma.id, ma.original_name, ma.file_path, ma.uploaded_at,
        u2.full_name as uploader
        FROM movement_attachments ma LEFT JOIN users u2 ON ma.uploaded_by=u2.id
        WHERE ma.movement_id=%s ORDER BY ma.id""", (mov_id,))
    mov["attachments"] = cur.fetchall()
    cur.execute("""SELECT ml.*, p.code as product_code, p.name as product_name, p.uom,
        si.serial, si.mac,
        cr.roll_code,
        isub.contract_no,
        (SELECT sm2.doc_no FROM movement_lines ml2
            JOIN stock_movements sm2 ON sm2.id=ml2.movement_id
            WHERE sm2.type='inbound' AND ml2.serial_item_id=ml.serial_item_id
            ORDER BY sm2.id DESC LIMIT 1) as inbound_doc_no,
        (SELECT sm3.ref_doc FROM movement_lines ml3
            JOIN stock_movements sm3 ON sm3.id=ml3.movement_id
            WHERE sm3.type='inbound' AND ml3.serial_item_id=ml.serial_item_id
            ORDER BY sm3.id DESC LIMIT 1) as inbound_ref_doc
        FROM movement_lines ml
        JOIN products p ON ml.product_id=p.id
        LEFT JOIN serial_items si ON ml.serial_item_id=si.id
        LEFT JOIN cable_rolls cr ON ml.cable_roll_id=cr.id
        LEFT JOIN input_subscriptions isub ON ml.subscription_id=isub.id
        WHERE ml.movement_id=%s
        ORDER BY ml.id""", (mov_id,))
    lines = cur.fetchall()
    cur.close(); c.close()
    # Chung tu goc tung dong: phieu NHAP -> chung tu tao ra phieu (so PO,
    # phieu de nghi...); phieu XUAT -> phieu nhap da dua serial do vao kho,
    # kem so PO cua phieu nhap do neu co.
    # Hang KHONG serial (so luong / cap): truoc day khong truy duoc -> cot
    # Chung tu goc de trong. Nay lay phieu NHAP gan nhat dua mat hang do vao
    # kho xuat (hoac kho cha cua no, neu hang duoc dieu chuyen xuong) tinh den
    # thoi diem lap phieu, kem so PO / chung tu cua phieu nhap do.
    src_cache = {}
    if mov.get("type") != "inbound":
        c2 = get_db(); cur2 = c2.cursor(dictionary=True)
        try:
            for l in lines:
                if l.get("inbound_doc_no") or l.get("serial_item_id"):
                    continue
                key = (l["product_id"], l.get("cable_roll_id"))
                if key in src_cache:
                    l["inbound_doc_no"], l["inbound_ref_doc"] = src_cache[key]; continue
                row = None
                if l.get("cable_roll_id"):
                    cur2.execute("""SELECT sm.doc_no, sm.ref_doc FROM movement_lines ml JOIN stock_movements sm ON sm.id=ml.movement_id
                        WHERE sm.type='inbound' AND ml.cable_roll_id=%s ORDER BY sm.id DESC LIMIT 1""", (l["cable_roll_id"],))
                    row = cur2.fetchone()
                if not row:
                    cur2.execute("""SELECT sm.doc_no, sm.ref_doc FROM movement_lines ml JOIN stock_movements sm ON sm.id=ml.movement_id
                        WHERE sm.type='inbound' AND ml.product_id=%s AND sm.status='confirmed' AND sm.created_at<=%s
                          AND (sm.to_warehouse_id=%s OR sm.to_warehouse_id=(SELECT parent_id FROM warehouses WHERE id=%s))
                        ORDER BY (sm.to_warehouse_id=%s) DESC, sm.id DESC LIMIT 1""",
                        (l["product_id"], mov["created_at"], mov.get("from_warehouse_id"), mov.get("from_warehouse_id"), mov.get("from_warehouse_id")))
                    row = cur2.fetchone()
                if not row:
                    cur2.execute("""SELECT sm.doc_no, sm.ref_doc FROM movement_lines ml JOIN stock_movements sm ON sm.id=ml.movement_id
                        WHERE sm.type='inbound' AND ml.product_id=%s AND sm.created_at<=%s ORDER BY sm.id DESC LIMIT 1""",
                        (l["product_id"], mov["created_at"]))
                    row = cur2.fetchone()
                src_cache[key] = (row["doc_no"], row["ref_doc"]) if row else (None, None)
                l["inbound_doc_no"], l["inbound_ref_doc"] = src_cache[key]
        except Exception as e:
            app.logger.warning("source_doc lookup: %s", e)
        finally:
            cur2.close(); c2.close()
    for l in lines:
        if mov.get("type") == "inbound":
            l["source_doc"] = mov.get("ref_doc") or ""
        elif l.get("inbound_doc_no"):
            l["source_doc"] = l["inbound_doc_no"] + ((" / " + l["inbound_ref_doc"]) if l.get("inbound_ref_doc") else "")
        else:
            l["source_doc"] = ""
    # Ten in san tren o ky (de trong neu khong xac dinh duoc -> ky tay):
    t = mov.get("type")
    same = lambda a, b: a and b and a == b
    if t == "inbound":
        mov["sign_deliver"] = ""                                   # Nguoi giao hang (NCC/nguoi mang hang den)
        mov["sign_keeper"] = mov.get("to_wh_owner") or mov.get("confirmer") or ""   # Thu kho nhan
    else:
        mov["sign_keeper"] = mov.get("from_wh_owner") or mov.get("creator") or ""   # Thu kho xuat
        if mov.get("to_warehouse_id"):
            # Dieu chuyen: nguoi nhan = nguoi phu trach kho dich; neu khong co
            # thi nguoi bam "Chap nhan" o kho dich (khac nguoi lap phieu).
            rcv = mov.get("to_wh_owner")
            if not rcv and mov.get("confirmer") and not same(mov.get("confirmer"), mov.get("creator")) and mov.get("status") == "confirmed":
                rcv = mov.get("confirmer")
        else:
            rcv = mov.get("ref_technician")                        # xuat cho WO -> KTV nhan
        mov["sign_receiver"] = rcv or ""
    return mov, lines

@app.route("/wms/api/movements/<int:mov_id>")
def api_movement_detail(mov_id):
    if not logged_in(): return jsonify({"ok":False}), 401
    role = get_role()
    user_wh = session.get('warehouse_id')
    mov, lines = _get_movement_detail(mov_id)
    if not mov:
        return jsonify({"ok":False,"error":"Không tìm thấy phiếu"}), 404
    if role in ['technician','noc','rma'] and user_wh:
        if mov["from_warehouse_id"] != user_wh and mov["to_warehouse_id"] != user_wh:
            return jsonify({"ok":False,"error":"Không có quyền xem phiếu này"}), 403
    _dd = mov.pop("draft_data", None)
    if _dd and mov.get("status") == "draft":
        # Phieu nhap chua ghi kho: hien noi dung dang soan tu ban luu nhap (lwt/wms/movement_drafts.py)
        try:
            _ls = (json.loads(_dd) or {}).get("lines") or []
        except ValueError:
            _ls = []
        for l in _ls:
            sers = [x.get("serial") for x in (l.get("serials") or []) if isinstance(x, dict)] or ([l["_serial"]] if l.get("_serial") else [])
            lines.append({"product_code": "Nháp", "product_name": l.get("product_name") or l.get("_pname") or f"SP #{l.get('product_id')}",
                          "serial": ", ".join(sers) if sers else None, "length_used": l.get("length"),
                          "contract_no": l.get("_contract") or l.get("contract_no"), "lot_no": l.get("lot_no"),
                          "quantity": len(sers) if sers else (l.get("quantity") or 1), "uom": "", "source_doc": "(nháp)", "draft": True})
    return jsonify({"ok":True, "movement": mov, "lines": lines})

@app.route("/wms/movements/<int:mov_id>/print")
def print_movement(mov_id):
    """Trang in/PDF rieng cho 1 phieu nhap/xuat - khong bao boc trong layout
    sidebar chinh, toi gian de in ra giay A4 hoac Luu thanh PDF (Ctrl+P)."""
    if not logged_in(): return redirect("/wms/login")
    role = get_role()
    user_wh = session.get('warehouse_id')
    mov, lines = _get_movement_detail(mov_id)
    if not mov:
        return "Không tìm thấy phiếu", 404
    if role in ['technician','noc','rma'] and user_wh:
        if mov["from_warehouse_id"] != user_wh and mov["to_warehouse_id"] != user_wh:
            return "Không có quyền xem phiếu này", 403
    return render("main.html", page="movement_print", mov=mov, lines=lines, **base_ctx())

@app.route("/wms/movements/<int:mov_id>/export.xlsx")
def export_movement_xlsx(mov_id):
    """Xuat 1 phieu nhap/xuat kho ra Excel - cung bo cuc voi ban in PDF (tieu
    de, thong tin 2 cot, bang hang hoa co vien, dong tong, o ky), dat san
    khổ A4 dung, vua 1 trang ngang de in thang tu Excel."""
    if not logged_in(): return redirect("/wms/login")
    role = get_role()
    user_wh = session.get('warehouse_id')
    mov, lines = _get_movement_detail(mov_id)
    if not mov:
        return "Không tìm thấy phiếu", 404
    if role in ['technician','noc','rma'] and user_wh:
        if mov["from_warehouse_id"] != user_wh and mov["to_warehouse_id"] != user_wh:
            return "Không có quyền xem phiếu này", 403
    import openpyxl, io
    from openpyxl.styles import Font, Alignment, Border, Side, PatternFill
    from flask import send_file
    t = mov.get("type")
    title = ("PHIẾU NHẬP KHO" if t == "inbound" else
             "PHIẾU XUẤT KHO KIÊM ĐIỀU CHUYỂN" if t == "outbound" and mov.get("to_warehouse_id") else
             "PHIẾU XUẤT KHO" if t == "outbound" else
             "PHIẾU THU HỒI THIẾT BỊ" if t == "recovery" else "PHIẾU KHO")
    st_vn = {"confirmed": "Đã xác nhận", "in_transit": "Đang chuyển – chờ nhận", "cancelled": "Đã hủy"}
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = (mov["doc_no"] or "Phieu")[:31]
    widths = {"A": 6, "B": 14, "C": 38, "D": 8, "E": 30, "F": 12, "G": 18}
    for k, v in widths.items(): ws.column_dimensions[k].width = v
    thin = Side(style="thin", color="444444"); box = Border(left=thin, right=thin, top=thin, bottom=thin)
    bold = Font(bold=True); center = Alignment(horizontal="center", vertical="center", wrap_text=True)
    wrap = Alignment(vertical="top", wrap_text=True)
    def dt(v):
        if not v: return ""
        return v.strftime("%d/%m/%Y %H:%M") if hasattr(v, "strftime") else str(v)
    ws["A1"] = "LEWUTECH"; ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = "Hệ thống quản lý kho vật tư"; ws["A2"].font = Font(size=9, color="555555")
    ws["F1"] = "Số phiếu:"; ws["G1"] = mov["doc_no"]; ws["G1"].font = bold
    ws["F2"] = "Ngày lập:"; ws["G2"] = dt(mov.get("created_at"))
    ws["F3"] = "Trạng thái:"; ws["G3"] = st_vn.get(mov.get("status"), mov.get("status") or "")
    for cell in ("F1", "F2", "F3"): ws[cell].alignment = Alignment(horizontal="right")
    ws.merge_cells("A5:G5"); ws["A5"] = title; ws["A5"].font = Font(bold=True, size=16); ws["A5"].alignment = center
    r = 6
    if mov.get("ref_doc"):
        ws.merge_cells(f"A{r}:G{r}"); ws[f"A{r}"] = "Theo chứng từ: " + mov["ref_doc"]
        ws[f"A{r}"].alignment = center; ws[f"A{r}"].font = Font(italic=True, size=10); r += 1
    r += 1
    info = [("Từ kho:", mov.get("from_wh") or "—", "Đến kho:", mov.get("to_wh") or "—"),
            ("Nhà cung cấp:", mov.get("supplier_name") or "—", "Tham chiếu:", mov.get("ref_doc") or "—")]
    if mov.get("ref_customer_name") or mov.get("ref_contract_no"):
        info.append(("Khách hàng:", mov.get("ref_customer_name") or "—", "Số hợp đồng:", mov.get("ref_contract_no") or "—"))
    info.append(("Người lập:", mov.get("creator") or "—", "Người xác nhận:",
                 (mov.get("confirmer") or ("Chờ bên nhận xác nhận" if mov.get("status") == "in_transit" else "—"))
                 + ((" – " + dt(mov.get("confirmed_at"))) if mov.get("confirmed_at") else "")))
    for a, b, c2, d2 in info:
        ws[f"A{r}"] = a; ws.merge_cells(f"A{r}:B{r}"); ws[f"A{r}"].font = bold; ws[f"A{r}"].alignment = Alignment(vertical="top")
        ws[f"C{r}"] = b; ws[f"C{r}"].alignment = wrap
        ws[f"D{r}"] = c2; ws.merge_cells(f"D{r}:E{r}"); ws[f"D{r}"].font = bold; ws[f"D{r}"].alignment = Alignment(horizontal="right", vertical="top")
        ws[f"F{r}"] = d2; ws.merge_cells(f"F{r}:G{r}"); ws[f"F{r}"].alignment = wrap
        r += 1
    if mov.get("notes"):
        ws[f"A{r}"] = "Ghi chú:"; ws.merge_cells(f"A{r}:B{r}"); ws[f"A{r}"].font = bold; ws[f"A{r}"].alignment = Alignment(vertical="top")
        ws[f"C{r}"] = mov["notes"]; ws.merge_cells(f"C{r}:G{r}"); ws[f"C{r}"].alignment = wrap; r += 1
    r += 1
    head = ["STT", "Mã hàng", "Tên hàng hóa", "ĐVT", "Serial / Lô / Cuộn", "Số lượng", "Chứng từ gốc"]
    fill = PatternFill("solid", fgColor="EEEEEE")
    for i, h in enumerate(head):
        cell = ws.cell(row=r, column=i + 1, value=h); cell.font = bold; cell.alignment = center; cell.border = box; cell.fill = fill
    first = r + 1; r += 1
    total = 0.0; meters = 0.0
    for idx, l in enumerate(lines or [], 1):
        if l.get("serial"):
            detail = "SN: " + l["serial"] + (("\nMAC: " + l["mac"]) if l.get("mac") else ""); qty = 1; unit = l.get("uom") or ""; total += 1
        elif l.get("length_used"):
            detail = "Cuộn: " + (l.get("roll_code") or ""); qty = float(l["length_used"]); unit = "m"; meters += qty
        else:
            detail = ("Lô: " + l["lot_no"]) if l.get("lot_no") else ("HĐ thuê bao: " + l["contract_no"]) if l.get("contract_no") else "—"
            qty = float(l.get("quantity") or 0); unit = l.get("uom") or ""; total += qty
        vals = [idx, l.get("product_code"), l.get("product_name"), unit, detail, qty, l.get("source_doc") or "—"]
        for i, v in enumerate(vals):
            cell = ws.cell(row=r, column=i + 1, value=v); cell.border = box
            cell.alignment = Alignment(horizontal="center", vertical="top") if i in (0, 3) else (Alignment(horizontal="right", vertical="top") if i == 5 else wrap)
            if i == 5: cell.number_format = '#,##0.###'
        r += 1
    if not lines:
        ws.merge_cells(f"A{r}:G{r}"); ws[f"A{r}"] = "Không có dòng chi tiết"; ws[f"A{r}"].alignment = center; r += 1
    else:
        ws.merge_cells(f"A{r}:E{r}"); ws[f"A{r}"] = f"Cộng: {len(lines)} dòng"
        ws[f"A{r}"].alignment = Alignment(horizontal="right"); ws[f"A{r}"].font = bold
        tot = (f"{total:,.3f}".rstrip("0").rstrip(".").replace(",", ".") if total else "") + \
              ((" + " if total else "") + f"{meters:,.1f}".rstrip("0").rstrip(".").replace(",", ".") + " m" if meters else "")
        ws[f"F{r}"] = tot; ws[f"F{r}"].alignment = Alignment(horizontal="right"); ws[f"F{r}"].font = bold
        for col in "ABCDEFG": ws[f"{col}{r}"].border = box; ws[f"{col}{r}"].fill = PatternFill("solid", fgColor="FAFAFA")
        r += 1
    r += 1
    ws.merge_cells(f"E{r}:G{r}"); ws[f"E{r}"] = "Ngày ..... tháng ..... năm .........."
    ws[f"E{r}"].alignment = Alignment(horizontal="right"); ws[f"E{r}"].font = Font(italic=True, size=10)
    r += 2
    if t == "inbound":
        signs = [("A", "B", "Người lập phiếu", mov.get("creator") or ""),
                 ("C", "C", "Người giao hàng", mov.get("sign_deliver") or ""),
                 ("D", "E", "Thủ kho", mov.get("sign_keeper") or ""),
                 ("F", "G", "Phụ trách bộ phận", "")]
    else:
        signs = [("A", "B", "Người lập phiếu", mov.get("creator") or ""),
                 ("C", "C", "Thủ kho xuất", mov.get("sign_keeper") or ""),
                 ("D", "E", "Người nhận hàng", mov.get("sign_receiver") or ""),
                 ("F", "G", "Phụ trách bộ phận", "")]
    for c1, c2, lb, name in signs:
        for rr, val, font in ((r, lb, bold), (r + 1, "(Ký, ghi rõ họ tên)", Font(italic=True, size=9, color="555555")), (r + 6, name, bold)):
            if c1 != c2: ws.merge_cells(f"{c1}{rr}:{c2}{rr}")
            ws[f"{c1}{rr}"] = val; ws[f"{c1}{rr}"].font = font; ws[f"{c1}{rr}"].alignment = Alignment(horizontal="center", vertical="top", wrap_text=True)
        ws.row_dimensions[r + 6].height = 30
    ws.page_setup.orientation = "portrait"; ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth = 1; ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_options.horizontalCentered = True
    ws.page_margins.left = ws.page_margins.right = 0.4
    ws.print_title_rows = f"{first-1}:{first-1}"
    buf = io.BytesIO(); wb.save(buf); buf.seek(0)
    log_action(f"Xuất Excel phiếu {mov['doc_no']}", "stock_movements", mov_id)
    return send_file(buf, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True, download_name=f"{mov['doc_no']}.xlsx")

# ── Sua so luong 1 dong phieu nhap/xuat da lap ──────────────────────────
# Dung de sua phieu nhap nham (vd 0.09 "Cai"). Tu dong dieu chinh ton kho
# nguon / dich theo chenh lech, ghi nhat ky. Chi hang theo so luong (khong
# serial, khong cuon cap, khong thue bao).
LINE_FIX_ROLES = ['admin', 'director', 'warehouse_central']

def _sb_adjust(cur, product_id, warehouse_id, lot_no, delta):
    """Cong/tru ton 1 mat hang tai 1 kho (uu tien dung lo)."""
    if not warehouse_id or not delta:
        return
    cur.execute("""UPDATE stock_balance SET quantity=quantity+%s
        WHERE product_id=%s AND warehouse_id=%s AND COALESCE(lot_no,'')=%s LIMIT 1""",
        (delta, product_id, warehouse_id, lot_no or ""))
    if cur.rowcount:
        return
    cur.execute("UPDATE stock_balance SET quantity=quantity+%s WHERE product_id=%s AND warehouse_id=%s LIMIT 1",
        (delta, product_id, warehouse_id))
    if not cur.rowcount:
        cur.execute("INSERT INTO stock_balance (product_id,warehouse_id,lot_no,quantity) VALUES (%s,%s,%s,%s)",
            (product_id, warehouse_id, lot_no or "", delta))

@app.route("/wms/api/movement-lines/<int:lid>/quantity", methods=["PUT"])
def api_fix_movement_line_qty(lid):
    if not logged_in(): return jsonify({"ok":False,"error":"Unauthorized"}), 401
    if is_readonly() or get_role() not in LINE_FIX_ROLES:
        return jsonify({"ok":False,"error":"Chỉ Admin / Ban Giám đốc / Thủ kho tổng được sửa số lượng phiếu đã lập"}), 403
    d = request.json or {}
    reason = (d.get("reason") or "").strip()
    try:
        new_q = float(d.get("quantity"))
    except (TypeError, ValueError):
        return jsonify({"ok":False,"error":"Số lượng không hợp lệ"})
    if new_q <= 0:
        return jsonify({"ok":False,"error":"Số lượng phải lớn hơn 0"})
    if not reason:
        return jsonify({"ok":False,"error":"Nhập lý do sửa"})
    c = get_db(); cur = c.cursor(dictionary=True)
    try:
        cur.execute("""SELECT ml.*, sm.type, sm.status, sm.doc_no, sm.from_warehouse_id, sm.to_warehouse_id
            FROM movement_lines ml JOIN stock_movements sm ON sm.id=ml.movement_id WHERE ml.id=%s FOR UPDATE""", (lid,))
        l = cur.fetchone()
        if not l:
            return jsonify({"ok":False,"error":"Không tìm thấy dòng phiếu"})
        if l.get("serial_item_id") or l.get("cable_roll_id") or l.get("subscription_id"):
            return jsonify({"ok":False,"error":"Dòng serial / cuộn cáp / thuê bao không sửa số lượng ở đây"})
        if l["type"] not in ("inbound", "outbound", "transfer") or l["status"] in ("rejected", "cancelled"):
            return jsonify({"ok":False,"error":"Loại / trạng thái phiếu này không sửa số lượng được"})
        qe = qty_unit_error(cur, l["product_id"], new_q)
        if qe: return jsonify({"ok":False,"error":qe})
        old_q = float(l["quantity"] or 0)
        delta = new_q - old_q
        if abs(delta) < 1e-9:
            return jsonify({"ok":True,"message":"Số lượng không đổi"})
        lot = l.get("lot_no") or ""
        if l["type"] == "inbound":
            if l["status"] == "confirmed":
                if delta < 0:
                    cur.execute("SELECT COALESCE(SUM(quantity),0) q FROM stock_balance WHERE product_id=%s AND warehouse_id=%s",
                        (l["product_id"], l["to_warehouse_id"]))
                    if float(cur.fetchone()["q"]) + delta < -1e-9:
                        return jsonify({"ok":False,"error":"Tồn kho nhận không đủ để giảm số lượng nhập"})
                _sb_adjust(cur, l["product_id"], l["to_warehouse_id"], lot, delta)
        else:
            if delta > 0:
                cur.execute("SELECT COALESCE(SUM(quantity),0) q FROM stock_balance WHERE product_id=%s AND warehouse_id=%s",
                    (l["product_id"], l["from_warehouse_id"]))
                if float(cur.fetchone()["q"]) < delta - 1e-9:
                    return jsonify({"ok":False,"error":"Kho xuất không đủ tồn để tăng số lượng"})
            _sb_adjust(cur, l["product_id"], l["from_warehouse_id"], lot, -delta)
            if l["to_warehouse_id"] and l["status"] == "confirmed":
                _sb_adjust(cur, l["product_id"], l["to_warehouse_id"], lot, delta)
        cur.execute("UPDATE movement_lines SET quantity=%s WHERE id=%s", (new_q, lid))
        c.commit()
    except Exception as e:
        c.rollback()
        return jsonify({"ok":False,"error":str(e)})
    finally:
        cur.close(); c.close()
    log_action(f"Sửa SL dòng phiếu {l['doc_no']}: {old_q:g} → {new_q:g} ({reason})", "movement_lines", lid)
    return jsonify({"ok":True,"old":old_q,"new":new_q})

@app.route("/wms/api/movements/<int:mov_id>/attachments", methods=["POST"])
def api_upload_movement_attachment(mov_id):
    """Dinh kem 1 chung tu (PDF/anh) vao phieu nhap/xuat - muc I.5. Luu file
    vao ATTACH_DIR/<mov_id>/, ghi duong dan tuong doi vao movement_attachments
    de tra cuu lai qua modal xem nhanh / trang in."""
    if not logged_in(): return jsonify({"ok":False}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    f = request.files.get("file")
    if not f or not f.filename:
        return jsonify({"ok":False,"error":"Vui lòng chọn file"})
    ext = os.path.splitext(f.filename)[1].lower()
    if ext not in ALLOWED_ATTACH_EXT:
        return jsonify({"ok":False,"error":"Chỉ nhận file PDF, JPG, PNG hoặc WEBP"})
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("SELECT id FROM stock_movements WHERE id=%s", (mov_id,))
        if not cur.fetchone():
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Không tìm thấy phiếu"})
        mov_dir = os.path.join(ATTACH_DIR, str(mov_id))
        os.makedirs(mov_dir, exist_ok=True)
        safe_name = secure_filename(f.filename) or ("chungtu" + ext)
        stored_name = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_") + safe_name
        f.save(os.path.join(mov_dir, stored_name))
        rel_path = str(mov_id) + "/" + stored_name
        cur2 = c.cursor()
        cur2.execute("""INSERT INTO movement_attachments (movement_id,file_path,original_name,uploaded_by)
            VALUES (%s,%s,%s,%s)""", (mov_id, rel_path, f.filename, session["user_id"]))
        c.commit(); cur.close(); cur2.close(); c.close()
        log_action(f"Đính kèm chứng từ cho phiếu #{mov_id}: {f.filename}", "stock_movements", mov_id)
        return jsonify({"ok":True})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/uploads/movements/<int:mov_id>/<path:fname>")
def download_movement_attachment(mov_id, fname):
    """Tra ve dung 1 file chung tu da dinh kem - chi can dang nhap (khong
    phan biet role, giong cac trang xem phieu khac), chong duoc path
    traversal bang secure_filename (fname phai KHOP NGUYEN sau khi loc)."""
    if not logged_in(): return "Unauthorized", 401
    safe_fname = secure_filename(fname)
    if safe_fname != fname:
        return "Not found", 404
    full_path = os.path.join(ATTACH_DIR, str(mov_id), safe_fname)
    if not os.path.isfile(full_path):
        return "Not found", 404
    return send_file(full_path)

# ── WORK ORDERS ───────────────────────────────────────

@app.route("/wms/workorders")
def workorders():
    if not logged_in(): return redirect("/wms/login")
    if get_role() in ['sales','sales_manager']: return redirect("/crm/dashboard")
    status = request.args.get("status","")
    mine = request.args.get("mine","")
    c = get_db(); cur = c.cursor(dictionary=True)
    q = """SELECT wo.*, st.name as service_name, st.code as service_type_code,
        u.full_name as technician_name,
        cw.sla_deadline as crm_sla_deadline, cw.service_type as crm_service_type
        FROM work_orders wo
        JOIN service_types st ON wo.service_type_id=st.id
        LEFT JOIN users u ON wo.technician_user_id=u.id
        LEFT JOIN crm_work_orders cw ON wo.crm_wo_id=cw.id
        WHERE 1=1"""
    params = []
    if status == "happy_call": q += " AND wo.happy_call_status='pending'"
    elif status == "closed": q += " AND wo.closed_at IS NOT NULL"
    elif status: q += " AND wo.status=%s"; params.append(status)
    if mine == "1": q += " AND wo.technician_user_id=%s"; params.append(session["user_id"])
    q += " ORDER BY wo.created_at DESC LIMIT 100"
    cur.execute(q, params)
    rows = cur.fetchall()
    # So dem tung trang thai cho thanh tab loc (UX 12/2026)
    cq = """SELECT wo.status, COUNT(*) AS n, SUM(wo.happy_call_status='pending') AS hc,
        SUM(wo.closed_at IS NOT NULL) AS cl FROM work_orders wo WHERE 1=1"""
    cp = []
    if mine == "1": cq += " AND wo.technician_user_id=%s"; cp.append(session["user_id"])
    cur.execute(cq + " GROUP BY wo.status", cp)
    st_counts = {"": 0, "happy_call": 0, "closed": 0}
    for r in cur.fetchall():
        st_counts[r["status"]] = int(r["n"] or 0)
        st_counts[""] += int(r["n"] or 0)
        st_counts["happy_call"] += int(r["hc"] or 0)
        st_counts["closed"] += int(r["cl"] or 0)
    # Han hoan thanh hieu luc de hien canh bao qua han o bang danh sach
    # (bullet "Cac WO ... khi qua han se tu dong to do de canh bao" -
    # truoc day bang danh sach WO ky thuat KHONG CO cot han/SLA nao ca).
    for r in rows:
        r["effective_deadline"] = _wo_effective_deadline(r)
    cur.execute("SELECT id, code, name FROM service_types WHERE active=1")
    svc_types = cur.fetchall()
    cur.execute("SELECT id, full_name FROM users WHERE role='technician' AND active=1")
    technicians = cur.fetchall()
    cur.execute("""SELECT w.id, w.wo_code, w.service_type, w.install_address, cu.name AS customer_name,
        (SELECT phone FROM contacts WHERE customer_id=cu.id AND is_primary=1 LIMIT 1) AS customer_phone
        FROM crm_work_orders w
        JOIN customers cu ON w.customer_id=cu.id
        WHERE w.id NOT IN (SELECT crm_wo_id FROM work_orders WHERE crm_wo_id IS NOT NULL)
        ORDER BY w.created_at DESC LIMIT 200""")
    crm_wos = cur.fetchall()
    cur.execute("""SELECT p.id, p.code, p.name, p.group_type,
        COALESCE(pg.stock_mode, CASE p.group_type WHEN 'A' THEN 'serial' WHEN 'C' THEN 'cable' ELSE 'qty' END) AS stock_mode
        FROM products p LEFT JOIN product_groups pg ON p.group_type=pg.code WHERE p.active=1 ORDER BY p.group_type, p.name""")
    all_products = cur.fetchall()
    cur.close(); c.close()
    return render("main.html", page="workorders", rows=rows,
        svc_types=svc_types, technicians=technicians, crm_wos=crm_wos,
        all_products=all_products, sel_status=status, sel_mine=mine, st_counts=st_counts, **base_ctx(), error=None)

def _wo_effective_deadline(wo):
    """Han hoan thanh hieu luc cua 1 WO ky thuat: uu tien han da doi rieng
    (work_orders.sla_deadline), neu chua doi thi lay theo han cua WO kinh doanh lien ket."""
    return wo.get("sla_deadline") or wo.get("crm_sla_deadline")

@app.route("/wms/workorders/<int:wo_id>")
def wo_detail(wo_id):
    if not logged_in(): return redirect("/wms/login")
    if get_role() in ['sales','sales_manager']: return redirect("/crm/dashboard")
    c = get_db(); cur = c.cursor(dictionary=True)
    cur.execute("""SELECT wo.*, st.name as service_name, st.code as service_type_code,
        u.full_name as technician_name,
        u.warehouse_id as technician_warehouse_id,
        cw.id as crm_wo_id_full, cw.wo_code as crm_wo_code, cw.sla_deadline as crm_sla_deadline,
        cw.status as crm_wo_status, cw.service_type as crm_service_type,
        cw.customer_id as crm_customer_id, (SELECT tk.customer_id FROM tickets tk WHERE tk.id=wo.ticket_id) AS ticket_customer_id
        FROM work_orders wo
        JOIN service_types st ON wo.service_type_id=st.id
        LEFT JOIN users u ON wo.technician_user_id=u.id
        LEFT JOIN crm_work_orders cw ON wo.crm_wo_id=cw.id
        WHERE wo.id=%s""", (wo_id,))
    wo = cur.fetchone()
    if not wo:
        cur.close(); c.close()
        return redirect("/wms/workorders")
    wo["effective_deadline"] = _wo_effective_deadline(wo)
    wo["is_survey"] = (wo.get("service_type_code") == "khaosat")
    # WO su co (tu ticket): hoan tat bang form rieng (ket qua + thay thiet bi / RMA)
    wo["is_incident"] = (wo.get("service_type_code") == "suco") or bool(wo.get("ticket_id"))
    wo["happy_calls"] = happy_call_history(cur, wo_id) if wo.get("happy_call_status") else []
    wo["sr"] = wo_stock_requests(cur, wo)
    wo["can_happy_call"] = (wo.get("happy_call_status") == "pending" and can_happy_call() and not is_readonly()
                            and wo.get("technician_user_id") != session.get("user_id"))
    if wo.get("ticket_id"):
        cur.execute("SELECT id, ticket_no, title, priority, status FROM tickets WHERE id=%s", (wo["ticket_id"],))
        wo["ticket"] = cur.fetchone()

    # hotfix75: anh/bien ban dinh kem cho WO nay - 'photo'/'handover' dung
    # cho nghiem thu dich vu thuong (bat buoc truoc khi Nghiem thu), rieng
    # 'survey_photo' dung cho WO Khao sat (bat buoc truoc khi Tra ket qua
    # khao sat). Xem api_upload_wo_attachment()/api_complete_wo()/
    # api_submit_survey_result() ben duoi.
    cur.execute("""SELECT a.*, u2.full_name as uploader
        FROM wo_attachments a LEFT JOIN users u2 ON a.uploaded_by=u2.id
        WHERE a.wo_id=%s ORDER BY a.id""", (wo_id,))
    wo_attachments = cur.fetchall()

    # hotfix83: lich su day du cac lan doi hen (khong chi lan gan nhat nua -
    # anh Joshua yeu cau "Các ghi chú về dời/ tích hẹn phải được thể hiện
    # rõ ràng thời gian, lý do tích/ dời hẹn"). Bang wo_reschedules moi,
    # ghi 1 dong moi lan goi api_reschedule_wo() thanh cong - xem ham do.
    cur.execute("""SELECT r.*, u3.full_name as rescheduled_by_name
        FROM wo_reschedules r LEFT JOIN users u3 ON r.rescheduled_by=u3.id
        WHERE r.wo_id=%s ORDER BY r.rescheduled_at DESC""", (wo_id,))
    wo["reschedule_history"] = cur.fetchall()

    cur.execute("""SELECT wm.*, p.name as product_name, p.code as product_code,
        p.group_type, p.uom
        FROM wo_materials wm JOIN products p ON wm.product_id=p.id
        WHERE wm.wo_id=%s ORDER BY wm.id""", (wo_id,))
    materials = cur.fetchall()
    for m in materials:
        cur.execute("""SELECT wms.id, si.serial, si.mac FROM wo_material_serials wms
            JOIN serial_items si ON wms.serial_item_id=si.id
            WHERE wms.wo_material_id=%s""", (m["id"],))
        m["serials"] = cur.fetchall()

    # group_type + stock_mode: hop Nghiem thu can biet dong nao la thiet bi serial (chon serial thuc te) / cap (so met)
    cur.execute("""SELECT p.id, p.code, p.name, p.group_type,
        COALESCE(pg.stock_mode, CASE p.group_type WHEN 'A' THEN 'serial' WHEN 'C' THEN 'cable' ELSE 'qty' END) AS stock_mode
        FROM products p LEFT JOIN product_groups pg ON p.group_type=pg.code WHERE p.active=1 ORDER BY p.group_type, p.name""")
    all_products = cur.fetchall()
    cur.execute("SELECT id, full_name FROM users WHERE role='technician' AND active=1 ORDER BY full_name")
    technicians = cur.fetchall()
    cur.close(); c.close()
    return render("main.html", page="wo_detail", wo=wo, materials=materials,
        all_products=all_products, technicians=technicians, wo_attachments=wo_attachments,
        **base_ctx(), error=None)


WO_ATTACHMENT_KINDS = ('photo', 'handover', 'survey_photo')


@app.route("/wms/api/workorders/<int:wo_id>/attachments", methods=["POST"])
def api_upload_wo_attachment(wo_id):
    """Dinh kem anh hien truong ('photo')/Bien ban ban giao ('handover') cho
    WO dich vu thuong, hoac anh hien truong khao sat ('survey_photo') cho WO
    Khao sat - anh Joshua yeu cau: "Kỹ thuật khi nghiệm thu dịch vụ, bắt buộc
    phải Upload hình ảnh, Biên bản bàn giao thiết bị, dịch vụ... mới có thể
    hoàn thành WO". Luu file vao WO_ATTACH_DIR/<wo_id>/, ghi vao bang moi
    wo_attachments - dung LAI dung pattern movement_attachments/hotfix60."""
    if not logged_in(): return jsonify({"ok":False}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    kind = request.form.get("kind", "photo")
    if kind not in WO_ATTACHMENT_KINDS:
        return jsonify({"ok":False,"error":"Loại tệp không hợp lệ"})
    f = request.files.get("file")
    if not f or not f.filename:
        return jsonify({"ok":False,"error":"Vui lòng chọn file"})
    ext = os.path.splitext(f.filename)[1].lower()
    if ext not in ALLOWED_ATTACH_EXT:
        return jsonify({"ok":False,"error":"Chỉ nhận file PDF, JPG, PNG hoặc WEBP"})
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("SELECT id, status FROM work_orders WHERE id=%s", (wo_id,))
        wo = cur.fetchone()
        if not wo:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Không tìm thấy WO"})
        if wo["status"] in ("completed", "cancelled"):
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"WO đã hoàn thành/hủy, không thể đính kèm thêm"})
        wo_dir = os.path.join(WO_ATTACH_DIR, str(wo_id))
        os.makedirs(wo_dir, exist_ok=True)
        safe_name = secure_filename(f.filename) or ("tep" + ext)
        stored_name = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_") + safe_name
        f.save(os.path.join(wo_dir, stored_name))
        rel_path = str(wo_id) + "/" + stored_name
        cur2 = c.cursor()
        cur2.execute("""INSERT INTO wo_attachments (wo_id,kind,file_path,original_name,uploaded_by)
            VALUES (%s,%s,%s,%s,%s)""", (wo_id, kind, rel_path, f.filename, session["user_id"]))
        c.commit(); cur.close(); cur2.close(); c.close()
        log_action(f"Đính kèm ({kind}) cho WO #{wo_id}: {f.filename}", "work_orders", wo_id)
        return jsonify({"ok":True})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})


@app.route("/wms/uploads/workorders/<int:wo_id>/<path:fname>")
def download_wo_attachment(wo_id, fname):
    """Tra ve dung 1 file da dinh kem cho WO - chong path traversal bang
    secure_filename (fname phai KHOP NGUYEN sau khi loc), giong
    download_movement_attachment()."""
    if not logged_in(): return "Unauthorized", 401
    safe_fname = secure_filename(fname)
    if safe_fname != fname:
        return "Not found", 404
    full_path = os.path.join(WO_ATTACH_DIR, str(wo_id), safe_fname)
    if not os.path.isfile(full_path):
        return "Not found", 404
    return send_file(full_path)


@app.route("/wms/api/workorders/attachments/<int:att_id>", methods=["DELETE"])
def api_del_wo_attachment(att_id):
    """Cho xoa 1 tep da dinh kem NEU WO chua hoan thanh/huy (de KTV sua lai
    neu upload nham truoc khi Nghiem thu/Tra ket qua khao sat)."""
    if not logged_in(): return jsonify({"ok":False}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("""SELECT a.file_path, w.status as wo_status FROM wo_attachments a
            JOIN work_orders w ON a.wo_id=w.id WHERE a.id=%s""", (att_id,))
        att = cur.fetchone()
        if not att:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Không tìm thấy tệp"})
        if att["wo_status"] in ("completed", "cancelled"):
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"WO đã hoàn thành/hủy, không thể xóa tệp"})
        full_path = os.path.join(WO_ATTACH_DIR, att["file_path"])
        cur2 = c.cursor()
        cur2.execute("DELETE FROM wo_attachments WHERE id=%s", (att_id,))
        c.commit(); cur.close(); cur2.close(); c.close()
        try:
            os.remove(full_path)
        except Exception:
            pass
        return jsonify({"ok":True})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})


@app.route("/wms/api/workorders/<int:wo_id>/survey-result", methods=["POST"])
def api_submit_survey_result(wo_id):
    """Tra ket qua Khao sat (WO co service_types.code='khaosat') - KHONG di
    qua luong khai bao vat tu/thiet bi nhu api_complete_wo() (khao sat khong
    dung vat tu) - chi can ghi nhan Dat/Khong dat + ghi chu + bat buoc it
    nhat 1 anh hien truong ('survey_photo') da duoc dinh kem truoc do."""
    if not logged_in(): return jsonify({"ok":False}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    d = request.json or {}
    result = d.get("result")
    note = (d.get("note") or "").strip()
    if result not in ("pass", "fail"):
        return jsonify({"ok":False,"error":"Vui lòng chọn kết quả khảo sát (Đạt/Không đạt)"})
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("""SELECT wo.status, wo.technician_user_id, wo.crm_wo_id, st.code as svc_code
            FROM work_orders wo JOIN service_types st ON wo.service_type_id=st.id
            WHERE wo.id=%s""", (wo_id,))
        row = cur.fetchone()
        if not row:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Không tìm thấy WO"})
        if row["svc_code"] != "khaosat":
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"WO này không phải loại Khảo sát — dùng nút Nghiệm thu thông thường"})
        if row["status"] != "in_progress":
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Chỉ trả kết quả được khi WO đang ở trạng thái Đang thực hiện"})
        if not (is_super() or get_role() in ['team_leader','coordinator']
                or session.get("user_id") == row["technician_user_id"]):
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Chỉ KTV được phân công (hoặc Trưởng nhóm/Điều phối/Admin) mới được trả kết quả khảo sát"}), 403

        cur.execute("SELECT COUNT(*) as n FROM wo_attachments WHERE wo_id=%s AND kind='survey_photo'", (wo_id,))
        if (cur.fetchone()["n"] or 0) < 1:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Vui lòng upload ít nhất 1 ảnh hiện trường trước khi gửi kết quả khảo sát"})

        cur2 = c.cursor()
        cur2.execute("""UPDATE work_orders SET status='completed', survey_result=%s, survey_note=%s,
            nghiem_thu_at=NOW(), completed_at=NOW() WHERE id=%s""", (result, note, wo_id))
        crm_wo_id = row.get("crm_wo_id")
        if crm_wo_id:
            cur2.execute("""UPDATE crm_work_orders SET status='completed', completed_at=NOW()
                WHERE id=%s AND status!='completed'""", (crm_wo_id,))
            cur.execute("SELECT contract_id FROM crm_work_orders WHERE id=%s", (crm_wo_id,))
            r_ct = cur.fetchone()
            if r_ct and r_ct.get("contract_id"):
                _activate_contract_if_all_wo_done(cur, cur2, r_ct["contract_id"])
        c.commit(); cur.close(); cur2.close(); c.close()
        log_action(f"Trả kết quả khảo sát WO {wo_id}: {'Đạt' if result=='pass' else 'Không đạt'}", "work_orders", wo_id)
        # Bao cho Sales phu trach WO kinh doanh: da co ket qua khao sat
        if crm_wo_id:
            try:
                c3 = get_db(); cur3 = c3.cursor(dictionary=True)
                cur3.execute("""SELECT w.wo_code, w.created_by, cu.sales_user_id, cu.name AS customer_name FROM crm_work_orders w
                    LEFT JOIN customers cu ON w.customer_id=cu.id WHERE w.id=%s""", (crm_wo_id,))
                cw = cur3.fetchone() or {}
                cur3.close(); c3.close()
                for uid in {cw.get("sales_user_id"), cw.get("created_by")} - {None, session.get("user_id")}:
                    notify(uid, "survey_result", f"Kết quả khảo sát {cw.get('wo_code','')}: {'Đạt' if result=='pass' else 'Không đạt'}",
                           (cw.get("customer_name") or "") + (" — " + note[:150] if note else ""), f"/crm/work-orders/{crm_wo_id}")
            except Exception as e:
                app.logger.warning("Khong bao duoc ket qua khao sat: %s", e)
        return jsonify({"ok":True})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})

# ── RMA ───────────────────────────────────────────────

# hotfix82: resolve san ID cua kho "bao hanh" (ma kho co dinh "WH-RMA",
# theo xac nhan cua anh Joshua) de scope danh sach thiet bi chon Serial
# khi lap phieu RMA theo DUNG kho nay, thay vi tim toan cong ty. Cache
# lai trong process (warehouses hau nhu khong doi code sau khi tao) -
# tranh phai query lai o MOI lan render trang Ton kho/RMA.
_RMA_WH_ID_CACHE = {}
def get_rma_warehouse_id():
    if "id" not in _RMA_WH_ID_CACHE:
        try:
            c = get_db(); cur = c.cursor()
            cur.execute("SELECT id FROM warehouses WHERE code='WH-RMA' AND active=1")
            row = cur.fetchone()
            cur.close(); c.close()
            _RMA_WH_ID_CACHE["id"] = row[0] if row else None
        except Exception:
            _RMA_WH_ID_CACHE["id"] = None
    return _RMA_WH_ID_CACHE["id"]

@app.route("/wms/rma")
def rma():
    if not logged_in(): return redirect("/wms/login")
    status_filter = request.args.get("status","")
    c = get_db(); cur = c.cursor(dictionary=True)
    q = """SELECT r.*, si.serial, p.name as product_name,
        u.full_name as creator_name, s.name as supplier_name
        FROM rma_tickets r
        JOIN serial_items si ON r.serial_item_id=si.id
        JOIN products p ON si.product_id=p.id
        JOIN users u ON r.created_by=u.id
        LEFT JOIN suppliers s ON r.supplier_id=s.id
        WHERE 1=1"""
    params = []
    if status_filter: q += " AND r.status=%s"; params.append(status_filter)
    q += " ORDER BY r.created_at DESC"
    cur.execute(q, params)
    rows = cur.fetchall()
    cur.execute("SELECT id, name FROM suppliers WHERE active=1")
    suppliers = cur.fetchall()
    cur.close(); c.close()
    return render("main.html", page="rma", rows=rows,
        suppliers=suppliers, status_filter=status_filter, rma_wh_id=get_rma_warehouse_id(),
        **base_ctx(), error=None)


RMA_STATUS_LABEL = {"received":"Tiếp nhận","sent_to_supplier":"Đã gửi NCC",
    "repaired":"Đã sửa","replaced":"Đã đổi","disposed":"Thanh lý"}


@app.route("/wms/api/rma/export")
def api_export_rma():
    if not logged_in(): return jsonify({"ok":False}), 401
    status_filter = request.args.get("status","")
    c = get_db(); cur = c.cursor(dictionary=True)
    q = """SELECT r.*, si.serial, p.name as product_name,
        u.full_name as creator_name, s.name as supplier_name
        FROM rma_tickets r
        JOIN serial_items si ON r.serial_item_id=si.id
        JOIN products p ON si.product_id=p.id
        JOIN users u ON r.created_by=u.id
        LEFT JOIN suppliers s ON r.supplier_id=s.id
        WHERE 1=1"""
    params = []
    if status_filter: q += " AND r.status=%s"; params.append(status_filter)
    q += " ORDER BY r.created_at DESC"
    cur.execute(q, params)
    rows = cur.fetchall(); cur.close(); c.close()
    return export_xlsx_response("Bảo hành RMA", [
        ("Số phiếu","ticket_no"), ("Serial","serial"), ("Sản phẩm","product_name"),
        ("Mô tả lỗi","issue_description"),
        ("Trạng thái", lambda r: RMA_STATUS_LABEL.get(r.get("status"), r.get("status") or "")),
        ("Nhà cung cấp","supplier_name"), ("Người tạo","creator_name"),
        ("Ngày tạo", lambda r: str(r.get("created_at") or "")),
    ], rows, "bao_hanh_rma.xlsx")

# ── REPORTS ───────────────────────────────────────────

@app.route("/wms/reports")
def reports():
    if not logged_in(): return redirect("/wms/login")
    c = get_db(); cur = c.cursor(dictionary=True)
    cur.execute("""SELECT p.group_type, p.name, p.code, p.uom,
        SUM(CASE WHEN si.status='in_stock' THEN 1 ELSE 0 END) as in_stock,
        SUM(CASE WHEN si.status='installed' THEN 1 ELSE 0 END) as installed,
        SUM(CASE WHEN si.status='recovered' THEN 1 ELSE 0 END) as recovered,
        SUM(CASE WHEN si.status='rma' THEN 1 ELSE 0 END) as rma,
        SUM(CASE WHEN si.status='disposed' THEN 1 ELSE 0 END) as disposed,
        COUNT(*) as total
        FROM serial_items si JOIN products p ON si.product_id=p.id
        GROUP BY p.id ORDER BY p.group_type, p.name""")
    serial_report = cur.fetchall()
    cur.execute("""SELECT w.name as warehouse, p.name as product,
        p.uom, sb.quantity, p.min_stock,
        CASE WHEN sb.quantity <= p.min_stock AND p.min_stock > 0 THEN 'LOW'
             WHEN sb.quantity >= p.max_stock AND p.max_stock > 0 THEN 'HIGH'
             ELSE 'OK' END as alert
        FROM stock_balance sb
        JOIN products p ON sb.product_id=p.id
        JOIN warehouses w ON sb.warehouse_id=w.id
        ORDER BY alert DESC, w.name""")
    stock_report = cur.fetchall()
    cur.execute("""SELECT u.full_name as technician,
        COUNT(DISTINCT CASE WHEN si.status='allocated' THEN si.id END) as holding,
        COUNT(DISTINCT wo.id) as completed_wo
        FROM users u
        LEFT JOIN serial_items si ON si.technician_user_id=u.id
        LEFT JOIN work_orders wo ON wo.technician_user_id=u.id AND wo.status='completed'
        WHERE u.role='technician' AND u.active=1
        GROUP BY u.id""")
    tech_report = cur.fetchall()
    cur.close(); c.close()
    return render("main.html", page="reports",
        serial_report=serial_report, stock_report=stock_report,
        tech_report=tech_report, **base_ctx(), error=None)



# ── API: INVOICE (Hóa đơn NCC) ───────────────────────────────────────
@app.route("/wms/api/invoice", methods=["POST"])
def api_create_invoice():
    if not logged_in() or not procurement_role_ok(): return jsonify({"ok":False}), 403
    d = request.json
    try:
        c = get_db(); cur = c.cursor()
        if not (d.get("invoice_no") or "").strip():
            return jsonify({"ok":False,"error":"Nhập số hóa đơn"})
        po_id = d.get("po_id") or None
        if po_id:
            # Hoa don lap tu PO: NCC va gia/VAT lay tu PO (khong tin du lieu
            # client gui len), chi cho phep chinh so luong, va khong vuot
            # phan con lai chua lap hoa don cua tung dong PO.
            cur.execute("SELECT supplier_id, status FROM purchase_orders WHERE id=%s", (po_id,))
            prow = cur.fetchone()
            if not prow: return jsonify({"ok":False,"error":"Không tìm thấy PO"})
            if prow[1] in ('draft','cancelled'):
                return jsonify({"ok":False,"error":"PO chưa xác nhận hoặc đã hủy - không lập hóa đơn được"})
            d["supplier_id"] = prow[0]
            cur.execute("""SELECT pl.id, pl.product_id, pl.quantity, pl.unit_price, pl.vat_rate,
                (SELECT COALESCE(SUM(il.quantity),0) FROM invoice_lines il
                   JOIN supplier_invoices si ON il.invoice_id=si.id
                   WHERE si.status!='cancelled' AND il.po_line_id=pl.id) as invoiced
                FROM po_lines pl WHERE pl.po_id=%s""", (po_id,))
            pmap = {r[0]: r for r in cur.fetchall()}
            sent = d.get("lines") or [{"po_line_id": k, "quantity": float(r[2]) - float(r[5])} for k, r in pmap.items()]
            lines = []
            for l in sent:
                pr_ = pmap.get(int(l.get("po_line_id") or 0))
                if not pr_: continue
                qty = float(l.get("quantity") or 0)
                if qty <= 0: continue
                left = float(pr_[2]) - float(pr_[5])
                if qty > left + 1e-9:
                    return jsonify({"ok":False,"error":f"Số lượng lập hóa đơn vượt phần còn lại của PO (còn {left:g})"})
                lines.append({"product_id": pr_[1], "po_line_id": pr_[0], "quantity": qty,
                              "unit_price": float(pr_[3]), "vat_rate": float(pr_[4] or 0)})
            if not lines:
                return jsonify({"ok":False,"error":"PO này đã lập hóa đơn đủ - không còn dòng nào"})
            d["lines"] = lines
        elif not d.get("lines"):
            return jsonify({"ok":False,"error":"Thêm ít nhất 1 dòng"})
        cur.execute("""INSERT INTO supplier_invoices
            (invoice_no,po_id,supplier_id,invoice_date,due_date,notes,created_by)
            VALUES (%s,%s,%s,%s,%s,%s,%s)""",
            (d["invoice_no"], d.get("po_id") or None, d["supplier_id"],
             d["invoice_date"], d.get("due_date") or None, d.get("notes",""), session["user_id"]))
        inv_id = cur.lastrowid
        subtotal = 0; vat_total = 0
        for line in d.get("lines",[]):
            qty = float(line["quantity"]); price = float(line["unit_price"])
            vat_r = float(line.get("vat_rate",10))
            # Tien VND khong co so le: thanh tien tung dong lam tron toi dong
            # (gia don vi co the le, vd 90.909,09 d/the) -> tong hoa don luon la so nguyen.
            amount = round(qty * price); vat = round(amount * vat_r / 100, 0)
            cur.execute("""INSERT INTO invoice_lines (invoice_id,product_id,po_line_id,quantity,unit_price,vat_rate,amount)
                VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                (inv_id, line["product_id"], line.get("po_line_id") or None, qty, price, vat_r, amount))
            subtotal += amount; vat_total += vat
        grand = subtotal + vat_total
        cur.execute("UPDATE supplier_invoices SET subtotal=%s,vat_amount=%s,total_amount=%s WHERE id=%s",
            (subtotal, vat_total, grand, inv_id))
        c.commit(); cur.close(); c.close()
        log_action(f"Tạo hóa đơn {d['invoice_no']}", "supplier_invoices", inv_id)
        return jsonify({"ok":True,"id":inv_id})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/invoice/<int:inv_id>", methods=["GET"])
def api_get_invoice(inv_id):
    if not logged_in(): return jsonify({"ok":False}), 401
    c = get_db(); cur = c.cursor(dictionary=True)
    cur.execute("""SELECT si.*, s.name as supplier_name, po.po_no
        FROM supplier_invoices si
        LEFT JOIN suppliers s ON si.supplier_id=s.id
        LEFT JOIN purchase_orders po ON si.po_id=po.id
        WHERE si.id=%s""", (inv_id,))
    inv = cur.fetchone()
    if not inv: cur.close(); c.close(); return jsonify({"ok":False,"error":"Không tìm thấy"})
    cur.execute("""SELECT il.*, p.code as product_code, p.name as product_name, p.uom
        FROM invoice_lines il JOIN products p ON il.product_id=p.id
        WHERE il.invoice_id=%s""", (inv_id,))
    inv["lines"] = cur.fetchall()
    cur.close(); c.close()
    return jsonify({"ok":True,"data":_procurement_json(inv)})

@app.route("/wms/api/invoice/<int:inv_id>/approve", methods=["POST"])
def api_approve_invoice(inv_id):
    if not logged_in() or not procurement_role_ok(): return jsonify({"ok":False}), 403
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("SELECT status FROM supplier_invoices WHERE id=%s", (inv_id,))
        row = cur.fetchone()
        if not row: return jsonify({"ok":False,"error":"Không tìm thấy"})
        if row[0] not in ('draft','verified'): return jsonify({"ok":False,"error":"Trạng thái không hợp lệ"})
        cur.execute("UPDATE supplier_invoices SET status='approved' WHERE id=%s", (inv_id,))
        c.commit(); cur.close(); c.close()
        log_action(f"Duyệt hóa đơn #{inv_id}", "supplier_invoices", inv_id)
        return jsonify({"ok":True})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})

# ── API: PAYMENT (Thanh toán NCC) ─────────────────────────────────────
@app.route("/wms/api/payment", methods=["POST"])
def api_create_payment():
    if not logged_in() or not procurement_role_ok(): return jsonify({"ok":False}), 403
    d = request.json
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("SELECT * FROM supplier_invoices WHERE id=%s", (d["invoice_id"],))
        inv = cur.fetchone()
        if not inv: return jsonify({"ok":False,"error":"Không tìm thấy hóa đơn"})
        if inv["status"] in ('cancelled',): return jsonify({"ok":False,"error":"Hóa đơn đã hủy"})
        # VND: so sanh theo dong (lam tron). Hoa don cu co tong le xu (vd 2.079.999,93)
        # van thanh toan du bang 2.080.000 nhu so hien tren man hinh.
        amt = round(float(d["amount"]))
        remaining = round(float(inv["total_amount"]) - float(inv["paid_amount"] or 0))
        if amt <= 0: return jsonify({"ok":False,"error":"Số tiền phải lớn hơn 0"})
        if amt > remaining: return jsonify({"ok":False,"error":f"Số tiền vượt quá còn nợ ({remaining:,.0f})"})
        pay_no = gen_doc_no("PAY")
        cur.execute("""INSERT INTO supplier_payments
            (payment_no,invoice_id,supplier_id,amount,payment_method,payment_date,reference,notes,created_by)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (pay_no, d["invoice_id"], inv["supplier_id"], amt,
             d.get("payment_method","transfer"), d["payment_date"],
             d.get("reference",""), d.get("notes",""), session["user_id"]))
        new_paid = float(inv["paid_amount"] or 0) + amt
        new_status = 'paid' if round(new_paid) >= round(float(inv["total_amount"])) else 'partial_paid'
        cur.execute("UPDATE supplier_invoices SET paid_amount=%s, status=%s WHERE id=%s",
            (new_paid, new_status, d["invoice_id"]))
        pay_id = cur.lastrowid
        c.commit(); cur.close(); c.close()
        log_action(f"Thanh toán {pay_no} — {amt:,.0f}", "supplier_payments", pay_id)
        return jsonify({"ok":True,"payment_no":pay_no})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})

# ── API: RETURN (Trả hàng NCC) ───────────────────────────────────────
# Serial cua hang tra (Nhom serial) duoc luu kem trong return_lines.reason
# duoi dang "... [SN: A1,A2]" (khong can them cot moi vao DB). Ham duoi tach
# lai danh sach serial va phan ly do hien thi.
RETURN_SN_RE = re.compile(r'\s*\[SN:\s*([^\]]*)\]\s*$')

def split_return_reason(reason):
    reason = reason or ""
    m = RETURN_SN_RE.search(reason)
    if not m:
        return reason, []
    sns = [x.strip() for x in m.group(1).split(",") if x.strip()]
    return reason[:m.start()].strip(), sns

def product_stock_mode(cur, product_id):
    """Tra ve (group_type, stock_mode) cua san pham - dung chung cho cac
    luong Mua hang (nhan hang PO, tra hang NCC). cur phai la cursor tuple."""
    cur.execute("""SELECT p.group_type, pg.stock_mode FROM products p
        LEFT JOIN product_groups pg ON p.group_type=pg.code WHERE p.id=%s""", (product_id,))
    row = cur.fetchone()
    if not row:
        return None, None
    g = row[0]
    mode = row[1] or {"A":"serial","C":"cable","D":"subscription"}.get(g, "qty")
    return g, mode

@app.route("/wms/api/supplier-return", methods=["POST"])
def api_create_return():
    if not logged_in() or not procurement_role_ok(): return jsonify({"ok":False}), 403
    d = request.json
    try:
        c = get_db(); cur = c.cursor()
        wh = d["warehouse_id"]
        # Kiem tra truoc ton kho / serial de khong tao phieu tra "ao".
        checked = []
        for line in d.get("lines",[]):
            pid = line["product_id"]
            _, mode = product_stock_mode(cur, pid)
            if mode is None:
                return jsonify({"ok":False,"error":"Sản phẩm không tồn tại"})
            reason = (line.get("reason") or "").strip()
            price = float(line.get("unit_price",0) or 0)
            if mode == "serial":
                raw = line.get("serials") or []
                if isinstance(raw, str):
                    raw = re.split(r"[\s,;]+", raw)
                sns = []
                for x in raw:
                    sn = normalize_serial(x)
                    if x and str(x).strip() and not sn:
                        return jsonify({"ok":False,"error":f"Serial \"{x}\" sai định dạng"})
                    if sn and sn not in sns: sns.append(sn)
                if not sns:
                    return jsonify({"ok":False,"error":"Hàng có serial: phải nhập danh sách serial cần trả"})
                for sn in sns:
                    cur.execute("""SELECT id FROM serial_items WHERE serial=%s AND product_id=%s
                        AND warehouse_id=%s AND status='in_stock'""", (sn, pid, wh))
                    if not cur.fetchone():
                        return jsonify({"ok":False,"error":f"Serial {sn} không có trong kho xuất (hoặc không ở trạng thái tồn kho)"})
                qty = len(sns)
                reason = (reason + f" [SN: {','.join(sns)}]").strip()
            else:
                qty = float(line["quantity"])
                _qe = qty_unit_error(cur, pid, qty)
                if _qe:
                    c.rollback(); cur.close(); c.close()
                    return jsonify({"ok":False,"error":_qe})
                if qty <= 0: continue
                if mode == "cable":
                    cur.execute("""SELECT COALESCE(SUM(length_remaining),0) FROM cable_rolls
                        WHERE product_id=%s AND warehouse_id=%s AND status='active'""", (pid, wh))
                    avail = float(cur.fetchone()[0])
                    if qty > avail:
                        return jsonify({"ok":False,"error":f"Không đủ chiều dài cáp để trả (cần {qty}m, còn {avail}m)"})
                elif mode == "qty":
                    cur.execute("SELECT COALESCE(SUM(quantity),0) FROM stock_balance WHERE product_id=%s AND warehouse_id=%s", (pid, wh))
                    avail = float(cur.fetchone()[0])
                    if qty > avail:
                        return jsonify({"ok":False,"error":f"Không đủ số lượng để trả (cần {qty}, còn {avail})"})
            checked.append((pid, qty, price, reason))
        if not checked:
            return jsonify({"ok":False,"error":"Thêm ít nhất 1 dòng"})
        ret_no = gen_doc_no("RT")
        cur.execute("""INSERT INTO supplier_returns
            (return_no,po_id,supplier_id,warehouse_id,reason,notes,created_by)
            VALUES (%s,%s,%s,%s,%s,%s,%s)""",
            (ret_no, d.get("po_id") or None, d["supplier_id"], wh,
             d.get("reason",""), d.get("notes",""), session["user_id"]))
        ret_id = cur.lastrowid
        total = 0
        for pid, qty, price, reason in checked:
            cur.execute("""INSERT INTO return_lines (return_id,product_id,quantity,unit_price,reason)
                VALUES (%s,%s,%s,%s,%s)""", (ret_id, pid, qty, price, reason))
            total += qty * price
        cur.execute("UPDATE supplier_returns SET total_amount=%s WHERE id=%s", (total, ret_id))
        c.commit(); cur.close(); c.close()
        log_action(f"Tạo phiếu trả hàng {ret_no}", "supplier_returns", ret_id)
        return jsonify({"ok":True,"return_no":ret_no,"id":ret_id})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/supplier-return/<int:ret_id>", methods=["GET"])
def api_get_return(ret_id):
    if not logged_in(): return jsonify({"ok":False}), 401
    c = get_db(); cur = c.cursor(dictionary=True)
    cur.execute("""SELECT sr.*, s.name as supplier_name, w.name as warehouse_name, po.po_no
        FROM supplier_returns sr
        LEFT JOIN suppliers s ON sr.supplier_id=s.id
        LEFT JOIN warehouses w ON sr.warehouse_id=w.id
        LEFT JOIN purchase_orders po ON sr.po_id=po.id
        WHERE sr.id=%s""", (ret_id,))
    ret = cur.fetchone()
    if not ret: cur.close(); c.close(); return jsonify({"ok":False,"error":"Không tìm thấy"})
    cur.execute("""SELECT rl.*, p.code as product_code, p.name as product_name, p.uom, p.group_type
        FROM return_lines rl JOIN products p ON rl.product_id=p.id
        WHERE rl.return_id=%s""", (ret_id,))
    ret["lines"] = cur.fetchall()
    for l in ret["lines"]:
        l["reason"], l["serials"] = split_return_reason(l.get("reason"))
    cur.close(); c.close()
    return jsonify({"ok":True,"data":ret})

@app.route("/wms/api/supplier-return/<int:ret_id>/confirm", methods=["POST"])
def api_confirm_return(ret_id):
    """Xác nhận trả hàng — tạo phiếu xuất kho, trừ tồn (đủ cả serial/cáp/số lượng)"""
    if not logged_in() or not procurement_role_ok(): return jsonify({"ok":False}), 403
    try:
        c = get_db(); cur = c.cursor(dictionary=True); tc = c.cursor()
        cur.execute("SELECT * FROM supplier_returns WHERE id=%s", (ret_id,))
        ret = cur.fetchone()
        if not ret: return jsonify({"ok":False,"error":"Không tìm thấy"})
        if ret["status"] != 'draft': return jsonify({"ok":False,"error":"Phiếu đã xác nhận"})
        wh = ret["warehouse_id"]
        doc_no = gen_doc_no("OUT")
        cur.execute("""INSERT INTO stock_movements
            (doc_no,type,from_warehouse_id,supplier_id,ref_doc,status,notes,created_by)
            VALUES (%s,'outbound',%s,%s,%s,'confirmed',%s,%s)""",
            (doc_no, wh, ret["supplier_id"],
             ret["return_no"], ret.get("notes") or "Trả hàng NCC",
             session["user_id"]))
        mov_id = cur.lastrowid
        cur.execute("SELECT * FROM return_lines WHERE return_id=%s", (ret_id,))
        lines = cur.fetchall()
        for l in lines:
            pid = l["product_id"]; qty = float(l["quantity"])
            _, mode = product_stock_mode(tc, pid)
            if mode is None: continue
            if mode == "serial":
                _, sns = split_return_reason(l.get("reason"))
                if not sns:
                    c.rollback()
                    return jsonify({"ok":False,"error":"Dòng hàng serial chưa có danh sách serial - hãy tạo lại phiếu trả"})
                for sn in sns:
                    cur.execute("""SELECT id FROM serial_items WHERE serial=%s AND product_id=%s
                        AND warehouse_id=%s AND status='in_stock'""", (sn, pid, wh))
                    si = cur.fetchone()
                    if not si:
                        c.rollback()
                        return jsonify({"ok":False,"error":f"Serial {sn} không còn trong kho xuất"})
                    cur.execute("UPDATE serial_items SET status='disposed' WHERE id=%s", (si["id"],))
                    cur.execute("""INSERT INTO movement_lines (movement_id,product_id,serial_item_id,quantity)
                        VALUES (%s,%s,%s,1)""", (mov_id, pid, si["id"]))
            elif mode == "cable":
                cur.execute("""SELECT id, length_remaining FROM cable_rolls
                    WHERE product_id=%s AND warehouse_id=%s AND status='active' AND length_remaining>0
                    ORDER BY length_remaining DESC""", (pid, wh))
                rolls = cur.fetchall()
                if sum(float(r["length_remaining"]) for r in rolls) < qty:
                    c.rollback()
                    return jsonify({"ok":False,"error":f"Không đủ chiều dài cáp trong kho để trả ({qty}m)"})
                need = qty
                for r in rolls:
                    if need <= 0: break
                    take = min(float(r["length_remaining"]), need)
                    cur.execute("UPDATE cable_rolls SET length_remaining=length_remaining-%s WHERE id=%s", (take, r["id"]))
                    cur.execute("""INSERT INTO movement_lines (movement_id,product_id,cable_roll_id,length_used)
                        VALUES (%s,%s,%s,%s)""", (mov_id, pid, r["id"], take))
                    need -= take
            elif mode == "subscription":
                cur.execute("""INSERT INTO movement_lines (movement_id,product_id,quantity)
                    VALUES (%s,%s,%s)""", (mov_id, pid, qty))
            else:
                cur.execute("SELECT COALESCE(SUM(quantity),0) as q FROM stock_balance WHERE product_id=%s AND warehouse_id=%s", (pid, wh))
                avail = float(cur.fetchone()["q"])
                if qty > avail:
                    c.rollback()
                    return jsonify({"ok":False,"error":f"Không đủ số lượng trong kho để trả (cần {qty}, còn {avail})"})
                # Tru lan luot tren cac lot (lot nhieu nhat truoc) de khong am ton.
                cur.execute("""SELECT lot_no, quantity FROM stock_balance
                    WHERE product_id=%s AND warehouse_id=%s AND quantity>0 ORDER BY quantity DESC""", (pid, wh))
                need = qty
                for b in cur.fetchall():
                    if need <= 0: break
                    take = min(float(b["quantity"]), need)
                    cur.execute("""UPDATE stock_balance SET quantity=quantity-%s
                        WHERE product_id=%s AND warehouse_id=%s AND lot_no<=>%s""", (take, pid, wh, b["lot_no"]))
                    need -= take
                cur.execute("""INSERT INTO movement_lines (movement_id,product_id,quantity)
                    VALUES (%s,%s,%s)""", (mov_id, pid, qty))
        cur.execute("UPDATE supplier_returns SET status='confirmed', movement_id=%s WHERE id=%s",
            (mov_id, ret_id))
        c.commit(); tc.close(); cur.close(); c.close()
        log_action(f"Xác nhận trả hàng {ret['return_no']} → {doc_no}", "supplier_returns", ret_id)
        return jsonify({"ok":True,"doc_no":doc_no})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})

# ── CẤU HÌNH THUẾ VAT ────────────────────────────────
@app.route("/wms/tax-rates")
def tax_rates_page():
    if not logged_in() or not is_admin(): return redirect("/wms/dashboard")
    c = get_db(); cur = c.cursor(dictionary=True)
    cur.execute("SELECT * FROM tax_rates ORDER BY rate")
    rows = cur.fetchall()
    cur.close(); c.close()
    return render("main.html", page="tax_rates", rows=rows, **base_ctx())

@app.route("/wms/api/tax-rates", methods=["POST"])
def api_add_tax_rate():
    if not logged_in() or not is_admin(): return jsonify({"ok":False}), 401
    d = request.json
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("INSERT INTO tax_rates (code,name,rate) VALUES (%s,%s,%s)",
            (d["code"].strip(), d["name"].strip(), float(d["rate"])))
        new_id = cur.lastrowid
        c.commit(); cur.close(); c.close()
        log_action(f"Thêm thuế suất {d['code']}", "tax_rates", new_id)
        return jsonify({"ok":True})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/tax-rates/<int:tid>", methods=["PUT"])
def api_edit_tax_rate(tid):
    if not logged_in() or not is_admin(): return jsonify({"ok":False}), 401
    d = request.json
    try:
        c = get_db(); cur = c.cursor()
        if d.get("activate"):
            cur.execute("UPDATE tax_rates SET active=1 WHERE id=%s", (tid,))
        else:
            cur.execute("UPDATE tax_rates SET code=%s, name=%s, rate=%s WHERE id=%s",
                (d["code"].strip(), d["name"].strip(), float(d["rate"]), tid))
        c.commit(); cur.close(); c.close()
        log_action(f"Cập nhật thuế suất #{tid}", "tax_rates", tid)
        return jsonify({"ok":True})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/tax-rates/<int:tid>", methods=["DELETE"])
def api_del_tax_rate(tid):
    if not logged_in() or not is_admin(): return jsonify({"ok":False}), 401
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("UPDATE tax_rates SET active=0 WHERE id=%s", (tid,))
        c.commit(); cur.close(); c.close()
        log_action(f"Ẩn thuế suất #{tid}", "tax_rates", tid)
        return jsonify({"ok":True})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})

# ── NHÓM SẢN PHẨM KHO (master data, tách riêng khỏi Danh mục sản phẩm) ──
@app.route("/wms/product-groups")
def product_groups_page():
    if not logged_in() or not is_super(): return redirect("/wms/dashboard")
    c = get_db(); cur = c.cursor(dictionary=True)
    cur.execute("""SELECT g.*,
        (SELECT COUNT(*) FROM product_categories WHERE group_type = g.code COLLATE utf8mb4_general_ci) AS cat_count,
        (SELECT COUNT(*) FROM products WHERE group_type = g.code COLLATE utf8mb4_general_ci) AS prod_count
        FROM product_groups g ORDER BY g.sort_order, g.code""")
    rows = cur.fetchall()
    cur.close(); c.close()
    return render("main.html", page="product_groups", rows=rows, **base_ctx())

@app.route("/wms/api/product-groups", methods=["POST"])
def api_add_product_group():
    if not logged_in() or not is_super(): return jsonify({"ok":False}), 401
    d = request.json
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("""INSERT INTO product_groups (code,name,description,stock_mode,sort_order)
            VALUES (%s,%s,%s,%s,%s)""",
            (d["code"].strip().upper(), d["name"].strip(), d.get("description",""),
             d.get("stock_mode","qty"), int(d.get("sort_order",0) or 0)))
        new_id = cur.lastrowid
        c.commit(); cur.close(); c.close()
        log_action(f"Thêm nhóm sản phẩm {d['code']}", "product_groups", new_id)
        return jsonify({"ok":True})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/product-groups/<int:gid>", methods=["PUT"])
def api_edit_product_group(gid):
    if not logged_in() or not is_super(): return jsonify({"ok":False}), 401
    d = request.json
    try:
        c = get_db(); cur = c.cursor()
        if d.get("activate"):
            cur.execute("UPDATE product_groups SET active=1 WHERE id=%s", (gid,))
        else:
            cur.execute("""UPDATE product_groups SET code=%s,name=%s,description=%s,stock_mode=%s,sort_order=%s
                WHERE id=%s""",
                (d["code"].strip().upper(), d["name"].strip(), d.get("description",""),
                 d.get("stock_mode","qty"), int(d.get("sort_order",0) or 0), gid))
        c.commit(); cur.close(); c.close()
        log_action(f"Cập nhật nhóm sản phẩm #{gid}", "product_groups", gid)
        return jsonify({"ok":True})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/product-groups/<int:gid>", methods=["DELETE"])
def api_del_product_group(gid):
    if not logged_in() or not is_super(): return jsonify({"ok":False}), 401
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("SELECT code FROM product_groups WHERE id=%s", (gid,))
        grp = cur.fetchone()
        if not grp:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Không tìm thấy nhóm"})
        cur.execute("SELECT COUNT(*) as n FROM product_categories WHERE group_type=%s", (grp["code"],))
        cat_n = cur.fetchone()["n"]
        cur.execute("SELECT COUNT(*) as n FROM products WHERE group_type=%s", (grp["code"],))
        prod_n = cur.fetchone()["n"]
        if cat_n > 0 or prod_n > 0:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Nhóm đang được Danh mục SP / Vật tư sử dụng, không thể ẩn"})
        cur2 = c.cursor()
        cur2.execute("UPDATE product_groups SET active=0 WHERE id=%s", (gid,))
        c.commit(); cur.close(); cur2.close(); c.close()
        log_action(f"Ẩn nhóm sản phẩm #{gid}", "product_groups", gid)
        return jsonify({"ok":True})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})

# ── USERS MANAGEMENT ──────────────────────────────────


@app.route("/wms/users")
def users_page():
    if not logged_in() or not is_admin(): return redirect("/wms/dashboard")
    show_inactive = request.args.get("show_inactive","") == "1"
    c = get_db(); cur = c.cursor(dictionary=True)
    q = """SELECT u.*, w.name as warehouse_name
        FROM users u LEFT JOIN warehouses w ON u.warehouse_id=w.id"""
    if not show_inactive:
        q += " WHERE u.active=1"
    q += " ORDER BY u.active DESC, u.role, u.full_name"
    cur.execute(q)
    rows = cur.fetchall()
    # hotfix86: tinh san danh sach module HIEU LUC + co dang tuy chinh
    # rieng hay khong cho moi user, de template chi viec hien thi (khong
    # phai nhan ban logic ROLE_MODULES/override sang Jinja).
    for r in rows:
        ov = r.get("module_access")
        r["module_override"] = ov is not None
        if r["module_override"]:
            r["eff_modules"] = [m for m in (ov or "").split(",") if m]
        else:
            r["eff_modules"] = (perm_role_modules() if "perm_role_modules" in globals() else ROLE_MODULES).get(r["role"], ["wms"])
    cur.execute("SELECT id, name FROM warehouses WHERE active=1 ORDER BY name")
    whs = cur.fetchall()
    cur.close(); c.close()
    return render("main.html", page="users_mgmt", rows=rows,
        warehouses=whs, show_inactive=show_inactive, **base_ctx(), error=None)


@app.route("/wms/api/users/export")
def api_export_users():
    if not logged_in() or not is_admin(): return jsonify({"ok":False}), 401
    show_inactive = request.args.get("show_inactive","") == "1"
    c = get_db(); cur = c.cursor(dictionary=True)
    q = """SELECT u.*, w.name as warehouse_name
        FROM users u LEFT JOIN warehouses w ON u.warehouse_id=w.id"""
    if not show_inactive:
        q += " WHERE u.active=1"
    q += " ORDER BY u.active DESC, u.role, u.full_name"
    cur.execute(q)
    rows = cur.fetchall(); cur.close(); c.close()
    WH_ROLES = ['warehouse_central','warehouse_branch','technician','team_leader','noc','coordinator']
    return export_xlsx_response("Người dùng", [
        ("Username","username"), ("Họ tên","full_name"), ("Role","role"),
        ("Kho", lambda r: r.get("warehouse_name") if r.get("role") in WH_ROLES else ""),
        ("Trạng thái", lambda r: "Đang hoạt động" if r.get("active") else "Đã khóa"),
        ("Ngày tạo", lambda r: str(r.get("created_at") or "")),
    ], rows, "nguoi_dung.xlsx")

# ── API: WAREHOUSES ───────────────────────────────────

@app.route("/wms/api/warehouses", methods=["POST"])
def api_add_warehouse():
    if not logged_in() or not is_super(): return jsonify({"ok":False}), 401
    d = request.json
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("INSERT INTO warehouses (code,name,type,parent_id,address) VALUES (%s,%s,%s,%s,%s)",
            (d["code"],d["name"],d["type"],d.get("parent_id") or None, d.get("address","")))
        c.commit(); cur.close(); c.close()
        log_action("Add warehouse", "warehouses", None, None, d)
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/warehouses/<int:wid>", methods=["PUT"])
def api_edit_warehouse(wid):
    if not logged_in() or not is_super(): return jsonify({"ok":False}), 401
    d = request.json
    parent_id = d.get("parent_id") or None
    if parent_id and int(parent_id) == wid:
        return jsonify({"ok":False,"error":"Một kho không thể là Kho cha của chính nó"})
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("UPDATE warehouses SET code=%s,name=%s,type=%s,parent_id=%s,address=%s WHERE id=%s",
            (d["code"],d["name"],d["type"],parent_id,d.get("address",""), wid))
        c.commit(); cur.close(); c.close()
        log_action(f"Edit warehouse {wid}", "warehouses", wid, None, d)
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/warehouses/<int:wid>", methods=["DELETE"])
def api_del_warehouse(wid):
    if not logged_in() or not is_super(): return jsonify({"ok":False}), 401
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("SELECT COALESCE(SUM(quantity),0) as n FROM stock_balance WHERE warehouse_id=%s", (wid,))
        stock_qty = cur.fetchone()["n"] or 0
        cur.execute("SELECT COUNT(*) as n FROM serial_items WHERE warehouse_id=%s AND status IN ('in_stock','allocated')", (wid,))
        serial_n = cur.fetchone()["n"] or 0
        cur.execute("SELECT COALESCE(SUM(length_remaining),0) as n FROM cable_rolls WHERE warehouse_id=%s AND status='active'", (wid,))
        cable_len = cur.fetchone()["n"] or 0
        if float(stock_qty) > 0 or serial_n > 0 or float(cable_len) > 0:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Kho còn tồn kho (vật tư/serial/cáp), không thể xóa"})
        cur2 = c.cursor()
        cur2.execute("UPDATE warehouses SET active=0 WHERE id=%s", (wid,))
        c.commit(); cur.close(); cur2.close(); c.close()
        log_action(f"Delete warehouse {wid}", "warehouses", wid)
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

# hotfix70: trang "Quan ly loai kho" (anh Joshua yeu cau: "them muc Loai kho
# de co the them Loai kho, loai kho khong the xoa neu da co kho gan vao").
# 6 loai co san (central/branch/mobile/recovery/rma/disposal) la loai HE
# THONG (is_system=1) vi 2 trong so do (central, mobile) co logic nghiep vu
# gan chat vao dung gia tri "code" do (xem _tech_for_mobile_warehouse() va
# cac cho dung type=='mobile'/type='central' khac) - nen KHONG cho doi code
# hay xoa loai he thong, chi cho doi nhan hien thi (label) tieng Viet. Loai
# MOI do admin tu them cung KHONG cho doi code sau khi tao (de code luon
# khop voi gia tri da luu trong warehouses.type cho tung kho), chi doi duoc
# label; xoa duoc loai moi neu KHONG co kho nao dang gan loai do.
@app.route("/wms/warehouse-types")
def warehouse_types_page():
    if not logged_in(): return redirect("/wms/login")
    if not is_super(): return redirect("/wms/warehouses")
    c = get_db(); cur = c.cursor(dictionary=True)
    cur.execute("""SELECT t.*, (SELECT COUNT(*) FROM warehouses w WHERE w.type=t.code) as wh_count
        FROM warehouse_types t ORDER BY t.sort_order, t.label""")
    rows = cur.fetchall()
    cur.close(); c.close()
    return render("main.html", page="warehouse_types", rows=rows, **base_ctx(), error=None)

@app.route("/wms/api/warehouse-types", methods=["POST"])
def api_add_warehouse_type():
    if not logged_in() or not is_super(): return jsonify({"ok":False}), 401
    d = request.json
    code = normalize_account_part(d.get("code",""))
    label = (d.get("label") or "").strip()
    if not code:
        return jsonify({"ok":False,"error":"Mã loại kho không hợp lệ hoặc để trống"})
    if not label:
        return jsonify({"ok":False,"error":"Vui lòng nhập tên hiển thị"})
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("SELECT id FROM warehouse_types WHERE code=%s", (code,))
        if cur.fetchone():
            cur.close(); c.close()
            return jsonify({"ok":False,"error":f'Mã loại kho "{code}" đã tồn tại'})
        cur.execute("""INSERT INTO warehouse_types (code,label,is_system,sort_order)
            VALUES (%s,%s,0,99)""", (code, label))
        c.commit(); cur.close(); c.close()
        log_action("Add warehouse type", "warehouse_types", None, None, d)
        return jsonify({"ok":True, "code":code})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/warehouse-types/<int:tid>", methods=["PUT"])
def api_edit_warehouse_type(tid):
    if not logged_in() or not is_super(): return jsonify({"ok":False}), 401
    d = request.json
    label = (d.get("label") or "").strip()
    if not label:
        return jsonify({"ok":False,"error":"Vui lòng nhập tên hiển thị"})
    try:
        # Chi cho doi LABEL, khong bao gio doi "code" (dang duoc tham chieu
        # trong warehouses.type va trong logic nghiep vu cua 1 so loai he
        # thong) - du request co gui "code" len cung bo qua.
        c = get_db(); cur = c.cursor()
        cur.execute("UPDATE warehouse_types SET label=%s WHERE id=%s", (label, tid))
        c.commit(); cur.close(); c.close()
        log_action(f"Edit warehouse type {tid}", "warehouse_types", tid, None, d)
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/warehouse-types/<int:tid>", methods=["DELETE"])
def api_del_warehouse_type(tid):
    if not logged_in() or not is_super(): return jsonify({"ok":False}), 401
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("SELECT code, is_system FROM warehouse_types WHERE id=%s", (tid,))
        row = cur.fetchone()
        if not row:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Không tìm thấy loại kho"})
        if row["is_system"]:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Loại kho hệ thống không thể xóa"})
        cur.execute("SELECT COUNT(*) as n FROM warehouses WHERE type=%s", (row["code"],))
        wh_count = cur.fetchone()["n"] or 0
        if wh_count > 0:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":f"Đang có {wh_count} kho gán loại này — không thể xóa"})
        cur2 = c.cursor()
        cur2.execute("DELETE FROM warehouse_types WHERE id=%s", (tid,))
        c.commit(); cur.close(); cur2.close(); c.close()
        log_action(f"Delete warehouse type {tid}", "warehouse_types", tid)
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

# ── API: PRODUCTS ─────────────────────────────────────

# ── Phat hien san pham trung / gan giong ─────────────────────────────────
# Tieu chi (theo phan anh user): uu tien MA; khong co ma thi so TEN da chuan
# hoa (khong phan biet hoa/thuong, dau, khoang trang, ky tu dac biet). Ten gan
# giong (chua nhau / do tuong dong cao) chi CANH BAO - nguoi quan ly quyet
# dinh co luu hay khong (gui lai voi force=true).
def norm_product_name(s):
    s = unicodedata.normalize("NFD", str(s or "")).replace("đ", "d").replace("Đ", "D")
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn").lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s).split())

def find_similar_products(cur, name, code=None, exclude_id=None, limit=8, rows=None):
    """Tra ve [{id,code,name,group_type,uom,active,match:'code'|'exact'|'similar',score}]"""
    import difflib
    if rows is None:
        cur.execute("SELECT id, code, name, group_type, uom, active FROM products")
        rows = cur.fetchall()
    n = norm_product_name(name)
    toks = set(n.split())
    code = (code or "").strip().lower()
    out = []
    for r in rows:
        if isinstance(r, dict):
            pid, pcode, pname, grp, uom, active = r["id"], r["code"], r["name"], r["group_type"], r["uom"], r["active"]
        else:
            pid, pcode, pname, grp, uom, active = r
        if exclude_id and int(pid) == int(exclude_id):
            continue
        m = None; score = 0.0
        if code and (pcode or "").strip().lower() == code:
            m, score = "code", 1.0
        elif n:
            pn = norm_product_name(pname)
            if pn == n:
                m, score = "exact", 1.0
            else:
                ptoks = set(pn.split())
                ratio = difflib.SequenceMatcher(None, n, pn).ratio()
                contain = len(toks) >= 2 and len(ptoks) >= 2 and (toks <= ptoks or ptoks <= toks)
                if ratio >= 0.86 or contain:
                    m, score = "similar", max(ratio, 0.8 if contain else 0)
        if m:
            out.append({"id": pid, "code": pcode, "name": pname, "group_type": grp, "uom": uom,
                        "active": int(active or 0), "match": m, "score": round(score, 2)})
    order = {"code": 0, "exact": 1, "similar": 2}
    out.sort(key=lambda x: (order[x["match"]], -x["score"], -x["active"]))
    return out[:limit]

def _dup_message(matches):
    lab = {"code": "trùng mã", "exact": "trùng tên", "similar": "tên gần giống"}
    lines = [f"• Mã {m['code']} — {m['name']} ({lab[m['match']]}{'' if m['active'] else ', đã ngừng dùng'})" for m in matches]
    return "Có sản phẩm trùng / gần giống:\n" + "\n".join(lines)

@app.route("/wms/api/products/check-duplicate")
def api_check_product_duplicate():
    if not logged_in(): return jsonify({"ok":False}), 401
    c = get_db(); cur = c.cursor(dictionary=True)
    try:
        m = find_similar_products(cur, request.args.get("name",""), request.args.get("code"), request.args.get("exclude_id"))
    finally:
        cur.close(); c.close()
    return jsonify({"ok":True, "matches": m})

@app.route("/wms/api/products/duplicates")
def api_product_duplicate_report():
    """Bao cao san pham nghi trung trong du lieu hien co (nhom theo ten chuan hoa / gan giong)."""
    if not logged_in(): return jsonify({"ok":False}), 401
    c = get_db(); cur = c.cursor(dictionary=True)
    try:
        cur.execute("""SELECT p.id, p.code, p.name, p.group_type, p.uom, p.active,
                (SELECT COALESCE(SUM(quantity),0) FROM stock_balance sb WHERE sb.product_id=p.id) as qty,
                (SELECT COUNT(*) FROM serial_items si WHERE si.product_id=p.id) as serials
            FROM products p WHERE p.active=1 ORDER BY p.name""")
        rows = cur.fetchall()
    finally:
        cur.close(); c.close()
    seen = set(); groups = []
    base = [(r["id"], r["code"], r["name"], r["group_type"], r["uom"], r["active"]) for r in rows]
    info = {r["id"]: r for r in rows}
    for r in rows:
        if r["id"] in seen: continue
        ms = find_similar_products(None, r["name"], None, r["id"], limit=20, rows=base)
        ms = [m for m in ms if m["id"] not in seen]
        if not ms: continue
        grp = [r] + [info[m["id"]] for m in ms]
        for g in grp: seen.add(g["id"])
        kind = "exact" if any(m["match"] == "exact" for m in ms) else "similar"
        groups.append({"kind": kind, "items": [{"id": g["id"], "code": g["code"], "name": g["name"], "group_type": g["group_type"],
            "uom": g["uom"], "qty": float(g["qty"] or 0), "serials": int(g["serials"] or 0)} for g in grp]})
    groups.sort(key=lambda g: (g["kind"] != "exact", g["items"][0]["name"]))
    return jsonify({"ok":True, "groups": groups})

@app.route("/wms/api/products", methods=["POST"])
def api_add_product():
    if not logged_in(): return jsonify({"ok":False}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    d = request.json
    try:
        c = get_db(); cur = c.cursor()
        # Tự sinh mã sản phẩm nếu không có
        code = d.get("code","").strip()
        if not code:
            group = d.get("group_type","A")
            prefix = {"A":"PRD-A","B":"PRD-B","C":"PRD-C","D":"PRD-D"}.get(group,"PRD")
            cur.execute("SELECT COALESCE(MAX(CAST(SUBSTRING(code,7) AS UNSIGNED)),0)+1 as n FROM products WHERE code LIKE %s", (prefix+"-%",))
            row = cur.fetchone()
            n = row[0] if row else 1
            code = prefix + "-" + str(n).zfill(3)
        cur2 = c.cursor(dictionary=True)
        dups = find_similar_products(cur2, d.get("name",""), d.get("code"))
        cur2.close()
        if any(m["match"] == "code" for m in dups):
            cur.close(); c.close()
            return jsonify({"ok":False, "error": f"Mã {code} đã tồn tại — không thể tạo trùng mã.", "duplicate": True, "matches": dups})
        if dups and not d.get("force"):
            cur.close(); c.close()
            return jsonify({"ok":False, "duplicate": True, "matches": dups, "error": _dup_message(dups)})
        cat_id = d.get("category_id") or None
        cur.execute("""INSERT INTO products (code,name,group_type,uom,uom_secondary,
            is_serialized,track_length,category_id,min_stock,max_stock)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (code, d["name"], d["group_type"], d["uom"],
             d.get("uom_secondary",""), 1 if d["group_type"]=="A" else 0,
             1 if d["group_type"]=="C" else 0,
             cat_id, 0, 0))
        new_id = cur.lastrowid
        c.commit(); cur.close(); c.close()
        log_action(f"Add product {code}" + (" (đã xác nhận dù trùng/gần giống)" if dups else ""), "products", new_id)
        return jsonify({"ok":True, "id": new_id, "code": code})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/products/<int:pid>", methods=["PUT"])
def api_edit_product(pid):
    if not logged_in(): return jsonify({"ok":False}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    d = request.json
    try:
        c = get_db(); cur = c.cursor()
        if not d.get("force"):
            cur2 = c.cursor(dictionary=True)
            dups = [m for m in find_similar_products(cur2, d.get("name",""), None, pid) if m["match"] != "code"]
            cur2.close()
            if dups:
                cur.close(); c.close()
                return jsonify({"ok":False, "duplicate": True, "matches": dups, "error": _dup_message(dups)})
        cur.execute("""UPDATE products SET name=%s,group_type=%s,uom=%s,
            uom_secondary=%s,category_id=%s WHERE id=%s""",
            (d["name"],d["group_type"],d.get("uom","cái"),
             d.get("uom_secondary",""), d.get("category_id") or None, pid))
        c.commit(); cur.close(); c.close()
        log_action(f"Edit product {pid}", "products", pid)
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/products/<int:pid>", methods=["DELETE"])
def api_del_product(pid):
    if not logged_in(): return jsonify({"ok":False}), 401
    if get_role() not in ['admin','director','accountant']: return jsonify({"ok":False,"error":"Không có quyền"}), 403
    try:
        c = get_db(); cur = c.cursor()
        # Kiểm tra có trong movement_lines không
        cur.execute("SELECT COUNT(*) as n FROM movement_lines WHERE product_id=%s", (pid,))
        if cur.fetchone()[0] > 0:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Không thể xóa — sản phẩm đã có trong phiếu nhập/xuất kho"})
        # Kiểm tra có serial_items không
        cur.execute("SELECT COUNT(*) as n FROM serial_items WHERE product_id=%s", (pid,))
        if cur.fetchone()[0] > 0:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Không thể xóa — sản phẩm đã có thiết bị serial trong hệ thống"})
        # Kiểm tra có stock_balance không
        cur.execute("SELECT COUNT(*) as n FROM stock_balance WHERE product_id=%s AND quantity>0", (pid,))
        if cur.fetchone()[0] > 0:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Không thể xóa — sản phẩm đang có tồn kho"})
        # Kiểm tra có cable_rolls không
        cur.execute("SELECT COUNT(*) as n FROM cable_rolls WHERE product_id=%s AND length_remaining>0", (pid,))
        if cur.fetchone()[0] > 0:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Không thể xóa — sản phẩm đang có cuộn cáp trong kho"})
        # Xóa hẳn nếu không có liên quan
        cur.execute("DELETE FROM products WHERE id=%s", (pid,))
        c.commit(); cur.close(); c.close()
        log_action(f"Delete product {pid}", "products", pid)
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

# ── THUE BAO DICH VU DAU VAO (Nhom san pham stock_mode='subscription') ──

@app.route("/wms/subscriptions")
def subscriptions_page():
    if not logged_in(): return redirect("/wms/login")
    if get_role() in ['technician','noc','rma','team_leader']: return redirect("/wms/dashboard")
    c = get_db(); cur = c.cursor(dictionary=True)
    cur.execute("""SELECT s.*, p.code AS product_code, p.name AS product_name,
        sup.name AS supplier_name,
        DATEDIFF(s.end_date, CURDATE()) AS days_left
        FROM input_subscriptions s
        JOIN products p ON s.product_id=p.id
        LEFT JOIN suppliers sup ON s.supplier_id=sup.id
        ORDER BY (s.status='active') DESC, s.end_date ASC""")
    rows = cur.fetchall()
    cur.close(); c.close()
    return render("main.html", page="subscriptions", rows=rows, **base_ctx(), error=None)


@app.route("/wms/api/subscriptions/export")
def api_export_subscriptions():
    if not logged_in(): return jsonify({"ok":False}), 401
    if get_role() in ['technician','noc','rma','team_leader']: return jsonify({"ok":False}), 403
    c = get_db(); cur = c.cursor(dictionary=True)
    cur.execute("""SELECT s.*, p.code AS product_code, p.name AS product_name,
        sup.name AS supplier_name,
        DATEDIFF(s.end_date, CURDATE()) AS days_left
        FROM input_subscriptions s
        JOIN products p ON s.product_id=p.id
        LEFT JOIN suppliers sup ON s.supplier_id=sup.id
        ORDER BY (s.status='active') DESC, s.end_date ASC""")
    rows = cur.fetchall(); cur.close(); c.close()
    def status_label(r):
        if r.get("status") == "cancelled": return "Đã hủy"
        dl = r.get("days_left")
        if dl is not None and dl < 0: return "Hết hạn"
        if dl is not None and dl <= 30: return f"Sắp hết hạn ({dl} ngày)"
        return "Đang dùng"
    return export_xlsx_response("Thuê bao", [
        ("Mã HĐ/Gói","contract_no"), ("Sản phẩm","product_name"), ("Mã SP","product_code"),
        ("Nhà cung cấp","supplier_name"), ("Kỳ hạn (tháng)","term_months"),
        ("Bắt đầu", lambda r: str(r.get("start_date") or "")),
        ("Hết hạn", lambda r: str(r.get("end_date") or "")),
        ("Chi phí/tháng","monthly_cost"), ("Trạng thái", status_label),
        ("Ngày tạo", lambda r: str(r.get("created_at") or "")),
    ], rows, "thue_bao.xlsx")

@app.route("/wms/api/subscriptions/<int:sid>/renew", methods=["POST"])
def api_renew_subscription(sid):
    if not logged_in(): return jsonify({"ok":False}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    d = request.json
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("SELECT * FROM input_subscriptions WHERE id=%s", (sid,))
        old = cur.fetchone()
        if not old:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Không tìm thấy gói thuê bao"})
        term_months = int(d.get("term_months") or old["term_months"] or 12)
        monthly_cost = float(d.get("monthly_cost") if d.get("monthly_cost") not in (None,"") else old["monthly_cost"])
        contract_no = d.get("contract_no") or old["contract_no"]
        start_date = d.get("start_date") or old["end_date"].isoformat()
        cur2 = c.cursor()
        cur2.execute("""INSERT INTO input_subscriptions
            (product_id,supplier_id,warehouse_id,contract_no,term_months,start_date,end_date,monthly_cost,status,notes)
            VALUES (%s,%s,%s,%s,%s,%s,DATE_ADD(%s, INTERVAL %s MONTH),%s,'active',%s)""",
            (old["product_id"], old["supplier_id"], old["warehouse_id"], contract_no,
             term_months, start_date, start_date, term_months, monthly_cost,
             f"Gia hạn từ gói #{sid}"))
        new_id = cur2.lastrowid
        c.commit(); cur.close(); cur2.close(); c.close()
        log_action(f"Gia hạn thuê bao #{sid} -> #{new_id}", "input_subscriptions", new_id)
        return jsonify({"ok":True,"new_id":new_id})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/subscriptions/<int:sid>/cancel", methods=["POST"])
def api_cancel_subscription(sid):
    if not logged_in(): return jsonify({"ok":False}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("UPDATE input_subscriptions SET status='cancelled' WHERE id=%s", (sid,))
        c.commit(); cur.close(); c.close()
        log_action(f"Hủy thuê bao #{sid}", "input_subscriptions", sid)
        return jsonify({"ok":True})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})

# ── DON VI TINH (UoM master data) ──

@app.route("/wms/uoms")
def uoms_page():
    if not logged_in(): return redirect("/wms/login")
    if not is_super(): return redirect("/wms/dashboard")
    c = get_db(); cur = c.cursor(dictionary=True)
    cur.execute("""SELECT u.*,
        (SELECT COUNT(*) FROM products WHERE uom COLLATE utf8mb4_general_ci = u.name) AS prod_count
        FROM units_of_measure u ORDER BY u.sort_order, u.name""")
    rows = cur.fetchall()
    cur.close(); c.close()
    return render("main.html", page="uoms", rows=rows, **base_ctx(), error=None)

@app.route("/wms/api/uoms", methods=["POST"])
def api_add_uom():
    if not logged_in() or not is_super(): return jsonify({"ok":False}), 401
    d = request.json
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("INSERT INTO units_of_measure (name,sort_order) VALUES (%s,%s)",
            (d["name"].strip(), int(d.get("sort_order",0) or 0)))
        new_id = cur.lastrowid
        c.commit(); cur.close(); c.close()
        log_action(f"Thêm đơn vị tính {d['name']}", "units_of_measure", new_id)
        return jsonify({"ok":True})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/uoms/<int:uid>", methods=["PUT"])
def api_edit_uom(uid):
    if not logged_in() or not is_super(): return jsonify({"ok":False}), 401
    d = request.json
    try:
        c = get_db(); cur = c.cursor()
        if d.get("activate"):
            cur.execute("UPDATE units_of_measure SET active=1 WHERE id=%s", (uid,))
        else:
            cur.execute("UPDATE units_of_measure SET name=%s,sort_order=%s WHERE id=%s",
                (d["name"].strip(), int(d.get("sort_order",0) or 0), uid))
        c.commit(); cur.close(); c.close()
        log_action(f"Cập nhật đơn vị tính #{uid}", "units_of_measure", uid)
        return jsonify({"ok":True})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/uoms/<int:uid>", methods=["DELETE"])
def api_del_uom(uid):
    if not logged_in() or not is_super(): return jsonify({"ok":False}), 401
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("SELECT name FROM units_of_measure WHERE id=%s", (uid,))
        u = cur.fetchone()
        if not u:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Không tìm thấy đơn vị tính"})
        cur.execute("SELECT COUNT(*) as n FROM products WHERE uom=%s", (u["name"],))
        n = cur.fetchone()["n"]
        if n > 0:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Đơn vị tính đang được sản phẩm sử dụng, không thể ẩn"})
        cur2 = c.cursor()
        cur2.execute("UPDATE units_of_measure SET active=0 WHERE id=%s", (uid,))
        c.commit(); cur.close(); cur2.close(); c.close()
        log_action(f"Ẩn đơn vị tính #{uid}", "units_of_measure", uid)
        return jsonify({"ok":True})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})

# ── API: SUPPLIERS ────────────────────────────────────

@app.route("/wms/api/suppliers/<int:sid>", methods=["DELETE"])
def api_del_supplier(sid):
    if not logged_in(): return jsonify({"ok":False}), 401
    if get_role() not in ['admin','director','accountant']: return jsonify({"ok":False,"error":"Không có quyền"}), 403
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("UPDATE suppliers SET active=0 WHERE id=%s", (sid,))
        c.commit(); cur.close(); c.close()
        log_action(f"Delete supplier {sid}", "suppliers", sid)
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/suppliers/<int:sid>", methods=["PUT"])
def api_edit_supplier(sid):
    if not logged_in(): return jsonify({"ok":False}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    role = get_role()
    if role not in ['admin','director','sales','sales_manager','accountant','team_leader','coordinator']:
        return jsonify({"ok":False,"error":"Không có quyền"}), 403
    d = request.json
    try:
        c = get_db(); cur = c.cursor()
        tax_code = d.get("tax_code","").strip()
        if tax_code:
            cur.execute("SELECT id FROM suppliers WHERE tax_code=%s AND id!=%s AND active=1", (tax_code, sid))
            if cur.fetchone():
                return jsonify({"ok":False,"error":f"Mã số thuế {tax_code} đã thuộc NCC khác"})
        cur.execute("""UPDATE suppliers SET name=%s, tax_code=%s, phone=%s, email=%s,
            address=%s, contact_person=%s, website=%s WHERE id=%s""",
            (d["name"], tax_code, d.get("phone",""), d.get("email",""),
             d.get("address",""), d.get("contact_person",""), d.get("website",""), sid))
        c.commit(); cur.close(); c.close()
        log_action(f"Edit supplier {sid}", "suppliers", sid)
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/suppliers", methods=["POST"])
def api_add_supplier():
    if not logged_in(): return jsonify({"ok":False}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    d = request.json
    try:
        c = get_db(); cur = c.cursor()
        # Tự sinh mã NCC
        cur.execute("SELECT COALESCE(MAX(CAST(SUBSTRING(code,5) AS UNSIGNED)),0)+1 as n FROM suppliers WHERE code LIKE 'NCC-%'")
        row = cur.fetchone()
        n = row[0] if row else 1
        tax_code = d.get("tax_code","").strip()
        # Sinh mã NCC tự động
        code = "NCC-" + str(n).zfill(3)
        # Kiểm tra trùng MST
        if tax_code:
            cur.execute("SELECT id FROM suppliers WHERE tax_code=%s AND active=1", (tax_code,))
            if cur.fetchone():
                return jsonify({"ok":False,"error":f"Mã số thuế {tax_code} đã tồn tại trong hệ thống"})
        cur.execute("""INSERT INTO suppliers (code,tax_code,name,phone,email,address,contact_person,website)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
            (code, tax_code, d["name"], d.get("phone",""),
             d.get("email",""), d.get("address",""),
             d.get("contact_person",""), d.get("website","")))
        c.commit(); cur.close(); c.close()
        log_action(f"Add supplier {code}", "suppliers")
        return jsonify({"ok":True, "code":code})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

# ── API: INBOUND (Nhập kho) ───────────────────────────

@app.route("/wms/api/inbound", methods=["POST"])
def api_inbound():
    if not logged_in(): return jsonify({"ok":False}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    if get_role() not in ['admin','director','warehouse_central','warehouse_branch','coordinator','team_leader','accountant']:
        return jsonify({"ok":False,"error":"Không có quyền nhập kho"}), 403
    d = request.json
    scoped_wh = get_scoped_warehouse()
    if scoped_wh is not None and int(d.get("warehouse_id",0) or 0) != int(scoped_wh):
        return jsonify({"ok":False,"error":"Tài khoản của bạn chỉ được phép nhập kho vào kho đã được gán — vui lòng chọn đúng kho của mình"}), 403
    try:
        # Phieu nhap: Luu nhap chi luu noi dung, khong ghi ton kho; gui phieu nhap ghi de len chinh phieu do
        # (lwt/wms/movement_drafts.py)
        _dr = movement_draft("inbound", d)
        if _dr is not None:
            return _dr
        c = get_db(); cur = c.cursor()
        doc_no = d.get("_draft_doc_no") or gen_doc_no("IN")
        status = d.get("status","confirmed")
        if d.get("_draft_mov_id"):
            mov_id = d["_draft_mov_id"]
            cur.execute("""UPDATE stock_movements SET to_warehouse_id=%s, supplier_id=%s, ref_doc=%s, status=%s, notes=%s,
                draft_data=NULL WHERE id=%s AND status='draft'""",
                (d["warehouse_id"], d.get("supplier_id"), d.get("ref_doc",""), status, d.get("notes",""), mov_id))
            if cur.rowcount != 1:
                c.rollback(); cur.close(); c.close()
                return jsonify({"ok":False,"error":"Phiếu nháp đã được gửi / xác nhận ở nơi khác"}), 409
        else:
            cur.execute("""INSERT INTO stock_movements
                (doc_no,type,to_warehouse_id,supplier_id,ref_doc,status,notes,created_by)
                VALUES (%s,'inbound',%s,%s,%s,%s,%s,%s)""",
                (doc_no, d["warehouse_id"], d.get("supplier_id"),
                 d.get("ref_doc",""), status, d.get("notes",""), session["user_id"]))
            mov_id = cur.lastrowid

        for line in d.get("lines",[]):
            product_id = line["product_id"]
            cur.execute("SELECT group_type FROM products WHERE id=%s", (product_id,))
            prod = cur.fetchone()
            if not prod: continue
            group = prod[0]

            if group == "A":
                for serial in line.get("serials",[]):
                    serial_no = normalize_serial(serial.get("serial"))
                    if not serial_no:
                        cur.close(); c.close()
                        return jsonify({"ok":False,"error":f"Serial \"{serial.get('serial','')}\" sai định dạng (chỉ được chữ/số và dấu \"-\", phải bắt đầu bằng chữ/số)"})
                    try:
                        cur.execute("""INSERT INTO serial_items
                            (product_id,serial,mac,warehouse_id,status,lot_no,warranty_until)
                            VALUES (%s,%s,%s,%s,'in_stock',%s,%s)""",
                            (product_id, serial_no, serial.get("mac",""),
                             d["warehouse_id"], line.get("lot_no",""),
                             line.get("warranty_until") or None))
                    except mysql.connector.errors.IntegrityError as ie:
                        # Serial da ton tai trong he thong (unique constraint
                        # uq_serial) - tra loi de hieu thay vi lo loi SQL tho
                        # ra man hinh, kem thong tin serial do dang o dau de
                        # nguoi dung biet cach xu ly (VD: nhap nham lan 2, hay
                        # thiet bi thuc su da co trong kho khac/da lap dat...).
                        if ie.errno == 1062 or "uq_serial" in str(ie).lower() or "Duplicate entry" in str(ie):
                            cur2x = c.cursor(dictionary=True)
                            cur2x.execute("""SELECT si.status, w.name as wh_name, p.name as product_name
                                FROM serial_items si
                                LEFT JOIN warehouses w ON si.warehouse_id=w.id
                                LEFT JOIN products p ON si.product_id=p.id
                                WHERE si.serial=%s LIMIT 1""", (serial_no,))
                            exist = cur2x.fetchone()
                            cur2x.close(); cur.close(); c.close()
                            status_vn = {"in_stock":"còn trong kho","allocated":"đang giữ bởi KTV",
                                "in_transit":"đang trên đường chuyển kho","installed":"đã lắp đặt cho khách hàng",
                                "recovered":"đã thu hồi","rma":"đang bảo hành/RMA","disposed":"đã thanh lý"}.get(
                                exist["status"] if exist else None, exist["status"] if exist else "không rõ")
                            if exist:
                                return jsonify({"ok":False,"error":f"Serial \"{serial_no}\" đã tồn tại trong hệ thống ({exist['product_name'] or ''}, hiện {status_vn}{' tại kho ' + exist['wh_name'] if exist['wh_name'] else ''}) — không thể nhập trùng, vui lòng kiểm tra lại serial."})
                            return jsonify({"ok":False,"error":f"Serial \"{serial_no}\" đã tồn tại trong hệ thống — không thể nhập trùng, vui lòng kiểm tra lại serial."})
                        cur.close(); c.close()
                        return jsonify({"ok":False,"error":f"Lỗi khi nhập serial \"{serial_no}\": {ie}"})
                    si_id = cur.lastrowid
                    cur.execute("INSERT INTO movement_lines (movement_id,product_id,serial_item_id,quantity) VALUES (%s,%s,%s,1)",
                        (mov_id, product_id, si_id))
            elif group == "C":
                roll_code = f"ROLL-{doc_no}-{product_id}"
                length = float(line.get("length",0))
                cur.execute("""INSERT INTO cable_rolls (roll_code,product_id,warehouse_id,length_initial,length_remaining,lot_no)
                    VALUES (%s,%s,%s,%s,%s,%s)""",
                    (roll_code, product_id, d["warehouse_id"], length, length, line.get("lot_no","")))
                roll_id = cur.lastrowid
                cur.execute("INSERT INTO movement_lines (movement_id,product_id,cable_roll_id,length_used) VALUES (%s,%s,%s,%s)",
                    (mov_id, product_id, roll_id, length))
            elif group == "D":
                term_months = int(line.get("term_months",12) or 12)
                start_date = line.get("start_date") or datetime.date.today().isoformat()
                monthly_cost = float(line.get("monthly_cost",0) or 0)
                cur.execute("""INSERT INTO input_subscriptions
                    (product_id,supplier_id,warehouse_id,contract_no,term_months,start_date,end_date,monthly_cost,status,notes)
                    VALUES (%s,%s,%s,%s,%s,%s,DATE_ADD(%s, INTERVAL %s MONTH),%s,'active',%s)""",
                    (product_id, d.get("supplier_id"), d["warehouse_id"], line.get("contract_no",""),
                     term_months, start_date, start_date, term_months, monthly_cost, line.get("notes","")))
                sub_id = cur.lastrowid
                cur.execute("INSERT INTO movement_lines (movement_id,product_id,subscription_id,quantity) VALUES (%s,%s,%s,1)",
                    (mov_id, product_id, sub_id))
            else:
                qty = float(line.get("quantity",0))
                _qe = qty_unit_error(cur, product_id, qty)
                if _qe:
                    c.rollback(); cur.close(); c.close()
                    return jsonify({"ok":False,"error":_qe})
                cur.execute("""INSERT INTO stock_balance (product_id,warehouse_id,lot_no,quantity)
                    VALUES (%s,%s,%s,%s)
                    ON DUPLICATE KEY UPDATE quantity=quantity+%s""",
                    (product_id, d["warehouse_id"], line.get("lot_no",""), qty, qty))
                cur.execute("INSERT INTO movement_lines (movement_id,product_id,quantity,lot_no) VALUES (%s,%s,%s,%s)",
                    (mov_id, product_id, qty, line.get("lot_no","")))

        c.commit(); cur.close(); c.close()
        log_action(f"Inbound {doc_no}", "stock_movements", mov_id)
        return jsonify({"ok":True,"doc_no":doc_no,"movement_id":mov_id})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})

# ── API: OUTBOUND (Xuất cấp phát) ────────────────────

@app.route("/wms/api/outbound", methods=["POST"])
def api_outbound():
    if not logged_in(): return jsonify({"ok":False}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    if get_role() not in ['admin','director','warehouse_central','warehouse_branch','coordinator','team_leader','accountant']:
        return jsonify({"ok":False,"error":"Không có quyền xuất kho"}), 403
    # Kế toán và warehouse_central mới được thao tác kho tổng
    # Các role khác chỉ xuất từ kho của mình
    d = request.json
    scoped_wh = get_scoped_warehouse()
    if scoped_wh is not None and int(d.get("from_warehouse_id",0) or 0) != int(scoped_wh):
        return jsonify({"ok":False,"error":"Tài khoản của bạn chỉ được phép xuất kho từ kho đã được gán — vui lòng chọn đúng kho của mình"}), 403
    try:
        c = get_db(); cur = c.cursor()
        from_wh = d["from_warehouse_id"]
        to_wh = d.get("to_warehouse_id")
        # KTV dang so huu kho di dong dich (neu co) - dung de gan dung nguoi
        # giu serial ngay khi xuat THANG (khong qua in_transit). Xem
        # _tech_for_mobile_warehouse (hotfix60) - truoc day cot nay luon bi
        # bo trong (gan tu d.get("technician_id") la 1 field UI khong bao
        # gio gui len).
        assigned_tech_id = _tech_for_mobile_warehouse(cur, to_wh) if to_wh else None
        # Rang buoc kho cha-con: chi cho dieu chuyen giua kho cha va kho con
        # TRUC TIEP cua no (cau hinh "Kho cha" trong Danh muc kho). Khong ap
        # dung khi khong co kho dich (xuat tieu hao/thanh ly...) hoac xuat
        # ngay trong cung 1 kho.
        if to_wh and int(to_wh) != int(from_wh):
            cur.execute("SELECT id, parent_id FROM warehouses WHERE id IN (%s,%s)", (from_wh, to_wh))
            wh_parents = {row[0]: row[1] for row in cur.fetchall()}
            from_parent = wh_parents.get(int(from_wh))
            to_parent = wh_parents.get(int(to_wh))
            if not (to_parent == int(from_wh) or from_parent == int(to_wh)):
                cur.close(); c.close()
                return jsonify({"ok":False,"error":"Chỉ được điều chuyển giữa kho cha và kho con trực tiếp của nó — vui lòng cấu hình đúng \"Kho cha\" trong Danh mục kho trước khi điều chuyển"})
        # Phieu nhap: Luu nhap chi luu noi dung, khong tru ton kho (lwt/wms/movement_drafts.py)
        _dr = movement_draft("outbound", d)
        if _dr is not None:
            cur.close(); c.close()
            return _dr
        doc_no = d.get("_draft_doc_no") or gen_doc_no("OUT")
        status = d.get("status","confirmed")
        # Neu phieu co kho/KTV nhan (to_warehouse_id) va dang xuat luon (khong
        # phai luu nhap), chuyen sang trang thai 'in_transit' - hang da roi
        # kho nguon nhung CHUA duoc ghi nhan vao ton kho/serial cua ben nhan
        # cho den khi ben nhan bam "Chap nhan" (xem api_accept_movement).
        # Xuat khong co kho nhan (tieu hao/thanh ly...) giu nguyen hanh vi cu.
        if status == "confirmed" and to_wh:
            status = "in_transit"
        if d.get("_draft_mov_id"):
            mov_id = d["_draft_mov_id"]
            cur.execute("""UPDATE stock_movements SET from_warehouse_id=%s, to_warehouse_id=%s, ref_doc=%s, status=%s, notes=%s,
                draft_data=NULL WHERE id=%s AND status='draft'""",
                (d["from_warehouse_id"], d.get("to_warehouse_id"), d.get("ref_doc",""), status, d.get("notes",""), mov_id))
            if cur.rowcount != 1:
                c.rollback(); cur.close(); c.close()
                return jsonify({"ok":False,"error":"Phiếu nháp đã được gửi / xác nhận ở nơi khác"}), 409
        else:
            cur.execute("""INSERT INTO stock_movements
                (doc_no,type,from_warehouse_id,to_warehouse_id,ref_doc,status,notes,created_by)
                VALUES (%s,'outbound',%s,%s,%s,%s,%s,%s)""",
                (doc_no, d["from_warehouse_id"], d.get("to_warehouse_id"),
                 d.get("ref_doc",""), status, d.get("notes",""), session["user_id"]))
            mov_id = cur.lastrowid

        for line in d.get("lines",[]):
            product_id = line["product_id"]
            # Xac dinh CACH THEO DOI (serial/qty/cable...) qua product_groups,
            # khong con dua cung vao chu cai nhom (A/B/C/D...) nua - de xuat
            # kho hoat dong dung cho MOI nhom san pham, ke ca nhom moi tao.
            cur.execute("""SELECT p.group_type, pg.stock_mode FROM products p
                LEFT JOIN product_groups pg ON p.group_type=pg.code WHERE p.id=%s""", (product_id,))
            prod = cur.fetchone()
            if not prod: continue
            stock_mode = prod[1] or ("serial" if prod[0] == "A" else "qty")

            if stock_mode == "serial":
                for serial_id in line.get("serial_ids",[]):
                    if status == "in_transit":
                        # Cho ben nhan xac nhan - CHUA doi kho cua serial,
                        # chi danh dau dang tren duong di.
                        cur.execute("UPDATE serial_items SET status='in_transit' WHERE id=%s", (serial_id,))
                    else:
                        cur.execute("""UPDATE serial_items SET status='allocated',
                            warehouse_id=%s, technician_user_id=%s WHERE id=%s""",
                            (d.get("to_warehouse_id"), assigned_tech_id, serial_id))
                    cur.execute("INSERT INTO movement_lines (movement_id,product_id,serial_item_id,quantity) VALUES (%s,%s,%s,1)",
                        (mov_id, product_id, serial_id))
            elif stock_mode == "cable":
                # Xuat theo chieu dai: tru dan (FIFO - cuon con nhieu nhat
                # truoc) tren cac cuon con hang trong DUNG kho nguon, cho den
                # khi du chieu dai yeu cau; ghi 1 dong movement_lines rieng
                # cho MOI cuon bi tru (de truy vet dung cuon nao da xuat).
                need = float(line.get("length",0) or 0)
                if need <= 0:
                    continue
                cur.execute("""SELECT id, length_remaining FROM cable_rolls
                    WHERE product_id=%s AND warehouse_id=%s AND status='active' AND length_remaining>0
                    ORDER BY length_remaining DESC""", (product_id, d["from_warehouse_id"]))
                rolls = cur.fetchall()
                total_avail = sum(float(r[1]) for r in rolls)
                if total_avail < need:
                    cur.close(); c.close()
                    return jsonify({"ok":False,"error":f"Không đủ chiều dài cáp trong kho nguồn (cần {need}m, còn {total_avail}m)"})
                remaining = need
                for roll_id, roll_len in rolls:
                    if remaining <= 0: break
                    take = min(float(roll_len), remaining)
                    cur.execute("UPDATE cable_rolls SET length_remaining=length_remaining-%s WHERE id=%s", (take, roll_id))
                    cur.execute("INSERT INTO movement_lines (movement_id,product_id,cable_roll_id,length_used) VALUES (%s,%s,%s,%s)",
                        (mov_id, product_id, roll_id, take))
                    remaining -= take
            elif stock_mode == "subscription":
                # "Xuat kho" doi voi thue bao input = gan goi thue bao dang
                # active nay cho 1 WO/cong trinh cu the (ref_doc cua chinh
                # phieu xuat nay dung lam thong tin truy vet, KHONG doi
                # status cua input_subscriptions - goi van "active" ve mat
                # hop dong voi NCC, chi la da duoc cap phat su dung).
                sub_id = line.get("subscription_id")
                if not sub_id: continue
                cur.execute("SELECT id FROM input_subscriptions WHERE id=%s AND status='active'", (sub_id,))
                if not cur.fetchone():
                    cur.close(); c.close()
                    return jsonify({"ok":False,"error":"Thuê bao không hợp lệ hoặc không còn active"})
                cur.execute("INSERT INTO movement_lines (movement_id,product_id,subscription_id,quantity) VALUES (%s,%s,%s,1)",
                    (mov_id, product_id, sub_id))
            else:
                qty = float(line.get("quantity",0))
                _qe = qty_unit_error(cur, product_id, qty)
                if _qe:
                    c.rollback(); cur.close(); c.close()
                    return jsonify({"ok":False,"error":_qe})
                # Khong duoc xuat vuot so luong dang thuc su co trong DUNG
                # kho nguon - truoc day UPDATE thang khong kiem tra truoc,
                # co the lam quantity am ma khong bao loi gi ca.
                cur.execute("SELECT quantity FROM stock_balance WHERE product_id=%s AND warehouse_id=%s",
                    (product_id, d["from_warehouse_id"]))
                bal_row = cur.fetchone()
                avail = float(bal_row[0]) if bal_row else 0.0
                if qty > avail:
                    cur.close(); c.close()
                    return jsonify({"ok":False,"error":f"Không đủ số lượng trong kho nguồn (cần {qty}, còn {avail})"})
                # Kho nguon bi tru ngay (hang da roi kho vat ly) - kho dich
                # (neu co) CHI duoc cong khi ben nhan bam Chap nhan.
                cur.execute("UPDATE stock_balance SET quantity=quantity-%s WHERE product_id=%s AND warehouse_id=%s",
                    (qty, product_id, d["from_warehouse_id"]))
                cur.execute("INSERT INTO movement_lines (movement_id,product_id,quantity,lot_no) VALUES (%s,%s,%s,%s)",
                    (mov_id, product_id, qty, line.get("lot_no","")))

        # Phieu xuat lap tu Yeu cau xuat kho cua WO ky thuat (lwt/wms/stock_requests.py)
        if d.get("stock_request_id"):
            _cd = c.cursor(dictionary=True)
            stock_request_issue(_cd, int(d["stock_request_id"]), mov_id, d.get("lines") or [])
            _cd.close()
        c.commit(); cur.close(); c.close()
        log_action(f"Outbound {doc_no}", "stock_movements", mov_id)
        return jsonify({"ok":True,"doc_no":doc_no,"movement_id":mov_id})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})

def _can_act_on_receiving_warehouse(to_warehouse_id):
    """Chi Admin/Kho tong, hoac dung nguoi/kho dang duoc gan lam kho nhan
    (session warehouse_id == to_warehouse_id cua phieu) moi duoc Chap nhan
    hoac Tu choi 1 phieu dang 'in_transit'."""
    if is_super() or get_role() == 'warehouse_central':
        return True
    my_wh = session.get('warehouse_id')
    return bool(my_wh) and to_warehouse_id and int(my_wh) == int(to_warehouse_id)

@app.route("/wms/api/movements/<int:mov_id>/accept", methods=["POST"])
def api_accept_movement(mov_id):
    """Kho/KTV nhan bam XAC NHAN da nhan duoc hang cho 1 phieu dang
    'in_transit': luc nay moi thuc su ghi nhan ton kho/serial vao ben nhan."""
    if not logged_in(): return jsonify({"ok":False}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("SELECT * FROM stock_movements WHERE id=%s", (mov_id,))
        mov = cur.fetchone()
        if not mov:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Không tìm thấy phiếu"})
        if mov["status"] != "in_transit":
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Phiếu không ở trạng thái chờ xác nhận"})
        if not _can_act_on_receiving_warehouse(mov["to_warehouse_id"]):
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Chỉ kho/KTV nhận hàng (hoặc Admin/Kho tổng) mới được xác nhận phiếu này"}), 403

        # Xac dinh dung trang thai cho serial khi VE toi kho nhan: neu kho
        # nhan la kho "thuc" (Kho tong/Chi nhanh/Thu hoi/Bao hanh/Thanh ly)
        # thi thiet bi tro lai TON KHO binh thuong (in_stock) - san sang cap
        # phat tiep; CHI khi kho nhan la "Kho di dong KTV" (type='mobile')
        # moi coi la da GIAO cho KTV giu de thi cong (allocated). Truoc day
        # LUON danh dau 'allocated' bat ke loai kho nhan la gi, gay tinh
        # trang serial dieu chuyen giua 2 kho thuc (vi du Kho bao hanh ->
        # Kho tong) van bao sai la "allocated" thay vi "in_stock".
        cur.execute("SELECT type FROM warehouses WHERE id=%s", (mov["to_warehouse_id"],))
        wh_row = cur.fetchone()
        wh_type = wh_row["type"] if wh_row else None
        serial_new_status = "allocated" if wh_type == "mobile" else "in_stock"
        # Gan dung KTV dang so huu kho di dong nhan hang (neu co) vao serial -
        # day la cho thuc su quyet dinh "ai dang giu thiet bi" cho phan lon
        # cac phieu (di qua in_transit roi duoc Chap nhan), truoc day KHONG
        # noi nao trong luong nay ghi nhan technician_user_id ca (xem
        # hotfix60). Ve kho khong phai di dong (vd tra lai kho chi nhanh) thi
        # None - dung, vi khong con KTV cu the nao giu nua.
        assigned_tech_id = _tech_for_mobile_warehouse(cur, mov["to_warehouse_id"]) if wh_type == "mobile" else None

        cur.execute("SELECT * FROM movement_lines WHERE movement_id=%s", (mov_id,))
        lines = cur.fetchall()
        cur2 = c.cursor()
        for l in lines:
            if l["serial_item_id"]:
                cur2.execute("UPDATE serial_items SET status=%s, warehouse_id=%s, technician_user_id=%s WHERE id=%s",
                    (serial_new_status, mov["to_warehouse_id"], assigned_tech_id, l["serial_item_id"]))
            elif l["cable_roll_id"]:
                cur2.execute("UPDATE cable_rolls SET warehouse_id=%s WHERE id=%s",
                    (mov["to_warehouse_id"], l["cable_roll_id"]))
            elif l["subscription_id"]:
                # THIEU truoc day: dieu chuyen "Thue bao input" giua 2 kho
                # (vi du Kho tong -> Kho Phong ky thuat) truoc gio KHONG cap
                # nhat input_subscriptions.warehouse_id, nen goi thue bao van
                # dung "thuoc ve" kho nguon sau khi ben nhan da Chap nhan -
                # khien kho nhan khong bao gio thay no o "Thue bao input" luc
                # xuat kho (api_subscriptions_active loc theo dung
                # warehouse_id). Dong thoi truoc day dong nay bi ROI xuong
                # nhanh else ben duoi, bi hieu nham la hang theo so luong va
                # ghi rac vao stock_balance. Nay cap nhat dung bang
                # input_subscriptions, KHONG dung stock_balance nua.
                cur2.execute("UPDATE input_subscriptions SET warehouse_id=%s WHERE id=%s",
                    (mov["to_warehouse_id"], l["subscription_id"]))
            else:
                qty = float(l["quantity"] or 0)
                if qty:
                    cur2.execute("""INSERT INTO stock_balance (product_id,warehouse_id,lot_no,quantity)
                        VALUES (%s,%s,%s,%s)
                        ON DUPLICATE KEY UPDATE quantity=quantity+%s""",
                        (l["product_id"], mov["to_warehouse_id"], l.get("lot_no","") or "", qty, qty))
        cur2.execute("UPDATE stock_movements SET status='confirmed', confirmed_by=%s, confirmed_at=NOW() WHERE id=%s",
            (session["user_id"], mov_id))
        c.commit(); cur.close(); cur2.close(); c.close()
        log_action(f"Xác nhận nhận hàng phiếu {mov['doc_no']}", "stock_movements", mov_id)
        return jsonify({"ok":True})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/movements/<int:mov_id>/reject", methods=["POST"])
def api_reject_movement(mov_id):
    """Kho/KTV nhan TU CHOI 1 phieu dang 'in_transit': hoan tra serial/ton
    kho ve dung kho nguon ban dau, phieu chuyen sang 'cancelled'."""
    if not logged_in(): return jsonify({"ok":False}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    d = request.json or {}
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("SELECT * FROM stock_movements WHERE id=%s", (mov_id,))
        mov = cur.fetchone()
        if not mov:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Không tìm thấy phiếu"})
        if mov["status"] != "in_transit":
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Phiếu không ở trạng thái chờ xác nhận"})
        if not _can_act_on_receiving_warehouse(mov["to_warehouse_id"]):
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Chỉ kho/KTV nhận hàng (hoặc Admin/Kho tổng) mới được từ chối phiếu này"}), 403

        cur.execute("SELECT * FROM movement_lines WHERE movement_id=%s", (mov_id,))
        lines = cur.fetchall()
        cur2 = c.cursor()
        for l in lines:
            if l["serial_item_id"]:
                cur2.execute("UPDATE serial_items SET status='in_stock' WHERE id=%s", (l["serial_item_id"],))
            elif l["cable_roll_id"]:
                pass  # cuon cap chua tung doi kho khi in_transit, khong can hoan tra
            elif l["subscription_id"]:
                pass  # thue bao input cung chua tung doi warehouse_id khi in_transit (chi doi luc Chap nhan), khong can hoan tra
            else:
                qty = float(l["quantity"] or 0)
                if qty:
                    cur2.execute("UPDATE stock_balance SET quantity=quantity+%s WHERE product_id=%s AND warehouse_id=%s",
                        (qty, l["product_id"], mov["from_warehouse_id"]))
        reason = (d.get("reason") or "").strip()
        note_suffix = f"\n[Từ chối bởi kho nhận] {reason}" if reason else "\n[Bị kho nhận từ chối]"
        cur2.execute("UPDATE stock_movements SET status='cancelled', notes=CONCAT(COALESCE(notes,''),%s) WHERE id=%s",
            (note_suffix, mov_id))
        c.commit(); cur.close(); cur2.close(); c.close()
        log_action(f"Từ chối nhận hàng phiếu {mov['doc_no']}", "stock_movements", mov_id)
        return jsonify({"ok":True})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})

# ── API: WORK ORDERS ──────────────────────────────────

@app.route("/wms/api/workorders", methods=["POST"])
def api_add_wo():
    if not logged_in(): return jsonify({"ok":False}), 401
    if get_role() not in TECH_ASSIGN_ROLES:
        return jsonify({"ok":False,"error":"Chỉ Admin, Trưởng nhóm hoặc Điều phối kỹ thuật mới được tạo WO kỹ thuật"}), 403
    d = request.json
    try:
        c = get_db(); cur = c.cursor()
        wo_code = d.get("wo_code") or gen_doc_no("WO")
        technician_id = d.get("technician_id") or None
        crm_wo_id = d.get("crm_wo_id") or None
        cur.execute("""INSERT INTO work_orders
            (wo_code,service_type_id,customer_name,customer_phone,address,technician_user_id,notes,crm_wo_id)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
            (wo_code, d["service_type_id"], d.get("customer_name",""),
             d.get("customer_phone",""), d.get("address",""),
             technician_id, d.get("notes",""), crm_wo_id))
        new_wo_id = cur.lastrowid
        if technician_id and crm_wo_id:
            # Dong bo KTV thuc hien ngay tu luc tao WO ky thuat sang WO kinh
            # doanh lien ket - de trang chi tiet WO kinh doanh (Phan cong)
            # khong bi hien "-" du WO ky thuat da co KTV thuc hien that.
            cur.execute("UPDATE crm_work_orders SET technician_user_id=%s WHERE id=%s", (technician_id, crm_wo_id))
        c.commit(); cur.close(); c.close()
        log_action(f"Add WO {wo_code}", "work_orders")
        return jsonify({"ok":True,"wo_code":wo_code,"id":new_wo_id})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/workorders/<int:wo_id>/assign", methods=["PUT"])
def api_assign_wo(wo_id):
    """Gan (hoac doi) KTV thuc hien cho 1 WO ky thuat. Chi Truong nhom KT,
    Dieu phoi KT hoac Admin duoc gan - Sale/Quan ly Kinh doanh khong duoc."""
    if not logged_in(): return jsonify({"ok":False}), 401
    if get_role() not in TECH_ASSIGN_ROLES:
        return jsonify({"ok":False,"error":"Chỉ Admin, Trưởng nhóm hoặc Điều phối kỹ thuật mới được gán KTV"}), 403
    d = request.json or {}
    technician_user_id = d.get("technician_user_id") or None
    if not technician_user_id:
        return jsonify({"ok":False,"error":"Vui lòng chọn KTV thực hiện"})
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("SELECT status, crm_wo_id, wo_code FROM work_orders WHERE id=%s", (wo_id,))
        wo = cur.fetchone()
        if not wo:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Không tìm thấy WO"})
        if wo["status"] in ('completed','cancelled'):
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"WO đã hoàn thành/hủy, không thể gán lại"})
        cur2 = c.cursor()
        cur2.execute("UPDATE work_orders SET technician_user_id=%s WHERE id=%s", (technician_user_id, wo_id))
        if wo["crm_wo_id"]:
            # Dong bo lai KTV thuc hien sang WO kinh doanh lien ket (neu co) -
            # truoc day chi cap nhat rieng ben work_orders, khien trang chi
            # tiet WO kinh doanh (o "Phan cong") khong bao gio thay duoc KTV
            # thuc te da duoc gan/doi ben ky thuat.
            cur2.execute("UPDATE crm_work_orders SET technician_user_id=%s WHERE id=%s",
                (technician_user_id, wo["crm_wo_id"]))
        c.commit(); cur.close(); cur2.close(); c.close()
        # hotfix80: bao cho KTV vua duoc gan WO nay.
        notify(technician_user_id, "wo_assigned", f"Bạn được gán WO {wo['wo_code']}",
            "Bấm để xem chi tiết WO", f"/wms/workorders/{wo_id}")
        log_action(f"Gán KTV cho WO {wo_id}", "work_orders", wo_id)
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/workorders/<int:wo_id>/start", methods=["POST"])
def api_start_wo(wo_id):
    if not logged_in(): return jsonify({"ok":False}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("SELECT status FROM work_orders WHERE id=%s", (wo_id,))
        row = cur.fetchone()
        if not row:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Không tìm thấy WO"})
        if row["status"] != "pending":
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Chỉ bắt đầu được WO đang ở trạng thái Chờ xử lý"})
        cur2 = c.cursor()
        cur2.execute("UPDATE work_orders SET status='in_progress' WHERE id=%s", (wo_id,))
        c.commit(); cur.close(); cur2.close(); c.close()
        log_action(f"Start WO {wo_id}", "work_orders", wo_id)
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/workorders/<int:wo_id>/cancel", methods=["POST"])
def api_cancel_wo(wo_id):
    if not logged_in(): return jsonify({"ok":False}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    d = request.json or {}
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("SELECT status FROM work_orders WHERE id=%s", (wo_id,))
        row = cur.fetchone()
        if not row:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Không tìm thấy WO"})
        if row["status"] in ("completed", "cancelled"):
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"WO đã Hoàn thành/Hủy, không thể hủy nữa"})
        cur2 = c.cursor()
        cur2.execute("UPDATE work_orders SET status='cancelled' WHERE id=%s", (wo_id,))
        c.commit(); cur.close(); cur2.close(); c.close()
        log_action(f"Cancel WO {wo_id}: {d.get('reason','')}", "work_orders", wo_id)
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/workorders/<int:wo_id>/reschedule", methods=["PUT"])
def api_reschedule_wo(wo_id):
    if not logged_in(): return jsonify({"ok":False}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    d = request.json or {}
    new_deadline = d.get("new_deadline") or None
    reason = (d.get("reason") or "").strip()
    if not new_deadline:
        return jsonify({"ok":False,"error":"Vui lòng chọn ngày hẹn mới"})
    if not reason:
        return jsonify({"ok":False,"error":"Vui lòng nhập lý do dời hẹn"})
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        # hotfix83: lay han hien tai (TRUOC khi doi) de ghi vao lich su day
        # du cho DUNG - uu tien han da doi rieng (sla_deadline), neu chua co
        # thi lay theo han cua WO kinh doanh lien ket (dung logic nhu
        # _wo_effective_deadline() o wo_detail()).
        cur.execute("""SELECT wo.sla_deadline, cw.sla_deadline as crm_sla_deadline
            FROM work_orders wo LEFT JOIN crm_work_orders cw ON wo.crm_wo_id=cw.id
            WHERE wo.id=%s""", (wo_id,))
        old_row = cur.fetchone()
        old_deadline = (old_row.get("sla_deadline") or old_row.get("crm_sla_deadline")) if old_row else None
        cur2 = c.cursor()
        cur2.execute("""UPDATE work_orders SET sla_deadline=%s, reschedule_reason=%s,
            rescheduled_by=%s, rescheduled_at=NOW() WHERE id=%s""",
            (new_deadline, reason, session["user_id"], wo_id))
        cur2.execute("""INSERT INTO wo_reschedules (wo_id,old_deadline,new_deadline,reason,rescheduled_by)
            VALUES (%s,%s,%s,%s,%s)""", (wo_id, old_deadline, new_deadline, reason, session["user_id"]))
        c.commit(); cur.close(); cur2.close(); c.close()
        log_action(f"Reschedule WO {wo_id} → {new_deadline}: {reason}", "work_orders", wo_id)
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/workorders/<int:wo_id>/complete", methods=["POST"])
def api_complete_wo(wo_id):
    """Nghiệm thu: khai báo LOẠI + SỐ LƯỢNG vật tư/thiết bị đã dùng. Kho của KTV
    phụ trách WO đã là kho cuối cùng nhận vật tư/thiết bị, nên khi không còn gì
    mơ hồ cần chọn (nhóm B/C/D luôn tự xuất kho được ngay; nhóm A — thiết bị
    serial — tự điều chuyển ngay NẾU kho chỉ có đúng số lượng serial cần dùng,
    không hơn không kém) thì WO được TỰ ĐỘNG hoàn tất ('completed') luôn tại
    đây, không cần qua bước "Điều chuyển" thủ công nữa.
    Chỉ khi nhóm A còn mơ hồ (kho có NHIỀU serial khả dụng hơn số lượng cần —
    phải chọn đúng serial nào) thì dòng đó mới ở lại 'declared', WO chuyển
    'pending_allocation' (Chờ điều chuyển) và cần xử lý tiếp thủ công từng dòng
    còn lại (xem api_allocate_wo_material/_maybe_complete_wo)."""
    if not logged_in(): return jsonify({"ok":False}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    d = request.json or {}
    materials = d.get("materials", []) or []
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("""SELECT wo.status, wo.technician_user_id, wo.wo_code, st.code as svc_code
            FROM work_orders wo
            JOIN service_types st ON wo.service_type_id=st.id
            WHERE wo.id=%s""", (wo_id,))
        row = cur.fetchone()
        if not row:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Không tìm thấy WO"})
        if row["status"] != "in_progress":
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Chỉ nghiệm thu được WO đang ở trạng thái Đang thực hiện"})

        # hotfix75: WO Khao sat dung luong tra ket qua khao sat rieng
        # (api_submit_survey_result), khong nghiem thu theo vat tu o day.
        if row.get("svc_code") == "khaosat":
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"WO Khảo sát dùng nút \"Trả kết quả khảo sát\" riêng, không nghiệm thu theo vật tư"})

        # Chi KTV duoc phan cong (hoac Truong nhom/Dieu phoi/Admin) moi duoc
        # nghiem thu WO ky thuat - khong cho user khac nghiem thu ho.
        if not (is_super() or get_role() in ['team_leader','coordinator']
                or session.get("user_id") == row["technician_user_id"]):
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Chỉ KTV được phân công (hoặc Trưởng nhóm/Điều phối/Admin) mới được nghiệm thu WO này"}), 403

        # hotfix75: bat buoc da upload du anh hien truong ('photo') + bien
        # ban ban giao ('handover') truoc khi cho nghiem thu (ap dung cho
        # tat ca WO ky thuat THUONG, da loai WO Khao sat o tren).
        cur.execute("""SELECT kind, COUNT(*) as n FROM wo_attachments
            WHERE wo_id=%s AND kind IN ('photo','handover') GROUP BY kind""", (wo_id,))
        att_counts = {r["kind"]: r["n"] for r in cur.fetchall()}
        missing = []
        if att_counts.get("photo", 0) < 1:
            missing.append("ảnh hiện trường")
        if att_counts.get("handover", 0) < 1:
            missing.append("Biên bản bàn giao")
        if missing:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Vui lòng upload " + " và ".join(missing) + " trước khi nghiệm thu"})

        cur.execute("SELECT warehouse_id FROM users WHERE id=%s", (row["technician_user_id"],))
        u = cur.fetchone()
        wh_id = u["warehouse_id"] if u else None
        if not wh_id:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"KTV phụ trách WO này chưa được gán kho — báo Admin gán kho trước khi nghiệm thu"})

        # 12/2026: ma thue bao chon trong danh sach thue bao cua khach hang (lwt/crm/subscribers.py);
        # "__auto__" = tu cap ma moi cho dich vu cua WO nay (can ghi nghiem_thu_at truoc trong cung giao dich).
        subscriber_wo_prepare(cur)   # tao cot / bang neu thieu TRUOC khi ghi (DDL tu commit giao dich)
        if (d.get("subscriber_id") or "").strip() == "__auto__":
            cur.execute("UPDATE work_orders SET nghiem_thu_at=COALESCE(nghiem_thu_at,NOW()) WHERE id=%s", (wo_id,))
        sub_code, sub_err = resolve_wo_subscriber(cur, wo_id, d.get("subscriber_id"), session.get("user_id"))
        if not sub_err:
            # Trien khai dich vu: bat buoc co ma thue bao Kinh doanh da khai bao va chon dung ma do (12/2026)
            sub_err = wo_subscriber_required_error(cur, wo_id, sub_code)
            if sub_err and "chưa có mã thuê bao" in sub_err:
                try:
                    cur.execute("""SELECT cw.id, cw.wo_code, cw.sales_user_id FROM work_orders wo JOIN crm_work_orders cw ON wo.crm_wo_id=cw.id
                        WHERE wo.id=%s""", (wo_id,))
                    _cw = cur.fetchone()
                    if _cw and _cw.get("sales_user_id"):
                        notify(_cw["sales_user_id"], "subscriber", f"Cần khai báo mã thuê bao cho {_cw['wo_code']}",
                               f"Kỹ thuật đang chờ nghiệm thu {row.get('wo_code') or ''} nhưng dịch vụ chưa có mã thuê bao.",
                               f"/crm/work-orders/{_cw['id']}")
                except Exception as e:
                    app.logger.warning("bao Sales khai bao thue bao: %s", e)
        if sub_err:
            c.rollback(); cur.close(); c.close()
            return jsonify({"ok":False,"error":sub_err})
        # Thong so ky thuat KTV nhap khi nghiem thu (cong nghe, POP, thiet bi ket cuoi, port, VLAN, IP, PPPoE) -> thue bao
        remember_wo_subscriber(cur, wo_id, sub_code, d.get("tech") if isinstance(d.get("tech"), dict) else None, session.get("user_id"))

        # Lay san crm_wo_id + so hop dong (contract_no) lien ket ngay tu day
        # (truoc vong lap) de: (1) danh dau contract_id = contract_no thuc
        # su cho tung serial duoc TU DONG dieu chuyen ngay ben duoi (truoc
        # gio serial_items.contract_id KHONG BAO GIO duoc ghi o dau ca -
        # khien trang Chi tiet khach hang khong bao gio hien duoc serial
        # thuc te du WO da hoan tat that su); (2) dung lai cho cascade WO
        # kinh doanh ben duoi, khong phai truy van lai lan nua.
        cur.execute("""SELECT wo.crm_wo_id, ct.contract_no
            FROM work_orders wo
            LEFT JOIN crm_work_orders cw ON wo.crm_wo_id=cw.id
            LEFT JOIN contracts ct ON cw.contract_id=ct.id
            WHERE wo.id=%s""", (wo_id,))
        link_row = cur.fetchone() or {}
        crm_wo_id = link_row.get("crm_wo_id")
        contract_no = link_row.get("contract_no")

        # 12/2026: Kinh doanh chon "Co thiet bi / Khong co thiet bi" khi tao WO kinh doanh (crm_work_orders.has_equipment)
        has_eq = None
        if crm_wo_id:
            try:
                cur.execute("SELECT has_equipment FROM crm_work_orders WHERE id=%s", (crm_wo_id,))
                has_eq = (cur.fetchone() or {}).get("has_equipment")
            except Exception:
                has_eq = None
        def _is_serial(pid_):
            cur.execute("""SELECT p.group_type, pg.stock_mode FROM products p LEFT JOIN product_groups pg ON p.group_type=pg.code
                WHERE p.id=%s""", (pid_,))
            r_ = cur.fetchone() or {}
            return (r_.get("stock_mode") or ("serial" if r_.get("group_type") == "A" else "")) == "serial"
        n_serial_lines = sum(1 for m in materials if m.get("product_id") and _is_serial(m["product_id"]))
        if has_eq == 1 and not n_serial_lines:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Dịch vụ có thiết bị lắp đặt (theo WO kinh doanh) — chọn thiết bị và serial thực tế đã lắp"})
        if has_eq == 0 and n_serial_lines:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"WO kinh doanh khai báo dịch vụ KHÔNG có thiết bị — không lắp thiết bị serial. Cần lắp thiết bị thì báo Kinh doanh sửa lại WO kinh doanh"})
        if not materials and has_eq != 0:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Phải khai báo ít nhất 1 dòng vật tư/thiết bị đã sử dụng"})

        # Yeu cau xuat kho cua CHINH WO nay con cho (Cho xuat / Xuat mot phan) cho ma dang khai bao -> thiet bi chua ve
        # kho KTV, chua duoc nghiem thu (12/2026). Khong can nua thi Huy yeu cau / thu kho Dong yeu cau.
        try:
            _pids = [int(m.get("product_id") or 0) for m in materials]
            cur.execute("""SELECT r.req_no, p.name, l.quantity, l.issued_qty FROM stock_requests r
                JOIN stock_request_lines l ON l.request_id=r.id JOIN products p ON l.product_id=p.id
                WHERE r.wo_id=%s AND r.status IN ('pending','partial') AND l.issued_qty < l.quantity""", (wo_id,))
            _open = [x for x in cur.fetchall()]
        except Exception:
            _open = []
        if _open:
            _txt = "; ".join(f"{x['req_no']}: {x['name']} {float(x['issued_qty']):g}/{float(x['quantity']):g}" for x in _open[:5])
            cur.close(); c.close()
            return jsonify({"ok":False,"error":f"Thiết bị / vật tư yêu cầu cho WO này chưa xuất về kho KTV ({_txt}). "
                            "Chờ kho xuất và KTV nhận hàng rồi mới nghiệm thu — không cần nữa thì Hủy yêu cầu xuất kho."})

        cur2 = c.cursor()
        all_allocated = True
        _used_serials = set()
        for mat in materials:
            qty = mat.get("quantity") or len(mat.get("serial_item_ids") or []) or 0
            length_used = mat.get("length_used") or None
            if not qty and not length_used:
                cur.close(); cur2.close(); c.close()
                return jsonify({"ok":False,"error":"Mỗi dòng vật tư/thiết bị phải có số lượng > 0"})

            pid = mat["product_id"]
            cur.execute("SELECT group_type, name FROM products WHERE id=%s", (pid,))
            prod = cur.fetchone()
            if not prod:
                cur.close(); cur2.close(); c.close()
                return jsonify({"ok":False,"error":"Sản phẩm không hợp lệ"})

            auto_serial_ids = None
            if _is_serial(pid):
                # 12/2026: KTV PHAI chon dung serial thuc te da lap (quet / chon trong kho cua minh) — he thong khong
                # tu dem ton roi tu gan serial, khong con buoc "Cho dieu chuyen" sau nghiem thu.
                try:
                    sids = [int(x) for x in (mat.get("serial_item_ids") or [])]
                except (TypeError, ValueError):
                    sids = []
                if not sids:
                    cur.close(); cur2.close(); c.close()
                    return jsonify({"ok":False,"error":f"Chọn serial thực tế đã lắp cho '{prod['name']}'"})
                if len(set(sids)) != len(sids) or any(x in _used_serials for x in sids):
                    cur.close(); cur2.close(); c.close()
                    return jsonify({"ok":False,"error":"Một serial bị chọn 2 lần"})
                ph_ = ",".join(["%s"] * len(sids))
                cur.execute(f"""SELECT id, serial FROM serial_items WHERE id IN ({ph_}) AND product_id=%s AND warehouse_id=%s
                    AND status IN ('in_stock','allocated')""", sids + [pid, wh_id])
                ok_ = {r_["id"] for r_ in cur.fetchall()}
                if len(ok_) != len(sids):
                    cur.close(); cur2.close(); c.close()
                    return jsonify({"ok":False,"error":f"Serial '{prod['name']}' đã chọn không còn trong kho của KTV (đã lắp nơi khác / chưa nhận hàng) — tải lại và chọn lại"})
                _used_serials.update(sids)
                qty = len(sids)
                auto_serial_ids = sids
            elif prod["group_type"] == "C" and length_used:
                cur.execute("""SELECT COALESCE(SUM(length_remaining),0) as total FROM cable_rolls
                    WHERE product_id=%s AND warehouse_id=%s AND status='active'""", (pid, wh_id))
                avail = float(cur.fetchone()["total"] or 0)
                if avail < float(length_used):
                    cur.close(); cur2.close(); c.close()
                    return jsonify({"ok":False,"error":f"Kho của KTV không đủ chiều dài '{prod['name']}' (cần {length_used}, còn {avail})"})
            elif prod["group_type"] == "D":
                # Nhom D (Thue bao input): KHONG nam trong stock_balance -
                # duoc theo doi rieng o bang input_subscriptions (dem so goi
                # dang 'active' dung tai kho cua KTV). Truoc day nhom nay bi
                # roi xuong nhanh "else" ben duoi (kiem tra nham qua
                # stock_balance - bang KHONG BAO GIO co du lieu cho San pham
                # nhom D), khien Kho KTV luon bi bao "khong du" du thuc te co
                # thue bao active, khong the nghiem thu duoc WO.
                cur.execute("""SELECT COUNT(*) as n FROM input_subscriptions
                    WHERE product_id=%s AND warehouse_id=%s AND status='active'""", (pid, wh_id))
                avail = cur.fetchone()["n"]
                if avail < int(qty):
                    cur.close(); cur2.close(); c.close()
                    return jsonify({"ok":False,"error":f"Kho của KTV không đủ '{prod['name']}' (cần {int(qty)}, còn {avail} gói thuê bao active)"})
            else:
                cur.execute("""SELECT COALESCE(quantity,0) as q FROM stock_balance
                    WHERE product_id=%s AND warehouse_id=%s""", (pid, wh_id))
                r2 = cur.fetchone()
                avail = float(r2["q"]) if r2 else 0
                if avail < float(qty):
                    cur.close(); cur2.close(); c.close()
                    return jsonify({"ok":False,"error":f"Kho của KTV không đủ '{prod['name']}' (cần {qty}, còn {avail})"})

            if auto_serial_ids is not None:
                # Nhom A, khong mo ho (avail == qty): dieu chuyen luon ngay
                # tai day, giong het thao tac "Dieu chuyen (chon serial)" thu
                # cong nhung tu dong chon toan bo cac serial dang co.
                cur2.execute("""INSERT INTO wo_materials
                    (wo_id,product_id,quantity,length_used,action,status)
                    VALUES (%s,%s,%s,%s,'used','allocated')""",
                    (wo_id, pid, qty, length_used))
                wm_id = cur2.lastrowid
                for sid in auto_serial_ids:
                    cur2.execute("""UPDATE serial_items SET status='installed', subscriber_id=%s,
                        contract_id=%s, technician_user_id=%s WHERE id=%s""",
                        (sub_code, contract_no, row["technician_user_id"], sid))
                    cur2.execute("""INSERT INTO wo_material_serials (wo_material_id, serial_item_id)
                        VALUES (%s,%s)""", (wm_id, sid))
            elif prod["group_type"] == "A":
                # Nhom A nhung con mo ho (avail > qty): giu nguyen buoc
                # "Dieu chuyen (chon serial)" thu cong nhu cu.
                cur2.execute("""INSERT INTO wo_materials
                    (wo_id,product_id,quantity,length_used,action,status)
                    VALUES (%s,%s,%s,%s,'used','declared')""",
                    (wo_id, pid, qty, length_used))
                all_allocated = False
            else:
                # Nhom B/C/D: buoc "Xac nhan xuat kho" thu cong truoc day chi
                # la 1 cai bam xac nhan don gian, khong yeu cau chon lua gi
                # them (khong co mo ho) - nen tu dong xac nhan xuat kho luon
                # ngay khi nghiem thu, khong bat KTV phai bam lai lan nua o
                # buoc sau. Cach tru kho o day mo phong DUNG HET nhung gi
                # api_allocate_wo_material lam cho tung nhom (B: tru
                # stock_balance; C/D: khong dong nao tru them ca, giu nguyen
                # nhu thiet ke cu).
                if prod["group_type"] not in ("A", "C", "D"):
                    cur2.execute("""UPDATE stock_balance SET quantity=GREATEST(quantity-%s,0)
                        WHERE product_id=%s AND warehouse_id=%s""", (qty, pid, wh_id))
                cur2.execute("""INSERT INTO wo_materials
                    (wo_id,product_id,quantity,length_used,action,status)
                    VALUES (%s,%s,%s,%s,'used','allocated')""",
                    (wo_id, pid, qty, length_used))
        if all_allocated:
            # Tat ca cac dong deu da tu dong dieu chuyen xong ngay khi nghiem
            # thu (khong con dong nao "Cho dieu chuyen") - kho cua KTV da la
            # noi nhan cuoi cung nen WO hoan tat luon, khong bat phai qua
            # buoc thu cong nao nua.
            cur2.execute("""UPDATE work_orders SET status='completed', nghiem_thu_at=NOW(), completed_at=NOW() WHERE id=%s""", (wo_id,))
        else:
            cur2.execute("""UPDATE work_orders SET status='pending_allocation', nghiem_thu_at=NOW() WHERE id=%s""", (wo_id,))
        # 12/2026: WO trien khai chi DONG sau happy call (khong doi status / thoi diem nghiem thu -> KPI giu nguyen)
        happy_call_require(cur2, wo_id)
        # Thue bao Kinh doanh da khai bao truoc (Cho dau noi) -> Dang hoat dong, ngay dau noi = ngay nghiem thu
        if crm_wo_id:
            try:
                subscribers_activate_for_crm_wo(cur, crm_wo_id, session.get("user_id"))
            except Exception as e:
                app.logger.warning("kich hoat thue bao: %s", e)

        # QUAN TRONG: WO kinh doanh chi duoc phep tu dong chuyen 'completed'
        # KHI VA CHI KHI WO ky thuat that su da xong TOAN BO (all_allocated
        # = True, khong con dong vat tu nao 'declared'/cho dieu chuyen).
        # Truoc day cascade nay chay VO DIEU KIEN ngay khi bam Nghiem thu -
        # du WO ky thuat con dang o 'pending_allocation' (con dong nhom A
        # mo ho, chua chon serial cu the) thi WO kinh doanh van bi danh dau
        # "completed" ngay lap tuc -> sai lech voi trang thai thuc te ben
        # ky thuat, va la nguyen nhan khien trang Chi tiet khach hang hien
        # "Hop dong da hoan tat" / thiet bi hien "Cho dieu chuyen" trong khi
        # WO kinh doanh da bao "completed" tu truoc do.
        if crm_wo_id:
            if all_allocated:
                cur2.execute("""UPDATE crm_work_orders SET status='completed', completed_at=NOW()
                    WHERE id=%s AND status!='completed'""", (crm_wo_id,))
                cur.execute("SELECT contract_id FROM crm_work_orders WHERE id=%s", (crm_wo_id,))
                r_ct = cur.fetchone()
                if r_ct and r_ct["contract_id"]:
                    # Chi thuc su stamp start_date/end_date khi TOAN BO WO
                    # kinh doanh cua hop dong da xong (khong chi rieng WO nay) -
                    # xem docstring _activate_contract_if_all_wo_done.
                    _activate_contract_if_all_wo_done(cur, cur2, r_ct["contract_id"])
                log_action(f"Tự động hoàn thành WO kinh doanh {crm_wo_id} (đã nghiệm thu VÀ điều chuyển xong toàn bộ WO kỹ thuật {wo_id}, bắt đầu tính thời gian sử dụng dịch vụ)",
                    "crm_work_orders", crm_wo_id)
            else:
                # Con vat tu nhom A mo ho chua duoc dieu chuyen -> WO ky
                # thuat moi o 'pending_allocation', CHUA hoan tat that su.
                # Dong bo WO kinh doanh sang 'in_progress' (khong duoc phep
                # 'completed' som) - khi nao dong con lai duoc dieu chuyen
                # het (xem _maybe_complete_wo) thi moi thuc su chuyen
                # 'completed'. Khong dong len cac WO da 'completed'/'cancelled'
                # tu truoc (tranh de lui trang thai da chot).
                cur2.execute("""UPDATE crm_work_orders SET status='in_progress'
                    WHERE id=%s AND status NOT IN ('completed','cancelled')""", (crm_wo_id,))
                log_action(f"Đã nghiệm thu WO kỹ thuật {wo_id} nhưng còn vật tư nhóm A chờ điều chuyển thủ công — WO kinh doanh {crm_wo_id} giữ 'Đang thực hiện', CHƯA hoàn thành",
                    "crm_work_orders", crm_wo_id)

        c.commit(); cur.close(); cur2.close(); c.close()
        if all_allocated:
            log_action(f"Nghiệm thu và hoàn tất WO {wo_id} (đã tự động điều chuyển toàn bộ vật tư — kho KTV đã là kho cuối cùng)", "work_orders", wo_id)
        else:
            log_action(f"Nghiệm thu WO {wo_id} (chờ điều chuyển vật tư)", "work_orders", wo_id)
        return jsonify({"ok":True, "wo_completed": all_allocated})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

def _activate_contract_if_all_wo_done(cur, cur2, contract_id):
    """Stamp contracts.start_date (ngay dich vu bat dau hieu luc) VA tu dong
    tinh contracts.end_date (theo payment_cycle) NGAY KHI TOAN BO cac WO kinh
    doanh cua hop dong nay da hoan tat/huy (khong con WO nao dang do dang) -
    dung KHOP dieu kien "Dich vu dang su dung" o crm_customer_detail (NOT
    EXISTS WO chua completed/cancelled).

    Truoc day (hotfix55) start_date bi stamp NGAY KHI WO KINH DOANH DAU TIEN
    cua hop dong hoan tat (dieu kien chi la "start_date IS NULL OR >
    CURDATE()"), SAI voi chinh yeu cau "hieu luc tinh tu luc nghiem thu CAC
    WO" (so nhieu, TOAN BO) - khi hop dong co >=2 WO, Bat dau bi khoa cung
    ngay WO SOM NHAT hoan tat thay vi ngay WO CUOI CUNG hoan tat (luc dich vu
    thuc su san sang, dung nhu da hien thi o bang "Dich vu dang su dung").
    Ngoai ra truoc day ham nay (_maybe_complete_wo - duong hoan tat WO qua
    dieu chuyen thu cong tung dong) KHONG HE goi buoc stamp nay, nen neu WO
    hoan tat CUOI CUNG cua hop dong lai di qua duong dieu chuyen thu cong thi
    contracts.start_date/end_date khong bao gio duoc cap nhat.

    end_date cung chua bao gio duoc tu dong tinh o bat ky dau (hop dong luon
    hien "-" o cot Ket thuc tru khi Sales tu tay nhap) - gio tu tinh = Bat
    dau + 1 chu ky theo payment_cycle (monthly=+1 thang, quarterly=+3 thang,
    yearly=+12 thang; 'one_time' hoac chu ky khac khong tu tinh, giu nguyen
    de Sales tu quyet dinh). CHI dien khi end_date dang NULL - khong bao gio
    ghi de len ngay Sales da tu tay nhap."""
    if not contract_id:
        return
    cur.execute("""SELECT 1 FROM crm_work_orders WHERE contract_id=%s
        AND status NOT IN ('completed','cancelled')""", (contract_id,))
    if cur.fetchone():
        return
    cur2.execute("""UPDATE contracts SET start_date=CURDATE()
        WHERE id=%s AND (start_date IS NULL OR start_date > CURDATE())""", (contract_id,))
    # 12/2026: chu ky thanh toan (thang / quy / nam) KHONG phai thoi han hop dong - truoc day HD tra thang bi
    # dat het han sau 1 thang. Chua nhap ngay het han -> mac dinh 12 thang ke tu ngay bat dau.
    cur2.execute("""UPDATE contracts SET end_date = DATE_ADD(start_date, INTERVAL 12 MONTH)
        WHERE id=%s AND end_date IS NULL AND start_date IS NOT NULL""", (contract_id,))
    if "contract_recalc_value" in globals():
        try:
            contract_recalc_value(cur2, contract_id)
        except Exception as e:
            app.logger.warning("Tinh lai gia tri HD %s: %s", contract_id, e)

def _maybe_complete_wo(cur, cur2, wo_id):
    """Goi sau khi 1 dong wo_materials duoc dieu chuyen xong. Neu TAT CA cac dong
    cua WO nay da 'allocated' thi WO chuyen 'completed', va neu co WO kinh doanh
    lien ket (crm_wo_id) thi WO kinh doanh do cung tu dong chuyen 'completed'."""
    cur.execute("SELECT COUNT(*) as n FROM wo_materials WHERE wo_id=%s AND status!='allocated'", (wo_id,))
    remaining = cur.fetchone()["n"]
    if remaining > 0:
        return False
    cur2.execute("UPDATE work_orders SET status='completed', completed_at=NOW() WHERE id=%s", (wo_id,))
    cur.execute("SELECT crm_wo_id FROM work_orders WHERE id=%s", (wo_id,))
    row = cur.fetchone()
    if row and row["crm_wo_id"]:
        cur2.execute("UPDATE crm_work_orders SET status='completed', completed_at=NOW() WHERE id=%s",
            (row["crm_wo_id"],))
        cur.execute("SELECT contract_id FROM crm_work_orders WHERE id=%s", (row["crm_wo_id"],))
        r_ct = cur.fetchone()
        if r_ct and r_ct["contract_id"]:
            _activate_contract_if_all_wo_done(cur, cur2, r_ct["contract_id"])
        log_action(f"Tự động hoàn thành WO kinh doanh {row['crm_wo_id']} (WO kỹ thuật {wo_id} đã điều chuyển xong)",
            "crm_work_orders", row["crm_wo_id"])
    return True

@app.route("/wms/api/wo-materials/<int:wm_id>/allocate", methods=["POST"])
def api_allocate_wo_material(wm_id):
    """Dieu chuyen 1 dong vat tu/thiet bi da khai bao luc nghiem thu:
    - Nhom A (serial): body {"serial_item_ids":[...]} — phai du so luong da khai,
      moi serial phai dang 'in_stock' trong dung kho cua KTV phu trach WO va dung san pham.
    - Nhom B/C (khong serial): body {} — xac nhan xuat kho, tru thang so luong/chieu dai da khai."""
    if not logged_in(): return jsonify({"ok":False}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    d = request.json or {}
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("""SELECT wm.*, p.group_type, p.name as product_name,
            wo.technician_user_id, wo.id as wo_id, ct.contract_no
            FROM wo_materials wm
            JOIN products p ON wm.product_id=p.id
            JOIN work_orders wo ON wm.wo_id=wo.id
            LEFT JOIN crm_work_orders cw ON wo.crm_wo_id=cw.id
            LEFT JOIN contracts ct ON cw.contract_id=ct.id
            WHERE wm.id=%s""", (wm_id,))
        wm = cur.fetchone()
        if not wm:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Không tìm thấy dòng vật tư"})
        if wm["status"] == "allocated":
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Dòng này đã được điều chuyển rồi"})
        cur.execute("SELECT warehouse_id FROM users WHERE id=%s", (wm["technician_user_id"],))
        u = cur.fetchone()
        wh_id = u["warehouse_id"] if u else None
        if not wh_id:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"KTV phụ trách WO này chưa được gán kho — báo Admin gán kho trước"})

        # Ma thue bao: chon trong danh sach thue bao cua khach hang; bo trong = thue bao da chon luc nghiem thu
        sub_in = (d.get("subscriber_id") or "").strip()
        if not sub_in:
            try:
                cur.execute("SELECT subscriber_code FROM work_orders WHERE id=%s", (wm["wo_id"],))
                sub_in = (cur.fetchone() or {}).get("subscriber_code") or ""
            except Exception:
                sub_in = ""
        sub_code, sub_err = resolve_wo_subscriber(cur, wm["wo_id"], sub_in, session.get("user_id"))
        if sub_err:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":sub_err})
        cur2 = c.cursor()
        if wm["group_type"] == "A":
            serial_ids = d.get("serial_item_ids", [])
            if len(serial_ids) != int(wm["quantity"] or 0):
                cur.close(); cur2.close(); c.close()
                return jsonify({"ok":False,"error":f"Cần chọn đúng {wm['quantity']} serial (đã chọn {len(serial_ids)})"})
            for sid in serial_ids:
                # Cung ly do nhu tren: kho ca nhan cua KTV giu serial o trang
                # thai 'allocated' (khong phai 'in_stock') sau khi da nhan
                # dieu chuyen, nen phai chap nhan ca 2 trang thai o day.
                cur.execute("""SELECT id FROM serial_items WHERE id=%s AND status IN ('in_stock','allocated')
                    AND warehouse_id=%s AND product_id=%s""", (sid, wh_id, wm["product_id"]))
                if not cur.fetchone():
                    cur.close(); cur2.close(); c.close()
                    return jsonify({"ok":False,"error":f"Serial id={sid} không hợp lệ (không tồn kho đúng loại/kho của KTV)"})
            for sid in serial_ids:
                cur2.execute("""UPDATE serial_items SET status='installed', subscriber_id=%s,
                    contract_id=%s, technician_user_id=%s WHERE id=%s""",
                    (sub_code, wm["contract_no"], wm["technician_user_id"], sid))
                cur2.execute("""INSERT INTO wo_material_serials (wo_material_id, serial_item_id)
                    VALUES (%s,%s)""", (wm_id, sid))
        else:
            if wm["group_type"] == "C" and wm["length_used"]:
                cable_roll_id = d.get("cable_roll_id")
                if cable_roll_id:
                    cur2.execute("""UPDATE cable_rolls SET length_remaining=GREATEST(length_remaining-%s,0)
                        WHERE id=%s""", (wm["length_used"], cable_roll_id))
            elif wm["group_type"] == "D":
                # Nhom D (Thue bao input): khong co bang so-luong-chay (khong
                # giong stock_balance) - goi thue bao van giu nguyen status
                # 'active' va warehouse_id sau khi WO da su dung (giong cach
                # 1 KTV van "giu" thue bao do de cham soc khach hang), nen
                # KHONG dong nao can tru o day. Truoc day dong nay bi ROI
                # xuong nhanh "elif wm['quantity']" ben duoi, tru nham vao
                # stock_balance (bang khong lien quan gi den San pham nhom D).
                pass
            elif wm["quantity"]:
                cur2.execute("""UPDATE stock_balance SET quantity=GREATEST(quantity-%s,0)
                    WHERE product_id=%s AND warehouse_id=%s""",
                    (wm["quantity"], wm["product_id"], wh_id))

        cur2.execute("UPDATE wo_materials SET status='allocated' WHERE id=%s", (wm_id,))
        completed = _maybe_complete_wo(cur, cur2, wm["wo_id"])
        c.commit(); cur.close(); cur2.close(); c.close()
        log_action(f"Điều chuyển vật tư WO {wm['wo_id']}: {wm['product_name']}", "wo_materials", wm_id)
        return jsonify({"ok":True, "wo_completed": completed})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

# ── API: RMA ──────────────────────────────────────────

@app.route("/wms/api/rma", methods=["POST"])
def api_add_rma():
    if not logged_in(): return jsonify({"ok":False}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    d = request.json
    try:
        c = get_db(); cur = c.cursor()
        ticket_no = gen_doc_no("RMA")
        cur.execute("""INSERT INTO rma_tickets
            (ticket_no,serial_item_id,issue_description,supplier_id,created_by)
            VALUES (%s,%s,%s,%s,%s)""",
            (ticket_no, d["serial_item_id"], d.get("issue",""),
             d.get("supplier_id"), session["user_id"]))
        cur.execute("UPDATE serial_items SET status='rma' WHERE id=%s", (d["serial_item_id"],))
        c.commit(); cur.close(); c.close()
        log_action(f"Add RMA {ticket_no}", "rma_tickets")
        return jsonify({"ok":True,"ticket_no":ticket_no})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

# ── API: SERIALS ──────────────────────────────────────

@app.route("/wms/api/serials/search")
def api_search_serial():
    if not logged_in(): return jsonify([])
    q = serial_from_code(request.args.get("q",""))   # nhan ca noi dung tem QR
    # "status" gio chap nhan 1 DANH SACH trang thai cach nhau boi dau phay
    # (vd "in_stock,allocated"), khong chi 1 gia tri don nhu truoc - van
    # tuong thich nguoc 100% voi moi noi goi cu (chi truyen 1 gia tri don).
    # Ly do: man hinh "Dieu chuyen (chon serial)" cua WO nghiem thu truoc
    # gio CHI tim status='in_stock', nhung theo dung thiet ke tu hotfix44/47,
    # serial da duoc chuyen VE kho rieng (ca nhan, type='mobile') cua 1 KTV
    # thi mang status='allocated' - nen KTV da THUC SU dang giu san thiet
    # bi trong kho minh van khong tim thay serial nao ca khi dieu chuyen
    # (tuong nhu kho trong), phai bao loi/khong lam duoc.
    status_list = [s.strip() for s in request.args.get("status","in_stock").split(",") if s.strip()]
    if not status_list:
        status_list = ["in_stock"]
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        pid = request.args.get("product_id","")
        wid = request.args.get("warehouse_id","")
        placeholders = ",".join(["%s"] * len(status_list))
        qstr = f"""SELECT si.id, si.serial, si.mac, si.status,
            si.product_id, p.name as product_name, w.name as warehouse_name
            FROM serial_items si JOIN products p ON si.product_id=p.id
            LEFT JOIN warehouses w ON si.warehouse_id=w.id
            WHERE si.status IN ({placeholders})"""
        params = list(status_list)
        if q: qstr += " AND si.serial LIKE %s"; params.append(f"%{q}%")
        if pid: qstr += " AND si.product_id=%s"; params.append(pid)
        if wid: qstr += " AND si.warehouse_id=%s"; params.append(wid)
        # Tang gioi han tu 50 -> 200: man hinh "Dieu chuyen (chon serial)"
        # nay hien TOAN BO danh sach ngay khi mo (khong bat go chu nua),
        # nen can du cho truong hop KTV dang giu so luong lon thiet bi cung
        # loai de trien khai nhieu WO khac nhau (theo dung mo ta nguoi dung).
        qstr += " ORDER BY si.id LIMIT 200"
        cur.execute(qstr, params)
        rows = cur.fetchall(); cur.close(); c.close()
        return jsonify(rows)
    except: return jsonify([])

@app.route("/wms/api/products/stocked")
def api_products_stocked():
    """Danh sach san pham MA THUC SU CON HANG tai DUNG 1 kho nguon cu the -
    dung de lap danh muc thiet bi/vat tu khi Xuat kho, thay vi liet ke
    TOAN BO san pham cong ty bat ke kho dang chon co hang hay khong (bug
    nguoi dung bao cao: chon "Tu kho: Kho Thu Hoi" nhung danh muc van hien
    thiet bi dang thuoc kho khac). "mode" ung voi stock_mode cua san pham
    (serial/qty/cable/subscription); warehouse_id la kho nguon dang chon."""
    if not logged_in(): return jsonify([])
    wid = request.args.get("warehouse_id","")
    mode = request.args.get("mode","")
    if not wid or not mode: return jsonify([])
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        # QUAN TRONG: "stock_mode" KHONG PHAI cot cua bang products - no la
        # cot cua product_groups (xem product_groups.stock_mode), tra ve qua
        # LEFT JOIN theo products.group_type=product_groups.code, giong HET
        # cach api_outbound dang lam (dong ~1944: "SELECT p.group_type,
        # pg.stock_mode FROM products p LEFT JOIN product_groups pg..."),
        # roi fallback 'serial' neu group_type='A' con lai thi 'qty' khi
        # pg.stock_mode chua cau hinh. Ban hotfix59 truoc day query thang
        # "p.stock_mode" (cot khong ton tai) -> MySQL loi "Unknown column",
        # bi khoi except Exception nuot im lang, khien API LUON tra ve mang
        # rong cho MOI kho/MOI mode - lam danh muc Xuat kho trong trang voi
        # TAT CA kho (nguoi dung bao cao: chon Kho Tong van khong thay thiet
        # bi serial lan vat tu nao). Nay sua dung + them log loi ra stderr
        # thay vi nuot im lang, de lan sau neu co loi khac se thay ngay
        # trong journal cua service (hotfix61).
        mode_expr = "COALESCE(pg.stock_mode, IF(p.group_type='A','serial','qty'))"
        if mode == "serial":
            q = f"""SELECT DISTINCT p.id, p.code, p.name FROM products p
                LEFT JOIN product_groups pg ON p.group_type=pg.code
                JOIN serial_items si ON si.product_id=p.id
                WHERE si.warehouse_id=%s AND si.status='in_stock'
                  AND {mode_expr}='serial'
                ORDER BY p.name"""
        elif mode == "cable":
            q = f"""SELECT DISTINCT p.id, p.code, p.name FROM products p
                LEFT JOIN product_groups pg ON p.group_type=pg.code
                JOIN cable_rolls cr ON cr.product_id=p.id
                WHERE cr.warehouse_id=%s AND cr.status='active' AND cr.length_remaining>0
                  AND {mode_expr}='cable'
                ORDER BY p.name"""
        elif mode == "subscription":
            q = f"""SELECT DISTINCT p.id, p.code, p.name FROM products p
                LEFT JOIN product_groups pg ON p.group_type=pg.code
                JOIN input_subscriptions s ON s.product_id=p.id
                WHERE s.warehouse_id=%s AND s.status='active' AND {mode_expr}='subscription'
                ORDER BY p.name"""
        else:  # "qty" - vat tu theo so luong (nhom B va tuong duong)
            q = f"""SELECT DISTINCT p.id, p.code, p.name FROM products p
                LEFT JOIN product_groups pg ON p.group_type=pg.code
                JOIN stock_balance sb ON sb.product_id=p.id
                WHERE sb.warehouse_id=%s AND sb.quantity>0
                  AND {mode_expr} NOT IN ('serial','cable','subscription')
                ORDER BY p.name"""
        cur.execute(q, (wid,))
        rows = cur.fetchall(); cur.close(); c.close()
        return jsonify(rows)
    except Exception as e:
        print(f"[api_products_stocked] ERROR wid={wid} mode={mode}: {e}")
        return jsonify([])

@app.route("/wms/api/cable-rolls")
def api_cable_rolls():
    if not logged_in(): return jsonify([])
    pid = request.args.get("product_id","")
    wid = request.args.get("warehouse_id","")
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        q = "SELECT id, roll_code, length_remaining FROM cable_rolls WHERE status='active' AND length_remaining>0"
        params = []
        if pid: q += " AND product_id=%s"; params.append(pid)
        if wid: q += " AND warehouse_id=%s"; params.append(wid)
        q += " ORDER BY length_remaining DESC"
        cur.execute(q, params)
        rows = cur.fetchall(); cur.close(); c.close()
        return jsonify(rows)
    except: return jsonify([])

@app.route("/wms/api/subscriptions/active")
def api_subscriptions_active():
    """Danh sach thue bao input dang 'active' de chon xuat kho (gan cho 1
    WO/cong trinh cu the). Loc theo product_id (loai thue bao) va tuy chon
    warehouse_id (kho dang giu goi thue bao do)."""
    if not logged_in(): return jsonify([])
    pid = request.args.get("product_id","")
    wid = request.args.get("warehouse_id","")
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        q = """SELECT s.id, s.contract_no, s.product_id, s.monthly_cost, s.term_months,
                   s.start_date, s.end_date, p.name as product_name, sup.name as supplier_name
            FROM input_subscriptions s
            JOIN products p ON s.product_id=p.id
            LEFT JOIN suppliers sup ON s.supplier_id=sup.id
            WHERE s.status='active'"""
        params = []
        if pid: q += " AND s.product_id=%s"; params.append(pid)
        if wid: q += " AND s.warehouse_id=%s"; params.append(wid)
        q += " ORDER BY s.contract_no"
        cur.execute(q, params)
        rows = cur.fetchall(); cur.close(); c.close()
        return jsonify(rows)
    except: return jsonify([])

# ── API: USERS ────────────────────────────────────────

@app.route("/wms/api/users", methods=["POST"])
def api_add_user():
    if not logged_in() or not is_admin(): return jsonify({"ok":False}), 401
    d = request.json
    try:
        c = get_db(); cur = c.cursor()
        wh_id = d.get("warehouse_id") or None
        # hotfix86: module_access - None/thieu key = khong tuy chinh (dung
        # mac dinh theo Role); list (ke ca []) = tuy chinh rieng cho user
        # nay, chi giu dung cac gia tri hop le trong ALL_MODULES.
        mods = d.get("module_access")
        mod_val = None if mods is None else ",".join(m for m in mods if m in ALL_MODULES)
        cur.execute("""INSERT INTO users (username,password_hash,full_name,role,warehouse_id,module_access)
            VALUES (%s,%s,%s,%s,%s,%s)""",
            (d["username"], hash_pass(d["password"]), d["full_name"],
             d["role"], wh_id, mod_val))
        new_uid = cur.lastrowid
        # Dong bo nguoc: kho duoc gan cho user nay (neu co) phai hien dung
        # "Chu kho" = user nay o trang Danh muc kho - truoc day chi ghi
        # users.warehouse_id (user -> kho) ma khong ghi warehouses.owner_user_id
        # (kho -> user), nen trang Danh muc kho luon hien "Chu kho: —" du da
        # gan KTV cho kho do trong man hinh Nguoi dung.
        if wh_id:
            cur.execute("UPDATE warehouses SET owner_user_id=%s WHERE id=%s", (new_uid, wh_id))
        c.commit(); cur.close(); c.close()
        log_action(f"Add user {d['username']}", "users")
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/users/<int:uid>", methods=["PUT"])
def api_edit_user(uid):
    if not logged_in() or not is_admin(): return jsonify({"ok":False}), 401
    d = request.json
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        new_username = (d.get("username") or "").strip()
        if new_username:
            cur.execute("SELECT id FROM users WHERE username=%s AND id!=%s", (new_username, uid))
            if cur.fetchone():
                cur.close(); c.close()
                return jsonify({"ok":False,"error":"Username đã tồn tại, chọn tên khác"})
        wh_id = d.get("warehouse_id") or None
        # hotfix86: xem chu thich tuong tu o api_add_user() ve module_access.
        mods = d.get("module_access")
        mod_val = None if mods is None else ",".join(m for m in mods if m in ALL_MODULES)
        cur2 = c.cursor()
        if new_username:
            cur2.execute("UPDATE users SET full_name=%s, role=%s, warehouse_id=%s, username=%s, module_access=%s WHERE id=%s",
                (d["full_name"], d["role"], wh_id, new_username, mod_val, uid))
        else:
            cur2.execute("UPDATE users SET full_name=%s, role=%s, warehouse_id=%s, module_access=%s WHERE id=%s",
                (d["full_name"], d["role"], wh_id, mod_val, uid))
        # Dong bo nguoc "Chu kho" (warehouses.owner_user_id) theo kho vua duoc
        # gan cho user nay - go owner cu (neu truoc do dang dung o kho khac)
        # roi gan owner moi, de trang Danh muc kho luon phan anh dung user
        # dang phu trach tung kho (xem ghi chu tai api_add_user).
        cur2.execute("UPDATE warehouses SET owner_user_id=NULL WHERE owner_user_id=%s", (uid,))
        if wh_id:
            cur2.execute("UPDATE warehouses SET owner_user_id=%s WHERE id=%s", (uid, wh_id))
        c.commit(); cur.close(); cur2.close(); c.close()
        log_action(f"Edit user {uid}", "users", uid)
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/users/<int:uid>/password", methods=["PUT"])
def api_reset_password(uid):
    if not logged_in() or not is_admin(): return jsonify({"ok":False}), 401
    password = request.json.get("password","")
    if not password: return jsonify({"ok":False,"error":"Thiếu password"})
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("UPDATE users SET password_hash=%s WHERE id=%s", (hash_pass(password), uid))
        c.commit(); cur.close(); c.close()
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/users/<int:uid>", methods=["DELETE"])
def api_del_user(uid):
    if not logged_in() or not is_admin(): return jsonify({"ok":False}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("UPDATE users SET active=0 WHERE id=%s AND id!=1", (uid,))
        c.commit(); cur.close(); c.close()
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/users/<int:uid>/reactivate", methods=["PUT"])
def api_reactivate_user(uid):
    # "Xoa" user chi la deactive (active=0), khong xoa hang that su - de giu
    # lich su/audit va vi username la UNIQUE nen se van "chiem cho" mai mai
    # neu khong duoc kich hoat lai hoac doi ten. Endpoint nay cho phep admin
    # kich hoat lai 1 tai khoan da bi khoa, de tai su dung hoac doi username.
    if not logged_in() or not is_admin(): return jsonify({"ok":False}), 401
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("UPDATE users SET active=1 WHERE id=%s", (uid,))
        c.commit(); cur.close(); c.close()
        log_action(f"Kich hoat lai user {uid}", "users", uid)
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/theme", methods=["POST"])
def set_theme():
    # hotfix85: theme Sang/Toi + mau accent tuy chinh (chuc nang tuy bien
    # giao dien theo yeu cau anh Joshua). Validate chat de tranh luu gia
    # tri linh tinh vao session (session nay dung chung ca WMS+CRM).
    data = request.json or {}
    t = data.get("theme", "light")
    if t not in ("light", "dark"):
        t = "light"
    session["theme"] = t
    accent = data.get("accent", "")
    if accent and re.match(r'^#[0-9A-Fa-f]{6}$', accent):
        session["accent"] = accent
    elif accent == "":
        session["accent"] = ""
    return jsonify({"ok":True, "theme":t, "accent":session.get("accent","")})


# ── IMPORT EXCEL ──────────────────────────────────────

@app.route("/wms/static/<path:filename>")
def wms_static(filename):
    from flask import send_from_directory
    return send_from_directory("/opt/wms/static", filename)

@app.route("/wms/import")
def import_page():
    if not logged_in(): return redirect("/wms/login")
    return render("main.html", page="import_data", **base_ctx(), error=None)

@app.route("/wms/api/import/categories", methods=["POST"])
def api_import_categories():
    if not logged_in(): return jsonify({"ok":False,"error":"Unauthorized"}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    f = request.files.get("file")
    if not f: return jsonify({"ok":False,"error":"Thiếu file"})
    try:
        import openpyxl, io
        wb = openpyxl.load_workbook(io.BytesIO(f.read()), data_only=True)
        ws = None
        for name in wb.sheetnames:
            if "danh_muc" in name.lower() or "categor" in name.lower() or "1." in name.lower():
                ws = wb[name]; break
        if not ws:
            if len(wb.sheetnames) == 1: ws = wb.active
            else: return jsonify({"ok":False,"error":"Không tìm thấy sheet Danh mục SP"})
        headers = [str(c.value).strip().lower().replace(" ","_").replace("*","").strip("_") if c.value else "" for c in ws[4]]
        c = get_db(); cur = c.cursor()
        ok = skip = err = 0; errors = []
        for row in ws.iter_rows(min_row=6, values_only=True):
            if not any(row): continue
            data = {headers[i]: (str(v).strip() if v is not None else "") for i,v in enumerate(row) if i < len(headers)}
            code = data.get("code","").strip().upper()
            name = data.get("name","").strip()
            group_type = data.get("group_type","").strip().upper()
            if not code or not name or not group_type: skip += 1; continue
            # Check trùng code
            cur.execute("SELECT id FROM product_categories WHERE code=%s AND active=1", (code,))
            if cur.fetchone(): skip += 1; continue
            try:
                cur.execute("""INSERT INTO product_categories (code,name,group_type,description)
                    VALUES (%s,%s,%s,%s)""",
                    (code, name, group_type, data.get("description","")))
                if cur.rowcount: ok += 1
                else: skip += 1
            except Exception as e: err += 1; errors.append(str(e))
        c.commit(); cur.close(); c.close()
        log_action(f"Import categories: {ok} OK, {skip} skip, {err} err")
        return jsonify({"ok":True,"added":ok,"skipped":skip,"errors":err,"error_detail":errors[:5]})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/import/suppliers", methods=["POST"])
def api_import_suppliers():
    if not logged_in(): return jsonify({"ok":False,"error":"Unauthorized"}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    f = request.files.get("file")
    if not f: return jsonify({"ok":False,"error":"Thiếu file"})
    try:
        import openpyxl, io
        wb = openpyxl.load_workbook(io.BytesIO(f.read()), data_only=True)
        ws = None
        for name in wb.sheetnames:
            if "nha_cung_cap" in name.lower() or "supplier" in name.lower() or "1." in name.lower():
                ws = wb[name]; break
        if not ws: ws = wb.active
        headers = [str(c.value).strip().lower().replace(" ","_").replace("*","").strip("_") if c.value else "" for c in ws[4]]
        c = get_db(); cur = c.cursor()
        ok = skip = err = 0
        errors = []
        for row in ws.iter_rows(min_row=6, values_only=True):
            if not any(row): continue
            data = {headers[i]: (str(v).strip() if v is not None else "") for i,v in enumerate(row) if i < len(headers)}
            name = data.get("name","").strip()
            tax_code = data.get("tax_code","").strip()
            if not name: skip += 1; continue
            # Check trùng MST
            if tax_code:
                cur.execute("SELECT id FROM suppliers WHERE tax_code=%s AND active=1", (tax_code,))
                if cur.fetchone(): skip += 1; continue
            # Check trùng tên nếu không có MST
            else:
                cur.execute("SELECT id FROM suppliers WHERE name=%s AND active=1", (name,))
                if cur.fetchone(): skip += 1; continue
            # Sinh mã NCC tự động
            cur.execute("SELECT COALESCE(MAX(CAST(SUBSTRING(code,5) AS UNSIGNED)),0)+1 as n FROM suppliers WHERE code LIKE 'NCC-%'")
            row2 = cur.fetchone()
            n = row2[0] if row2 else 1
            code = "NCC-" + str(n).zfill(3)
            try:
                cur.execute("""INSERT INTO suppliers (code,tax_code,name,phone,email,address,contact_person,website)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (code, tax_code, name, data.get("phone",""), data.get("email",""),
                     data.get("address",""), data.get("contact_person",""), data.get("website","")))
                if cur.rowcount: ok += 1
                else: skip += 1
            except Exception as e: err += 1; errors.append(str(e))
        c.commit(); cur.close(); c.close()
        log_action(f"Import suppliers: {ok} OK, {skip} skip, {err} err")
        return jsonify({"ok":True,"added":ok,"skipped":skip,"errors":err,"error_detail":errors[:5]})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/import/warehouses", methods=["POST"])
def api_import_warehouses():
    if not logged_in(): return jsonify({"ok":False,"error":"Unauthorized"}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    f = request.files.get("file")
    if not f: return jsonify({"ok":False,"error":"Thiếu file"})
    try:
        import openpyxl, io
        wb = openpyxl.load_workbook(io.BytesIO(f.read()), data_only=True)
        ws = None
        for name in wb.sheetnames:
            if "kho" in name.lower() or "warehouse" in name.lower() or "2." in name.lower():
                ws = wb[name]; break
        if not ws: ws = wb.active
        headers = [str(c.value).strip().lower().replace(" ","_").replace("*","").strip("_") if c.value else "" for c in ws[4]]
        c = get_db(); cur = c.cursor()
        ok = skip = err = 0; errors = []
        rows_data = []
        for row in ws.iter_rows(min_row=6, values_only=True):
            if not any(row): continue
            data = {headers[i]: (str(v).strip() if v is not None else "") for i,v in enumerate(row) if i < len(headers)}
            if data.get("code","").startswith("WH-")==False and not data.get("code",""): skip+=1; continue
            rows_data.append(data)
        # First pass: insert without parent
        for data in rows_data:
            code = data.get("code","").strip()
            name = data.get("name","").strip()
            wtype = data.get("type","branch").strip()
            if not code or not name: skip+=1; continue
            try:
                cur.execute("INSERT IGNORE INTO warehouses (code,name,type,address) VALUES (%s,%s,%s,%s)",
                    (code, name, wtype, data.get("address","")))
                if cur.rowcount: ok+=1
                else: skip+=1
            except Exception as e: err+=1; errors.append(str(e))
        c.commit()
        # Second pass: update parent
        for data in rows_data:
            parent_code = data.get("parent_code","").strip()
            if parent_code:
                try:
                    cur.execute("SELECT id FROM warehouses WHERE code=%s", (parent_code,))
                    p = cur.fetchone()
                    if p:
                        cur.execute("UPDATE warehouses SET parent_id=%s WHERE code=%s", (p[0], data.get("code","")))
                except: pass
        c.commit(); cur.close(); c.close()
        log_action(f"Import warehouses: {ok} OK, {skip} skip, {err} err")
        return jsonify({"ok":True,"added":ok,"skipped":skip,"errors":err,"error_detail":errors[:5]})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/import/products", methods=["POST"])
def api_import_products():
    if not logged_in(): return jsonify({"ok":False,"error":"Unauthorized"}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    f = request.files.get("file")
    group = request.form.get("group","A")
    if not f: return jsonify({"ok":False,"error":"Thiếu file"})
    try:
        import openpyxl, io
        wb = openpyxl.load_workbook(io.BytesIO(f.read()), data_only=True)
        ws = None
        target = {"A":["3a","2a"],"B":["3b","2b"],"C":["3c","2c"]}.get(group, ["3b","2b"])
        for name in wb.sheetnames:
            if any(t in name.lower() for t in target) or f"nhom_{group.lower()}" in name.lower():
                ws = wb[name]; break
        if not ws: ws = wb.active
        headers = [str(c.value).strip().lower().replace(" ","_").replace("*","").strip("_") if c.value else "" for c in ws[4]]
        c = get_db(); cur = c.cursor()
        ok = skip = err = 0; errors = []
        skipped_detail = []
        warnings = []
        force_dup = request.form.get("force_dup") in ("1", "true", "on")
        for row_idx, row in enumerate(ws.iter_rows(min_row=6, values_only=True), start=6):
            if not any(row): continue
            data = {headers[i]: (str(v).strip() if v is not None else "") for i,v in enumerate(row) if i < len(headers)}
            name = data.get("name","").strip()
            if not name: skip+=1; continue
            # Kiem tra trung theo TEN CHUAN HOA (khong phan biet hoa/thuong, dau,
            # khoang trang) voi DB va voi cac dong da nhap truoc trong cung file.
            # Trung han -> bo qua (tru khi tich "Van nhap dong trung");
            # ten gan giong -> van nhap nhung liet ke canh bao kem ma goi y.
            cur.execute("SELECT id, code, name, group_type, uom, active FROM products")
            dups = find_similar_products(cur, name, data.get("code"), rows=cur.fetchall())
            hard = [m for m in dups if m["match"] in ("code", "exact")]
            if hard and not force_dup:
                skip+=1
                skipped_detail.append({"row": row_idx, "name": name, "reason": "Trùng với " + ", ".join(f"{m['code']} — {m['name']}" + ("" if m["active"] else " (đã ngừng dùng)") for m in hard[:3])})
                continue
            soft = [m for m in dups if m["match"] == "similar"]
            if soft:
                warnings.append({"row": row_idx, "name": name, "similar": [f"{m['code']} — {m['name']}" for m in soft[:3]]})
            # Sinh mã tự động
            prefix = {"A":"PRD-A","B":"PRD-B","C":"PRD-C","D":"PRD-D"}.get(group,"PRD")
            cur.execute("SELECT COALESCE(MAX(CAST(SUBSTRING(code,7) AS UNSIGNED)),0)+1 as n FROM products WHERE code LIKE %s", (prefix+"-%",))
            row2 = cur.fetchone()
            n = row2[0] if row2 else 1
            code = prefix + "-" + str(n).zfill(3)
            # Tìm category_id từ category_code
            category_id = None
            cat_code = data.get("category_code","").strip()
            if cat_code:
                cur.execute("SELECT id FROM product_categories WHERE code=%s AND active=1", (cat_code,))
                cat = cur.fetchone()
                if cat: category_id = cat[0]
            supplier_id = None
            if data.get("supplier_code",""):
                cur.execute("SELECT id FROM suppliers WHERE code=%s", (data["supplier_code"],))
                s = cur.fetchone()
                if s: supplier_id = s[0]
            try:
                # Bỏ IGNORE: nếu còn UNIQUE KEY nào khác chặn insert (vd trùng code),
                # lỗi thật sẽ hiện trong error_detail thay vì bị nuốt thành skip vô danh
                cur.execute("""INSERT INTO products
                    (code,name,group_type,uom,uom_secondary,is_serialized,track_length,category_id,supplier_id,min_stock,max_stock)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (code, name, group, data.get("uom","cái"), data.get("uom_secondary",""),
                     1 if group=="A" else 0, 1 if group=="C" else 0,
                     category_id, supplier_id, 0, 0))
                if cur.rowcount:
                    ok+=1
                else:
                    skip+=1
                    skipped_detail.append({"row": row_idx, "name": name, "reason": "INSERT không tạo được dòng nào (không rõ lý do)"})
            except Exception as e:
                err+=1
                errors.append(f"{code} / {name}: {e}")
        c.commit(); cur.close(); c.close()
        log_action(f"Import products group {group}: {ok} OK, {skip} skip, {err} err")
        return jsonify({"ok":True,"added":ok,"skipped":skip,"errors":err,"error_detail":errors[:5],"skipped_detail":skipped_detail,
                        "warnings":warnings})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/import/users", methods=["POST"])
def api_import_users():
    if not logged_in() or not is_admin(): return jsonify({"ok":False,"error":"Unauthorized"}), 401
    f = request.files.get("file")
    if not f: return jsonify({"ok":False,"error":"Thiếu file"})
    try:
        import openpyxl, io
        wb = openpyxl.load_workbook(io.BytesIO(f.read()), data_only=True)
        ws = None
        for name in wb.sheetnames:
            if "nguoi_dung" in name.lower() or "user" in name.lower() or "4." in name.lower():
                ws = wb[name]; break
        if not ws: ws = wb.active
        headers = [str(c.value).strip().lower().replace(" ","_").replace("*","").strip("_") if c.value else "" for c in ws[4]]
        c = get_db(); cur = c.cursor()
        ok = skip = err = 0; errors = []
        for row in ws.iter_rows(min_row=6, values_only=True):
            if not any(row): continue
            data = {headers[i]: (str(v).strip() if v is not None else "") for i,v in enumerate(row) if i < len(headers)}
            username = data.get("username","").strip()
            password = data.get("password","").strip()
            full_name = data.get("full_name","").strip()
            role = data.get("role","viewer").strip()
            if not username or not password or not full_name: skip+=1; continue
            warehouse_id = None
            if data.get("warehouse_code",""):
                cur.execute("SELECT id FROM warehouses WHERE code=%s", (data["warehouse_code"],))
                w = cur.fetchone()
                if w: warehouse_id = w[0]
            try:
                cur.execute("INSERT IGNORE INTO users (username,password_hash,full_name,role,warehouse_id) VALUES (%s,%s,%s,%s,%s)",
                    (username, hash_pass(password), full_name, role, warehouse_id))
                if cur.rowcount: ok+=1
                else: skip+=1
            except Exception as e: err+=1; errors.append(f"{username}: {e}")
        c.commit(); cur.close(); c.close()
        log_action(f"Import users: {ok} OK, {skip} skip, {err} err")
        return jsonify({"ok":True,"added":ok,"skipped":skip,"errors":err,"error_detail":errors[:5]})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

# ── ACTIVITY LOG ──────────────────────────────────────

@app.route("/wms/activity-log")
def activity_log():
    if not logged_in(): return redirect("/wms/login")
    page_num = int(request.args.get("page", 1))
    limit = 50
    offset = (page_num - 1) * limit
    user_filter = request.args.get("user", "")
    action_filter = request.args.get("action", "")
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        q = """SELECT al.*, u.username, u.full_name
            FROM audit_log al JOIN users u ON al.user_id=u.id
            WHERE 1=1"""
        params = []
        if user_filter: q += " AND u.username LIKE %s"; params.append(f"%{user_filter}%")
        if action_filter: q += " AND al.action LIKE %s"; params.append(f"%{action_filter}%")
        q += " ORDER BY al.created_at DESC LIMIT %s OFFSET %s"
        params += [limit, offset]
        cur.execute(q, params)
        logs = cur.fetchall()
        # Total count
        q2 = "SELECT COUNT(*) as v FROM audit_log al JOIN users u ON al.user_id=u.id WHERE 1=1"
        p2 = []
        if user_filter: q2 += " AND u.username LIKE %s"; p2.append(f"%{user_filter}%")
        if action_filter: q2 += " AND al.action LIKE %s"; p2.append(f"%{action_filter}%")
        cur.execute(q2, p2)
        total = cur.fetchone()["v"]
        cur.execute("SELECT DISTINCT username FROM users ORDER BY username")
        users_list = [r["username"] for r in cur.fetchall()]
        cur.close(); c.close()
        return render("main.html", page="activity_log",
            logs=logs, total=total, page_num=page_num,
            total_pages=(total+limit-1)//limit,
            user_filter=user_filter, action_filter=action_filter,
            users_list=users_list, **base_ctx(), error=None)
    except Exception as e:
        return render("main.html", page="activity_log",
            logs=[], total=0, page_num=1, total_pages=1,
            user_filter="", action_filter="",
            users_list=[], **base_ctx(), error=str(e))


# ── DEVICE REPLACEMENT ────────────────────────────────

@app.route("/wms/api/replace-device", methods=["POST"])
def api_replace_device():
    if not logged_in(): return jsonify({"ok":False,"error":"Unauthorized"}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    if get_role() in ['technician','noc','rma']: return jsonify({"ok":False,"error":"Không có quyền"}), 403
    d = request.json
    old_serial_id = d.get("old_serial_id")
    new_serial_id = d.get("new_serial_id")
    subscriber_id = d.get("subscriber_id","").strip()
    warehouse_id = d.get("warehouse_id")  # kho thu hồi
    rma_issue = d.get("rma_issue","").strip()
    supplier_id = d.get("supplier_id")
    notes = d.get("notes","").strip()

    if not old_serial_id or not new_serial_id:
        return jsonify({"ok":False,"error":"Thiếu thông tin serial"})

    try:
        c = get_db(); cur = c.cursor(dictionary=True)

        # Lấy thông tin serial cũ
        cur.execute("SELECT * FROM serial_items WHERE id=%s", (old_serial_id,))
        old_serial = cur.fetchone()
        if not old_serial:
            return jsonify({"ok":False,"error":"Không tìm thấy serial cũ"})

        # Lấy thông tin serial mới
        cur.execute("SELECT * FROM serial_items WHERE id=%s", (new_serial_id,))
        new_serial = cur.fetchone()
        if not new_serial:
            return jsonify({"ok":False,"error":"Không tìm thấy serial mới"})

        # --- Bước 1: Thu hồi serial cũ → kho thu hồi ---
        doc_rec = gen_doc_no("REC")
        cur.execute("""INSERT INTO stock_movements
            (doc_no,type,to_warehouse_id,ref_doc,status,notes,created_by)
            VALUES (%s,'recovery',%s,%s,'confirmed',%s,%s)""",
            (doc_rec, warehouse_id, f"REPLACE-{old_serial['serial']}",
             f"Thu hồi thay thế: {old_serial['serial']}", session["user_id"]))
        rec_id = cur.lastrowid
        cur.execute("INSERT INTO movement_lines (movement_id,product_id,serial_item_id,quantity) VALUES (%s,%s,%s,1)",
            (rec_id, old_serial["product_id"], old_serial_id))
        # Cập nhật trạng thái serial cũ
        cur.execute("""UPDATE serial_items SET status='recovered',
            warehouse_id=%s, technician_user_id=NULL, subscriber_id=NULL
            WHERE id=%s""", (warehouse_id, old_serial_id))

        # --- Bước 2: Cập nhật serial mới → installed, gắn thuê bao ---
        cur.execute("""UPDATE serial_items SET status='installed',
            subscriber_id=%s, technician_user_id=NULL
            WHERE id=%s""", (subscriber_id, new_serial_id))

        # Tạo movement outbound cho serial mới
        doc_out = gen_doc_no("OUT")
        cur.execute("""INSERT INTO stock_movements
            (doc_no,type,from_warehouse_id,ref_doc,status,notes,created_by)
            VALUES (%s,'outbound',%s,%s,'confirmed',%s,%s)""",
            (doc_out, new_serial.get("warehouse_id"),
             f"REPLACE-{new_serial['serial']}",
             f"Xuất thay thế: {new_serial['serial']} → TB {subscriber_id}",
             session["user_id"]))
        out_id = cur.lastrowid
        cur.execute("INSERT INTO movement_lines (movement_id,product_id,serial_item_id,quantity) VALUES (%s,%s,%s,1)",
            (out_id, new_serial["product_id"], new_serial_id))

        # --- Bước 3: Lập RMA cho serial cũ ---
        rma_no = None
        if rma_issue:
            ticket_no = gen_doc_no("RMA")
            cur.execute("""INSERT INTO rma_tickets
                (ticket_no,serial_item_id,issue_description,supplier_id,created_by)
                VALUES (%s,%s,%s,%s,%s)""",
                (ticket_no, old_serial_id, rma_issue, supplier_id or None, session["user_id"]))
            cur.execute("UPDATE serial_items SET status='rma' WHERE id=%s", (old_serial_id,))
            rma_no = ticket_no

        c.commit(); cur.close(); c.close()
        log_action(f"Replace device: {old_serial['serial']} → {new_serial['serial']}, TB: {subscriber_id}")
        return jsonify({
            "ok": True,
            "doc_recovery": doc_rec,
            "doc_outbound": doc_out,
            "rma_ticket": rma_no
        })
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/serials/search-installed")
def api_search_installed():
    if not logged_in(): return jsonify([])
    q = serial_from_code(request.args.get("q",""))   # nhan ca noi dung tem QR
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("""SELECT si.id, si.serial, si.mac, si.status, si.subscriber_id,
            p.name as product_name, w.name as warehouse_name
            FROM serial_items si JOIN products p ON si.product_id=p.id
            LEFT JOIN warehouses w ON si.warehouse_id=w.id
            WHERE si.status='installed' AND (si.serial LIKE %s OR si.subscriber_id LIKE %s)
            LIMIT 20""", (f"%{q}%", f"%{q}%"))
        rows = cur.fetchall(); cur.close(); c.close()
        return jsonify(rows)
    except: return jsonify([])


@app.route("/wms/api/rma/<int:rma_id>/status", methods=["PUT"])
def api_update_rma_status(rma_id):
    if not logged_in(): return jsonify({"ok":False,"error":"Unauthorized"}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    d = request.json
    status = d.get("status","").strip()
    resolution = d.get("resolution","").strip()
    valid = ["received","sent_to_supplier","repaired","replaced","disposed"]
    if status not in valid:
        return jsonify({"ok":False,"error":"Trạng thái không hợp lệ"})
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("SELECT * FROM rma_tickets WHERE id=%s", (rma_id,))
        rma = cur.fetchone()
        if not rma: return jsonify({"ok":False,"error":"Không tìm thấy phiếu RMA"})

        update_fields = "status=%s, resolution=%s"
        params = [status, resolution]

        if status == "sent_to_supplier":
            update_fields += ", sent_date=CURDATE()"
        elif status in ["repaired","replaced"]:
            update_fields += ", returned_date=CURDATE()"
            # Cập nhật serial về in_stock nếu repaired
            if status == "repaired":
                cur.execute("""UPDATE serial_items SET status='in_stock',
                    warehouse_id=(SELECT id FROM warehouses WHERE type='central' LIMIT 1)
                    WHERE id=%s""", (rma["serial_item_id"],))
        elif status == "disposed":
            # Chuyển serial sang disposed
            cur.execute("UPDATE serial_items SET status='disposed' WHERE id=%s",
                (rma["serial_item_id"],))

        params += [rma_id]
        cur.execute(f"UPDATE rma_tickets SET {update_fields} WHERE id=%s", params)
        c.commit(); cur.close(); c.close()
        log_action(f"Update RMA {rma_id} status: {status}", "rma_tickets", rma_id)
        return jsonify({"ok":True})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})


# ═══════════════════════════════════════════════════════
# MODULE CRM — KINH DOANH
# ═══════════════════════════════════════════════════════

def gen_code(prefix, table, code_col):
    """Sinh mã tự động: KH-2026-0001"""
    c = get_db(); cur = c.cursor()
    year = datetime.datetime.now().year
    cur.execute(f"SELECT COUNT(*) FROM {table} WHERE {code_col} LIKE %s", (f"{prefix}-{year}-%",))
    n = cur.fetchone()[0] + 1
    cur.close(); c.close()
    return f"{prefix}-{year}-{n:04d}"


# ── MODULE MUA HÀNG (PROCUREMENT) ─────────────────────────────────────────
def procurement_role_ok():
    # hotfix87: truoc day hard-code theo Role; gio di qua has_module() de
    # Admin co the tuy chinh rieng (override) giong WMS/CRM/Ticket. Mac dinh
    # (khong override) van dung danh sach Role nhu cu vi ROLE_MODULES da
    # duoc cap nhat them 'procurement' cho dung 3 Role nay (xem ROLE_MODULES).
    return has_module('procurement')

@app.route("/wms/procurement")
def procurement_page():
    if not logged_in(): return redirect("/wms/login")
    if not procurement_role_ok(): return redirect("/wms/dashboard")
    c = get_db(); cur = c.cursor(dictionary=True)
    cur.execute("""SELECT pr.*, s.name as supplier_name, w.name as warehouse_name,
        u1.full_name as requested_by_name, u2.full_name as approved_by_name,
        (SELECT COUNT(*) FROM pr_lines WHERE pr_id=pr.id) as line_count
        FROM purchase_requests pr
        LEFT JOIN suppliers s ON pr.supplier_id=s.id
        LEFT JOIN warehouses w ON pr.warehouse_id=w.id
        LEFT JOIN users u1 ON pr.requested_by=u1.id
        LEFT JOIN users u2 ON pr.approved_by=u2.id
        ORDER BY pr.created_at DESC""")
    prs = cur.fetchall()
    cur.execute("""SELECT po.*, s.name as supplier_name, w.name as warehouse_name,
        u1.full_name as created_by_name, u2.full_name as confirmed_by_name,
        (SELECT COUNT(*) FROM po_lines WHERE po_id=po.id) as line_count,
        (SELECT COALESCE(SUM(qty_received),0) FROM po_lines WHERE po_id=po.id) as total_received,
        (SELECT COALESCE(SUM(quantity),0) FROM po_lines WHERE po_id=po.id) as total_ordered
        FROM purchase_orders po
        LEFT JOIN suppliers s ON po.supplier_id=s.id
        LEFT JOIN warehouses w ON po.warehouse_id=w.id
        LEFT JOIN users u1 ON po.created_by=u1.id
        LEFT JOIN users u2 ON po.confirmed_by=u2.id
        ORDER BY po.created_at DESC""")
    pos = cur.fetchall()
    cur.execute("SELECT id,code,name FROM suppliers WHERE active=1 ORDER BY name")
    suppliers = cur.fetchall()
    cur.execute("SELECT id,code,name,type FROM warehouses WHERE active=1 ORDER BY name")
    warehouses = cur.fetchall()
    cur.execute("""SELECT p.id,p.code,p.name,p.group_type,p.uom,
        COALESCE(pg.stock_mode, CASE p.group_type WHEN 'A' THEN 'serial' WHEN 'C' THEN 'cable'
            WHEN 'D' THEN 'subscription' ELSE 'qty' END) as stock_mode
        FROM products p LEFT JOIN product_groups pg ON p.group_type=pg.code
        WHERE p.active=1 ORDER BY p.name""")
    products = cur.fetchall()
    cur.execute("SELECT id,code,name,rate FROM tax_rates WHERE active=1 ORDER BY rate")
    tax_rates = cur.fetchall()
    cur.execute("""SELECT gr.*, s.name as supplier_name, w.name as warehouse_name,
        u.full_name as received_by_name, po.po_no,
        (SELECT sm.doc_no FROM stock_movements sm WHERE sm.id=gr.movement_id) as movement_doc_no
        FROM goods_receipts gr
        LEFT JOIN suppliers s ON gr.supplier_id=s.id
        LEFT JOIN warehouses w ON gr.warehouse_id=w.id
        LEFT JOIN users u ON gr.received_by=u.id
        LEFT JOIN purchase_orders po ON gr.po_id=po.id
        ORDER BY gr.created_at DESC""")
    grns = cur.fetchall()
    cur.execute("""SELECT si.*, s.name as supplier_name, po.po_no,
        u.full_name as created_by_name
        FROM supplier_invoices si
        LEFT JOIN suppliers s ON si.supplier_id=s.id
        LEFT JOIN purchase_orders po ON si.po_id=po.id
        LEFT JOIN users u ON si.created_by=u.id
        ORDER BY si.created_at DESC""")
    invoices = cur.fetchall()
    cur.execute("""SELECT sp.*, s.name as supplier_name, si.invoice_no,
        u.full_name as created_by_name
        FROM supplier_payments sp
        LEFT JOIN suppliers s ON sp.supplier_id=s.id
        LEFT JOIN supplier_invoices si ON sp.invoice_id=si.id
        LEFT JOIN users u ON sp.created_by=u.id
        ORDER BY sp.created_at DESC""")
    payments = cur.fetchall()
    cur.execute("""SELECT sr.*, s.name as supplier_name, w.name as warehouse_name,
        po.po_no, u.full_name as created_by_name
        FROM supplier_returns sr
        LEFT JOIN suppliers s ON sr.supplier_id=s.id
        LEFT JOIN warehouses w ON sr.warehouse_id=w.id
        LEFT JOIN purchase_orders po ON sr.po_id=po.id
        LEFT JOIN users u ON sr.created_by=u.id
        ORDER BY sr.created_at DESC""")
    returns_ = cur.fetchall()
    cur.execute("""SELECT s.id, s.code, s.name,
        COALESCE(inv.total_inv,0) as total_invoiced,
        COALESCE(inv.total_paid,0) as total_paid,
        COALESCE(inv.total_inv,0)-COALESCE(inv.total_paid,0) as balance
        FROM suppliers s
        LEFT JOIN (SELECT supplier_id, SUM(total_amount) as total_inv, SUM(paid_amount) as total_paid
            FROM supplier_invoices WHERE status!='cancelled' GROUP BY supplier_id) inv ON s.id=inv.supplier_id
        WHERE s.active=1 AND (COALESCE(inv.total_inv,0)>0 OR COALESCE(inv.total_paid,0)>0)
        ORDER BY balance DESC""")
    congno = cur.fetchall()
    cur.close(); c.close()
    return render("main.html", page="procurement", prs=prs, pos=pos,
        suppliers=suppliers, warehouses=warehouses, products=products,
        tax_rates=tax_rates, grns=grns, invoices=invoices, payments=payments,
        returns_=returns_, congno=congno, **base_ctx())


PR_STATUS_LABEL = {"draft":"Nháp","submitted":"Chờ duyệt","approved":"Đã duyệt",
    "converted":"Đã chuyển PO","rejected":"Từ chối","cancelled":"Đã hủy"}
PO_STATUS_LABEL = {"draft":"Nháp","confirmed":"Đã xác nhận","partial_received":"Nhận 1 phần",
    "received":"Đã nhận đủ - Đóng","cancelled":"Đã hủy"}


@app.route("/wms/api/pr/export")
def api_export_pr():
    if not logged_in(): return jsonify({"ok":False}), 401
    if not procurement_role_ok(): return jsonify({"ok":False,"error":"Không có quyền"}), 403
    c = get_db(); cur = c.cursor(dictionary=True)
    cur.execute("""SELECT pr.*, s.name as supplier_name, w.name as warehouse_name,
        u1.full_name as requested_by_name, u2.full_name as approved_by_name,
        (SELECT COUNT(*) FROM pr_lines WHERE pr_id=pr.id) as line_count
        FROM purchase_requests pr
        LEFT JOIN suppliers s ON pr.supplier_id=s.id
        LEFT JOIN warehouses w ON pr.warehouse_id=w.id
        LEFT JOIN users u1 ON pr.requested_by=u1.id
        LEFT JOIN users u2 ON pr.approved_by=u2.id
        ORDER BY pr.created_at DESC""")
    rows = cur.fetchall(); cur.close(); c.close()
    return export_xlsx_response("PR", [
        ("Số PR","pr_no"), ("Nhà cung cấp","supplier_name"), ("Kho nhận","warehouse_name"),
        ("Số dòng","line_count"), ("Tổng tiền","total_amount"),
        ("Trạng thái", lambda r: PR_STATUS_LABEL.get(r.get("status"), r.get("status") or "")),
        ("Người tạo","requested_by_name"), ("Người duyệt","approved_by_name"),
        ("Ngày tạo", lambda r: str(r.get("created_at") or "")),
    ], rows, "pr.xlsx")


@app.route("/wms/api/po/export")
def api_export_po_list():
    if not logged_in(): return jsonify({"ok":False}), 401
    if not procurement_role_ok(): return jsonify({"ok":False,"error":"Không có quyền"}), 403
    c = get_db(); cur = c.cursor(dictionary=True)
    cur.execute("""SELECT po.*, s.name as supplier_name, w.name as warehouse_name,
        u1.full_name as created_by_name, u2.full_name as confirmed_by_name,
        (SELECT COUNT(*) FROM po_lines WHERE po_id=po.id) as line_count,
        (SELECT COALESCE(SUM(qty_received),0) FROM po_lines WHERE po_id=po.id) as total_received,
        (SELECT COALESCE(SUM(quantity),0) FROM po_lines WHERE po_id=po.id) as total_ordered
        FROM purchase_orders po
        LEFT JOIN suppliers s ON po.supplier_id=s.id
        LEFT JOIN warehouses w ON po.warehouse_id=w.id
        LEFT JOIN users u1 ON po.created_by=u1.id
        LEFT JOIN users u2 ON po.confirmed_by=u2.id
        ORDER BY po.created_at DESC""")
    rows = cur.fetchall(); cur.close(); c.close()
    return export_xlsx_response("PO", [
        ("Số PO","po_no"), ("Nhà cung cấp","supplier_name"), ("Kho nhận","warehouse_name"),
        ("Số dòng","line_count"), ("Tổng tiền","total_amount"),
        ("Đã nhận","total_received"), ("Đã đặt","total_ordered"),
        ("Trạng thái", lambda r: PO_STATUS_LABEL.get(r.get("status"), r.get("status") or "")),
        ("Người tạo","created_by_name"), ("Người xác nhận","confirmed_by_name"),
        ("Ngày tạo", lambda r: str(r.get("created_at") or "")),
    ], rows, "po.xlsx")

@app.route("/wms/api/pr", methods=["POST"])
def api_create_pr():
    if not logged_in(): return jsonify({"ok":False}), 401
    if not procurement_role_ok(): return jsonify({"ok":False,"error":"Không có quyền"}), 403
    d = request.json
    try:
        c = get_db(); cur = c.cursor()
        pr_no = gen_doc_no("PR")
        cur.execute("""INSERT INTO purchase_requests
            (pr_no, supplier_id, warehouse_id, notes, requested_by)
            VALUES (%s,%s,%s,%s,%s)""",
            (pr_no, d.get("supplier_id"), d["warehouse_id"],
             d.get("notes",""), session["user_id"]))
        pr_id = cur.lastrowid
        total = 0
        for line in d.get("lines",[]):
            qty = float(line["quantity"])
            _qe = qty_unit_error(cur, line["product_id"], qty)
            if _qe:
                c.rollback(); cur.close(); c.close()
                return jsonify({"ok":False,"error":_qe})
            price = float(line.get("unit_price",0))
            cur.execute("""INSERT INTO pr_lines (pr_id,product_id,quantity,unit_price,notes)
                VALUES (%s,%s,%s,%s,%s)""",
                (pr_id, line["product_id"], qty, price, line.get("notes","")))
            total += qty * price
        cur.execute("UPDATE purchase_requests SET total_amount=%s WHERE id=%s", (total, pr_id))
        c.commit(); cur.close(); c.close()
        log_action(f"Tạo PR {pr_no}", "purchase_requests", pr_id)
        return jsonify({"ok":True,"pr_no":pr_no,"id":pr_id})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/pr/<int:pr_id>", methods=["GET"])
def api_get_pr(pr_id):
    if not logged_in(): return jsonify({"ok":False}), 401
    c = get_db(); cur = c.cursor(dictionary=True)
    cur.execute("""SELECT pr.*, s.name as supplier_name, w.name as warehouse_name
        FROM purchase_requests pr
        LEFT JOIN suppliers s ON pr.supplier_id=s.id
        LEFT JOIN warehouses w ON pr.warehouse_id=w.id
        WHERE pr.id=%s""", (pr_id,))
    pr = cur.fetchone()
    if not pr: cur.close(); c.close(); return jsonify({"ok":False,"error":"Không tìm thấy"})
    cur.execute("""SELECT pl.*, p.code as product_code, p.name as product_name, p.uom
        FROM pr_lines pl JOIN products p ON pl.product_id=p.id
        WHERE pl.pr_id=%s""", (pr_id,))
    pr["lines"] = cur.fetchall()
    cur.close(); c.close()
    return jsonify({"ok":True,"data":_procurement_json(pr)})

@app.route("/wms/api/pr/<int:pr_id>", methods=["PUT"])
def api_edit_pr(pr_id):
    if not logged_in(): return jsonify({"ok":False}), 401
    if not procurement_role_ok(): return jsonify({"ok":False,"error":"Không có quyền"}), 403
    d = request.json
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("SELECT status FROM purchase_requests WHERE id=%s", (pr_id,))
        row = cur.fetchone()
        if not row: return jsonify({"ok":False,"error":"Không tìm thấy"})
        if row[0] not in ('draft',):
            return jsonify({"ok":False,"error":"Chỉ sửa được PR ở trạng thái Nháp"})
        cur.execute("""UPDATE purchase_requests
            SET supplier_id=%s, warehouse_id=%s, notes=%s WHERE id=%s""",
            (d.get("supplier_id"), d["warehouse_id"], d.get("notes",""), pr_id))
        cur.execute("DELETE FROM pr_lines WHERE pr_id=%s", (pr_id,))
        total = 0
        for line in d.get("lines",[]):
            qty = float(line["quantity"])
            _qe = qty_unit_error(cur, line["product_id"], qty)
            if _qe:
                c.rollback(); cur.close(); c.close()
                return jsonify({"ok":False,"error":_qe})
            price = float(line.get("unit_price",0))
            cur.execute("""INSERT INTO pr_lines (pr_id,product_id,quantity,unit_price,notes)
                VALUES (%s,%s,%s,%s,%s)""",
                (pr_id, line["product_id"], qty, price, line.get("notes","")))
            total += qty * price
        cur.execute("UPDATE purchase_requests SET total_amount=%s WHERE id=%s", (total, pr_id))
        c.commit(); cur.close(); c.close()
        return jsonify({"ok":True})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/pr/<int:pr_id>/submit", methods=["POST"])
def api_submit_pr(pr_id):
    if not logged_in(): return jsonify({"ok":False}), 401
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("SELECT status, pr_no FROM purchase_requests WHERE id=%s", (pr_id,))
        row = cur.fetchone()
        if not row: return jsonify({"ok":False,"error":"Không tìm thấy"})
        if row[0] != 'draft': return jsonify({"ok":False,"error":"Chỉ gửi duyệt từ trạng thái Nháp"})
        pr_no = row[1]
        cur.execute("SELECT COUNT(*) FROM pr_lines WHERE pr_id=%s", (pr_id,))
        if cur.fetchone()[0] == 0: return jsonify({"ok":False,"error":"PR chưa có dòng nào"})
        cur.execute("UPDATE purchase_requests SET status='submitted', submitted_at=NOW() WHERE id=%s", (pr_id,))
        c.commit(); cur.close(); c.close()
        # hotfix80: bao cho Admin/BGD co PR can duyet.
        notify_roles(['admin','director'], "pr_submitted", f"PR {pr_no} chờ duyệt",
            "Bấm để xem chi tiết và duyệt PR", "/wms/procurement")
        log_action(f"Gửi duyệt PR #{pr_id}", "purchase_requests", pr_id)
        return jsonify({"ok":True})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/pr/<int:pr_id>/approve", methods=["POST"])
def api_approve_pr(pr_id):
    if not logged_in(): return jsonify({"ok":False}), 401
    if get_role() not in ('admin','director'): return jsonify({"ok":False,"error":"Chỉ Admin/Ban Giám đốc được duyệt"}), 403
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("SELECT status, pr_no, requested_by FROM purchase_requests WHERE id=%s", (pr_id,))
        row = cur.fetchone()
        if not row: return jsonify({"ok":False,"error":"Không tìm thấy"})
        if row[0] != 'submitted': return jsonify({"ok":False,"error":"PR chưa được gửi duyệt"})
        pr_no, requested_by = row[1], row[2]
        cur.execute("""UPDATE purchase_requests
            SET status='approved', approved_by=%s, approved_at=NOW() WHERE id=%s""",
            (session["user_id"], pr_id))
        c.commit(); cur.close(); c.close()
        # hotfix80: bao cho nguoi tao PR biet PR da duoc duyet.
        if requested_by:
            notify(requested_by, "pr_approved", f"PR {pr_no} đã được duyệt",
                "Bấm để xem chi tiết PR", "/wms/procurement")
        log_action(f"Duyệt PR #{pr_id}", "purchase_requests", pr_id)
        return jsonify({"ok":True})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/pr/<int:pr_id>/reject", methods=["POST"])
def api_reject_pr(pr_id):
    if not logged_in(): return jsonify({"ok":False}), 401
    if get_role() not in ('admin','director'): return jsonify({"ok":False,"error":"Chỉ Admin/Ban Giám đốc được từ chối"}), 403
    d = request.json or {}
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("SELECT status, pr_no, requested_by FROM purchase_requests WHERE id=%s", (pr_id,))
        row = cur.fetchone()
        if not row: return jsonify({"ok":False,"error":"Không tìm thấy"})
        if row[0] != 'submitted': return jsonify({"ok":False,"error":"PR chưa được gửi duyệt"})
        pr_no, requested_by = row[1], row[2]
        reason = d.get("reason","")
        cur.execute("""UPDATE purchase_requests
            SET status='rejected', approved_by=%s, approved_at=NOW(),
            notes=CONCAT(IFNULL(notes,''), '\n[Từ chối] ', %s) WHERE id=%s""",
            (session["user_id"], reason, pr_id))
        c.commit(); cur.close(); c.close()
        # hotfix80: bao cho nguoi tao PR biet PR bi tu choi.
        if requested_by:
            notify(requested_by, "pr_rejected", f"PR {pr_no} bị từ chối",
                reason or "Bấm để xem chi tiết PR", "/wms/procurement")
        log_action(f"Từ chối PR #{pr_id}: {reason}", "purchase_requests", pr_id)
        return jsonify({"ok":True})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/pr/<int:pr_id>/convert", methods=["POST"])
def api_convert_pr_to_po(pr_id):
    if not logged_in(): return jsonify({"ok":False}), 401
    if not procurement_role_ok(): return jsonify({"ok":False,"error":"Không có quyền"}), 403
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("SELECT * FROM purchase_requests WHERE id=%s", (pr_id,))
        pr = cur.fetchone()
        if not pr: return jsonify({"ok":False,"error":"Không tìm thấy PR"})
        if pr["status"] != 'approved': return jsonify({"ok":False,"error":"PR chưa được duyệt"})
        if not pr["supplier_id"]:
            return jsonify({"ok":False,"error":"PR chưa chọn nhà cung cấp - hãy bổ sung NCC trước khi chuyển PO"})
        po_no = gen_doc_no("PO")
        cur.execute("""INSERT INTO purchase_orders
            (po_no, pr_id, supplier_id, warehouse_id, vat_rate, notes, created_by)
            VALUES (%s,%s,%s,%s,10,%s,%s)""",
            (po_no, pr_id, pr["supplier_id"], pr["warehouse_id"],
             "Tạo từ " + pr["pr_no"], session["user_id"]))
        po_id = cur.lastrowid
        cur.execute("SELECT * FROM pr_lines WHERE pr_id=%s", (pr_id,))
        lines = cur.fetchall()
        total = 0
        for l in lines:
            cur.execute("""INSERT INTO po_lines (po_id,product_id,quantity,unit_price,vat_rate,notes)
                VALUES (%s,%s,%s,%s,10,%s)""",
                (po_id, l["product_id"], l["quantity"], l["unit_price"], l.get("notes","")))
            total += float(l["quantity"]) * float(l["unit_price"])
        grand = round(total * 1.10, 0)
        cur.execute("UPDATE purchase_orders SET total_amount=%s WHERE id=%s", (grand, po_id))
        cur.execute("UPDATE purchase_requests SET status='converted' WHERE id=%s", (pr_id,))
        c.commit(); cur.close(); c.close()
        log_action(f"Chuyển {pr['pr_no']} -> {po_no}", "purchase_orders", po_id)
        return jsonify({"ok":True,"po_no":po_no,"po_id":po_id})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/po", methods=["POST"])
def api_create_po():
    if not logged_in(): return jsonify({"ok":False}), 401
    if not procurement_role_ok(): return jsonify({"ok":False,"error":"Không có quyền"}), 403
    d = request.json
    try:
        c = get_db(); cur = c.cursor()
        po_no = gen_doc_no("PO")
        cur.execute("""INSERT INTO purchase_orders
            (po_no, supplier_id, warehouse_id, vat_rate, discount_amount, notes, expected_date, created_by)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
            (po_no, d["supplier_id"], d["warehouse_id"],
             d.get("vat_rate",10), d.get("discount_amount",0),
             d.get("notes",""), d.get("expected_date") or None, session["user_id"]))
        po_id = cur.lastrowid
        head_vat = float(d.get("vat_rate", 10) or 0)
        saved = []
        for line in d.get("lines",[]):
            qty = float(line["quantity"])
            _qe = qty_unit_error(cur, line["product_id"], qty)
            if _qe:
                c.rollback(); cur.close(); c.close()
                return jsonify({"ok":False,"error":_qe})
            price = float(line.get("unit_price",0) or 0)
            vat = float(line["vat_rate"]) if line.get("vat_rate") not in (None, "") else head_vat
            cur.execute("""INSERT INTO po_lines (po_id,product_id,quantity,unit_price,vat_rate,notes)
                VALUES (%s,%s,%s,%s,%s,%s)""",
                (po_id, line["product_id"], qty, price, vat, line.get("notes","")))
            saved.append({"quantity":qty,"unit_price":price,"vat_rate":vat})
        _, _, grand = _po_totals(saved, d.get("discount_amount", 0))
        cur.execute("UPDATE purchase_orders SET total_amount=%s WHERE id=%s", (grand, po_id))
        c.commit(); cur.close(); c.close()
        log_action(f"Tạo PO {po_no}", "purchase_orders", po_id)
        return jsonify({"ok":True,"po_no":po_no,"id":po_id})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})

def _procurement_json(doc):
    """Chuan hoa ban ghi PR/PO/Hoa don truoc khi tra ve JSON: Decimal ->
    float (de JS tinh toan/hien thi dung, khong bi "5.00"/"99960.00" bi cat
    trong o nhap), date -> 'YYYY-MM-DD' (de gan thang vao <input type=date>;
    truoc day jsonify tra ve dang 'Thu, 12 Nov 2026 00:00:00 GMT' nen o Ngay
    du kien nhan luon trong khi mo Sua PO)."""
    import decimal
    def conv(v):
        if isinstance(v, decimal.Decimal): return float(v)
        if isinstance(v, datetime.datetime): return v.strftime("%Y-%m-%d %H:%M")
        if isinstance(v, datetime.date): return v.isoformat()
        return v
    out = {k: conv(v) for k, v in doc.items() if k != "lines"}
    if "lines" in doc:
        out["lines"] = [{k: conv(v) for k, v in l.items()} for l in doc["lines"]]
    return out

def _po_totals(lines, discount=0):
    """Tinh tien PO theo VAT TUNG DONG: tra ve (tam_tinh, tien_vat, tong)."""
    sub = 0.0; vat = 0.0
    for l in lines:
        amt = float(l["quantity"]) * float(l.get("unit_price") or 0)
        sub += amt
        vat += round(amt * float(l.get("vat_rate") or 0) / 100, 0)
    return sub, vat, round(sub + vat - float(discount or 0), 0)

@app.route("/wms/api/po/<int:po_id>", methods=["GET"])
def api_get_po(po_id):
    if not logged_in(): return jsonify({"ok":False}), 401
    c = get_db(); cur = c.cursor(dictionary=True)
    cur.execute("""SELECT po.*, s.name as supplier_name, w.name as warehouse_name
        FROM purchase_orders po
        LEFT JOIN suppliers s ON po.supplier_id=s.id
        LEFT JOIN warehouses w ON po.warehouse_id=w.id
        WHERE po.id=%s""", (po_id,))
    po = cur.fetchone()
    if not po: cur.close(); c.close(); return jsonify({"ok":False,"error":"Không tìm thấy"})
    cur.execute("""SELECT pl.*, p.code as product_code, p.name as product_name,
        p.uom, p.group_type, COALESCE(pg.stock_mode,
            CASE p.group_type WHEN 'A' THEN 'serial' WHEN 'C' THEN 'cable'
                 WHEN 'D' THEN 'subscription' ELSE 'qty' END) as stock_mode,
        (SELECT COALESCE(SUM(il.quantity),0) FROM invoice_lines il
            JOIN supplier_invoices si ON il.invoice_id=si.id
            WHERE si.status!='cancelled' AND (il.po_line_id=pl.id
              OR (il.po_line_id IS NULL AND si.po_id=pl.po_id AND il.product_id=pl.product_id))) as qty_invoiced
        FROM po_lines pl JOIN products p ON pl.product_id=p.id
        LEFT JOIN product_groups pg ON p.group_type=pg.code
        WHERE pl.po_id=%s ORDER BY pl.id""", (po_id,))
    po["lines"] = cur.fetchall()
    cur.close(); c.close()
    return jsonify({"ok":True,"data":_procurement_json(po)})

@app.route("/wms/api/po/<int:po_id>", methods=["PUT"])
def api_edit_po(po_id):
    if not logged_in(): return jsonify({"ok":False}), 401
    if not procurement_role_ok(): return jsonify({"ok":False,"error":"Không có quyền"}), 403
    d = request.json
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("SELECT status FROM purchase_orders WHERE id=%s", (po_id,))
        row = cur.fetchone()
        if not row: return jsonify({"ok":False,"error":"Không tìm thấy"})
        if row[0] != 'draft': return jsonify({"ok":False,"error":"Chỉ sửa PO ở trạng thái Nháp"})
        cur.execute("""UPDATE purchase_orders
            SET supplier_id=%s, warehouse_id=%s, vat_rate=%s, discount_amount=%s,
            notes=%s, expected_date=%s WHERE id=%s""",
            (d["supplier_id"], d["warehouse_id"], d.get("vat_rate",10),
             d.get("discount_amount",0), d.get("notes",""),
             d.get("expected_date") or None, po_id))
        cur.execute("DELETE FROM po_lines WHERE po_id=%s", (po_id,))
        head_vat = float(d.get("vat_rate", 10) or 0)
        saved = []
        for line in d.get("lines",[]):
            qty = float(line["quantity"])
            _qe = qty_unit_error(cur, line["product_id"], qty)
            if _qe:
                c.rollback(); cur.close(); c.close()
                return jsonify({"ok":False,"error":_qe})
            price = float(line.get("unit_price",0) or 0)
            vat = float(line["vat_rate"]) if line.get("vat_rate") not in (None, "") else head_vat
            cur.execute("""INSERT INTO po_lines (po_id,product_id,quantity,unit_price,vat_rate,notes)
                VALUES (%s,%s,%s,%s,%s,%s)""",
                (po_id, line["product_id"], qty, price, vat, line.get("notes","")))
            saved.append({"quantity":qty,"unit_price":price,"vat_rate":vat})
        _, _, grand = _po_totals(saved, d.get("discount_amount", 0))
        cur.execute("UPDATE purchase_orders SET total_amount=%s WHERE id=%s", (grand, po_id))
        c.commit(); cur.close(); c.close()
        return jsonify({"ok":True})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/po/<int:po_id>/confirm", methods=["POST"])
def api_confirm_po(po_id):
    if not logged_in(): return jsonify({"ok":False}), 401
    if not procurement_role_ok(): return jsonify({"ok":False,"error":"Không có quyền"}), 403
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("SELECT status FROM purchase_orders WHERE id=%s", (po_id,))
        row = cur.fetchone()
        if not row: return jsonify({"ok":False,"error":"Không tìm thấy"})
        if row[0] != 'draft': return jsonify({"ok":False,"error":"PO không ở trạng thái Nháp"})
        cur.execute("SELECT COUNT(*) FROM po_lines WHERE po_id=%s", (po_id,))
        if cur.fetchone()[0] == 0: return jsonify({"ok":False,"error":"PO chưa có dòng nào"})
        cur.execute("""UPDATE purchase_orders
            SET status='confirmed', confirmed_by=%s, confirmed_at=NOW() WHERE id=%s""",
            (session["user_id"], po_id))
        c.commit(); cur.close(); c.close()
        log_action(f"Xác nhận PO #{po_id}", "purchase_orders", po_id)
        return jsonify({"ok":True})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})

def can_receive_po(po_warehouse_id=None):
    """Ai duoc lap phieu nhap kho theo PO: nhom Mua hang (module procurement)
    VA Thu kho - Thu kho tong nhan cho moi kho, Thu kho chi nhanh chi nhan PO
    giao ve dung kho cua minh."""
    if is_readonly(): return False
    if procurement_role_ok() or is_super(): return True
    role = get_role()
    if role == 'warehouse_central': return True
    if role == 'warehouse_branch':
        return po_warehouse_id is None or po_warehouse_id == session.get('warehouse_id')
    return False

@app.route("/wms/api/po/<int:po_id>/receive", methods=["POST"])
def api_receive_po(po_id):
    """BUOC 1 - Mua hang ghi nhan NCC da giao hang (phieu nhan hang GRN).
    Chi ghi so luong da giao, cap nhat PO (nhan du -> tu dong DONG). CHUA cong
    ton kho: Thu kho lap "Phieu nhap kho theo PO" o buoc 2 (api_post_po_inbound)."""
    if not logged_in(): return jsonify({"ok":False}), 401
    if not can_receive_po(): return jsonify({"ok":False,"error":"Không có quyền"}), 403
    d = request.json or {}
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("SELECT * FROM purchase_orders WHERE id=%s", (po_id,))
        po = cur.fetchone()
        if not po: return jsonify({"ok":False,"error":"Không tìm thấy PO"})
        if not can_receive_po(po["warehouse_id"]):
            return jsonify({"ok":False,"error":"PO này giao về kho khác - bạn không được nhận"}), 403
        if po["status"] not in ('confirmed','partial_received'):
            return jsonify({"ok":False,"error":"PO chưa xác nhận hoặc đã nhận đủ"})
        lines = []
        for line in d.get("lines",[]):
            cur.execute("""SELECT pl.*, p.code as product_code FROM po_lines pl
                JOIN products p ON pl.product_id=p.id WHERE pl.id=%s AND pl.po_id=%s""", (line.get("po_line_id"), po_id))
            pl = cur.fetchone()
            if not pl: continue
            qty = float(line.get("quantity") or 0)
            _qe = qty_unit_error(cur, pl["product_id"], qty)
            if _qe:
                c.rollback(); cur.close(); c.close()
                return jsonify({"ok":False,"error":_qe})
            if qty <= 0: continue
            remaining = float(pl["quantity"]) - float(pl["qty_received"])
            if qty > remaining + 1e-9:
                return jsonify({"ok":False,"error":f"{pl['product_code']}: nhận {qty:g} vượt số còn phải nhận ({remaining:g})"})
            lines.append((pl, qty))
        if not lines:
            return jsonify({"ok":False,"error":"Không có dòng nào được nhận"})
        grn_no = gen_doc_no("GR")
        params = [grn_no, po_id, None, po["supplier_id"], po["warehouse_id"],
                  d.get("delivery_note_no",""), d.get("delivery_date") or None,
                  d.get("notes",""), session["user_id"]]
        sql = """INSERT INTO goods_receipts
            (grn_no,po_id,movement_id,supplier_id,warehouse_id,delivery_note_no,delivery_date,notes,received_by)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)"""
        try:
            cur.execute(sql, params)
        except mysql.connector.errors.IntegrityError:
            params[2] = 0   # cot movement_id khong cho NULL -> dung 0 = "chua nhap kho"
            cur.execute(sql, params)
        grn_id = cur.lastrowid
        for pl, qty in lines:
            cur.execute("""INSERT INTO grn_lines (grn_id,po_line_id,product_id,qty_delivered,qty_accepted)
                VALUES (%s,%s,%s,%s,%s)""", (grn_id, pl["id"], pl["product_id"], qty, qty))
            cur.execute("UPDATE po_lines SET qty_received=qty_received+%s WHERE id=%s", (qty, pl["id"]))
        cur.execute("""SELECT SUM(quantity) as total_qty, SUM(qty_received) as total_recv
            FROM po_lines WHERE po_id=%s""", (po_id,))
        sums = cur.fetchone()
        po_closed = float(sums["total_recv"] or 0) >= float(sums["total_qty"] or 0)
        cur.execute("UPDATE purchase_orders SET status=%s WHERE id=%s",
            ('received' if po_closed else 'partial_received', po_id))
        c.commit(); cur.close(); c.close()
        log_action(f"Nhận hàng PO {po['po_no']} -> {grn_no}" + (" (đã nhận đủ - đóng PO)" if po_closed else ""), "purchase_orders", po_id)
        notify_roles(['warehouse_central','warehouse_branch'], "po_received", f"{po['po_no']}: chờ lập phiếu nhập kho",
            f"Phiếu nhận hàng {grn_no} đã ghi nhận – vào Phiếu nhập/xuất › Nhập kho theo PO", "/wms/movements?inbound_po=" + str(po_id))
        return jsonify({"ok":True,"grn_no":grn_no,"po_closed":po_closed,"po_no":po["po_no"]})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})


PENDING_GRN_SQL = "(gr.movement_id IS NULL OR gr.movement_id=0)"

def _po_pending_inbound(cur, po_id):
    """So luong da nhan hang (GRN) nhung CHUA lap phieu nhap kho, theo dong PO."""
    cur.execute(f"""SELECT gl.po_line_id, gl.product_id, SUM(gl.qty_accepted) as qty,
            p.code as product_code, p.name as product_name, p.uom, p.group_type,
            COALESCE(pg.stock_mode, CASE p.group_type WHEN 'A' THEN 'serial' WHEN 'C' THEN 'cable'
                WHEN 'D' THEN 'subscription' ELSE 'qty' END) as stock_mode,
            MAX(pl.unit_price) as unit_price
        FROM goods_receipts gr JOIN grn_lines gl ON gl.grn_id=gr.id
        JOIN products p ON gl.product_id=p.id
        LEFT JOIN product_groups pg ON p.group_type=pg.code
        LEFT JOIN po_lines pl ON gl.po_line_id=pl.id
        WHERE gr.po_id=%s AND {PENDING_GRN_SQL}
        GROUP BY gl.po_line_id, gl.product_id, p.code, p.name, p.uom, p.group_type, pg.stock_mode
        ORDER BY gl.po_line_id""", (po_id,))
    return cur.fetchall()

@app.route("/wms/api/po/<int:po_id>/pending-inbound")
def api_po_pending_inbound(po_id):
    if not logged_in(): return jsonify({"ok":False}), 401
    if not can_receive_po(): return jsonify({"ok":False,"error":"Không có quyền"}), 403
    c = get_db(); cur = c.cursor(dictionary=True)
    try:
        cur.execute("""SELECT po.id, po.po_no, po.status, po.warehouse_id, s.name as supplier_name, w.name as warehouse_name
            FROM purchase_orders po LEFT JOIN suppliers s ON po.supplier_id=s.id
            LEFT JOIN warehouses w ON po.warehouse_id=w.id WHERE po.id=%s""", (po_id,))
        po = cur.fetchone()
        if not po: return jsonify({"ok":False,"error":"Không tìm thấy PO"})
        lines = _po_pending_inbound(cur, po_id)
        cur.execute(f"""SELECT gr.grn_no, gr.delivery_note_no, gr.delivery_date, gr.created_at
            FROM goods_receipts gr WHERE gr.po_id=%s AND {PENDING_GRN_SQL} ORDER BY gr.created_at""", (po_id,))
        grns = cur.fetchall()
    finally:
        cur.close(); c.close()
    for l in lines:
        l["qty"] = float(l["qty"] or 0); l["unit_price"] = float(l["unit_price"] or 0)
    for g in grns:
        g["delivery_date"] = g["delivery_date"].strftime("%d/%m/%Y") if g.get("delivery_date") else ""
        g["created_at"] = g["created_at"].strftime("%d/%m/%Y %H:%M") if g.get("created_at") else ""
    po["status_label"] = PO_STATUS_LABEL.get(po["status"], po["status"])
    return jsonify({"ok":True,"data":{"po":po,"lines":lines,"grns":grns}})

@app.route("/wms/api/po/<int:po_id>/post-inbound", methods=["POST"])
def api_post_po_inbound(po_id):
    """BUOC 2 - Thu kho lap phieu nhap kho theo PO: nhap TOAN BO so luong da
    nhan (cac GRN chua nhap kho) vao kho cua PO, cong ton (serial/so luong/cap/
    thue bao), gan phieu nhap vao cac GRN do."""
    if not logged_in(): return jsonify({"ok":False}), 401
    if not can_receive_po(): return jsonify({"ok":False,"error":"Không có quyền"}), 403
    d = request.json or {}
    try:
        c = get_db(); cur = c.cursor(dictionary=True); tc = c.cursor()
        cur.execute("SELECT * FROM purchase_orders WHERE id=%s", (po_id,))
        po = cur.fetchone()
        if not po: return jsonify({"ok":False,"error":"Không tìm thấy PO"})
        if not can_receive_po(po["warehouse_id"]):
            return jsonify({"ok":False,"error":"PO này giao về kho khác - bạn không được nhập"}), 403
        pending = _po_pending_inbound(cur, po_id)
        if not pending:
            return jsonify({"ok":False,"error":"PO này không còn hàng chờ nhập kho"})
        sent = {int(l.get("po_line_id") or 0): l for l in d.get("lines", [])}
        doc_no = gen_doc_no("IN")
        cur.execute("""INSERT INTO stock_movements
            (doc_no,type,to_warehouse_id,supplier_id,ref_doc,status,notes,created_by)
            VALUES (%s,'inbound',%s,%s,%s,'confirmed',%s,%s)""",
            (doc_no, po["warehouse_id"], po["supplier_id"], po["po_no"],
             d.get("notes") or ("Nhập kho theo " + po["po_no"]), session["user_id"]))
        mov_id = cur.lastrowid
        seen = set()
        for pl in pending:
            product_id = pl["product_id"]; qty = float(pl["qty"] or 0)
            mode = pl["stock_mode"] or "qty"
            ln = sent.get(int(pl["po_line_id"] or 0), {})
            lot = (ln.get("lot_no") or "").strip()
            if mode == "serial":
                raw = ln.get("serials") or []
                sns = []
                for x in raw:
                    sval = x.get("serial") if isinstance(x, dict) else x
                    if not sval or not str(sval).strip(): continue
                    sn = normalize_serial(sval)
                    if not sn:
                        c.rollback(); return jsonify({"ok":False,"error":f"Serial \"{sval}\" sai định dạng"})
                    if sn in seen:
                        c.rollback(); return jsonify({"ok":False,"error":f"Serial {sn} bị nhập trùng trong phiếu"})
                    seen.add(sn); sns.append(sn)
                if len(sns) != int(round(qty)):
                    c.rollback()
                    return jsonify({"ok":False,"error":f"{pl['product_code']}: cần đúng {qty:g} serial (đang có {len(sns)})"})
                for sn in sns:
                    try:
                        cur.execute("""INSERT INTO serial_items (product_id,serial,mac,warehouse_id,status,lot_no,warranty_until)
                            VALUES (%s,%s,%s,%s,'in_stock',%s,%s)""",
                            (product_id, sn, "", po["warehouse_id"], lot, ln.get("warranty_until") or None))
                    except mysql.connector.errors.IntegrityError:
                        c.rollback()
                        return jsonify({"ok":False,"error":f"Serial \"{sn}\" đã tồn tại trong hệ thống — không thể nhập trùng"})
                    cur.execute("INSERT INTO movement_lines (movement_id,product_id,serial_item_id,quantity) VALUES (%s,%s,%s,1)",
                        (mov_id, product_id, cur.lastrowid))
            elif mode == "cable":
                cur.execute("""INSERT INTO cable_rolls (roll_code,product_id,warehouse_id,length_initial,length_remaining,lot_no)
                    VALUES (%s,%s,%s,%s,%s,%s)""", (f"ROLL-{doc_no}-{product_id}", product_id, po["warehouse_id"], qty, qty, lot))
                cur.execute("INSERT INTO movement_lines (movement_id,product_id,cable_roll_id,length_used) VALUES (%s,%s,%s,%s)",
                    (mov_id, product_id, cur.lastrowid, qty))
            elif mode == "subscription":
                for _ in range(max(1, int(round(qty)))):
                    term = int(ln.get("term_months") or 12)
                    start = ln.get("start_date") or datetime.date.today().isoformat()
                    cur.execute("""INSERT INTO input_subscriptions
                        (product_id,supplier_id,warehouse_id,contract_no,term_months,start_date,end_date,monthly_cost,status,notes)
                        VALUES (%s,%s,%s,%s,%s,%s,DATE_ADD(%s, INTERVAL %s MONTH),%s,'active',%s)""",
                        (product_id, po["supplier_id"], po["warehouse_id"], po["po_no"], term, start, start, term,
                         float(pl.get("unit_price") or 0), "Nhập kho theo PO - vui lòng kiểm tra lại kỳ hạn/ngày bắt đầu"))
                    cur.execute("INSERT INTO movement_lines (movement_id,product_id,subscription_id,quantity) VALUES (%s,%s,%s,1)",
                        (mov_id, product_id, cur.lastrowid))
            else:
                cur.execute("""INSERT INTO stock_balance (product_id,warehouse_id,lot_no,quantity) VALUES (%s,%s,%s,%s)
                    ON DUPLICATE KEY UPDATE quantity=quantity+%s""", (product_id, po["warehouse_id"], lot, qty, qty))
                cur.execute("INSERT INTO movement_lines (movement_id,product_id,quantity,lot_no) VALUES (%s,%s,%s,%s)",
                    (mov_id, product_id, qty, lot))
        cur.execute(f"UPDATE goods_receipts gr SET gr.movement_id=%s WHERE gr.po_id=%s AND {PENDING_GRN_SQL}", (mov_id, po_id))
        c.commit(); tc.close(); cur.close(); c.close()
        log_action(f"Lập phiếu nhập kho {doc_no} theo {po['po_no']}", "stock_movements", mov_id)
        return jsonify({"ok":True,"doc_no":doc_no,"movement_id":mov_id,"po_no":po["po_no"]})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/api/po/<int:po_id>/cancel", methods=["POST"])
def api_cancel_po(po_id):
    if not logged_in(): return jsonify({"ok":False}), 401
    if not procurement_role_ok(): return jsonify({"ok":False,"error":"Không có quyền"}), 403
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("SELECT status FROM purchase_orders WHERE id=%s", (po_id,))
        row = cur.fetchone()
        if not row: return jsonify({"ok":False,"error":"Không tìm thấy"})
        if row[0] in ('received',): return jsonify({"ok":False,"error":"PO đã nhận đủ, không hủy được"})
        cur.execute("SELECT SUM(qty_received) FROM po_lines WHERE po_id=%s", (po_id,))
        recv = cur.fetchone()[0] or 0
        if float(recv) > 0: return jsonify({"ok":False,"error":"PO đã nhận hàng 1 phần, không hủy được"})
        cur.execute("UPDATE purchase_orders SET status='cancelled' WHERE id=%s", (po_id,))
        c.commit(); cur.close(); c.close()
        log_action(f"Hủy PO #{po_id}", "purchase_orders", po_id)
        return jsonify({"ok":True})
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)})

@app.route("/wms/procurement/<kind>/<int:doc_id>/print")
def print_procurement(kind, doc_id):
    """Trang In/PDF cho PR va PO (phan anh user: "Nen cho In PR, PO")."""
    if not logged_in(): return redirect("/wms/login")
    if not procurement_role_ok(): return "Không có quyền", 403
    if kind not in ("pr", "po"): return "Không tìm thấy", 404
    c = get_db(); cur = c.cursor(dictionary=True)
    if kind == "pr":
        cur.execute("""SELECT pr.*, pr.pr_no as doc_no, s.name as supplier_name, s.tax_code as supplier_tax,
            s.address as supplier_address, s.phone as supplier_phone, s.contact_person as supplier_contact,
            w.name as warehouse_name, w.address as warehouse_address,
            u1.full_name as creator, u2.full_name as approver
            FROM purchase_requests pr
            LEFT JOIN suppliers s ON pr.supplier_id=s.id
            LEFT JOIN warehouses w ON pr.warehouse_id=w.id
            LEFT JOIN users u1 ON pr.requested_by=u1.id
            LEFT JOIN users u2 ON pr.approved_by=u2.id WHERE pr.id=%s""", (doc_id,))
        doc = cur.fetchone()
        if doc:
            cur.execute("""SELECT pl.*, 0 as vat_rate, p.code as product_code, p.name as product_name, p.uom
                FROM pr_lines pl JOIN products p ON pl.product_id=p.id WHERE pl.pr_id=%s ORDER BY pl.id""", (doc_id,))
    else:
        cur.execute("""SELECT po.*, po.po_no as doc_no, s.name as supplier_name, s.tax_code as supplier_tax,
            s.address as supplier_address, s.phone as supplier_phone, s.contact_person as supplier_contact,
            w.name as warehouse_name, w.address as warehouse_address,
            u1.full_name as creator, u2.full_name as approver
            FROM purchase_orders po
            LEFT JOIN suppliers s ON po.supplier_id=s.id
            LEFT JOIN warehouses w ON po.warehouse_id=w.id
            LEFT JOIN users u1 ON po.created_by=u1.id
            LEFT JOIN users u2 ON po.confirmed_by=u2.id WHERE po.id=%s""", (doc_id,))
        doc = cur.fetchone()
        if doc:
            cur.execute("""SELECT pl.*, p.code as product_code, p.name as product_name, p.uom
                FROM po_lines pl JOIN products p ON pl.product_id=p.id WHERE pl.po_id=%s ORDER BY pl.id""", (doc_id,))
    if not doc:
        cur.close(); c.close()
        return "Không tìm thấy chứng từ", 404
    lines = cur.fetchall()
    cur.close(); c.close()
    sub, vat, total = _po_totals(lines, doc.get("discount_amount") or 0)
    status_label = (PR_STATUS_LABEL if kind == "pr" else PO_STATUS_LABEL).get(doc.get("status"), doc.get("status"))
    return render("main.html", page="proc_print", kind=kind, doc=doc, lines=lines,
        sub=sub, vat=vat, total=total, status_label=status_label, **base_ctx())

@app.route("/wms/api/po/<int:po_id>/export")
def api_export_po(po_id):
    if not logged_in(): return jsonify({"ok":False}), 401
    import openpyxl, io
    from flask import send_file
    c = get_db(); cur = c.cursor(dictionary=True)
    cur.execute("""SELECT po.*, s.name as supplier_name, w.name as warehouse_name
        FROM purchase_orders po LEFT JOIN suppliers s ON po.supplier_id=s.id
        LEFT JOIN warehouses w ON po.warehouse_id=w.id WHERE po.id=%s""", (po_id,))
    po = cur.fetchone()
    if not po: return jsonify({"ok":False,"error":"Không tìm thấy"})
    cur.execute("""SELECT pl.*, p.code as product_code, p.name as product_name, p.uom
        FROM po_lines pl JOIN products p ON pl.product_id=p.id
        WHERE pl.po_id=%s ORDER BY pl.id""", (po_id,))
    lines = cur.fetchall(); cur.close(); c.close()
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "PO"
    ws.append(["ĐƠN ĐẶT HÀNG: " + po["po_no"]])
    ws.append(["Nhà cung cấp:", po["supplier_name"] or ""])
    ws.append(["Kho nhận:", po["warehouse_name"] or ""])
    ws.append(["Ngày tạo:", str(po["created_at"])])
    ws.append([])
    ws.append(["STT","Mã SP","Tên sản phẩm","ĐVT","SL đặt","SL đã nhận","Đơn giá","Thành tiền"])
    for i, l in enumerate(lines, 1):
        ws.append([i, l["product_code"], l["product_name"], l["uom"],
            float(l["quantity"]), float(l["qty_received"]),
            float(l["unit_price"]), float(l["quantity"])*float(l["unit_price"])])
    ws.append([]); ws.append(["","","","","","","Tổng cộng:", float(po["total_amount"])])
    for col in ws.columns:
        mx = max(len(str(cell.value or "")) for cell in col)
        ws.column_dimensions[col[0].column_letter].width = min(mx + 4, 50)
    buf = io.BytesIO(); wb.save(buf); buf.seek(0)
    return send_file(buf, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True, download_name=f"{po['po_no']}.xlsx")


# ── CRM PAGES ─────────────────────────────────────────

@app.route("/crm")
def crm_index():
    if not logged_in(): return redirect("/wms/login")
    return redirect("/crm/dashboard")

@app.route("/crm/dashboard")
def crm_dashboard():
    g=require_module("crm");
    if g: return g
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("SELECT COUNT(*) as v FROM customers WHERE status='active'")
        active_customers = cur.fetchone()["v"]
        cur.execute("SELECT COUNT(*) as v FROM customers WHERE status='lead'")
        leads = cur.fetchone()["v"]
        cur.execute("SELECT COUNT(*) as v FROM quotations WHERE status='pending_approval'")
        pending_quotes = cur.fetchone()["v"]
        cur.execute("SELECT COUNT(*) as v FROM crm_work_orders WHERE status='approved'")
        approved_wo = cur.fetchone()["v"]
        # WO kinh doanh theo trang thai - Sale (khong phai Quan ly) chi xem WO cua
        # chinh minh (sales_user_id); Quan ly Kinh doanh/Truong nhom/Admin xem toan bo.
        crm_role = get_role()
        crm_wo_scope_mine = (crm_role == 'sales')
        crm_wo_mine_filter = " AND sales_user_id=%s" if crm_wo_scope_mine else ""
        crm_wo_mine_params = [session["user_id"]] if crm_wo_scope_mine else []
        crm_wo_counts = {}
        cur.execute(f"""SELECT COUNT(*) as v FROM crm_work_orders
            WHERE status IN ('draft','pending_approval','approved'){crm_wo_mine_filter}""", crm_wo_mine_params)
        crm_wo_counts['pending'] = cur.fetchone()["v"]
        for st in ['in_progress', 'completed', 'cancelled']:
            cur.execute(f"SELECT COUNT(*) as v FROM crm_work_orders WHERE status=%s{crm_wo_mine_filter}", [st] + crm_wo_mine_params)
            crm_wo_counts[st] = cur.fetchone()["v"]
        cur.execute("SELECT COUNT(*) as v FROM contracts WHERE status='active' AND end_date <= DATE_ADD(CURDATE(), INTERVAL 60 DAY)")
        expiring = cur.fetchone()["v"]
        cur.execute("""SELECT c.name, c.status, c.type, u.full_name as sales_name
            FROM customers c LEFT JOIN users u ON c.sales_user_id=u.id
            ORDER BY c.created_at DESC LIMIT 8""")
        recent_customers = cur.fetchall()
        cur.execute("""SELECT q.code, q.status, q.grand_total, c.name as customer_name
            FROM quotations q JOIN customers c ON q.customer_id=c.id
            ORDER BY q.created_at DESC LIMIT 8""")
        recent_quotes = cur.fetchall()
        cur.execute("""SELECT w.wo_code, w.status, w.priority, c.name as customer_name, w.created_at
            FROM crm_work_orders w JOIN customers c ON w.customer_id=c.id
            ORDER BY w.created_at DESC LIMIT 8""")
        recent_wo = cur.fetchall()
        cur.close(); c.close()
        return render("crm.html", page="crm_dashboard",
            active_customers=active_customers, leads=leads,
            pending_quotes=pending_quotes, approved_wo=approved_wo,
            expiring=expiring, recent_customers=recent_customers,
            recent_quotes=recent_quotes, recent_wo=recent_wo,
            crm_wo_counts=crm_wo_counts, crm_wo_scope_mine=crm_wo_scope_mine,
            **base_ctx(), error=None)
    except Exception as e:
        return render("crm.html", page="crm_dashboard",
            active_customers=0, leads=0, pending_quotes=0,
            approved_wo=0, expiring=0, recent_customers=[],
            recent_quotes=[], recent_wo=[],
            crm_wo_counts={'pending':0,'in_progress':0,'completed':0,'cancelled':0},
            crm_wo_scope_mine=False, **base_ctx(), error=str(e))

# ── DASHBOARD KINH DOANH: so lieu bieu do (doanh thu, SLA bao gia/ky HD) ──
import sys as _sys
if os.path.dirname(os.path.abspath(__file__)) not in _sys.path:
    _sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import analytics

@app.route("/crm/api/analytics")
def api_crm_analytics():
    if not logged_in(): return jsonify({"ok":False}), 401
    if not has_module('crm'): return jsonify({"ok":False,"error":"Không có quyền"}), 403
    try:
        year = int(request.args.get("year") or datetime.date.today().year)
    except ValueError:
        year = datetime.date.today().year
    role = get_role()
    # Sale chi xem so lieu cua minh; Quan ly/BGD/Admin loc duoc theo tung Sale.
    sales_id = session["user_id"] if role == 'sales' else (request.args.get("sales") or None)
    wo_f, wo_p, cu_f, cu_p = "", [], "", []
    if sales_id:
        wo_f = " AND w.sales_user_id=%s"; wo_p = [sales_id]
        cu_f = " AND (cu.sales_user_id=%s OR cu.backup_sales_user_id=%s)"; cu_p = [sales_id, sales_id]
    warnings = []
    c = get_db(); cur = c.cursor(dictionary=True)
    def q(name, sql, params):
        # Moi khoi so lieu chay doc lap: 1 cau loi (vd thieu cot tren DB that)
        # chi lam trong bieu do do, khong lam hong ca dashboard.
        try:
            cur.execute(sql, params)
            return cur.fetchall()
        except Exception as e:
            warnings.append(f"{name}: {e}")
            return []
    REV = """SELECT w.approved_at, w.created_at, w.service_type, q.grand_total, u.full_name as sales_name
        FROM crm_work_orders w LEFT JOIN quotations q ON w.quotation_id=q.id
        LEFT JOIN users u ON w.sales_user_id=u.id
        WHERE w.status IN ('approved','in_progress','completed')
        AND YEAR(COALESCE(w.approved_at,w.created_at))=%s""" + wo_f
    try:
        def _rev(name, y_):
            # Gia tri WO theo dong dich vu / bao gia / phan con lai cua hop dong (lwt/crm/sales_kpi.py)
            try:
                return crm_wo_revenue_rows(cur, " AND YEAR(COALESCE(w.approved_at,w.created_at))=%s" + wo_f, [y_] + wo_p)
            except Exception as e:
                warnings.append(f"{name}: {e}")
                return []
        revenue_rows = _rev("Doanh thu", year)
        prev_rows = _rev("Doanh thu năm trước", year - 1)
        pipeline_rows = q("Doanh thu dự tính", f"""SELECT q.grand_total FROM crm_work_orders w
            LEFT JOIN quotations q ON w.quotation_id=q.id
            WHERE w.status IN ('draft','pending_approval') AND YEAR(w.created_at)=%s{wo_f}""", [year] + wo_p)
        # Phu luc (PL01 kem, PL02...): gia tri da cong don vao HD goc -> khong cong 2 lan
        _nb = " AND ct.parent_contract_id IS NULL"
        contract_rows = q("Hợp đồng ký", f"""SELECT ct.signed_date, ct.total_value FROM contracts ct
            JOIN customers cu ON ct.customer_id=cu.id
            WHERE ct.signed_date IS NOT NULL AND YEAR(ct.signed_date)=%s
            AND ct.status NOT IN ('draft','cancelled'){_nb}{cu_f}""", [year] + cu_p)
        quote_rows = q("Báo giá", f"""SELECT q.id, q.code, q.status, q.created_at, q.approved_at, q.sent_at,
            q.accepted_at, q.grand_total,
            (SELECT MIN(ct.signed_date) FROM contracts ct WHERE ct.quotation_id=q.id
                AND ct.signed_date IS NOT NULL AND ct.status NOT IN ('draft','cancelled')) as signed_date
            FROM quotations q JOIN customers cu ON q.customer_id=cu.id
            WHERE YEAR(q.created_at)=%s{cu_f}""", [year] + cu_p)
        if not quote_rows and any("Báo giá" in w for w in warnings):
            # DB chua co cot sent_at/accepted_at -> lay toi thieu de van ve pheu/gia tri
            quote_rows = q("Báo giá (tối giản)", f"""SELECT q.id, q.code, q.status, q.created_at, q.grand_total
                FROM quotations q JOIN customers cu ON q.customer_id=cu.id WHERE YEAR(q.created_at)=%s{cu_f}""", [year] + cu_p)
        pending = q("BG chờ duyệt", f"""SELECT q.id, q.code, q.created_at, cu.name as customer_name
            FROM quotations q JOIN customers cu ON q.customer_id=cu.id
            WHERE q.status='pending_approval'{cu_f}""", cu_p)
        crm_wo_rows = q("SLA WO kinh doanh", f"""SELECT w.status, w.sla_deadline, w.completed_at FROM crm_work_orders w
            WHERE (w.status IN ('approved','in_progress') OR YEAR(w.completed_at)=%s){wo_f}""", [year] + wo_p)
        customer_rows = q("Khách hàng mới", f"""SELECT cu.created_at FROM customers cu
            WHERE YEAR(cu.created_at)=%s{cu_f}""", [year] + cu_p)
        expiring_rows = q("HĐ sắp hết hạn", f"""SELECT ct.end_date, ct.total_value FROM contracts ct
            JOIN customers cu ON ct.customer_id=cu.id
            WHERE ct.status='active'{_nb} AND ct.end_date >= DATE_FORMAT(CURDATE(),'%Y-%m-01')
            AND ct.end_date < DATE_ADD(DATE_FORMAT(CURDATE(),'%Y-%m-01'), INTERVAL 6 MONTH){cu_f}""", cu_p)
        sales_users = []
        if role != 'sales':
            sales_users = q("Danh sách Sales", """SELECT id, full_name FROM users WHERE active=1
                AND role IN ('sales','sales_manager','director','team_leader','admin') ORDER BY full_name""", [])
    finally:
        cur.close(); c.close()
    data = analytics.crm_summary(year, revenue_rows, pipeline_rows, contract_rows, quote_rows, pending,
        prev_revenue_rows=prev_rows, crm_wo_rows=crm_wo_rows, customer_rows=customer_rows,
        expiring_rows=expiring_rows)
    data["sales_users"] = sales_users
    data["scope_mine"] = (role == 'sales')
    data["warnings"] = warnings
    if warnings:
        app.logger.warning("crm analytics: %s", warnings)
    return jsonify({"ok":True, "data":data})


# ── DASHBOARD KY THUAT: SLA thuc hien WO ──
@app.route("/tech/api/analytics")
@app.route("/wms/api/tech-analytics")
def api_tech_analytics():
    if not logged_in(): return jsonify({"ok":False}), 401
    role = get_role()
    if role in ['sales','sales_manager']: return jsonify({"ok":False,"error":"Không có quyền"}), 403
    try:
        months = max(1, min(24, int(request.args.get("months") or 6)))
    except ValueError:
        months = 6
    start = analytics.last_month_keys(months)[0] + "-01"
    c = get_db(); cur = c.cursor(dictionary=True)
    try:
        scope, params = "", []
        if role == 'technician':
            scope = " AND wo.technician_user_id=%s"; params = [session["user_id"]]
        elif role == 'team_leader':
            # KTV cua doi = user co kho thuoc kho doi (kho chung + kho con)
            wh_ids = get_team_leader_warehouse_ids()
            if wh_ids:
                ph = ",".join(["%s"]*len(wh_ids))
                scope = f""" AND (wo.technician_user_id=%s OR wo.technician_user_id IN
                    (SELECT id FROM users WHERE warehouse_id IN ({ph}))
                    OR wo.technician_user_id IN (SELECT owner_user_id FROM warehouses WHERE id IN ({ph})))"""
                params = [session["user_id"]] + wh_ids + wh_ids
            else:
                scope = " AND wo.technician_user_id=%s"; params = [session["user_id"]]
        tech = request.args.get("tech")
        if tech and role != 'technician':
            scope += " AND wo.technician_user_id=%s"; params.append(tech)
        cur.execute(f"""SELECT wo.id, wo.wo_code, wo.status, wo.created_at, wo.completed_at,
            wo.nghiem_thu_at, wo.sla_deadline, cw.sla_deadline as crm_sla_deadline,
            wo.customer_name, u.full_name as tech_name, st.name as service_name
            FROM work_orders wo
            LEFT JOIN service_types st ON wo.service_type_id=st.id
            LEFT JOIN users u ON wo.technician_user_id=u.id
            LEFT JOIN crm_work_orders cw ON wo.crm_wo_id=cw.id
            WHERE (wo.status IN ('pending','in_progress')
                OR COALESCE(wo.nghiem_thu_at, wo.completed_at) >= %s){scope}""", [start] + params)
        wo_rows = cur.fetchall()
        cur.execute(f"""SELECT r.rescheduled_at FROM wo_reschedules r
            JOIN work_orders wo ON r.wo_id=wo.id
            WHERE r.rescheduled_at >= %s{scope}""", [start] + params)
        resch = cur.fetchall()
        technicians = []
        if role != 'technician':
            cur.execute("SELECT id, full_name FROM users WHERE role IN ('technician','team_leader','noc') AND active=1 ORDER BY full_name")
            technicians = cur.fetchall()
    finally:
        cur.close(); c.close()
    data = analytics.tech_summary(wo_rows, resch, months)
    data["technicians"] = technicians
    data["scope_mine"] = (role == 'technician')
    return jsonify({"ok":True, "data":data})

# ── XEM NHANH CHUNG TU (drawer dung chung WMS/CRM/Ticket) ──────────────
# Moi loai phieu/van ban tra ve cung 1 cau truc de giao dien hien thi giong
# nhau: {title, subtitle, status, status_label, fields:[[nhan, gia_tri]],
# lines:{headers, rows}, links:[{label, href}]}. Quyen xem giong trang chi
# tiet tuong ung (module, Sale chi xem KH minh phu trach, KTV chi xem phieu
# lien quan kho minh).
def _qv_fmt(v):
    import decimal as _d
    if v is None or v == "": return "—"
    if isinstance(v, datetime.datetime): return v.strftime("%d/%m/%Y %H:%M")
    if isinstance(v, datetime.date): return v.strftime("%d/%m/%Y")
    if isinstance(v, (_d.Decimal, float)):
        f = float(v)
        return f"{f:,.0f}".replace(",", ".") if abs(f - round(f)) < 1e-9 else f"{f:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return str(v)

def _qv_money(v):
    return _qv_fmt(float(v or 0)) + " đ"

def _qv_sales_ok(cur, customer_id):
    if get_role() != 'sales': return True
    cur.execute("SELECT 1 FROM customers WHERE id=%s AND (sales_user_id=%s OR backup_sales_user_id=%s)",
        (customer_id, session["user_id"], session["user_id"]))
    return cur.fetchone() is not None

QV_TYPES = {
    "movement": "Phiếu nhập/xuất", "pr": "Yêu cầu mua hàng", "po": "Đơn đặt hàng", "grn": "Phiếu nhận hàng",
    "invoice": "Hóa đơn NCC", "return": "Phiếu trả hàng NCC",
    "quotation": "Báo giá", "contract": "Hợp đồng", "crm_wo": "WO kinh doanh",
    "wo": "WO kỹ thuật", "ticket": "Ticket",
}

def _quick_view(cur, typ, rid):
    role = get_role()
    D = None
    if typ == "movement":
        if role in ['sales','sales_manager']: return None, "Không có quyền"
        mov, lines = _get_movement_detail(rid)
        if not mov: return None, None
        user_wh = session.get('warehouse_id')
        if role in ['technician','noc','rma'] and user_wh and mov.get("from_warehouse_id") != user_wh and mov.get("to_warehouse_id") != user_wh:
            return None, "Không có quyền xem phiếu này"
        type_vn = {"inbound":"Nhập kho","outbound":"Xuất kho","recovery":"Thu hồi","transfer":"Điều chuyển"}.get(mov.get("type"), mov.get("type"))
        D = {"title": mov["doc_no"], "subtitle": type_vn, "status": mov.get("status"),
             "fields": [["Từ kho", mov.get("from_wh")], ["Đến kho", mov.get("to_wh")], ["NCC", mov.get("supplier_name")],
                        ["Tham chiếu", mov.get("ref_doc")], ["Người tạo", mov.get("creator")], ["Thời gian", mov.get("created_at")],
                        ["Người xác nhận", mov.get("confirmer")], ["Ghi chú", mov.get("notes")]],
             "lines": {"headers": ["Sản phẩm", "Chi tiết", "SL"], "rows": [[
                 f"{l.get('product_code')} — {l.get('product_name')}",
                 ("Serial: " + l["serial"]) if l.get("serial") else ("Cuộn: " + l["roll_code"]) if l.get("roll_code") else ("Lô: " + l["lot_no"]) if l.get("lot_no") else "—",
                 "1" if l.get("serial") else (_qv_fmt(l.get("length_used")) + "m") if l.get("length_used") else _qv_fmt(l.get("quantity"))] for l in lines]},
             "links": [{"label": "🖨 In / PDF", "href": f"/wms/movements/{rid}/print"}, {"label": "⬇ Excel", "href": f"/wms/movements/{rid}/export.xlsx"}, {"label": "Danh sách phiếu", "href": "/wms/movements"}]}
    elif typ in ("pr", "po", "invoice", "return"):
        if not procurement_role_ok(): return None, "Không có quyền"
        if typ == "pr":
            cur.execute("""SELECT pr.*, s.name as supplier_name, w.name as warehouse_name, u.full_name as creator, a.full_name as approver
                FROM purchase_requests pr LEFT JOIN suppliers s ON pr.supplier_id=s.id LEFT JOIN warehouses w ON pr.warehouse_id=w.id
                LEFT JOIN users u ON pr.requested_by=u.id LEFT JOIN users a ON pr.approved_by=a.id WHERE pr.id=%s""", (rid,))
            h = cur.fetchone()
            if not h: return None, None
            cur.execute("""SELECT pl.*, p.code, p.name, p.uom FROM pr_lines pl JOIN products p ON pl.product_id=p.id WHERE pl.pr_id=%s""", (rid,))
            ls = cur.fetchall()
            D = {"title": h["pr_no"], "subtitle": QV_TYPES[typ], "status": h.get("status"),
                 "fields": [["NCC", h.get("supplier_name")], ["Kho nhận", h.get("warehouse_name")], ["Tổng tiền (chưa VAT)", _qv_money(h.get("total_amount"))],
                            ["Người tạo", h.get("creator")], ["Ngày tạo", h.get("created_at")], ["Người duyệt", h.get("approver")], ["Ghi chú", h.get("notes")]],
                 "lines": {"headers": ["Sản phẩm", "SL", "Đơn giá", "Thành tiền"], "rows": [[f"{l['code']} — {l['name']}", _qv_fmt(l["quantity"]) + " " + (l.get("uom") or ""), _qv_fmt(l["unit_price"]), _qv_fmt(float(l["quantity"]) * float(l["unit_price"]))] for l in ls]},
                 "links": [{"label": "🖨 In / PDF", "href": f"/wms/procurement/pr/{rid}/print"}, {"label": "Mở trang Mua hàng", "href": "/wms/procurement?tab=pr"}]}
        elif typ == "po":
            cur.execute("""SELECT po.*, s.name as supplier_name, w.name as warehouse_name, u.full_name as creator, a.full_name as approver
                FROM purchase_orders po LEFT JOIN suppliers s ON po.supplier_id=s.id LEFT JOIN warehouses w ON po.warehouse_id=w.id
                LEFT JOIN users u ON po.created_by=u.id LEFT JOIN users a ON po.confirmed_by=a.id WHERE po.id=%s""", (rid,))
            h = cur.fetchone()
            if not h: return None, None
            cur.execute("""SELECT pl.*, p.code, p.name, p.uom FROM po_lines pl JOIN products p ON pl.product_id=p.id WHERE pl.po_id=%s ORDER BY pl.id""", (rid,))
            ls = cur.fetchall()
            D = {"title": h["po_no"], "subtitle": QV_TYPES[typ], "status": h.get("status"),
                 "fields": [["NCC", h.get("supplier_name")], ["Kho nhận", h.get("warehouse_name")], ["Tổng thanh toán", _qv_money(h.get("total_amount"))],
                            ["Ngày dự kiến nhận", h.get("expected_date")], ["Người tạo", h.get("creator")], ["Ngày tạo", h.get("created_at")],
                            ["Người xác nhận", h.get("approver")], ["Ghi chú", h.get("notes")]],
                 "lines": {"headers": ["Sản phẩm", "SL đặt", "Đã nhận", "Đơn giá", "VAT"], "rows": [[f"{l['code']} — {l['name']}", _qv_fmt(l["quantity"]) + " " + (l.get("uom") or ""), _qv_fmt(l["qty_received"]), _qv_fmt(l["unit_price"]), _qv_fmt(l.get("vat_rate")) + "%"] for l in ls]},
                 "links": [{"label": "🖨 In / PDF", "href": f"/wms/procurement/po/{rid}/print"}, {"label": "Mở trang Mua hàng", "href": "/wms/procurement?tab=po"}]}
        elif typ == "invoice":
            cur.execute("""SELECT si.*, s.name as supplier_name, po.po_no FROM supplier_invoices si LEFT JOIN suppliers s ON si.supplier_id=s.id
                LEFT JOIN purchase_orders po ON si.po_id=po.id WHERE si.id=%s""", (rid,))
            h = cur.fetchone()
            if not h: return None, None
            cur.execute("""SELECT il.*, p.code, p.name FROM invoice_lines il JOIN products p ON il.product_id=p.id WHERE il.invoice_id=%s""", (rid,))
            ls = cur.fetchall()
            D = {"title": h["invoice_no"], "subtitle": QV_TYPES[typ], "status": h.get("status"),
                 "fields": [["NCC", h.get("supplier_name")], ["PO", h.get("po_no")], ["Ngày HĐ", h.get("invoice_date")], ["Hạn TT", h.get("due_date")],
                            ["Tạm tính", _qv_money(h.get("subtotal"))], ["VAT", _qv_money(h.get("vat_amount"))], ["Tổng", _qv_money(h.get("total_amount"))],
                            ["Đã trả", _qv_money(h.get("paid_amount"))], ["Còn nợ", _qv_money(float(h.get("total_amount") or 0) - float(h.get("paid_amount") or 0))]],
                 "lines": {"headers": ["Sản phẩm", "SL", "Đơn giá", "VAT", "Thành tiền"], "rows": [[f"{l['code']} — {l['name']}", _qv_fmt(l["quantity"]), _qv_fmt(l["unit_price"]), _qv_fmt(l.get("vat_rate")) + "%", _qv_fmt(l.get("amount"))] for l in ls]},
                 "links": [{"label": "Mở trang Hóa đơn", "href": "/wms/procurement?tab=invoice"}]}
        else:
            cur.execute("""SELECT sr.*, s.name as supplier_name, w.name as warehouse_name, po.po_no FROM supplier_returns sr
                LEFT JOIN suppliers s ON sr.supplier_id=s.id LEFT JOIN warehouses w ON sr.warehouse_id=w.id
                LEFT JOIN purchase_orders po ON sr.po_id=po.id WHERE sr.id=%s""", (rid,))
            h = cur.fetchone()
            if not h: return None, None
            cur.execute("""SELECT rl.*, p.code, p.name FROM return_lines rl JOIN products p ON rl.product_id=p.id WHERE rl.return_id=%s""", (rid,))
            ls = cur.fetchall()
            D = {"title": h["return_no"], "subtitle": QV_TYPES[typ], "status": h.get("status"),
                 "fields": [["NCC", h.get("supplier_name")], ["Kho xuất", h.get("warehouse_name")], ["PO", h.get("po_no")], ["Lý do", h.get("reason")], ["Tổng tiền", _qv_money(h.get("total_amount"))]],
                 "lines": {"headers": ["Sản phẩm", "SL", "Lý do / Serial"], "rows": [[f"{l['code']} — {l['name']}", _qv_fmt(l["quantity"]), " ".join(x for x in [split_return_reason(l.get("reason"))[0], ("SN: " + ", ".join(split_return_reason(l.get("reason"))[1])) if split_return_reason(l.get("reason"))[1] else ""] if x) or "—"] for l in ls]},
                 "links": [{"label": "Mở trang Trả hàng", "href": "/wms/procurement?tab=return"}]}
    elif typ == "grn":
        if not (procurement_role_ok() or can_receive_po()): return None, "Không có quyền"
        cur.execute("""SELECT gr.*, s.name as supplier_name, w.name as warehouse_name, u.full_name as receiver, po.po_no, sm.doc_no
            FROM goods_receipts gr LEFT JOIN suppliers s ON gr.supplier_id=s.id LEFT JOIN warehouses w ON gr.warehouse_id=w.id
            LEFT JOIN users u ON gr.received_by=u.id LEFT JOIN purchase_orders po ON gr.po_id=po.id
            LEFT JOIN stock_movements sm ON gr.movement_id=sm.id WHERE gr.id=%s""", (rid,))
        h = cur.fetchone()
        if not h: return None, None
        rows = []
        if h.get("movement_id"):
            _m, mlines = _get_movement_detail(h["movement_id"])
            for l in mlines or []:
                rows.append([f"{l.get('product_code')} — {l.get('product_name')}",
                             ("SN: " + l["serial"]) if l.get("serial") else ("Cuộn: " + l["roll_code"]) if l.get("roll_code") else ("Lô: " + l["lot_no"]) if l.get("lot_no") else "—",
                             "1" if l.get("serial") else (_qv_fmt(l.get("length_used")) + " m") if l.get("length_used") else _qv_fmt(l.get("quantity")) + " " + (l.get("uom") or "")])
        else:
            cur.execute("""SELECT gl.*, p.code, p.name, p.uom FROM grn_lines gl JOIN products p ON gl.product_id=p.id WHERE gl.grn_id=%s""", (rid,))
            rows = [[f"{l['code']} — {l['name']}", "—", _qv_fmt(l.get("qty_accepted") or l.get("qty_delivered")) + " " + (l.get("uom") or "")] for l in cur.fetchall()]
        links = []
        if h.get("movement_id"): links.append({"label": "🖨 In phiếu nhập kho", "href": f"/wms/movements/{h['movement_id']}/print"})
        if h.get("po_id"): links.append({"label": "🖨 In PO", "href": f"/wms/procurement/po/{h['po_id']}/print"})
        D = {"title": h["grn_no"], "subtitle": "Phiếu nhận hàng (GRN)", "status": None,
             "fields": [["Số PO", h.get("po_no")], ["NCC", h.get("supplier_name")], ["Kho nhận", h.get("warehouse_name")],
                        ["Phiếu giao NCC", h.get("delivery_note_no")], ["Ngày giao", h.get("delivery_date")],
                        ["Phiếu nhập kho", h.get("doc_no") or "Chờ thủ kho lập phiếu nhập kho"], ["Người nhận", h.get("receiver")], ["Ngày nhận", h.get("created_at")], ["Ghi chú", h.get("notes")]],
             "lines": {"headers": ["Sản phẩm", "Serial / Lô / Cuộn", "Số lượng"], "rows": rows},
             "links": links}
    elif typ in ("quotation", "contract", "crm_wo"):
        if not has_module('crm'): return None, "Không có quyền"
        if typ == "quotation":
            cur.execute("""SELECT q.*, c.name as customer_name, u.full_name as creator, a.full_name as approver FROM quotations q
                JOIN customers c ON q.customer_id=c.id LEFT JOIN users u ON q.created_by=u.id LEFT JOIN users a ON q.approved_by=a.id WHERE q.id=%s""", (rid,))
            h = cur.fetchone()
            if not h: return None, None
            if not _qv_sales_ok(cur, h["customer_id"]): return None, "Không có quyền"
            cur.execute("SELECT * FROM quotation_items WHERE quotation_id=%s ORDER BY sort_order", (rid,))
            ls = cur.fetchall()
            D = {"title": h["code"], "subtitle": QV_TYPES[typ], "status": h.get("status"),
                 "fields": [["Khách hàng", h.get("customer_name")], ["Tổng cộng", _qv_money(h.get("grand_total"))], ["Hiệu lực", (str(h.get("valid_days")) + " ngày") if h.get("valid_days") else None],
                            ["Người tạo", h.get("creator")], ["Ngày tạo", h.get("created_at")], ["Người duyệt", h.get("approver")], ["Duyệt lúc", h.get("approved_at")],
                            ["Gửi KH lúc", h.get("sent_at")], ["KH chấp nhận lúc", h.get("accepted_at")], ["Điều khoản TT", h.get("payment_terms")]],
                 "lines": {"headers": ["Dịch vụ", "SL", "Đơn giá", "Thành tiền"], "rows": [[(l.get("service_name") or "") + (f" ({l['spec']})" if l.get("spec") else "") + ((f" — A: {l['point_a']} ⇄ B: {l['point_b']}" if l.get("point_b") else f" — 📍 {l['point_a']}") if l.get("point_a") else "") + ((" — 📦 " + "; ".join(f"{x['name']}" + (f" ({x['isp']})" if x.get('isp') else '') for x in (combo_components_of(cur, [l['id']]).get(l['id'], []) if 'combo_components_of' in globals() else []))) if l.get("is_combo") else ""), _qv_fmt(l.get("quantity")) + " " + (l.get("unit") or ""), _qv_fmt(l.get("unit_price")), _qv_fmt(l.get("line_total"))] for l in ls]},
                 "links": [{"label": "Mở chi tiết báo giá", "href": f"/crm/quotations/{rid}"}, {"label": "Khách hàng", "href": f"/crm/customers/{h['customer_id']}"}]}
        elif typ == "contract":
            cur.execute("""SELECT ct.*, cu.name as customer_name, u.full_name as creator, q.code as quote_code FROM contracts ct
                JOIN customers cu ON ct.customer_id=cu.id LEFT JOIN users u ON ct.created_by=u.id LEFT JOIN quotations q ON ct.quotation_id=q.id WHERE ct.id=%s""", (rid,))
            h = cur.fetchone()
            if not h: return None, None
            if not _qv_sales_ok(cur, h["customer_id"]): return None, "Không có quyền"
            cur.execute("SELECT * FROM contract_pricing_items WHERE contract_id=%s ORDER BY section, sort_order, id", (rid,))
            ls = cur.fetchall()
            D = {"title": h["contract_no"], "subtitle": QV_TYPES[typ], "status": h.get("status"),
                 "fields": [["Khách hàng", h.get("customer_name")], ["Dịch vụ", h.get("service_summary")], ["Giá trị", _qv_money(h.get("total_value"))],
                            ["Ngày ký", h.get("signed_date")], ["Hiệu lực", f"{_qv_fmt(h.get('start_date'))} → {_qv_fmt(h.get('end_date'))}"],
                            ["Chu kỳ TT", h.get("payment_cycle")], ["Báo giá gốc", h.get("quote_code")], ["Người tạo", h.get("creator")]],
                 "lines": {"headers": ["Hạng mục", "Địa chỉ", "SL", "Đơn giá", "Thành tiền"], "rows": [[l.get("item_name") or "—", l.get("site_address") or "—", _qv_fmt(l.get("qty_channel")), _qv_fmt(l.get("unit_price")), _qv_fmt(l.get("amount"))] for l in ls]},
                 "links": [{"label": "Mở chi tiết hợp đồng", "href": f"/crm/contracts/{rid}"}, {"label": "⬇ Xuất Word", "href": f"/crm/contracts/{rid}/export.docx"}]}
        else:
            cur.execute("""SELECT w.*, cu.name as customer_name, u.full_name as sales_name, ct.contract_no FROM crm_work_orders w
                JOIN customers cu ON w.customer_id=cu.id LEFT JOIN users u ON w.sales_user_id=u.id LEFT JOIN contracts ct ON w.contract_id=ct.id WHERE w.id=%s""", (rid,))
            h = cur.fetchone()
            if not h: return None, None
            if not _qv_sales_ok(cur, h["customer_id"]): return None, "Không có quyền"
            cur.execute("SELECT id, wo_code, status, survey_result, survey_note FROM work_orders WHERE crm_wo_id=%s", (rid,))
            tw = cur.fetchall()
            sv = next((t for t in tw if t.get("survey_result")), None)
            D = {"title": h["wo_code"], "subtitle": QV_TYPES[typ], "status": h.get("status"),
                 "fields": [["Khách hàng", h.get("customer_name")], ["Loại dịch vụ", h.get("service_type")], ["Chi tiết", h.get("service_detail")]]
                           + ([["Kết quả khảo sát", ("✔ Đạt" if sv["survey_result"] == "pass" else "✖ Không đạt") + (" — " + sv["survey_note"] if sv.get("survey_note") else "")]] if sv else []) + [
                            ["Địa chỉ lắp đặt", h.get("install_address")], ["Hợp đồng", h.get("contract_no")], ["Hạn hoàn thành", h.get("sla_deadline")],
                            ["Sales", h.get("sales_name")], ["Ưu tiên", h.get("priority")], ["Ngày tạo", h.get("created_at")]],
                 "lines": {"headers": ["WO kỹ thuật", "Trạng thái"], "rows": [[t["wo_code"], VN_STATUS.get(t["status"], t["status"])] for t in tw]},
                 "links": [{"label": "Mở chi tiết WO", "href": f"/crm/work-orders/{rid}"}]}
    elif typ == "wo":
        if role in ['sales','sales_manager']: return None, "Không có quyền"
        cur.execute("""SELECT wo.*, st.name as service_name, u.full_name as technician_name, cw.sla_deadline as crm_sla_deadline, cw.wo_code as crm_wo_code
            FROM work_orders wo LEFT JOIN service_types st ON wo.service_type_id=st.id LEFT JOIN users u ON wo.technician_user_id=u.id
            LEFT JOIN crm_work_orders cw ON wo.crm_wo_id=cw.id WHERE wo.id=%s""", (rid,))
        h = cur.fetchone()
        if not h: return None, None
        if role == 'technician' and h.get("technician_user_id") not in (None, session["user_id"]):
            return None, "Không có quyền"
        dl = _wo_effective_deadline(h)
        overdue = bool(dl and h.get("status") in ("pending", "in_progress") and _qv_dt(dl) < datetime.datetime.now())
        cur.execute("SELECT r.*, u.full_name as by_name FROM wo_reschedules r LEFT JOIN users u ON r.rescheduled_by=u.id WHERE r.wo_id=%s ORDER BY r.rescheduled_at DESC", (rid,))
        rs = cur.fetchall()
        D = {"title": h["wo_code"], "subtitle": QV_TYPES[typ] + (" · " + h["service_name"] if h.get("service_name") else ""), "status": h.get("status"),
             "fields": [["Khách hàng", h.get("customer_name")], ["Điện thoại", h.get("customer_phone")], ["Địa chỉ", h.get("address")],
                        ["Kỹ thuật viên", h.get("technician_name")], ["Hạn hoàn thành", (_qv_fmt(dl) + ("  ⚠ Quá hạn" if overdue else "")) if dl else None],
                        ["WO kinh doanh", h.get("crm_wo_code")], ["Ngày tạo", h.get("created_at")], ["Nghiệm thu", h.get("nghiem_thu_at")]]
                        + ([["Kết quả khảo sát", ("✔ Đạt" if h["survey_result"] == "pass" else "✖ Không đạt") + (" — " + h["survey_note"] if h.get("survey_note") else "")]] if h.get("survey_result") else []) + [
                        ["Hoàn tất", h.get("completed_at")], ["Ghi chú", h.get("notes")]],
             "lines": {"headers": ["Dời hẹn lúc", "Người dời", "Lý do"], "rows": [[_qv_fmt(r.get("rescheduled_at")), r.get("by_name") or "—", r.get("reason") or r.get("note") or "—"] for r in rs]},
             "links": [{"label": "Mở chi tiết WO", "href": f"/wms/workorders/{rid}"}]}
    elif typ == "ticket":
        if not has_module('ticket'): return None, "Không có quyền"
        cur.execute("""SELECT t.*, c.name as customer_name, u2.full_name as assigned_name FROM tickets t JOIN customers c ON t.customer_id=c.id
            LEFT JOIN users u2 ON t.assigned_to=u2.id WHERE t.id=%s""", (rid,))
        h = cur.fetchone()
        if not h: return None, None
        cur.execute("""SELECT l.*, u.full_name as by_name FROM ticket_logs l LEFT JOIN users u ON l.created_by=u.id WHERE l.ticket_id=%s ORDER BY l.created_at DESC LIMIT 8""", (rid,))
        ls = cur.fetchall()
        appt, twos = None, []
        if "ticket_ext_ensure" in globals() and ticket_ext_ensure():
            cur.execute("""SELECT a.starts_at, a.mode, u.full_name AS tn FROM ticket_appointments a LEFT JOIN users u ON a.technician_user_id=u.id
                WHERE a.ticket_id=%s AND a.status='scheduled' ORDER BY a.id DESC LIMIT 1""", (rid,))
            appt = cur.fetchone()
            cur.execute("SELECT wo_code, status FROM work_orders WHERE ticket_id=%s ORDER BY id", (rid,))
            twos = cur.fetchall()
        D = {"title": h["ticket_no"], "subtitle": h.get("title"), "status": h.get("status"),
             "fields": [["Khách hàng", h.get("customer_name")], ["Ưu tiên", h.get("priority")], ["Người xử lý", h.get("assigned_name")],
                        ["Lịch hẹn", (f"{_qv_fmt(appt['starts_at'])} · {'tại chỗ' if appt['mode'] == 'onsite' else 'từ xa'}" + (f" · {appt['tn']}" if appt.get('tn') else "")) if appt else None],
                        ["WO sự cố", ", ".join(f"{w['wo_code']} ({VN_STATUS.get(w['status'], w['status'])})" for w in twos) or None],
                        ["SLA tạm dừng", f"{(h.get('sla_paused_minutes') or 0) // 60} giờ {(h.get('sla_paused_minutes') or 0) % 60} phút" if h.get("sla_paused_minutes") else None],
                        ["Hạn phản hồi", h.get("sla_response_due")], ["Hạn khắc phục", h.get("sla_resolve_due")],
                        ["Phản hồi đầu", h.get("first_response_at")], ["Khắc phục lúc", h.get("resolved_at")], ["Mô tả", h.get("description")]],
             "lines": {"headers": ["Thời gian", "Người", "Nội dung"], "rows": [[_qv_fmt(l.get("created_at")), l.get("by_name") or "—", (l.get("content") or "")[:160]] for l in ls]},
             "links": [{"label": "Mở ticket", "href": f"/ticket/{rid}"}]}
    else:
        return None, "Loại chứng từ không hợp lệ"
    D["type"] = typ
    D["type_label"] = QV_TYPES.get(typ, typ)
    D["status_label"] = VN_STATUS.get(D.get("status"), D.get("status") or "")
    D["fields"] = [[k, _qv_fmt(v)] for k, v in D["fields"] if v not in (None, "", "—")]
    D["lines"]["rows"] = [[_qv_fmt(x) if not isinstance(x, str) else x for x in r] for r in D["lines"]["rows"]]
    return D, None

def _qv_dt(v):
    if isinstance(v, datetime.datetime): return v
    if isinstance(v, datetime.date): return datetime.datetime(v.year, v.month, v.day, 23, 59)
    try: return datetime.datetime.fromisoformat(str(v))
    except Exception: return datetime.datetime.max

@app.route("/wms/api/quick-view/<typ>/<int:rid>")
def api_quick_view(typ, rid):
    if not logged_in(): return jsonify({"ok":False}), 401
    c = get_db(); cur = c.cursor(dictionary=True)
    try:
        data, err = _quick_view(cur, typ, rid)
    except Exception as e:
        data, err = None, str(e)
    finally:
        cur.close(); c.close()
    if err: return jsonify({"ok":False,"error":err})
    if not data: return jsonify({"ok":False,"error":"Không tìm thấy"})
    return jsonify({"ok":True,"data":data})

# ── GOI Y KHI GO cho o nhap tu do co du lieu san (input[data-suggest]) ──
# Moi "kind" la 1 nguon du lieu; tra ve [{value, label, extra:{...}}]. extra
# dung de tu dien cac o lien quan (vd chon khach hang -> dien SDT, dia chi).
SUGGEST_SOURCES = {
    "po": ("procurement", """SELECT po.po_no as value, CONCAT(po.po_no,' — ',COALESCE(s.name,'')) as label
        FROM purchase_orders po LEFT JOIN suppliers s ON po.supplier_id=s.id
        WHERE po.po_no LIKE %s OR s.name LIKE %s ORDER BY po.id DESC LIMIT 12""", 2),
    "wo": ("wms", """SELECT wo_code as value, CONCAT(wo_code,' — ',COALESCE(customer_name,'')) as label
        FROM work_orders WHERE wo_code LIKE %s OR customer_name LIKE %s ORDER BY id DESC LIMIT 12""", 2),
    "customer": ("any", """SELECT c.name as value, CONCAT(c.name, IF(c.code IS NULL,'',CONCAT(' (',c.code,')'))) as label,
        c.address as address,
        (SELECT ct.phone FROM contacts ct WHERE ct.customer_id=c.id ORDER BY ct.is_primary DESC, ct.id LIMIT 1) as phone
        FROM customers c WHERE c.name LIKE %s OR c.short_name LIKE %s OR c.code LIKE %s ORDER BY c.name LIMIT 12""", 3),
    "customer_simple": ("any", """SELECT c.name as value, c.name as label, c.address as address
        FROM customers c WHERE c.name LIKE %s OR c.short_name LIKE %s ORDER BY c.name LIMIT 12""", 2),
    "address": ("any", """SELECT DISTINCT address as value, address as label FROM customer_sites
        WHERE address LIKE %s AND address<>'' ORDER BY address LIMIT 12""", 1),
    "district": ("any", """SELECT DISTINCT district as value, district as label FROM customer_sites
        WHERE district LIKE %s AND district<>'' ORDER BY district LIMIT 12""", 1),
    "subscriber": ("wms", """SELECT DISTINCT subscriber_id as value, subscriber_id as label FROM serial_items
        WHERE subscriber_id LIKE %s AND subscriber_id<>'' ORDER BY subscriber_id LIMIT 12""", 1),
    "sub_contract": ("wms", """SELECT DISTINCT contract_no as value, contract_no as label FROM input_subscriptions
        WHERE contract_no LIKE %s AND contract_no<>'' ORDER BY contract_no LIMIT 12""", 1),
    "ticket_cat": ("ticket", """SELECT DISTINCT category as value, category as label FROM tickets
        WHERE category LIKE %s AND category<>'' ORDER BY category LIMIT 12""", 1),
    "contact_name": ("any", """SELECT DISTINCT contact_name as value, contact_name as label FROM customer_sites
        WHERE contact_name LIKE %s AND contact_name<>'' ORDER BY contact_name LIMIT 12""", 1),
}

@app.route("/wms/api/suggest")
def api_suggest():
    if not logged_in(): return jsonify({"ok":False}), 401
    kind = request.args.get("kind", "")
    q = (request.args.get("q") or "").strip()
    src = SUGGEST_SOURCES.get(kind)
    if not src: return jsonify({"ok":False,"error":"kind không hợp lệ"})
    module, sql, n = src
    if module == "procurement" and not (procurement_role_ok() or can_receive_po()): return jsonify({"ok":True,"data":[]})
    if module in ("wms", "ticket") and not has_module(module): return jsonify({"ok":True,"data":[]})
    c = get_db(); cur = c.cursor(dictionary=True)
    try:
        cur.execute(sql, [f"%{q}%"] * n)
        rows = cur.fetchall()
    except Exception as e:
        app.logger.warning("suggest %s: %s", kind, e)
        rows = []
    finally:
        cur.close(); c.close()
    out = []
    for r in rows:
        extra = {k: v for k, v in r.items() if k not in ("value", "label") and v not in (None, "")}
        out.append({"value": r["value"], "label": r.get("label") or r["value"], "extra": extra})
    return jsonify({"ok":True,"data":out})

@app.route("/wms/api/resolve-codes", methods=["POST"])
def api_resolve_codes():
    """Doi ma chung tu hien tren bang (BG-..., WO-..., REC-..., so HD, ma KH...) -> loai + id + link,
    de giao dien cho bam thang vao ma / dong (12/2026). Chi khop CHINH XAC; trang dich tu kiem quyen."""
    if not logged_in(): return jsonify({"ok":False}), 401
    codes = [str(x).strip() for x in ((request.json or {}).get("codes") or []) if str(x).strip()]
    codes = list(dict.fromkeys(c for c in codes if 3 <= len(c) <= 60))[:300]
    if not codes: return jsonify({"ok":True,"data":{}})
    sources = [  # (loai, bang, cot ma, link | None = mo Xem nhanh)
        ("quotation", "quotations", "code", "/crm/quotations/{id}"),
        ("contract", "contracts", "contract_no", "/crm/contracts/{id}"),
        ("crm_wo", "crm_work_orders", "wo_code", "/crm/work-orders/{id}"),
        ("wo", "work_orders", "wo_code", "/wms/workorders/{id}"),
        ("ticket", "tickets", "ticket_no", "/ticket/{id}"),
        ("customer", "customers", "code", "/crm/customers/{id}"),
        ("stocktake", "stocktakes", "st_no", "/wms/stocktakes/{id}"),
        ("movement", "stock_movements", "doc_no", None),
        ("pr", "purchase_requests", "pr_no", None),
        ("po", "purchase_orders", "po_no", None),
        ("invoice", "supplier_invoices", "invoice_no", None),
        ("return", "supplier_returns", "return_no", None),
    ]
    out = {}
    ph = ",".join(["%s"] * len(codes))
    c = get_db(); cur = c.cursor(dictionary=True)
    try:
        for typ, tbl, col, url in sources:
            try:
                cur.execute(f"SELECT id, `{col}` AS code FROM `{tbl}` WHERE `{col}` IN ({ph})", codes)
            except Exception:
                continue
            for r in cur.fetchall():
                k = (r["code"] or "").strip()
                if k and k not in out:
                    out[k] = {"type": typ, "id": r["id"], "url": url.format(id=r["id"]) if url else None}
        # Ten khach hang (vd bang "Khach hang moi" tren dashboard) - chi khi ten la duy nhat
        try:
            cur.execute(f"SELECT MIN(id) AS id, name FROM customers WHERE name IN ({ph}) GROUP BY name HAVING COUNT(*)=1", codes)
            for r in cur.fetchall():
                k = (r["name"] or "").strip()
                if k and k not in out:
                    out[k] = {"type": "customer", "id": r["id"], "url": f"/crm/customers/{r['id']}"}
        except Exception:
            pass
    finally:
        cur.close(); c.close()
    return jsonify({"ok":True,"data":out})

@app.route("/wms/api/quick-find")
def api_quick_find():
    """Tim nhanh chung tu theo ma (go tu o tim kiem tren menu trai)."""
    if not logged_in(): return jsonify({"ok":False}), 401
    q = (request.args.get("q") or "").strip()
    if len(q) < 2: return jsonify({"ok":True,"data":[]})
    like = f"%{q}%"
    role = get_role()
    out = []
    sources = []
    if role not in ['sales','sales_manager']:
        sources += [("movement", "SELECT id, doc_no as code, status, created_at FROM stock_movements WHERE doc_no LIKE %s"),
                    ("wo", "SELECT id, wo_code as code, status, created_at FROM work_orders WHERE wo_code LIKE %s OR customer_name LIKE %s")]
    if procurement_role_ok():
        sources += [("pr", "SELECT id, pr_no as code, status, created_at FROM purchase_requests WHERE pr_no LIKE %s"),
                    ("po", "SELECT id, po_no as code, status, created_at FROM purchase_orders WHERE po_no LIKE %s"),
                    ("invoice", "SELECT id, invoice_no as code, status, created_at FROM supplier_invoices WHERE invoice_no LIKE %s"),
                    ("return", "SELECT id, return_no as code, status, created_at FROM supplier_returns WHERE return_no LIKE %s")]
    if has_module('crm'):
        own = " AND (cu.sales_user_id=%s OR cu.backup_sales_user_id=%s)" if role == 'sales' else ""
        sources += [("quotation", "SELECT q.id, q.code, q.status, q.created_at, cu.name as extra FROM quotations q JOIN customers cu ON q.customer_id=cu.id WHERE (q.code LIKE %s OR cu.name LIKE %s)" + own),
                    ("contract", "SELECT ct.id, ct.contract_no as code, ct.status, ct.signed_date as created_at, cu.name as extra FROM contracts ct JOIN customers cu ON ct.customer_id=cu.id WHERE (ct.contract_no LIKE %s OR cu.name LIKE %s)" + own),
                    ("crm_wo", "SELECT w.id, w.wo_code as code, w.status, w.created_at, cu.name as extra FROM crm_work_orders w JOIN customers cu ON w.customer_id=cu.id WHERE (w.wo_code LIKE %s OR cu.name LIKE %s)" + own)]
    if has_module('ticket'):
        sources += [("ticket", "SELECT t.id, t.ticket_no as code, t.status, t.created_at, t.title as extra FROM tickets t WHERE t.ticket_no LIKE %s OR t.title LIKE %s")]
    c = get_db(); cur = c.cursor(dictionary=True)
    try:
        for typ, sql in sources:
            n = sql.count("%s")
            params = [like] * min(n, 2)
            if n > 2: params += [session["user_id"], session["user_id"]]
            try:
                cur.execute(sql + " ORDER BY created_at DESC LIMIT 5", params)
            except Exception:
                continue
            for r in cur.fetchall():
                out.append({"type": typ, "type_label": QV_TYPES[typ], "id": r["id"], "code": r["code"],
                            "status_label": VN_STATUS.get(r.get("status"), r.get("status") or ""), "extra": r.get("extra") or ""})
        # Thue bao: tim theo ma TB / account / PPPoE / IP / POP / khach hang (CSKH, Ky thuat, Kinh doanh)
        try:
            for r in subscriber_quick_find(cur, q):
                out.insert(0, {"type": "subscriber", "type_label": "Thuê bao", "id": r["id"], "code": r["sub_code"],
                               "status_label": (SUB_STATUS.get(r["status"]) or (r["status"],))[0],
                               "extra": " · ".join(x for x in (r.get("customer_name"), r.get("service_name")) if x),
                               "url": "/crm/subscribers/%d" % r["id"]})
        except Exception as e:
            app.logger.warning("quick-find thue bao: %s", e)
    finally:
        cur.close(); c.close()
    return jsonify({"ok":True,"data":out[:30]})

@app.route("/crm/customers")
def crm_customers():
    g=require_module("crm");
    if g: return g
    search = request.args.get("q","")
    status = request.args.get("status","")
    # Bo loc rieng theo du lieu nghiep vu (muc III.4 - truoc day chi co 1 o
    # tim kiem gop chung ten/ma/MST, khong tach duoc). "service" loc theo
    # Loai dich vu (ten nhom dich vu trong crm_service_groups) ma KH dang/da
    # tung dung, suy qua service_summary cua hop dong hoac service_type cua
    # WO kinh doanh - khong them cot moi nao vao customers.
    f_tax = request.args.get("tax_code","")
    f_code = request.args.get("code","")
    f_service = request.args.get("service","")
    c = get_db(); cur = c.cursor(dictionary=True)
    q = """SELECT cu.*, u.full_name as sales_name, ub.full_name as backup_sales_name,
        (SELECT COUNT(*) FROM contracts ct WHERE ct.customer_id=cu.id AND ct.status='active') as active_contracts,
        (SELECT COUNT(*) FROM tickets tk WHERE tk.customer_id=cu.id AND tk.status NOT IN ('closed','cancelled')) as open_tickets
        FROM customers cu LEFT JOIN users u ON cu.sales_user_id=u.id
        LEFT JOIN users ub ON cu.backup_sales_user_id=ub.id WHERE 1=1"""
    params = []
    # Sale (khong phai Quan ly) chi xem KH minh phu trach chinh hoac duoc gan
    # lam nguoi ho tro - khong xem duoc KH cua sale khac.
    if get_role() == 'sales':
        q += " AND (cu.sales_user_id=%s OR cu.backup_sales_user_id=%s)"
        params += [session["user_id"], session["user_id"]]
    if search: q += " AND (cu.name LIKE %s OR cu.code LIKE %s OR cu.tax_code LIKE %s)"; params += [f"%{search}%"]*3
    if f_tax: q += " AND cu.tax_code LIKE %s"; params.append(f"%{f_tax}%")
    if f_code: q += " AND cu.code LIKE %s"; params.append(f"%{f_code}%")
    if f_service:
        q += """ AND (EXISTS (SELECT 1 FROM contracts ct2 WHERE ct2.customer_id=cu.id AND ct2.service_summary LIKE %s)
            OR EXISTS (SELECT 1 FROM crm_work_orders wo2 WHERE wo2.customer_id=cu.id AND wo2.service_type=%s))"""
        params += [f"%{f_service}%", f_service]
    # "__customers__" = tab "Khach hang" (tat ca TRU Lead) - khac voi loc
    # dung 1 status cu the (vd "prospect") qua dropdown ben duoi. Day la
    # giai phap AN TOAN cho muc III.3 (tach Lead/Khach hang thanh 2
    # trang/menu rieng) ma KHONG tach bang du lieu that (rui ro cao, phai
    # sua lai moi noi dang tham chieu customers.id - xem quyet dinh cua
    # nguoi dung). Khi hop dong cua 1 Lead chuyen 'active', status cua KH do
    # tu dong doi sang 'active' (da co san o api_update_contract_status) -
    # tuc la tu dong "chuyen" tu danh sach Lead sang danh sach Khach hang.
    if status == "__customers__":
        q += " AND cu.status != 'lead'"
    elif status:
        q += " AND cu.status=%s"; params.append(status)
    q += " ORDER BY cu.created_at DESC LIMIT 200"
    cur.execute(q, params)
    rows = cur.fetchall()
    # Danh sach dung chung cho dropdown "Sales phu trach"/"Sales ho tro" o ca
    # trang danh sach VA trang chi tiet KH - phai giong nhau, va phai bao gom
    # du CAC vai tro co the duoc gan lam nguoi phu trach (ke ca sales_manager,
    # director) de khong bi mat option khi mo modal Sua, gay tut mat gia tri
    # dang gan (xem hotfix41).
    cur.execute("""SELECT id, full_name FROM users
        WHERE role IN ('sales','sales_manager','director','team_leader','coordinator','admin')
        AND active=1 ORDER BY full_name""")
    sales_users = cur.fetchall()
    cur.execute("SELECT id, name FROM crm_service_groups WHERE active=1 ORDER BY sort_order, name")
    service_groups = cur.fetchall()
    cur.close(); c.close()
    return render("crm.html", page="crm_customers", rows=rows,
        sales_users=sales_users, search=search, sel_status=status,
        f_tax=f_tax, f_code=f_code, f_service=f_service, service_groups=service_groups,
        **base_ctx(), error=None)


@app.route("/crm/api/customers/export")
def api_export_crm_customers():
    g=require_module("crm");
    if g: return g
    search = request.args.get("q","")
    status = request.args.get("status","")
    f_tax = request.args.get("tax_code","")
    f_code = request.args.get("code","")
    f_service = request.args.get("service","")
    c = get_db(); cur = c.cursor(dictionary=True)
    q = """SELECT cu.*, u.full_name as sales_name, ub.full_name as backup_sales_name,
        (SELECT COUNT(*) FROM contracts ct WHERE ct.customer_id=cu.id AND ct.status='active') as active_contracts,
        (SELECT COUNT(*) FROM tickets tk WHERE tk.customer_id=cu.id AND tk.status NOT IN ('closed','cancelled')) as open_tickets
        FROM customers cu LEFT JOIN users u ON cu.sales_user_id=u.id
        LEFT JOIN users ub ON cu.backup_sales_user_id=ub.id WHERE 1=1"""
    params = []
    if get_role() == 'sales':
        q += " AND (cu.sales_user_id=%s OR cu.backup_sales_user_id=%s)"
        params += [session["user_id"], session["user_id"]]
    if search: q += " AND (cu.name LIKE %s OR cu.code LIKE %s OR cu.tax_code LIKE %s)"; params += [f"%{search}%"]*3
    if f_tax: q += " AND cu.tax_code LIKE %s"; params.append(f"%{f_tax}%")
    if f_code: q += " AND cu.code LIKE %s"; params.append(f"%{f_code}%")
    if f_service:
        q += """ AND (EXISTS (SELECT 1 FROM contracts ct2 WHERE ct2.customer_id=cu.id AND ct2.service_summary LIKE %s)
            OR EXISTS (SELECT 1 FROM crm_work_orders wo2 WHERE wo2.customer_id=cu.id AND wo2.service_type=%s))"""
        params += [f"%{f_service}%", f_service]
    if status == "__customers__":
        q += " AND cu.status != 'lead'"
    elif status:
        q += " AND cu.status=%s"; params.append(status)
    q += " ORDER BY cu.created_at DESC"
    cur.execute(q, params)
    rows = cur.fetchall(); cur.close(); c.close()
    return export_xlsx_response("Khách hàng", [
        ("Mã","code"), ("Tên khách hàng","name"), ("Tên viết tắt","short_name"), ("Mã số thuế","tax_code"),
        ("Loại KH","type"), ("Trạng thái","status"), ("Tỉnh/TP","province"),
        ("Sales phụ trách","sales_name"), ("Sales hỗ trợ","backup_sales_name"),
        ("Hợp đồng đang hiệu lực","active_contracts"), ("Ticket đang mở","open_tickets"),
        ("Địa chỉ","address"), ("Địa chỉ lắp đặt","install_address"), ("Ghi chú","notes"),
        ("Ngày tạo", lambda r: str(r.get("created_at") or "")),
    ], rows, "khach_hang.xlsx")


@app.route("/crm/customers/<int:cid>")
def crm_customer_detail(cid):
    if not logged_in(): return redirect("/wms/login")
    c = get_db(); cur = c.cursor(dictionary=True)
    cur.execute("""SELECT cu.*, u.full_name as sales_name, ub.full_name as backup_sales_name
        FROM customers cu LEFT JOIN users u ON cu.sales_user_id=u.id
        LEFT JOIN users ub ON cu.backup_sales_user_id=ub.id WHERE cu.id=%s""", (cid,))
    customer = cur.fetchone()
    if not customer: return redirect("/crm/customers")
    # Sale (khong phai Quan ly) chi xem duoc KH minh phu trach chinh hoac
    # duoc gan lam nguoi ho tro.
    if get_role() == 'sales' and session.get("user_id") not in (customer.get("sales_user_id"), customer.get("backup_sales_user_id")):
        cur.close(); c.close()
        return redirect("/crm/customers")
    cur.execute("SELECT * FROM contacts WHERE customer_id=%s ORDER BY is_primary DESC", (cid,))
    contacts = cur.fetchall()
    cur.execute("SELECT * FROM quotations WHERE customer_id=%s ORDER BY created_at DESC LIMIT 10", (cid,))
    quotes = cur.fetchall()
    # Danh sách đầy đủ báo giá đã KH chấp nhận (không giới hạn), dùng cho modal "Tạo hợp đồng"
    cur.execute("""SELECT id, code, grand_total, status FROM quotations
        WHERE customer_id=%s AND status='accepted' ORDER BY accepted_at DESC""", (cid,))
    accepted_quotes = cur.fetchall()
    for _q in accepted_quotes:
        _q["contract_kind"] = quotation_contract_kind(cur, _q["id"])
    cur.execute("SELECT * FROM contracts WHERE customer_id=%s ORDER BY created_at DESC", (cid,))
    contracts = cur.fetchall()
    cur.execute("""SELECT w.*, u.full_name as tech_name FROM crm_work_orders w
        LEFT JOIN users u ON w.technician_user_id=u.id
        WHERE w.customer_id=%s ORDER BY w.created_at DESC LIMIT 10""", (cid,))
    work_orders = cur.fetchall()
    cur.execute("""SELECT id, full_name FROM users
        WHERE role IN ('sales','sales_manager','director','team_leader','coordinator','admin')
        AND active=1 ORDER BY full_name""")
    sales_users = cur.fetchall()

    # Dịch vụ đang sử dụng (hợp đồng đã ký VÀ TẤT CẢ WO kinh doanh gắn với
    # hợp đồng này — trừ các WO đã 'cancelled' — đều đã nghiệm thu/hoàn
    # thành, tức không còn WO nào ở trạng thái khác 'completed'/'cancelled')
    # Truoc day chi can DUY NHAT 1 WO 'completed' la coi hop dong "hieu
    # luc" ngay, du van con WO khac cua CUNG hop dong do dang do dang -
    # theo dung yeu cau nguoi dung: hieu luc chi tinh SAU KHI CAC WO trong
    # cung hop dong deu da nghiem thu/hoan thanh.
    # Cột "Dịch vụ": ưu tiên contracts.service_summary nếu đã điền; nếu để trống thì
    # tự lấy từ service_type/service_detail của (các) WO kinh doanh đã hoàn thành.
    cur.execute("""SELECT c.*, q.code as quote_code,
        COALESCE(NULLIF(c.service_summary,''),
            (SELECT GROUP_CONCAT(DISTINCT
                TRIM(CONCAT(wo.service_type,
                    IF(wo.service_detail IS NOT NULL AND wo.service_detail!='', CONCAT(' - ', wo.service_detail), '')))
                SEPARATOR '; ')
             FROM crm_work_orders wo WHERE wo.contract_id=c.id AND wo.status='completed')
        ) as service_summary
        FROM contracts c
        LEFT JOIN quotations q ON c.quotation_id=q.id
        WHERE c.customer_id=%s AND c.status='active'
        AND EXISTS (SELECT 1 FROM crm_work_orders wo WHERE wo.contract_id=c.id AND wo.status='completed')
        AND NOT EXISTS (SELECT 1 FROM crm_work_orders wo WHERE wo.contract_id=c.id
            AND wo.status NOT IN ('completed','cancelled'))
        ORDER BY c.start_date DESC""", (cid,))
    active_services = cur.fetchall()

    # Dịch vụ ngừng sử dụng
    cur.execute("""SELECT c.*, q.code as quote_code
        FROM contracts c
        LEFT JOIN quotations q ON c.quotation_id=q.id
        WHERE c.customer_id=%s AND c.status IN ('expired','cancelled','suspended')
        ORDER BY c.end_date DESC""", (cid,))
    inactive_services = cur.fetchall()

    # Danh mục thiết bị & vật tư đã triển khai: WO triển khai mới + WO ứng cứu sự cố
    # (kể cả phần Admin bổ sung, thiết bị thay thế) — lwt/crm/deployed.py
    installed_devices = customer_deployed_items(cur, cid)
    deployed_summary = customer_deployed_summary(installed_devices)
    # Thuê bao của khách hàng (tự tạo từ WO kinh doanh đã hoàn tất) — lwt/crm/subscribers.py
    subscribers = customer_subscribers(cur, cid)
    c.commit()
    # Cước & công nợ: giải trình theo tháng (khách hàng + từng HĐ) — lwt/crm/billing.py
    billing = customer_billing(cur, cid) if get_role() in ("admin", "director", "accountant", "sales_manager", "sales") else None

    # Điểm lắp đặt của KH
    cur.execute("""SELECT cs.*,
        (SELECT COUNT(*) FROM contracts WHERE site_id=cs.id) AS contract_count,
        (SELECT COUNT(*) FROM serial_items WHERE site_id=cs.id) AS device_count
        FROM customer_sites cs WHERE cs.customer_id=%s
        ORDER BY cs.site_code""", (cid,))
    sites = cur.fetchall()

    # Hợp đồng đã ký (active) — dùng cho tạo WO
    cur.execute("""SELECT ct.id, ct.contract_no, ct.service_summary, ct.total_value,
        ct.start_date, ct.end_date, ct.site_id,
        cs.site_name, cs.address AS site_address,
        q.code AS quote_code,
        GROUP_CONCAT(DISTINCT qi.service_name ORDER BY qi.sort_order SEPARATOR ' | ') AS services
        FROM contracts ct
        LEFT JOIN customer_sites cs ON ct.site_id=cs.id
        LEFT JOIN quotations q ON ct.quotation_id=q.id
        LEFT JOIN quotation_items qi ON qi.quotation_id=q.id
        WHERE ct.customer_id=%s AND ct.status='active'
        GROUP BY ct.id
        ORDER BY ct.signed_date DESC, ct.id DESC""", (cid,))
    approved_contracts = cur.fetchall()

    cur.execute("""SELECT t.*, u.full_name as assigned_name FROM tickets t
        LEFT JOIN users u ON t.assigned_to=u.id
        WHERE t.customer_id=%s ORDER BY t.created_at DESC LIMIT 10""", (cid,))
    tickets_list = cur.fetchall()
    # WO ky thuat cua khach hang (tu WO kinh doanh hoac tu ticket) - tab "Ky thuat & ho tro" (UX 12/2026)
    try:
        cur.execute("""SELECT wo.id, wo.wo_code, wo.status, wo.happy_call_status, wo.closed_at, wo.created_at,
                st.name AS service_name, cw.service_type AS crm_service_type, u.full_name AS technician_name,
                COALESCE(wo.sla_deadline, cw.sla_deadline) AS deadline, cw.id AS crm_wo_id, cw.wo_code AS crm_wo_code,
                t.id AS ticket_id, t.ticket_no
            FROM work_orders wo JOIN service_types st ON wo.service_type_id=st.id
            LEFT JOIN crm_work_orders cw ON wo.crm_wo_id=cw.id
            LEFT JOIN tickets t ON wo.ticket_id=t.id
            LEFT JOIN users u ON wo.technician_user_id=u.id
            WHERE cw.customer_id=%s OR t.customer_id=%s ORDER BY wo.created_at DESC LIMIT 50""", (cid, cid))
        tech_wos = cur.fetchall()
    except Exception:
        tech_wos = []
    cur.execute("SELECT id, full_name FROM users WHERE active=1 ORDER BY full_name")
    all_users = cur.fetchall()
    cur.execute("SELECT id, code, name FROM crm_service_groups WHERE active=1 ORDER BY sort_order, name")
    service_groups = cur.fetchall()
    # Ma tinh (hotfix69, dung de goi y Account khi tao WO - xem
    # normalize_account_part() va api_add_crm_wo()).
    cur.execute("SELECT province_name, code FROM crm_province_codes")
    province_codes = {r["province_name"]: r["code"] for r in cur.fetchall()}
    cur.close(); c.close()
    return render("crm.html", page="crm_customer_detail", fx_usd=_fx_usd(),
        customer=customer, contacts=contacts, quotes=quotes,
        contracts=contracts, work_orders=work_orders,
        tickets_list=tickets_list, tech_wos=tech_wos, all_users=all_users,
        sales_users=sales_users,
        active_services=active_services, inactive_services=inactive_services,
        installed_devices=installed_devices, deployed_summary=deployed_summary, subscribers=subscribers, billing=billing,
        sub_status=SUB_STATUS, sites=sites,
        approved_contracts=approved_contracts,
        accepted_quotes=accepted_quotes,
        service_groups=service_groups,
        province_codes=province_codes,
        **base_ctx(), error=None)

def _fx_usd():
    """Tỷ giá USD đang áp dụng (Hệ thống › Cấu hình chung) để hiện giá $ tham khảo dưới giá VND."""
    try:
        r = fx_current_rate("USD") if "fx_current_rate" in globals() and fx_bank_ensure() else None
    except Exception:
        r = None
    if not r: return None
    return {"rate": r["rate"], "src": "Vietcombank" if r["source"] == "vcb" else "nhập thủ công",
            "type": r.get("type_label", ""), "time": r["time"].strftime("%d/%m/%Y %H:%M") if r.get("time") else ""}

@app.route("/crm/quotations")
def crm_quotations():
    g=require_module("crm");
    if g: return g
    status = request.args.get("status","")
    c = get_db(); cur = c.cursor(dictionary=True)
    q = """SELECT q.*, c.name as customer_name, u.full_name as creator_name, c.sales_user_id as customer_sales_user_id
        FROM quotations q JOIN customers c ON q.customer_id=c.id
        JOIN users u ON q.created_by=u.id WHERE 1=1"""
    params = []
    # Sale (khong phai Quan ly) chi xem bao gia cua KH minh phu trach chinh
    # hoac duoc gan lam nguoi ho tro.
    if get_role() == 'sales':
        q += " AND (c.sales_user_id=%s OR c.backup_sales_user_id=%s)"
        params += [session["user_id"], session["user_id"]]
    if status: q += " AND q.status=%s"; params.append(status)
    q += " ORDER BY q.created_at DESC LIMIT 100"
    cur.execute(q, params)
    rows = cur.fetchall()
    cur.execute("SELECT id, name, code FROM customers WHERE status IN ('lead','prospect','active') ORDER BY name")
    customers = cur.fetchall()
    cur.execute("""SELECT s.id,s.code,s.name,s.service_group,s.spec,s.unit,s.default_price,
        s.setup_fee,s.monthly_price,s.default_discount_pct,s.min_contract_months,s.billing_cycle,
        g.name AS group_name
        FROM crm_services s LEFT JOIN crm_service_groups g ON s.group_id=g.id
        WHERE s.active=1 ORDER BY g.sort_order, s.name""")
    services = cur.fetchall()
    cur.execute("SELECT id, name, vat_rate FROM crm_service_groups WHERE active=1 ORDER BY sort_order, name")
    service_groups = cur.fetchall()
    cur.execute("SELECT id,code,name,rate FROM tax_rates WHERE active=1 ORDER BY rate")
    tax_rates = cur.fetchall()
    cur.close(); c.close()
    return render("crm.html", page="crm_quotations", services=services, rows=rows, fx_usd=_fx_usd(),
        customers=customers, service_groups=service_groups, tax_rates=tax_rates,
        sel_status=status, **base_ctx(), error=None)


QUOTE_STATUS_LABEL = {"pending_approval":"Chờ duyệt","approved":"Đã duyệt","sent":"Đã gửi",
    "accepted":"Chấp nhận","rejected":"Từ chối","draft":"Nháp"}


@app.route("/crm/api/quotations/export")
def api_export_quotations():
    g=require_module("crm");
    if g: return g
    status = request.args.get("status","")
    c = get_db(); cur = c.cursor(dictionary=True)
    q = """SELECT q.*, c.name as customer_name, u.full_name as creator_name, c.sales_user_id as customer_sales_user_id
        FROM quotations q JOIN customers c ON q.customer_id=c.id
        JOIN users u ON q.created_by=u.id WHERE 1=1"""
    params = []
    if get_role() == 'sales':
        q += " AND (c.sales_user_id=%s OR c.backup_sales_user_id=%s)"
        params += [session["user_id"], session["user_id"]]
    if status: q += " AND q.status=%s"; params.append(status)
    q += " ORDER BY q.created_at DESC"
    cur.execute(q, params)
    rows = cur.fetchall(); cur.close(); c.close()
    return export_xlsx_response("Báo giá", [
        ("Mã BG","code"), ("Phiên bản","version"), ("Khách hàng","customer_name"),
        ("Tổng tiền (VND)","grand_total"),
        ("Tiền tệ", lambda r: r.get("currency") or "VND"),
        ("Tỷ giá", lambda r: float(r["fx_rate"]) if r.get("currency") == "USD" and r.get("fx_rate") else ""),
        ("Tổng tiền (USD)", lambda r: round(float(r.get("grand_total") or 0) / float(r["fx_rate"]), 2) if r.get("currency") == "USD" and r.get("fx_rate") else ""),
        ("Quy đổi USD (tỷ giá hiện tại)", lambda r, _fx=(_fx_usd() or {}).get("rate"): round(float(r.get("grand_total") or 0) / _fx, 2) if _fx else ""),
        ("Trạng thái", lambda r: QUOTE_STATUS_LABEL.get(r.get("status"), r.get("status") or "")),
        ("Người tạo","creator_name"),
        ("Ngày tạo", lambda r: str(r.get("created_at") or "")),
    ], rows, "bao_gia.xlsx")


@app.route("/crm/quotations/<int:qid>")
def crm_quotation_detail(qid):
    if not logged_in(): return redirect("/wms/login")
    c = get_db(); cur = c.cursor(dictionary=True)
    cur.execute("""SELECT q.*, c.name as customer_name, c.address as customer_address,
        c.tax_code, c.sales_user_id as customer_sales_user_id, u.full_name as creator_name, a.full_name as approver_name
        FROM quotations q JOIN customers c ON q.customer_id=c.id
        JOIN users u ON q.created_by=u.id
        LEFT JOIN users a ON q.approved_by=a.id
        WHERE q.id=%s""", (qid,))
    quote = cur.fetchone()
    if not quote: return redirect("/crm/quotations")
    cur.execute("SELECT * FROM quotation_items WHERE quotation_id=%s ORDER BY sort_order", (qid,))
    items = cur.fetchall()
    if "combo_components_of" in globals():
        _cm = combo_components_of(cur, [i["id"] for i in items if i.get("is_combo")])
        for i in items:
            i["components"] = _cm.get(i["id"], [])
    cur.execute("SELECT * FROM contacts WHERE customer_id=%s AND is_primary=1 LIMIT 1", (quote["customer_id"],))
    primary_contact = cur.fetchone()
    cur.execute("""SELECT s.id,s.code,s.name,s.service_group,s.spec,s.unit,s.default_price,
        s.setup_fee,s.monthly_price,s.default_discount_pct,s.min_contract_months,s.billing_cycle,
        g.name AS group_name
        FROM crm_services s LEFT JOIN crm_service_groups g ON s.group_id=g.id
        WHERE s.active=1 ORDER BY g.sort_order, s.name""")
    services = cur.fetchall()
    cur.execute("SELECT id, name, vat_rate FROM crm_service_groups WHERE active=1 ORDER BY sort_order, name")
    service_groups = cur.fetchall()
    cur.execute("SELECT id,code,name,rate FROM tax_rates WHERE active=1 ORDER BY rate")
    tax_rates = cur.fetchall()
    cur.execute("SELECT id,name FROM units_of_measure WHERE active=1 ORDER BY sort_order, name")
    uoms = cur.fetchall()
    cur.execute("SELECT id, contract_no, status FROM contracts WHERE quotation_id=%s AND parent_contract_id IS NULL ORDER BY id LIMIT 1", (qid,))
    quote_contract = cur.fetchone()
    can_create_contract = (not quote_contract) and quote["status"] in CONTRACT_QUOTE_STATUSES and not is_readonly()
    try:
        quote_kind = quotation_contract_kind(cur, qid)
    except Exception:
        quote_kind = "telecom"
    ep_groups = {}
    if "endpoints_ensure" in globals() and endpoints_ensure():
        cur.execute("SELECT code, name, endpoint_mode FROM crm_service_groups WHERE endpoint_mode IN ('single','two')")
        for g in cur.fetchall():
            for k in (g["name"], g["code"]):
                if k: ep_groups[str(k).strip().lower()] = g["endpoint_mode"]
    cur.execute("SELECT id, site_code, site_name, address, province FROM customer_sites WHERE customer_id=%s ORDER BY site_code, id", (quote["customer_id"],))
    quote_sites = cur.fetchall()
    cur.execute("SELECT province_name FROM crm_province_codes ORDER BY province_name")
    quote_provinces = [r["province_name"] for r in cur.fetchall()]
    cur.close(); c.close()
    return render("crm.html", page="crm_quotation_detail", fx_usd=_fx_usd(),
        quote_contract=quote_contract, can_create_contract=can_create_contract, quote_kind=quote_kind,
        ep_groups=ep_groups, quote_sites=quote_sites, quote_provinces=quote_provinces,
        quote=quote, items=items, primary_contact=primary_contact,
        services=services, service_groups=service_groups, tax_rates=tax_rates,
        uoms=uoms, **base_ctx(), error=None)



@app.route("/crm/work-orders")
def crm_work_orders():
    g=require_module("crm");
    if g: return g
    status = request.args.get("status","")
    priority = request.args.get("priority","")
    bucket = request.args.get("bucket","")
    mine = request.args.get("mine","")
    c = get_db(); cur = c.cursor(dictionary=True)
    q = """SELECT w.*, c.name as customer_name,
        u1.full_name as sales_name, u2.full_name as tech_name,
        u3.full_name as leader_name
        FROM crm_work_orders w
        JOIN customers c ON w.customer_id=c.id
        LEFT JOIN users u1 ON w.sales_user_id=u1.id
        LEFT JOIN users u2 ON w.technician_user_id=u2.id
        LEFT JOIN users u3 ON w.team_leader_user_id=u3.id
        WHERE 1=1"""
    params = []
    # Sale (khong phai Quan ly) chi xem WO kinh doanh cua KH minh phu trach
    # chinh hoac duoc gan lam nguoi ho tro (hoac WO do chinh minh dung ten
    # Sales phu trach) - khong phu thuoc tham so mine (mine chi con y nghia
    # loc rieng "cua toi" trong pham vi da duoc cho phep xem).
    if get_role() == 'sales':
        q += " AND (c.sales_user_id=%s OR c.backup_sales_user_id=%s OR w.sales_user_id=%s)"
        params += [session["user_id"], session["user_id"], session["user_id"]]
    if bucket == "pending": q += " AND w.status IN ('draft','pending_approval','approved')"
    elif status: q += " AND w.status=%s"; params.append(status)
    if priority: q += " AND w.priority=%s"; params.append(priority)
    if mine == "1": q += " AND w.sales_user_id=%s"; params.append(session["user_id"])
    q += " ORDER BY w.created_at DESC LIMIT 100"
    cur.execute(q, params)
    rows = cur.fetchall()
    cur.execute("SELECT id, name, code FROM customers WHERE status IN ('prospect','active') ORDER BY name")
    customers = cur.fetchall()
    cur.execute("SELECT id, full_name, role FROM users WHERE active=1 ORDER BY full_name")
    all_users = cur.fetchall()
    cur.execute("SELECT id, contract_no, customer_id FROM contracts WHERE status='active' ORDER BY contract_no")
    contracts = cur.fetchall()
    cur.execute("SELECT id, code, name FROM crm_service_groups WHERE active=1 ORDER BY sort_order, name")
    service_groups = cur.fetchall()
    # Ma tinh (hotfix69, dung de goi y Account khi tao WO - xem
    # normalize_account_part() va api_add_crm_wo()).
    cur.execute("SELECT province_name, code FROM crm_province_codes")
    province_codes = {r["province_name"]: r["code"] for r in cur.fetchall()}
    cur.close(); c.close()
    return render("crm.html", page="crm_work_orders", rows=rows,
        customers=customers, all_users=all_users, contracts=contracts,
        service_groups=service_groups, province_codes=province_codes,
        sel_status=status, sel_priority=priority, sel_bucket=bucket, sel_mine=mine,
        **base_ctx(), error=None)


@app.route("/crm/api/work-orders/export")
def api_export_crm_work_orders():
    g=require_module("crm");
    if g: return g
    status = request.args.get("status","")
    priority = request.args.get("priority","")
    bucket = request.args.get("bucket","")
    mine = request.args.get("mine","")
    c = get_db(); cur = c.cursor(dictionary=True)
    q = """SELECT w.*, c.name as customer_name,
        u1.full_name as sales_name, u2.full_name as tech_name,
        u3.full_name as leader_name
        FROM crm_work_orders w
        JOIN customers c ON w.customer_id=c.id
        LEFT JOIN users u1 ON w.sales_user_id=u1.id
        LEFT JOIN users u2 ON w.technician_user_id=u2.id
        LEFT JOIN users u3 ON w.team_leader_user_id=u3.id
        WHERE 1=1"""
    params = []
    if get_role() == 'sales':
        q += " AND (c.sales_user_id=%s OR c.backup_sales_user_id=%s OR w.sales_user_id=%s)"
        params += [session["user_id"], session["user_id"], session["user_id"]]
    if bucket == "pending": q += " AND w.status IN ('draft','pending_approval','approved')"
    elif status: q += " AND w.status=%s"; params.append(status)
    if priority: q += " AND w.priority=%s"; params.append(priority)
    if mine == "1": q += " AND w.sales_user_id=%s"; params.append(session["user_id"])
    q += " ORDER BY w.created_at DESC"
    cur.execute(q, params)
    rows = cur.fetchall(); cur.close(); c.close()
    return export_xlsx_response("WO", [
        ("Mã WO","wo_code"), ("Khách hàng","customer_name"), ("Loại dịch vụ","service_type"),
        ("Account","account_code"), ("Trạng thái","status"), ("Ưu tiên","priority"),
        ("Sales phụ trách","sales_name"), ("KTV phụ trách","tech_name"), ("Trưởng nhóm","leader_name"),
        ("Địa chỉ triển khai","install_address"), ("Mức SLA","sla_level"),
        ("Hạn SLA", lambda r: str(r.get("sla_deadline") or "")),
        ("Ghi chú","notes"),
        ("Ngày tạo", lambda r: str(r.get("created_at") or "")),
    ], rows, "work_order.xlsx")


@app.route("/crm/work-orders/<int:wid>")
def crm_wo_detail(wid):
    g=require_module("crm");
    if g: return g
    c = get_db(); cur = c.cursor(dictionary=True)
    cur.execute("""SELECT w.*, c.name as customer_name, c.id as customer_id,
        c.sales_user_id as customer_sales_user_id, c.backup_sales_user_id as customer_backup_sales_user_id,
        u1.full_name as sales_name, u2.full_name as tech_name,
        u3.full_name as leader_name, ct.contract_no as contract_no,
        q.code as quote_code
        FROM crm_work_orders w
        JOIN customers c ON w.customer_id=c.id
        LEFT JOIN users u1 ON w.sales_user_id=u1.id
        LEFT JOIN users u2 ON w.technician_user_id=u2.id
        LEFT JOIN users u3 ON w.team_leader_user_id=u3.id
        LEFT JOIN contracts ct ON w.contract_id=ct.id
        LEFT JOIN quotations q ON w.quotation_id=q.id
        WHERE w.id=%s""", (wid,))
    wo = cur.fetchone()
    if not wo:
        cur.close(); c.close()
        return redirect("/crm/work-orders")
    # Sale (khong phai Quan ly) chi xem WO cua KH minh phu trach chinh hoac
    # duoc gan lam nguoi ho tro (hoac chinh minh la Sales phu trach cua WO).
    if get_role() == 'sales' and session.get("user_id") not in (
            wo.get("customer_sales_user_id"), wo.get("customer_backup_sales_user_id"), wo.get("sales_user_id")):
        cur.close(); c.close()
        return redirect("/crm/work-orders")
    cur.execute("""SELECT twork.*, ut.full_name as tech_name, st.code as service_type_code
        FROM work_orders twork LEFT JOIN users ut ON twork.technician_user_id=ut.id
        LEFT JOIN service_types st ON twork.service_type_id=st.id
        WHERE twork.crm_wo_id=%s""", (wid,))
    linked_wms_wo = cur.fetchone()
    survey_photos = []
    if linked_wms_wo and (linked_wms_wo.get("survey_result") or linked_wms_wo.get("service_type_code") == "khaosat"):
        # Ket qua khao sat cua WO ky thuat hien ngay tren WO kinh doanh (truoc day chi luu, khong hien o dau)
        cur.execute("""SELECT a.*, u.full_name AS uploader FROM wo_attachments a LEFT JOIN users u ON a.uploaded_by=u.id
            WHERE a.wo_id=%s AND a.kind='survey_photo' ORDER BY a.id""", (linked_wms_wo["id"],))
        survey_photos = cur.fetchall()
    # Tu vá lai dong bo: WO ky thuat da co san KTV thuc hien (vd duoc gan tu
    # truoc khi co cascade nay, hoac du lieu cu con sot lai), nhung WO kinh
    # doanh lien ket chua bao gio duoc cap nhat theo - o "Phan cong" se hien
    # "-" du thuc te da co KTV. Vá luon 1 lan o day (khong doi lai neu WO kinh
    # doanh da tu gan 1 KTV khac roi - chi vá khi dang trong con "-").
    if linked_wms_wo and linked_wms_wo.get("technician_user_id") and not wo.get("technician_user_id"):
        cur2 = c.cursor()
        cur2.execute("UPDATE crm_work_orders SET technician_user_id=%s WHERE id=%s",
            (linked_wms_wo["technician_user_id"], wid))
        c.commit(); cur2.close()
        wo["technician_user_id"] = linked_wms_wo["technician_user_id"]
        wo["tech_name"] = linked_wms_wo["tech_name"]
    cur.execute("SELECT id, full_name, role FROM users WHERE active=1 ORDER BY full_name")
    all_users = cur.fetchall()
    cur.close(); c.close()
    return render("crm.html", page="crm_wo_detail", wo=wo, linked_wms_wo=linked_wms_wo, survey_photos=survey_photos,
        all_users=all_users, **base_ctx(), error=None)

@app.route("/crm/revenue")
def crm_revenue():
    if not logged_in(): return redirect("/wms/login")
    if not has_module('crm'): return redirect("/wms/dashboard")
    c = get_db(); cur = c.cursor(dictionary=True)
    month = request.args.get("month","")
    year = request.args.get("year", __import__('datetime').datetime.now().strftime("%Y"))

    # Doanh thu thuc — WO kinh doanh da bat dau; gia tri theo dong dich vu / bao gia / phan con lai cua HD
    # (crm_wo_revenue_rows, lwt/crm/sales_kpi.py), chua VAT
    _w, params_real = "", []
    if year: _w += " AND YEAR(COALESCE(w.approved_at,w.created_at))=%s"; params_real.append(year)
    if month: _w += " AND MONTH(COALESCE(w.approved_at,w.created_at))=%s"; params_real.append(month)
    real_rows = crm_wo_revenue_rows(cur, _w, params_real)

    # Doanh thu dự tính — WO draft/pending + quotation accepted/approved
    q_est = """SELECT w.wo_code, w.status, w.created_at,
        cu.name as customer_name, cu.code as customer_code,
        w.service_type, w.service_detail,
        q.code as quote_code, q.grand_total, q.status as quote_status,
        u.full_name as sales_name
        FROM crm_work_orders w
        JOIN customers cu ON w.customer_id=cu.id
        LEFT JOIN quotations q ON w.quotation_id=q.id
        LEFT JOIN users u ON w.sales_user_id=u.id
        WHERE w.status IN ('draft','pending_approval')"""
    params_est = []
    if year: q_est += " AND YEAR(w.created_at)=%s"; params_est.append(year)
    if month: q_est += " AND MONTH(w.created_at)=%s"; params_est.append(month)
    q_est += " ORDER BY w.created_at DESC"
    cur.execute(q_est, params_est)
    est_rows = cur.fetchall()

    # Tổng hợp theo tháng — doanh thu thực (ca nam, khong loc thang)
    _yr = crm_wo_revenue_rows(cur, " AND YEAR(COALESCE(w.approved_at,w.created_at))=%s", [year]) if month else real_rows
    _m = {}
    for r in _yr:
        k = (r["approved_at"] or r["created_at"]).strftime("%Y-%m")
        x = _m.setdefault(k, {"ym": k, "wo_count": 0, "total": 0})
        x["wo_count"] += 1; x["total"] += r["value"]
    monthly_real = [_m[k] for k in sorted(_m)]

    # Tổng hợp theo tháng — dự tính
    cur.execute("""SELECT
        DATE_FORMAT(w.created_at,'%Y-%m') as ym,
        COUNT(*) as wo_count,
        SUM(COALESCE(q.grand_total,0)) as total
        FROM crm_work_orders w
        LEFT JOIN quotations q ON w.quotation_id=q.id
        WHERE w.status IN ('draft','pending_approval')
        AND YEAR(w.created_at)=%s
        GROUP BY ym ORDER BY ym""", (year,))
    monthly_est = cur.fetchall()

    # Tổng theo sales
    _s = {}
    for r in _yr:
        x = _s.setdefault(r["sales_user_id"], {"sales_name": r["sales_name"], "wo_count": 0, "total": 0})
        x["wo_count"] += 1; x["total"] += r["value"]
    by_sales = sorted(_s.values(), key=lambda x: -x["total"])

    total_real = sum(float(r['grand_total'] or 0) for r in real_rows)
    total_est = sum(float(r['grand_total'] or 0) for r in est_rows)

    cur.close(); c.close()
    return render("crm.html", page="crm_revenue",
        real_rows=real_rows, est_rows=est_rows,
        monthly_real=monthly_real, monthly_est=monthly_est,
        by_sales=by_sales,
        total_real=total_real, total_est=total_est,
        sel_year=year, sel_month=month,
        **base_ctx(), error=None)

@app.route("/crm/contracts")
def crm_contracts():
    g=require_module("crm");
    if g: return g
    status = request.args.get("status","")
    expiring = request.args.get("expiring","")
    c = get_db(); cur = c.cursor(dictionary=True)
    q = """SELECT ct.*, cu.name as customer_name, u.full_name as creator_name,
        DATEDIFF(ct.end_date, CURDATE()) as days_remaining
        FROM contracts ct JOIN customers cu ON ct.customer_id=cu.id
        JOIN users u ON ct.created_by=u.id WHERE 1=1"""
    params = []
    # Sale (khong phai Quan ly) chi xem hop dong cua KH minh phu trach chinh
    # hoac duoc gan lam nguoi ho tro.
    if get_role() == 'sales':
        q += " AND (cu.sales_user_id=%s OR cu.backup_sales_user_id=%s)"
        params += [session["user_id"], session["user_id"]]
    if status: q += " AND ct.status=%s"; params.append(status)
    if expiring == "1": q += " AND ct.status='active' AND ct.end_date <= DATE_ADD(CURDATE(), INTERVAL 60 DAY)"
    q += " ORDER BY ct.end_date ASC LIMIT 100"
    cur.execute(q, params)
    rows = cur.fetchall()
    cur.execute("SELECT id, name FROM customers WHERE status='active' ORDER BY name")
    customers = cur.fetchall()
    cur.execute("SELECT id, code FROM quotations WHERE status='accepted' ORDER BY code DESC")
    quotes = cur.fetchall()
    cur.close(); c.close()
    return render("crm.html", page="crm_contracts", rows=rows,
        customers=customers, quotes=quotes, sel_status=status,
        **base_ctx(), error=None)


CONTRACT_STATUS_LABEL = {"draft":"Nháp","pending_approval":"Chờ duyệt","approved":"Đã duyệt",
    "active":"Đang hiệu lực","expired":"Hết hạn","cancelled":"Đã hủy"}


@app.route("/crm/api/contracts/export")
def api_export_contracts():
    g=require_module("crm");
    if g: return g
    status = request.args.get("status","")
    expiring = request.args.get("expiring","")
    c = get_db(); cur = c.cursor(dictionary=True)
    q = """SELECT ct.*, cu.name as customer_name, u.full_name as creator_name,
        DATEDIFF(ct.end_date, CURDATE()) as days_remaining
        FROM contracts ct JOIN customers cu ON ct.customer_id=cu.id
        JOIN users u ON ct.created_by=u.id WHERE 1=1"""
    params = []
    if get_role() == 'sales':
        q += " AND (cu.sales_user_id=%s OR cu.backup_sales_user_id=%s)"
        params += [session["user_id"], session["user_id"]]
    if status: q += " AND ct.status=%s"; params.append(status)
    if expiring == "1": q += " AND ct.status='active' AND ct.end_date <= DATE_ADD(CURDATE(), INTERVAL 60 DAY)"
    q += " ORDER BY ct.end_date ASC"
    cur.execute(q, params)
    rows = cur.fetchall(); cur.close(); c.close()
    return export_xlsx_response("Hợp đồng", [
        ("Số HĐ","contract_no"), ("Khách hàng","customer_name"), ("Giá trị","total_value"),
        ("SLA uptime","sla_uptime"),
        ("Hết hạn", lambda r: str(r.get("end_date") or "")),
        ("Còn lại (ngày)","days_remaining"),
        ("Trạng thái", lambda r: CONTRACT_STATUS_LABEL.get(r.get("status"), r.get("status") or "")),
        ("Người tạo","creator_name"),
        ("Ngày tạo", lambda r: str(r.get("created_at") or "")),
    ], rows, "hop_dong.xlsx")

CONTRACT_EDITABLE_STATUSES = ['draft', 'pending_approval', 'approved']

@app.route("/crm/contracts/<int:cid>")
def crm_contract_detail(cid):
    g=require_module("crm");
    if g: return g
    c = get_db(); cur = c.cursor(dictionary=True)
    cur.execute("""SELECT ct.*, cu.name as customer_name, cu.id as customer_id, cu.sales_user_id as customer_sales_user_id,
        u.full_name as creator_name, q.code as quote_code
        FROM contracts ct
        JOIN customers cu ON ct.customer_id=cu.id
        JOIN users u ON ct.created_by=u.id
        LEFT JOIN quotations q ON ct.quotation_id=q.id
        WHERE ct.id=%s""", (cid,))
    contract = cur.fetchone()
    if not contract:
        cur.close(); c.close()
        return redirect("/crm/contracts")
    try:
        party_a = json.loads(contract.get("party_a_json") or "{}")
    except Exception:
        party_a = {}
    if not party_a.get("org_name") and not party_a.get("tax_code"):
        # Hop dong moi tao (chua tung dien "Ben A") - tu dong goi y tu ho so
        # Khach hang (Ten/MST/Dia chi) VA tu hop dong gan nhat CUNG khach
        # hang nay (neu co) de ke thua ca Nguoi dai dien/So+Noi+Ngay cap
        # DKDN/Tai khoan ngan hang - truoc day luon de trong, bat sales go
        # lai tu dau cho moi hop dong moi cua cung 1 khach (hotfix62, muc
        # III.1). Hop dong da tung co du lieu (vd dang sua, hoac la Phu luc
        # da duoc copy san tu hop dong goc) thi KHONG dong vao day, giu
        # nguyen gia tri da luu.
        cur.execute("SELECT name, tax_code, address FROM customers WHERE id=%s", (contract["customer_id"],))
        cu_row = cur.fetchone()
        cur.execute("""SELECT party_a_json FROM contracts
            WHERE customer_id=%s AND id!=%s
              AND party_a_json IS NOT NULL AND party_a_json NOT IN ('', '{}')
            ORDER BY created_at DESC LIMIT 1""", (contract["customer_id"], cid))
        prev_row = cur.fetchone()
        if prev_row:
            try:
                party_a = json.loads(prev_row["party_a_json"] or "{}")
            except Exception:
                party_a = {}
        if cu_row:
            if cu_row.get("name"): party_a["org_name"] = cu_row["name"]
            if cu_row.get("tax_code"): party_a["tax_code"] = cu_row["tax_code"]
            if cu_row.get("address"): party_a["address"] = cu_row["address"]
    contract["party_a"] = party_a

    parent = None
    if contract.get("parent_contract_id"):
        cur.execute("SELECT id, contract_no FROM contracts WHERE id=%s", (contract["parent_contract_id"],))
        parent = cur.fetchone()

    _bcol = ", bundled" if ("contract_ext_ensure" in globals() and contract_ext_ensure()) else ""
    cur.execute(f"SELECT id, contract_no, addendum_no, status, created_at, total_value{_bcol} FROM contracts WHERE parent_contract_id=%s ORDER BY created_at DESC", (cid,))
    addenda = cur.fetchall()
    bundled_pl = next((a for a in addenda if a.get("bundled")), None)

    cur.execute("SELECT * FROM contract_pricing_items WHERE contract_id=%s ORDER BY section, sort_order, id", (cid,))
    pricing_rows = cur.fetchall()
    for r in pricing_rows:
        # Dong cu chi co dia chi gop "A: ... ↔ B: ..." -> tach de hien o Diem dau / Diem cuoi
        if not r.get("point_a") and r.get("site_address"):
            for k_vi, k_a, k_b in (("site_address", "point_a", "point_b"), ("site_address_en", "point_a_en", "point_b_en")):
                m = re.match(r"^\s*A:\s*(.*?)\s*↔\s*B:\s*(.*)$", r.get(k_vi) or "", re.S)
                r[k_a], r[k_b] = (m.group(1), m.group(2)) if m else (r.get(k_vi) or "", "")
    install_items = [r for r in pricing_rows if r["section"] == "install"]
    monthly_items = [r for r in pricing_rows if r["section"] == "monthly"]
    prepaid_items = [r for r in pricing_rows if r["section"] == "prepaid"]

    cur.execute("SELECT * FROM contract_equipment WHERE contract_id=%s ORDER BY sort_order, id", (cid,))
    equipment = cur.fetchall()
    subscribers = contract_subscribers(cur, cid)
    billing_rows = None
    if get_role() in ("admin", "director", "accountant", "sales_manager", "sales"):
        _b = customer_billing(cur, contract["customer_id"])
        if _b:
            billing_rows = next((x["rows"] for x in _b["contracts"] if x["contract_id"] == cid), None)

    cur.close(); c.close()

    editable = contract["status"] in CONTRACT_EDITABLE_STATUSES
    can_approve = get_role() in CRM_MANAGER_ROLES or is_admin()
    can_sign = can_approve or (get_role() == 'sales')
    if get_role() == 'sales':
        try:
            c3 = get_db(); cur3 = c3.cursor(dictionary=True)
            can_sign = _qv_sales_ok(cur3, contract["customer_id"])
            cur3.close(); c3.close()
        except Exception:
            pass
    try:
        c2 = get_db(); cur2 = c2.cursor(dictionary=True)
        contract_kind = quotation_contract_kind(cur2, contract.get("quotation_id"))
        cur2.close(); c2.close()
    except Exception:
        contract_kind = "telecom"

    return render("crm.html", page="crm_contract_detail",
        contract_kind=contract_kind, contract_files=list_contract_files(cid),
        contract=contract, parent=parent, addenda=addenda,
        install_items=install_items, monthly_items=monthly_items, prepaid_items=prepaid_items,
        equipment=equipment, editable=editable, can_approve=can_approve, can_sign=can_sign, bundled_pl=bundled_pl,
        subscribers=subscribers, sub_status=SUB_STATUS, billing_rows=billing_rows, **base_ctx(), error=None)

# ═══════════════════════════════════════════════════════
# MODULE TICKET — KỸ THUẬT
# ═══════════════════════════════════════════════════════

@app.route("/ticket")
def ticket_index():
    if not logged_in(): return redirect("/wms/login")
    return redirect("/ticket/dashboard")

@app.route("/ticket/dashboard")
def ticket_dashboard():
    g=require_module("ticket");
    if g: return g
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("SELECT COUNT(*) as v FROM tickets WHERE status='open'")
        open_tickets = cur.fetchone()["v"]
        cur.execute("SELECT COUNT(*) as v FROM tickets WHERE status='in_progress'")
        inprogress = cur.fetchone()["v"]
        cur.execute("SELECT COUNT(*) as v FROM tickets WHERE priority='P1' AND status NOT IN ('closed','cancelled','resolved')")
        p1_active = cur.fetchone()["v"]
        cur.execute("SELECT COUNT(*) as v FROM tickets WHERE sla_resolve_breached=1 AND status NOT IN ('closed','cancelled')")
        sla_breached = cur.fetchone()["v"]
        cur.execute("SELECT COUNT(*) as v FROM tickets WHERE status='resolved' AND customer_confirmed=0")
        pending_close = cur.fetchone()["v"]
        cur.execute("""SELECT priority, COUNT(*) as cnt FROM tickets
            WHERE status NOT IN ('closed','cancelled') GROUP BY priority ORDER BY priority""")
        by_priority = {r["priority"]: r["cnt"] for r in cur.fetchall()}
        cur.execute("""SELECT t.*, c.name as customer_name, u.full_name as assigned_name
            FROM tickets t JOIN customers c ON t.customer_id=c.id
            LEFT JOIN users u ON t.assigned_to=u.id
            ORDER BY t.created_at DESC LIMIT 10""")
        recent_tickets = cur.fetchall()
        cur.execute("""SELECT t.*, c.name as customer_name FROM tickets t
            JOIN customers c ON t.customer_id=c.id
            WHERE t.status NOT IN ('resolved','closed','cancelled')
            AND t.sla_resolve_due IS NOT NULL
            AND t.sla_resolve_due <= DATE_ADD(NOW(), INTERVAL 1 HOUR)
            AND t.sla_resolve_breached=0
            ORDER BY t.sla_resolve_due ASC LIMIT 5""")
        sla_warning = cur.fetchall()
        cur.execute("SELECT * FROM sla_rules ORDER BY priority")
        sla_rules = cur.fetchall()
        cur.close(); c.close()
        return render("ticket.html", page="ticket_dashboard",
            open_tickets=open_tickets, inprogress=inprogress,
            p1_active=p1_active, sla_breached=sla_breached,
            pending_close=pending_close, by_priority=by_priority,
            recent_tickets=recent_tickets, sla_warning=sla_warning,
            sla_rules=sla_rules, **base_ctx(), error=None)
    except Exception as e:
        return render("ticket.html", page="ticket_dashboard",
            open_tickets=0, inprogress=0, p1_active=0,
            sla_breached=0, pending_close=0, by_priority={},
            recent_tickets=[], sla_warning=[], sla_rules=[],
            **base_ctx(), error=str(e))

@app.route("/ticket/list")
def ticket_list():
    g=require_module("ticket");
    if g: return g
    status = request.args.get("status","")
    priority = request.args.get("priority","")
    search = request.args.get("q","")
    assigned = request.args.get("assigned","")
    sla_breached = request.args.get("sla_breached","")
    pending_close = request.args.get("pending_close","")
    c = get_db(); cur = c.cursor(dictionary=True)
    q = """SELECT t.*, c.name as customer_name, u.full_name as assigned_name,
        CASE WHEN t.sla_resolve_due < NOW() AND t.status NOT IN ('resolved','closed','cancelled') THEN 1 ELSE 0 END as is_breached
        FROM tickets t JOIN customers c ON t.customer_id=c.id
        LEFT JOIN users u ON t.assigned_to=u.id WHERE 1=1"""
    params = []
    if status: q += " AND t.status=%s"; params.append(status)
    if priority: q += " AND t.priority=%s"; params.append(priority)
    if search: q += " AND (t.ticket_no LIKE %s OR t.title LIKE %s OR c.name LIKE %s)"; params += [f"%{search}%"]*3
    if assigned: q += " AND t.assigned_to=%s"; params.append(assigned)
    if sla_breached == "1": q += " AND t.sla_resolve_breached=1 AND t.status NOT IN ('closed','cancelled')"
    if pending_close == "1": q += " AND t.status='resolved' AND t.customer_confirmed=0"
    q += " ORDER BY FIELD(t.priority,'P1','P2','P3','P4'), t.created_at DESC LIMIT 200"
    cur.execute(q, params)
    rows = cur.fetchall()
    cur.execute("SELECT id, name FROM customers WHERE status='active' ORDER BY name")
    customers = cur.fetchall()
    cur.execute("SELECT id, full_name FROM users WHERE active=1 AND role IN ('technician','noc','team_leader','coordinator') ORDER BY full_name")
    technicians = cur.fetchall()
    cur.execute("SELECT * FROM sla_rules ORDER BY priority")
    sla_rules = cur.fetchall()
    cur.close(); c.close()
    return render("ticket.html", page="ticket_list", rows=rows,
        customers=customers, technicians=technicians, sla_rules=sla_rules,
        search=search, sel_status=status, sel_priority=priority,
        sel_assigned=assigned, **base_ctx(), error=None)

@app.route("/ticket/<int:tid>")
def ticket_detail(tid):
    g=require_module("ticket");
    if g: return g
    c = get_db(); cur = c.cursor(dictionary=True)
    cur.execute("""SELECT t.*, c.name as customer_name,
        u1.full_name as creator_name, u2.full_name as assigned_name,
        s.response_hours, s.resolve_hours, s.label as priority_label
        FROM tickets t JOIN customers c ON t.customer_id=c.id
        JOIN users u1 ON t.created_by=u1.id
        LEFT JOIN users u2 ON t.assigned_to=u2.id
        LEFT JOIN sla_rules s ON t.priority=s.priority
        WHERE t.id=%s""", (tid,))
    ticket = cur.fetchone()
    if not ticket: return redirect("/ticket/list")
    cur.execute("""SELECT tl.*, u.full_name as author_name
        FROM ticket_logs tl JOIN users u ON tl.created_by=u.id
        WHERE tl.ticket_id=%s ORDER BY tl.created_at ASC""", (tid,))
    logs = cur.fetchall()
    cur.execute("SELECT id, full_name, role FROM users WHERE active=1 ORDER BY full_name")
    all_users = cur.fetchall()
    cur.execute("SELECT * FROM sla_rules ORDER BY priority")
    sla_rules = cur.fetchall()
    cur.close(); c.close()
    return render("ticket.html", page="ticket_detail",
        ticket=ticket, logs=logs, all_users=all_users,
        sla_rules=sla_rules, **base_ctx(), error=None)

# ── API: CRM CUSTOMERS ────────────────────────────────

@app.route("/crm/api/import/customers", methods=["POST"])
def api_import_customers():
    if not logged_in(): return jsonify({"ok":False,"error":"Unauthorized"}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    # Import Excel co the gan Sale phu trach (cot sales_username) cho KH moi -
    # gioi han quyen nay giong het quyen gan Sale phu trach thu cong: chi
    # Quan ly Kinh doanh/Admin/Ban Giam Doc.
    if get_role() not in ['admin', 'director', 'sales_manager']:
        return jsonify({"ok":False,"error":"Chỉ Quản lý Kinh doanh mới có quyền import danh sách khách hàng"}), 403
    f = request.files.get("file")
    if not f: return jsonify({"ok":False,"error":"Thiếu file"})
    try:
        import openpyxl, io
        wb = openpyxl.load_workbook(io.BytesIO(f.read()), data_only=True)
        ws = None
        for name in wb.sheetnames:
            if "khach_hang" in name.lower() or "customer" in name.lower() or "1." in name.lower():
                ws = wb[name]; break
        if not ws: ws = wb.active
        headers = [str(c.value).strip().lower().replace(" ","_").replace("*","").strip("_") if c.value else "" for c in ws[4]]
        c = get_db(); cur = c.cursor(dictionary=True)
        ok = skip = err = 0; errors = []; skips = []
        for row in ws.iter_rows(min_row=6, values_only=True):
            if not any(row): continue
            data = {headers[i]: (str(v).strip() if v is not None else "") for i,v in enumerate(row) if i < len(headers)}
            name = data.get("name","").strip()
            if not name:
                skip += 1; skips.append("(trong) thieu ten"); continue
            tax_code = data.get("tax_code","").strip() or None
            # Bắt buộc phải có MST
            if not tax_code:
                skip += 1; skips.append(f"{name}: thieu MST - bat buoc"); continue
            cur.execute("SELECT id FROM customers WHERE tax_code=%s", (tax_code,))
            if cur.fetchone():
                skip += 1; skips.append(f"{name}: trung MST {tax_code}"); continue
            # Tìm sales_user_id
            sales_user_id = None
            sales_un = data.get("sales_username","").strip()
            if sales_un:
                cur.execute("SELECT id FROM users WHERE username=%s AND active=1", (sales_un,))
                u = cur.fetchone()
                if u: sales_user_id = u["id"]
            # Sinh mã KH
            cur.execute("SELECT COALESCE(MAX(CAST(SUBSTRING(code,4) AS UNSIGNED)),0)+1 as n FROM customers WHERE code REGEXP '^KH-[0-9]+$'")
            r2 = cur.fetchone()
            n = r2["n"] if r2 else 1
            code = "KH-" + str(n).zfill(4)
            try:
                cur.execute("""INSERT INTO customers
                    (code,name,short_name,tax_code,type,status,address,province,sales_user_id,notes)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (code, name, data.get("short_name",""), tax_code,
                     data.get("type","sme") or "sme",
                     data.get("status","lead") or "lead",
                     data.get("address",""),
                     data.get("province",""), sales_user_id,
                     data.get("notes","")))
                if cur.rowcount:
                    new_cid = cur.lastrowid
                    # Lưu phone/email thành liên hệ chính
                    ph = data.get("phone","").strip()
                    em = data.get("email","").strip()
                    if ph or em:
                        cur.execute("""INSERT INTO contacts (customer_id,full_name,phone,email,is_primary)
                            VALUES (%s,%s,%s,%s,1)""", (new_cid, name, ph, em))
                    ok += 1
                else:
                    skip += 1; skips.append(f"{name}: rowcount=0")
            except Exception as e:
                err += 1; errors.append(f"{name}: {e}")
        c.commit(); cur.close(); c.close()
        return jsonify({"ok":True,"added":ok,"skipped":skip,"errors":err,
                        "error_detail":errors[:5],"skip_detail":skips[:5]})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/crm/api/import/sites", methods=["POST"])
def api_import_sites():
    if not logged_in(): return jsonify({"ok":False,"error":"Unauthorized"}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    f = request.files.get("file")
    if not f: return jsonify({"ok":False,"error":"Thiếu file"})
    try:
        import openpyxl, io
        wb = openpyxl.load_workbook(io.BytesIO(f.read()), data_only=True)
        ws = None
        for nm in wb.sheetnames:
            if "diem_lap_dat" in nm.lower() or "site" in nm.lower() or nm.strip().startswith("2."):
                ws = wb[nm]; break
        if not ws:
            if len(wb.sheetnames) == 1: ws = wb.active
            else: return jsonify({"ok":False,"error":"Không tìm thấy sheet Điểm lắp đặt"})
        headers = [str(c.value).strip().lower().replace(" ","_").replace("*","").strip("_") if c.value else "" for c in ws[4]]
        c = get_db(); cur = c.cursor(dictionary=True)
        ok = skip = err = 0; errors = []; skips = []
        for row in ws.iter_rows(min_row=6, values_only=True):
            if not any(row): continue
            data = {headers[i]: (str(v).strip() if v is not None else "") for i,v in enumerate(row) if i < len(headers)}
            tax = data.get("customer_tax_code","").strip()
            site_name = data.get("site_name","").strip()
            address = data.get("address","").strip()
            if not tax or not site_name or not address:
                skip += 1; skips.append(f"{site_name or '(trong)'}: thieu MST/ten site/dia chi"); continue
            cur.execute("SELECT id, code FROM customers WHERE tax_code=%s", (tax,))
            cu = cur.fetchone()
            if not cu:
                skip += 1; skips.append(f"{site_name}: khong tim thay KH voi MST {tax}"); continue
            cur.execute("SELECT id FROM customer_sites WHERE customer_id=%s AND site_name=%s", (cu["id"], site_name))
            if cur.fetchone():
                skip += 1; skips.append(f"{site_name}: da ton tai cho KH nay"); continue
            cur.execute("SELECT COUNT(*)+1 AS n FROM customer_sites WHERE customer_id=%s", (cu["id"],))
            n = cur.fetchone()["n"]
            site_code = f"{cu['code']}-S{str(n).zfill(2)}"
            st = data.get("status","active").strip() or "active"
            if st not in ("active","planned","inactive"): st = "active"
            try:
                cur.execute("""INSERT INTO customer_sites
                    (customer_id,site_code,site_name,address,province,district,contact_name,contact_phone,status)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (cu["id"], site_code, site_name, address,
                     data.get("province",""), data.get("district",""),
                     data.get("contact_name",""), data.get("contact_phone",""), st))
                if cur.rowcount: ok += 1
                else: skip += 1; skips.append(f"{site_name}: rowcount=0")
            except Exception as e:
                err += 1; errors.append(f"{site_name}: {e}")
        c.commit(); cur.close(); c.close()
        log_action(f"Import sites: {ok} OK, {skip} skip, {err} err")
        return jsonify({"ok":True,"added":ok,"skipped":skip,"errors":err,
                        "error_detail":errors[:5],"skip_detail":skips[:5]})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/crm/service-groups")
def crm_service_groups_page():
    if not logged_in(): return redirect("/wms/login")
    if not can_crm_catalog(): return redirect("/wms/dashboard")
    has_flag = _has_is_telecom()
    c = get_db(); cur = c.cursor(dictionary=True)
    cur.execute("""SELECT g.*,
        (SELECT COUNT(*) FROM crm_services s WHERE s.group_id=g.id AND s.active=1) AS svc_count
        FROM crm_service_groups g WHERE g.active=1
        ORDER BY g.sort_order, g.code""")
    rows = cur.fetchall()
    cur.execute("SELECT id,code,name,rate FROM tax_rates WHERE active=1 ORDER BY rate")
    tax_rates = cur.fetchall()
    # Loai WO ky thuat tu sinh cho tung nhom (lwt/tech/wo_flow.py)
    tech_types, tech_map = [], {}
    if wo_flow_ensure():
        cur.execute("SELECT id, code, name FROM service_types WHERE active=1 ORDER BY name")
        tech_types = cur.fetchall()
        for r in rows:
            tech_map[r["id"]] = tech_service_type_for(cur, r["name"])
        c.commit()
    cur.close(); c.close()
    return render("crm.html", page="crm_service_groups", rows=rows, tax_rates=tax_rates, has_telecom_flag=has_flag,
        tech_types=tech_types, tech_map=tech_map, **base_ctx(), error=None)


@app.route("/crm/api/service-groups/export")
def api_export_service_groups():
    if not logged_in(): return jsonify({"ok":False}), 401
    if not has_module('crm'): return jsonify({"ok":False}), 403
    c = get_db(); cur = c.cursor(dictionary=True)
    cur.execute("""SELECT g.*,
        (SELECT COUNT(*) FROM crm_services s WHERE s.group_id=g.id AND s.active=1) AS svc_count
        FROM crm_service_groups g WHERE g.active=1
        ORDER BY g.sort_order, g.code""")
    rows = cur.fetchall(); cur.close(); c.close()
    return export_xlsx_response("Nhóm dịch vụ", [
        ("Mã nhóm","code"), ("Tên nhóm","name"), ("Mô tả","description"),
        ("Thứ tự","sort_order"),
        ("VAT%", lambda r: r.get("vat_rate") if r.get("vat_rate") is not None else 10),
        ("Số dịch vụ","svc_count"),
    ], rows, "nhom_dich_vu.xlsx")


@app.route("/crm/api/service-groups", methods=["POST"])
def api_add_service_group():
    if not logged_in(): return jsonify({"ok":False}), 401
    if get_role() not in ['admin','director','sales','sales_manager','team_leader','accountant'] + CRM_CATALOG_EXTRA_ROLES:
        return jsonify({"ok":False,"error":"Không có quyền"}), 403
    d = request.json
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("""INSERT INTO crm_service_groups (code,name,description,sort_order,vat_rate)
            VALUES (%s,%s,%s,%s,%s)""",
            (d["code"].strip().upper(), d["name"].strip(),
             d.get("description",""), int(d.get("sort_order",0) or 0),
             float(d.get("vat_rate",10) or 0)))
        _gid = cur.lastrowid
        if "is_telecom" in d and _has_is_telecom():
            cur.execute("UPDATE crm_service_groups SET is_telecom=%s WHERE id=%s", (1 if d.get("is_telecom") else 0, _gid))
        if ("endpoint_mode" in d or "two_endpoints" in d) and "endpoints_ensure" in globals() and endpoints_ensure():
            _m = d.get("endpoint_mode") if d.get("endpoint_mode") in ("none", "single", "two") else ("two" if d.get("two_endpoints") else "none")
            cur.execute("UPDATE crm_service_groups SET endpoint_mode=%s, two_endpoints=%s WHERE id=%s", (_m, 1 if _m == "two" else 0, _gid))
        c.commit(); cur.close(); c.close()
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/crm/api/service-groups/<int:gid>", methods=["PUT"])
def api_edit_service_group(gid):
    if not logged_in(): return jsonify({"ok":False}), 401
    if get_role() not in ['admin','director','sales','sales_manager','team_leader','accountant'] + CRM_CATALOG_EXTRA_ROLES:
        return jsonify({"ok":False,"error":"Không có quyền"}), 403
    d = request.json
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("""UPDATE crm_service_groups SET code=%s,name=%s,description=%s,sort_order=%s,vat_rate=%s
            WHERE id=%s""",
            (d["code"].strip().upper(), d["name"].strip(), d.get("description",""),
             int(d.get("sort_order",0) or 0), float(d.get("vat_rate",10) or 0), gid))
        if "is_telecom" in d and _has_is_telecom():
            cur.execute("UPDATE crm_service_groups SET is_telecom=%s WHERE id=%s", (1 if d.get("is_telecom") else 0, gid))
        if ("endpoint_mode" in d or "two_endpoints" in d) and "endpoints_ensure" in globals() and endpoints_ensure():
            _m = d.get("endpoint_mode") if d.get("endpoint_mode") in ("none", "single", "two") else ("two" if d.get("two_endpoints") else "none")
            cur.execute("UPDATE crm_service_groups SET endpoint_mode=%s, two_endpoints=%s WHERE id=%s", (_m, 1 if _m == "two" else 0, gid))
        c.commit(); cur.close(); c.close()
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/crm/api/service-groups/<int:gid>", methods=["DELETE"])
def api_del_service_group(gid):
    if not logged_in(): return jsonify({"ok":False}), 401
    if get_role() not in ['admin','director','accountant']:
        return jsonify({"ok":False,"error":"Không có quyền"}), 403
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("SELECT COUNT(*) FROM crm_services WHERE group_id=%s AND active=1", (gid,))
        if cur.fetchone()[0] > 0:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Không thể xóa — nhóm đang có dịch vụ"})
        cur.execute("UPDATE crm_service_groups SET active=0 WHERE id=%s", (gid,))
        c.commit(); cur.close(); c.close()
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

# hotfix69: trang Cai dat chung - Ma tinh/thanh, dung de ghep Account khi
# Kinh doanh tao WO (xem normalize_account_part()/api_add_crm_wo()).
# Chi Quan ly moi sua duoc quy uoc nay (anh huong toan bo Account tao ra sau
# do), Sales/KTV chi xem.
CRM_SETTINGS_ROLES = ['admin','director','sales_manager']
# Thu kho tong duoc quan ly danh muc Dich vu / Nhom dich vu / Ma tinh du khong co
# phan he Kinh doanh (CRM) - chi 3 trang danh muc nay, khong mo KH/bao gia/HD.
CRM_CATALOG_EXTRA_ROLES = ['warehouse_central']

def can_crm_catalog():
    return has_module('crm') or get_role() in CRM_CATALOG_EXTRA_ROLES

@app.route("/crm/settings/provinces")
def crm_province_settings_page():
    if not logged_in(): return redirect("/wms/login")
    if not can_crm_catalog(): return redirect("/wms/dashboard?error=no_permission")
    c = get_db(); cur = c.cursor(dictionary=True)
    cur.execute("SELECT id, province_name, code FROM crm_province_codes ORDER BY province_name")
    rows = cur.fetchall()
    cur.close(); c.close()
    return render("crm.html", page="crm_province_settings", rows=rows, **base_ctx(), error=None)

@app.route("/crm/api/province-codes/<int:pid>", methods=["PUT"])
def api_update_province_code(pid):
    if not logged_in(): return jsonify({"ok":False}), 401
    if get_role() not in CRM_SETTINGS_ROLES + CRM_CATALOG_EXTRA_ROLES:
        return jsonify({"ok":False,"error":"Không có quyền sửa Mã tỉnh/thành"}), 403
    d = request.json
    code = normalize_account_part(d.get("code",""))
    if not code:
        return jsonify({"ok":False,"error":"Mã không được để trống"})
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("UPDATE crm_province_codes SET code=%s WHERE id=%s", (code, pid))
        c.commit(); cur.close(); c.close()
        return jsonify({"ok":True, "code":code})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/crm/services")
def crm_services_page():
    if not logged_in(): return redirect("/wms/login")
    if not can_crm_catalog(): return redirect("/wms/dashboard")
    c = get_db(); cur = c.cursor(dictionary=True)
    cur.execute("""SELECT s.*, g.name AS group_name, g.code AS group_code,
        (SELECT COUNT(*) FROM quotation_items qi WHERE qi.service_code=s.code) AS used_count
        FROM crm_services s
        LEFT JOIN crm_service_groups g ON s.group_id=g.id
        WHERE s.active=1
        ORDER BY g.sort_order, s.code""")
    rows = cur.fetchall()
    cur.execute("SELECT id,code,name FROM crm_service_groups WHERE active=1 ORDER BY sort_order, code")
    groups = cur.fetchall()
    cur.execute("SELECT id,name FROM units_of_measure WHERE active=1 ORDER BY sort_order, name")
    uoms = cur.fetchall()
    cur.close(); c.close()
    return render("crm.html", page="crm_services", rows=rows, groups=groups, uoms=uoms, **base_ctx(), error=None)


@app.route("/crm/api/services/export")
def api_export_services():
    if not logged_in(): return jsonify({"ok":False}), 401
    if not has_module('crm'): return jsonify({"ok":False}), 403
    c = get_db(); cur = c.cursor(dictionary=True)
    cur.execute("""SELECT s.*, g.name AS group_name, g.code AS group_code,
        (SELECT COUNT(*) FROM quotation_items qi WHERE qi.service_code=s.code) AS used_count
        FROM crm_services s
        LEFT JOIN crm_service_groups g ON s.group_id=g.id
        WHERE s.active=1
        ORDER BY g.sort_order, s.code""")
    rows = cur.fetchall(); cur.close(); c.close()
    return export_xlsx_response("Dịch vụ", [
        ("Mã DV","code"), ("Tên dịch vụ","name"),
        ("Nhóm", lambda r: r.get("group_name") or r.get("service_group")),
        ("ĐVT","unit"), ("Phí lắp đặt","setup_fee"), ("Giá thuê/tháng","monthly_price"),
        ("CK mặc định (%)","default_discount_pct"), ("Cam kết (tháng)","min_contract_months"),
        ("Đã dùng","used_count"),
    ], rows, "dich_vu.xlsx")

@app.route("/crm/api/services/<int:sid>", methods=["PUT"])
def api_edit_service(sid):
    if not logged_in(): return jsonify({"ok":False}), 401
    if get_role() not in ['admin','director','sales','sales_manager','team_leader','accountant'] + CRM_CATALOG_EXTRA_ROLES:
        return jsonify({"ok":False,"error":"Không có quyền"}), 403
    d = request.json
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("""UPDATE crm_services SET code=%s,name=%s,service_group=%s,group_id=%s,spec=%s,
            unit=%s,default_price=%s,setup_fee=%s,monthly_price=%s,default_discount_pct=%s,
            min_contract_months=%s,billing_cycle=%s,description=%s WHERE id=%s""",
            (d["code"].strip().upper(), d["name"].strip(), d.get("service_group","other"),
             d.get("group_id") or None,
             d.get("spec",""), d.get("unit","thuê bao"),
             d.get("monthly_price",0), d.get("setup_fee",0), d.get("monthly_price",0),
             d.get("default_discount_pct",0), d.get("min_contract_months",12),
             d.get("billing_cycle","monthly"), d.get("description",""), sid))
        c.commit(); cur.close(); c.close()
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/crm/api/services/<int:sid>", methods=["DELETE"])
def api_del_service(sid):
    if not logged_in(): return jsonify({"ok":False}), 401
    if get_role() not in ['admin','director','accountant']:
        return jsonify({"ok":False,"error":"Không có quyền"}), 403
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("SELECT code FROM crm_services WHERE id=%s", (sid,))
        r = cur.fetchone()
        if r:
            cur.execute("SELECT COUNT(*) FROM quotation_items WHERE service_code=%s", (r[0],))
            if cur.fetchone()[0] > 0:
                cur.close(); c.close()
                return jsonify({"ok":False,"error":"Không thể xóa — dịch vụ đã dùng trong báo giá"})
        cur.execute("UPDATE crm_services SET active=0 WHERE id=%s", (sid,))
        c.commit(); cur.close(); c.close()
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/crm/api/services")
def api_list_services():
    if not logged_in(): return jsonify([])
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("""SELECT id,code,name,service_group,spec,unit,default_price,billing_cycle
            FROM crm_services WHERE active=1 ORDER BY service_group, name""")
        rows = cur.fetchall(); cur.close(); c.close()
        for r in rows: r["default_price"] = float(r["default_price"] or 0)
        return jsonify(rows)
    except: return jsonify([])

@app.route("/crm/api/services", methods=["POST"])
def api_add_service():
    if not logged_in(): return jsonify({"ok":False}), 401
    if get_role() not in ['admin','director','sales','sales_manager','team_leader','accountant'] + CRM_CATALOG_EXTRA_ROLES:
        return jsonify({"ok":False,"error":"Không có quyền"}), 403
    d = request.json
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("""INSERT INTO crm_services
            (code,name,service_group,group_id,spec,unit,default_price,setup_fee,monthly_price,
             default_discount_pct,min_contract_months,billing_cycle,description)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (d["code"].strip().upper(), d["name"].strip(), d.get("service_group","other"),
             d.get("group_id") or None,
             d.get("spec",""), d.get("unit","thuê bao"),
             d.get("monthly_price",0),
             d.get("setup_fee",0), d.get("monthly_price",0),
             d.get("default_discount_pct",0), d.get("min_contract_months",12),
             d.get("billing_cycle","monthly"), d.get("description","")))
        c.commit(); cur.close(); c.close()
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/crm/api/sites", methods=["POST"])
def api_add_site():
    if not logged_in(): return jsonify({"ok":False}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    d = request.json
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cid = d["customer_id"]
        cur.execute("SELECT code FROM customers WHERE id=%s", (cid,))
        cu = cur.fetchone()
        if not cu: return jsonify({"ok":False,"error":"Không tìm thấy khách hàng"})
        cur.execute("SELECT COUNT(*)+1 AS n FROM customer_sites WHERE customer_id=%s", (cid,))
        n = cur.fetchone()["n"]
        site_code = f"{cu['code']}-S{str(n).zfill(2)}"
        cur.execute("""INSERT INTO customer_sites
            (customer_id,site_code,site_name,address,province,district,contact_name,contact_phone,status,notes)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (cid, site_code, d["site_name"], d.get("address",""), d.get("province",""),
             d.get("district",""), d.get("contact_name",""), d.get("contact_phone",""),
             d.get("status","active"), d.get("notes","")))
        site_id = cur.lastrowid
        c.commit(); cur.close(); c.close()
        log_action(f"Add site {site_code}", "customer_sites", site_id)
        return jsonify({"ok":True,"site_code":site_code,"id":site_id})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/crm/api/sites/<int:sid>", methods=["PUT"])
def api_edit_site(sid):
    if not logged_in(): return jsonify({"ok":False}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    d = request.json
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("""UPDATE customer_sites SET site_name=%s,address=%s,province=%s,
            district=%s,contact_name=%s,contact_phone=%s,status=%s,notes=%s WHERE id=%s""",
            (d["site_name"], d.get("address",""), d.get("province",""), d.get("district",""),
             d.get("contact_name",""), d.get("contact_phone",""), d.get("status","active"),
             d.get("notes",""), sid))
        c.commit(); cur.close(); c.close()
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/crm/api/sites/<int:sid>", methods=["DELETE"])
def api_del_site(sid):
    if not logged_in(): return jsonify({"ok":False}), 401
    if get_role() not in ['admin','director','sales','sales_manager','team_leader']: return jsonify({"ok":False,"error":"Không có quyền"}), 403
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("SELECT COUNT(*) FROM contracts WHERE site_id=%s", (sid,))
        if cur.fetchone()[0] > 0:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Không thể xóa — site đã có hợp đồng"})
        cur.execute("SELECT COUNT(*) FROM serial_items WHERE site_id=%s", (sid,))
        if cur.fetchone()[0] > 0:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Không thể xóa — site đang có thiết bị lắp đặt"})
        if "endpoints_ensure" in globals() and endpoints_ensure():
            cur.execute("SELECT COUNT(*) FROM quotation_items WHERE site_a_id=%s OR site_b_id=%s", (sid, sid))
            if cur.fetchone()[0] > 0:
                cur.close(); c.close()
                return jsonify({"ok":False,"error":"Không thể xóa — địa điểm là điểm đầu/điểm cuối của kênh trong báo giá"})
        cur.execute("DELETE FROM customer_sites WHERE id=%s", (sid,))
        c.commit(); cur.close(); c.close()
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/crm/api/customers", methods=["POST"])
def api_add_customer():
    if not logged_in(): return jsonify({"ok":False}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    d = request.json
    try:
        if not (d.get("name") or "").strip():
            return jsonify({"ok":False,"error":"Nhập tên pháp lý"})
        # Kiem tra trung: MST trung -> chan; ten gan giong -> canh bao, can xac nhan
        if "customer_find_duplicates" in globals():
            c0 = get_db(); cur0 = c0.cursor(dictionary=True)
            try:
                dup = customer_find_duplicates(cur0, d.get("name"), d.get("tax_code"))
            finally:
                cur0.close(); c0.close()
            if dup["tax"]:
                return jsonify({"ok":False,"error":customer_tax_block_message(dup),"duplicate":"tax"}), 409
            if dup["names"] and not d.get("confirm_duplicate"):
                lst = "; ".join(f"{r['code']} — {r['name']} (Sales: {r.get('sales_name') or 'chưa phân công'})" for r in dup["names"])
                return jsonify({"ok":False,"need_confirm":True,"duplicate":"name",
                                "error":f"Có khách hàng tên gần giống: {lst}. Vẫn tạo mới?",
                                "matches":[{k: r.get(k) for k in ("code","name","sales_name")} for r in dup["names"]]}), 409
        code = gen_code("KH", "customers", "code")
        c = get_db(); cur = c.cursor()
        # Quan ly KD / BGD / admin gan Sales phu trach + ho tro tuy y. Nhan vien KD tao KH:
        # Sales phu trach = chinh minh (khoa), duoc chon Sales ho tro (12/2026).
        role = get_role()
        sales_user_id = d.get("sales_user_id") or None
        backup_sales_user_id = d.get("backup_sales_user_id") or None
        if role not in ['admin', 'director', 'sales_manager']:
            sales_user_id = session.get("user_id")
            if backup_sales_user_id and str(backup_sales_user_id) == str(sales_user_id):
                backup_sales_user_id = None
        cur.execute("""INSERT INTO customers
            (code,name,short_name,tax_code,type,status,address,install_address,province,sales_user_id,backup_sales_user_id,notes)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (code, d["name"], d.get("short_name",""), d.get("tax_code",""),
             d.get("type","sme"), d.get("status","lead"),
             d.get("address",""), d.get("install_address",""),
             d.get("province",""), sales_user_id, backup_sales_user_id, d.get("notes","")))
        cid = cur.lastrowid
        c.commit(); cur.close(); c.close()
        log_action(f"Add customer {code}", "customers", cid)
        return jsonify({"ok":True, "id":cid, "code":code})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/crm/api/customers/<int:cid>", methods=["PUT"])
def api_update_customer(cid):
    if not logged_in(): return jsonify({"ok":False}), 401
    d = request.json
    try:
        c = get_db(); cur = c.cursor()
        # Chi Quan ly Kinh doanh (hoac admin/director) moi duoc doi Sale phu
        # trach VA gan/doi Sale ho tro - Sale phu trach chinh (hoac bat ky
        # nhan vien nao khac) KHONG duoc tu y doi. Luon doc gia tri hien tai
        # tu DB truoc, roi CHI ap dung gia tri moi neu nguoi dung co quyen -
        # tuyet doi khong ghi de bang gia tri client gui len mot cach mu quang,
        # de tranh truong hop dropdown tren giao dien bi thieu option (vd. do
        # nguoi dang phu trach khong nam trong danh sach hien thi) roi vo tinh
        # gui gia tri rong len lam mat du lieu gan Sale (xem hotfix41).
        if "customer_find_duplicates" in globals() and "tax_code" in d:
            c0 = get_db(); cur0 = c0.cursor(dictionary=True)
            try:
                dup = customer_find_duplicates(cur0, "", d.get("tax_code"), cid)
            finally:
                cur0.close(); c0.close()
            if dup["tax"]:
                cur.close(); c.close()
                return jsonify({"ok":False,"error":customer_tax_block_message(dup),"duplicate":"tax"}), 409
        cur.execute("SELECT sales_user_id, backup_sales_user_id FROM customers WHERE id=%s", (cid,))
        row = cur.fetchone()
        cur_sales_id = row[0] if row else None
        cur_backup_id = row[1] if row else None
        role = get_role()
        if role in ['admin', 'director', 'sales_manager']:
            new_sales_id = d["sales_user_id"] if "sales_user_id" in d else cur_sales_id
            new_backup_id = d["backup_sales_user_id"] if "backup_sales_user_id" in d else cur_backup_id
            new_sales_id = new_sales_id or None
            new_backup_id = new_backup_id or None
        else:
            if "sales_user_id" in d and str(d.get("sales_user_id") or None) != str(cur_sales_id):
                cur.close(); c.close()
                return jsonify({"ok":False,"error":"Chỉ Quản lý Kinh doanh mới có quyền gán/đổi Sale phụ trách"})
            new_backup_id = cur_backup_id
            if "backup_sales_user_id" in d and str(d.get("backup_sales_user_id") or None) != str(cur_backup_id):
                # Sales phu trach chinh duoc tu chon Sales ho tro cho KH cua minh (12/2026)
                if str(cur_sales_id) != str(session.get("user_id")):
                    cur.close(); c.close()
                    return jsonify({"ok":False,"error":"Chỉ Sales phụ trách hoặc Quản lý Kinh doanh được gán/đổi Sale hỗ trợ"})
                new_backup_id = d.get("backup_sales_user_id") or None
                if new_backup_id and str(new_backup_id) == str(cur_sales_id):
                    new_backup_id = None
            new_sales_id = cur_sales_id
        cur.execute("""UPDATE customers SET name=%s,short_name=%s,tax_code=%s,type=%s,
            status=%s,address=%s,install_address=%s,province=%s,sales_user_id=%s,
            backup_sales_user_id=%s,notes=%s
            WHERE id=%s""",
            (d["name"], d.get("short_name",""), d.get("tax_code",""),
             d.get("type","sme"), d.get("status","lead"),
             d.get("address",""), d.get("install_address",""),
             d.get("province",""), new_sales_id,
             new_backup_id,
             d.get("notes",""), cid))
        c.commit(); cur.close(); c.close()
        log_action(f"Update customer {cid}", "customers", cid)
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/crm/api/contacts", methods=["POST"])
def api_add_contact():
    if not logged_in(): return jsonify({"ok":False}), 401
    d = request.json
    try:
        c = get_db(); cur = c.cursor()
        if d.get("is_primary"):
            cur.execute("UPDATE contacts SET is_primary=0 WHERE customer_id=%s", (d["customer_id"],))
        cur.execute("""INSERT INTO contacts (customer_id,full_name,title,phone,email,zalo,role_tag,is_primary,notes)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (d["customer_id"], d["full_name"], d.get("title",""),
             d.get("phone",""), d.get("email",""), d.get("zalo",""),
             d.get("role_tag","other"), 1 if d.get("is_primary") else 0, d.get("notes","")))
        c.commit(); cur.close(); c.close()
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/crm/api/contacts/<int:cid>", methods=["PUT"])
def api_edit_contact(cid):
    if not logged_in(): return jsonify({"ok":False}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    d = request.json
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("SELECT customer_id FROM contacts WHERE id=%s", (cid,))
        row = cur.fetchone()
        if not row:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Không tìm thấy người liên hệ"})
        cur2 = c.cursor()
        if d.get("is_primary"):
            cur2.execute("UPDATE contacts SET is_primary=0 WHERE customer_id=%s", (row["customer_id"],))
        cur2.execute("""UPDATE contacts SET full_name=%s, title=%s, phone=%s, email=%s,
            zalo=%s, role_tag=%s, is_primary=%s, notes=%s WHERE id=%s""",
            (d["full_name"], d.get("title",""), d.get("phone",""), d.get("email",""),
             d.get("zalo",""), d.get("role_tag","other"), 1 if d.get("is_primary") else 0,
             d.get("notes",""), cid))
        c.commit(); cur.close(); cur2.close(); c.close()
        log_action(f"Edit contact {cid}", "contacts", cid)
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/crm/api/contacts/<int:cid>", methods=["DELETE"])
def api_del_contact(cid):
    if not logged_in(): return jsonify({"ok":False}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("DELETE FROM contacts WHERE id=%s", (cid,))
        c.commit(); cur.close(); c.close()
        log_action(f"Delete contact {cid}", "contacts", cid)
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

# ── API: QUOTATIONS ───────────────────────────────────

@app.route("/crm/api/quotations", methods=["POST"])
def api_add_quotation():
    if not logged_in(): return jsonify({"ok":False}), 401
    d = request.json
    try:
        code = gen_code("BG", "quotations", "code")
        import datetime as dt
        expired_at = (dt.date.today() + dt.timedelta(days=d.get("valid_days",30))).isoformat()
        c = get_db(); cur = c.cursor()
        cur.execute("""INSERT INTO quotations
            (code,customer_id,status,valid_days,payment_terms,sla_terms,notes,created_by,expired_at)
            VALUES (%s,%s,'draft',%s,%s,%s,%s,%s,%s)""",
            (code, d["customer_id"], d.get("valid_days",30),
             d.get("payment_terms",""), d.get("sla_terms",""),
             d.get("notes",""), session["user_id"], expired_at))
        qid = cur.lastrowid
        c.commit(); cur.close(); c.close()
        log_action(f"Add quotation {code}", "quotations", qid)
        return jsonify({"ok":True, "id":qid, "code":code})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

def _save_billing(cur, item_id, d):
    """Hinh thuc tinh cuoc cua dong bao gia: monthly | one_time | prepaid (+ so thang)."""
    bt = d.get("billing_type") if d.get("billing_type") in ("monthly", "one_time", "prepaid") else None
    try:
        months = int(d.get("prepaid_months") or 0) or None
    except (TypeError, ValueError):
        months = None
    cur.execute("UPDATE quotation_items SET billing_type=%s, prepaid_months=%s WHERE id=%s",
                (bt, months if bt == "prepaid" else None, item_id))

@app.route("/crm/api/quotations/<int:qid>/items", methods=["POST"])
def api_add_quote_item(qid):
    if not logged_in(): return jsonify({"ok":False}), 401
    d = request.json
    try:
        qty = float(d.get("quantity",1))
        price = float(d.get("unit_price",0))
        disc = float(d.get("discount_pct",0))
        vat_rate = float(d.get("vat_rate",10) or 0)
        line_total = qty * price * (1 - disc/100)
        # Muc III.5: thong tin rieng cho dich vu Leasedline/Thue kenh rieng
        # (bang thong trong nuoc/quoc te, MPLS, dia chi lap dat) - chi co
        # gia tri khi FE hien khoi "llBox" (nhom dich vu la Leasedline), con
        # lai thi rong/0 - khong anh huong cac dong dich vu khac.
        ll_bw_dom = (d.get("leasedline_bw_domestic") or "").strip() or None
        ll_bw_intl = (d.get("leasedline_bw_intl") or "").strip() or None
        ll_mpls = 1 if d.get("leasedline_mpls") else 0
        ll_addr = (d.get("leasedline_install_address") or "").strip() or None
        c = get_db(); cur = c.cursor()
        ep = None
        if "resolve_endpoints" in globals():
            try:
                ep = resolve_endpoints(cur, qid, d)
            except ValueError as e:
                cur.close(); c.close()
                return jsonify({"ok":False,"error":str(e)})
        cur.execute("""INSERT INTO quotation_items
            (quotation_id,service_code,service_name,service_group,spec,unit,quantity,unit_price,price_type,discount_pct,line_total,vat_rate,notes,sort_order,
             leasedline_bw_domestic,leasedline_bw_intl,leasedline_mpls,leasedline_install_address)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (qid, d.get("service_code",""), d["service_name"],
             d.get("service_group","other"), d.get("spec",""),
             d.get("unit","Tháng"), qty, price,
             d.get("price_type","negotiated"), disc, line_total, vat_rate,
             d.get("notes",""), d.get("sort_order",0),
             ll_bw_dom, ll_bw_intl, ll_mpls, ll_addr))
        _new_item_id = cur.lastrowid
        if ep:
            cur.execute("UPDATE quotation_items SET site_a_id=%s, site_b_id=%s, point_a=%s, point_b=%s WHERE id=%s",
                        (ep["site_a_id"], ep["site_b_id"], ep["point_a"], ep["point_b"], _new_item_id))
        if "billing_type" in d and "endpoints_ensure" in globals() and endpoints_ensure():
            _save_billing(cur, _new_item_id, d)
        if "combo_save" in globals():
            try:
                combo_save(cur, qid, _new_item_id, d)
            except ValueError as e:
                cur.close(); c.close()   # chua commit -> huy ca dong vua them
                return jsonify({"ok":False,"error":str(e)})
        # Cập nhật tổng báo giá — VAT tính theo tùng dòng (vat_rate riêng theo nhóm dịch vụ)
        cur.execute("""UPDATE quotations SET
            total_amount=(SELECT COALESCE(SUM(line_total),0) FROM quotation_items WHERE quotation_id=%s),
            vat_amount=(SELECT COALESCE(SUM(line_total*vat_rate/100),0) FROM quotation_items WHERE quotation_id=%s),
            grand_total=(SELECT COALESCE(SUM(line_total*(1+vat_rate/100)),0) FROM quotation_items WHERE quotation_id=%s)
            WHERE id=%s""", (qid,qid,qid,qid))
        c.commit(); cur.close(); c.close()
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/crm/api/quotations/<int:qid>/items/<int:iid>", methods=["PUT"])
def api_update_quote_item(qid, iid):
    if not logged_in(): return jsonify({"ok":False}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    d = request.json or {}
    try:
        qty = float(d.get("quantity",1))
        price = float(d.get("unit_price",0))
        disc = float(d.get("discount_pct",0))
        vat_rate = float(d.get("vat_rate",10) or 0)
        line_total = qty * price * (1 - disc/100)
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("SELECT * FROM quotation_items WHERE id=%s AND quotation_id=%s", (iid, qid))
        old = cur.fetchone() or {}
        # Truong khong gui len (vd app di dong ban cu) -> giu gia tri cu, khong xoa trang
        for k in ("leasedline_bw_domestic", "leasedline_bw_intl", "leasedline_mpls", "leasedline_install_address"):
            if k not in d: d[k] = old.get(k)
        ll_bw_dom = (d.get("leasedline_bw_domestic") or "").strip() or None
        ll_bw_intl = (d.get("leasedline_bw_intl") or "").strip() or None
        ll_mpls = 1 if d.get("leasedline_mpls") else 0
        ll_addr = (d.get("leasedline_install_address") or "").strip() or None
        if "apply_endpoints" in globals():
            try:
                apply_endpoints(cur, qid, iid, d, old)
            except ValueError as e:
                cur.close(); c.close()
                return jsonify({"ok":False,"error":str(e)})
        if "billing_type" in d and "endpoints_ensure" in globals() and endpoints_ensure():
            _save_billing(cur, iid, d)
        if "combo_save" in globals():
            try:
                combo_save(cur, qid, iid, d)
            except ValueError as e:
                cur.close(); c.close()
                return jsonify({"ok":False,"error":str(e)})
        cur.execute("""UPDATE quotation_items SET
            service_code=%s, service_name=%s, service_group=%s, spec=%s, unit=%s,
            quantity=%s, unit_price=%s, price_type=%s, discount_pct=%s, line_total=%s, vat_rate=%s, notes=%s,
            leasedline_bw_domestic=%s, leasedline_bw_intl=%s, leasedline_mpls=%s, leasedline_install_address=%s
            WHERE id=%s AND quotation_id=%s""",
            (d.get("service_code",""), d["service_name"],
             d.get("service_group","other"), d.get("spec",""),
             d.get("unit","Tháng"), qty, price,
             d.get("price_type","negotiated"), disc, line_total, vat_rate,
             d.get("notes",""),
             ll_bw_dom, ll_bw_intl, ll_mpls, ll_addr, iid, qid))
        cur.execute("""UPDATE quotations SET
            total_amount=(SELECT COALESCE(SUM(line_total),0) FROM quotation_items WHERE quotation_id=%s),
            vat_amount=(SELECT COALESCE(SUM(line_total*vat_rate/100),0) FROM quotation_items WHERE quotation_id=%s),
            grand_total=(SELECT COALESCE(SUM(line_total*(1+vat_rate/100)),0) FROM quotation_items WHERE quotation_id=%s)
            WHERE id=%s""", (qid,qid,qid,qid))
        c.commit(); cur.close(); c.close()
        log_action(f"Sửa dòng dịch vụ {iid} trong báo giá {qid}", "quotation_items", iid)
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/crm/api/quotations/<int:qid>/items/<int:iid>", methods=["DELETE"])
def api_del_quote_item(qid, iid):
    if not logged_in(): return jsonify({"ok":False}), 401
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("DELETE FROM quotation_items WHERE id=%s AND quotation_id=%s", (iid, qid))
        cur.execute("""UPDATE quotations SET
            total_amount=(SELECT COALESCE(SUM(line_total),0) FROM quotation_items WHERE quotation_id=%s),
            vat_amount=(SELECT COALESCE(SUM(line_total*vat_rate/100),0) FROM quotation_items WHERE quotation_id=%s),
            grand_total=(SELECT COALESCE(SUM(line_total*(1+vat_rate/100)),0) FROM quotation_items WHERE quotation_id=%s)
            WHERE id=%s""", (qid,qid,qid,qid))
        c.commit(); cur.close(); c.close()
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

# Quản lý (được phê duyệt báo giá / work order kinh doanh)
CRM_MANAGER_ROLES = ['admin', 'director', 'team_leader', 'sales_manager']

# Các bước chuyển trạng thái báo giá hợp lệ, kèm role bắt buộc (None = mọi role có quyền CRM, không readonly)
QUOTE_TRANSITIONS = {
    'draft':            {'pending_approval': None},
    'pending_approval':  {'approved': CRM_MANAGER_ROLES, 'rejected': CRM_MANAGER_ROLES},
    'approved':          {'sent': None},
    'sent':              {'accepted': None, 'rejected': None},
}

@app.route("/crm/api/quotations/<int:qid>/status", methods=["PUT"])
def api_update_quote_status(qid):
    if not logged_in(): return jsonify({"ok":False}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    d = request.json
    status = d.get("status","")
    valid = ["draft","pending_approval","approved","sent","accepted","rejected","expired"]
    if status not in valid: return jsonify({"ok":False,"error":"Trạng thái không hợp lệ"})
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("SELECT status FROM quotations WHERE id=%s", (qid,))
        row = cur.fetchone()
        if not row: cur.close(); c.close(); return jsonify({"ok":False,"error":"Không tìm thấy báo giá"})
        current = row["status"]
        if not is_super():
            allowed = QUOTE_TRANSITIONS.get(current, {})
            if status not in allowed:
                cur.close(); c.close()
                return jsonify({"ok":False,"error":f"Không thể chuyển báo giá từ '{current}' sang '{status}'"})
            required_roles = allowed[status]
            if required_roles and get_role() not in required_roles:
                cur.close(); c.close()
                return jsonify({"ok":False,"error":"Chỉ Quản lý (Admin/Trưởng nhóm) mới được phê duyệt/từ chối báo giá"}), 403
        cur2 = c.cursor()
        extra = ""
        if status == "approved": extra = f", approved_by={session['user_id']}, approved_at=NOW()"
        elif status == "sent": extra = ", sent_at=NOW()"
        elif status == "accepted": extra = ", accepted_at=NOW()"
        cur2.execute(f"UPDATE quotations SET status=%s{extra} WHERE id=%s", (status, qid))
        c.commit(); cur.close(); cur2.close(); c.close()
        log_action(f"Quote {qid} status → {status}", "quotations", qid)
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

# ── API: CONTRACTS ────────────────────────────────────

@app.route("/crm/api/customers/<int:cid>/quotations")
def api_customer_quotations(cid):
    """Danh sách báo giá theo khách hàng, dùng để chọn khi tạo hợp đồng (mặc định: đã KH chấp nhận)"""
    if not logged_in(): return jsonify([])
    status_filter = request.args.get("status", "accepted")
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        q = """SELECT q.id, q.code, q.status, q.grand_total, q.accepted_at,
            (SELECT COUNT(*) FROM contracts ct WHERE ct.quotation_id=q.id) AS contract_count
            FROM quotations q WHERE q.customer_id=%s"""
        params = [cid]
        if status_filter:
            q += " AND q.status=%s"; params.append(status_filter)
        q += " ORDER BY q.created_at DESC"
        cur.execute(q, params)
        rows = cur.fetchall()
        for r in rows:
            r["grand_total"] = float(r["grand_total"] or 0)
            r["contract_kind"] = quotation_contract_kind(cur, r["id"])
        cur.close(); c.close()
        return jsonify(rows)
    except Exception:
        return jsonify([])

# ── LOAI HOP DONG: VIEN THONG (xuat theo mau) / KHAC (upload HD tu soan) ──
# Nhom dich vu co cot crm_service_groups.is_telecom (them tu dong khi khoi
# dong, mac dinh = 1 nen moi nhom cu van la vien thong nhu truoc). Loai HD
# xac dinh theo cac dong cua bao gia goc: co it nhat 1 dong thuoc nhom vien
# thong -> 'telecom'; tat ca dong thuoc nhom KHONG vien thong -> 'other'.
_SCHEMA_CHECKED = {"is_telecom": None}

def _has_is_telecom():
    if _SCHEMA_CHECKED["is_telecom"] is not None:
        return _SCHEMA_CHECKED["is_telecom"]
    ok = False
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("SHOW COLUMNS FROM crm_service_groups LIKE 'is_telecom'")
        ok = cur.fetchone() is not None
        if not ok:
            try:
                cur.execute("ALTER TABLE crm_service_groups ADD COLUMN is_telecom TINYINT(1) NOT NULL DEFAULT 1")
                c.commit(); ok = True
            except Exception as e:
                app.logger.warning("Khong them duoc cot crm_service_groups.is_telecom: %s", e)
        cur.close(); c.close()
    except Exception as e:
        app.logger.warning("Kiem tra cot is_telecom loi: %s", e)
        return False
    _SCHEMA_CHECKED["is_telecom"] = ok
    return ok

def quotation_contract_kind(cur, quotation_id):
    if not quotation_id or not _has_is_telecom():
        return "telecom"
    try:
        cur.execute("""SELECT DISTINCT COALESCE(qi.service_group,'') as sg, s.group_id
            FROM quotation_items qi LEFT JOIN crm_services s ON s.code=qi.service_code
            WHERE qi.quotation_id=%s""", (quotation_id,))
        items = cur.fetchall()
        if not items:
            return "telecom"
        cur.execute("SELECT id, code, name, is_telecom FROM crm_service_groups")
        groups = cur.fetchall()
        def row(r, k, i):
            return r[k] if isinstance(r, dict) else r[i]
        by_id = {row(g, "id", 0): row(g, "is_telecom", 3) for g in groups}
        by_name = {}
        for g in groups:
            by_name[str(row(g, "name", 2) or "").strip().lower()] = row(g, "is_telecom", 3)
            by_name[str(row(g, "code", 1) or "").strip().lower()] = row(g, "is_telecom", 3)
        flags = []
        for it in items:
            gid = row(it, "group_id", 1); sg = str(row(it, "sg", 0) or "").strip().lower()
            if gid in by_id: flags.append(by_id[gid])
            elif sg in by_name: flags.append(by_name[sg])
        if not flags:
            return "telecom"
        return "telecom" if any(int(f or 0) for f in flags) else "other"
    except Exception:
        return "telecom"

CONTRACT_FILE_DIR = "/opt/wms/uploads/contracts"
CONTRACT_FILE_EXT = {'.pdf', '.doc', '.docx', '.jpg', '.jpeg', '.png'}

def list_contract_files(cid):
    d = os.path.join(CONTRACT_FILE_DIR, str(int(cid)))
    out = []
    try:
        for fn in sorted(os.listdir(d), reverse=True):
            p = os.path.join(d, fn)
            if not os.path.isfile(p): continue
            st = os.stat(p)
            out.append({"name": fn, "display": fn.split("__", 1)[1] if "__" in fn else fn,
                        "size_kb": max(1, round(st.st_size / 1024)),
                        "uploaded_at": datetime.datetime.fromtimestamp(st.st_mtime).strftime("%d/%m/%Y %H:%M")})
    except FileNotFoundError:
        pass
    return out

def _contract_access(cid):
    if not logged_in() or not has_module('crm'): return None
    c = get_db(); cur = c.cursor(dictionary=True)
    cur.execute("SELECT id, status, customer_id FROM contracts WHERE id=%s", (cid,))
    ct = cur.fetchone()
    ok = bool(ct) and _qv_sales_ok(cur, ct["customer_id"])
    cur.close(); c.close()
    return ct if ok else None

@app.route("/crm/api/contracts/<int:cid>/files", methods=["POST"])
def api_upload_contract_file(cid):
    if not logged_in(): return jsonify({"ok":False}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    ct = _contract_access(cid)
    if not ct: return jsonify({"ok":False,"error":"Không tìm thấy hợp đồng hoặc không có quyền"}), 403
    f = request.files.get("file")
    if not f or not f.filename: return jsonify({"ok":False,"error":"Chưa chọn file"})
    ext = os.path.splitext(f.filename)[1].lower()
    if ext not in CONTRACT_FILE_EXT:
        return jsonify({"ok":False,"error":"Chỉ nhận PDF, Word (.doc/.docx) hoặc ảnh"})
    # Giu ten tieng Viet co dau, chi bo ky tu nguy hiem (/, \\, .., ky tu dieu khien)
    base = unicodedata.normalize("NFC", os.path.splitext(os.path.basename(f.filename.replace("\\", "/")))[0])
    base = re.sub(r"[^\w\- ]+", "_", base).strip(" ._")[:120] or "hop_dong"
    d = os.path.join(CONTRACT_FILE_DIR, str(cid))
    os.makedirs(d, exist_ok=True)
    fn = datetime.datetime.now().strftime("%Y%m%d%H%M%S") + "__" + base + ext
    f.save(os.path.join(d, fn))
    log_action(f"Upload file hợp đồng {fn}", "contracts", cid)
    return jsonify({"ok":True,"files":list_contract_files(cid)})

@app.route("/crm/contracts/<int:cid>/files/<path:fname>")
def download_contract_file(cid, fname):
    if not logged_in(): return redirect("/wms/login")
    if not _contract_access(cid): return "Không có quyền", 403
    from flask import send_from_directory
    fname = os.path.basename(fname)
    return send_from_directory(os.path.join(CONTRACT_FILE_DIR, str(cid)), fname,
        as_attachment=request.args.get("dl") == "1", download_name=fname.split("__", 1)[-1])

@app.route("/crm/api/contracts/<int:cid>/files/<path:fname>", methods=["DELETE"])
def api_delete_contract_file(cid, fname):
    if not logged_in(): return jsonify({"ok":False}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    ct = _contract_access(cid)
    if not ct: return jsonify({"ok":False,"error":"Không có quyền"}), 403
    if ct["status"] not in ("draft", "pending_approval") and not is_super():
        return jsonify({"ok":False,"error":"Hợp đồng đã duyệt/ký – không xóa file được"})
    p = os.path.join(CONTRACT_FILE_DIR, str(cid), os.path.basename(fname))
    if os.path.isfile(p): os.remove(p)
    log_action(f"Xóa file hợp đồng {fname}", "contracts", cid)
    return jsonify({"ok":True,"files":list_contract_files(cid)})

CONTRACT_QUOTE_STATUSES = ("approved", "sent", "accepted")

CONTRACT_TRANSITIONS = {
    'draft':            {'pending_approval': None},
    'pending_approval':  {'approved': CRM_MANAGER_ROLES, 'draft': None},
    # Xac nhan da ky: ca bo phan Kinh doanh (NV KD chi voi KH minh phu trach - xem _qv_sales_ok)
    'approved':          {'active': CRM_MANAGER_ROLES + ['sales'], 'draft': None},
}

def _save_contract_pricing_and_equipment(cur, contract_id, d):
    """Lưu lại toàn bộ bảng giá và thiết bị, bao gồm nội dung tiếng Việt và tiếng Anh."""
    cur.execute("DELETE FROM contract_pricing_items WHERE contract_id=%s", (contract_id,))
    cur.execute("DELETE FROM contract_equipment WHERE contract_id=%s", (contract_id,))

    sort_order = 0
    for section, key in [
        ("install", "install_items"),
        ("monthly", "monthly_items"),
        ("prepaid", "prepaid_items")
    ]:
        for it in d.get(key, []) or []:
            sort_order += 1
            has_pts = "point_a" in it
            if has_pts:
                # Form moi: Diem dau / Diem cuoi rieng -> dia chi gop dung cho mau Word cu (1 cot)
                pa, pb = (it.get("point_a") or "").strip(), (it.get("point_b") or "").strip()
                pae, pbe = (it.get("point_a_en") or "").strip(), (it.get("point_b_en") or "").strip()
                it["site_address"] = f"A: {pa} ↔ B: {pb}" if pb else pa
                it["site_address_en"] = (f"A: {pae} ↔ B: {pbe}" if pae and pbe else "") if pb else pae
            cur.execute("""
                INSERT INTO contract_pricing_items
                (
                    contract_id, section,
                    site_address, site_address_en,
                    item_name, item_name_en,
                    unit, unit_en,
                    qty_channel, unit_price, amount,
                    note, note_en, sort_order
                )
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            """, (
                contract_id, section,
                it.get("site_address", ""),
                it.get("site_address_en", ""),
                it.get("item_name", ""),
                it.get("item_name_en", ""),
                it.get("unit", ""),
                it.get("unit_en", ""),
                int(it.get("qty_channel") or 0),
                float(it.get("unit_price") or 0),
                float(it.get("amount") or 0),
                it.get("note", ""),
                it.get("note_en", ""),
                sort_order
            ))
            if has_pts and "endpoints_ensure" in globals() and endpoints_ensure():
                try:
                    months = int(it.get("months") or 0) or None
                except (TypeError, ValueError):
                    months = None
                cur.execute("""UPDATE contract_pricing_items SET point_a=%s, point_a_en=%s, point_b=%s, point_b_en=%s,
                    bandwidth=%s, bandwidth_en=%s, months=%s WHERE id=%s""",
                    (pa, pae, pb, pbe, (it.get("bandwidth") or "")[:600], (it.get("bandwidth_en") or "")[:600],
                     months if section == "prepaid" else None, cur.lastrowid))

    eq_order = 0
    for eq in d.get("equipment", []) or []:
        eq_order += 1
        cur.execute("""
            INSERT INTO contract_equipment
            (
                contract_id,
                device_name, device_name_en,
                description, description_en,
                unit, unit_en,
                qty, note, note_en, sort_order
            )
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        """, (
            contract_id,
            eq.get("device_name", ""),
            eq.get("device_name_en", ""),
            eq.get("description", ""),
            eq.get("description_en", ""),
            eq.get("unit", ""),
            eq.get("unit_en", ""),
            int(eq.get("qty") or 0),
            eq.get("note", ""),
            eq.get("note_en", ""),
            eq_order
        ))


@app.route("/crm/api/contracts", methods=["POST"])
def api_add_contract():
    if not logged_in(): return jsonify({"ok":False}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    d = request.json
    if not (d.get("contract_no") or "").strip():
        return jsonify({"ok":False,"error":"Số hợp đồng là bắt buộc"})
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        # Hop dong CHI tao tu bao gia da duyet (da duyet / da gui KH / KH chap nhan);
        # moi bao gia 1 hop dong. Gia han: dung nut Gia han tren hop dong, khong tao moi.
        quotation_id = d.get("quotation_id") or None
        if not quotation_id:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Hợp đồng chỉ được tạo từ Báo giá đã duyệt (mở báo giá → Tạo hợp đồng)"})
        cur.execute("SELECT id, code, customer_id, status FROM quotations WHERE id=%s", (quotation_id,))
        q = cur.fetchone()
        if not q:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Báo giá không tồn tại"})
        if d.get("customer_id") and int(q["customer_id"]) != int(d["customer_id"]):
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Báo giá không thuộc khách hàng này"})
        if q["status"] not in CONTRACT_QUOTE_STATUSES:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Báo giá chưa được duyệt — chỉ tạo hợp đồng từ báo giá đã duyệt"})
        cur.execute("SELECT id, contract_no FROM contracts WHERE quotation_id=%s AND parent_contract_id IS NULL LIMIT 1", (quotation_id,))
        ex = cur.fetchone()
        if ex:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":f"Báo giá {q['code']} đã có hợp đồng {ex['contract_no']}","contract_id":ex["id"]})
        d["customer_id"] = q["customer_id"]
        cur2 = c.cursor()
        service_summary = d.get("service_summary", "")
        if not service_summary and quotation_id:
            # Chua nhap "Dich vu" thu cong - lay tam tu danh sach dich vu
            # trong bao gia da duoc KH chap nhan, de khong de trong (muc
            # III.6 - tan dung thong tin bao gia da trinh duyet).
            cur.execute("SELECT service_name FROM quotation_items WHERE quotation_id=%s ORDER BY sort_order", (quotation_id,))
            service_summary = "; ".join(r["service_name"] for r in cur.fetchall() if r.get("service_name"))
        cur2.execute("""INSERT INTO contracts
            (contract_no,customer_id,quotation_id,status,service_summary,total_value,
            payment_cycle,start_date,end_date,signed_date,auto_renew,sla_uptime,notes,
            template_lang,created_by)
            VALUES (%s,%s,%s,'draft',%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (d["contract_no"].strip(), d["customer_id"], quotation_id,
             service_summary, float(d.get("total_value",0)),
             d.get("payment_cycle","monthly"), d.get("start_date") or None,
             d.get("end_date") or None, d.get("signed_date") or None,
             1 if d.get("auto_renew") else 0,
             float(d.get("sla_uptime",99.5)), d.get("notes",""),
             d.get("template_lang","bilingual"), session["user_id"]))
        c.commit(); new_id = cur2.lastrowid
        if quotation_id:
            # Trich xuat tung dong dich vu trong bao gia thanh dong bang gia
            # cua hop dong (contract_pricing_items) - truoc day phai go tay
            # lai TOAN BO tu dau du da co san trong bao gia (muc III.6, theo
            # dung quyet dinh cua nguoi dung: "tu dien san tu bao gia"). Dong
            # nao co ghi chu "mot lan" (phi lap dat, xem addItem() trong
            # crm.html) duoc xep vao section "install", con lai vao
            # "monthly" - danh sach nay van o trang thai Nhap, Kinh doanh co
            # the sua/xoa truoc khi hop dong duoc ky.
            cur.execute("""SELECT * FROM quotation_items WHERE quotation_id=%s ORDER BY sort_order, id""", (quotation_id,))
            qitems = cur.fetchall()
            sort_order = 0
            for it in qitems:
                sort_order += 1
                spec_txt = (it.get("spec") or "") + " " + (it.get("notes") or "")
                section = "install" if "một lần" in spec_txt or "mot lan" in spec_txt else "monthly"
                months = None
                if "billing_of" in globals():
                    # O "Hinh thuc tinh cuoc" (bao gia cu: doan theo noi dung) -> dung muc tra truoc / hang thang / lap dat
                    section, months = billing_of(it)
                tr = I18N_TRANSLATE_MANY(cur, [("item", it.get("service_name") or ""), ("unit", it.get("unit") or ""),
                                                ("note", it.get("notes") or "")]) if "I18N_TRANSLATE_MANY" in globals() else [("", None)] * 3
                # Dich vu kenh 2 dau (quang trang P2P, MetroWAN, MPLS...): dia chi = "A: ... ↔ B: ..."
                site_vi, site_en = channel_text(cur, it) if "channel_text" in globals() else ("", "")
                cur2.execute("""INSERT INTO contract_pricing_items
                    (contract_id, section, site_address, site_address_en, item_name, item_name_en, unit, unit_en, qty_channel, unit_price, amount, note, note_en, sort_order)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (new_id, section, site_vi, site_en, it.get("service_name",""), tr[0][0] or "", it.get("unit",""), tr[1][0] or "",
                     int(it.get("quantity") or 0), float(it.get("unit_price") or 0),
                     float(it.get("line_total") or 0), it.get("notes",""), tr[2][0] or "", sort_order))
                _pid = cur2.lastrowid
                if "channel_points" in globals() and endpoints_ensure():
                    # Diem dau / diem cuoi / bang thong rieng cho mau Word (cot Starting / Ending Point, Bandwidth)
                    pts = channel_points(cur, it)
                    bw_vi, bw_en = bw_text(it.get("leasedline_bw_domestic"), it.get("leasedline_bw_intl"), it.get("leasedline_mpls"))
                    if it.get("is_combo") and "combo_text" in globals():
                        # Goi Combo: bang thong / dia diem tom tat tung thanh phan (Chinh / Du phong)
                        cmb = combo_text(cur, combo_components_of(cur, [it["id"]]).get(it["id"], []))
                        bw_vi, bw_en = cmb["bandwidth"], cmb["bandwidth_en"]
                        pts = {"point_a": cmb["point_a"], "point_a_en": "", "point_b": cmb["point_b"], "point_b_en": ""}
                        cur2.execute("UPDATE contract_pricing_items SET site_address=%s WHERE id=%s",
                                     ((f"A: {pts['point_a']} ↔ B: {pts['point_b']}" if pts["point_b"] else pts["point_a"])[:600], _pid))
                    cur2.execute("""UPDATE contract_pricing_items SET point_a=%s, point_a_en=%s, point_b=%s, point_b_en=%s,
                        bandwidth=%s, bandwidth_en=%s, months=%s WHERE id=%s""",
                        (pts["point_a"], pts["point_a_en"], pts["point_b"], pts["point_b_en"], bw_vi[:600], bw_en[:600], months, _pid))
            # Tu dien Ben A (ho so phap nhan KH / HD gan nhat) + nguoi lien he, dia chi lap dat
            if "build_party_a" in globals():
                pa = build_party_a(cur, d["customer_id"], exclude_contract_id=new_id)
                ins = default_install(cur, d["customer_id"])
                cur2.execute("""UPDATE contracts SET party_a_json=%s, install_contact_name=%s, install_address=%s,
                    install_address_en=%s, install_contact_phone=%s, install_contact_email=%s WHERE id=%s""",
                    (json.dumps(pa, ensure_ascii=False), ins["install_contact_name"], ins["install_address"],
                     ins["install_address_en"], ins["install_contact_phone"], ins["install_contact_email"], new_id))
            c.commit()
        # Hop dong dich vu vien thong: tao kem "Phu luc 01" (bang gia, thiet bi theo mau phu luc),
        # trinh duyet / ky cung hop dong goc. Hop dong dich vu khac giu nguyen cach cu.
        appendix_id = None
        if "create_bundled_appendix" in globals() and quotation_contract_kind(cur, quotation_id) == "telecom":
            try:
                appendix_id = create_bundled_appendix(cur, new_id, session["user_id"])
                c.commit()
            except Exception as e:
                app.logger.warning("Khong tao duoc phu luc kem HD %s: %s", new_id, e)
        if "contract_recalc_value" in globals():
            try:
                contract_recalc_value(cur, new_id); c.commit()
            except Exception as e:
                app.logger.warning("Khong tinh duoc gia tri HD %s: %s", new_id, e)
        cur2.close(); cur.close(); c.close()
        log_action(f"Add contract {d['contract_no']} (draft)", "contracts", new_id)
        return jsonify({"ok":True, "id": new_id, "appendix_id": appendix_id})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/crm/api/contracts/<int:cid>", methods=["PUT"])
def api_update_contract(cid):
    if not logged_in(): return jsonify({"ok":False}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    d = request.json
    if not (d.get("contract_no") or "").strip():
        return jsonify({"ok":False,"error":"Số hợp đồng là bắt buộc"})
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("SELECT status FROM contracts WHERE id=%s", (cid,))
        row = cur.fetchone()
        if not row:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Không tìm thấy hợp đồng"})
        if row["status"] not in CONTRACT_EDITABLE_STATUSES and not is_super():
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Hợp đồng đã ký, không thể chỉnh sửa"})
        cur2 = c.cursor()
        cur.execute("SELECT service_summary, total_value FROM contracts WHERE id=%s", (cid,))
        _old = cur.fetchone()
        # Form sua hop dong khong gui 2 o nay -> truoc day bi ghi de thanh rong / 0 moi lan Luu.
        if "service_summary" not in d: d["service_summary"] = _old["service_summary"] or ""
        if "total_value" not in d: d["total_value"] = _old["total_value"] or 0
        cur2.execute("""UPDATE contracts SET contract_no=%s, service_summary=%s, total_value=%s,
            payment_cycle=%s, start_date=%s, end_date=%s, auto_renew=%s, sla_uptime=%s,
            notes=%s, template_lang=%s, prepaid_months=%s,
            party_a_json=%s, install_contact_name=%s, install_address=%s, install_address_en=%s, install_contact_phone=%s, install_contact_email=%s
            WHERE id=%s""",
            (d["contract_no"].strip(), d.get("service_summary",""), float(d.get("total_value",0)),
             d.get("payment_cycle","monthly"), d.get("start_date") or None, d.get("end_date") or None,
             1 if d.get("auto_renew") else 0, float(d.get("sla_uptime",99.5)),
             d.get("notes",""), d.get("template_lang","bilingual"),
             int(d["prepaid_months"]) if d.get("prepaid_months") not in (None,"") else None,
             json.dumps(d.get("party_a", {}), ensure_ascii=False),
             d.get("install_contact_name",""), d.get("install_address",""),
             d.get("install_address_en",""),
             d.get("install_contact_phone",""),
             d.get("install_contact_email",""), cid))
        _save_contract_pricing_and_equipment(cur2, cid, d)
        if "contract_recalc_value" in globals():
            contract_recalc_value(cur2, cid)
        try:
            if "save_legal_from_party_a" in globals() and isinstance(d.get("party_a"), dict):
                cur.execute("SELECT customer_id FROM contracts WHERE id=%s", (cid,))
                save_legal_from_party_a(cur, cur.fetchone()["customer_id"], d["party_a"])
                learn_contract_translations(cur, d["party_a"], d)
        except Exception as e:
            app.logger.warning("Dong bo ho so phap nhan / bo nho dich loi: %s", e)
        c.commit(); cur.close(); cur2.close(); c.close()
        log_action(f"Update contract {cid}", "contracts", cid)
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/crm/api/contracts/<int:cid>/status", methods=["PUT"])
def api_update_contract_status(cid):
    if not logged_in(): return jsonify({"ok":False}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    status = request.json.get("status","")
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("SELECT * FROM contracts WHERE id=%s", (cid,))
        row = cur.fetchone()
        if not row:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Không tìm thấy hợp đồng"})
        current = row["status"]
        if row.get("bundled"):
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Phụ lục kèm hợp đồng được trình duyệt / ký cùng hợp đồng gốc — thao tác trên hợp đồng gốc"})
        if not is_super():
            allowed = CONTRACT_TRANSITIONS.get(current, {})
            if status not in allowed:
                cur.close(); c.close()
                return jsonify({"ok":False,"error":f"Không thể chuyển hợp đồng từ '{current}' sang '{status}'"})
            required_roles = allowed[status]
            if required_roles and get_role() not in required_roles:
                cur.close(); c.close()
                return jsonify({"ok":False,"error":"Chỉ Quản lý (Admin/BGĐ/Trưởng nhóm/QLKD) mới được phê duyệt hợp đồng" if status == "approved" else "Không có quyền thực hiện thao tác này"}), 403
            if status == "active" and not _qv_sales_ok(cur, row["customer_id"]):
                cur.close(); c.close()
                return jsonify({"ok":False,"error":"Chỉ nhân viên KD phụ trách khách hàng này (hoặc quản lý) được xác nhận đã ký"}), 403
        if status == "active" and not (row.get("contract_no") or "").strip():
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Số hợp đồng là bắt buộc trước khi xác nhận đã ký"})
        if status in ("pending_approval", "approved", "active") and current == "draft" \
                and quotation_contract_kind(cur, row.get("quotation_id")) == "other" and not list_contract_files(cid):
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Hợp đồng không phải dịch vụ viễn thông: cần tải lên file hợp đồng tự soạn trước khi trình duyệt"})
        bundled_pl = None
        if not row.get("parent_contract_id") and "get_bundled_appendix" in globals():
            bundled_pl = get_bundled_appendix(cur, cid)
            if not bundled_pl and current == "draft" and status in ("pending_approval", "approved", "active") \
                    and quotation_contract_kind(cur, row.get("quotation_id")) == "telecom":
                cur.close(); c.close()
                return jsonify({"ok":False,"error":"Hợp đồng viễn thông cần có Phụ lục 01 kèm theo (bảng giá, thiết bị) trước khi trình duyệt — bấm “+ Tạo Phụ lục 01 kèm theo”"})
            if bundled_pl and status == "active" and not (bundled_pl.get("contract_no") or "").strip():
                cur.close(); c.close()
                return jsonify({"ok":False,"error":"Phụ lục kèm theo chưa có số"})
        cur2 = c.cursor()
        extra = ""
        if status == "approved": extra = f", approved_by={session['user_id']}, approved_at=NOW()"
        elif status == "active": extra = ", signed_date=COALESCE(signed_date, CURDATE())"
        cur2.execute(f"UPDATE contracts SET status=%s{extra} WHERE id=%s", (status, cid))
        if bundled_pl:
            # Phu luc kem: cung trang thai, ngay ky voi hop dong goc
            cur2.execute(f"UPDATE contracts SET status=%s{extra} WHERE id=%s", (status, bundled_pl["id"]))
            if status == "active":
                cur2.execute("UPDATE contracts SET signed_date=(SELECT signed_date FROM (SELECT signed_date FROM contracts WHERE id=%s) t) WHERE id=%s", (cid, bundled_pl["id"]))
        if status == "active":
            cur2.execute("UPDATE customers SET status='active' WHERE id=%s", (row["customer_id"],))
        if "contract_recalc_value" in globals():
            # Phu luc vua ky / huy -> tong gia tri HD goc doi theo
            contract_recalc_value(cur2, cid)
        c.commit(); cur.close(); cur2.close(); c.close()
        log_action(f"Contract {cid} status → {status}", "contracts", cid)
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/crm/api/contracts/<int:cid>", methods=["DELETE"])
def api_delete_contract(cid):
    if not logged_in(): return jsonify({"ok":False}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        _has_b = "contract_ext_ensure" in globals() and contract_ext_ensure()
        cur.execute("SELECT *" + ("" if _has_b else "") + " FROM contracts WHERE id=%s", (cid,))
        row = cur.fetchone()
        if not row:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Không tìm thấy hợp đồng"})
        if row["status"] != "draft":
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Chỉ được xóa hợp đồng đang ở trạng thái Nháp"})
        cur.execute("SELECT sales_user_id FROM customers WHERE id=%s", (row.get("customer_id"),))
        _cu = cur.fetchone() or {}
        if "draft_can_delete" in globals() and not draft_can_delete(row.get("created_by"), _cu.get("sales_user_id")):
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Chỉ người tạo hợp đồng, Sales phụ trách KH hoặc Quản lý KD được xóa"}), 403
        try:
            _ids = [cid]
            if _has_b:
                cur.execute("SELECT id FROM contracts WHERE parent_contract_id=%s AND bundled=1", (cid,))
                _ids += [x["id"] for x in cur.fetchall()]
            _rf = draft_delete._refs(cur, ["contract_id"], ("contracts", "contract_pricing_items", "contract_equipment", "contract_renewals"), _ids)
        except Exception:
            _rf = []
        if _rf:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Không thể xóa — hợp đồng đã được dùng ở " + draft_delete._txt(_rf)}), 409
        if row.get("bundled"):
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Phụ lục kèm hợp đồng viễn thông không xóa riêng — xóa hợp đồng gốc sẽ xóa kèm phụ lục"})
        cur2 = c.cursor()
        # Xoa kem phu luc di kem (cung nhap) va bang gia/thiet bi cua chung
        bl = []
        if _has_b:
            cur.execute("SELECT id FROM contracts WHERE parent_contract_id=%s AND bundled=1", (cid,))
            bl = cur.fetchall()
        for b in bl:
            for t in ("contract_pricing_items", "contract_equipment"):
                cur2.execute(f"DELETE FROM {t} WHERE contract_id=%s", (b["id"],))
            cur2.execute("DELETE FROM contracts WHERE id=%s", (b["id"],))
        for t in ("contract_pricing_items", "contract_equipment"):
            cur2.execute(f"DELETE FROM {t} WHERE contract_id=%s", (cid,))
        cur2.execute("DELETE FROM contracts WHERE id=%s", (cid,))
        c.commit(); cur.close(); cur2.close(); c.close()
        log_action(f"Delete contract {cid}", "contracts", cid)
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/crm/contracts/<int:pid>/addendum", methods=["POST"])
def api_add_contract_addendum(pid):
    if not logged_in(): return jsonify({"ok":False}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    d = request.json
    d = d or {}
    new_no = (d.get("contract_no") or "").strip()
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("SELECT * FROM contracts WHERE id=%s", (pid,))
        parent = cur.fetchone()
        if not parent:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Không tìm thấy hợp đồng gốc"})
        if parent.get("parent_contract_id"):
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Phụ lục được tạo trên hợp đồng gốc, không tạo phụ lục của phụ lục"})
        # Hop dong da ky (hieu luc) hoac da het han (tuy chon: vd gia han kem dieu chinh gia/dich vu)
        if parent["status"] not in ("active", "expired"):
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Chỉ tạo Phụ lục cho hợp đồng đã ký (hiệu lực) hoặc đã hết hạn"})
        if not _qv_sales_ok(cur, parent["customer_id"]):
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Không có quyền với khách hàng này"}), 403
        if "addendum_no_for" in globals():
            addendum_no, auto_no = addendum_no_for(cur, parent)
        else:
            cur.execute("SELECT COUNT(*)+1 AS n FROM contracts WHERE parent_contract_id=%s", (pid,))
            addendum_no = str(cur.fetchone()["n"]).zfill(2); auto_no = ""
        new_no = new_no or auto_no
        if not new_no:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Số hợp đồng (phụ lục) là bắt buộc"})
        if "build_party_a" in globals():
            # Ben A theo ho so phap nhan KH moi nhat (KH co the da doi nguoi dai dien / dia chi
            # sau khi ky HD goc), thieu thi lay tu HD goc; tu dich o tieng Anh con trong.
            try:
                base = json.loads(parent.get("party_a_json") or "{}")
            except Exception:
                base = {}
            parent["party_a_json"] = json.dumps(build_party_a(cur, parent["customer_id"], base=base if isinstance(base, dict) else {}), ensure_ascii=False)
            if parent.get("install_address") and not parent.get("install_address_en") and "I18N_TRANSLATE_MANY" in globals():
                parent["install_address_en"] = I18N_TRANSLATE_MANY(cur, [("address", parent["install_address"])])[0][0] or ""
        cur2 = c.cursor()
        cur2.execute("""INSERT INTO contracts
            (contract_no, addendum_no, parent_contract_id, customer_id, quotation_id, site_id,
            status, template_lang, party_a_json, install_contact_name, install_address,
            install_address_en, install_contact_phone, install_contact_email, payment_cycle, sla_uptime, created_by)
            VALUES (%s,%s,%s,%s,%s,%s,'draft',%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (new_no, addendum_no, pid, parent["customer_id"], parent["quotation_id"], parent["site_id"],
             parent["template_lang"], parent["party_a_json"], parent["install_contact_name"],
             parent["install_address"], parent.get("install_address_en") or "",
             parent["install_contact_phone"], parent["install_contact_email"],
             parent["payment_cycle"], parent["sla_uptime"], session["user_id"]))
        c.commit(); new_id = cur2.lastrowid
        cur.close(); cur2.close(); c.close()
        log_action(f"Add addendum {new_no} for contract {pid}", "contracts", new_id)
        return jsonify({"ok":True, "id": new_id})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

def _set_paragraph_blank_runs(paragraph, value, copies=1):
    values = list(value) if isinstance(value, (list, tuple)) else [value] * copies
    filled = 0
    for run in paragraph.runs:
        if filled >= len(values):
            break
        if (
            run.text
            and run.text.strip(" \t\r\n") == ""
            and "\n" not in run.text
            and "\t" not in run.text
        ):
            current = values[filled]
            run.text = "" if current is None else str(current)
            filled += 1
    return filled

def _set_paragraph_last_blank_run(paragraph, value):
    value = "" if value is None else str(value)
    for run in reversed(paragraph.runs):
        if (
            run.text
            and run.text.strip(" \t\r\n") == ""
            and "\n" not in run.text
            and "\t" not in run.text
        ):
            run.text = value
            return True
    return False

def _set_cell_text(cell, value):
    """Ghi nội dung vào ô, giữ paragraph đầu và xóa các paragraph cũ."""
    value = "" if value is None else str(value)

    if not cell.paragraphs:
        cell.text = value
        return

    paragraphs = list(cell.paragraphs)
    first_paragraph = paragraphs[0]

    if first_paragraph.runs:
        first_paragraph.runs[0].text = value
        for run in first_paragraph.runs[1:]:
            run.text = ""
    else:
        first_paragraph.add_run(value)

    # Xóa các paragraph phụ để không còn placeholder tiếng Anh cũ.
    for paragraph in paragraphs[1:]:
        paragraph._element.getparent().remove(paragraph._element)

def _translate_job_title(value):
    title = str(value or "").strip()
    translations = {
        "tổng giám đốc": "General Director",
        "phó tổng giám đốc": "Deputy General Director",
        "giám đốc": "Director",
        "phó giám đốc": "Deputy Director",
        "giám đốc điều hành": "Chief Executive Officer",
        "chủ tịch": "Chairperson",
        "phó chủ tịch": "Vice Chairperson",
        "kế toán trưởng": "Chief Accountant",
        "trưởng phòng": "Head of Department",
        "phó phòng": "Deputy Head of Department",
        "trưởng bộ phận": "Head of Department",
        "quản lý": "Manager",
    }
    return translations.get(title.lower(), title)

def _remove_fill_instructions(doc):
    placeholders = [
        "(Vui lòng điền thông tin)",
        "(Please fill in the information)",
        "（Vui lòng điền thông tin）",
        "（Please fill in the information）",
        "Vui lòng điền thông tin",
        "Please fill in the information",
    ]

    def clean_paragraph(paragraph):
        for run in paragraph.runs:
            for placeholder in placeholders:
                run.text = run.text.replace(placeholder, "")

    def clean_table(table):
        for row in table.rows:
            for cell in row.cells:
                for paragraph in cell.paragraphs:
                    clean_paragraph(paragraph)
                for nested_table in cell.tables:
                    clean_table(nested_table)
    for paragraph in doc.paragraphs:
        clean_paragraph(paragraph)
    for table in doc.tables:
        clean_table(table)

def _fill_bilingual_party(doc, party, base_index):
    field_map = {
        "org_name": 0,
        "legal_rep_name": 1,
        "legal_rep_title": 2,
        "legal_rep_dob": 3,
        "id_number": 4,
        "biz_reg_no": 5,
        "biz_reg_issue_place": 6,
        "biz_reg_issue_date": 7,
        "address": 8,
        "phone": 9,
        "tax_code": 10,
        "bank_account": 11,
        "bank_name": 12,
        "bank_branch": 13,
    }
    for key, offset in field_map.items():
        idx = base_index + offset
        if idx >= len(doc.paragraphs):
            continue
        vi_value = party.get(key, "") or ""
        if key == "legal_rep_title":
            values = [
                vi_value,
                _translate_job_title(vi_value),
            ]
        else:
            values = [vi_value, vi_value]
        _set_paragraph_blank_runs(
            doc.paragraphs[idx],
            values,
            copies=2
        )

def _format_money(value):
    try:
        return "{:,.0f}".format(float(value or 0))
    except (ValueError, TypeError):
        return "0"
def _fill_table_data_row(
    table, rows, columns, start_row=1,
    summary=None, summary_col=5
):
    """Điền dữ liệu, nhân bản dòng và cập nhật các dòng tổng tiền."""
    if len(table.rows) <= start_row:
        return

    prototype = table.rows[start_row]._tr

    for i, item in enumerate(rows):
        if i == 0:
            row = table.rows[start_row]
        else:
            new_tr = deepcopy(prototype)
            table.rows[start_row + i - 1]._tr.addnext(new_tr)
            row = table.rows[start_row + i]

        values = [i + 1] + [
            item.get(key, "") for key in columns
        ]

        for cell, value in zip(row.cells, values):
            _set_cell_text(cell, value)

    if not rows:
        for cell in table.rows[start_row].cells:
            _set_cell_text(cell, "")

    if summary:
        summary_values = [
            summary.get("subtotal", ""),
            summary.get("vat", ""),
            summary.get("total", ""),
        ]

        for offset, value in enumerate(summary_values):
            row_index = start_row + max(len(rows), 1) + offset

            if row_index >= len(table.rows):
                raise IndexError(
                    f"Không tìm thấy dòng tổng tiền tại row {row_index}"
                )

            summary_row = table.rows[row_index]

            if summary_col >= len(summary_row.cells):
                raise IndexError(
                    f"Cột tổng tiền {summary_col} không tồn tại "
                    f"ở dòng {row_index}"
                )

            _set_cell_text(summary_row.cells[summary_col], value)


@app.route("/crm/contracts/<int:cid>/export.docx")
def export_contract_docx(cid):
    if not logged_in():
        return redirect("/wms/login")

    c = get_db()
    cur = c.cursor(dictionary=True)

    try:
        cur.execute("""
            SELECT ct.*,
                   cu.name AS customer_name,
                   cu.tax_code AS customer_tax_code,
                   cu.address AS customer_address
            FROM contracts ct
            JOIN customers cu ON ct.customer_id = cu.id
            WHERE ct.id = %s
        """, (cid,))
        contract = cur.fetchone()

        if not contract:
            return "Không tìm thấy hợp đồng", 404

        parent_no = None
        if contract.get("parent_contract_id"):
            cur.execute("""
                SELECT contract_no
                FROM contracts
                WHERE id = %s
            """, (contract["parent_contract_id"],))
            parent = cur.fetchone()
            parent_no = parent["contract_no"] if parent else ""

        cur.execute("""
            SELECT *
            FROM contract_pricing_items
            WHERE contract_id = %s
            ORDER BY section, sort_order, id
        """, (cid,))
        pricing_rows = cur.fetchall()

        cur.execute("""
            SELECT *
            FROM contract_equipment
            WHERE contract_id = %s
            ORDER BY sort_order, id
        """, (cid,))
        equipment = cur.fetchall()

    finally:
        cur.close()
        c.close()

    # Thông tin Bên A: giữ riêng dữ liệu tiếng Việt và tiếng Anh.
    try:
        party_a = json.loads(contract.get("party_a_json") or "{}")
        if not isinstance(party_a, dict):
            party_a = {}
    except Exception:
        party_a = {}

    party_a.setdefault("org_name", contract.get("customer_name") or "")
    party_a.setdefault("tax_code", contract.get("customer_tax_code") or "")
    party_a.setdefault("address", contract.get("customer_address") or "")

    # Không tự động lấy tiếng Việt điền sang trường tiếng Anh.
    party_a_fields = [
        "org_name", "org_name_en",
        "legal_rep_name", "legal_rep_name_en",
        "legal_rep_title", "legal_rep_title_en",
        "legal_rep_dob", "id_number", "biz_reg_no",
        "biz_reg_issue_place", "biz_reg_issue_place_en",
        "biz_reg_issue_date", "address", "address_en",
        "phone", "tax_code", "bank_account",
        "bank_name", "bank_name_en",
        "bank_branch", "bank_branch_en",
    ]
    for key in party_a_fields:
        party_a.setdefault(key, "")

    def format_money(value):
        try:
            return "{:,.0f}".format(float(value or 0))
        except (ValueError, TypeError):
            return "0"

    def build_section(section):
        items = [
            row for row in pricing_rows
            if row.get("section") == section
        ]

        subtotal = sum(float(row.get("amount") or 0) for row in items)
        vat = round(subtotal * 0.10)

        details = []
        for row in items:
            # Diem dau / diem cuoi rieng (cot Starting Point / Ending Point); dong cu chi co dia chi gop
            # "A: ... ↔ B: ..." -> tach ra
            pa, pb = row.get("point_a") or "", row.get("point_b") or ""
            pae, pbe = row.get("point_a_en") or "", row.get("point_b_en") or ""
            if not pa:
                sa, sae = row.get("site_address") or "", row.get("site_address_en") or ""
                m1 = re.match(r"^\s*A:\s*(.*?)\s*↔\s*B:\s*(.*)$", sa, re.S)
                pa, pb = (m1.group(1), m1.group(2)) if m1 else (sa, "")
                m2 = re.match(r"^\s*A:\s*(.*?)\s*↔\s*B:\s*(.*)$", sae, re.S)
                pae, pbe = (m2.group(1), m2.group(2)) if m2 else (sae, "")
            details.append({
                "start_point": pa, "start_point_en": pae,
                "end_point": pb, "end_point_en": pbe,
                "bandwidth": row.get("bandwidth") or "", "bandwidth_en": row.get("bandwidth_en") or "",
                "months": row.get("months") or "",
                "site_address": row.get("site_address") or "",
                "site_address_en": row.get("site_address_en") or "",
                "item_name": row.get("item_name") or "",
                "item_name_en": row.get("item_name_en") or "",
                "unit": row.get("unit") or "",
                "unit_en": row.get("unit_en") or "",
                "qty_channel": row.get("qty_channel") or 0,
                "unit_price": format_money(row.get("unit_price")),
                "amount": format_money(row.get("amount")),
                "note": row.get("note") or "",
                "note_en": row.get("note_en") or "",
            })

        summary = {
            "months": max([int(r.get("months") or 0) for r in items] or [0]) or "",
            "subtotal": format_money(subtotal),
            "vat": format_money(vat),
            "total": format_money(subtotal + vat),
        }
        return details, summary

    install_items, install_summary = build_section("install")
    monthly_items, monthly_summary = build_section("monthly")
    prepaid_items, prepaid_summary = build_section("prepaid")

    signed = contract.get("signed_date")
    if signed:
        sign_day = signed.strftime("%d")
        sign_month = signed.strftime("%m")
        sign_year = signed.strftime("%Y")
    else:
        sign_day = sign_month = sign_year = ""

    is_appendix = bool(contract.get("parent_contract_id"))
    lang = contract.get("template_lang") or "bilingual"

    if is_appendix:
        tpl_path = APPENDIX_TEMPLATES["bilingual"]
    else:
        tpl_path = CONTRACT_TEMPLATES.get(
            lang, CONTRACT_TEMPLATES["bilingual"]
        )
        if lang == "vi" and not os.path.isfile(tpl_path):
            tpl_path = CONTRACT_TEMPLATES["bilingual"]

    if not os.path.isfile(tpl_path):
        return "Không tìm thấy file mẫu Word: " + tpl_path, 500

    # Ngữ cảnh chung cho mẫu hợp đồng và phụ lục.
    context = {
        "contract_no": contract.get("contract_no") or "",
        "addendum_no": (
            contract.get("addendum_no")
            or contract.get("contract_no")
            or ""
        ),
        "parent_contract_no": parent_no or "",
        "party_a": party_a,
        "install": {
            "contact_name": contract.get("install_contact_name") or "",
            "address": contract.get("install_address") or "",
            "address_en": contract.get("install_address_en") or "",
            "phone": contract.get("install_contact_phone") or "",
            "email": contract.get("install_contact_email") or "",
        },
        "sign_day": sign_day,
        "sign_month": sign_month,
        "sign_year": sign_year,
        "sign_place": "TP. Hồ Chí Minh",
        "prepaid_months": contract.get("prepaid_months") or "",
    }

    if is_appendix:
        context.update({
            "install": {
                "contact_name": contract.get("install_contact_name") or "",
                "address": contract.get("install_address") or "",
                "address_en": contract.get("install_address_en") or "",
                "phone": contract.get("install_contact_phone") or "",
                "email": contract.get("install_contact_email") or "",
            },
            "install_items": install_items,
            "install_items_subtotal": install_summary["subtotal"],
            "install_items_vat": install_summary["vat"],
            "install_items_total": install_summary["total"],
            "monthly_items": monthly_items,
            "monthly_items_subtotal": monthly_summary["subtotal"],
            "monthly_items_vat": monthly_summary["vat"],
            "monthly_items_total": monthly_summary["total"],
            "prepaid_items": prepaid_items,
            "prepaid_items_subtotal": prepaid_summary["subtotal"],
            "prepaid_items_vat": prepaid_summary["vat"],
            "prepaid_items_total": prepaid_summary["total"],
            "equipment": [
                {
                    "device_name": item.get("device_name") or "",
                    "device_name_en": item.get("device_name_en") or "",
                    "description": item.get("description") or "",
                    "description_en": item.get("description_en") or "",
                    "unit": item.get("unit") or "",
                    "unit_en": item.get("unit_en") or "",
                    "qty": item.get("qty") or 0,
                    "note": item.get("note") or "",
                    "note_en": item.get("note_en") or "",
                }
                for item in equipment
            ],
        })

    try:
        doc = DocxTemplate(tpl_path)

        # DEBUG: liet ke cac bien DocxTemplate nhan dien trong file mau
        try:
            template_vars = sorted(doc.get_undeclared_template_variables())
            app.logger.warning(
                "[WORD DEBUG] template_vars=%s", template_vars
            )
        except Exception:
            app.logger.exception(
                "[WORD DEBUG] Khong doc duoc danh sach bien template"
            )

        app.logger.warning(
            "[WORD CONTEXT DEBUG] type=%s | keys=%s | contract_no=%r | "
            "party_a_type=%s | org_name=%r",
            type(context).__name__,
            sorted(context.keys()),
            context.get("contract_no"),
            type(context.get("party_a")).__name__,
            context.get("party_a", {}).get("org_name")
                if isinstance(context.get("party_a"), dict) else None
        )
        app.logger.warning(
            "[APPENDIX DATA DEBUG] "
            "install=%s/%s | monthly=%s/%s | prepaid=%s/%s | equipment=%s",
            type(context.get("install_items")).__name__,
            len(context.get("install_items") or []),
            type(context.get("monthly_items")).__name__,
            len(context.get("monthly_items") or []),
            type(context.get("prepaid_items")).__name__,
            len(context.get("prepaid_items") or []),
            len(context.get("equipment") or []),
        )
        if not is_appendix:
            doc.render(context, autoescape=True)
        if is_appendix:
            try:
                test_doc = DocxTemplate(tpl_path)
                test_doc.render(context, autoescape=True)
                test_rendered = test_doc.get_docx()
                test_text = "\n".join(
                    cell.text
                    for table in test_rendered.tables
                    for row in table.rows
                    for cell in row.cells
                )
                app.logger.warning(
                    "[APPENDIX SECOND RENDER TEST] "
                    "install_loop=%s | monthly_loop=%s | "
                    "prepaid_loop=%s | equipment_loop=%s | "
                    "install_data=%s | prepaid_data=%s",
                    "{%tr for item in install_items %}" in test_text,
                    "{%tr for item in monthly_items %}" in test_text,
                    "{%tr for item in prepaid_items %}" in test_text,
                    "{%tr for eq in equipment %}" in test_text,
                    "install" in test_text,
                    "prepaid" in test_text,
                )
            except Exception:
                app.logger.exception(
                    "[APPENDIX SECOND RENDER TEST] Failed"
                )
        # DEBUG: kiem tra ket qua ngay sau doc.render()
        try:
            rendered = doc.get_docx()
            check_text = []

            for table in rendered.tables:
                for row in table.rows:
                    for cell in row.cells:
                        check_text.append(cell.text)

            rendered_check = "\n".join(check_text)

            app.logger.warning(
                "[APPENDIX POST RENDER] "
                "install_loop=%s | monthly_loop=%s | "
                "prepaid_loop=%s | equipment_loop=%s | "
                "item_placeholder=%s",
                "{%tr for item in install_items %}" in rendered_check,
                "{%tr for item in monthly_items %}" in rendered_check,
                "{%tr for item in prepaid_items %}" in rendered_check,
                "{%tr for eq in equipment %}" in rendered_check,
                "{{ item." in rendered_check
            )
        except Exception:
            app.logger.exception("[APPENDIX POST RENDER] Debug failed")

        # FALLBACK: render cac Jinja placeholder con sot trong tung Word run
        try:
            from jinja2 import Environment

            fallback_env = Environment(autoescape=True)
            word_doc_fallback = doc.get_docx()
            def fallback_render_paragraph(paragraph):
                import re
                runs = list(paragraph.runs)
                if not runs:
                    return
                while True:
                    run_texts = [run.text or "" for run in runs]
                    full_text = "".join(run_texts)
                    match = re.search(r"\{\{.*?\}\}", full_text, flags=re.S)
                    if not match:
                       break
                    start, end = match.span()
                    token = match.group(0)
                    replacement = str(fallback_env.from_string(token).render(context))
                    offsets = []
                    current = 0
                    for run in runs:
                        run_start = current
                        run_end = current + len(run.text or "")
                        offsets.append((run_start, run_end))
                        current = run_end
                    first_idx = next(
                        i for i, (a, b) in enumerate(offsets)
                        if b > start and a < end
                    )
                    last_idx = next(
                        i for i in range(len(offsets) - 1, -1, -1)
                        if offsets[i][0] < end and offsets[i][1] > start
                    )
                    first_start = offsets[first_idx][0]
                    last_start = offsets[last_idx][0]
                    if first_idx == last_idx:
                        run = runs[first_idx]
                        text = run.text or ""
                        local_start = start - first_start
                        local_end = end - first_start
                        run.text = (text[:local_start] + replacement + text[local_end:])
                    else:
                        first_run = runs[first_idx]
                        last_run = runs[last_idx]
                        first_text = first_run.text or ""
                        last_text = last_run.text or ""
                        first_run.text = (first_text[:start - first_start] + replacement)
                        for i in range(first_idx + 1, last_idx):
                            runs[i].text = ""
                        last_run.text = last_text[end - last_start:]
            def fallback_render_table(table):
                for row in table.rows:
                    for cell in row.cells:
                        for paragraph in cell.paragraphs:
                            fallback_render_paragraph(paragraph)
                        for nested_table in cell.tables:
                            fallback_render_table(nested_table)

            for paragraph in word_doc_fallback.paragraphs:
                fallback_render_paragraph(paragraph)

            for table_index, table in enumerate(word_doc_fallback.tables):
                # Giữ nguyên placeholder dòng mẫu của 4 bảng phụ lục.
                # Các dòng này sẽ được nhân bản và điền dữ liệu ở bước sau.
                if is_appendix and 1 <= table_index <= 4:
                    continue
                fallback_render_table(table)

            for section in word_doc_fallback.sections:
                for container in (
                    section.header,
                    section.footer,
                    section.first_page_header,
                    section.first_page_footer,
                    section.even_page_header,
                    section.even_page_footer,
                ):
                    for paragraph in container.paragraphs:
                        fallback_render_paragraph(paragraph)
                    for table in container.tables:
                        fallback_render_table(table)

            app.logger.warning(
                "[WORD FALLBACK] Da xu ly cac placeholder con sot."
            )
        except Exception:
            app.logger.exception("[WORD FALLBACK] Loi render du phong")


        # DEBUG: kiem tra ket qua render hop dong
        try:
            rendered_doc = doc.get_docx()
            debug_parts = []

            def scan_debug_table(table):
                for row in table.rows:
                    for cell in row.cells:
                        debug_parts.extend(
                            para.text for para in cell.paragraphs
                        )
                        for nested_table in cell.tables:
                            scan_debug_table(nested_table)

            debug_parts.extend(
                para.text for para in rendered_doc.paragraphs
            )

            for table in rendered_doc.tables:
                scan_debug_table(table)

            rendered_text = "\n".join(debug_parts)

            app.logger.warning(
                "[WORD DEBUG] template=%s | contract_id=%s | contract_no=%s",
                tpl_path, cid, contract.get("contract_no")
            )
            app.logger.warning(
                "[WORD DEBUG] org_name=%r | org_name_en=%r",
                party_a.get("org_name"), party_a.get("org_name_en")
            )
            app.logger.warning(
                "[WORD DEBUG] contract_no_tag=%s | party_a_tag=%s",
                "{{ contract_no }}" in rendered_text,
                "{{ party_a.org_name }}" in rendered_text
            )
            app.logger.warning(
                "[WORD DEBUG] rendered_org_name_present=%s",
                (party_a.get("org_name") or "") in rendered_text
            )
        except Exception:
            app.logger.exception("[WORD DEBUG] Khong the kiem tra ket qua render")

        # Nhân bản và điền dữ liệu các bảng phụ lục song ngữ.
        # Chỉ áp dụng cho phụ lục, không ảnh hưởng mẫu hợp đồng chính.
        if is_appendix:
            appendix_doc = word_doc_fallback
            appendix_tables = appendix_doc.tables

            def bilingual_value(vn, en):
                vn = str(vn or "").strip()
                en = str(en or "").strip()
                return "\n".join(value for value in (vn, en) if value)

            # Bảng 1: Phí lắp đặt.
            install_rows = []
            for item in context.get("install_items", []):
                amount = item.get("amount", "")
                note = bilingual_value(item.get("note"), item.get("note_en"))
                install_rows.append({
                    "item_name_bi": bilingual_value(
                        item.get("item_name"), item.get("item_name_en")
                    ),
                    "unit_bi": bilingual_value(
                        item.get("unit"), item.get("unit_en")
                    ),
                    "qty_channel": item.get("qty_channel", ""),
                    "unit_price": item.get("unit_price", ""),
                    "amount": amount,
                    "amount_copy": amount,
                    "note_bi": note,
                    "note_copy": note,
                })

            _fill_table_data_row(
                appendix_tables[1],
                install_rows,
                [
                    "item_name_bi", "unit_bi", "qty_channel",
                    "unit_price", "amount", "amount_copy",
                    "note_bi", "note_copy"
                ],
                start_row=1,
                summary=install_summary,
                summary_col=6
            )

            # Bảng 2: Phí dịch vụ hàng tháng.
            monthly_rows = []
            for item in context.get("monthly_items", []):
                monthly_rows.append({
                    "site_address_bi": bilingual_value(
                        item.get("site_address"), item.get("site_address_en")
                    ),
                    "item_name_bi": bilingual_value(
                        item.get("item_name"), item.get("item_name_en")
                    ),
                    "qty_channel": item.get("qty_channel", ""),
                    "unit_price": item.get("unit_price", ""),
                    "amount": item.get("amount", ""),
                    "note_bi": bilingual_value(
                        item.get("note"), item.get("note_en")
                    ),
                })

            _fill_table_data_row(
                appendix_tables[2],
                monthly_rows,
                [
                    "site_address_bi", "item_name_bi", "qty_channel",
                    "unit_price", "amount", "note_bi"
                ],
                start_row=1,
                summary=monthly_summary,
                summary_col=5
            )

            # Bảng 3: Phí trả trước.
            prepaid_rows = []
            for item in context.get("prepaid_items", []):
                prepaid_rows.append({
                    "site_address_bi": bilingual_value(
                        item.get("site_address"), item.get("site_address_en")
                    ),
                    "item_name_bi": bilingual_value(
                        item.get("item_name"), item.get("item_name_en")
                    ),
                    "qty_channel": item.get("qty_channel", ""),
                    "unit_price": item.get("unit_price", ""),
                    "amount": item.get("amount", ""),
                    "note_bi": bilingual_value(
                        item.get("note"), item.get("note_en")
                    ),
                })

            _fill_table_data_row(
                appendix_tables[3],
                prepaid_rows,
                [
                    "site_address_bi", "item_name_bi", "qty_channel",
                    "unit_price", "amount", "note_bi"
                ],
                start_row=1,
                summary=prepaid_summary,
                summary_col=5
            )

            # Bảng 4: Danh mục thiết bị.
            equipment_rows = []
            for item in context.get("equipment", []):
                equipment_rows.append({
                    "device_name_bi": bilingual_value(
                        item.get("device_name"), item.get("device_name_en")
                    ),
                    "description_bi": bilingual_value(
                        item.get("description"), item.get("description_en")
                    ),
                    "unit_bi": bilingual_value(
                        item.get("unit"), item.get("unit_en")
                    ),
                    "qty": item.get("qty", ""),
                    "note_bi": bilingual_value(
                        item.get("note"), item.get("note_en")
                    ),
                })

            _fill_table_data_row(
                appendix_tables[4],
                equipment_rows,
                [
                    "device_name_bi", "description_bi",
                    "unit_bi", "qty", "note_bi"
                ],
                start_row=1
            )

            app.logger.warning(
                "[APPENDIX TABLE CLONE] "
                "install=%s | monthly=%s | prepaid=%s | equipment=%s",
                len(install_rows), len(monthly_rows),
                len(prepaid_rows), len(equipment_rows)
            )

        buffer = io.BytesIO()
        word_doc_fallback.save(buffer)
        buffer.seek(0)

        # DEBUG: kiem tra truc tiep DOCX sau khi save
        try:
            from zipfile import ZipFile
            with ZipFile(buffer) as z:
                xml = z.read("word/document.xml").decode("utf-8")
            app.logger.warning(
                "[WORD SAVE DEBUG] contract_no_present=%s | "
                "contract_no_tag=%s | org_name_present=%s | "
                "org_name_tag=%s",
                (contract.get("contract_no") or "") in xml,
                "{{ contract_no }}" in xml,
                (party_a.get("org_name") or "") in xml,
                "{{ party_a.org_name }}" in xml
            )
        except Exception:
            app.logger.exception("[WORD SAVE DEBUG] Loi kiem tra DOCX")

        buffer.seek(0)

        if is_appendix:
            filename = f"PL_{context['addendum_no']}.docx"
        else:
            filename = (
                contract.get("contract_no") or f"HD-{cid}"
            ) + ".docx"

        return send_file(
            buffer,
            as_attachment=True,
            download_name=filename,
            mimetype=(
                "application/vnd.openxmlformats-officedocument."
                "wordprocessingml.document"
            ),
        )

    except Exception as e:
        app.logger.exception("Lỗi xuất Word hợp đồng/phụ lục ID=%s", cid)
        return "Lỗi xuất file Word: " + str(e), 500


# ── API: CRM WORK ORDERS ──────────────────────────────

TECH_ASSIGN_ROLES = ['admin', 'director', 'team_leader', 'coordinator']

@app.route("/crm/api/work-orders", methods=["POST"])
def api_add_crm_wo():
    if not logged_in(): return jsonify({"ok":False}), 401
    d = request.json
    try:
        # Sale (va Quan ly Kinh doanh) khong duoc tu gan KTV/Truong nhom KT khi
        # tao WO - chi cac vai tro quan ly ky thuat moi duoc gan, va viec gan se
        # thuc hien rieng ben WO ky thuat (xem TECH_ASSIGN_ROLES / assign API).
        role = get_role()
        technician_user_id = d.get("technician_user_id") or None
        team_leader_user_id = d.get("team_leader_user_id") or None
        if role not in TECH_ASSIGN_ROLES:
            technician_user_id = None
            team_leader_user_id = None

        # hotfix69: Account bat buoc khi Kinh doanh tao WO, theo quy
        # uoc <ma_tinh>_<ma_dich_vu>_<ten_account> (vd hcm_ll_congty). Ma
        # tinh lay theo Tinh/TP cua Diem lap dat (site) da chon, ma dich vu
        # lay theo cot "Ma" cua Loai dich vu da chon (crm_service_groups.
        # code), con "ten_account" la phan Sales tu go (duoc chuan hoa qua
        # normalize_account_part()). Neu thieu bat ky phan nao - CHAN khong
        # cho tao WO va bao loi ro ly do (quyet dinh cua anh Joshua: "Chặn
        # tạo WO, báo lỗi yêu cầu cấu hình mã trước").
        #
        # hotfix79: "Khao sat" (Loai dich vu co crm_service_groups.code ==
        # "khaosat", da tao san tu hotfix75) la yeu cau khao sat TRUOC khi
        # khach ky Hop dong - theo yeu cau anh Joshua, KHONG bat buoc
        # Account/ma tinh/ma dich vu/Hop dong cho truong hop nay nua. Cac
        # Loai dich vu khac (Trien khai) van giu nguyen toan bo rang buoc
        # cu, CONG THEM: bat buoc chon dung 1 Hop dong dang 'active' (da
        # ky) cua chinh khach hang dang tao WO.
        c = get_db()
        cur0 = c.cursor(dictionary=True)
        site_id = d.get("site_id") or None
        if not site_id:
            cur0.close(); c.close()
            return jsonify({"ok":False,"error":"Vui lòng chọn Điểm lắp đặt"})
        cur0.execute("SELECT province FROM customer_sites WHERE id=%s", (site_id,))
        site_row = cur0.fetchone()
        site_province = (site_row or {}).get("province") or ""
        svc_type_name = (d.get("service_type") or "").strip()
        if not svc_type_name:
            cur0.close(); c.close()
            return jsonify({"ok":False,"error":"Vui lòng chọn Loại dịch vụ"})
        cur0.execute("SELECT code FROM crm_service_groups WHERE name=%s AND active=1", (svc_type_name,))
        svc_row = cur0.fetchone()
        service_code = ((svc_row or {}).get("code") or "").strip().lower()
        is_survey = (service_code == "khaosat")

        if is_survey:
            contract_id = None
            account_name = ""
            account_code = None
        else:
            if not site_province:
                cur0.close(); c.close()
                return jsonify({"ok":False,"error":"Điểm lắp đặt đã chọn chưa có Tỉnh/TP — vui lòng bổ sung Tỉnh/TP cho điểm lắp đặt này trước"})
            cur0.execute("SELECT code FROM crm_province_codes WHERE province_name=%s", (site_province,))
            pc_row = cur0.fetchone()
            province_code = ((pc_row or {}).get("code") or "").strip().lower()
            if not province_code:
                cur0.close(); c.close()
                return jsonify({"ok":False,"error":f'Tỉnh "{site_province}" chưa được cấu hình mã — vào Cài đặt chung > Mã tỉnh/thành để cấu hình trước'})
            if not service_code:
                cur0.close(); c.close()
                return jsonify({"ok":False,"error":f'Loại dịch vụ "{svc_type_name}" chưa được cấu hình Mã — vào Cài đặt > Nhóm dịch vụ để cấu hình trước'})
            account_name = normalize_account_part(d.get("account_name",""))
            if not account_name:
                cur0.close(); c.close()
                return jsonify({"ok":False,"error":"Vui lòng nhập Tên account (phần Sales tự đặt, ví dụ: congty)"})
            account_code = f"{province_code}_{service_code}_{account_name}"
            contract_id = d.get("contract_id") or None
            if not contract_id:
                cur0.close(); c.close()
                return jsonify({"ok":False,"error":"WO Triển khai bắt buộc chọn Hợp đồng đã ký của khách hàng này"})
            cur0.execute("SELECT id FROM contracts WHERE id=%s AND customer_id=%s AND status='active'",
                (contract_id, d.get("customer_id")))
            if not cur0.fetchone():
                cur0.close(); c.close()
                return jsonify({"ok":False,"error":"Hợp đồng đã chọn không hợp lệ hoặc chưa ở trạng thái Đã ký/Hiệu lực cho khách hàng này"})
        # 12/2026: WO trien khai dich vu - Kinh doanh khai bao luon ma thue bao (trong = he thong cap), dong dich vu
        # trong hop dong va chon dich vu Co / Khong co thiet bi lap dat (Ky thuat nghiem thu theo dung khai bao nay).
        sub_in = None
        if not is_survey:
            subscriber_wo_prepare(cur0)   # tao cot / bang truoc khi ghi (DDL tu commit)
            he = str(d.get("has_equipment", "")).strip().lower()
            if he not in ("0", "1", "true", "false"):
                cur0.close(); c.close()
                return jsonify({"ok":False,"error":"Chọn dịch vụ Có thiết bị lắp đặt hay Không có thiết bị (chỉ đấu nối)"})
            if "sub_can" in globals() and not sub_can("sub_create"):
                cur0.close(); c.close()
                return jsonify({"ok":False,"error":"Không có quyền khai báo mã thuê bao (Cấu hình chung › Phân quyền) — nhờ Kinh doanh tạo WO"})
            _code = (d.get("sub_code") or "").strip()
            if _code:
                _err = subscriber_check_code(cur0, _code)
                if _err:
                    cur0.close(); c.close()
                    return jsonify({"ok":False,"error":_err})
            sub_in = {"code": _code, "has_eq": 1 if he in ("1", "true") else 0}
        cur0.close()

        wo_code = gen_code("WO", "crm_work_orders", "wo_code")
        cur = c.cursor()
        cur.execute("""INSERT INTO crm_work_orders
            (wo_code,customer_id,site_id,contract_id,quotation_id,service_type,service_detail,
            install_address,sla_level,sla_deadline,status,priority,
            sales_user_id,technician_user_id,team_leader_user_id,notes,
            account_name,account_code,created_by,approved_by,approved_at)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'approved',%s,%s,%s,%s,%s,%s,%s,%s,%s,NOW())""",
            (wo_code, d["customer_id"], site_id, contract_id,
             d.get("quotation_id") or None, d.get("service_type",""),
             d.get("service_detail",""), d.get("install_address",""),
             d.get("sla_level","standard"), d.get("sla_deadline") or None,
             d.get("priority","normal"), d.get("sales_user_id") or None,
             technician_user_id, team_leader_user_id,
             d.get("notes",""), account_name, account_code, session["user_id"], session["user_id"]))
        # 12/2026: bo buoc duyet WO kinh doanh - tao xong la "Cho bat dau" (status approved), bam Bat dau de thuc hien.
        crm_wo_id = cur.lastrowid
        if d.get("quote_item_id") and "endpoints_ensure" in globals() and endpoints_ensure():
            cur.execute("UPDATE crm_work_orders SET quote_item_id=%s WHERE id=%s", (int(d["quote_item_id"]), crm_wo_id))
        if d.get("quote_component_id") and "combo_ensure" in globals() and combo_ensure():
            cur.execute("UPDATE crm_work_orders SET quote_component_id=%s WHERE id=%s", (int(d["quote_component_id"]), crm_wo_id))

        # Tu dong tao WO ky thuat lien ket, CHUA gan KTV - de Truong nhom/Dieu
        # phoi KT gan sau ben phan he Ky thuat.
        try:
            cur2 = c.cursor(dictionary=True)
            cur2.execute("SELECT name, address FROM customers WHERE id=%s", (d["customer_id"],))
            cust = cur2.fetchone() or {}
            cur2.execute("SELECT phone FROM contacts WHERE customer_id=%s AND is_primary=1 LIMIT 1", (d["customer_id"],))
            contact = cur2.fetchone() or {}
            svc_type_name = d.get("service_type","")
            # 12/2026: loai WO ky thuat lay CO DINH theo nhom dich vu (lwt/tech/wo_flow.py) - truoc day
            # do name LIKE, khong thay thi lay loai DAU TIEN -> WO ky thuat lech loai dich vu voi WO kinh doanh.
            _stid = tech_service_type_for(cur2, svc_type_name)
            st = {"id": _stid} if _stid else None
            if st:
                tech_wo_code = gen_doc_no("WO")
                # hotfix91: Ghi chu cua WO Ky thuat tu dong tao gio la DUNG
                # nguyen noi dung chinh cua WO Kinh doanh (uu tien Ghi chu,
                # neu rong thi lay Mo ta yeu cau) - KHONG con tien to "Tu
                # dong tao tu WO kinh doanh..."/"Ghi chú từ WO Kinh doanh:"
                # nua (thong tin WO Kinh doanh lien ket da hien rieng o muc
                # "WO kinh doanh liên kết" tren trang chi tiet). Neu WO Kinh
                # doanh khong co gi ca thi Ghi chu WO Ky thuat de trong luon.
                tech_notes91 = (d.get("notes") or "").strip()
                if not tech_notes91:
                    tech_notes91 = (d.get("service_detail") or "").strip()
                # KTV chi gan duoc khi nguoi tao la quan ly ky thuat (TECH_ASSIGN_ROLES) - Kinh doanh
                # tao WO thi WO ky thuat de trong KTV, Truong nhom / Dieu phoi KT gan sau.
                cur2.execute("""INSERT INTO work_orders
                    (wo_code,service_type_id,customer_name,customer_phone,address,technician_user_id,notes,crm_wo_id)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (tech_wo_code, st["id"], cust.get("name",""), contact.get("phone",""),
                     d.get("install_address","") or cust.get("address",""),
                     technician_user_id, tech_notes91, crm_wo_id))
            cur2.close()
        except Exception as _e:
            app.logger.warning("Tao WO ky thuat tu WO kinh doanh %s loi: %s", crm_wo_id, _e)  # khong lam hong WO kinh doanh

        sub_code_new = None
        if sub_in:
            cd = c.cursor(dictionary=True)
            cd.execute("UPDATE crm_work_orders SET has_equipment=%s WHERE id=%s", (sub_in["has_eq"], crm_wo_id))
            sub_code_new, _err = subscriber_declare_for_crm_wo(cd, {"id": crm_wo_id, "customer_id": d["customer_id"], "contract_id": contract_id,
                "service_type": d.get("service_type", ""), "wo_code": wo_code, "wms_wo_id": None}, sub_in["code"], d, session["user_id"])
            cd.close()
            if _err:
                c.rollback(); cur.close(); c.close()
                return jsonify({"ok":False,"error":_err})

        c.commit(); cur.close(); c.close()
        log_action(f"Add CRM WO {wo_code}" + (f" · thuê bao {sub_code_new}" if sub_code_new else ""), "crm_work_orders")
        return jsonify({"ok":True, "wo_code":wo_code, "id":crm_wo_id, "sub_code": sub_code_new})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/crm/api/work-orders/<int:wid>/approve", methods=["POST"])
def api_approve_wo(wid):
    if not logged_in(): return jsonify({"ok":False}), 401
    if get_role() not in CRM_MANAGER_ROLES:
        return jsonify({"ok":False,"error":"Chỉ Quản lý (Admin/Trưởng nhóm) mới được phê duyệt WO"}), 403
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("SELECT wo_code, sales_user_id FROM crm_work_orders WHERE id=%s", (wid,))
        wrow = cur.fetchone()
        cur.execute("""UPDATE crm_work_orders SET status='approved',
            approved_by=%s, approved_at=NOW() WHERE id=%s""",
            (session["user_id"], wid))
        c.commit(); cur.close(); c.close()
        # hotfix80: bao cho Kinh doanh phu trach biet WO vua duoc duyet.
        if wrow and wrow[1]:
            notify(wrow[1], "crm_wo_approved", f"WO {wrow[0]} đã được phê duyệt",
                "Bấm để xem chi tiết WO", f"/crm/work-orders/{wid}")
        log_action(f"Approve WO {wid}", "crm_work_orders", wid)
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/crm/api/work-orders/<int:wid>/status", methods=["PUT"])
def api_update_wo_status(wid):
    if not logged_in(): return jsonify({"ok":False}), 401
    status = request.json.get("status","")
    valid = ["approved","in_progress","completed","cancelled"]   # 12/2026: khong con Nhap / Cho duyet
    if status not in valid: return jsonify({"ok":False,"error":"Trạng thái không hợp lệ"})
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("SELECT wo_code, sales_user_id FROM crm_work_orders WHERE id=%s", (wid,))
        wrow = cur.fetchone()
        if status == "completed":
            # Chi Sales phu trach (hoac Quan ly Kinh doanh/Admin) moi duoc
            # hoan thanh WO kinh doanh - khong cho user khac hoan thanh ho.
            if not (is_super() or get_role() in ['team_leader','sales_manager']
                    or (wrow and session.get("user_id") == wrow["sales_user_id"])):
                cur.close(); c.close()
                return jsonify({"ok":False,"error":"Chỉ Sales phụ trách (hoặc Quản lý Kinh doanh/Admin) mới được hoàn thành WO này"}), 403
        cur2 = c.cursor()
        extra = ", completed_at=NOW()" if status == "completed" else ""
        cur2.execute(f"UPDATE crm_work_orders SET status=%s{extra} WHERE id=%s", (status, wid))
        c.commit(); cur.close(); cur2.close(); c.close()
        # hotfix80: bao thay doi trang thai WO kinh doanh.
        if wrow:
            if status == "pending_approval":
                notify_roles(CRM_MANAGER_ROLES, "crm_wo_pending", f"WO {wrow['wo_code']} chờ duyệt",
                    "Bấm để xem chi tiết và duyệt WO", f"/crm/work-orders/{wid}")
            elif wrow["sales_user_id"] and session.get("user_id") != wrow["sales_user_id"]:
                notify(wrow["sales_user_id"], "crm_wo_status", f"WO {wrow['wo_code']} đổi trạng thái: {status}",
                    "Bấm để xem chi tiết WO", f"/crm/work-orders/{wid}")
        log_action(f"WO {wid} → {status}", "crm_work_orders", wid)
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/crm/api/work-orders/<int:wid>/cancel", methods=["POST"])
def api_cancel_crm_wo(wid):
    if not logged_in(): return jsonify({"ok":False}), 401
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    d = request.json or {}
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("SELECT status FROM crm_work_orders WHERE id=%s", (wid,))
        row = cur.fetchone()
        if not row:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Không tìm thấy WO"})
        if row["status"] in ("completed", "cancelled"):
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"WO đã Hoàn thành/Hủy, không thể hủy nữa"})
        cur2 = c.cursor()
        cur2.execute("UPDATE crm_work_orders SET status='cancelled', cancel_reason=%s WHERE id=%s",
            (d.get("reason",""), wid))
        c.commit(); cur.close(); cur2.close(); c.close()
        log_action(f"Cancel CRM WO {wid}: {d.get('reason','')}", "crm_work_orders", wid)
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

# ── API: TICKETS ──────────────────────────────────────

@app.route("/ticket/api/tickets", methods=["POST"])
def api_add_ticket():
    if not logged_in(): return jsonify({"ok":False}), 401
    if not has_module('ticket'): return jsonify({"ok":False,"error":"Không có quyền module Chăm sóc khách hàng"}), 403
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    if not cskh_can("ticket_create"): return jsonify({"ok":False,"error":"Không có quyền tạo ticket (Cấu hình chung › Phân quyền)"}), 403
    d = request.json
    try:
        ticket_no = gen_code("TK", "tickets", "ticket_no")
        priority = d.get("priority","P3")
        c = get_db(); cur = c.cursor(dictionary=True)
        # Tính SLA deadline
        cur.execute("SELECT response_hours, resolve_hours FROM sla_rules WHERE priority=%s", (priority,))
        sla = cur.fetchone()
        import datetime as dt
        now = dt.datetime.now()
        sla_response_due = None
        sla_resolve_due = None
        if sla and sla["response_hours"] > 0:
            sla_response_due = (now + dt.timedelta(hours=float(sla["response_hours"]))).strftime("%Y-%m-%d %H:%M:%S")
        if sla and sla["resolve_hours"] > 0:
            sla_resolve_due = (now + dt.timedelta(hours=float(sla["resolve_hours"]))).strftime("%Y-%m-%d %H:%M:%S")
        cur2 = c.cursor()
        cur2.execute("""INSERT INTO tickets
            (ticket_no,customer_id,contract_id,title,description,channel,priority,
            category,serial_item_id,sla_response_due,sla_resolve_due,notes,created_by)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (ticket_no, d["customer_id"], d.get("contract_id") or None,
             d["title"], d.get("description",""),
             d.get("channel","portal"), priority,
             d.get("category",""), d.get("serial_item_id") or None,
             sla_response_due, sla_resolve_due,
             d.get("notes",""), session["user_id"]))
        tid = cur2.lastrowid
        # Ghi log
        cur2.execute("""INSERT INTO ticket_logs (ticket_id,action_type,content,new_status,created_by)
            VALUES (%s,'created',%s,'open',%s)""",
            (tid, f"Ticket được tạo qua kênh {d.get('channel','portal')}", session["user_id"]))
        c.commit(); cur.close(); cur2.close(); c.close()
        log_action(f"Create ticket {ticket_no}", "tickets", tid)
        return jsonify({"ok":True, "ticket_no":ticket_no, "id":tid})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/ticket/api/tickets/<int:tid>/assign", methods=["POST"])
def api_assign_ticket(tid):
    if not logged_in(): return jsonify({"ok":False}), 401
    if not has_module('ticket'): return jsonify({"ok":False,"error":"Không có quyền module Chăm sóc khách hàng"}), 403
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    if not cskh_can("ticket_assign"): return jsonify({"ok":False,"error":"Không có quyền phân công ticket (Cấu hình chung › Phân quyền)"}), 403
    d = request.json
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("SELECT status, ticket_no, title FROM tickets WHERE id=%s", (tid,))
        t = cur.fetchone()
        if not t: return jsonify({"ok":False,"error":"Không tìm thấy ticket"})
        cur2 = c.cursor()
        cur2.execute("""UPDATE tickets SET assigned_to=%s, assigned_by=%s,
            assigned_at=NOW(), status='assigned',
            first_response_at=COALESCE(first_response_at, NOW()) WHERE id=%s""",
            (d["user_id"], session["user_id"], tid))
        cur2.execute("""INSERT INTO ticket_logs (ticket_id,action_type,content,old_status,new_status,created_by)
            VALUES (%s,'assigned',%s,%s,'assigned',%s)""",
            (tid, d.get("note","Phân công xử lý"), t["status"], session["user_id"]))
        c.commit(); cur.close(); cur2.close(); c.close()
        # hotfix80: bao cho nguoi vua duoc phan cong xu ly ticket nay.
        notify(d["user_id"], "ticket_assigned", f"Bạn được phân công Ticket {t['ticket_no']}",
            t.get("title") or "", f"/ticket/{tid}")
        log_action(f"Assign ticket {tid}", "tickets", tid)
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/ticket/api/tickets/<int:tid>/log", methods=["POST"])
def api_add_ticket_log(tid):
    if not logged_in(): return jsonify({"ok":False}), 401
    if not has_module('ticket'): return jsonify({"ok":False,"error":"Không có quyền module Chăm sóc khách hàng"}), 403
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    if not cskh_can("ticket_process"): return jsonify({"ok":False,"error":"Không có quyền xử lý ticket (Cấu hình chung › Phân quyền)"}), 403
    d = request.json
    action = d.get("action_type","note")
    content = d.get("content","").strip()
    if not content: return jsonify({"ok":False,"error":"Thiếu nội dung"})
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("SELECT status, first_response_at FROM tickets WHERE id=%s", (tid,))
        t = cur.fetchone()
        if not t:
            cur.close(); c.close()
            return jsonify({"ok":False,"error":"Không tìm thấy ticket"})
        old_status = t["status"] if t else ""
        new_status = old_status
        extra_update = ""
        if action == "remote": new_status = "in_progress"
        elif action == "onsite": new_status = "in_progress"
        elif action == "resolved":
            new_status = "resolved"
            extra_update = ", resolved_at=NOW()"
        cur2 = c.cursor()
        if extra_update or new_status != old_status:
            cur2.execute(f"UPDATE tickets SET status=%s{extra_update} WHERE id=%s", (new_status, tid))
        if action == "resolved" and (d.get("root_cause") or d.get("resolution")):
            # Truoc day resolveTicket chi ghi vao log, khong luu vao ticket ->
            # khung "Nguyen nhan / Giai phap" o trang chi tiet luon trong.
            cur2.execute("UPDATE tickets SET root_cause=%s, resolution=%s WHERE id=%s",
                ((d.get("root_cause") or "").strip(), (d.get("resolution") or "").strip(), tid))
        # Check SLA breach
        cur.execute("SELECT sla_resolve_due FROM tickets WHERE id=%s", (tid,))
        tk = cur.fetchone()
        if tk and tk.get("sla_resolve_due"):
            import datetime as dt
            if dt.datetime.now() > tk["sla_resolve_due"] and new_status not in ["resolved","closed"]:
                cur2.execute("UPDATE tickets SET sla_resolve_breached=1 WHERE id=%s", (tid,))
        if action in ["remote","onsite","note"] and not t.get("first_response_at"):
            cur2.execute("UPDATE tickets SET first_response_at=NOW(), sla_response_breached=CASE WHEN sla_response_due < NOW() THEN 1 ELSE 0 END WHERE id=%s", (tid,))
        cur2.execute("""INSERT INTO ticket_logs (ticket_id,action_type,content,old_status,new_status,is_public,created_by)
            VALUES (%s,%s,%s,%s,%s,%s,%s)""",
            (tid, action, content, old_status, new_status,
             1 if d.get("is_public") else 0, session["user_id"]))
        c.commit(); cur.close(); cur2.close(); c.close()
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/ticket/api/tickets/<int:tid>/close", methods=["POST"])
def api_close_ticket(tid):
    if not logged_in(): return jsonify({"ok":False}), 401
    if not has_module('ticket'): return jsonify({"ok":False,"error":"Không có quyền module Chăm sóc khách hàng"}), 403
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    if not cskh_can("ticket_close"): return jsonify({"ok":False,"error":"Không có quyền đóng ticket (Cấu hình chung › Phân quyền)"}), 403
    d = request.json
    try:
        c = get_db(); cur = c.cursor()
        cur.execute("""UPDATE tickets SET status='closed', closed_at=NOW(),
            customer_confirmed=%s, csat_score=%s,
            root_cause=%s, resolution=%s WHERE id=%s""",
            (1 if d.get("customer_confirmed") else 0,
             d.get("csat_score") or None,
             d.get("root_cause",""), d.get("resolution",""), tid))
        cur.execute("""INSERT INTO ticket_logs (ticket_id,action_type,content,old_status,new_status,created_by)
            VALUES (%s,'closed',%s,'resolved','closed',%s)""",
            (tid, d.get("note","Đóng ticket — KH đã xác nhận"), session["user_id"]))
        c.commit(); cur.close(); c.close()
        log_action(f"Close ticket {tid}", "tickets", tid)
        return jsonify({"ok":True})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/ticket/api/tickets/<int:tid>/escalate", methods=["POST"])
def api_escalate_ticket(tid):
    if not logged_in(): return jsonify({"ok":False}), 401
    if not has_module('ticket'): return jsonify({"ok":False,"error":"Không có quyền module Chăm sóc khách hàng"}), 403
    if is_readonly(): return jsonify({"ok":False,"error":"Tài khoản chỉ xem"}), 403
    if not cskh_can("ticket_escalate"): return jsonify({"ok":False,"error":"Không có quyền leo thang ticket (Cấu hình chung › Phân quyền)"}), 403
    d = request.json
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("SELECT priority FROM tickets WHERE id=%s", (tid,))
        t = cur.fetchone()
        if not t: return jsonify({"ok":False,"error":"Không tìm thấy"})
        # Nâng priority lên 1 cấp
        escalate_map = {"P4":"P3","P3":"P2","P2":"P1","P1":"P1"}
        new_priority = escalate_map.get(t["priority"], t["priority"])
        cur2 = c.cursor()
        cur2.execute("UPDATE tickets SET priority=%s WHERE id=%s", (new_priority, tid))
        cur2.execute("""INSERT INTO ticket_logs (ticket_id,action_type,content,created_by)
            VALUES (%s,'escalated',%s,%s)""",
            (tid, d.get("reason", f"Leo thang từ {t['priority']} lên {new_priority}"),
             session["user_id"]))
        c.commit(); cur.close(); cur2.close(); c.close()
        log_action(f"Escalate ticket {tid} → {new_priority}", "tickets", tid)
        return jsonify({"ok":True, "new_priority":new_priority})
    except Exception as e: return jsonify({"ok":False,"error":str(e)})

@app.route("/crm/api/customers/search")
def api_search_customers():
    if not logged_in(): return jsonify([])
    q = request.args.get("q","")
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("SELECT id, code, name, status FROM customers WHERE name LIKE %s OR code LIKE %s LIMIT 15",
            (f"%{q}%", f"%{q}%"))
        rows = cur.fetchall(); cur.close(); c.close()
        return jsonify(rows)
    except: return jsonify([])

@app.route("/crm/api/customers/<int:cid>/sites")
def api_customer_sites(cid):
    if not logged_in(): return jsonify([])
    try:
        c = get_db(); cur = c.cursor(dictionary=True)
        cur.execute("SELECT id, site_code, site_name, address, province FROM customer_sites WHERE customer_id=%s ORDER BY site_code", (cid,))
        rows = cur.fetchall(); cur.close(); c.close()
        return jsonify(rows)
    except: return jsonify([])


# ── API cho app mobile (Android/iOS) - xem mobile_api.py va thu muc mobile/ ──
import mobile_api
mobile_api.init(app, globals())
from lwt.system import push_admin as sys_push_admin   # Cau hinh chung › Thong bao day (Firebase) (12/2026)
sys_push_admin.init(app, globals())

# Kiem ke & dieu chinh ton kho (phieu KK / ADJ) - xem stocktake.py
import stocktake
stocktake.init(app, globals())

# Ket noi MISA SME (ghep ma, tai khoan, xuat chung tu Excel) - xem misa.py
import misa
misa.init(app, globals())

# Gia von binh quan gia quyen (cuoi ky / tuc thoi) & loi nhuan gop - xem costing.py
import costing
costing.init(app, globals())

# Hop dong: tu dich Viet->Anh (tu dien + quy tac, tu hoc), ho so phap nhan KH, gia han
import contract_i18n
contract_i18n.init(app, globals())
import contract_ext
contract_ext.init(app, globals())
import service_endpoints
service_endpoints.init(app, globals())
import customer_ext
customer_ext.init(app, globals())
import draft_delete
draft_delete.init(app, globals())
import fx_bank
fx_bank.init(app, globals())
import site_config
site_config.init(app, globals())
import backup_mgr
backup_mgr.init(app, globals())
from lwt.system import branding   # giao dien & trang dang nhap (sau site_config)
branding.init(app, globals())
from lwt.system import session_policy   # thoi gian tu dang xuat (sau site_config)
session_policy.init(app, globals())
from lwt.system import permissions as sys_permissions   # phan quyen module / chuc nang CSKH (sau site_config)
sys_permissions.init(app, globals())
from lwt.wms import movement_drafts   # phieu nhap / xuat kho nhap: luu, mo lai, gui
movement_drafts.init(app, globals())
from lwt.wms import labels   # tem QR thiet bi co serial (/wms/labels, /wms/s/<serial>)
labels.init(app, globals())
import portal_ext
portal_ext.init(app, globals())
from lwt.portal import api as portal_api   # API cho app khach hang (customer-app/)
portal_api.init(app, globals())
import ticket_ext
ticket_ext.init(app, globals())
from lwt.crm import deployed as crm_deployed
crm_deployed.init(app, globals())
from lwt.crm import subscribers as crm_subscribers
crm_subscribers.init(app, globals())
from lwt.crm import billing as crm_billing
crm_billing.init(app, globals())
from lwt.crm import sales_kpi as crm_sales_kpi   # dashboard KD theo thang / quy / nam + chi tieu KPI (12/2026)
crm_sales_kpi.init(app, globals())
from lwt.tech import wo_flow as tech_wo_flow
tech_wo_flow.init(app, globals())
from lwt.wms import stock_requests as wms_stock_requests
wms_stock_requests.init(app, globals())
from lwt.system import worklist as sys_worklist   # viec cho xu ly: so dem tren menu + Trang chu (12/2026)
sys_worklist.init(app, globals())
from lwt.system import chat as sys_chat   # trao doi noi bo: nhan rieng, nhom (/chat) (12/2026)
sys_chat.init(app, globals())
import quote_combo
quote_combo.init(app, globals())

# Them cot/bang moi NGAY KHI KHOI DONG, truoc moi request: ALTER TABLE trong luc
# request dang giu khoa bang (metadata lock) se tu treo (loi 500 trang bao gia sau PR #33).
def _warm_templates():
    """Bien dich san cac trang lon luc khoi dong (Gunicorn preload -> cac worker dung chung ban da bien dich)."""
    if os.environ.get("WMS_WARM_TEMPLATES", "1") == "0":
        return
    for _t in ("main.html", "crm.html", "ticket.html"):
        try:
            _compiled_template(f"/opt/wms/{_t}")
        except Exception as e:
            app.logger.warning("Khoi dong: khong bien dich san duoc %s: %s", _t, e)

def _startup_schema():
    for fn in ("contract_ext_ensure", "endpoints_ensure", "ticket_ext_ensure", "combo_ensure", "fx_bank_ensure", "site_config_ensure", "portal_ensure", "portal_api_ensure", "movement_drafts_ensure", "wo_flow_ensure", "stock_requests_ensure", "chat_ensure", "subscribers_wo_ensure", "sales_kpi_ensure"):
        try:
            if fn in globals() and not globals()[fn]():
                app.logger.warning("Khoi dong: %s chua xong, se thu lai sau", fn)
        except Exception as e:
            app.logger.warning("Khoi dong: %s loi: %s", fn, e)
if os.environ.get("WMS_SKIP_STARTUP_SCHEMA") != "1":
    _startup_schema()
_warm_templates()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5005, debug=False)
