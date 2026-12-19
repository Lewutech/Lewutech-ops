# -*- coding: utf-8 -*-
"""Cấu hình Gunicorn cho LewuTech Ops (12/2026).

Chạy:   python3 -m gunicorn -c /opt/wms/gunicorn.conf.py app:app
(thay cho `python3 app.py` — máy chủ phát triển của Flask chỉ dùng 1 tiến trình / 1 nhân CPU).

Có thể chỉnh qua biến môi trường trong unit systemd (không cần sửa file này):
  WMS_BIND     địa chỉ lắng nghe        (mặc định 0.0.0.0:5005 — giữ nguyên cổng cũ)
  WMS_WORKERS  số tiến trình            (mặc định 2 × số nhân CPU + 1, tối đa 6)
  WMS_THREADS  số luồng / tiến trình    (mặc định 4)
  WMS_TIMEOUT  giây tối đa cho 1 request (mặc định 120 — xuất Excel / Word lớn)

Lưu ý:
  * preload_app = True: nạp app 1 lần ở tiến trình chính rồi mới tách worker → các bước tự cập nhật
    CSDL lúc khởi động (_startup_schema) chỉ chạy 1 lần, không tranh nhau ALTER TABLE.
  * Sửa file .py (git pull) vẫn cần `systemctl restart`; sửa giao diện .html/.js/.css thì không cần.
  * Phiên đăng nhập nằm trong cookie đã ký, số phiếu dùng file khóa chung, thời điểm thao tác của app
    lưu trong CSDL → chạy nhiều tiến trình an toàn.
"""
import multiprocessing
import os

_cpu = multiprocessing.cpu_count() or 1

bind = os.environ.get("WMS_BIND", "0.0.0.0:5005")
workers = int(os.environ.get("WMS_WORKERS") or min(_cpu * 2 + 1, 6))
worker_class = "gthread"
threads = int(os.environ.get("WMS_THREADS") or 4)
timeout = int(os.environ.get("WMS_TIMEOUT") or 120)
graceful_timeout = 30
keepalive = 5

preload_app = True
# Thay worker định kỳ để tránh phình bộ nhớ (lệch ngẫu nhiên để không thay cùng lúc)
max_requests = 3000
max_requests_jitter = 300

# Chạy đúng thư mục ứng dụng (uploads/, file mẫu…) dù unit systemd đặt WorkingDirectory khác
if os.path.isdir("/opt/wms"):
    chdir = "/opt/wms"

# Ghi log ra stdout/stderr → xem bằng `journalctl -u wms` như trước
accesslog = "-"
errorlog = "-"
loglevel = os.environ.get("WMS_LOGLEVEL", "info")
access_log_format = '%(h)s "%(r)s" %(s)s %(b)s %(M)sms'

# Nếu sau này đặt Nginx phía trước (HTTPS), tin header X-Forwarded-* từ máy cục bộ
forwarded_allow_ips = "127.0.0.1"
proc_name = "lewutech-ops"
