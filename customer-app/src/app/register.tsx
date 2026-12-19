import { useState } from 'react';
import { Alert, KeyboardAvoidingView, Platform, Pressable, ScrollView, View } from 'react-native';
import { router } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { useAuth } from '@/lib/auth';
import { useI18n } from '@/lib/i18n';
import { useTheme } from '@/lib/theme';
import { Btn, Field, T } from '@/components/ui';

const FIELDS = ['full_name', 'email', 'phone', 'company', 'tax_code', 'address'] as const;

export default function Register() {
  const { register } = useAuth();
  const { t } = useI18n();
  const th = useTheme();
  const [f, setF] = useState<Record<string, string>>({});
  const [pw, setPw] = useState('');
  const [pw2, setPw2] = useState('');
  const [agree, setAgree] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const set = (k: string) => (v: string) => setF(o => ({ ...o, [k]: v }));

  async function submit() {
    setErr(''); setBusy(true);
    try {
      const r = await register({ ...f, password: pw, password2: pw2, agree });
      if (r.verify) {
        Alert.alert(t('nav.register'), r.message || '', [{ text: 'OK', onPress: () => router.replace('/login') }]);
      } else router.replace('/');
    } catch (e: any) { setErr(e.message); }
    finally { setBusy(false); }
  }

  return (
    <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={{ flex: 1, backgroundColor: th.bg }}>
      <ScrollView contentContainerStyle={{ padding: 20, gap: 12, paddingBottom: 48 }} keyboardShouldPersistTaps="handled">
        {FIELDS.map(k => (
          <Field key={k} label={t('auth.' + k) + (k === 'full_name' || k === 'email' ? ' *' : '')} value={f[k] || ''} onChangeText={set(k)}
            autoCapitalize={k === 'email' ? 'none' : k === 'tax_code' ? 'characters' : 'sentences'} autoCorrect={false}
            keyboardType={k === 'email' ? 'email-address' : k === 'phone' ? 'phone-pad' : 'default'} multiline={k === 'address'} />
        ))}
        <Field label={t('auth.password') + ' *'} value={pw} onChangeText={setPw} secureTextEntry textContentType="newPassword" placeholder={t('app.pw_rule')} />
        <Field label={t('auth.password2') + ' *'} value={pw2} onChangeText={setPw2} secureTextEntry textContentType="newPassword" />
        <Pressable onPress={() => setAgree(a => !a)} style={{ flexDirection: 'row', gap: 10, alignItems: 'center', paddingVertical: 6 }}
          accessibilityRole="checkbox" accessibilityState={{ checked: agree }}>
          <Ionicons name={agree ? 'checkbox' : 'square-outline'} size={22} color={agree ? th.accent : th.muted} />
          <T style={{ flex: 1 }} size={13} color={th.text2}>{t('auth.agree')}</T>
        </Pressable>
        {err ? <T color={th.bad} size={13}>{err}</T> : null}
        <Btn title={t('auth.submit_register')} onPress={submit} loading={busy} />
        <View style={{ flexDirection: 'row', justifyContent: 'center', gap: 6, marginTop: 6 }}>
          <T color={th.muted}>{t('app.have_account')}</T>
          <Pressable onPress={() => router.back()}><T color={th.accent} weight="600">{t('nav.login')}</T></Pressable>
        </View>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}
