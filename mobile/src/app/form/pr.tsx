import { useEffect, useState } from 'react';
import { Alert, View } from 'react-native';
import { router, Stack, useLocalSearchParams } from 'expo-router';
import { api } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { Btn, Field, H, Screen } from '@/components/ui';
import { FormScreen, Line, LinesEditor, Opt, Picker } from '@/components/form';

export default function PRForm() {
  const { me } = useAuth();
  const { id } = useLocalSearchParams<{ id?: string }>();
  const [wh, setWh] = useState<Opt | null>(null);
  const [sup, setSup] = useState<Opt | null>(null);
  const [notes, setNotes] = useState('');
  const [lines, setLines] = useState<Line[]>([]);
  const [busy, setBusy] = useState('');
  useEffect(() => {
    if (!id) return;
    api<any>(`/wms/api/pr/${id}`).then(r => {
      const d = r.data;
      setWh({ id: d.warehouse_id, name: d.warehouse_name }); if (d.supplier_id) setSup({ id: d.supplier_id, name: d.supplier_name });
      setNotes(d.notes || '');
      setLines(d.lines.map((l: any) => ({ product: { id: l.product_id, name: l.product_name, code: l.product_code, uom: l.uom }, quantity: String(Number(l.quantity)), unit_price: String(Math.round(Number(l.unit_price || 0))) })));
    }).catch(e => Alert.alert('Không tải được PR', e.message));
  }, [id]);

  async function save(submit: boolean) {
    if (!wh) return Alert.alert('Thiếu thông tin', 'Chọn kho nhận hàng');
    if (!lines.length) return Alert.alert('Thiếu thông tin', 'Thêm ít nhất 1 mặt hàng');
    if (lines.some(l => !(Number(l.quantity) > 0))) return Alert.alert('Số lượng không hợp lệ', 'Mỗi dòng phải có số lượng > 0');
    setBusy(submit ? 'submit' : 'save');
    try {
      const body = { warehouse_id: wh.id, supplier_id: sup?.id || null, notes,
        lines: lines.map(l => ({ product_id: l.product.id, quantity: Number(l.quantity), unit_price: Number(l.unit_price || 0) })) };
      let pid: any = id, no = '';
      if (id) await api(`/wms/api/pr/${id}`, { method: 'PUT', body });
      else { const r: any = await api('/wms/api/pr', { body }); pid = r.id; no = r.pr_no; }
      if (submit) await api(`/wms/api/pr/${pid}/submit`, { body: {} });
      Alert.alert(submit ? 'Đã gửi duyệt' : 'Đã lưu', no);
      router.replace(`/doc/pr/${pid}`);
    } catch (e: any) { Alert.alert('Không lưu được', e.message); }
    finally { setBusy(''); }
  }

  return (
    <FormScreen><Screen>
      {id ? <Stack.Screen options={{ title: 'Sửa PR (nháp)' }} /> : null}
      <Picker label="Kho nhận hàng" required value={wh} onChange={setWh} source="warehouses"
        filter={o => !me?.scoped_warehouse_id || o.id === me.scoped_warehouse_id} />
      <Picker label="Nhà cung cấp (có thể chọn sau)" value={sup} onChange={setSup} source="suppliers" allowClear />
      <Field label="Ghi chú / lý do mua" value={notes} onChangeText={setNotes} multiline />
      <H>Mặt hàng cần mua</H>
      <LinesEditor lines={lines} setLines={setLines} />
      <View style={{ flexDirection: 'row', gap: 8 }}>
        <Btn kind="ghost" title="Lưu nháp" loading={busy === 'save'} onPress={() => save(false)} style={{ flex: 1 }} />
        <Btn icon="send" title="Lưu & gửi duyệt" loading={busy === 'submit'} onPress={() => save(true)} style={{ flex: 1.3 }} />
      </View>
    </Screen></FormScreen>
  );
}
