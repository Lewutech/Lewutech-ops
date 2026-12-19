# -*- coding: utf-8 -*-
"""Dich tu dong Viet -> Anh cho hop dong / phu luc song ngu (khong dung dich vu ngoai).

Thu tu: (1) bo nho dich tu hoc (crm_translation_memory - moi lan nguoi dung sua
tay ban tieng Anh roi luu hop dong, cap Viet/Anh duoc nho lai); (2) quy tac theo
loai noi dung: ten cong ty, dia chi, ho ten, chuc vu, ngan hang, chi nhanh, noi
cap DKDN/CCCD, don vi tinh; (3) tu dien thuat ngu vien thong cho ten dich vu,
thiet bi, ghi chu. Cau nao con tu tieng Viet khong dich duoc -> tra ve None
(de trong cho nguoi dung nhap, khong doan bua).
"""
import re
import unicodedata
from flask import request, jsonify

KINDS = ("site", "org_name", "person", "title", "address", "bank", "branch", "issue_place", "unit", "item", "note", "text")


# ── tien ich ─────────────────────────────────────────────────────────────
def nfc(s):
    return unicodedata.normalize("NFC", str(s or "")).strip()


def norm_key(s):
    return re.sub(r"\s+", " ", nfc(s).lower()).strip()


def strip_accents(s):
    s = nfc(s).replace("đ", "d").replace("Đ", "D")
    return "".join(ch for ch in unicodedata.normalize("NFD", s) if unicodedata.category(ch) != "Mn")


def plain(s):
    """khong dau, chu thuong, gon khoang trang - dung de nhan dien mau."""
    return re.sub(r"\s+", " ", strip_accents(s).lower()).strip()


def has_vn_marks(s):
    return strip_accents(s) != nfc(s)


def title_words(s):
    return " ".join(w[:1].upper() + w[1:].lower() if not re.match(r"^[\dA-Z]+$", w) or len(w) > 4 else w
                    for w in strip_accents(s).split())


def translit(s, upper=None):
    """Ten rieng: bo dau, giu kieu chu (IN HOA giu IN HOA, con lai Viet Hoa Dau Tu)."""
    s = nfc(s)
    if upper is None:
        upper = s == s.upper() and any(c.isalpha() for c in s)
    t = strip_accents(s)
    return t.upper() if upper else title_words(t)


# ── dia chi ──────────────────────────────────────────────────────────────
SPECIAL_PLACES = {
    "ho chi minh": "Ho Chi Minh City", "tp ho chi minh": "Ho Chi Minh City", "thanh pho ho chi minh": "Ho Chi Minh City",
    "tp.hcm": "Ho Chi Minh City", "tphcm": "Ho Chi Minh City", "tp hcm": "Ho Chi Minh City", "hcm": "Ho Chi Minh City",
    "tp. hcm": "Ho Chi Minh City", "tp. ho chi minh": "Ho Chi Minh City", "sai gon": "Sai Gon",
    "ha noi": "Ha Noi City", "thanh pho ha noi": "Ha Noi City", "tp ha noi": "Ha Noi City", "tp. ha noi": "Ha Noi City",
    "da nang": "Da Nang City", "thanh pho da nang": "Da Nang City", "hai phong": "Hai Phong City",
    "thanh pho hai phong": "Hai Phong City", "can tho": "Can Tho City", "thanh pho can tho": "Can Tho City",
    "hue": "Hue City", "thanh pho hue": "Hue City",
    "viet nam": "Vietnam", "vn": "Vietnam",
}
# (mau khong dau o dau doan, kieu: 'pre' = "Tu X", 'post' = "X Tu", 'num' = so -> "Tu N" / chu -> "X Tu")
ADDR_RULES = [
    (r"(khu cong nghiep|kcn)", "Industrial Park", "post"), (r"(cum cong nghiep|ccn)", "Industrial Cluster", "post"),
    (r"(khu che xuat|kcx)", "Export Processing Zone", "post"), (r"(khu do thi|kdt)", "Urban Area", "post"),
    (r"(khu dan cu|kdc)", "Residential Area", "post"), (r"(khu pho|kp)", "Quarter", "num"),
    (r"(toa nha|cao oc|building)", "Building", "post"), (r"(chung cu)", "Apartment Building", "post"),
    (r"(thanh pho|tp\.?)", "City", "post"), (r"(thi tran|tt\.?)", "Town", "post"), (r"(thi xa|tx\.?)", "Town", "post"),
    (r"(phuong|p\.)", "Ward", "num"), (r"(quan|q\.)", "District", "num"), (r"(huyen|h\.)", "District", "post"),
    (r"(tinh)", "Province", "post"), (r"(xa)", "Commune", "post"), (r"(duong|d\.)", "Street", "post"),
    (r"(pho)", "Street", "post"), (r"(dai lo)", "Boulevard", "post"), (r"(quoc lo|ql\.?)", "National Road", "num"),
    (r"(tinh lo|tl\.?)", "Provincial Road", "num"), (r"(hem|kiet)", "Alley", "num"), (r"(ngo)", "Lane", "num"),
    (r"(ngach)", "Alley", "num"), (r"(ap)", "Hamlet", "num"), (r"(thon)", "Village", "num"), (r"(ban)", "Village", "num"),
    (r"(to dan pho|to)", "Group", "num"), (r"(lau|tang)", "Floor", "num"), (r"(phong)", "Room", "num"),
    (r"(can ho|ch\.?)", "Apartment", "num"), (r"(lo)", "Lot", "num"), (r"(so nha|so)", "No.", "num"),
]


