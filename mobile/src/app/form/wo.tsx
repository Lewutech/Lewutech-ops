import { useState } from 'react';
import { Alert } from 'react-native';
import { router } from 'expo-router';
import { api } from '@/lib/api';
import { Btn, Field, Screen } from '@/components/ui';
import { FormScreen, Opt, Picker } from '@/components/form';

/** Tạo WO kỹ thuật (Admin / Trưởng nhóm / Điều phối). */
export default function TechWOForm() {
  const [svc, setSvc] = useState<Opt | null>(null);
  const [crm, setCrm] = useState<Opt | null>(null);
  const [tech, setTech] = useState<Opt | null>(null);
  const [f, setF] = useState({ customer_name: '', customer_phone: '', address: '', notes: '' });
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof f) => (v: string) => setF({ ...f, [k]: v });
  function pickCrm(o: Opt | null) {
    setCrm(o);
    if (o) setF({ ...f, customer_name: f.customer_name || o.customer_name || '', address: f.address || o.install_address || '' });
  }
  async function save() {
    if (!svc) return Alert.alert('Chọn loại dịch vụ');
    if (!f.customer_name.trim()) return Alert.alert('Nhập tên khách hàng');
    setBusy(true);
    try {
      const r: any = await api('/wms/api/workorders', { body: { service_type_id: svc.id, technician_id: tech?.id || null, crm_wo_id: crm?.id || null, ...f } });
      Alert.alert('Đã tạo WO', r.wo_code + (tech ? ' — đã giao ' + tech.name : ''));
      if (r.id) router.replace(`/wo/${r.id}`); else router.back();
    } catch (e: any) { Alert.alert('Không tạo được', e.message); }
    finally { setBusy(false); }
  }
  return (
    <FormScreen><Screen>
      <Picker label="Loại dịch vụ" required value={svc} onChange={setSvc} source="service_types" />
      <Picker label="Gắn WO kinh doanh (nếu có)" value={crm} onChange={pickCrm} source="crm_wos" allowClear />
      <Field label="Khách hàng *" value={f.customer_name} onChangeText={set('customer_name')} />
      <Field label="Điện thoại" value={f.customer_phone} onChangeText={set('customer_phone')} keyboardType="phone-pad" />
      <Field label="Địa chỉ thi công" value={f.address} onChangeText={set('address')} />
      <Picker label="Giao cho KTV" value={tech} onChange={setTech} source="technicians" allowClear placeholder="Chưa giao" />
      <Field label="Nội dung công việc" value={f.notes} onChangeText={set('notes')} multiline />
      <Btn icon="save" title="Tạo WO kỹ thuật" loading={busy} onPress={save} />
    </Screen></FormScreen>
  );
}
