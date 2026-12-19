import { useState } from 'react';
import { Alert, ScrollView } from 'react-native';
import { router } from 'expo-router';
import { api, setToken } from '@/lib/api';
import { useI18n } from '@/lib/i18n';
import { deviceName } from '@/lib/push';
import { useTheme } from '@/lib/theme';
import { Btn, Field, T } from '@/components/ui';

export default function Password() {
  const { t } = useI18n();
  const th = useTheme();
  const [cur, setCur] = useState('');
  const [nw, setNw] = useState('');
  const [nw2, setNw2] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  async function save() {
    setErr('');
    if (nw !== nw2) { setErr(t('auth.password2') + ' ≠'); return; }
    setBusy(true);
    try {
      // Đổi mật khẩu làm mọi phiên cũ (máy khác) hết hiệu lực; máy này nhận token mới
      const r = await api<{ token: string }>('/me/password', { body: { current_password: cur, new_password: nw, device: deviceName() } });
      await setToken(r.token);
      Alert.alert('', t('app.saved'));
      router.back();
    } catch (e: any) { setErr(e.message); }
    finally { setBusy(false); }
  }

  return (
    <ScrollView style={{ backgroundColor: th.bg }} contentContainerStyle={{ padding: 16, gap: 12 }} keyboardShouldPersistTaps="handled">
      <Field label={t('app.current_password')} value={cur} onChangeText={setCur} secureTextEntry textContentType="password" />
      <Field label={t('app.new_password')} value={nw} onChangeText={setNw} secureTextEntry textContentType="newPassword" placeholder={t('app.pw_rule')} />
      <Field label={t('auth.password2')} value={nw2} onChangeText={setNw2} secureTextEntry textContentType="newPassword" />
      {err ? <T color={th.bad} size={13}>{err}</T> : null}
      <Btn title={t('common.save')} onPress={save} loading={busy} disabled={!cur || !nw} />
    </ScrollView>
  );
}