def _place(rest, upper=False):
    k = plain(rest).strip(" .")
    if k in SPECIAL_PLACES:
        return SPECIAL_PLACES[k]
    return translit(rest, upper=False)


def _addr_segment(seg):
    s = nfc(seg).strip(" ,.")
    if not s:
        return ""
    p = plain(s)
    if p in SPECIAL_PLACES:
        return SPECIAL_PLACES[p]
    # "12 Le Loi" / "123/4A Phan Huy Ich" (so nha + ten duong, khong co chu 'duong')
    m = re.match(r"^(?:so\s+)?([\d]+[\w/\-]*)\s+(?:duong\s+|d\.\s*)?(.+)$", p)
    if m and not re.match(r"^(phuong|quan|huyen|tinh|xa|thanh pho|tp|lau|tang|phong|to|khu|hem|ngo|kiet|ap|thon)\b", m.group(2)):
        name_orig = s[len(s) - len(m.group(2)):] if len(s) >= len(m.group(2)) else m.group(2)
        nm = translit(re.sub(r"^(đường|Đường|ĐƯỜNG|đ\.|Đ\.)\s*", "", name_orig), upper=False)
        if plain(nm) in SPECIAL_PLACES:
            return f"No. {m.group(1).upper()}, {SPECIAL_PLACES[plain(nm)]}"
        return f"No. {m.group(1).upper()} {nm} Street"
    for pat, word, mode in ADDR_RULES:
        m = re.match(rf"^{pat}\s*(.+)$", p)
        if not m:
            continue
        rest_plain = m.group(m.lastindex)
        rest_orig = s[len(s) - len(rest_plain):] if len(rest_plain) <= len(s) else rest_plain
        if word == "City":
            sp = SPECIAL_PLACES.get(plain(rest_orig)) or SPECIAL_PLACES.get("thanh pho " + plain(rest_orig))
            if sp:
                return sp
        if mode == "num" and re.match(r"^[\dA-Za-z]{1,6}([/\-][\dA-Za-z]+)*$", rest_plain) and re.search(r"\d", rest_plain):
            return f"{word} {rest_plain.upper()}" if word != "No." else f"No. {rest_plain.upper()}"
        if word == "No.":
            return f"No. {translit(rest_orig, upper=False)}"
        return f"{_place(rest_orig)} {word}"
    return translit(s, upper=False)


def tr_address(text):
    s = nfc(text)
    if not s:
        return ""
    parts = [x for x in re.split(r"\s*[,;]\s*|\s+-\s+", s) if x.strip()]
    out = [_addr_segment(x) for x in parts]
    return ", ".join(o for o in out if o)


# ── ten to chuc ──────────────────────────────────────────────────────────
ORG_FORMS = [
    (r"cong ty trach nhiem huu han mot thanh vien|cong ty tnhh mot thanh vien|cong ty tnhh mtv|cty tnhh mtv", "{} ONE MEMBER COMPANY LIMITED"),
    (r"cong ty trach nhiem huu han|cong ty tnhh|cty tnhh", "{} COMPANY LIMITED"),
    (r"cong ty co phan|cong ty cp|cty cp|cty co phan", "{} JOINT STOCK COMPANY"),
    (r"cong ty hop danh", "{} PARTNERSHIP COMPANY"),
    (r"doanh nghiep tu nhan|dntn", "{} PRIVATE ENTERPRISE"),
    (r"hop tac xa|htx", "{} COOPERATIVE"),
    (r"tap doan", "{} GROUP"),
    (r"ho kinh doanh|hkd", "{} BUSINESS HOUSEHOLD"),
    (r"cong ty", "{} COMPANY"),
]
ORG_WORDS = [  # (khong dau, tieng Anh) - cum dai truoc
    ("xuat nhap khau", "IMPORT EXPORT"), ("bat dong san", "REAL ESTATE"), ("cong nghe thong tin", "INFORMATION TECHNOLOGY"),
    ("vien thong", "TELECOMMUNICATIONS"), ("thuong mai", "TRADING"), ("dich vu", "SERVICE"), ("dau tu", "INVESTMENT"),
    ("xay dung", "CONSTRUCTION"), ("cong nghe", "TECHNOLOGY"), ("tin hoc", "INFORMATICS"), ("phan mem", "SOFTWARE"),
    ("giai phap", "SOLUTIONS"), ("san xuat", "MANUFACTURING"), ("phat trien", "DEVELOPMENT"), ("tu van", "CONSULTANCY"),
    ("thiet ke", "DESIGN"), ("quang cao", "ADVERTISING"), ("truyen thong", "MEDIA"), ("van tai", "TRANSPORT"),
    ("du lich", "TRAVEL"), ("ky thuat", "ENGINEERING"), ("dien tu", "ELECTRONICS"), ("dien lanh", "REFRIGERATION"),
    ("dien", "ELECTRIC"), ("may tinh", "COMPUTER"), ("thiet bi", "EQUIPMENT"), ("vat tu", "MATERIALS"),
    ("kinh doanh", "BUSINESS"), ("quoc te", "INTERNATIONAL"), ("viet nam", "VIETNAM"), ("giao duc", "EDUCATION"),
    ("y te", "HEALTHCARE"), ("thuc pham", "FOOD"), ("nong nghiep", "AGRICULTURE"), ("moi truong", "ENVIRONMENT"),
    ("an ninh", "SECURITY"), ("bao ve", "SECURITY SERVICES"), ("khach san", "HOTEL"), ("nha hang", "RESTAURANT"),
    ("may mac", "GARMENT"), ("in an", "PRINTING"), ("van phong pham", "STATIONERY"), ("noi that", "FURNITURE"),
    ("logistics", "LOGISTICS"), ("tiep van", "LOGISTICS"), ("hang hai", "MARITIME"), ("chuyen phat nhanh", "EXPRESS DELIVERY"),
    ("mang", "NETWORK"), ("so", "DIGITAL"), ("va", "AND"),
]


