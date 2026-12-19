import { useEffect, useState } from 'react';
import { Alert, Switch, View } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { api } from '@/lib/api';
import { useTheme, vnd } from '@/lib/theme';
import { Btn, Card, Field, Row, Screen, T } from '@/components/ui';
import { Chips, DateField, FormScreen, NumField, Opt, Picker, today } from '@/components/form';

function addMonths(iso: string, m: number) {
  const d = new Date(iso + 'T00:00:00'); const day = d.getDate();
  d.setMonth(d.getMonth() + m); if (d.getDate() < day) d.setDate(0); d.setDate(d.getDate() - 1);
  const p = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

/** Tạo hợp đồng – CHỈ từ báo giá đã duyệt (đã duyệt / đã gửi / KH chấp nhận), mỗi báo giá 1 hợp đồng.
 *  Bên A, người liên hệ, địa chỉ lắp đặt và bản tiếng Anh do máy chủ tự điền. Gia hạn: nút Gia hạn trên hợp đồng. */
export default function ContractForm() {
  const t = useTheme();
  const p = useLocalSearchParams<{ quotation_id?: string; quotation_code?: string; customer_id?: string }>();
  const [quote, setQuote] = useState<Opt | null>(p.quotation_id ? { id: Number(p.quotation_id), name: p.quotation_code || 'Báo giá' } : null);
  const [party, setParty] = useState<any>(null);
  const [no, setNo] = useState('');
  const [lang, setLang] = useState('bilingual');
  const [cycle, setCycle] = useState('monthly');
  const [signed, setSigned] = useState('');
  const [start, setStart] = useState(today());
  const [months, setMonths] = useState('12');
  const [end, setEnd] = useState(addMonths(today(), 12));
  const [sla, setSla] = useState('99.5');
  const [autoRenew, setAutoRenew] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => { api<any>('/crm/api/contracts/next-no').then(r => setNo(n => n || r.contract_no || '')).catch(() => {}); }, []);
  useEffect(() => {
    if (!p.quotation_id || quote?.customer_id) return;
    api<any>(`/api/v1/quotations/${p.quotation_id}/items`).then(r => {
      const q = r.data.quotation;
      setQuote({ id: q.id, name: `${q.code} — ${q.customer_name}`, code: q.code, grand_total: q.grand_total, customer_id: q.customer_id, customer_name: q.customer_name });
    }).catch(() => {});
  }, [p.quotation_id]);
  useEffect(() => {
    setParty(null);
    if (!quote?.customer_id) return;
    api<any>(`/crm/api/customers/${quote.customer_id}/legal`).then(r => setParty(r)).catch(() => {});
  }, [quote?.customer_id]);
  useEffect(() => { const m = Number(months); if (start && m > 0) setEnd(addMonths(start, m)); }, [start, months]);

  async function save() {
    if (!quote) return Alert.alert('Chọn báo giá', 'Hợp đồng chỉ tạo từ báo giá đã duyệt');
    if (!no.trim()) return Alert.alert('Nhập số hợp đồng');
    setBusy(true);
    try {
      const r: any = await api('/crm/api/contracts', { body: { quotation_id: quote.id, customer_id: quote.customer_id, contract_no: no.trim(),
        template_lang: lang, total_value: Number(quote.grand_total || 0), payment_cycle: cycle, signed_date: signed || null,
        start_date: start || null, end_date: end || null, sla_uptime: Number(sla || 99.5), auto_renew: autoRenew } });
      Alert.alert(r.appendix_id ? 'Đã tạo hợp đồng + Phụ lục 01 kèm theo (nháp)' : 'Đã tạo hợp đồng (nháp)', no);
      router.replace(`/contract/${r.id}`);
    } catch (e: any) { Alert.alert('Không tạo được', e.message); }
    finally { setBusy(false); }
  }
  const pa = party?.party_a; const ins = party?.install;
  return (
    <FormScreen><Screen>
      <Picker label="Báo giá đã duyệt" required value={quote} onChange={setQuote} source="contract_quotations"
        renderSub={o => `${o.customer_name || ''} · ${vnd(o.grand_total || 0)} đ`} />
      <T size={12} color={t.muted}>Chỉ hiện báo giá đã duyệt chưa có hợp đồng. Gia hạn hợp đồng cũ: mở hợp đồng → Gia hạn.</T>
      <Field label="Số hợp đồng *" value={no} onChangeText={setNo} autoCapitalize="characters" />
      <Chips label="Mẫu Word" value={lang} onChange={setLang} options={[{ value: 'bilingual', label: 'Song ngữ Việt – Anh' }, { value: 'vi', label: 'Tiếng Việt' }]} />
      <Chips label="Chu kỳ thanh toán" value={cycle} onChange={setCycle} options={[{ value: 'monthly', label: 'Tháng' }, { value: 'quarterly', label: 'Quý' }, { value: 'yearly', label: 'Năm' }, { value: 'one_time', label: 'Một lần' }]} />
      <DateField label="Ngày ký" value={signed} onChange={setSigned} quick={[0]} />
      <DateField label="Hiệu lực từ" value={start} onChange={setStart} quick={[0, 7]} />
      <NumField label="Thời hạn (tháng)" value={months} onChange={setMonths} />
      <DateField label="Hiệu lực đến" value={end} onChange={setEnd} />
      <NumField label="Cam kết uptime (%)" value={sla} onChange={setSla} />
      <View style={{ flexDirection: 'row', alignItems: 'center' }}><T style={{ flex: 1 }}>Tự động gia hạn</T><Switch value={autoRenew} onValueChange={setAutoRenew} /></View>
      {pa ? (
        <Card style={{ gap: 4 }}>
          <T weight="700">Bên A sẽ được điền tự động</T>
          <Row label="Pháp nhân" value={pa.org_name} />
          {pa.org_name_en ? <Row label="Tiếng Anh" value={pa.org_name_en} /> : null}
          <Row label="Đại diện" value={[pa.legal_rep_name, pa.legal_rep_title].filter(Boolean).join(' – ') || '— chưa có'} />
          <Row label="MST" value={pa.tax_code || '— chưa có'} />
          <Row label="Địa chỉ" value={pa.address || '— chưa có'} />
          <Row label="Liên hệ lắp đặt" value={[ins?.install_contact_name, ins?.install_contact_phone].filter(Boolean).join(' · ') || '—'} />
          {!pa.legal_rep_name || !pa.address ? <T size={12} color={t.warn}>Còn thiếu thông tin pháp nhân – bổ sung trong hợp đồng sau khi tạo, hệ thống lưu lại vào hồ sơ khách hàng.</T> : null}
        </Card>) : null}
      <Btn icon="ribbon" title="Tạo hợp đồng" loading={busy} onPress={save} disabled={!quote} />
    </Screen></FormScreen>
  );
}
