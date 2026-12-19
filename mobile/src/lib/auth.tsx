import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { AppState } from 'react-native';
import { api, loadSession, saveSession, getServer, setUnauthorizedHandler, storeGet, storeSet } from './api';
import { lastActivity, markActivity, setLastActivity } from './activity';
import { unregisterPush } from './push';

export type Me = {
  id: number; username: string; full_name: string; role: string; warehouse_id: number | null;
  modules: { wms: boolean; crm: boolean; ticket: boolean; procurement: boolean };
  is_super: boolean; is_admin: boolean; is_readonly: boolean; can_receive_po: boolean;
  is_manager: boolean; is_technician: boolean; is_warehouse: boolean; is_sales: boolean;
  can_procure?: boolean; can_outbound?: boolean; can_create_tech_wo?: boolean; scoped_warehouse_id?: number | null;
  idle_timeout?: number;
};

type Ctx = {
  ready: boolean; me: Me | null; server: string;
  login: (server: string, username: string, password: string) => Promise<void>;
  logout: (notice?: string) => Promise<void>;
  refreshMe: () => Promise<void>;
  /** Lý do vừa bị đăng xuất (hiện ở màn đăng nhập) */
  notice: string;
};

const K_LAST = 'lw_last_act';
const K_IDLE = 'lw_idle_sec';   // thời gian tự đăng xuất lần gần nhất máy chủ báo (dùng khi mở lại app)
const IDLE_MSG = (s: number) => `Phiên làm việc đã hết hạn do không thao tác ${Math.max(1, Math.round(s / 60))} phút. Vui lòng đăng nhập lại.`;

const AuthCtx = createContext<Ctx>({} as Ctx);
export const useAuth = () => useContext(AuthCtx);

export const ROLE_VN: Record<string, string> = {
  admin: 'Quản trị', director: 'Ban Giám đốc', sales: 'Kinh doanh', sales_manager: 'Quản lý KD',
  warehouse_central: 'Thủ kho tổng', warehouse_branch: 'Thủ kho chi nhánh', coordinator: 'Điều phối',
  technician: 'Kỹ thuật viên', team_leader: 'Trưởng nhóm KT', noc: 'NOC', rma: 'RMA', accountant: 'Kế toán', viewer: 'Chỉ xem',
};

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [ready, setReady] = useState(false);
  const [me, setMe] = useState<Me | null>(null);
  const [server, setServer] = useState('');
  const [notice, setNotice] = useState('');
  const idleSec = useRef(300);

  const logout = useCallback(async (msg?: string) => {
    await unregisterPush();   // ngừng nhận thông báo của tài khoản này trên máy
    await saveSession(getServer(), null);
    await storeSet(K_LAST, null);
    setNotice(msg || '');
    setMe(null);
  }, []);

  useEffect(() => {
    setUnauthorizedHandler((msg, code) => {
      saveSession(getServer(), null);
      setNotice(code === 'session_idle' ? (msg || IDLE_MSG(idleSec.current)) : '');
      setMe(null);
    });
    (async () => {
      const s = await loadSession();
      setServer(s.serverUrl);
      if (s.token && s.serverUrl) {
        // Mở lại app sau khi bị tắt: quá thời gian không thao tác thì bắt đăng nhập lại
        const last = Number(await storeGet(K_LAST)) || 0;
        const saved = await storeGet(K_IDLE);
        if (saved != null && saved !== '' && !isNaN(Number(saved))) idleSec.current = Number(saved);
        if (idleSec.current > 0 && last && Date.now() - last > idleSec.current * 1000) {
          await saveSession(s.serverUrl, null);
          setNotice(IDLE_MSG(idleSec.current));
        } else {
          try { const r = await api<{ user: Me }>('/api/v1/me'); setMe(r.user); markActivity(); } catch { /* token hết hạn → về màn đăng nhập */ }
        }
      }
      setReady(true);
    })();
  }, []);

  // ── Tự đăng xuất khi không thao tác ──
  useEffect(() => {
    if (!me) return;
    idleSec.current = me.idle_timeout ?? 300;   // 0 = không tự đăng xuất (Cấu hình chung › Phiên đăng nhập)
    storeSet(K_IDLE, String(idleSec.current));
    if (idleSec.current <= 0) return;
    const limit = idleSec.current * 1000;
    const check = () => {
      if (Date.now() - lastActivity() > limit) logout(IDLE_MSG(idleSec.current));
    };
    const timer = setInterval(check, 15000);
    const sub = AppState.addEventListener('change', st => {
      if (st === 'active') check();
      else storeSet(K_LAST, String(lastActivity()));   // lưu lại để kiểm tra khi app bị tắt hẳn
    });
    return () => { clearInterval(timer); sub.remove(); };
  }, [me, logout]);

  const login = useCallback(async (srv: string, username: string, password: string) => {
    await saveSession(srv, null);
    setServer(getServer());
    const r = await api<{ token: string; user: Me }>('/api/v1/auth/login', { body: { username, password } });
    await saveSession(srv, r.token);
    setLastActivity(Date.now());
    await storeSet(K_LAST, String(Date.now()));
    setNotice('');
    setMe(r.user);
  }, []);

  const refreshMe = useCallback(async () => {
    const r = await api<{ user: Me }>('/api/v1/me'); setMe(r.user);
  }, []);

  const v = useMemo(() => ({ ready, me, server, login, logout, refreshMe, notice }), [ready, me, server, login, logout, refreshMe, notice]);
  return <AuthCtx.Provider value={v}>{children}</AuthCtx.Provider>;
}