def tr_org(text):
    s = nfc(text)
    if not s:
        return ""
    p = plain(s)
    m = re.match(r"^(chi nhanh|cn)\s+(.+)$", p)
    if m:
        rest = s[len(s) - len(m.group(2)):]
        mm = re.search(r"\s+tai\s+(.+)$", plain(rest))
        if mm:
            inner, where = rest[:len(rest) - len(mm.group(0))], rest[len(rest) - len(mm.group(1)):]
            return f"BRANCH OF {tr_org(inner)} IN {tr_address(where).upper()}"
        return f"BRANCH OF {tr_org(rest)}"
    m = re.match(r"^van phong dai dien\s+(.+)$", p)
    if m:
        return f"REPRESENTATIVE OFFICE OF {tr_org(s[len(s) - len(m.group(1)):])}"
    form, core_orig = "{}", s
    for pat, f in ORG_FORMS:
        mm = re.match(rf"^({pat})\s+(.+)$", p)
        if mm:
            form, core_orig = f, s[len(s) - len(mm.group(mm.lastindex)):]
            break
    words = core_orig.split()
    pw = [plain(w) for w in words]
    desc, names, i = [], [], 0
    while i < len(words):
        hit = None
        for k, en in ORG_WORDS:
            kw = k.split()
            if pw[i:i + len(kw)] == kw:
                hit = (len(kw), en)
                break
        if hit and not (hit[1] in ("AND", "DIGITAL", "NETWORK") and not desc):
            desc.append(hit[1]); i += hit[0]
        else:
            names.append(strip_accents(words[i]).upper()); i += 1
    core = " ".join(names + desc).strip() or strip_accents(core_orig).upper()
    return form.format(core).strip()


