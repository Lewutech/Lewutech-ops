import { useEffect, useState } from 'react';
import { Alert } from 'react-native';
import { router, Stack, useLocalSearchParams } from 'expo-router';
import { api, ApiError } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { Btn, Field, Screen } from '@/components/ui';
import { Chips, FormScreen, Opt, Picker } from '@/components/form';

export default function CustomerForm() {
  const { me } = useAuth();
  const { id } = useLocalSearchParams<{ id?: string }>();
  const [f, setF] = useState({ name: '', short_name: '', tax_code: '', address: '', install_address: '', notes: '' });
  const [type, setType] = useState('sme');
  const [status, setStatus] = useState('lead');
  const [province, setProvince] = useState<Opt | null>(null);
  const [sales, setSales] = useState<Opt | null>(null);
  const [backup, setBackup] = useState<Opt | null>(null);
  const [ownerId, setOwnerId] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof f) => (v: string) => setF({ ...f, [k]: v });
  const canAssign = me?.is_super || me?.role === 'sales_manager';
  useEffect(() => {
    if (!id) return;
    api<any>(`/api/v1/customers/${id}`).then(r => {
      const c = r.data.customer;
      setF({ name: c.name || '', short_name: c.short_name || '', tax_code: c.tax_code || '', address: c.address || '', install_address: c.install_address || '', notes: c.notes || '' });
      setType(c.type || 'sme'); setStatus(c.status || 'lead');
      if (c.province) setProvince({ id: c.province, name: c.province });
      if (c.sales_user_id) setSales({ id: c.sales_user_id, name: c.sales_name || '' });
      setOwnerId(c.sales_user_id || null);
      if (c.backup_sales_user_id) setBackup({ id: c.backup_sales_user_id, name: c.backup_sales_name || 'Sales hỗ trợ' });
    }).catch(e => Alert.alert('Không tải được', e.message));
  }, [id]);

  // Nhan vien KD: Sales phu trach = nguoi tao; duoc chon Sales ho tro (KH moi hoac KH minh phu trach)
  const canBackup = canAssign || !id || (ownerId != null && ownerId === me?.id);
  async function save(confirmDup = false) {
    if (!f.name.trim()) return Alert.alert('Nhập tên khách hàng');
    setBusy(true);
    try {
      const body: any = { ...f, type, status, province: province?.name || '' };
      if (canAssign) body.sales_user_id = sales?.id || null;
      if (canBackup) body.backup_sales_user_id = backup?.id || null;
      if (confirmDup) body.confirm_duplicate = true;
      if (id) { await api(`/crm/api/customers/${id}`, { method: 'PUT', body }); Alert.alert('Đã lưu'); router.back(); return; }
      const r: any = await api('/crm/api/customers', { body });
      Alert.alert('Đã tạo khách hàng', r.code);
      router.replace(`/customer/${r.id}`);
    } catch (e: any) {
      if (e instanceof ApiError && e.data?.need_confirm) {
        Alert.alert('Có khách hàng gần giống', e.message, [{ text: 'Kiểm tra lại', style: 'cancel' }, { text: 'Vẫn tạo mới', onPress: () => save(true) }]);
      } else Alert.alert('Không lưu được', e.message);
    }
    finally { setBusy(false); }
  }
  return (
    <FormScreen><Screen>
      {id ? <Stack.Screen options={{ title: 'Sửa khách hàng' }} /> : null}
      <Field label="Tên khách hàng *" value={f.name} onChangeText={set('name')} />
      <Field label="Tên viết tắt" value={f.short_name} onChangeText={set('short_name')} />
      <Field label="Mã số thuế" value={f.tax_code} onChangeText={set('tax_code')} keyboardType="numbers-and-punctuation" />
      <Chips label="Loại khách hàng" value={type} onChange={setType} options={[
        { value: 'enterprise', label: 'Doanh nghiệp lớn' }, { value: 'sme', label: 'SME' }, { value: 'individual', label: 'Cá nhân' },
        { value: 'government', label: 'Chính phủ' }, { value: 'partner', label: 'Đối tác' }]} />
      <Chips label="Trạng thái" value={status} onChange={setStatus} options={[
        { value: 'lead', label: 'KH tiềm năng' }, { value: 'prospect', label: 'Tiềm năng' }, { value: 'active', label: 'Đang hoạt động' }]} />
      <Field label="Địa chỉ" value={f.address} onChangeText={set('address')} />
      <Field label="Địa chỉ lắp đặt" value={f.install_address} onChangeText={set('install_address')} />
      <Picker label="Tỉnh / TP" value={province} onChange={setProvince} source="provinces" allowClear />
      {canAssign ? <Picker label="Sales phụ trách" value={sales} onChange={setSales} source="sales" allowClear placeholder="Mặc định: người tạo" /> : null}
      {canBackup ? <Picker label="Sales hỗ trợ" value={backup} onChange={setBackup} source="sales" allowClear placeholder="Không có" /> : null}
      <Field label="Ghi chú" value={f.notes} onChangeText={set('notes')} multiline />
      <Btn icon="save" title={id ? 'Lưu thay đổi' : 'Tạo khách hàng'} loading={busy} onPress={() => save()} />
    </Screen></FormScreen>
  );
}
