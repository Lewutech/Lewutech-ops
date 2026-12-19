import { useState } from 'react';
import { Alert, View } from 'react-native';
import { router } from 'expo-router';
import { api } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { useApi } from '@/lib/useApi';
import { dt, useTheme } from '@/lib/theme';
import { expectScan } from '@/lib/scan';
import { Badge, Btn, Card, Empty, Field, H, Screen, Segmented, statusTone, T } from '@/components/ui';
import { Chips, Opt, Picker } from '@/components/form';

const NEXT: Record<string, { value: string; label: string }[]> = {
  received: [{ value: 'sent_to_supplier', label: 'Đã gửi NCC' }, { value: 'repaired', label: 'Đã sửa' }, { value: 'replaced', label: 'Đổi mới' }, { value: 'disposed', label: 'Thanh lý' }],
  sent_to_supplier: [{ value: 'repaired', label: 'Đã sửa' }, { value: 'replaced', label: 'Đổi mới' }, { value: 'disposed', label: 'Thanh lý' }],
};

/** Bảo hành / RMA: tạo phiếu, cập nhật tình trạng; thay thiết bị cho thuê bao. */
export default function Rma() {
  const t = useTheme();
  const { me } = useAuth();
  const [st, setSt] = useState('open');
  const { data, loading, error, reload } = useApi<any[]>(`/api/v1/rma?status=${st}`);
  const [creating, setCreating] = useState(false);
  const [serial, setSerial] = useState<Opt | null>(null);
  const [issue, setIssue] = useState('');
  const [sup, setSup] = useState<Opt | null>(null);
  const [open, setOpen] = useState<number | null>(null);
  const [next, setNext] = useState('');
  const [resolution, setResolution] = useState('');
  const [busy, setBusy] = useState('');
  const ro = me?.is_readonly;

  async function findSerial(code: string) {
    try {
      const r: any = await api(`/api/v1/serial?q=${encodeURIComponent(code)}`);
      const it = (r.data || []).find((x: any) => x.serial.toUpperCase() === code.toUpperCase()) || r.data?.[0];
      if (!it) return Alert.alert('Không tìm thấy serial', code);
      setSerial({ id: it.id, name: `${it.serial} — ${it.product_name}`, status: it.status_label });
    } catch (e: any) { Alert.alert('Lỗi', e.message); }
  }
  async function create() {
    if (!serial || !issue.trim()) return Alert.alert('Chọn serial và mô tả lỗi');
    setBusy('c');
    try { await api('/wms/api/rma', { body: { serial_item_id: serial.id, issue, supplier_id: sup?.id || null } }); setCreating(false); setSerial(null); setIssue(''); reload(); Alert.alert('Đã tạo phiếu RMA'); }
    catch (e: any) { Alert.alert('Không tạo được', e.message); }
    finally { setBusy(''); }
  }
  async function update(id: number) {
    if (!next) return;
    setBusy('u' + id);
    try { await api(`/wms/api/rma/${id}/status`, { method: 'PUT', body: { status: next, resolution } }); setOpen(null); setNext(''); setResolution(''); reload(); }
    catch (e: any) { Alert.alert('Không cập nhật được', e.message); }
    finally { setBusy(''); }
  }
  return (
    <Screen refreshing={loading} onRefresh={reload}>
      {!ro ? (
        <View style={{ flexDirection: 'row', gap: 8 }}>
          <Btn small icon="add-circle" title="Phiếu RMA" onPress={() => setCreating(!creating)} style={{ flex: 1 }} />
          {me && !['technician', 'noc', 'rma'].includes(me.role) ? <Btn small icon="swap-horizontal" title="Thay thiết bị" onPress={() => router.push('/form/replace')} style={{ flex: 1 }} /> : null}
        </View>) : null}
      {creating ? (
        <Card style={{ gap: 8 }}>
          <T weight="700">Phiếu bảo hành mới</T>
          <View style={{ flexDirection: 'row', gap: 6 }}>
            <View style={{ flex: 1 }}><T size={13} color={serial ? t.text : t.muted}>{serial ? serial.name : 'Chưa chọn serial'}</T></View>
            <Btn small icon="scan" title="Quét" onPress={() => { expectScan(findSerial); router.push('/scan'); }} />
          </View>
          <Field placeholder="Hoặc gõ serial rồi Enter" autoCapitalize="characters" onSubmitEditing={e => findSerial(e.nativeEvent.text)} />
          <Field label="Mô tả lỗi *" value={issue} onChangeText={setIssue} multiline />
          <Picker label="Gửi bảo hành tới NCC" value={sup} onChange={setSup} source="suppliers" allowClear />
          <Btn title="Tạo phiếu RMA" loading={busy === 'c'} onPress={create} />
        </Card>) : null}
      <Segmented value={st} onChange={setSt} options={[{ value: 'open', label: 'Đang xử lý' }, { value: 'repaired', label: 'Đã sửa' }, { value: 'replaced', label: 'Đổi mới' }, { value: 'disposed', label: 'Thanh lý' }, { value: '', label: 'Tất cả' }]} />
      <H>Phiếu bảo hành</H>
      {!data ? <Empty loading={loading} error={error} onRetry={reload} /> : !data.length ? <Empty text="Không có phiếu" /> : data.map(r => (
        <Card key={r.id} style={{ gap: 4 }} onPress={!ro && NEXT[r.status] ? () => { setOpen(open === r.id ? null : r.id); setNext(''); } : undefined}>
          <View style={{ flexDirection: 'row', gap: 8, alignItems: 'center' }}>
            <T weight="800" style={{ flex: 1 }}>{r.ticket_no}</T><Badge label={r.status_label} tone={statusTone(r.status === 'received' ? 'pending' : r.status === 'sent_to_supplier' ? 'in_transit' : r.status === 'disposed' ? 'cancelled' : 'completed')} />
          </View>
          <T size={13}>{r.product_name} · <T size={13} mono>{r.serial}</T></T>
          <T size={12} color={t.text2}>{r.issue}</T>
          <T size={11} color={t.muted}>{dt(r.created_at)} · {r.creator_name}{r.supplier_name ? ' · NCC ' + r.supplier_name : ''}{r.resolution ? ' · ' + r.resolution : ''}</T>
          {open === r.id && NEXT[r.status] ? (
            <View style={{ gap: 8, marginTop: 6 }}>
              <Chips value={next} onChange={setNext} options={NEXT[r.status]} />
              <Field placeholder="Kết quả xử lý" value={resolution} onChangeText={setResolution} />
              <Btn small title="Cập nhật" disabled={!next} loading={busy === 'u' + r.id} onPress={() => update(r.id)} />
            </View>) : null}
        </Card>))}
    </Screen>
  );
}