# ── chuc vu, ngan hang, noi cap ──────────────────────────────────────────
TITLES = {
    "giam doc": "Director", "tong giam doc": "General Director", "pho giam doc": "Deputy Director",
    "pho tong giam doc": "Deputy General Director", "giam doc dieu hanh": "Chief Executive Officer",
    "giam doc chi nhanh": "Branch Director", "giam doc tai chinh": "Chief Financial Officer",
    "giam doc ky thuat": "Chief Technology Officer", "giam doc kinh doanh": "Sales Director",
    "chu tich": "Chairman", "chu tich hoi dong quan tri": "Chairman of the Board of Directors",
    "chu tich hdqt": "Chairman of the Board of Directors", "chu tich hoi dong thanh vien": "Chairman of the Members' Council",
    "chu tich hdtv": "Chairman of the Members' Council", "chu tich cong ty": "Company President",
    "thanh vien hoi dong quan tri": "Member of the Board of Directors", "ke toan truong": "Chief Accountant",
    "truong phong": "Head of Department", "pho phong": "Deputy Head of Department", "truong phong ke toan": "Head of Accounting",
    "truong phong kinh doanh": "Head of Sales", "truong phong hanh chinh": "Head of Administration",
    "truong phong ky thuat": "Head of Technical Department", "truong phong it": "IT Manager", "quan ly": "Manager",
    "chu doanh nghiep": "Owner", "chu ho kinh doanh": "Business Owner", "chu ho": "Head of Household",
    "truong van phong dai dien": "Chief Representative", "nguoi dai dien": "Representative",
    "hieu truong": "Principal", "pho hieu truong": "Vice Principal", "chanh van phong": "Chief of Office",
    "ca nhan": "Individual", "giam doc nhan su": "Human Resources Director",
}
BANKS = [  # (tu khoa nhan dien khong dau, ten tieng Anh)
    (("vietcombank", "ngoai thuong"), "Joint Stock Commercial Bank for Foreign Trade of Vietnam (Vietcombank)"),
    (("vietinbank", "cong thuong"), "Vietnam Joint Stock Commercial Bank for Industry and Trade (VietinBank)"),
    (("bidv", "dau tu va phat trien"), "Joint Stock Commercial Bank for Investment and Development of Vietnam (BIDV)"),
    (("agribank", "nong nghiep va phat trien nong thon"), "Vietnam Bank for Agriculture and Rural Development (Agribank)"),
    (("techcombank", "ky thuong"), "Vietnam Technological and Commercial Joint Stock Bank (Techcombank)"),
    (("acb", "a chau"), "Asia Commercial Joint Stock Bank (ACB)"),
    (("mbbank", "mb bank", "quan doi"), "Military Commercial Joint Stock Bank (MB)"),
    (("vpbank", "thinh vuong"), "Vietnam Prosperity Joint Stock Commercial Bank (VPBank)"),
    (("sacombank", "sai gon thuong tin"), "Saigon Thuong Tin Commercial Joint Stock Bank (Sacombank)"),
    (("tpbank", "tien phong"), "Tien Phong Commercial Joint Stock Bank (TPBank)"),
    (("hdbank", "phat trien thanh pho ho chi minh", "phat trien tp"), "Ho Chi Minh City Development Joint Stock Commercial Bank (HDBank)"),
    (("vib", "quoc te viet nam"), "Vietnam International Commercial Joint Stock Bank (VIB)"),
    (("shb", "sai gon - ha noi", "sai gon ha noi"), "Saigon - Hanoi Commercial Joint Stock Bank (SHB)"),
    (("ocb", "phuong dong"), "Orient Commercial Joint Stock Bank (OCB)"),
    (("msb", "hang hai"), "Vietnam Maritime Commercial Joint Stock Bank (MSB)"),
    (("eximbank", "xuat nhap khau"), "Vietnam Export Import Commercial Joint Stock Bank (Eximbank)"),
    (("seabank", "dong nam a"), "Southeast Asia Commercial Joint Stock Bank (SeABank)"),
    (("lpbank", "loc phat", "buu dien lien viet"), "Loc Phat Vietnam Joint Stock Commercial Bank (LPBank)"),
    (("namabank", "nam a"), "Nam A Commercial Joint Stock Bank (Nam A Bank)"),
    (("abbank", "an binh"), "An Binh Commercial Joint Stock Bank (ABBANK)"),
    (("bac a", "bac a bank"), "Bac A Commercial Joint Stock Bank (BAC A BANK)"),
    (("vietabank", "viet a"), "Viet A Commercial Joint Stock Bank (VietABank)"),
    (("pvcombank", "dai chung"), "Vietnam Public Joint Stock Commercial Bank (PVcomBank)"),
    (("kienlongbank", "kien long"), "Kien Long Commercial Joint Stock Bank (KienlongBank)"),
    (("baovietbank", "bao viet"), "Bao Viet Joint Stock Commercial Bank (BaoViet Bank)"),
    (("saigonbank", "sai gon cong thuong"), "Saigon Bank for Industry and Trade (Saigonbank)"),
    (("scb", "sai gon"), "Sai Gon Joint Stock Commercial Bank (SCB)"),
    (("shinhan",), "Shinhan Bank Vietnam Limited"), (("hsbc",), "HSBC Bank (Vietnam) Ltd."),
    (("standard chartered",), "Standard Chartered Bank (Vietnam) Limited"), (("uob",), "United Overseas Bank (Vietnam) Limited"),
    (("woori",), "Woori Bank Vietnam Limited"), (("citibank",), "Citibank Vietnam"),
    (("vietbank", "viet nam thuong tin"), "Vietnam Thuong Tin Commercial Joint Stock Bank (Vietbank)"),
    (("ncb", "quoc dan"), "National Citizen Commercial Joint Stock Bank (NCB)"),
    (("pgbank", "thinh vuong va phat trien", "xang dau petrolimex"), "Prosperity and Growth Commercial Joint Stock Bank (PGBank)"),
    (("vikki", "dong a"), "Vikki Digital Bank (formerly DongA Bank)"),
    (("cbbank", "xay dung viet nam"), "Vietnam Construction Bank (CB)"),
    (("gpbank", "dau khi toan cau"), "Global Petro Commercial Bank (GPBank)"),
    (("oceanbank", "dai duong"), "Ocean Commercial Bank (OceanBank)"),
    (("vbsp", "chinh sach xa hoi"), "Vietnam Bank for Social Policies (VBSP)"),
]


def tr_title(text):
    p = plain(text).strip(" .")
    if p in TITLES:
        return TITLES[p]
    for k in sorted(TITLES, key=len, reverse=True):
        if p.startswith(k + " "):
            rest = nfc(text)[len(nfc(text)) - len(p) + len(k):].strip()
            return f"{TITLES[k]} of {tr_org(rest) if plain(rest).startswith(('cong ty', 'cty')) else translit(rest)}"
    return None


BANK_LOOKUP = None  # gan boi fx_bank.py: tra Danh muc ngan hang (ten khong dau -> ten tieng Anh)


