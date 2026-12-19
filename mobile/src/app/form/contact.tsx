import { useState } from 'react';
import { Alert } from 'react-native';
import { router, Stack, useLocalSearchParams } from 'expo-router';
import { api } from '@/lib/api';
import { Btn, Field, Screen } from '@/components/ui';
import { Chips, FormScreen, Opt, Picker } from '@/components/form';

/** Thêm người liên hệ (kind=contact) hoặc điểm lắp đặt (kind=site) cho khách hàng. */
export default function ContactOrSite() {
  const { customer_id, kind, id, data } = useLocalSearchParams<{ customer_id: string; kind?: string; id?: string; data?: string }>();
  const init = data ? JSON.parse(data) : null;
  const isSite = kind === 'site';
  const [f, setF] = useState<Record<string, string>>(() => {
    if (!init) return {};
    const o: Record<string, string> = {};
    ['site_name', 'address', 'district', 'contact_name', 'contact_phone', 'full_name', 'title', 'phone', 'email', 'zalo', 'notes'].forEach(k => { if (init[k] != null) o[k] = String(init[k]); });
    return o;
  });
  const [primary, setPrimary] = useState(init?.is_primary ? '1' : '0');
  const [province, setProvince] = useState<Opt | null>(init?.province ? { id: init.province, name: init.province } : null);
  const [busy, setBusy] = useState(false);
  const set = (k: string) => (v: string) => setF({ ...f, [k]: v });

  async function save() {
    if (!(isSite ? f.site_name : f.full_name)?.trim()) return Alert.alert(isSite ? 'Nhập tên điểm lắp đặt' : 'Nhập họ tên');
    setBusy(true);
    try {
      const body = isSite ? { customer_id: Number(customer_id), ...f, province: province?.name || '' } : { customer_id: Number(customer_id), ...f, is_primary: primary === '1' };
      const base = isSite ? '/crm/api/sites' : '/crm/api/contacts';
      if (id) await api(`${base}/${id}`, { method: 'PUT', body }); else await api(base, { body });
      router.back();
    } catch (e: any) { Alert.alert('Không lưu được', e.message); }
    finally { setBusy(false); }
  }
  function del() {
    Alert.alert(isSite ? 'Xóa điểm lắp đặt?' : 'Xóa người liên hệ?', '', [{ text: 'Hủy', style: 'cancel' }, { text: 'Xóa', style: 'destructive', onPress: async () => {
      try { await api(`${isSite ? '/crm/api/sites' : '/crm/api/contacts'}/${id}`, { method: 'DELETE' }); router.back(); }
      catch (e: any) { Alert.alert('Không xóa được', e.message); }
    } }]);
  }
  return (
    <FormScreen><Screen>
      <Stack.Screen options={{ title: (id ? 'Sửa ' : 'Thêm ') + (isSite ? 'điểm lắp đặt' : 'người liên hệ') }} />
      {isSite ? (<>
        <Field label="Tên điểm lắp đặt *" value={f.site_name || ''} onChangeText={set('site_name')} placeholder="VD: Chi nhánh Quận 1" />
        <Field label="Địa chỉ" value={f.address || ''} onChangeText={set('address')} />
        <Picker label="Tỉnh / TP (bắt buộc để tạo WO triển khai)" value={province} onChange={setProvince} source="provinces" />
        <Field label="Quận / Huyện" value={f.district || ''} onChangeText={set('district')} />
        <Field label="Người liên hệ tại điểm" value={f.contact_name || ''} onChangeText={set('contact_name')} />
        <Field label="SĐT liên hệ" value={f.contact_phone || ''} onChangeText={set('contact_phone')} keyboardType="phone-pad" />
      </>) : (<>
        <Field label="Họ tên *" value={f.full_name || ''} onChangeText={set('full_name')} />
        <Field label="Chức danh" value={f.title || ''} onChangeText={set('title')} />
        <Field label="Điện thoại" value={f.phone || ''} onChangeText={set('phone')} keyboardType="phone-pad" />
        <Field label="Email" value={f.email || ''} onChangeText={set('email')} keyboardType="email-address" autoCapitalize="none" />
        <Field label="Zalo" value={f.zalo || ''} onChangeText={set('zalo')} keyboardType="phone-pad" />
        <Chips label="Liên hệ chính" value={primary} onChange={setPrimary} options={[{ value: '0', label: 'Không' }, { value: '1', label: 'Là liên hệ chính' }]} />
      </>)}
      <Field label="Ghi chú" value={f.notes || ''} onChangeText={set('notes')} />
      <Btn icon="save" title="Lưu" loading={busy} onPress={save} />
      {id ? <Btn kind="danger" icon="trash" title="Xóa" onPress={del} /> : null}
    </Screen></FormScreen>
  );
}
