# -*- coding: utf-8 -*-
"""Việc chờ xử lý của người đang đăng nhập (12/2026 · đợt UX).

Một nguồn số liệu dùng chung cho:
  * số đếm (badge) cạnh mục menu trái — GET /wms/api/worklist (ui/ux.js gọi, làm mới 2 phút / lần);
  * khối "Việc của tôi" trên Trang chủ (ctx["worklist_items"]).

Mỗi việc: key, label, hint, href (mở đúng danh sách đã lọc), nav (mục menu nhận badge), count, icon, tone, area.
Chỉ đưa việc mà vai trò được phép mở (khớp điều kiện chặn ở từng route). Câu truy vấn lỗi (bảng chưa có…)
thì bỏ qua việc đó. Kết quả nhớ đệm 60 giây theo người dùng.
"""
import time

from flask import jsonify, request, session

TTL = 60
WO_OPEN = "('pending','in_progress','pending_allocation')"
WO_DEADLINE = "COALESCE(wo.sla_deadline, cw.sla_deadline)"
ASSIGNEE_ROLES = ("technician", "noc", "rma", "team_leader")       # được giao WO kỹ thuật
WAREHOUSE_ROLES = ("admin", "director", "warehouse_central", "warehouse_branch")


def init(app, ctx):
    H = lambda n: ctx[n]
    cache = {}

    def _can(func):
        try:
            return bool(H("cskh_can")(func))
        except Exception:
            return False

    def compute():
        role = H("get_role")(); uid = session.get("user_id"); my_wh = session.get("warehouse_id")
        has = H("has_module")
        items = []
        c = H("get_db")(); cur = c.cursor()

        def one(sql, params=()):
            try:
                cur.execute(sql, params); r = cur.fetchone()
                return int((r[0] if r else 0) or 0)
            except Exception:
                try: c.rollback()
                except Exception: pass
                return None

        def add(key, label, sql, params=(), href="", nav=None, icon="bell", tone="blue", area="", hint=""):
            n = one(sql, params)
            if n is None: return
            items.append(dict(key=key, label=label, count=n, href=href, nav=nav if nav is not None else href.split("&")[0],
                              icon=icon, tone=tone, area=area, hint=hint))
        try:
            sales = role in ("sales", "sales_manager")
            # ── Kỹ thuật ──
            if has("wms") and not sales:
                if role in ASSIGNEE_ROLES:
                    add("wo_mine", "WO của tôi đang mở",
                        f"SELECT COUNT(*) FROM work_orders WHERE technician_user_id=%s AND status IN {WO_OPEN}", (uid,),
                        href="/wms/workorders?mine=1", icon="wrench", area="Kỹ thuật", hint="Chờ xử lý, đang làm, chờ vật tư")
                    add("wo_mine_late", "WO của tôi quá hạn",
                        f"""SELECT COUNT(*) FROM work_orders wo LEFT JOIN crm_work_orders cw ON wo.crm_wo_id=cw.id
                            WHERE wo.technician_user_id=%s AND wo.status IN {WO_OPEN} AND {WO_DEADLINE} < CURDATE()""", (uid,),
                        href="/wms/workorders?mine=1", nav="", icon="clock", tone="red", area="Kỹ thuật", hint="Đã qua hạn hoàn thành")
                if role in H("TECH_ASSIGN_ROLES"):
                    add("wo_unassigned", "WO chưa gán KTV",
                        "SELECT COUNT(*) FROM work_orders WHERE status='pending' AND technician_user_id IS NULL",
                        href="/wms/workorders?status=pending", nav="/wms/workorders", icon="user-plus", tone="amber", area="Kỹ thuật",
                        hint="Cần phân công kỹ thuật viên")
                    add("wo_late", "WO kỹ thuật quá hạn",
                        f"""SELECT COUNT(*) FROM work_orders wo LEFT JOIN crm_work_orders cw ON wo.crm_wo_id=cw.id
                            WHERE wo.status IN {WO_OPEN} AND {WO_DEADLINE} < CURDATE()""",
                        href="/wms/workorders", nav="", icon="clock", tone="red", area="Kỹ thuật", hint="Đã qua hạn hoàn thành")
            # ── Chăm sóc khách hàng ──
            if has("ticket"):
                if _can("happy_call") or _can("happy_call_close"):
                    add("happy_call", "Happy call chờ gọi",
                        "SELECT COUNT(*) FROM work_orders WHERE happy_call_status='pending'",
                        href="/tech/happy-calls", icon="phone", tone="purple", area="Chăm sóc KH", hint="WO đã xong, chờ gọi khách")
                if _can("ticket_assign"):
                    add("ticket_new", "Ticket chưa phân công",
                        "SELECT COUNT(*) FROM tickets WHERE status='open' AND assigned_to IS NULL",
                        href="/ticket/list?status=open", nav="/ticket/list", icon="ticket", tone="amber", area="Chăm sóc KH",
                        hint="Mới tiếp nhận, chưa có người xử lý")
                    add("ticket_sla", "Ticket quá hạn khắc phục",
                        "SELECT COUNT(*) FROM tickets WHERE sla_resolve_breached=1 AND status NOT IN ('closed','cancelled')",
                        href="/ticket/list?sla_breached=1", nav="", icon="clock", tone="red", area="Chăm sóc KH", hint="Vi phạm SLA")
                add("ticket_mine", "Ticket tôi đang xử lý",
                    "SELECT COUNT(*) FROM tickets WHERE assigned_to=%s AND status IN ('assigned','in_progress')", (uid,),
                    href=f"/ticket/list?assigned={uid}", nav="/ticket/list", icon="headset", area="Chăm sóc KH", hint="Được giao cho tôi")
                if role not in ASSIGNEE_ROLES or role == "team_leader":
                    add("portal_new", "Yêu cầu portal mới",
                        "SELECT COUNT(*) FROM portal_requests WHERE status='new'",
                        href="/crm/portal-requests?status=new", nav="/crm/portal-requests", icon="inbox", tone="teal", area="Chăm sóc KH",
                        hint="Khách gửi từ cổng / app khách hàng")
            elif has("crm"):
                add("portal_new", "Yêu cầu portal mới", "SELECT COUNT(*) FROM portal_requests WHERE status='new'",
                    href="/crm/portal-requests?status=new", nav="/crm/portal-requests", icon="inbox", tone="teal", area="Kinh doanh")
            # ── Kho ──
            if has("wms") and role in WAREHOUSE_ROLES:
                branch = role == "warehouse_branch" and my_wh
                add("stock_req", "Yêu cầu xuất kho chờ xuất",
                    "SELECT COUNT(*) FROM stock_requests WHERE status IN ('pending','partial')" + (" AND from_warehouse_id=%s" if branch else ""),
                    (my_wh,) if branch else (), href="/wms/stock-requests", icon="clipboard-list", tone="amber", area="Kho",
                    hint="Kỹ thuật đề nghị theo WO")
                add("transit", "Hàng đang chuyển đến",
                    "SELECT COUNT(*) FROM stock_movements WHERE status='in_transit'" + (" AND to_warehouse_id=%s" if branch else ""),
                    (my_wh,) if branch else (), href="/wms/movements?status=in_transit", nav="/wms/movements", icon="truck",
                    area="Kho", hint="Phiếu chuyển kho chờ xác nhận nhận hàng")
            # ── Kinh doanh ──
            if has("crm"):
                if role in H("CRM_MANAGER_ROLES"):
                    add("quote_approve", "Báo giá chờ duyệt", "SELECT COUNT(*) FROM quotations WHERE status='pending_approval'",
                        href="/crm/quotations?status=pending_approval", nav="/crm/quotations", icon="file-text", tone="amber",
                        area="Kinh doanh", hint="Cần quản lý duyệt")
                if role == "sales":
                    add("quote_send", "Báo giá đã duyệt, chưa gửi khách",
                        """SELECT COUNT(*) FROM quotations q JOIN customers cu ON q.customer_id=cu.id
                           WHERE q.status='approved' AND cu.sales_user_id=%s""", (uid,),
                        href="/crm/quotations?status=approved", nav="/crm/quotations", icon="send", area="Kinh doanh")
                    add("quote_draft", "Báo giá nháp của tôi",
                        """SELECT COUNT(*) FROM quotations q JOIN customers cu ON q.customer_id=cu.id
                           WHERE q.status='draft' AND cu.sales_user_id=%s""", (uid,),
                        href="/crm/quotations?status=draft", nav="", icon="pencil", tone="gray", area="Kinh doanh")
            # ── Mua hàng ──
            if has("procurement") and role in ("admin", "director"):
                add("pr_approve", "Đề nghị mua chờ duyệt", "SELECT COUNT(*) FROM purchase_requests WHERE status='submitted'",
                    href="/wms/procurement?tab=pr", nav="/wms/procurement?tab=pr", icon="shopping-cart", tone="amber", area="Mua hàng")
        finally:
            cur.close(); c.close()
        return items

    def items_for(force=False):
        key = (session.get("user_id"), H("get_role")())
        ent = cache.get(key)
        if ent and not force and time.time() - ent[0] < TTL:
            return ent[1]
        items = compute()
        if len(cache) > 500: cache.clear()
        cache[key] = (time.time(), items)
        return items

    def nav_counts(items):
        nav = {}
        for it in items:
            if it["nav"] and it["count"]:
                nav[it["nav"]] = nav.get(it["nav"], 0) + it["count"]
        return nav

    ctx["worklist_items"] = items_for
    ctx["worklist_nav"] = nav_counts

    @app.route("/wms/api/worklist")
    def api_worklist():
        if not H("logged_in")(): return jsonify({"ok": False}), 401
        items = items_for(force=request.args.get("fresh") == "1")
        return jsonify({"ok": True, "items": items, "nav": nav_counts(items)})
