import { useState } from 'react';
import { Alert } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { api } from '@/lib/api';
import { Btn, Field, Screen } from '@/components/ui';
import { Chips, FormScreen, Opt, Picker } from '@/components/form';

export default function QuotationForm() {
  const p = useLocalSearchParams<{ customer_id?: string; customer_name?: string }>();
  const [cust, setCust] = useState<Opt | null>(p.customer_id ? { id: Number(p.customer_id), name: p.customer_name || '' } : null);
  const [valid, setValid] = useState('30');
  const [pay, setPay] = useState('');
  const [sla, setSla] = useState('');
  const [notes, setNotes] = useState('');
  const [busy, setBusy] = useState(false);
  async function save() {
    if (!cust) return Alert.alert('Chọn khách hàng');
    setBusy(true);
    try {
      const r: any = await api('/crm/api/quotations', { body: { customer_id: cust.id, valid_days: Number(valid), payment_terms: pay, sla_terms: sla, notes } });
      router.replace(`/form/quote-items?id=${r.id}&code=${encodeURIComponent(r.code)}`);
    } catch (e: any) { Alert.alert('Không tạo được', e.message); }
    finally { setBusy(false); }
  }
  return (
    <FormScreen><Screen>
      <Picker label="Khách hàng" required value={cust} onChange={setCust} source="customers" />
      <Chips label="Hiệu lực báo giá" value={valid} onChange={setValid} options={[{ value: '15', label: '15 ngày' }, { value: '30', label: '30 ngày' }, { value: '60', label: '60 ngày' }]} />
      <Field label="Điều khoản thanh toán" value={pay} onChangeText={setPay} placeholder="VD: Thanh toán theo quý, trả trước" />
      <Field label="Cam kết SLA" value={sla} onChangeText={setSla} />
      <Field label="Ghi chú" value={notes} onChangeText={setNotes} multiline />
      <Btn icon="arrow-forward" title="Tạo & thêm dịch vụ" loading={busy} onPress={save} />
    </Screen></FormScreen>
  );
}
