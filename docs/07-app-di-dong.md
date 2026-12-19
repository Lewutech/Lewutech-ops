# 7. App di động (Android & iOS)

Chi tiết cài đặt/build: [`mobile/README.md`](../mobile/README.md). Phần này tóm tắt kiến trúc.

## 7.1 Tổng quan
- **App native** React Native + Expo SDK 58 (không dùng WebView), expo-router, TypeScript. Package/bundle: `vn.lewutech.ops`, phiên bản `1.4.0`.
- Gọi API máy chủ bằng token Bearer (`src/lib/api.ts`); địa chỉ máy chủ nhập lúc đăng nhập hoặc điền sẵn qua biến `MOBILE_SERVER_URL` khi build.
- Lỗi 404 từ máy chủ hiển thị "Máy chủ chưa có chức năng này – cần cập nhật máy chủ".

## 7.2 Cấu trúc `mobile/src`
```
app/(tabs)/        Trang chủ, Công việc, Kho, Mua hàng, Kinh doanh, Duyệt, Thêm (ẩn/hiện theo vai trò)
app/wo/            Chi tiết WO, nghiệm thu
app/form/          Form tạo: khách hàng, liên hệ, báo giá (+ dòng), hợp đồng, WO KD, WO kỹ thuật, ticket, PR, PO,
                   hóa đơn NCC, thanh toán, trả NCC, phiếu nhập/xuất, thay thiết bị
app/list/[kind]    Danh sách chứng từ (báo giá, HĐ, WO KD, ticket, phiếu nhập/xuất có bộ lọc & quét mã)
app/doc/[type]/[id] Chi tiết chứng từ + thao tác duyệt
app/stocktake/     Kiểm kê: danh sách, chi tiết (quét liên tục bằng camera, nhập số đếm, duyệt)
app/admin/         Quản trị danh mục (cảnh báo trùng vật tư, hiện mã), nhật ký
app/dashboard/[kind] Dashboard kinh doanh / kỹ thuật / kho (vị trí thiết bị) / hỗ trợ
app/serial.tsx     Tra cứu serial: vị trí, KTV, khách hàng, WO, lịch sử
components/        ui.tsx (Screen, Card có tiêu đề, Btn, ListItem có overline/badges/info, Stat, Notice, InfoLine, Badge…),
                   form.tsx (Picker, NumField, Chips…), PushManager
lib/               api, auth, theme, scan, push, useApi, catalog
```

**Giao diện (từ 1.5.0):** bảng màu trong `lib/theme.ts` đồng bộ với web (`ui/theme.css`), có chế độ tối theo hệ điều hành. Icon dùng Ionicons; các thành phần chung tự chọn bản nét mảnh (`-outline`) qua `ol()` để đồng nhất. Chữ dùng font hệ thống (Roboto / SF Pro), độ đậm tối đa 700.

**Trang chủ & phiên (từ 1.6.0):** Trang chủ hiện số liệu nhanh và các **phân hệ** (Kinh doanh, Kỹ thuật & Hỗ trợ, Kho vật tư, Mua hàng, Phê duyệt, Danh mục & Hệ thống) theo quyền. App tự đăng xuất sau `idle_timeout` giây (máy chủ trả trong `/api/v1/me`, mặc định 300) không chạm/gõ (`lib/activity.ts`, kiểm tra cả khi quay lại từ nền hoặc mở lại app); máy chủ cũng từ chối token quá hạn (`401 session_idle`).

## 7.3 Build & phát hành
- GitHub Actions `mobile-build.yml`: Node 22 + JDK 17 → `npm ci` → `tsc` → `expo prebuild` → `gradlew assembleRelease` → đăng APK lên **Releases** (tag `mobile-b<số lần chạy>`). Chạy khi merge thay đổi trong `mobile/` vào `main` hoặc bấm tay.
- iOS: workflow `.github/workflows/ios-appstore.yml` chạy trên GitHub-hosted macOS, tạo IPA và upload App Store Connect/TestFlight; không cần máy Mac cá nhân hoặc Expo EAS. Cấu hình xem [`IOS-GITHUB-ACTIONS.md`](IOS-GITHUB-ACTIONS.md).
- Kiểm tra trước khi merge: chờ job *Android APK* xanh.

