# -*- coding: utf-8 -*-
"""Gói mã nguồn mới của LewuTech Ops.

Các module cũ (app.py, *_ext.py, ...) đang được chuyển dần vào đây theo từng mảng nghiệp vụ,
mỗi lần một phần nhỏ và giữ nguyên hành vi:

    lwt/portal/   Portal khách hàng — API cho app khách hàng (customer-app/)

Quy ước: mỗi module con có hàm ``init(app, ctx)`` giống các module cũ; ``ctx`` là globals() của app.py
(get_db, render, notify...) và các hàm dịch vụ do module khác công bố (vd ctx["portal_svc"]).
"""
