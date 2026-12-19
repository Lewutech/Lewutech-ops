# LewuTech Mobile (Android & iOS)

App di động cho hệ thống LewuTech WMS/CRM/Ticket — React Native + Expo (SDK 58, expo-router).
App dùng chung toàn bộ API của web, xác thực bằng **token Bearer** (`/api/v1/auth/login`, hạn 60 ngày,
tự hết hiệu lực khi đổi mật khẩu). Phía máy chủ nằm ở `../mobile_api.py`.

## Chức năng v1

| Nhóm | Màn hình |
|---|---|
| Kỹ thuật viên | Danh sách WO (của tôi / quá hạn / chờ điều chuyển), chi tiết WO, gọi KH, chỉ đường, **Bắt đầu**, chụp ảnh hiện trường, biên bản bàn giao (ảnh/PDF), dời lịch hẹn, trả kết quả khảo sát, **nghiệm thu + khai báo vật tư** từ kho của mình |
| Thủ kho | Tra serial bằng **quét mã vạch/QR**, tồn kho, **nhận / từ chối phiếu điều chuyển**, **lập phiếu nhập kho theo PO** (quét serial liên tục) |
| Kinh doanh | Tìm khách hàng (liên hệ, địa điểm, báo giá, HĐ, WO), danh sách báo giá / hợp đồng / WO KD, Dashboard kinh doanh |
| Quản lý / Duyệt | Tab **Duyệt** gom mọi việc chờ duyệt: báo giá, WO KD, hợp đồng, PR, PO, hóa đơn NCC — Duyệt/Từ chối ngay trên điện thoại; Dashboard kỹ thuật (SLA WO) |
| Chung | Trang chủ theo vai trò, thông báo, xem nhanh mọi chứng từ (dùng API quick-view của web) |

Các tab tự ẩn/hiện theo vai trò và module của tài khoản.

## Chạy thử khi phát triển

```bash
cd mobile
npm install
npx expo start          # quét QR bằng app Expo Go (Android/iOS) hoặc development build
```

Lần đầu mở app, nhập **địa chỉ máy chủ** (VD `https://wms.lewutech.vn` hoặc `http://<IP-VPS>:5005`),
rồi tên đăng nhập / mật khẩu như trên web. Có thể đặt sẵn máy chủ mặc định ở `app.json → expo.extra.defaultServerUrl`.