## 7.4 Thông báo đẩy
- `@react-native-firebase/app` + `messaging` 27.1.0; `index.js` đăng ký xử lý nền; `app.config.js` chỉ bật Firebase khi có `google-services.json` / `GoogleService-Info.plist`.
- Plugin `plugins/withNotificationIcon.js`: icon thông báo đơn sắc + màu `#2563EB` (sửa lỗi build AAPT).
- iOS: `useFrameworks: dynamic`, deployment target 16.4.
- Máy chủ đẩy qua `PUSH_HOOK` khi `notify()` chạy; bấm thông báo mở đúng màn hình (`link`).
- **Cấu hình & kiểm tra trên web** (12/2026): *Cấu hình chung › 🔔 Thông báo đẩy* (`lwt/system/push_admin.py`, `ui/push_settings.html`) — trạng thái firebase-admin, tải lên khóa service account (lưu `WMS_FIREBASE_CREDENTIALS` hoặc `/opt/wms/firebase-service-account.json`, quyền 600, nạp lại ngay qua `fcm_reload`; không bao giờ trả khóa ra web), cảnh báo khóa khác dự án với `google-services.json`, trạng thái file cấu hình từng app / nền tảng, danh sách thiết bị (gỡ), gửi thử tới 1 người, lỗi gửi gần nhất (`mobile_push_tokens.last_error`).
- **Tin nhắn chat**: tin mới đẩy tới thành viên chưa tắt thông báo phòng (tùy chọn riêng / nhóm ở trang trên); bị nhắc tên đi qua `notify()`. Bấm thông báo chat trên app nhân viên mở trang `/chat` trên trình duyệt (app chưa có màn hình chat).
- **Bổ sung app vào Firebase**: Android app `vn.lewutech.cskh` → secret `CUSTOMER_GOOGLE_SERVICES_JSON`; iOS: khóa APNs (.p8) tải lên Firebase › Cloud Messaging; `GoogleService-Info.plist` của từng bundle ID đưa vào GitHub Secrets `STAFF_GOOGLE_SERVICE_INFO_PLIST_BASE64` / `CUSTOMER_GOOGLE_SERVICE_INFO_PLIST_BASE64` (base64). Apple signing và App Store Connect secrets xem `IOS-GITHUB-ACTIONS.md`.

## 7.6 App khách hàng "LewuTech CSKH" (`customer-app/`)

App riêng cho khách hàng (package `vn.lewutech.cskh`), chi tiết build / phát hành: [`customer-app/README.md`](../customer-app/README.md).

- Cùng chức năng portal web: đăng ký / đăng nhập email, quên mật khẩu, gửi 5 loại yêu cầu kèm ảnh chụp / tệp, theo dõi & đánh giá,
  hợp đồng + ticket khi đã liên kết khách hàng, hồ sơ, đổi mật khẩu, ngôn ngữ, gọi hotline.
- API `/portal/api/v1` (05-api §5.4); máy chủ mặc định `https://cskh.lewutech.vn` (biến build `CUSTOMER_SERVER_URL`).
- Bản dịch, logo, hotline lấy từ Cấu hình chung khi mở app — không cần build lại khi đổi.
- Thông báo đẩy: thêm Android app `vn.lewutech.cskh` vào **cùng dự án Firebase**, secret `CUSTOMER_GOOGLE_SERVICES_JSON`; máy chủ dùng chung service account.
- Build: `customer-app-build.yml` → Releases tag `cskh-bN`. Repo private → quản trị đưa APK lên **Cấu hình chung › App khách hàng**, khách tải ở `/portal/app`.
- Giao diện dùng chung bảng màu / thành phần với app nhân viên (`src/lib/theme.ts`, `src/components/ui.tsx`).

> **Build app chỉ chạy khi bấm tay** (12/2026, tiết kiệm phút GitHub Actions): Actions → *Build app di động* / *Build app khách hàng* → Run workflow (nhánh `main`). Merge PR không tự build APK nữa; bộ test (`tests.yml`) vẫn tự chạy cho mọi PR.
