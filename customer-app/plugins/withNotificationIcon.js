// Tạo tài nguyên icon + màu cho thông báo Android mà plugin
// @react-native-firebase/messaging khai báo trong AndroidManifest
// (drawable/notification_icon, color/notification_icon_color).
const fs = require('fs');
const path = require('path');
const { withDangerousMod, withAndroidColors, withAndroidManifest, AndroidConfig } = require('expo/config-plugins');

module.exports = function withNotificationIcon(config, { icon, color = '#2563EB' }) {
  config = withAndroidManifest(config, (c) => {
    const app = AndroidConfig.Manifest.getMainApplicationOrThrow(c.modResults);
    AndroidConfig.Manifest.addMetaDataItemToMainApplication(app, 'com.google.firebase.messaging.default_notification_icon', '@drawable/notification_icon', 'resource');
    AndroidConfig.Manifest.addMetaDataItemToMainApplication(app, 'com.google.firebase.messaging.default_notification_color', '@color/notification_icon_color', 'resource');
    // Thư viện RNFB messaging cũng khai báo 2 meta-data này -> ghi đè khi gộp manifest
    c.modResults.manifest.$['xmlns:tools'] = c.modResults.manifest.$['xmlns:tools'] || 'http://schemas.android.com/tools';
    for (const m of app['meta-data'] || []) {
      if (/default_notification_(icon|color)$/.test(m.$['android:name'])) m.$['tools:replace'] = 'android:resource';
    }
    return c;
  });
  config = withAndroidColors(config, (c) => {
    c.modResults = AndroidConfig.Colors.assignColorValue(c.modResults, { name: 'notification_icon_color', value: color });
    return c;
  });
  return withDangerousMod(config, ['android', async (c) => {
    const res = path.join(c.modRequest.platformProjectRoot, 'app', 'src', 'main', 'res', 'drawable');
    fs.mkdirSync(res, { recursive: true });
    fs.copyFileSync(path.join(c.modRequest.projectRoot, icon), path.join(res, 'notification_icon.png'));
    return c;
  }]);
};
