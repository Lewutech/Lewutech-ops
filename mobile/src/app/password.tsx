import { useState } from 'react';
import { Alert } from 'react-native';
import { router } from 'expo-router';
import { api, getServer, saveSession } from '@/lib/api';
import { Btn, Field, Screen } from '@/components/ui';
import { FormScreen } from '@/components/form';

export default function ChangePassword() {
  const [f, setF] = useState({ old: '', a: '', b: '' });
  const [busy, setBusy] = useState(false);
  async function save() {
    if (f.a.length < 6) return Alert.alert('Mật khẩu mới tối thiểu 6 ký tự');
    if (f.a !== f.b) return Alert.alert('Nhập lại mật khẩu mới chưa khớp');
    setBusy(true);
    try {
      const r: any = await api('/api/v1/me/password', { body: { old_password: f.old, new_password: f.a } });
      await saveSession(getServer(), r.token);   // token cũ hết hiệu lực khi đổi mật khẩu
      Alert.alert('Đã đổi mật khẩu', 'Dùng mật khẩu mới cho cả web và app.'); router.back();
    } catch (e: any) { Alert.alert('Không đổi được', e.message); }
    finally { setBusy(false); }
  }
  return (
    <FormScreen><Screen>
      <Field label="Mật khẩu hiện tại" secureTextEntry value={f.old} onChangeText={v => setF({ ...f, old: v })} autoCapitalize="none" />
      <Field label="Mật khẩu mới (≥ 6 ký tự)" secureTextEntry value={f.a} onChangeText={v => setF({ ...f, a: v })} autoCapitalize="none" />
      <Field label="Nhập lại mật khẩu mới" secureTextEntry value={f.b} onChangeText={v => setF({ ...f, b: v })} autoCapitalize="none" />
      <Btn icon="key" title="Đổi mật khẩu" loading={busy} onPress={save} />
    </Screen></FormScreen>
  );
}
