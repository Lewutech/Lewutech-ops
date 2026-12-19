/**
 * Thông báo đẩy qua Firebase Cloud Messaging. Máy chủ gửi khi yêu cầu của khách có phản hồi / đổi trạng thái.
 * Bản build chưa có google-services.json / GoogleService-Info.plist → module native không được liên kết,
 * mọi hàm ở đây tự bỏ qua, app vẫn chạy bình thường.
 */
import { PermissionsAndroid, Platform } from 'react-native';
import Constants from 'expo-constants';
import { api } from './api';

export type RemoteMessage = { notification?: { title?: string; body?: string }; data?: Record<string, any> };
let M: any = null;
try {
  require('@react-native-firebase/app').getApp();
  M = require('@react-native-firebase/messaging');
} catch { M = null; }

export const pushAvailable = () => !!M;
const msg = () => M.getMessaging();
let lastToken: string | null = null;

export function deviceName() {
  return `${Platform.OS} ${Platform.Version} · app ${Constants.expoConfig?.version || ''}`.slice(0, 120);
}

const body = (token: string) => ({ token, platform: Platform.OS, app_version: Constants.expoConfig?.version || '' });

export async function registerPush(): Promise<{ ok: boolean; reason?: string }> {
  if (!M) return { ok: false, reason: 'firebase' };
  try {
    if (Platform.OS === 'android' && Number(Platform.Version) >= 33) {
      const r = await PermissionsAndroid.request(PermissionsAndroid.PERMISSIONS.POST_NOTIFICATIONS);
      if (r !== PermissionsAndroid.RESULTS.GRANTED) return { ok: false, reason: 'denied' };
    }
    if (Platform.OS === 'ios') {
      const st = await M.requestPermission(msg());
      if (st !== 1 && st !== 2) return { ok: false, reason: 'denied' };
      if (M.registerDeviceForRemoteMessages && M.isDeviceRegisteredForRemoteMessages && !M.isDeviceRegisteredForRemoteMessages(msg()))
        await M.registerDeviceForRemoteMessages(msg());
    }
    const token: string = await M.getToken(msg());
    if (!token) return { ok: false, reason: 'token' };
    lastToken = token;
    await api('/push/register', { body: body(token) });
    return { ok: true };
  } catch (e: any) { return { ok: false, reason: e?.message || String(e) }; }
}

/** Ngừng nhận thông báo trên máy này. Trả FCM token cũ (để máy chủ xóa khi đăng xuất). */
export async function unregisterPush(): Promise<string | null> {
  if (!M) return null;
  let token: string | null = null;
  try {
    token = lastToken || (await M.getToken(msg()));
    if (token) await api('/push/unregister', { body: { token }, timeoutMs: 5000 });
    await M.deleteToken(msg());
  } catch { /* bỏ qua */ }
  lastToken = null;
  return token;
}

/** Gắn sự kiện: tin đến khi đang mở app, bấm vào thông báo, đổi token. Trả hàm gỡ. */
export function attachPushListeners(onForeground: (m: RemoteMessage) => void, onOpen: (m: RemoteMessage) => void) {
  if (!M) return () => {};
  const subs: (() => void)[] = [];
  try {
    subs.push(M.onMessage(msg(), onForeground));
    subs.push(M.onNotificationOpenedApp(msg(), onOpen));
    subs.push(M.onTokenRefresh(msg(), async (token: string) => {
      lastToken = token;
      try { await api('/push/register', { body: body(token) }); } catch { /* lần mở app sau sẽ gửi lại */ }
    }));
    M.getInitialNotification(msg()).then((m: RemoteMessage | null) => { if (m) onOpen(m); }).catch(() => {});
  } catch { /* bỏ qua */ }
  return () => subs.forEach(u => { try { u(); } catch { /* */ } });
}

/** Gọi ở index.js — bắt buộc để nhận tin khi app tắt / chạy nền. */
export function registerBackgroundHandler() {
  if (!M) return;
  try { M.setBackgroundMessageHandler(msg(), async () => { /* hệ điều hành tự hiển thị */ }); } catch { /* */ }
}