def tr_bank(text):
    p = plain(text)
    if BANK_LOOKUP:
        try:
            en = BANK_LOOKUP(p)
            if en:
                return en
        except Exception:
            pass
    for keys, en in BANKS:
        if any(re.search(rf"(^|[^a-z]){re.escape(k)}([^a-z]|$)", p) for k in keys):
            return en
    m = re.match(r"^ngan hang\s+(tmcp|thuong mai co phan)\s+(.+)$", p)
    if m:
        return f"{translit(nfc(text)[len(nfc(text)) - len(m.group(2)):], upper=False)} Commercial Joint Stock Bank"
    m = re.match(r"^ngan hang\s+(.+)$", p)
    if m:
        return f"{translit(nfc(text)[len(nfc(text)) - len(m.group(1)):], upper=False)} Bank"
    return None


def tr_branch(text):
    s = nfc(text); p = plain(s)
    for pat, word in ((r"(chi nhanh|cn\.?)", "Branch"), (r"(phong giao dich|pgd\.?)", "Transaction Office")):
        m = re.match(rf"^{pat}\s+(.+)$", p)
        if m:
            rest = s[len(s) - len(m.group(2)):]
            return f"{_branch_place(rest)} {word}"
    if p in ("hoi so", "hoi so chinh", "so giao dich"):
        return "Head Office" if p != "so giao dich" else "Transaction Centre"
    return None


def _branch_place(rest):
    pr = plain(rest)
    if pr in SPECIAL_PLACES:
        return SPECIAL_PLACES[pr]
    if re.match(r"^(thanh pho|tp\.?|quan|q\.|phuong|tinh|huyen)\b", pr):
        return tr_address(rest)
    return translit(rest, upper=False)


def tr_issue_place(text):
    s = nfc(text); p = plain(s)
    rules = [
        (r"phong dang ky kinh doanh\s*[-–,]?\s*so ke hoach va dau tu", "Business Registration Office - Department of Planning and Investment of {}"),
        (r"phong dang ky kinh doanh\s*[-–,]?\s*so tai chinh", "Business Registration Office - Department of Finance of {}"),
        (r"phong dang ky kinh doanh", "Business Registration Office of {}"),
        (r"so ke hoach va dau tu|so kh&dt|so khdt|so kh & dt", "Department of Planning and Investment of {}"),
        (r"so tai chinh", "Department of Finance of {}"),
        (r"cuc canh sat quan ly hanh chinh ve trat tu xa hoi|cuc csqlhc ve ttxh|cuc cs qlhc ve ttxh", "Police Department for Administrative Management of Social Order{}"),
        (r"cuc canh sat dang ky quan ly cu tru va du lieu quoc gia ve dan cu", "Police Department for Residence Registration and Management and National Population Data{}"),
        (r"bo cong an", "Ministry of Public Security{}"),
        (r"cong an", "{} Police"),
        (r"cuc quan ly xuat nhap canh", "Immigration Department{}"),
        (r"uy ban nhan dan|ubnd", "People's Committee of {}"),
    ]
    for pat, tpl in rules:
        m = re.match(rf"^({pat})\s*(.*)$", p)
        if m:
            rest_plain = m.group(m.lastindex).strip(" -,.")
            rest = s[len(s) - len(rest_plain):] if rest_plain else ""
            place = tr_address(rest) if rest else ""
            if "{}" in tpl and tpl.startswith("{}"):
                return tpl.format(place).strip() if place else tpl.replace("{} ", "")
            if tpl.endswith("{}") and not tpl.endswith(" of {}"):
                return tpl.format("")
            return tpl.format(place).strip() if place else tpl.replace(" of {}", "")
    return None


UNITS = {
    "thang": "Month", "nam": "Year", "ngay": "Day", "quy": "Quarter", "cai": "Unit", "chiec": "Unit", "bo": "Set",
    "kenh": "Channel", "goi": "Package", "lan": "Time", "thue bao": "Subscription", "m": "m", "met": "m", "km": "km",
    "cuon": "Roll", "hop": "Box", "thung": "Carton", "may": "Device", "tram": "Site", "diem": "Site", "dia diem": "Site",
    "line": "Line", "duong truyen": "Line", "port": "Port", "cong": "Port", "ip": "IP", "user": "User", "nguoi": "User",
    "account": "Account", "tai khoan": "Account", "gio": "Hour", "trang": "Page", "ten mien": "Domain", "vps": "VPS",
    "u": "U", "rack": "Rack", "tu": "Cabinet", "kenh/thang": "Channel/Month", "thang/kenh": "Month/Channel",
    "dich vu": "Service", "hang muc": "Item", "goi/thang": "Package/Month", "tron goi": "Lump sum", "license": "License",
    "ban quyen": "License", "con": "Unit", "dau": "Unit", "so": "Number", "camera": "Camera",
}


def tr_unit(text):
    p = plain(text).strip(" .")
    if p in UNITS:
        return UNITS[p]
    if "/" in p:
        parts = [UNITS.get(x.strip()) for x in p.split("/")]
        if all(parts):
            return "/".join(parts)
    if not has_vn_marks(text):
        return nfc(text)
    return None


