import { useState } from 'react';
import { Alert } from 'react-native';
import { router } from 'expo-router';
import { api } from '@/lib/api';
import { Btn, Field, Screen, T } from '@/components/ui';
import { FormScreen, Opt, Picker } from '@/components/form';

/** Thay thiết bị lỗi tại thuê bao: thu hồi serial cũ (tạo RMA), lắp serial mới. */
export default function ReplaceDevice() {
  const [oldS, setOld] = useState<Opt | null>(null);
  const [newS, setNew] = useState<Opt | null>(null);
  const [newCode, setNewCode] = useState('');
  const [wh, setWh] = useState<Opt | null>(null);
  const [sup, setSup] = useState<Opt | null>(null);
  const [sub, setSub] = useState('');
  const [issue, setIssue] = useState('');
  const [notes, setNotes] = useState('');
  const [busy, setBusy] = useState(false);
  async function resolveNew() {
    try { const r: any = await api(`/api/v1/serial-resolve?code=${encodeURIComponent(newCode.trim())}`); setNew({ id: r.data.id, name: `${r.data.serial} — ${r.data.product_name} (${r.data.warehouse_name || ''})` }); }
    catch (e: any) { Alert.alert('Serial mới không hợp lệ', e.message); }
  }
  async function save() {
    if (!oldS || !newS || !wh) return Alert.alert('Thiếu thông tin', 'Chọn serial cũ, serial mới và kho thu hồi');
    setBusy(true);
    try { await api('/wms/api/replace-device', { body: { old_serial_id: oldS.id, new_serial_id: newS.id, subscriber_id: sub || oldS.subscriber_id || '', warehouse_id: wh.id, rma_issue: issue, supplier_id: sup?.id || null, notes } });
      Alert.alert('Đã thay thiết bị'); router.back(); }
    catch (e: any) { Alert.alert('Không thực hiện được', e.message); }
    finally { setBusy(false); }
  }
  return (
    <FormScreen><Screen>
      <Picker label="Thiết bị đang lắp (serial cũ / mã thuê bao)" required value={oldS} onChange={o => { setOld(o); if (o?.subscriber_id) setSub(o.subscriber_id); }}
        source="/wms/api/serials/search-installed" renderSub={o => [o.product_name, o.subscriber_id].filter(Boolean).join(' · ')} />
      <Field label="Serial mới (đang tồn kho) *" value={newCode} onChangeText={setNewCode} autoCapitalize="characters" onSubmitEditing={resolveNew} onBlur={() => newCode.trim() && resolveNew()} />
      {newS ? <T size={12}>Đã chọn: {newS.name}</T> : null}
      <Field label="Mã thuê bao" value={sub} onChangeText={setSub} />
      <Picker label="Kho nhận thiết bị thu hồi" required value={wh} onChange={setWh} source="warehouses" renderSub={o => o.type} />
      <Field label="Lỗi của thiết bị cũ (tạo phiếu RMA)" value={issue} onChangeText={setIssue} />
      <Picker label="NCC bảo hành" value={sup} onChange={setSup} source="suppliers" allowClear />
      <Field label="Ghi chú" value={notes} onChangeText={setNotes} />
      <Btn icon="swap-horizontal" title="Thay thiết bị" loading={busy} onPress={save} />
    </Screen></FormScreen>
  );
}
