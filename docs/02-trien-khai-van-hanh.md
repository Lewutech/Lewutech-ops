# 2. Triển khai & vận hành

## 2.1 Hạ tầng

| Thành phần | Giá trị |
|---|---|
| Máy ảo ứng dụng | `lwt@192.168.100.250` (mạng nội bộ) |
| Máy chủ Proxmox (cổng vào) | `root@163.223.209.30` — từ ngoài vào VPS phải SSH qua máy này |
| Thư mục ứng dụng | `/opt/wms` (là bản clone của repo `lewuhub/Lewutech-ops`) |
| Cổng web | `5005` (khuyến nghị đặt Nginx + HTTPS phía trước; iOS chặn HTTP thường) |
| CSDL | MySQL/MariaDB trên cùng máy, database `wms` |

Kiểm tra app đang chạy: `curl -s http://localhost:5005/api/v1/ping` → `{"api":"v1","app":"LewuTech","ok":true,...}`.

## 2.2 Biến môi trường

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `WMS_DB_HOST` / `WMS_DB_USER` / `WMS_DB_PASSWORD` / `WMS_DB_NAME` | localhost / wms / *(giá trị dự phòng trong code)* / wms | Kết nối CSDL |
| `WMS_SECRET_KEY` | *(giá trị dự phòng trong code)* | Khóa ký cookie phiên đăng nhập và token app |
| `WMS_TZ` / `WMS_DB_TZ` | `Asia/Ho_Chi_Minh` / `+07:00` | Múi giờ Python và phiên MySQL |
| `WMS_IDLE_TIMEOUT` | `300` | Số giây không thao tác thì phiên **web** tự đăng xuất (thông báo nền không tính là thao tác). Không áp dụng cho app di động. **Mặc định** — Quản trị chỉnh ở Cấu hình chung › Phiên đăng nhập (ưu tiên hơn biến này) |
| `WMS_MOBILE_IDLE_TIMEOUT` | = `WMS_IDLE_TIMEOUT` | Số giây không thao tác thì **token app di động** hết hiệu lực (bảng `mobile_activity`); `0` = tắt. Mặc định — chỉnh được ở Cấu hình chung › Phiên đăng nhập |
| `WMS_WORKERS` / `WMS_THREADS` / `WMS_TIMEOUT` | 2×CPU+1 (≤6) / 4 / 120 | Gunicorn: số tiến trình, luồng mỗi tiến trình, thời gian tối đa 1 request |
| `WMS_DOCNO_LOCK` | `/tmp/lewutech-docno.json` | File khóa dùng chung giữa các tiến trình để số phiếu không trùng |
| `WMS_FX_AUTO` | `1` | `0` = tắt luồng nền tự cập nhật tỷ giá (khi đó dùng cron `python3 /opt/wms/fx_bank.py update` hoặc nút Cập nhật ngay). Tự cập nhật cần VPS ra được Internet tới `portal.vietcombank.com.vn` (HTTPS) |
| `WMS_PUBLIC_URL` | *(trống)* | Địa chỉ công khai (vd `https://ops.lewutech.vn`) đặt vào email portal; có thể nhập ở Cấu hình chung › Công ty. Portal `/portal` cần mở ra Internet qua reverse proxy, **bắt buộc HTTPS** |
| `WMS_PORTAL_HOSTS` | *(trống)* | Tên miền riêng cho portal (vd `cskh.lewutech.vn`, nhiều tên cách dấu phẩy); có thể nhập ở Cấu hình chung › Công ty. Trên tên miền này `/` → `/portal`, mọi trang nội bộ trả 404 |
| `WMS_SMTP_PASSWORD` | *(trống)* | Mật khẩu SMTP; nếu đặt thì ưu tiên hơn mật khẩu lưu (mã hóa) trong Cấu hình chung › Email. Đổi `WMS_SECRET_KEY` thì phải nhập lại mật khẩu SMTP trên web |
| `WMS_FIREBASE_CREDENTIALS` | `/opt/wms/firebase-service-account.json` | Đường dẫn khóa service account Firebase |

> ⚠ **Bảo mật:** mật khẩu CSDL và `secret_key` đang có giá trị dự phòng viết cứng trong `app.py`. Nên đặt `WMS_DB_PASSWORD` và `WMS_SECRET_KEY` trong unit systemd (hoặc file `EnvironmentFile`) rồi đổi mật khẩu CSDL. Đổi `WMS_SECRET_KEY` sẽ đăng xuất mọi phiên web và app.

## 2.3 Quy trình cập nhật (sau khi merge PR)

```bash
ssh root@163.223.209.30          # vào Proxmox
ssh lwt@192.168.100.250          # vào VPS
cd /opt/wms
git pull                          # lấy mã mới từ main
sudo systemctl restart <dịch vụ app>   # tên dịch vụ systemd của app web (kiểm tra: systemctl list-units | grep -i wms)
curl -s http://localhost:5005/api/v1/ping
```

