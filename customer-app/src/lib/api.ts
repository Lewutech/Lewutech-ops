/**
 * Kết nối tới máy chủ portal khách hàng: <máy chủ>/portal/api/v1 (lwt/portal/api.py).
 * Đăng nhập lấy token, mọi request sau gửi "Authorization: Bearer <token>" và "X-Lang" (ngôn ngữ đang chọn).
 * Máy chủ mặc định: app.json → expo.extra.defaultServerUrl (https://cskh.lewutech.vn), build trên GitHub
 * có thể đổi bằng biến CUSTOMER_SERVER_URL.
 */
import * as SecureStore from 'expo-secure-store';
import Constants from 'expo-constants';
import { Platform } from 'react-native';

export const API = '/portal/api/v1';
const K_SERVER = 'cs_server';
const K_TOKEN = 'cs_token';
const K_LANG = 'cs_lang';

let serverUrl = '';
let token = '';
let lang = '';
let onUnauthorized: (() => void) | null = null;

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

export function defaultServer() {
  return ((Constants.expoConfig?.extra ?? {}) as { defaultServerUrl?: string }).defaultServerUrl || '';
}

export async function loadSession() {
  serverUrl = (await storeGet(K_SERVER)) || defaultServer();
  token = (await storeGet(K_TOKEN)) || '';
  lang = (await storeGet(K_LANG)) || '';
  return { serverUrl, token, lang };
}

export const getServer = () => serverUrl;
export const getToken = () => token;
export const getLang = () => lang;
export function setUnauthorizedHandler(fn: () => void) { onUnauthorized = fn; }

export async function setServer(url: string) { serverUrl = normalizeServer(url); await storeSet(K_SERVER, serverUrl); }
export async function setToken(tk: string | null) { token = tk || ''; await storeSet(K_TOKEN, tk); }
export async function setLang(l: string) { lang = l; await storeSet(K_LANG, l); }

export function absUrl(path: string) {
  if (/^https?:\/\//i.test(path)) return path;
  const p = path.startsWith('/portal') ? path : API + (path.startsWith('/') ? path : '/' + path);
  return serverUrl + p;
}

function headers(json: boolean): Record<string, string> {
  return {
    Accept: 'application/json',
    ...(json ? { 'Content-Type': 'application/json' } : {}),
    ...(token ? { Authorization: 'Bearer ' + token } : {}),
    ...(lang ? { 'X-Lang': lang } : {}),
  };
}

export class ApiError extends Error {
  status: number;
  code?: string;
  constructor(msg: string, status: number, code?: string) { super(msg); this.status = status; this.code = code; }
}

const vi = () => (lang || 'vi') === 'vi';

async function send<T>(path: string, init: RequestInit, timeoutMs = 30000): Promise<T> {
  if (!serverUrl) throw new ApiError(vi() ? 'Chưa có địa chỉ máy chủ' : 'Server address is missing', 0);
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  let res: Response;
  try {
    res = await fetch(absUrl(path), { ...init, signal: ctrl.signal });
  } catch (e: any) {
    throw new ApiError(e?.name === 'AbortError'
      ? (vi() ? 'Máy chủ phản hồi quá lâu' : 'The server is taking too long')
      : (vi() ? 'Không kết nối được máy chủ – kiểm tra mạng' : 'Cannot reach the server – check your connection'), 0);
  } finally {
    clearTimeout(timer);
  }
  const text = await res.text();
  let data: any = null;
  try { data = text ? JSON.parse(text) : null; } catch { data = null; }
  if (res.status === 401 && token && !path.includes('/auth/')) {
    onUnauthorized?.();
    throw new ApiError((data && data.error) || (vi() ? 'Phiên đăng nhập đã hết hạn' : 'Session expired'), 401, 'auth');
  }
  if (data == null) throw new ApiError(res.status === 404
    ? (vi() ? 'Máy chủ chưa hỗ trợ app (404) – vui lòng liên hệ nhà cung cấp' : 'Server does not support the app yet (404)')
    : (vi() ? `Lỗi máy chủ (${res.status})` : `Server error (${res.status})`), res.status);
  if (data.ok === false) throw new ApiError(data.error || `Error ${res.status}`, res.status, data.code);
  return data as T;
}

export function api<T = any>(path: string, opts: { method?: string; body?: Record<string, any>; timeoutMs?: number } = {}) {
  return send<T>(path, {
    method: opts.method || (opts.body ? 'POST' : 'GET'),
    headers: headers(!!opts.body),
    body: opts.body ? JSON.stringify(opts.body) : undefined,
  }, opts.timeoutMs);
}

export type Picked = { uri: string; name: string; type: string };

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

/** Gửi form multipart (có tệp đính kèm). */
export async function postForm<T = any>(path: string, fields: Record<string, string>, file?: Picked | null) {
  const fd = new FormData();
  Object.entries(fields).forEach(([k, v]) => fd.append(k, v ?? ''));
  if (file && Platform.OS === 'web') fd.append('attachment', await (await fetch(file.uri)).blob(), file.name);
  if (!file || Platform.OS === 'web') return send<T>(path, { method: 'POST', headers: headers(false), body: fd }, 120000);
  fd.append('attachment', { uri: file.uri, name: file.name, type: file.type } as any);
  if (!serverUrl) throw new ApiError(vi() ? 'Chưa có địa chỉ máy chủ' : 'Server address is missing', 0);
  let r: { status: number; text: string };
  try { r = await xhrPost(absUrl(path), headers(false), fd); }
  catch (e: any) {
    throw new ApiError(e?.message === 'timeout' ? (vi() ? 'Tải lên quá lâu – kiểm tra mạng' : 'Upload timed out – check your connection')
      : (vi() ? 'Không kết nối được máy chủ – kiểm tra mạng' : 'Cannot reach the server – check your connection'), 0);
  }
  let data: any = null;
  try { data = r.text ? JSON.parse(r.text) : null; } catch { data = null; }
  if (r.status === 401 && token) { onUnauthorized?.(); throw new ApiError((data && data.error) || (vi() ? 'Phiên đăng nhập đã hết hạn' : 'Session expired'), 401, 'auth'); }
  if (data == null) throw new ApiError(vi() ? `Lỗi máy chủ (${r.status})` : `Server error (${r.status})`, r.status);
  if (data.ok === false) throw new ApiError(data.error || `Error ${r.status}`, r.status, data.code);
  return data as T;
}