# ── thuat ngu dich vu / thiet bi / ghi chu ───────────────────────────────
# (cum co dau, chu thuong) -> (tieng Anh, la "dau ngu" can dao ra sau trong tieng Anh)
TERMS = {
    "internet cáp quang": ("Fiber Optic Internet", False), "internet trực tiếp": ("Dedicated Internet Access", False),
    "internet doanh nghiệp": ("Business Internet", False), "internet": ("Internet", False),
    "quang trắng": ("Dark Fiber", False), "sợi quang": ("Optical Fiber", False), "lõi": ("core", False),
    "metro wan": ("MetroWAN", False), "metrowan": ("MetroWAN", False), "metronet": ("MetroNet", False),
    "kênh thuê riêng": ("Leased Line", False), "kênh truyền số liệu": ("Data Transmission Channel", False),
    "truyền số liệu": ("Data Transmission", False), "kênh truyền": ("Transmission Channel", False), "kênh": ("Channel", False),
    "cáp quang": ("Fiber Optic", False), "cáp đồng": ("Copper Cable", False), "cáp": ("Cable", False),
    "ip tĩnh": ("Static IP", False), "ip động": ("Dynamic IP", False), "địa chỉ ip": ("IP Address", False),
    "băng thông": ("Bandwidth", False), "tốc độ": ("Speed", False), "trong nước": ("Domestic", False),
    "quốc tế": ("International", False), "tốc độ cam kết": ("Committed Speed", False), "cam kết": ("Committed", False),
    "phí lắp đặt": ("Installation Fee", True), "phí hòa mạng": ("Connection Fee", True), "phí khởi tạo": ("Setup Fee", True),
    "phí dịch vụ": ("Service Fee", True), "phí duy trì": ("Maintenance Fee", True), "phí bảo trì": ("Maintenance Fee", True),
    "phí thiết bị": ("Equipment Fee", True), "phí chuyển địa điểm": ("Relocation Fee", True),
    "cước hàng tháng": ("Monthly Fee", True), "cước thuê bao": ("Subscription Fee", True),
    "cước sử dụng": ("Usage Charge", True), "cước": ("Charge", True), "phí": ("Fee", True),
    "cho thuê": ("Rental", True), "thuê": ("Rental", True), "dịch vụ": ("Service", True), "gói cước": ("Package", True),
    "gói": ("Package", True),
    "thanh toán một lần": ("One-time payment", False), "thanh toán 1 lần": ("One-time payment", False),
    "văn phòng khách hàng": ("customer office", False), "địa chỉ khách hàng": ("customer address", False),
    "chi phí di dời": ("relocation costs", False), "tự chịu": ("shall bear", False), "chịu": ("bear", False),
    "chi phí": ("costs", False), "di dời": ("relocation", False), "bên a": ("Party A", False), "bên b": ("Party B", False),
    "hàng tháng": ("Monthly", False), "hằng tháng": ("Monthly", False), "một lần": ("One-time", False),
    "1 lần": ("One-time", False), "trả trước": ("Prepaid", False), "trả sau": ("Postpaid", False),
    "thiết bị đầu cuối": ("Customer Premises Equipment (CPE)", False), "thiết bị": ("Equipment", False),
    "bộ định tuyến": ("Router", False), "bộ chia quang": ("Optical Splitter", False), "bộ chia": ("Splitter", False),
    "bộ phát wifi": ("Wi-Fi Access Point", False), "bộ chuyển đổi quang điện": ("Media Converter", False),
    "bộ chuyển mạch": ("Switch", False), "tường lửa": ("Firewall", False), "modem": ("Modem", False),
    "router": ("Router", False), "switch": ("Switch", False), "wifi": ("Wi-Fi", False), "wi-fi": ("Wi-Fi", False),
    "camera": ("Camera", False), "đầu ghi": ("Video Recorder (NVR)", False), "ổ cứng": ("Hard Drive", False),
    "dây nhảy quang": ("Fiber Patch Cord", False), "dây nhảy": ("Patch Cord", False),
    "hộp phối quang": ("Optical Distribution Frame (ODF)", False), "tủ rack": ("Rack Cabinet", False),
    "tủ mạng": ("Network Cabinet", False), "nguồn": ("Power Supply", False), "bộ lưu điện": ("UPS", False),
    "miễn phí": ("Free of charge", False), "tặng": ("Complimentary", False), "khuyến mại": ("Promotion", False),
    "khuyến mãi": ("Promotion", False), "giảm giá": ("Discount", False), "chiết khấu": ("Discount", False),
    "bảo hành": ("Warranty", False), "bảo trì": ("Maintenance", False), "hỗ trợ kỹ thuật": ("Technical Support", False),
    "hỗ trợ": ("Support", False), "giám sát": ("Monitoring", False), "giám sát an ninh": ("Security Surveillance", False),
    "tên miền": ("Domain Name", False), "máy chủ ảo": ("Virtual Private Server (VPS)", False), "máy chủ": ("Server", False),
    "thuê chỗ đặt máy chủ": ("Server Colocation", False), "chỗ đặt máy chủ": ("Colocation", False),
    "lưu trữ": ("Storage", False), "đám mây": ("Cloud", False), "điện toán đám mây": ("Cloud Computing", False),
    "sao lưu": ("Backup", False), "tổng đài ảo": ("Virtual PBX", False), "tổng đài": ("PBX", False),
    "điện thoại cố định": ("Fixed Telephone", False), "điện thoại": ("Telephone", False), "đầu số": ("Number", False),
    "truyền hình": ("Television", False), "mạng nội bộ": ("Local Area Network (LAN)", False), "mạng": ("Network", False),
    "đi dây": ("Cabling", False), "thi công": ("Construction", False), "kéo cáp": ("Cable Pulling", False),
    "lắp đặt": ("Installation", False), "hòa mạng": ("Connection", False), "nâng cấp": ("Upgrade", False),
    "chuyển địa điểm": ("Relocation", False), "cấu hình": ("Configuration", False), "triển khai": ("Deployment", False),
    "nhân công": ("Labor", False), "vật tư": ("Materials", False), "phần mềm": ("Software", False),
    "bản quyền": ("License", False), "tháng": ("Month", False), "năm": ("Year", False), "ngày": ("Day", False),
    "quý": ("Quarter", False), "không giới hạn": ("Unlimited", False), "dung lượng": ("Capacity", False),
    "trọn gói": ("All-inclusive", False), "tối thiểu": ("Minimum", False), "tối đa": ("Maximum", False),
    "đã bao gồm vat": ("VAT included", False), "chưa bao gồm vat": ("Excluding VAT", False),
    "đã bao gồm": ("Included", False), "chưa bao gồm": ("Not included", False), "bao gồm": ("Including", False),
    "thuế gtgt": ("VAT", False), "vat": ("VAT", False), "theo": ("per", False), "mỗi": ("per", False),
    "tại": ("at", False), "và": ("and", False), "cho": ("for", False), "của": ("of", False), "đến": ("to", False),
    "từ": ("from", False), "với": ("with", False), "trong": ("within", False), "các": ("", False), "những": ("", False),
    "dự phòng": ("Backup", False), "đường truyền": ("Line", False), "kết nối": ("Connection", False),
    "chính": ("Primary", False), "phụ": ("Secondary", False), "văn phòng": ("Office", False), "chi nhánh": ("Branch", False),
    "trụ sở": ("Head Office", False), "khách hàng": ("Customer", False), "doanh nghiệp": ("Business", False),
    "cá nhân": ("Personal", False), "hộ gia đình": ("Household", False), "tòa nhà": ("Building", False),
    "theo tháng": ("Monthly", False), "theo năm": ("Annually", False), "thanh toán": ("Payment", False),
    "hợp đồng": ("Contract", False), "phụ lục": ("Appendix", False), "thời hạn": ("Term", False),
    "tính từ": ("Starting from", False), "kể từ": ("Starting from", False), "ngày ký": ("Signing date", False),
    "đơn giá": ("Unit Price", False), "số lượng": ("Quantity", False), "thành tiền": ("Amount", False),
}
_TERM_KEYS = sorted(TERMS, key=lambda k: -len(k.split()))


