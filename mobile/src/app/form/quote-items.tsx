import { useState } from 'react';
import { Alert, Pressable, View } from 'react-native';
import { router, Stack, useLocalSearchParams } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { api } from '@/lib/api';
import { useApi } from '@/lib/useApi';
import { qty, useTheme, vnd } from '@/lib/theme';
import { Btn, Card, Empty, Field, H, Row, Screen, T } from '@/components/ui';
import { Chips, FormScreen, MoneyField, NumField, Opt, Picker } from '@/components/form';

/** Dòng dịch vụ của báo giá: thêm, sửa, xóa; gửi duyệt. */
export default function QuoteItems() {
  const { id } = useLocalSearchParams<{ id: string; code?: string }>();
  const t = useTheme();
  const { data, loading, error, reload } = useApi<any>(`/api/v1/quotations/${id}/items`);
  const [edit, setEdit] = useState<number | null>(null);
  const [svc, setSvc] = useState<Opt | null>(null);
  const [f, setF] = useState({ name: '', spec: '', unit: 'Tháng', q: '1', price: '', disc: '', vat: '10', group: 'other', code: '', bill: 'monthly', months: '' });
  const [busy, setBusy] = useState('');
  const [siteA, setSiteA] = useState<Opt | null>(null);
  const [siteB, setSiteB] = useState<Opt | null>(null);
  const set = (k: keyof typeof f) => (v: string) => setF({ ...f, [k]: v });
  if (!data) return <Screen><Empty loading={loading} error={error} onRetry={reload} /></Screen>;
  const q = data.quotation; const items: any[] = data.items; const draft = q.status === 'draft';
  // Kieu dia diem theo nhom dich vu: 'single' (1 dia diem lap dat) | 'two' (A–B)
  const modes: Record<string, string> = data.endpoint_modes || Object.fromEntries((data.endpoint_groups || []).map((g: string) => [g, 'two']));
  const epMode = modes[(f.group || '').trim().toLowerCase()] || modes[((svc as any)?.group_name || '').trim().toLowerCase()] || '';
  const needEp = !!epMode; const two = epMode === 'two';
  const sp = { customer_id: q.customer_id };

  function reset() { setEdit(null); setSvc(null); setSiteA(null); setSiteB(null); setF({ name: '', spec: '', unit: 'Tháng', q: '1', price: '', disc: '', vat: '10', group: 'other', code: '', bill: 'monthly', months: '' }); }
  function pickSvc(o: Opt | null) {
    setSvc(o); if (!o) return;
    setF({ ...f, name: o.name, spec: o.spec || '', unit: o.unit || 'Tháng', price: String(Math.round(Number(o.monthly_price || o.default_price || 0)) || ''),
      disc: o.default_discount_pct ? String(o.default_discount_pct) : '', vat: String(Math.round(Number(o.vat_rate ?? 10))), group: o.group_name || o.service_group || 'other', code: o.code || '', bill: 'monthly', months: '' });
  }
  function startEdit(it: any) {
    setEdit(it.id); setSvc(null);
    setSiteA(it.site_a_id ? { id: it.site_a_id, name: it.point_a || 'Điểm A' } : null);
    setSiteB(it.site_b_id ? { id: it.site_b_id, name: it.point_b || 'Điểm B' } : null);
    setF({ name: it.service_name, spec: it.spec || '', unit: it.unit || 'Tháng', q: String(Number(it.quantity)), price: String(Math.round(Number(it.unit_price))),
      disc: it.discount_pct ? String(Number(it.discount_pct)) : '', vat: String(Math.round(Number(it.vat_rate ?? 10))), group: it.service_group || 'other', code: it.service_code || '',
      bill: it.billing_type || 'monthly', months: it.prepaid_months ? String(it.prepaid_months) : '' });
  }
  async function saveItem() {
    if (!f.name.trim()) return Alert.alert('Chọn hoặc nhập tên dịch vụ');
    const body = { service_code: f.code, service_name: f.name, service_group: f.group, spec: f.spec, unit: f.unit, quantity: Number(f.q || 1),
      unit_price: Number(f.price || 0), discount_pct: Number(f.disc || 0), vat_rate: Number(f.vat),
      billing_type: f.bill, prepaid_months: f.bill === 'prepaid' ? Number(f.months || 0) || null : null } as any;
    if (f.bill === 'prepaid' && !body.prepaid_months) return Alert.alert('Nhập số tháng trả trước');
    if (two) {
      if (!siteA || !siteB) return Alert.alert('Chọn Điểm đầu (A) và Điểm cuối (B)', 'Dịch vụ kênh cần 2 địa điểm lắp đặt của khách hàng');
      if (siteA.id === siteB.id) return Alert.alert('Điểm đầu và Điểm cuối phải khác nhau');
      body.site_a_id = siteA.id; body.site_b_id = siteB.id;
    } else if (needEp) {
      if (!siteA) return Alert.alert('Chọn Địa điểm lắp đặt');
      body.site_a_id = siteA.id; body.site_b_id = null;
    }
    setBusy('save');
    try {
      if (edit) await api(`/crm/api/quotations/${id}/items/${edit}`, { method: 'PUT', body });
      else await api(`/crm/api/quotations/${id}/items`, { body });
      reset(); reload();
    } catch (e: any) { Alert.alert('Không lưu được', e.message); }
    finally { setBusy(''); }
  }
  function del(it: any) {
    Alert.alert('Xóa dòng?', it.service_name, [{ text: 'Hủy', style: 'cancel' }, { text: 'Xóa', style: 'destructive', onPress: async () => {
      try { await api(`/crm/api/quotations/${id}/items/${it.id}`, { method: 'DELETE' }); if (edit === it.id) reset(); reload(); }
      catch (e: any) { Alert.alert('Không xóa được', e.message); }
    } }]);
  }
  async function submit() {
    setBusy('submit');
    try { await api(`/crm/api/quotations/${id}/status`, { method: 'PUT', body: { status: 'pending_approval' } }); Alert.alert('Đã gửi duyệt báo giá'); router.replace(`/doc/quotation/${id}`); }
    catch (e: any) { Alert.alert('Không gửi được', e.message); }
    finally { setBusy(''); }
  }
  return (
    <FormScreen><Screen refreshing={loading} onRefresh={reload}>
      <Stack.Screen options={{ title: 'Báo giá ' + q.code }} />
      <Card style={{ gap: 2 }}>
        <T weight="800">{q.customer_name}</T>
        <Row label="Tạm tính" value={vnd(q.total_amount) + ' đ'} /><Row label="VAT" value={vnd(q.vat_amount) + ' đ'} /><Row label="Tổng cộng" value={vnd(q.grand_total) + ' đ'} />
      </Card>
      {!draft ? <T color={t.warn}>Báo giá không còn ở trạng thái Nháp — chỉ xem được, không sửa dòng.</T> : null}
      <H>Dòng dịch vụ ({items.length})</H>
      {items.map(it => (
        <Card key={it.id} onPress={draft ? () => startEdit(it) : undefined} style={{ flexDirection: 'row', gap: 10, alignItems: 'center', borderColor: edit === it.id ? t.accent : t.border }}>
          <View style={{ flex: 1, gap: 2 }}>
            <T weight="700">{it.service_name}{it.spec ? <T size={12} color={t.muted}> ({it.spec})</T> : null}</T>
            {it.point_a ? <T size={12} color={t.accent}>{it.point_b ? `A · ${it.point_a}\nB · ${it.point_b}` : `Địa điểm · ${it.point_a}`}</T> : null}
            {it.is_combo && it.components?.length ? <T size={12} color={t.text2}>{'Gói Combo\n' + it.components.map((c: any) => `• ${c.role === 'main' ? 'Chính' : c.role === 'backup' ? 'Dự phòng' : 'Thành phần'}${c.isp ? ' (' + c.isp + ')' : ''}: ${c.name}${c.bw_domestic ? ' · TN ' + c.bw_domestic : ''}${c.bw_intl ? ' · QT ' + c.bw_intl : ''}${c.point_a ? '\n   📍 ' + c.point_a + (c.point_b ? ' ⇄ ' + c.point_b : '') : ''}`).join('\n') + '\n(Sửa thành phần gói trên web)'}</T> : null}
            {it.billing_type === 'prepaid' ? <T size={12} color={t.muted}>Trả trước {it.prepaid_months || ''} tháng</T> : it.billing_type === 'one_time' ? <T size={12} color={t.muted}>Thu một lần</T> : null}
            <T size={12} color={t.muted}>{qty(it.quantity)} {it.unit} × {vnd(it.unit_price)}{Number(it.discount_pct) ? ` − ${Number(it.discount_pct)}%` : ''} · VAT {Number(it.vat_rate)}%</T>
          </View>
          <T weight="700">{vnd(it.line_total)}</T>
          {draft ? <Pressable hitSlop={10} onPress={() => del(it)}><Ionicons name="trash-outline" size={20} color={t.bad} /></Pressable> : null}
        </Card>))}
      {draft ? (<>
        <H>{edit ? 'Sửa dòng' : 'Thêm dịch vụ'}</H>
        {!edit ? <Picker label="Dịch vụ trong danh mục" value={svc} onChange={pickSvc} source="services" allowClear renderSub={o => [o.group_name, o.unit].filter(Boolean).join(' · ')} /> : null}
        <Field label="Tên dịch vụ trên báo giá *" value={f.name} onChangeText={set('name')} />
        <Field label="Thông số" value={f.spec} onChangeText={set('spec')} />
        {needEp ? (
          <Card style={{ gap: 8, borderColor: t.accent }}>
            <T size={12} color={t.muted}>{two ? 'Dịch vụ kênh 2 đầu' : 'Dịch vụ theo địa điểm'}: chọn địa điểm lắp đặt của khách hàng (thêm địa điểm mới ở hồ sơ khách hàng).</T>
            <Picker label={two ? 'Điểm đầu (A)' : 'Địa điểm lắp đặt'} required value={siteA} onChange={setSiteA} source="sites" params={sp} renderSub={o => [o.address, o.province].filter(Boolean).join(', ')} />
            {two ? <Picker label="Điểm cuối (B)" required value={siteB} onChange={setSiteB} source="sites" params={sp} renderSub={o => [o.address, o.province].filter(Boolean).join(', ')} /> : null}
          </Card>) : null}
        <View style={{ flexDirection: 'row', gap: 8 }}>
          <View style={{ flex: 1 }}><NumField label="Số lượng" value={f.q} onChange={set('q')} /></View>
          <View style={{ flex: 1 }}><Field label="Đơn vị" value={f.unit} onChangeText={set('unit')} /></View>
        </View>
        <MoneyField label="Đơn giá (chưa VAT)" value={f.price} onChange={set('price')} />
        <Chips label="Hình thức tính cước" value={f.bill} onChange={set('bill')} options={[{ value: 'monthly', label: 'Hàng tháng' }, { value: 'prepaid', label: 'Trả trước' }, { value: 'one_time', label: 'Một lần' }]} />
        {f.bill === 'prepaid' ? <NumField label="Số tháng trả trước" value={f.months} onChange={set('months')} /> : null}
        <View style={{ flexDirection: 'row', gap: 8 }}>
          <View style={{ flex: 1 }}><NumField label="Chiết khấu %" value={f.disc} onChange={set('disc')} /></View>
          <View style={{ flex: 1.4 }}><Chips label="VAT" value={f.vat} onChange={set('vat')} options={[{ value: '0', label: '0%' }, { value: '8', label: '8%' }, { value: '10', label: '10%' }]} /></View>
        </View>
        <View style={{ flexDirection: 'row', gap: 8 }}>
          {edit ? <Btn kind="ghost" title="Hủy sửa" onPress={reset} style={{ flex: 1 }} /> : null}
          <Btn kind="ghost" icon={edit ? 'save' : 'add-circle'} title={edit ? 'Lưu dòng' : 'Thêm dòng'} loading={busy === 'save'} onPress={saveItem} style={{ flex: 1 }} />
        </View>
        <Btn icon="send" title="Gửi duyệt báo giá" loading={busy === 'submit'} disabled={!items.length} onPress={submit} />
      </>) : null}
    </Screen></FormScreen>
  );
}
