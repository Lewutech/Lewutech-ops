import { useEffect, useState } from 'react';
import { Alert, View } from 'react-native';
import { router, Stack, useLocalSearchParams } from 'expo-router';
import { api } from '@/lib/api';
import { useApi } from '@/lib/useApi';
import { qty, useTheme } from '@/lib/theme';
import { Btn, Card, Empty, Field, H, Row, Screen, T } from '@/components/ui';
import { DateField, FormScreen, NumField, today } from '@/components/form';

export default function ReceivePO() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const t = useTheme();
  const { data: po, loading, error, reload } = useApi<any>(`/wms/api/po/${id}`, { refocus: false });
  const [recv, setRecv] = useState<Record<number, string>>({});
  const [dn, setDn] = useState('');
  const [date, setDate] = useState(today());
  const [notes, setNotes] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!po) return;
    const m: Record<number, string> = {};
    po.lines.forEach((l: any) => { const rem = Number(l.quantity) - Number(l.qty_received); m[l.id] = rem > 0 ? String(rem) : '0'; });
    setRecv(m);
  }, [po]);
  if (!po) return <Screen><Empty loading={loading} error={error} onRetry={reload} /></Screen>;

  async function save() {
    const lines = po.lines.map((l: any) => ({ po_line_id: l.id, quantity: Number(recv[l.id] || 0) })).filter((l: any) => l.quantity > 0);
    if (!lines.length) return Alert.alert('Chưa nhập số lượng nhận');
    setBusy(true);
    try {
      const r: any = await api(`/wms/api/po/${id}/receive`, { body: { delivery_note_no: dn, delivery_date: date || null, notes, lines } });
      Alert.alert('Đã ghi nhận nhận hàng', `${r.grn_no}${r.po_closed ? ' — PO đã nhận đủ và được đóng' : ''}. Thủ kho sẽ được báo để lập phiếu nhập kho.`);
      router.back();
    } catch (e: any) { Alert.alert('Không ghi nhận được', e.message); }
    finally { setBusy(false); }
  }

  return (
    <FormScreen><Screen>
      <Stack.Screen options={{ title: 'Nhận hàng ' + po.po_no }} />
      <Card><Row label="Nhà cung cấp" value={po.supplier_name} /><Row label="Kho nhận" value={po.warehouse_name} /></Card>
      <Field label="Số phiếu giao hàng của NCC" value={dn} onChangeText={setDn} autoCapitalize="characters" />
      <DateField label="Ngày giao" value={date} onChange={setDate} quick={[0, -1]} />
      <H sub="Mặc định = số còn phải nhận; sửa nếu NCC giao thiếu">Số lượng nhận</H>
      {po.lines.map((l: any) => {
        const rem = Number(l.quantity) - Number(l.qty_received);
        return (
          <Card key={l.id} style={{ flexDirection: 'row', alignItems: 'center', gap: 10, opacity: rem > 0 ? 1 : 0.5 }}>
            <View style={{ flex: 1 }}>
              <T weight="700">{l.product_name}</T>
              <T size={12} color={t.muted}>{l.product_code} · đặt {qty(l.quantity)}, đã nhận {qty(l.qty_received)}, còn {qty(rem)} {l.uom || ''}</T>
            </View>
            <NumField value={recv[l.id] || ''} onChange={v => setRecv({ ...recv, [l.id]: v })} style={{ width: 80, textAlign: 'center' }} />
          </Card>
        );
      })}
      <Field label="Ghi chú" value={notes} onChangeText={setNotes} />
      <Btn icon="checkmark-circle" kind="success" title="Ghi nhận nhận hàng (GRN)" loading={busy} onPress={save} />
    </Screen></FormScreen>
  );
}