- Không restart → route mới trả **404** (vd "Phân hệ mua hàng lỗi 404"). `curl` trả `000` nghĩa là app đang khởi động lại, đợi vài giây.
- Các bảng mới tự tạo ở lần gọi đầu; **nên sao lưu CSDL trước** khi triển khai bản có thay đổi dữ liệu (vd PR #26 có thể bổ sung giá trị `lost` vào ENUM `serial_items.status`).
- Thư viện Python cần thêm cho thông báo đẩy: `pip install firebase-admin`.
- Xóa nền trắng logo (Cấu hình chung › Giao diện) dùng `Pillow` — thường đã có sẵn; thiếu thì `pip install Pillow` (không có vẫn chạy, logo giữ nguyên nền). Danh sách đầy đủ: `requirements.txt`.

## 2.3a Chạy bằng Gunicorn (khuyến nghị, từ 12/2026)

`python3 app.py` dùng máy chủ phát triển của Flask: 1 tiến trình, chỉ dùng 1 nhân CPU, một request nặng (xuất Excel/Word) làm chậm mọi người. Gunicorn chạy nhiều tiến trình song song với cấu hình sẵn trong `gunicorn.conf.py` (giữ cổng 5005, log vẫn xem bằng `journalctl`).

**Chuyển sang Gunicorn (làm 1 lần):**
```bash
cd /opt/wms && git pull
systemctl cat wms | grep -E "ExecStart|WorkingDirectory|User"   # ghi lại lệnh đang chạy, vd /usr/bin/python3 /opt/wms/app.py
PY=/usr/bin/python3                                              # đúng trình Python trong ExecStart ở trên (venv thì dùng đường dẫn venv)
sudo $PY -m pip install gunicorn                                 # thêm --break-system-packages nếu pip báo "externally-managed"
$PY -m gunicorn --version
sudo systemctl edit wms
```
Trong trình soạn thảo mở ra, thêm (dòng `ExecStart=` trống là bắt buộc để xóa lệnh cũ):
```ini
[Service]
ExecStart=
ExecStart=/usr/bin/python3 -m gunicorn -c /opt/wms/gunicorn.conf.py app:app
```
Rồi:
```bash
sudo systemctl daemon-reload && sudo systemctl restart wms
sudo journalctl -u wms -n 20 --no-pager      # thấy "Booting worker with pid" × số worker
curl -s http://localhost:5005/api/v1/ping
```

- **Quay lại cách cũ:** `sudo systemctl revert wms && sudo systemctl restart wms`.
- **Tinh chỉnh** (thêm `Environment=...` vào cùng file `systemctl edit wms`): `WMS_WORKERS` (mặc định 2×CPU+1, tối đa 6), `WMS_THREADS` (4), `WMS_TIMEOUT` (120 giây). Mỗi worker dùng khoảng 100–150 MB RAM — VPS ít RAM thì giảm `WMS_WORKERS`.
- Sửa `.py` vẫn cần `restart`; sửa giao diện `.html/.js/.css` thì không (template tự nạp lại khi file đổi).

**Hiệu năng giao diện:** `render()` giữ bản Jinja đã biên dịch theo thời điểm sửa file (trước đây biên dịch lại `main.html` ~400 KB ở **mọi** request, mất 200–400 ms CPU). Đo trên CSDL test, 60 request / 12 đồng thời: cách cũ 16,1 s (trung vị 2,8 s/trang) → cache 0,54 s → cache + Gunicorn 0,38 s (trung vị 66 ms).

## 2.4 Đưa file lên VPS (qua Proxmox)

```bash
# Trên máy cá nhân (bash / Git Bash / WSL):
scp ~/Downloads/<file> root@163.223.209.30:/root/
# Trên Proxmox:
scp /root/<file> lwt@192.168.100.250:/tmp/
# Trên VPS:
sudo mv /tmp/<file> /opt/wms/firebase-service-account.json
sudo chmod 600 /opt/wms/firebase-service-account.json
rm /root/<file>   # xóa bản tạm trên Proxmox
```

## 2.5 Sao lưu & phục hồi

Quản trị vào **Hệ thống › Sao lưu & phục hồi** (`backup_mgr.py`). Mỗi bản sao lưu là 1 tệp `lewutech_YYYYmmdd_HHMMSS.tar` gồm `manifest.json`, `database.sql.gz` (mysqldump `--single-transaction`, không khóa bảng) và `uploads.tar.gz` (tệp đính kèm, tùy chọn).

| Hạng mục | Cách làm |
|---|---|
| Lịch tự động | Mặc định hằng ngày 02:30, giữ 14 bản trên VPS. Luồng hẹn giờ chạy trong tiến trình Gunicorn chính; tắt bằng `WMS_BACKUP_AUTO=0` (khi đó dùng cron bên dưới) |
| Thư mục trên VPS | `/opt/wms/backups` (đã chặn trong `.gitignore`), đổi bằng `WMS_BACKUP_DIR`. Quyền 700, tệp 600 |
| Máy chủ khác (SFTP) | Bấm **Tạo khóa SSH cho VPS** → chép khóa công khai hiện trên trang vào `~/.ssh/authorized_keys` của tài khoản nhận trên máy đích (Proxmox/NAS) → nhập máy chủ, cổng, người dùng, thư mục → **Kiểm tra kết nối** → Bật. Dùng lệnh `sftp` của OpenSSH, không lưu mật khẩu |
| Google Drive | Google Cloud Console: tạo **tài khoản dịch vụ**, tải khóa JSON → chép lên VPS `/opt/wms/gdrive-service-account.json`, `chmod 600`, chủ sở hữu `lwt`. Trong Google Drive: tạo thư mục trong **Shared Drive** (tài khoản dịch vụ không có dung lượng My Drive), thêm email tài khoản dịch vụ làm *Content manager*, chép ID thư mục (phần cuối URL) vào trang → **Kiểm tra kết nối** → Bật |
| Cảnh báo | Sao lưu lỗi hoặc không đẩy được ra ngoài → thông báo tới các tài khoản Quản trị (chuông + app) |
| Phục hồi | Chọn bản → **Phục hồi** → gõ `PHUC HOI` + mật khẩu. Hệ thống tự tạo bản `…_pre-restore.tar` trước khi nạp. Có thể **Tải lên bản sao lưu** (.tar) lấy từ SFTP/Drive để phục hồi trên máy mới |

Dòng lệnh (cron, hoặc khi web không chạy được):

```bash
cd /opt/wms
python3 backup_mgr.py backup                 # sao lưu ngay + đẩy SFTP/Drive theo cấu hình
python3 backup_mgr.py list
python3 backup_mgr.py restore backups/lewutech_20261207_023000.tar --files   # --files: phục hồi cả tệp đính kèm
```

Cron thay cho luồng hẹn giờ (nếu đặt `WMS_BACKUP_AUTO=0`): `30 2 * * * cd /opt/wms && /usr/bin/python3 backup_mgr.py backup >> /var/log/lewutech-backup.log 2>&1`.

> Mỗi tháng nên **thử phục hồi** một bản sao lưu lên máy thử để chắc chắn bản sao lưu dùng được. Trạng thái và nhật ký sao lưu lưu ở `settings.json`, `jobs.jsonl` trong thư mục sao lưu (không nằm trong CSDL, nên không mất khi phục hồi).

## 2.6 Công cụ sửa dữ liệu (`tools/`)

Cả hai script **chạy thử trước** (chỉ in), xem kết quả, rồi mới chạy `--apply` (tự `mysqldump` trước khi sửa).

| Script | Mục đích | Cách dùng |
|---|---|---|
| `tools/fix_timezone.py` | Cộng 7 giờ cho các mốc thời gian do hệ thống ghi trước khi chuyển sang giờ VN (cột `*_at`, hạn SLA tự tính). Có dấu đã chạy, chạy lần 2 tự dừng. | `python3 tools/fix_timezone.py` → `--apply`; `--exclude bang.cot` |
| `tools/fix_fraction_qty.py` | Sửa dòng phiếu bị số lượng lẻ với hàng đếm được (0.01 / 0.09 "Cái" do ô nhập từng có bước 0.01) — đề xuất số đúng = số lưu × 100, cập nhật cả tồn kho. | `python3 tools/fix_fraction_qty.py` → `--apply`; `--only SỐ_PHIẾU,...`; `--set ID=n` |

| `tools/fix_invoice_rounding.py` | Làm tròn tới đồng các hóa đơn NCC bị lẻ xu (vd tổng 2.079.999,93 đ, gây lỗi "Số tiền vượt quá còn nợ" khi thanh toán); tính lại tạm tính, tổng, trạng thái thanh toán. Tự sao lưu 2 bảng hóa đơn trước khi sửa. | `python3 tools/fix_invoice_rounding.py` → `--apply` |

Sửa lẻ từng dòng phiếu đã lập: nút ✏ trong chi tiết phiếu nhập/xuất (Admin/BGĐ/Thủ kho tổng, bắt buộc ghi lý do, có nhật ký).

## 2.7 Thông báo đẩy (Firebase)

1. Khóa service account đặt tại `/opt/wms/firebase-service-account.json`, `chmod 600`, **không commit** (đã chặn trong `.gitignore`).
2. `pip install firebase-admin` → restart app.
3. Kiểm tra: app di động › tab **Thêm** › **Bật & gửi thử thông báo**.

Thiếu khóa hoặc thư viện → hệ thống tự tắt đẩy, mọi chức năng khác chạy bình thường. Khóa đã từng gửi qua kênh không an toàn cần **xóa và tạo khóa mới** trên Google Cloud.

## 2.8 Xử lý sự cố thường gặp

| Hiện tượng | Nguyên nhân / cách xử lý |
|---|---|
| Trang/API mới báo 404 | Chưa `git pull` hoặc chưa restart dịch vụ |
| App báo "Máy chủ chưa có chức năng này (404)" | Như trên — máy chủ cũ hơn app |
| Giờ trên phiếu lệch 7 tiếng | Dữ liệu trước khi đổi múi giờ → chạy `tools/fix_timezone.py` |
| Số lượng 0,01 / 0,09 "Cái" | Chạy `tools/fix_fraction_qty.py` hoặc sửa bằng nút ✏ |
| Build APK lỗi `notification_icon` | Đã sửa ở PR #23 (plugin `withNotificationIcon`) |
| Không nhận thông báo đẩy | Kiểm tra file khóa, `firebase-admin`, quyền thông báo trên điện thoại; token hỏng được tự xóa |
| Lỗi "Illegal mix of collations" khi tự viết SQL | Bảng tạo ở thời điểm khác nhau có collation khác nhau — tránh JOIN chuỗi giữa bảng cũ/mới hoặc ép `COLLATE` |

## 2.9 Tên miền riêng cho portal khách hàng (cskh.lewutech.vn)

Portal chạy chung ứng dụng với hệ thống nội bộ. Khi truy cập bằng tên miền portal, ứng dụng **chỉ mở portal**: `https://cskh.lewutech.vn/` tự chuyển tới `/portal`; `/wms`, `/crm`, `/ticket`, `/home`, `/api/v1`… trả **404** (không lộ trang đăng nhập nhân viên ra ngoài). Chỉ còn mở `/portal…`, `/brand/logo`, `/wms/assets/…` (icon), `/robots.txt`.

**Bước 1 — DNS** (nơi quản lý tên miền lewutech.vn): tạo bản ghi `A` `cskh` → IP công khai đang nhận web (cổng 80/443 chuyển vào reverse proxy). Kiểm tra: `nslookup cskh.lewutech.vn`.

**Bước 2 — Reverse proxy** (máy 192.168.100.252). Ví dụ Nginx:

```nginx
server {
    listen 80;
    server_name cskh.lewutech.vn;
    location /.well-known/acme-challenge/ { root /var/www/html; }
    location / { return 301 https://$host$request_uri; }
}
server {
    listen 443 ssl http2;
    server_name cskh.lewutech.vn;
    ssl_certificate     /etc/letsencrypt/live/cskh.lewutech.vn/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/cskh.lewutech.vn/privkey.pem;
    add_header Strict-Transport-Security "max-age=31536000" always;
    client_max_body_size 12m;                       # tệp đính kèm yêu cầu ≤ 10 MB

    location / {
        proxy_pass http://192.168.100.250:5005;
        proxy_http_version 1.1;
        proxy_set_header Host $host;                # BẮT BUỘC: ứng dụng nhận diện tên miền portal qua Host
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 120s;
    }
}
```

Cấp chứng chỉ: `sudo certbot certonly --webroot -w /var/www/html -d cskh.lewutech.vn` (hoặc `sudo certbot --nginx -d cskh.lewutech.vn`), rồi `sudo nginx -t && sudo systemctl reload nginx`. Nếu dùng **Nginx Proxy Manager**: thêm Proxy Host `cskh.lewutech.vn` → `http://192.168.100.250:5005`, bật *Block Common Exploits*, thẻ SSL chọn *Request a new SSL Certificate* + *Force SSL* + *HTTP/2*.

**Bước 3 — Trong hệ thống** (Cấu hình chung › Công ty & logo): *Tên miền riêng cho portal* = `cskh.lewutech.vn`; *Địa chỉ web công khai* = `https://cskh.lewutech.vn` (liên kết trong email xác nhận / đặt lại mật khẩu dùng địa chỉ này). Hoặc đặt biến môi trường `WMS_PORTAL_HOSTS` / `WMS_PUBLIC_URL` trong override systemd rồi restart.

**App khách hàng** dùng cùng tên miền (`/portal/api/v1`, `/portal/app`) — không cần cấu hình thêm. Nginx của tên miền **nội bộ** cần `client_max_body_size 200m;` để Quản trị tải file APK lên (Cấu hình chung › App khách hàng).

**Kiểm tra:** mở `https://cskh.lewutech.vn` → vào portal; `https://cskh.lewutech.vn/wms/login` → 404; đăng ký thử 1 tài khoản, email xác nhận phải có liên kết `https://cskh.lewutech.vn/portal/verify/…`.

