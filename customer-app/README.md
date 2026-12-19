# LewuTech CSKH — app khách hàng (Android & iOS)

App di động dành cho **khách hàng**, cùng chức năng với portal web `https://cskh.lewutech.vn/portal`:
đăng ký / đăng nhập, gửi yêu cầu (mua dịch vụ, dùng thử, báo sự cố, khiếu nại, góp ý) kèm ảnh / tệp,
theo dõi trạng thái, đọc phản hồi, đánh giá sao; xem hợp đồng và ticket hỗ trợ khi tài khoản đã liên kết
khách hàng; nhận **thông báo đẩy** khi yêu cầu có phản hồi hoặc đổi trạng thái.

React Native + Expo SDK 58 (expo-router, TypeScript). Package / bundle: `vn.lewutech.cskh`.
Máy chủ: API `/portal/api/v1` trong `../lwt/portal/api.py` (xem `docs/05-api.md` §5.4).

> App nhân viên là thư mục `../mobile/` (package `vn.lewutech.ops`) — hai app độc lập, dùng chung bảng màu và
> bộ thành phần giao diện (`src/components/ui.tsx` chép từ app nhân viên).

## Cấu trúc

```
src/app/login.tsx, register.tsx, forgot.tsx    Đăng nhập (giữ logo 1,5 giây để đổi máy chủ khi thử nghiệm), đăng ký, quên mật khẩu
src/app/(tabs)/index.tsx      Trang chủ: lối tắt 5 loại yêu cầu, số yêu cầu đang xử lý / đã xử lý, yêu cầu gần đây, ticket
src/app/(tabs)/requests.tsx   Yêu cầu của tôi (lọc theo trạng thái)
src/app/(tabs)/services.tsx   Dịch vụ của tôi: hợp đồng + ticket hỗ trợ (khi đã liên kết khách hàng)
src/app/(tabs)/account.tsx    Tài khoản: hồ sơ, đổi mật khẩu, ngôn ngữ, hotline / email / website công ty, đăng xuất
src/app/request/new.tsx       Gửi yêu cầu (chụp ảnh / chọn ảnh / chọn tệp ≤ 10 MB)
src/app/request/[id].tsx      Chi tiết yêu cầu, phản hồi, tệp đính kèm, đánh giá 1–5 sao
src/lib/api.ts                Gọi API (Bearer token, X-Lang), lưu phiên trong SecureStore
src/lib/i18n.tsx              Cấu hình từ máy chủ (/config): thương hiệu, ngôn ngữ, bản dịch, loại yêu cầu, dịch vụ
src/lib/auth.tsx, push.ts     Phiên đăng nhập; thông báo đẩy Firebase
```

**Ngôn ngữ:** bản dịch lấy từ máy chủ (Cấu hình chung › Ngôn ngữ) và ghi đè bản mặc định trong `i18n.tsx`
→ sửa câu chữ hoặc thêm ngôn ngữ không cần build lại app. **Logo / tên / hotline** cũng lấy từ Cấu hình chung
(logo SVG không hiển thị được trên app → app dùng chữ viết tắt; nên tải logo PNG).

## Chạy thử khi phát triển

```bash
cd customer-app
npm install
npx expo start        # Expo Go hoặc development build
npm run typecheck
```

Máy chủ mặc định ở `app.json → expo.extra.defaultServerUrl` (`https://cskh.lewutech.vn`). Khi thử với máy chủ
khác: ở màn đăng nhập **giữ logo 1,5 giây** → nhập địa chỉ → Lưu.

## Build trên GitHub

Workflow `.github/workflows/customer-app-build.yml` (tab **Actions → Build app khách hàng**):

- Chỉ chạy khi bấm *Run workflow* (nhánh `main`) — không tự build khi merge, để tiết kiệm phút GitHub Actions.
- Kết quả: `LewuTech-CSKH-x.y.z-bN.apk` ở **Releases** (tag `cskh-bN`; không đánh dấu *Latest* để không lẫn với app nhân viên).
- Biến tùy chọn `CUSTOMER_SERVER_URL` (Settings → Secrets and variables → Actions → Variables) để đổi máy chủ mặc định.
- Khóa ký: dùng chung các secret `ANDROID_KEYSTORE_*` với app nhân viên (nếu đã khai).

### Phát hành cho khách hàng

Repo là **private** nên khách không tải được từ GitHub. Sau mỗi bản build:

1. Releases → **LewuTech CSKH …** → tải file `.apk`.
2. Web nội bộ: **Hệ thống › Cấu hình chung › App khách hàng** → chọn file → **Phát hành**.
3. Khách tải tại `https://cskh.lewutech.vn/portal/app` hoặc nút **Tải app Android** trên trang chủ portal.

Nginx của tên miền **nội bộ** (nơi quản trị tải file lên) cần `client_max_body_size 200m;`.

## Thông báo đẩy (Firebase)

1. Firebase console → **cùng dự án** với app nhân viên → *Add app* → Android, package `vn.lewutech.cskh` → tải `google-services.json`.
2. GitHub → Settings → Secrets → Actions → secret **`CUSTOMER_GOOGLE_SERVICES_JSON`** = toàn bộ nội dung file đó
   (hoặc chép file vào `customer-app/google-services.json` rồi commit như app nhân viên).
3. Build lại. Máy chủ không cần cấu hình thêm: dùng chung service account Firebase đã có (`WMS_FIREBASE_CREDENTIALS`).

Thiếu file cấu hình → app vẫn build và chạy, chỉ không có thông báo đẩy.

## iOS

Build trực tiếp trên GitHub-hosted macOS runner, không cần máy Mac cá nhân và không cần Expo EAS. Cấu hình Apple signing + App Store Connect API theo [`../docs/IOS-GITHUB-ACTIONS.md`](../docs/IOS-GITHUB-ACTIONS.md), sau đó vào **Actions → Build iOS - App Store Connect → Run workflow → customer**.