def tr_text(text, kind="item"):
    s = nfc(text)
    if not s:
        return ""
    if not has_vn_marks(s):
        return s                                   # da la tieng Anh / ma / so
    toks = re.findall(r"[\w\-./%+]+|[^\w\s]", s.lower(), re.U)
    orig = re.findall(r"[\w\-./%+]+|[^\w\s]", s, re.U)
    out, i = [], 0
    while i < len(toks):
        hit = None
        for k in _TERM_KEYS:
            kw = k.split()
            if toks[i:i + len(kw)] == kw:
                hit = (len(kw), TERMS[k]); break
        if hit:
            out.append(("t", hit[1][0], hit[1][1])); i += hit[0]; continue
        t = orig[i]
        if has_vn_marks(t):
            return None                            # con tu tieng Viet chua dich duoc
        out.append(("x", t, False)); i += 1
    # dao "dau ngu" (Phi/Cuoc/Thue/Dich vu/Goi + X) -> "X Fee/Charge/Rental/Service/Package"
    if out and out[0][0] == "t" and out[0][2] and len(out) > 1:
        head = out.pop(0); out.append(head)
    # "... trong nuoc / quoc te" dung cuoi -> dua len dau: "Domestic Leased Line 100Mbps"
    if len(out) > 1 and out[-1][1] in ("Domestic", "International"):
        out.insert(0, out.pop())
    words = [w for _, w, _ in out if w != ""]
    res = " ".join(words)
    res = re.sub(r"\s+([,.;:)%])", r"\1", res).replace("( ", "(")
    res = re.sub(r"\s+", " ", res).strip()
    return res[:1].upper() + res[1:] if res else None


def tr_person(text):
    return translit(text) if nfc(text) else ""


SITE_HEADS = ((r"(van phong chinh|tru so chinh|tru so|hoi so chinh|hoi so)", "Head Office", False),
              (r"(van phong dai dien|vpdd)", "Representative Office", True), (r"(nha may|xuong)", "Factory", True),
              (r"(kho)", "Warehouse", True), (r"(van phong|vp\.?)", "Office", True), (r"(toa nha)", "Building", True),
              (r"(cua hang|showroom)", "Store", True), (r"(trung tam du lieu|dc)", "Data Center", True))


