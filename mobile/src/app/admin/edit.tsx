import { useEffect, useMemo, useState } from 'react';
import { Alert, Pressable, Switch, View } from 'react-native';
import { router, Stack, useLocalSearchParams } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { api } from '@/lib/api';
import { entity, ENTITIES, Field as F, Meta } from '@/lib/catalog';
import { useApi } from '@/lib/useApi';
import { useTheme } from '@/lib/theme';
import { Btn, Card, Empty, Field, H, Screen, T } from '@/components/ui';
import { FormScreen, MoneyField, NumField, Opt, Picker } from '@/components/form';

export default function AdminEdit() {
  const { entity: key, id } = useLocalSearchParams<{ entity: string; id?: string }>();
  const E = entity(key)!;
  const t = useTheme();
  const isNew = !id;
  const meta = useApi<Meta>('/api/v1/admin/meta', { refocus: false });
  const list = useApi<any[]>(`/api/v1/admin/${key}`, { refocus: false });
  // Nạp sẵn các danh mục được tham chiếu (kho, nhóm SP, đơn vị tính...)
  const refKeys = Array.from(new Set(E.fields.filter(f => f.ref).map(f => f.ref!.entity)));
  const [refs, setRefs] = useState<Record<string, any[]>>({});
  useEffect(() => {
    refKeys.forEach(k => api<any>(`/api/v1/admin/${k}`).then(r => setRefs(p => ({ ...p, [k]: r.data }))).catch(() => {}));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  const row = useMemo(() => (list.data || []).find(r => String(r.id) === String(id)), [list.data, id]);
  const [form, setForm] = useState<Record<string, any> | null>(null);
  const [pw, setPw] = useState('');
  const [busy, setBusy] = useState('');

  useEffect(() => {
    if (form) return;
    if (isNew) { const f: any = {}; E.fields.forEach(x => { if (x.default !== undefined) f[x.name] = x.default; }); setForm(f); return; }
    if (!row) return;
    const f: any = {};
    E.fields.forEach(x => {
      let v = row[x.name];
      if (x.type === 'modules') v = v ? String(v).split(',').filter(Boolean) : null;
      if (x.type === 'bool') v = !!Number(v ?? 0);
      if ((x.type === 'number' || x.type === 'money') && v != null) v = String(Number(v));
      f[x.name] = v ?? (x.type === 'bool' ? false : '');
    });
    setForm(f);
  }, [row, isNew, E, form]);

  if (!form || !meta.data) return <Screen><Empty loading={list.loading || meta.loading} error={list.error || meta.error} /></Screen>;
  const inactive = row && row.active !== undefined && row.active !== null && Number(row.active) === 0;
  const set = (k: string, v: any) => setForm({ ...form, [k]: v });

  function optionsFor(f: F): Opt[] {
    if (f.options) return f.options;
    if (f.metaOptions === 'roles') return meta.data!.roles.map(r => ({ id: r.id, name: r.name }));
    if (f.ref) return (refs[f.ref.entity] || [])
      .filter(r => (r.active === undefined || r.active === null || Number(r.active) === 1) && !(f.ref!.entity === key && String(r.id) === String(id)) && (!f.ref!.filter || f.ref!.filter(r, form)))
      .map(r => ({ ...r, id: r[f.ref!.value], name: r[f.ref!.label], code: f.ref!.value === 'code' ? r.code : r.code }));
    return [];
  }

  async function save() {
    for (const f of E.fields) {
      if (f.createOnly && !isNew) continue;
      const v = form![f.name];
      if (f.required && (v === undefined || v === null || String(v).trim() === '')) return Alert.alert('Thiếu thông tin', f.label);
    }
    const body: any = {};
    E.fields.forEach(f => {
      if (f.createOnly && !isNew) return;
      let v = form![f.name];
      if (f.type === 'number' || f.type === 'money') v = v === '' || v == null ? 0 : Number(v);
      if (f.type === 'ref' && (v === '' || v === undefined)) v = null;
      body[f.name] = v;
    });
    if (key === 'users' && !isNew) body.username = form!.username;
    const payload = E.toBody ? E.toBody(form, isNew) : body;
    const send = async (force: boolean) => {
      const b = force ? { ...payload, force: true } : payload;
      const r: any = isNew ? await api(E.create!, { body: b }) : await api(E.update!(id), { method: E.updateMethod || 'PUT', body: b });
      Alert.alert(isNew ? 'Đã thêm' : 'Đã lưu', r?.code ? `Mã: ${r.code}` : undefined);
      router.back();
    };
    setBusy('save');
    try { await send(false); }
    catch (e: any) {
      const ms: any[] = e?.data?.duplicate ? (e.data.matches || []) : [];
      if (ms.length) {
        // Cảnh báo trùng: hiện rõ MÃ từng sản phẩm đã có để quản lý đối chiếu
        const LAB: Record<string, string> = { code: 'trùng mã', exact: 'trùng tên', similar: 'gần giống' };
        const txt = ms.map(m => `• Mã ${m.code}\n   ${m.name} (${LAB[m.match] || m.match}${m.active ? '' : ', đã ngừng dùng'})`).join('\n');
        const hard = ms.some(m => m.match === 'code');
        Alert.alert(hard ? 'Mã đã tồn tại' : 'Có thể trùng sản phẩm', txt + (hard ? '' : '\n\nVẫn lưu sản phẩm này?'),
          hard ? [{ text: 'Đóng' }] : [{ text: 'Không lưu', style: 'cancel' },
            { text: 'Vẫn lưu', onPress: () => send(true).catch((e2: any) => Alert.alert('Không lưu được', e2.message)) }]);
      } else Alert.alert('Không lưu được', e.message);
    }
    finally { setBusy(''); }
  }
  async function remove() {
    Alert.alert((E.removeLabel || 'Xóa') + '?', E.title_of(row), [{ text: 'Hủy', style: 'cancel' }, {
      text: E.removeLabel || 'Xóa', style: 'destructive', onPress: async () => {
        setBusy('del');
        try { await api(E.remove!(id), { method: 'DELETE' }); router.back(); }
        catch (e: any) { Alert.alert('Không thực hiện được', e.message); }
        finally { setBusy(''); }
      },
    }]);
  }
  async function reactivate() {
    const r = E.reactivate!(id);
    setBusy('re');
    try { await api(r.url, { method: r.method, body: r.body }); Alert.alert('Đã dùng lại'); router.back(); }
    catch (e: any) { Alert.alert('Không thực hiện được', e.message); }
    finally { setBusy(''); }
  }
  async function resetPw() {
    if (pw.length < 4) return Alert.alert('Mật khẩu mới tối thiểu 4 ký tự');
    setBusy('pw');
    try { await api(`/wms/api/users/${id}/password`, { method: 'PUT', body: { password: pw } }); setPw(''); Alert.alert('Đã đặt lại mật khẩu'); }
    catch (e: any) { Alert.alert('Không thực hiện được', e.message); }
    finally { setBusy(''); }
  }

  return (
    <FormScreen><Screen>
      <Stack.Screen options={{ title: isNew ? 'Thêm: ' + E.title : E.title_of(row || {}) || E.title }} />
      {inactive ? <Card style={{ borderColor: t.bad }}><T color={t.bad} weight="700">Mục này đang ngừng sử dụng</T></Card> : null}
      {E.fields.filter(f => !(f.createOnly && !isNew) && !(f.editOnly && isNew)).map(f => {
        const v = form[f.name];
        const label = f.label + (f.required ? ' *' : '');
        if (f.type === 'bool') return (
          <View key={f.name} style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}>
            <T style={{ flex: 1 }}>{f.label}</T><Switch value={!!v} onValueChange={x => set(f.name, x)} />
          </View>);
        if (f.type === 'money') return <MoneyField key={f.name} label={label} value={v || ''} onChange={x => set(f.name, x)} />;
        if (f.type === 'number') return <NumField key={f.name} label={label} value={v ?? ''} onChange={x => set(f.name, x)} />;
        if (f.type === 'select' || f.type === 'ref') {
          const opts = optionsFor(f);
          const cur = opts.find(o => String(o.id) === String(v)) || (v ? { id: v, name: String(v) } : null);
          return (
            <View key={f.name} style={{ gap: 2 }}>
              <Picker label={label} value={cur} options={opts} onChange={o => set(f.name, o ? o.id : '')} allowClear={!f.required} />
              {f.hint ? <T size={11} color={t.muted}>{f.hint}</T> : null}
            </View>);
        }
        if (f.type === 'modules') {
          const custom = Array.isArray(v);
          const roleMods = meta.data!.roles.find(r => r.id === form.role)?.modules || [];
          const cur: string[] = custom ? v : roleMods;
          return (
            <Card key={f.name} style={{ gap: 8 }}>
              <T weight="700">{f.label}</T>
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}>
                <T style={{ flex: 1 }} size={13} color={t.text2}>{custom ? 'Tùy chỉnh riêng cho tài khoản này' : 'Mặc định theo vai trò'}</T>
                <Switch value={custom} onValueChange={x => set(f.name, x ? [...roleMods] : null)} />
              </View>
              {meta.data!.modules.map(m => {
                const on = cur.includes(m.id);
                return (
                  <Pressable key={m.id} disabled={!custom} onPress={() => set(f.name, on ? cur.filter(x => x !== m.id) : [...cur, m.id])}
                    style={{ flexDirection: 'row', alignItems: 'center', gap: 10, opacity: custom ? 1 : 0.55 }}>
                    <Ionicons name={on ? 'checkbox' : 'square-outline'} size={22} color={on ? t.accent : t.muted} /><T>{m.name}</T>
                  </Pressable>);
              })}
            </Card>);
        }
        return (
          <View key={f.name} style={{ gap: 2 }}>
            <Field label={label} value={v ?? ''} onChangeText={x => set(f.name, x)} secureTextEntry={f.type === 'password'}
              multiline={f.type === 'multiline'} autoCapitalize={['username', 'code', 'email', 'website', 'password'].includes(f.name) || f.type === 'password' ? 'none' : 'sentences'}
              keyboardType={f.keyboard || 'default'} />
            {f.hint ? <T size={11} color={t.muted}>{f.hint}</T> : null}
          </View>);
      })}
      <Btn icon="save" title={isNew ? 'Thêm mới' : 'Lưu thay đổi'} loading={busy === 'save'} onPress={save} />

      {!isNew && key === 'users' ? (<>
        <H>Đặt lại mật khẩu</H>
        <View style={{ flexDirection: 'row', gap: 8 }}>
          <Field style={{ flex: 1 }} placeholder="Mật khẩu mới" value={pw} onChangeText={setPw} secureTextEntry autoCapitalize="none" />
          <Btn small title="Đặt lại" loading={busy === 'pw'} onPress={resetPw} />
        </View>
      </>) : null}
      {!isNew && inactive && E.reactivate ? <Btn kind="success" icon="refresh" title="Dùng lại" loading={busy === 're'} onPress={reactivate} /> : null}
      {!isNew && !inactive && E.remove ? <Btn kind="danger" icon="trash" title={E.removeLabel || 'Xóa'} loading={busy === 'del'} onPress={remove} /> : null}
    </Screen></FormScreen>
  );
}
