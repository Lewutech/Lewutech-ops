import { useEffect, useState } from 'react';
import { Alert, Pressable, View } from 'react-native';
import { router } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { api } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { qty, useTheme } from '@/lib/theme';
import { expectScan } from '@/lib/scan';
import { Btn, Card, Field, H, Screen, T } from '@/components/ui';
import { FormScreen, NumField, Opt, Picker, PickerModal } from '@/components/form';

type Ln = { product: Opt; amount: string; serials: { id: number; serial: string }[] };

/** Xuất kho / điều chuyển: chọn kho xuất, kho nhận (tùy chọn), quét serial. */
export default function Outbound() {
  const { me } = useAuth();
  const t = useTheme();
  const [from, setFrom] = useState<Opt | null>(null);
  const [to, setTo] = useState<Opt | null>(null);
  const [whs, setWhs] = useState<Opt[]>([]);
  const [ref, setRef] = useState('');
  const [notes, setNotes] = useState('');
  const [lines, setLines] = useState<Ln[]>([]);
  const [pick, setPick] = useState(false);
  const [draft, setDraft] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<any>('/api/v1/lookup/warehouses').then(r => {
      setWhs(r.data);
      const def = me?.scoped_warehouse_id || me?.warehouse_id;
      const w = r.data.find((x: Opt) => x.id === def);
      if (w) setFrom(w);
    }).catch(() => {});
  }, [me]);

  const toOk = (o: Opt) => !!from && o.id !== from.id && (o.parent_id === from.id || from.parent_id === o.id);

  async function addSerial(code: string) {
    const c = code.trim(); if (!c || !from) return;
    try {
      const r: any = await api(`/api/v1/serial-resolve?code=${encodeURIComponent(c)}&warehouse_id=${from.id}`);
      const s = r.data;
      setLines(prev => {
        if (prev.some(l => l.serials.some(x => x.id === s.id))) { Alert.alert('Serial đã có trong phiếu', s.serial); return prev; }
        const i = prev.findIndex(l => l.product.id === s.product_id);
        if (i >= 0) return prev.map((l, j) => j === i ? { ...l, serials: [...l.serials, { id: s.id, serial: s.serial }] } : l);
        return [...prev, { product: { id: s.product_id, name: s.product_name, code: s.product_code, stock_mode: 'serial' }, amount: '', serials: [{ id: s.id, serial: s.serial }] }];
      });
      setDraft('');
    } catch (e: any) { Alert.alert('Không thêm được serial', e.message); }
  }

  async function save() {
    if (!from) return Alert.alert('Chọn kho xuất');
    if (!lines.length) return Alert.alert('Phiếu chưa có hàng');
    const body = lines.map(l => {
      const m = l.product.stock_mode;
      if (m === 'serial') return { product_id: l.product.id, serial_ids: l.serials.map(s => s.id) };
      if (m === 'cable') return { product_id: l.product.id, length: Number(l.amount || 0) };
      return { product_id: l.product.id, quantity: Number(l.amount || 0) };
    });
    if (lines.some(l => l.product.stock_mode === 'serial' ? !l.serials.length : !(Number(l.amount) > 0))) return Alert.alert('Dòng hàng chưa đủ', 'Nhập số lượng / quét serial cho mọi dòng');
    setBusy(true);
    try {
      const r: any = await api('/wms/api/outbound', { body: { from_warehouse_id: from.id, to_warehouse_id: to?.id || null, ref_doc: ref, notes, lines: body } });
      Alert.alert('Đã lập phiếu xuất', `${r.doc_no}${to ? ' — chờ ' + to.name + ' xác nhận nhận hàng' : ''}`);
      router.back();
    } catch (e: any) { Alert.alert('Không lập được phiếu', e.message); }
    finally { setBusy(false); }
  }

  return (
    <FormScreen><Screen>
      <Picker label="Kho xuất" required value={from} onChange={o => { setFrom(o); setTo(null); setLines([]); }} options={whs}
        filter={o => !me?.scoped_warehouse_id || o.id === me.scoped_warehouse_id} />
      <Picker label="Kho / KTV nhận (để trống nếu xuất dùng/tiêu hao)" value={to} onChange={setTo} options={whs} filter={toOk} allowClear disabled={!from}
        placeholder={from ? 'Chỉ kho cha / kho con trực tiếp của kho xuất' : 'Chọn kho xuất trước'} />
      <Field label="Chứng từ tham chiếu (WO, đề nghị cấp VT...)" value={ref} onChangeText={setRef} />
      <Field label="Ghi chú" value={notes} onChangeText={setNotes} />
      <H sub="Thiết bị có serial: quét hoặc gõ serial; vật tư/cáp: chọn mặt hàng rồi nhập số lượng">Hàng xuất</H>
      <View style={{ flexDirection: 'row', gap: 6 }}>
        <Field style={{ flex: 1 }} placeholder="Gõ serial rồi Enter" autoCapitalize="characters" value={draft} onChangeText={setDraft}
          onSubmitEditing={() => addSerial(draft)} editable={!!from} />
        <Btn small icon="scan" title="Quét" disabled={!from} onPress={() => { expectScan(addSerial); router.push('/scan'); }} />
      </View>
      {lines.map((l, i) => (
        <Card key={l.product.id} style={{ gap: 6 }}>
          <View style={{ flexDirection: 'row', gap: 8 }}>
            <View style={{ flex: 1 }}>
              <T weight="700">{l.product.name}</T>
              <T size={12} color={t.muted}>{l.product.code}{l.product.available != null ? ` · tồn ${qty(l.product.available)} ${l.product.stock_mode === 'cable' ? 'm' : l.product.uom || ''}` : ''}</T>
            </View>
            <Pressable hitSlop={10} onPress={() => setLines(lines.filter((_, j) => j !== i))}><Ionicons name="trash-outline" size={20} color={t.bad} /></Pressable>
          </View>
          {l.product.stock_mode === 'serial' ? (
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
              {l.serials.map(s => (
                <Pressable key={s.id} onPress={() => setLines(lines.map((x, j) => j === i ? { ...x, serials: x.serials.filter(y => y.id !== s.id) } : x).filter(x => x.product.stock_mode !== 'serial' || x.serials.length))}
                  style={{ flexDirection: 'row', alignItems: 'center', gap: 4, paddingHorizontal: 8, paddingVertical: 4, borderRadius: 12, backgroundColor: t.accentSoft }}>
                  <T size={12} mono>{s.serial}</T><Ionicons name="close" size={12} color={t.muted} />
                </Pressable>
              ))}
            </View>
          ) : <NumField label={l.product.stock_mode === 'cable' ? 'Chiều dài (m)' : 'Số lượng'} value={l.amount} onChange={v => setLines(lines.map((x, j) => j === i ? { ...x, amount: v } : x))} />}
        </Card>
      ))}
      <Btn kind="ghost" icon="add-circle" title="Thêm vật tư / cáp (không serial)" disabled={!from} onPress={() => setPick(true)} />
      <Btn icon="arrow-up-circle" title={to ? 'Lập phiếu điều chuyển' : 'Lập phiếu xuất kho'} loading={busy} onPress={save} />
      {from ? <PickerModal visible={pick} title={'Tồn tại ' + from.name} source={`/api/v1/my-stock-products?warehouse_id=${from.id}`} onClose={() => setPick(false)}
        filter={o => o.stock_mode !== 'serial' && o.stock_mode !== 'subscription'} renderSub={o => `tồn ${qty(o.available)} ${o.stock_mode === 'cable' ? 'm' : o.uom || ''}`}
        onPick={o => { setPick(false); if (!lines.some(l => l.product.id === o.id)) setLines([...lines, { product: o, amount: '', serials: [] }]); }} /> : null}
    </Screen></FormScreen>
  );
}
