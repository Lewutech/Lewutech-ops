import { useEffect, useState } from 'react';
import { KeyboardAvoidingView, Platform, ScrollView, View } from 'react-native';
import { Redirect } from 'expo-router';
import Constants from 'expo-constants';
import { useAuth } from '@/lib/auth';
import { useTheme } from '@/lib/theme';
import { Btn, Field, Notice, T } from '@/components/ui';

export default function Login() {
  const { me, ready, login, server, notice } = useAuth();
  const t = useTheme();
  const [srv, setSrv] = useState(server);
  const [u, setU] = useState('');
  const [p, setP] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const [showServer, setShowServer] = useState(!server);
  useEffect(() => { if (server) setSrv(server); }, [server]);

  if (ready && me) return <Redirect href="/" />;

  async function submit() {
    setErr('');
    if (!srv.trim()) { setErr('Nhập địa chỉ máy chủ (vd: https://wms.congty.vn)'); setShowServer(true); return; }
    if (!u.trim() || !p) { setErr('Nhập tên đăng nhập và mật khẩu'); return; }
    setBusy(true);
    try { await login(srv, u.trim(), p); } catch (e: any) { setErr(e.message || 'Đăng nhập thất bại'); }
    finally { setBusy(false); }
  }

  return (
    <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={{ flex: 1, backgroundColor: t.bg }}>
      <ScrollView contentContainerStyle={{ flexGrow: 1, justifyContent: 'center', padding: 24, gap: 14 }} keyboardShouldPersistTaps="handled">
        <View style={{ alignItems: 'center', marginBottom: 18, gap: 8 }}>
          <View style={{ width: 64, height: 64, borderRadius: 16, backgroundColor: t.accent, alignItems: 'center', justifyContent: 'center' }}>
            <T size={24} weight="800" color="#fff">LW</T>
          </View>
          <T size={22} weight="800">LewuTech</T>
          <T size={13} color={t.muted}>Kho · Kinh doanh · Kỹ thuật</T>
        </View>
        {showServer ? (
          <Field label="Địa chỉ máy chủ" value={srv} onChangeText={setSrv} placeholder="https://wms.congty.vn"
            autoCapitalize="none" autoCorrect={false} keyboardType="url" />
        ) : (
          <T size={12} color={t.muted} style={{ textAlign: 'center' }}>Máy chủ: {server}</T>
        )}
        <Field label="Tên đăng nhập" value={u} onChangeText={setU} autoCapitalize="none" autoCorrect={false} textContentType="username" />
        <Field label="Mật khẩu" value={p} onChangeText={setP} secureTextEntry textContentType="password" onSubmitEditing={submit} returnKeyType="go" />
        {notice && !err ? <Notice tone="warn" icon="time-outline" title="Đã đăng xuất" text={notice} /> : null}
        {err ? <T color={t.bad} size={13}>{err}</T> : null}
        <Btn title="Đăng nhập" onPress={submit} loading={busy} />
        {!showServer ? <Btn kind="ghost" small title="Đổi máy chủ" onPress={() => setShowServer(true)} /> : null}
        <T size={11} color={t.muted} style={{ textAlign: 'center', marginTop: 12 }}>Phiên bản {Constants.expoConfig?.version}</T>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}
