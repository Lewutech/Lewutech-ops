import { useState } from 'react';
import { ScrollView } from 'react-native';
import { router } from 'expo-router';
import { api } from '@/lib/api';
import { useI18n } from '@/lib/i18n';
import { useTheme } from '@/lib/theme';
import { Btn, Field, Notice, T } from '@/components/ui';

export default function Forgot() {
  const { t } = useI18n();
  const th = useTheme();
  const [email, setEmail] = useState('');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [err, setErr] = useState('');

  async function submit() {
    setErr(''); setBusy(true);
    try { const r = await api<{ message: string }>('/auth/forgot', { body: { email: email.trim() } }); setMsg(r.message); }
    catch (e: any) { setErr(e.message); }
    finally { setBusy(false); }
  }

  return (
    <ScrollView style={{ backgroundColor: th.bg }} contentContainerStyle={{ padding: 20, gap: 14 }} keyboardShouldPersistTaps="handled">
      <T color={th.text2}>{t('app.forgot_hint')}</T>
      <Field label={t('auth.email')} value={email} onChangeText={setEmail} autoCapitalize="none" autoCorrect={false} keyboardType="email-address" />
      {err ? <T color={th.bad} size={13}>{err}</T> : null}
      {msg ? <Notice tone="good" icon="mail" title={msg} /> : null}
      {msg ? <Btn kind="secondary" title={t('nav.login')} onPress={() => router.back()} />
        : <Btn title={t('auth.reset_send')} onPress={submit} loading={busy} disabled={!email.trim()} />}
    </ScrollView>
  );
}
