/**
 * Kết nối tới server LewuTech (Flask). Đăng nhập lấy token tại /api/v1/auth/login,
 * mọi request sau gửi header "Authorization: Bearer <token>" — server nạp quyền
 * như phiên web nên app dùng lại được toàn bộ API JSON sẵn có (/wms/api, /crm/api...).
 */
import * as SecureStore from 'expo-secure-store';
import Constants from 'expo-constants';
import { Platform } from 'react-native';

const K_SERVER = 'lw_server';
const K_TOKEN = 'lw_token';

let serverUrl = '';
let token = '';
let onUnauthorized: ((msg?: string, code?: string) => void) | null = null;

export async function storeGet(k: string) {
  if (Platform.OS === 'web') return globalThis.localStorage?.getItem(k) ?? null;
  return SecureStore.getItemAsync(k);
}
export async function storeSet(k: string, v: string | null) {
  if (Platform.OS === 'web') {
    if (v == null) globalThis.localStorage?.removeItem(k); else globalThis.localStorage?.setItem(k, v);
    return;
  }
  if (v == null) await SecureStore.deleteItemAsync(k); else await SecureStore.setItemAsync(k, v);
}

export function normalizeServer(url: string) {
  let u = (url || '').trim().replace(/\/+$/, '');
  if (u && !/^https?:\/\//i.test(u)) u = 'https://' + u;
  return u;
}

export async function loadSession() {
  const extra = (Constants.expoConfig?.extra ?? {}) as { defaultServerUrl?: string };
  serverUrl = (await storeGet(K_SERVER)) || extra.defaultServerUrl || '';
  token = (await storeGet(K_TOKEN)) || '';
  return { serverUrl, token };
}

export function getServer() { return serverUrl; }
export function getToken() { return token; }
export function setUnauthorizedHandler(fn: (msg?: string, code?: string) => void) { onUnauthorized = fn; }

export async function saveSession(server: string, tk: string | null) {
  serverUrl = normalizeServer(server);
  token = tk || '';
  await storeSet(K_SERVER, serverUrl);
  await storeSet(K_TOKEN, tk);
}

export function absUrl(path: string) {
  if (/^https?:\/\//i.test(path)) return path;
  return serverUrl + (path.startsWith('/') ? path : '/' + path);
}

export function authHeaders(): Record<string, string> {
  return token ? { Authorization: 'Bearer ' + token } : {};
}

export class ApiError extends Error {
  status: number;
  data?: any;
  constructor(msg: string, status: number, data?: any) { super(msg); this.status = status; this.data = data; }
}

type Json = Record<string, any>;

export async function api<T = any>(path: string, opts: { method?: string; body?: Json; timeoutMs?: number } = {}): Promise<T> {
  if (!serverUrl) throw new ApiError('Chưa cấu hình địa chỉ máy chủ', 0);
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), opts.timeoutMs ?? 30000);
  let res: Response;
  try {
    res = await fetch(absUrl(path), {
      method: opts.method || (opts.body ? 'POST' : 'GET'),
      headers: { Accept: 'application/json', ...(opts.body ? { 'Content-Type': 'application/json' } : {}), ...authHeaders() },
      body: opts.body ? JSON.stringify(opts.body) : undefined,
      signal: ctrl.signal,
    });
  } catch (e: any) {
    throw new ApiError(e?.name === 'AbortError' ? 'Máy chủ phản hồi quá lâu' : 'Không kết nối được máy chủ – kiểm tra mạng', 0);
  } finally {
    clearTimeout(timer);
  }
  let data: any = null;
  const text = await res.text();
  try { data = text ? JSON.parse(text) : null; } catch { data = null; }
  if (res.status === 401 && token && !path.includes('/auth/login')) {
    onUnauthorized?.((data && data.error) || undefined, data && data.code);
    throw new ApiError((data && data.error) || 'Phiên đăng nhập đã hết hạn', 401);
  }
  if (res.status === 404 && data == null)
    throw new ApiError('Máy chủ chưa có chức năng này (404) – cần cập nhật máy chủ: git pull rồi khởi động lại app web', 404);
  if (data == null) throw new ApiError(res.ok ? 'Phản hồi không hợp lệ từ máy chủ' : `Lỗi máy chủ (${res.status})`, res.status);
  if (data && data.ok === false) throw new ApiError(data.error || `Lỗi (${res.status})`, res.status, data);
  return data as T;
}

/**
 * Gửi multipart có tệp qua XMLHttpRequest của React Native.
 * fetch toàn cục của Expo SDK 58 (expo/fetch) không nhận phần tệp dạng { uri, name, type } trong FormData
 * → lỗi "Unsupported FormDataPart implementation"; XMLHttpRequest của RN đọc tệp theo uri.
 */
function xhrPost(url: string, headers: Record<string, string>, body: FormData, timeoutMs = 120000): Promise<{ status: number; text: string }> {
  return new Promise((resolve, reject) => {
    const x = new XMLHttpRequest();
    x.open('POST', url);
    Object.entries(headers).forEach(([k, v]) => x.setRequestHeader(k, v));
    x.timeout = timeoutMs;
    x.onload = () => resolve({ status: x.status, text: x.responseText || '' });
    x.onerror = () => reject(new Error('network'));
    x.ontimeout = () => reject(new Error('timeout'));
    x.send(body);
  });
}

/** Tải file (ảnh/PDF) lên endpoint multipart sẵn có. */
export async function upload(path: string, file: { uri: string; name: string; type: string }, fields: Record<string, string> = {}) {
  const fd = new FormData();
  Object.entries(fields).forEach(([k, v]) => fd.append(k, v));
  if (Platform.OS === 'web') {
    const blob = await (await fetch(file.uri)).blob();
    fd.append('file', blob, file.name);
  } else {
    fd.append('file', { uri: file.uri, name: file.name, type: file.type } as any);
  }
  const hdr = { Accept: 'application/json', ...authHeaders() } as Record<string, string>;
  let status = 0, text = '';
  if (Platform.OS === 'web') {
    const res = await fetch(absUrl(path), { method: 'POST', headers: hdr, body: fd });
    status = res.status; text = await res.text();
  } else {
    try { ({ status, text } = await xhrPost(absUrl(path), hdr, fd)); }
    catch (e: any) { throw new ApiError(e?.message === 'timeout' ? 'Tải lên quá lâu – kiểm tra mạng rồi thử lại' : 'Không kết nối được máy chủ – kiểm tra mạng', 0); }
  }
  let data: any = null;
  try { data = text ? JSON.parse(text) : null; } catch { data = null; }
  if (status === 401) onUnauthorized?.(data?.error, data?.code);
  if (!data || data.ok === false) throw new ApiError((data && data.error) || `Tải lên thất bại (${status})`, status);
  return data;
}
