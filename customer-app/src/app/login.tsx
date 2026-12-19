import { useState } from 'react';
import { Alert, KeyboardAvoidingView, Platform, ScrollView, View } from 'react-native';
import { Link, Redirect } from 'expo-router';
import Constants from 'expo-constants';
import { api, defaultServer, getServer, setServer } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { useI18n } from '@/lib/i18n';
import { useTheme } from '@/lib/theme';
import { BrandHeader, LangSwitch } from '@/components/Brand';
import { Btn, Field, Notice, T } from '@/components/ui';

export default function Login() {
  const { me, ready, login } = useAuth();
  const { t, error: cfgErr, reload, lang } = useI18n();
  const th = useTheme();
  const [email, setEmail] = useState('');
  const [pw, setPw] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const [unverified, setUnverified] = useState(false);
  const [srv, setSrv] = useState<string | null>(null);   // null = ẩn ô máy chủ (giữ logo 1,5 giây để hiện)

  if (ready && me) return <Redirect href="/" />;

  async function submit() {
    setErr(''); setUnverified(false);
    if (!email.trim() || !pw) { setErr(t('auth.email') + ' / ' + t('auth.password') + ' — ' + t('common.required')); return; }
    setBusy(true);
    try { await login(email.trim(), pw); }
    catch (e: any) { setErr(e.message); setUnverified(e.code === 'not_verified'); }
    finally { setBusy(false); }
  }

  async function resend() {
    try { const r = await api<{ message: string }>('/auth/resend', { body: { email: email.trim() } }); Alert.alert('', r.message); }
    catch (e: any) { Alert.alert('', e.message); }
  }

  async function saveServer() {
    await setServer(srv || defaultServer()); setSrv(null); await reload();
  }

  return (
    <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={{ flex: 1, backgroundColor: th.bg }}>
      <ScrollView contentContainerStyle={{ flexGrow: 1, justifyContent: 'center', padding: 24, gap: 14 }} keyboardShouldPersistTaps="handled">
        <BrandHeader onLongPress={() => setSrv(getServer())} />
        {srv != null ? (
          <View style={{ gap: 8 }}>
            <Field label={t('app.server')} value={srv} onChangeText={setSrv} autoCapitalize="none" autoCorrect={false} keyboardType="url" />
            <Btn small kind="secondary" title={t('common.save')} onPress={saveServer} />
          </View>
        ) : null}
        {cfgErr ? <Notice tone="bad" title={cfgErr} onPress={reload} /> : null}
        <Field label={t('auth.email')} value={email} onChangeText={setEmail} autoCapitalize="none" autoCorrect={false}
          keyboardType="email-address" textContentType="username" autoComplete="email" />
        <Field label={t('auth.password')} value={pw} onChangeText={setPw} secureTextEntry textContentType="password"
          onSubmitEditing={submit} returnKeyType="go" />
        {err ? <T color={th.bad} size={13}>{err}</T> : null}
        {unverified ? <Btn small kind="ghost" icon="mail" title={t('app.resend')} onPress={resend} /> : null}
        <Btn title={t('auth.submit_login')} onPress={submit} loading={busy} />
        <Link href="/forgot" style={{ alignSelf: 'center', paddingVertical: 4 }}><T color={th.accent} size={14}>{t('auth.forgot')}</T></Link>
        <View style={{ flexDirection: 'row', justifyContent: 'center', gap: 6, marginTop: 8 }}>
          <T color={th.muted}>{t('app.no_account')}</T>
          <Link href="/register"><T color={th.accent} weight="600">{t('nav.register')}</T></Link>
        </View>
        <View style={{ marginTop: 18 }}><LangSwitch /></View>
        <T size={11} color={th.muted} style={{ textAlign: 'center' }} key={lang}>{t('app.version')} {Constants.expoConfig?.version}</T>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}
