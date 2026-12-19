/**
 * Thông báo đẩy qua Firebase Cloud Messaging (Android & iOS).
 * Bản build chưa cấu hình Firebase (thiếu google-services.json / GoogleService-Info.plist)
 * thì module native không được liên kết → mọi hàm ở đây tự bỏ qua, app vẫn chạy bình thường.
 */
import { PermissionsAndroid, Platform } from 'react-native';
import Constants from 'expo-constants';
import { api } from './api';

type RemoteMessage = { notification?: { title?: string; body?: string }; data?: Record<string, any> };
let M: any = null;
try {
  // getApp() báo lỗi nếu module native chưa liên kết hoặc chưa có file cấu hình Firebase
  require('@react-native-firebase/app').getApp();
  M = require('@react-native-firebase/messaging');
} catch { M = null; }

export const pushAvailable = () => !!M;
const msg = () => M.getMessaging();
let lastToken: string | null = null;

export async function registerPush(): Promise<{ ok: boolean; reason?: string }> {
  if (!M) return { ok: false, reason: 'Bản app này chưa bật Firebase' };
  try {
    if (Platform.OS === 'android' && Number(Platform.Version) >= 33) {
      const r = await PermissionsAndroid.request(PermissionsAndroid.PERMISSIONS.POST_NOTIFICATIONS);
      if (r !== PermissionsAndroid.RESULTS.GRANTED) return { ok: false, reason: 'Bạn chưa cho phép thông báo' };
    }
    if (Platform.OS === 'ios') {
      const st = await M.requestPermission(msg());
      if (st !== 1 && st !== 2) return { ok: false, reason: 'Bạn chưa cho phép thông báo' };
      if (M.registerDeviceForRemoteMessages && M.isDeviceRegisteredForRemoteMessages && !M.isDeviceRegisteredForRemoteMessages(msg()))
        await M.registerDeviceForRemoteMessages(msg());
    }
    const token: string = await M.getToken(msg());
    if (!token) return { ok: false, reason: 'Không lấy được mã thiết bị' };
    lastToken = token;
    await api('/api/v1/push/register', { body: { token, platform: Platform.OS, app_version: Constants.expoConfig?.version || '' } });
    return { ok: true };
  } catch (e: any) { return { ok: false, reason: e?.message || String(e) }; }
}

export async function unregisterPush() {
  if (!M) return;
  try {
    const token = lastToken || (await M.getToken(msg()));
    if (token) await api('/api/v1/push/unregister', { body: { token }, timeoutMs: 5000 });
    await M.deleteToken(msg());
  } catch { /* bỏ qua */ }
  lastToken = null;
}

/** Gắn các sự kiện: nhận tin khi đang mở app, bấm vào thông báo, đổi token. Trả hàm gỡ. */
export function attachPushListeners(onForeground: (m: RemoteMessage) => void, onOpen: (m: RemoteMessage) => void) {
  if (!M) return () => {};
  const subs: (() => void)[] = [];
  try {
    subs.push(M.onMessage(msg(), onForeground));
    subs.push(M.onNotificationOpenedApp(msg(), onOpen));
    subs.push(M.onTokenRefresh(msg(), async (token: string) => {
      lastToken = token;
      try { await api('/api/v1/push/register', { body: { token, platform: Platform.OS, app_version: Constants.expoConfig?.version || '' } }); } catch { /* lần mở app sau sẽ gửi lại */ }
    }));
    M.getInitialNotification(msg()).then((m: RemoteMessage | null) => { if (m) onOpen(m); }).catch(() => {});
  } catch { /* bỏ qua */ }
  return () => subs.forEach(u => { try { u(); } catch { /* */ } });
}

/** Gọi ở file vào (index.js) — bắt buộc để nhận tin khi app tắt / chạy nền. */
export function registerBackgroundHandler() {
  if (!M) return;
  try { M.setBackgroundMessageHandler(msg(), async () => { /* hệ điều hành tự hiển thị thông báo */ }); } catch { /* */ }
}