def tr_site(text):
    """Ten dia diem lap dat: "Chi nhanh Binh Duong" -> "Binh Duong Branch", "Van phong chinh" -> "Head Office"."""
    s = nfc(text); p = plain(s)
    r = tr_branch(s)
    if r: return r
    for pat, word, takes_rest in SITE_HEADS:
        m = re.match(rf"^{pat}(?:\s+(.+))?$", p)
        if m:
            if not m.group(2):
                return word
            if not takes_rest:
                break
            rest = s[len(s) - len(m.group(2)):]
            return f"{_branch_place(rest)} {word}"
    r = tr_text(s, "text")
    if r: return r
    return s if plain(s) == s.lower() else None   # khong dau (vd "DC Viettel Hoa Lac") giu nguyen


DISPATCH = {"site": tr_site, "org_name": tr_org, "person": tr_person, "title": tr_title, "address": tr_address, "bank": tr_bank,
            "branch": tr_branch, "issue_place": tr_issue_place, "unit": tr_unit,
            "item": lambda t: tr_text(t, "item"), "note": lambda t: tr_text(t, "note"), "text": lambda t: tr_text(t, "text")}


def translate_rule(kind, text):
    s = nfc(text)
    if not s:
        return ""
    fn = DISPATCH.get(kind) or DISPATCH["text"]
    try:
        return fn(s)
    except Exception:
        return None


# ── bo nho dich + API ────────────────────────────────────────────────────
def init(app, ctx):
    H = lambda n: ctx[n]
    st = {"ok": False}

    def ensure(cur=None):
        if st["ok"]:
            return
        c = H("get_db")(); k = c.cursor()
        k.execute("""CREATE TABLE IF NOT EXISTS crm_translation_memory (
            kind VARCHAR(20) NOT NULL, vi_key VARCHAR(255) NOT NULL, vi TEXT, en TEXT,
            hits INT NOT NULL DEFAULT 0, updated_by INT, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (kind, vi_key)) DEFAULT CHARSET=utf8mb4""")
        c.commit(); k.close(); c.close()
        st["ok"] = True

    def memory_lookup(cur, pairs):
        """pairs: [(kind, text)] -> {(kind, key): en}"""
        keys = list({(k if k in KINDS else "text", norm_key(t)[:255]) for k, t in pairs if nfc(t)})
        if not keys:
            return {}
        res = {}
        for i in range(0, len(keys), 200):
            chunk = keys[i:i + 200]
            cur.execute("SELECT kind, vi_key, en FROM crm_translation_memory WHERE " +
                        " OR ".join(["(kind=%s AND vi_key=%s)"] * len(chunk)), [x for p in chunk for x in p])
            for r in cur.fetchall():
                kk = (r["kind"], r["vi_key"]) if isinstance(r, dict) else (r[0], r[1])
                res[kk] = r["en"] if isinstance(r, dict) else r[2]
        return res

    def translate_many(cur, pairs):
        """[(kind, text)] -> [(en or None, method)]; method: memory | rule | None"""
        ensure()
        mem = memory_lookup(cur, pairs)
        out = []
        for kind, text in pairs:
            kind = kind if kind in KINDS else "text"
            if not nfc(text):
                out.append(("", None)); continue
            m = mem.get((kind, norm_key(text)[:255]))
            if m:
                out.append((m, "memory")); continue
            r = translate_rule(kind, text)
            out.append((r, "rule" if r else None))
        return out

    def learn(cur, pairs, user_id=None):
        """Ghi nho cap (kind, vi, en) nguoi dung da xac nhan (luu hop dong / ho so KH)."""
        ensure()
        n = 0
        for kind, vi, en in pairs:
            vi, en = nfc(vi), nfc(en)
            if not vi or not en or not has_vn_marks(vi) or vi == en:
                continue
            kind = kind if kind in KINDS else "text"
            if kind == "person":
                continue
            rule = translate_rule(kind, vi)
            cur.execute("SELECT en FROM crm_translation_memory WHERE kind=%s AND vi_key=%s", (kind, norm_key(vi)[:255]))
            ex = cur.fetchone()
            ex_en = (ex["en"] if isinstance(ex, dict) else ex[0]) if ex else None
            if ex_en == en or (not ex and rule == en):
                continue
            cur.execute("""INSERT INTO crm_translation_memory (kind, vi_key, vi, en, hits, updated_by) VALUES (%s,%s,%s,%s,1,%s)
                ON DUPLICATE KEY UPDATE en=VALUES(en), vi=VALUES(vi), hits=hits+1, updated_by=VALUES(updated_by), updated_at=NOW()""",
                        (kind, norm_key(vi)[:255], vi[:2000], en[:2000], user_id))
            n += 1
        return n

    ctx["I18N_TRANSLATE_MANY"] = translate_many
    ctx["I18N_LEARN"] = learn

    @app.route("/crm/api/translate", methods=["POST"])
    def api_translate():
        if not H("logged_in")():
            return jsonify({"ok": False}), 401
        items = (request.json or {}).get("items") or []
        items = items[:300]
        c = H("get_db")(); cur = c.cursor(dictionary=True)
        try:
            res = translate_many(cur, [(it.get("kind") or "text", it.get("text") or "") for it in items])
        finally:
            cur.close(); c.close()
        return jsonify({"ok": True, "results": [{"en": en, "method": m} for en, m in res]})
