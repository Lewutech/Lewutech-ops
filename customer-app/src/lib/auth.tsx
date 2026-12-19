import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { api, getToken, setToken, setUnauthorizedHandler } from './api';
import { useI18n } from './i18n';
import { deviceName, unregisterPush } from './push';

export type Me = {
  id: number; email: string; full_name: string; phone: string | null; company: string | null; tax_code: string | null;
  address: string | null; lang: string; customer_id: number | null; created_at?: string; last_login?: string | null;
};

type Ctx = {
  ready: boolean; me: Me | null;
  login: (email: string, password: string) => Promise<void>;
  /** Đăng ký: trả 'verify' nếu cần xác nhận email, 'ok' nếu đã đăng nhập luôn */
  register: (form: Record<string, any>) => Promise<{ verify: boolean; message?: string }>;
  logout: () => Promise<void>;
  setMe: (u: Me) => void;
  refresh: () => Promise<void>;
};
const AuthCtx = createContext<Ctx>({} as Ctx);
export const useAuth = () => useContext(AuthCtx);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const i18n = useI18n();
  const [ready, setReady] = useState(false);
  const [me, setMe] = useState<Me | null>(null);

  useEffect(() => {
    setUnauthorizedHandler(() => { setToken(null); setMe(null); });
  }, []);

  // Chờ i18n nạp phiên (máy chủ, token, ngôn ngữ) rồi mới kiểm tra token
  useEffect(() => {
    if (!i18n.ready || ready) return;
    (async () => {
      if (getToken()) {
        try { const r = await api<{ user: Me }>('/me'); setMe(r.user); } catch { /* hết hạn → màn đăng nhập */ }
      }
      setReady(true);
    })();
  }, [i18n.ready, ready]);

  const login = useCallback(async (email: string, password: string) => {
    const r = await api<{ token: string; user: Me }>('/auth/login', { body: { email, password, device: deviceName() } });
    await setToken(r.token);
    setMe(r.user);
  }, []);

  const register = useCallback(async (form: Record<string, any>) => {
    const r = await api<{ verify: boolean; message?: string; token?: string; user?: Me }>('/auth/register',
      { body: { ...form, lang: i18n.lang, device: deviceName() } });
    if (!r.verify && r.token && r.user) { await setToken(r.token); setMe(r.user); }
    return { verify: r.verify, message: r.message };
  }, [i18n.lang]);

  const logout = useCallback(async () => {
    const pt = await unregisterPush();
    try { await api('/auth/logout', { body: { push_token: pt || '' }, timeoutMs: 5000 }); } catch { /* vẫn đăng xuất trên máy */ }
    await setToken(null);
    setMe(null);
  }, []);

  const refresh = useCallback(async () => { const r = await api<{ user: Me }>('/me'); setMe(r.user); }, []);

  const v = useMemo(() => ({ ready, me, login, register, logout, setMe, refresh }), [ready, me, login, register, logout, refresh]);
  return <AuthCtx.Provider value={v}>{children}</AuthCtx.Provider>;
}
