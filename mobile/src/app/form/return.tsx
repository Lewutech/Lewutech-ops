import { useState } from 'react';
import { Alert, Pressable, View } from 'react-native';
import { router } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { api } from '@/lib/api';
import { qty, useTheme } from '@/lib/theme';
import { expectScan } from '@/lib/scan';
import { Btn, Card, Field, H, Screen, T } from '@/components/ui';
import { FormScreen, MoneyField, NumField, Opt, Picker, PickerModal } from '@/components/form';

type Ln = { product: Opt; quantity: string; unit_price: string; reason: string; serials: string[] };

/** Trả hàng NCC (lưu nháp, xác nhận sau sẽ xuất kho). */
export default function ReturnForm() {
  const t = useTheme();
  const [sup, setSup] = useState<Opt | null>(null);
  const [wh, setWh] = useState<Opt | null>(null);
  const [po, setPo] = useState<Opt | null>(null);
  const [reason, setReason] = useState('');
  const [notes, setNotes] = useState('');
  const [lines, setLines] = useState<Ln[]>([]);
  const [pick, setPick] = useState(false);
  const [busy, setBusy] = useState(false);
  const upd = (i: number, p: Partial<Ln>) => setLines(lines.map((l, j) => j === i ? { ...l, ...p } : l));

  async function addSerial(i: number, code: string) {
    if (!wh) return;
    try {
      const r: any = await api(`/api/v1/serial-resolve?code=${encodeURIComponent(code)}&warehouse_id=${wh.id}`);
      setLines(prev => prev.map((l, j) => {
        if (j !== i) return l;
        if (r.data.product_id !== l.product.id) { Alert.alert('Serial khác mặt hàng', `${r.data.serial} là ${r.data.product_name}`); return l; }
        return l.serials.includes(r.data.serial) ? l : { ...l, serials: [...l.serials, r.data.serial] };
      }));
    } catch (e: any) { Alert.alert('Không thêm được serial', e.message); }
  }
  async function save() {
    if (!sup || !wh || !lines.length) return Alert.alert('Chọn NCC, kho xuất và thêm hàng trả');
    setBusy(true);
    try {
      const r: any = await api('/wms/api/supplier-return', { body: { supplier_id: sup.id, warehouse_id: wh.id, po_id: po?.id || null, reason, notes,
        lines: lines.map(l => ({ product_id: l.product.id, quantity: Number(l.quantity || 0), unit_price: Number(l.unit_price || 0), reason: l.reason, serials: l.serials })) } });
      Alert.alert('Đã lập phiếu trả hàng (nháp)', 'Bấm "Xác nhận trả hàng" để xuất kho trả NCC');
      router.replace(`/doc/return/${r.id}`);
    } catch (e: any) { Alert.alert('Không lưu được', e.message); }
    finally { setBusy(false); }
  }
  return (
    <FormScreen><Screen>
      <Picker label="Nhà cung cấp" required value={sup} onChange={setSup} source="suppliers" />
      <Picker label="Kho xuất trả" required value={wh} onChange={o => { setWh(o); setLines([]); }} source="warehouses" />
      <Picker label="PO liên quan" value={po} onChange={setPo} source="/api/v1/procurement/pos" allowClear renderSub={o => o.supplier_name} />
      <Field label="Lý do trả hàng" value={reason} onChangeText={setReason} />
      <H>Hàng trả</H>
      {lines.map((l, i) => (
        <Card key={l.product.id} style={{ gap: 8 }}>
          <View style={{ flexDirection: 'row', gap: 8 }}>
            <View style={{ flex: 1 }}><T weight="700">{l.product.name}</T><T size={12} color={t.muted}>{l.product.code} · tồn {qty(l.product.available)}</T></View>
            <Pressable hitSlop={10} onPress={() => setLines(lines.filter((_, j) => j !== i))}><Ionicons name="trash-outline" size={20} color={t.bad} /></Pressable>
          </View>
          {l.product.stock_mode === 'serial' ? (<>
            <Btn small kind="ghost" icon="scan" title={`Quét serial trả (${l.serials.length})`} onPress={() => { expectScan(c => addSerial(i, c)); router.push('/scan'); }} />
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
              {l.serials.map(s => <Pressable key={s} onPress={() => upd(i, { serials: l.serials.filter(x => x !== s) })}
                style={{ paddingHorizontal: 8, paddingVertical: 4, borderRadius: 12, backgroundColor: t.accentSoft }}><T size={12} mono>{s}  ×</T></Pressable>)}
            </View>
          </>) : <NumField label={l.product.stock_mode === 'cable' ? 'Chiều dài (m)' : 'Số lượng'} value={l.quantity} onChange={v => upd(i, { quantity: v })} />}
          <MoneyField label="Đơn giá" value={l.unit_price} onChange={v => upd(i, { unit_price: v })} />
          <Field placeholder="Lý do (lỗi, sai hàng...)" value={l.reason} onChangeText={v => upd(i, { reason: v })} />
        </Card>
      ))}
      <Btn kind="ghost" icon="add-circle" title="Thêm hàng trả" disabled={!wh} onPress={() => setPick(true)} />
      <Field label="Ghi chú" value={notes} onChangeText={setNotes} />
      <Btn icon="return-up-back" title="Lập phiếu trả hàng" loading={busy} onPress={save} />
      {wh ? <PickerModal visible={pick} title={'Tồn tại ' + wh.name} source={`/api/v1/my-stock-products?warehouse_id=${wh.id}`} onClose={() => setPick(false)}
        renderSub={o => `tồn ${qty(o.available)} ${o.uom || ''}`}
        onPick={o => { setPick(false); if (!lines.some(l => l.product.id === o.id)) setLines([...lines, { product: o, quantity: '', unit_price: '', reason: '', serials: [] }]); }} /> : null}
    </Screen></FormScreen>
  );
}
