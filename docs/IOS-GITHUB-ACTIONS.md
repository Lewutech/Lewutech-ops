# Build iOS bằng GitHub Actions (không cần máy Mac cá nhân)

Repo có hai app iOS riêng:

| Lựa chọn trong Actions | Thư mục | Bundle ID |
|---|---|---|
| `staff` | `mobile/` | `vn.lewutech.ops` |
| `customer` | `customer-app/` | `vn.lewutech.cskh` |

Workflow `.github/workflows/ios-appstore.yml` dùng GitHub-hosted `macos-latest`, chạy Expo prebuild + CocoaPods + Xcode archive/export, sau đó upload IPA lên App Store Connect bằng Transporter. Không dùng Expo EAS và không yêu cầu máy Mac cá nhân. Hai app có thể build đồng thời bằng lựa chọn `both`.

## 1. Tạo cấu hình Apple (thực hiện một lần)

1. Trong Apple Developer, xác nhận hai App IDs đã tồn tại và đúng Bundle ID ở bảng trên.
2. Tạo một **Apple Distribution** certificate. Export certificate cùng private key thành file `.p12`, đặt mật khẩu mạnh.
3. Tạo **App Store provisioning profile** riêng cho từng Bundle ID, dùng certificate ở bước 2. Profile phải có App ID chính xác, không dùng wildcard. Nếu app cần push notification, bật capability Push Notifications trước khi tạo lại profile.
4. Trong App Store Connect, tạo hai app record riêng, mỗi app gắn đúng Bundle ID.
5. Trong App Store Connect → Users and Access → Integrations → App Store Connect API, tạo API key có quyền **App Manager** (hoặc Admin). Tải file `.p8` một lần và lưu an toàn; ghi lại Key ID và Issuer ID.

## 2. Tạo GitHub Actions Secrets

Trong repo GitHub mới: **Settings → Secrets and variables → Actions → New repository secret**.

| Secret | Giá trị |
|---|---|
| `IOS_TEAM_ID` | Apple Team ID (10 ký tự) |
| `IOS_DISTRIBUTION_CERTIFICATE_P12_BASE64` | Nội dung base64 của file `.p12` |
| `IOS_DISTRIBUTION_CERTIFICATE_PASSWORD` | Mật khẩu đã đặt khi export `.p12` |
| `IOS_STAFF_PROVISIONING_PROFILE_BASE64` | Provisioning profile App Store của `vn.lewutech.ops`, dạng base64 |
| `IOS_CUSTOMER_PROVISIONING_PROFILE_BASE64` | Provisioning profile App Store của `vn.lewutech.cskh`, dạng base64 |
| `APP_STORE_CONNECT_KEY_ID` | Key ID của API key |
| `APP_STORE_CONNECT_ISSUER_ID` | Issuer ID của API key |
| `APP_STORE_CONNECT_PRIVATE_KEY` | Toàn bộ nội dung file `.p8`, gồm cả dòng BEGIN/END PRIVATE KEY |

Tạo base64 trên Windows PowerShell:

```powershell
[Convert]::ToBase64String([IO.File]::ReadAllBytes("distribution.p12")) | Set-Clipboard
```

Dán clipboard vào `IOS_DISTRIBUTION_CERTIFICATE_P12_BASE64`. Làm tương tự với từng file `.mobileprovision` để điền hai secrets provisioning profile. Không commit các file `.p12`, `.p8`, `.mobileprovision` hoặc mật khẩu vào Git.

## 3. GitHub Actions Variables

Trong **Settings → Secrets and variables → Actions → Variables**, có thể tạo:

| Variable | Giá trị gợi ý |
|---|---|
| `MOBILE_SERVER_URL` | URL API mặc định của app nhân viên; để trống nếu app tự yêu cầu người dùng nhập |
| `CUSTOMER_SERVER_URL` | `https://cskh.lewutech.vn` hoặc URL portal CSKH thực tế |

## 4. Firebase push notification (tùy chọn)

Nếu muốn thông báo đẩy trên iOS, tạo Firebase iOS app đúng Bundle ID cho từng app, tải `GoogleService-Info.plist`, chuyển nội dung sang base64 và tạo:

- `STAFF_GOOGLE_SERVICE_INFO_PLIST_BASE64`
- `CUSTOMER_GOOGLE_SERVICE_INFO_PLIST_BASE64`

Đồng thời cấu hình APNs Auth Key trong Firebase Cloud Messaging và bật Push Notifications capability cho App IDs/provisioning profiles. Nếu không khai báo hai secrets Firebase, workflow vẫn build app nhưng không tích hợp cấu hình Firebase iOS.

## 5. Chạy build và kiểm tra

1. Mở tab **Actions** của repo.
2. Chọn **Build iOS - App Store Connect** → **Run workflow**.
3. Chọn `staff`, `customer` hoặc `both`.
4. Chờ các job macOS hoàn tất. Mỗi job upload IPA lên App Store Connect và lưu thêm IPA trong workflow Artifacts (30 ngày).
5. Vào App Store Connect → Apps → chọn app → TestFlight. Bản build có thể cần Apple xử lý trước khi xuất hiện; hoàn tất export compliance và thông tin kiểm thử nếu được hỏi.

## 6. Khi chuyển source sang tài khoản GitHub khác

Workflow không gắn cứng với username/owner của repo. Sau khi import/push source vào repo mới, cần tạo lại toàn bộ repository Secrets và Variables ở mục 2–4 vì GitHub không chuyển secrets khi tải ZIP hoặc chuyển repo thủ công. Cũng cần bảo đảm tài khoản GitHub mới có quyền chạy Actions và quota/phút macOS phù hợp.

## Ghi chú

- Workflow build iOS độc lập với hai workflow Android hiện có.
- `ios.buildNumber` được đặt theo `github.run_id` (mã chạy duy nhất của GitHub, thường lớn hơn số build cũ). Nếu Apple báo build number không hợp lệ hoặc đã tồn tại, cần tăng/điều chỉnh build number trước lần chạy tiếp theo.
- Workflow chỉ upload build lên App Store Connect/TestFlight; không tự gửi app đi App Review. Việc điền metadata, ảnh chụp màn hình, privacy details, age rating và bấm Submit for Review vẫn thực hiện trong App Store Connect.
- Không gửi certificate, private key, API `.p8`, mật khẩu hoặc provisioning profile qua chat/email công khai.
