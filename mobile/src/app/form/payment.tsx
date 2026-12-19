import { useEffect, useState } from 'react';
import { Alert } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { api } from '@/lib/api';
import { vnd } from '@/lib/theme';
import { Btn, Card, Field, Row, Screen } from '@/components/ui';
import { Chips, DateField, FormScreen, MoneyField, Opt, Picker, today } from '@/components/form';

export default function PaymentForm() {
  const p = useLocalSearchParams<{ invoice_id?: string; invoice_no?: string }>();
  const [inv, setInv] = useState<Opt | null>(p.invoice_id ? { id: Number(p.invoice_id), name: p.invoice_no || 'Hóa đơn' } : null);
  const [d, setD] = useState<any>(null);
  const [amount, setAmount] = useState('');
  const [method, setMethod] = useState('transfer');
  const [date, setDate] = useState(today());
  const [ref, setRef] = useState('');
  const [notes, setNotes] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    setD(null); if (!inv) return;
    api<any>(`/wms/api/invoice/${inv.id}`).then(r => { setD(r.data); setAmount(String(Math.max(0, Math.round(Number(r.data.total_amount) - Number(r.data.paid_amount || 0))))); })
      .catch(e => Alert.alert('Không tải được hóa đơn', e.message));
  }, [inv]);
  async function save() {
    if (!inv || !(Number(amount) > 0)) return Alert.alert('Chọn hóa đơn và nhập số tiền');
    setBusy(true);
    try { await api('/wms/api/payment', { body: { invoice_id: inv.id, amount: Number(amount), payment_method: method, payment_date: date, reference: ref, notes } });
      Alert.alert('Đã ghi nhận thanh toán', vnd(Number(amount)) + ' đ'); router.back(); }
    catch (e: any) { Alert.alert('Không lưu được', e.message); }
    finally { setBusy(false); }
  }
  return (
    <FormScreen><Screen>
      <Picker label="Hóa đơn cần thanh toán" required value={inv} onChange={setInv} source="/api/v1/procurement/invoices?status=payable"
        renderSub={o => `${o.supplier_name || ''} · còn ${vnd(Number(o.amount) - Number(o.paid_amount || 0))} đ`} />
      {d ? <Card><Row label="Nhà cung cấp" value={d.supplier_name} /><Row label="Tổng hóa đơn" value={vnd(d.total_amount) + ' đ'} />
        <Row label="Đã thanh toán" value={vnd(d.paid_amount || 0) + ' đ'} /><Row label="Còn phải trả" value={vnd(Number(d.total_amount) - Number(d.paid_amount || 0)) + ' đ'} /></Card> : null}
      <MoneyField label="Số tiền thanh toán *" value={amount} onChange={setAmount} />
      <Chips label="Hình thức" value={method} onChange={setMethod} options={[{ value: 'transfer', label: 'Chuyển khoản' }, { value: 'cash', label: 'Tiền mặt' }, { value: 'other', label: 'Khác' }]} />
      <DateField label="Ngày thanh toán" value={date} onChange={setDate} quick={[0, -1]} />
      <Field label="Số chứng từ / mã giao dịch" value={ref} onChangeText={setRef} />
      <Field label="Ghi chú" value={notes} onChangeText={setNotes} />
      <Btn icon="card" title="Ghi nhận thanh toán" loading={busy} onPress={save} />
    </Screen></FormScreen>
  );
}
