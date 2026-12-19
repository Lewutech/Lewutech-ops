import { useState } from 'react';
import { Alert, ScrollView } from 'react-native';
import { router } from 'expo-router';
import { api } from '@/lib/api';
import { Me, useAuth } from '@/lib/auth';
import { useI18n } from '@/lib/i18n';
import { useTheme } from '@/lib/theme';
import { Btn, Field, T } from '@/components/ui';

const FIELDS = ['full_name', 'phone', 'company', 'tax_code', 'address'] as const;

export default function Profile() {
  const { me, setMe } = useAuth();
  const { t } = useI18n();
  const th = useTheme();
  const [f, setF] = useState<Record<string, string>>(() => Object.fromEntries(FIELDS.map(k => [k, (me as any)?.[k] || ''])));
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  async function save() {
    setErr(''); setBusy(true);
    try {
      const r = await api<{ user: Me }>('/me', { method: 'PUT', body: f });
      setMe(r.user);
      Alert.alert('', t('app.saved'));
      router.back();
    } catch (e: any) { setErr(e.message); }
    finally { setBusy(false); }
  }

  return (
    <ScrollView style={{ backgroundColor: th.bg }} contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }} keyboardShouldPersistTaps="handled">
      <Field label={t('auth.email')} value={me?.email || ''} editable={false} />
      {FIELDS.map(k => <Field key={k} label={t('auth.' + k) + (k === 'full_name' ? ' *' : '')} value={f[k]}
        onChangeText={v => setF(o => ({ ...o, [k]: v }))} keyboardType={k === 'phone' ? 'phone-pad' : 'default'} multiline={k === 'address'} />)}
      {err ? <T color={th.bad} size={13}>{err}</T> : null}
      <Btn title={t('common.save')} onPress={save} loading={busy} />
    </ScrollView>
  );
}
