// Không liên kết module native Firebase cho nền tảng chưa có file cấu hình
// (tránh app lỗi khi khởi động trên bản build chưa bật thông báo đẩy).
const fs = require('fs');
const path = require('path');

const hasAndroid = fs.existsSync(path.join(__dirname, 'google-services.json'));
const hasIOS = fs.existsSync(path.join(__dirname, 'GoogleService-Info.plist'));
const off = { android: hasAndroid ? undefined : null, ios: hasIOS ? undefined : null };
const platforms = Object.fromEntries(Object.entries(off).filter(([, v]) => v === null));

module.exports = {
  dependencies: Object.keys(platforms).length ? {
    '@react-native-firebase/app': { platforms },
    '@react-native-firebase/messaging': { platforms },
  } : {},
};
