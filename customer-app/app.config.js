// Cấu hình động: chỉ bật Firebase (thông báo đẩy) khi có file cấu hình.
//   Android: customer-app/google-services.json      (Firebase console → Project settings → Android app vn.lewutech.cskh)
//   iOS:     customer-app/GoogleService-Info.plist  (Firebase console → iOS app vn.lewutech.cskh)
// Thêm app vào CÙNG dự án Firebase với app nhân viên — máy chủ dùng chung 1 service account để gửi.
// Thiếu file nào thì nền tảng đó build như cũ, không có thông báo đẩy.
const fs = require('fs');
const path = require('path');

module.exports = ({ config }) => {
  const hasAndroid = fs.existsSync(path.join(__dirname, 'google-services.json'));
  const hasIOS = fs.existsSync(path.join(__dirname, 'GoogleService-Info.plist'));
  if (!hasAndroid && !hasIOS) return config;

  config.plugins = [...(config.plugins || [])];
  if (hasAndroid) {
    config.android = { ...config.android, googleServicesFile: './google-services.json',
      permissions: Array.from(new Set([...(config.android?.permissions || []), 'POST_NOTIFICATIONS'])) };
  }
  if (hasIOS) {
    config.ios = {
      ...config.ios,
      googleServicesFile: './GoogleService-Info.plist',
      entitlements: { ...(config.ios?.entitlements || {}), 'aps-environment': 'production' },
      infoPlist: { ...(config.ios?.infoPlist || {}), UIBackgroundModes: ['remote-notification'] },
    };
  }
  config.plugins.push(
    '@react-native-firebase/app',
    '@react-native-firebase/messaging',
    ['./plugins/withNotificationIcon', { icon: './assets/android-icon-monochrome.png', color: '#2563EB' }],
    ['expo-build-properties', { ios: { useFrameworks: 'dynamic', deploymentTarget: '16.4' }, android: { minSdkVersion: 24 } }],
  );
  return config;
};