> iOS chặn HTTP thường — máy chủ cho iPhone nên chạy **HTTPS** (Nginx + Let's Encrypt trước cổng 5005).

Kiểm tra kiểu: `npm run typecheck`.

## Build tự động trên GitHub (khuyên dùng)

Workflow `.github/workflows/mobile-build.yml` tự build app, không cần cài gì trên máy tính:

- **Android (APK):** chỉ chạy khi bấm tay (tiết kiệm phút GitHub Actions) ở
  tab **Actions → Build app di động → Run workflow** (nhánh `main`). Khoảng 15–25 phút sau, file
  `LewuTech-x.y.z-bN.apk` xuất hiện ở mục **Releases** của repo → tải về điện thoại và cài.
  Trên PR thì APK nằm ở phần *Artifacts* của lần chạy (để thử trước khi merge).
- **Máy chủ điền sẵn:** Settings → Secrets and variables → Actions → tab *Variables* → thêm
  `MOBILE_SERVER_URL` (VD `https://wms.lewutech.vn`). Không đặt thì người dùng tự nhập lúc đăng nhập.
- **Khoá ký riêng (nên làm trước khi phát hành rộng):** mặc định APK ký bằng khoá debug chung
  (đủ cho nội bộ, cài đè được giữa các bản). Muốn dùng khoá riêng, tạo keystore một lần:
  `keytool -genkeypair -v -keystore lewutech.keystore -alias lewutech -keyalg RSA -keysize 2048 -validity 10000`
  rồi thêm các *Secrets*: `ANDROID_KEYSTORE_BASE64` (= `base64 -w0 lewutech.keystore`),
  `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS`, `ANDROID_KEY_PASSWORD`.
  Lưu ý: đổi khoá thì phải gỡ bản cũ rồi cài lại một lần.
- **iOS (App Store / TestFlight):** build trực tiếp trên GitHub-hosted macOS runner, không cần máy Mac cá nhân và không cần Expo EAS. Cấu hình Apple signing + App Store Connect API theo [`docs/IOS-GITHUB-ACTIONS.md`](../docs/IOS-GITHUB-ACTIONS.md), sau đó vào **Actions → Build iOS - App Store Connect → Run workflow → staff**.

## Thông báo đẩy (Firebase Cloud Messaging) – Android & iOS

Mỗi khi hệ thống tạo thông báo (giao WO, PR/WO chờ duyệt, PO chờ nhập kho, phân công ticket...), máy chủ đẩy luôn xuống điện thoại của người nhận. Bấm vào thông báo sẽ mở đúng màn hình trên app.

**Thiết lập một lần:**
1. **Firebase console** (console.firebase.google.com) → tạo project (vd `lewutech-ops`).
2. **Android:** Add app → Android, package `vn.lewutech.ops` → tải `google-services.json`.
3. **iOS** (cần Apple Developer):
   - Add app → iOS, bundle ID `vn.lewutech.ops` → tải `GoogleService-Info.plist`.
   - Trên developer.apple.com tạo **APNs Auth Key (.p8)**.
   - Firebase → Project settings → Cloud Messaging → *Apple app configuration* → tải key .p8 lên (kèm Key ID, Team ID).
4. **Đưa file cấu hình vào bản build**, chọn 1 trong 2 cách:
   - Commit `mobile/google-services.json` và `mobile/GoogleService-Info.plist` vào repo. Đây là cấu hình phía app, không phải khóa bí mật.
   - Hoặc GitHub → Settings → Secrets → Actions: `GOOGLE_SERVICES_JSON`, `GOOGLE_SERVICE_INFO_PLIST` (dán nguyên nội dung file).
5. **Máy chủ** (VPS):
   - Firebase → Project settings → *Service accounts* → *Generate new private key* → lưu thành `/opt/wms/firebase-service-account.json`. **KHÔNG commit**, file này đã nằm trong `.gitignore`.
   - `pip install firebase-admin` rồi khởi động lại app web.
6. Build bản app mới (Actions → Build app di động → Run workflow) rồi cài. Mở app → tab **Thêm** → **Bật & gửi thử thông báo**.

Chưa có file cấu hình thì app vẫn build và chạy bình thường, chỉ là chưa có thông báo đẩy. Thiết bị tự hủy đăng ký khi đăng xuất; token hỏng được máy chủ tự xóa.

## Build bằng EAS từ máy tính (tuỳ chọn)

```bash
npm install -g eas-cli
eas login                       # tài khoản expo.dev của công ty
eas init                        # gắn projectId vào app.json (chạy 1 lần)

# Android: file APK cài trực tiếp
eas build --profile preview --platform android

# iOS: cần Apple Developer Program, sau đó đưa lên TestFlight
eas build --profile production --platform ios
eas submit --platform ios
```

- `preview` → APK nội bộ (gửi link tải cho nhân viên).
- `production` → AAB (Google Play) / IPA (App Store, TestFlight), tự tăng số build.
- Định danh gói: `vn.lewutech.ops` (Android & iOS).

## Triển khai máy chủ

Sau khi `git pull` trên VPS phải **khởi động lại app** (mobile_api.py được nạp cùng app.py):

```bash
cd /opt/wms && git pull && sudo systemctl restart wms   # hoặc cách restart đang dùng
curl -s http://127.0.0.1:5005/api/v1/ping               # → {"ok": true, ...}
```

## Cấu trúc

```
src/app/            màn hình (expo-router, theo file)
  (tabs)/           Trang chủ · Công việc · Kho · Kinh doanh · Duyệt · Thêm
  wo/               chi tiết WO, nghiệm thu
  inbound-po/       nhập kho theo PO
  doc/[type]/[id]   xem nhanh chứng từ
  dashboard/[kind]  sales | tech
src/lib/            api (token, upload), auth, theme, quét mã
src/components/ui   thành phần giao diện dùng chung
```

## Dự kiến v2

Chữ ký điện tử biên bản trên màn hình, chế độ offline cho kỹ thuật viên.
