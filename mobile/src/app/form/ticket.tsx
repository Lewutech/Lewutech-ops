import { useEffect, useState } from 'react';
import { Alert } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { api } from '@/lib/api';
import { Btn, Field, Screen } from '@/components/ui';
import { Chips, FormScreen, Opt, Picker } from '@/components/form';

export default function TicketForm() {
  const p = useLocalSearchParams<{ customer_id?: string; customer_name?: string }>();
  const [cust, setCust] = useState<Opt | null>(p.customer_id ? { id: Number(p.customer_id), name: p.customer_name || '' } : null);
  const [contract, setContract] = useState<Opt | null>(null);
  const [title, setTitle] = useState('');
  const [desc, setDesc] = useState('');
  const [priority, setPriority] = useState('P3');
  const [channel, setChannel] = useState('hotline');
  const [cat, setCat] = useState<Opt | null>(null);
  const [cats, setCats] = useState<Opt[]>([]);
  const [busy, setBusy] = useState(false);
  useEffect(() => { api<any>('/api/v1/ticket-meta').then(r => setCats(r.data.categories.map((c: string) => ({ id: c, name: c })))).catch(() => {}); }, []);
  async function save() {
    if (!cust || !title.trim()) return Alert.alert('Thiếu thông tin', 'Chọn khách hàng và nhập tiêu đề');
    setBusy(true);
    try {
      const r: any = await api('/ticket/api/tickets', { body: { customer_id: cust.id, contract_id: contract?.id || null, title, description: desc, priority, channel, category: cat?.name || '' } });
      Alert.alert('Đã tạo ticket', r.ticket_no);
      router.replace(`/doc/ticket/${r.id}`);
    } catch (e: any) { Alert.alert('Không tạo được', e.message); }
    finally { setBusy(false); }
  }
  return (
    <FormScreen><Screen>
      <Picker label="Khách hàng" required value={cust} onChange={o => { setCust(o); setContract(null); }} source="customers" />
      <Picker label="Hợp đồng" value={contract} onChange={setContract} source="contracts" params={cust ? { customer_id: cust.id } : undefined} disabled={!cust} allowClear />
      <Field label="Tiêu đề *" value={title} onChangeText={setTitle} placeholder="VD: Mất kết nối internet chi nhánh Q1" />
      <Field label="Mô tả" value={desc} onChangeText={setDesc} multiline />
      <Chips label="Mức ưu tiên" value={priority} onChange={setPriority} options={[{ value: 'P1', label: 'P1 Nghiêm trọng' }, { value: 'P2', label: 'P2 Một phần' }, { value: 'P3', label: 'P3 Nhỏ' }, { value: 'P4', label: 'P4 Yêu cầu' }]} />
      <Chips label="Kênh tiếp nhận" value={channel} onChange={setChannel} options={[{ value: 'hotline', label: 'Hotline' }, { value: 'email', label: 'Email' }, { value: 'zalo', label: 'Zalo/Chat' }, { value: 'portal', label: 'Portal' }, { value: 'internal', label: 'Nội bộ' }]} />
      <Picker label="Phân loại" value={cat} onChange={setCat} options={cats} allowClear />
      <Btn icon="save" title="Tạo ticket" loading={busy} onPress={save} />
    </Screen></FormScreen>
  );
}
