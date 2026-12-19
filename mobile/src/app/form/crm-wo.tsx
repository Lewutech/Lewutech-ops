import { useState } from 'react';
import { Alert } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { api } from '@/lib/api';
import { useTheme } from '@/lib/theme';
import { Btn, Field, Screen, T } from '@/components/ui';
import { Chips, DateField, FormScreen, Opt, Picker } from '@/components/form';

export default function CrmWOForm() {
  const p = useLocalSearchParams<{ customer_id?: string; customer_name?: string }>();
  const t = useTheme();
  const [cust, setCust] = useState<Opt | null>(p.customer_id ? { id: Number(p.customer_id), name: p.customer_name || '' } : null);
  const [svc, setSvc] = useState<Opt | null>(null);
  const [site, setSite] = useState<Opt | null>(null);
  const [contract, setContract] = useState<Opt | null>(null);
  const [quote, setQuote] = useState<Opt | null>(null);
  const [account, setAccount] = useState('');
  const [addr, setAddr] = useState('');
  const [detail, setDetail] = useState('');
  const [deadline, setDeadline] = useState('');
  const [priority, setPriority] = useState('normal');
  const [sla, setSla] = useState('standard');
  const [notes, setNotes] = useState('');
  const [busy, setBusy] = useState('');
  const survey = (svc?.code || '').toLowerCase() === 'khaosat';
  const cp = cust ? { customer_id: cust.id } : undefined;

  async function save(submit: boolean) {
    if (!cust || !svc || !site) return Alert.alert('Thiếu thông tin', 'Chọn khách hàng, loại dịch vụ và điểm lắp đặt');
    if (!survey && (!contract || !account.trim())) return Alert.alert('Thiếu thông tin', 'WO triển khai cần Hợp đồng đã ký và Tên account');
    setBusy(submit ? 'submit' : 'save');
    try {
      const r: any = await api('/crm/api/work-orders', { body: { customer_id: cust.id, service_type: svc.name, site_id: site.id, contract_id: contract?.id || null,
        quotation_id: quote?.id || null, account_name: account, install_address: addr || site.address || '', service_detail: detail,
        sla_deadline: deadline || null, priority, sla_level: sla, notes } });
      if (submit && r.id) await api(`/crm/api/work-orders/${r.id}/status`, { method: 'PUT', body: { status: 'pending_approval' } });
      Alert.alert(submit ? 'Đã tạo & gửi duyệt' : 'Đã tạo WO (nháp)', r.wo_code);
      if (r.id) router.replace(`/doc/crm_wo/${r.id}`); else router.back();
    } catch (e: any) { Alert.alert('Không tạo được', e.message); }
    finally { setBusy(''); }
  }
  return (
    <FormScreen><Screen>
      <Picker label="Khách hàng" required value={cust} onChange={o => { setCust(o); setSite(null); setContract(null); setQuote(null); }} source="customers" />
      <Picker label="Loại dịch vụ" required value={svc} onChange={setSvc} source="service_groups" />
      <Picker label="Điểm lắp đặt" required value={site} onChange={o => { setSite(o); if (o?.address && !addr) setAddr(o.address); }} source="sites" params={cp} disabled={!cust}
        renderSub={o => [o.address, o.province].filter(Boolean).join(', ')} />
      {cust ? <T size={12} color={t.muted}>Chưa có điểm lắp đặt? Mở khách hàng → Thêm điểm lắp đặt.</T> : null}
      {!survey ? (<>
        <Picker label="Hợp đồng đã ký" required value={contract} onChange={setContract} source="contracts" params={cp} disabled={!cust} renderSub={o => o.service_summary} />
        <Field label="Tên account * (mã tỉnh_mã DV_ tự ghép)" value={account} onChangeText={setAccount} autoCapitalize="none" placeholder="VD: congtyabc" />
      </>) : null}
      <Picker label="Báo giá liên quan" value={quote} onChange={setQuote} source="quotations" params={cp} disabled={!cust} allowClear />
      <Field label="Địa chỉ lắp đặt" value={addr} onChangeText={setAddr} />
      <Field label="Chi tiết dịch vụ" value={detail} onChangeText={setDetail} multiline />
      <DateField label="Hạn hoàn thành" value={deadline} onChange={setDeadline} quick={[3, 7, 14]} />
      <Chips label="Ưu tiên" value={priority} onChange={setPriority} options={[{ value: 'normal', label: 'Thường' }, { value: 'urgent', label: 'Khẩn' }, { value: 'critical', label: 'Nghiêm trọng' }]} />
      <Chips label="Mức SLA" value={sla} onChange={setSla} options={[{ value: 'standard', label: 'Tiêu chuẩn' }, { value: 'premium', label: 'Cao cấp' }, { value: 'critical', label: 'Nghiêm trọng' }]} />
      <Field label="Ghi chú cho kỹ thuật" value={notes} onChangeText={setNotes} multiline />
      <Btn kind="ghost" title="Lưu nháp" loading={busy === 'save'} onPress={() => save(false)} />
      <Btn icon="send" title="Tạo & gửi duyệt" loading={busy === 'submit'} onPress={() => save(true)} />
    </Screen></FormScreen>
  );
}
