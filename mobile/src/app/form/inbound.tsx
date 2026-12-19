import { useEffect, useState } from 'react';
import { Alert, Pressable, View } from 'react-native';
import { router } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { api } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { useTheme } from '@/lib/theme';
import { expectScan } from '@/lib/scan';
import { Btn, Card, Field, H, Screen, T } from '@/components/ui';
import { DateField, FormScreen, MoneyField, NumField, Opt, Picker, PickerModal, today } from '@/components/form';

type Ln = { product: Opt; amount: string; lot: string; serials: string[]; draft: string; contract: string; term: string; start: string; cost: string };

/** Nhập kho thủ công (không theo PO): hàng có serial quét/gõ serial mới. */
export default function Inbound() {
  const { me } = useAuth();
  const t = useTheme();
  const [wh, setWh] = useState<Opt | null>(null);
  const [whs, setWhs] = useState<Opt[]>([]);
  const [sup, setSup] = useState<Opt | null>(null);
  const [ref, setRef] = useState('');
  const [notes, setNotes] = useState('');
  const [lines, setLines] = useState<Ln[]>([]);
  const [pick, setPick] = useState(false);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api<any>('/api/v1/lookup/warehouses').then(r => {
      setWhs(r.data); const def = me?.scoped_warehouse_id || me?.warehouse_id; const w = r.data.find((x: Opt) => x.id === def); if (w) setWh(w);
    }).catch(() => {});
  }, [me]);
  const upd = (i: number, p: Partial<Ln>) => setLines(prev => prev.map((l, j) => j === i ? { ...l, ...p } : l));
  const addSerials = (i: number, raw: string) => setLines(prev => prev.map((l, j) => {
    if (j !== i) return l;
    const all = prev.flatMap(x => x.serials);
    const add = raw.split(/[\s,;]+/).map(s => s.trim().toUpperCase()).filter(s => s && !all.includes(s));
    return { ...l, serials: [...l.serials, ...add], draft: '' };
  }));
  const mode = (p: Opt) => p.stock_mode || 'qty';

  async function save() {
    if (!wh || !lines.length) return Alert.alert('Chọn kho nhập và thêm hàng');
    for (const l of lines) {
      const m = mode(l.product);
      if (m === 'serial' ? !l.serials.length : m === 'subscription' ? !l.contract.trim() : !(Number(l.amount) > 0))
        return Alert.alert('Dòng hàng chưa đủ', l.product.name);
    }
    setBusy(true);
    try {
      const r: any = await api('/wms/api/inbound', { body: { warehouse_id: wh.id, supplier_id: sup?.id || null, ref_doc: ref, notes,
        lines: lines.map(l => ({ product_id: l.product.id, lot_no: l.lot, serials: l.serials.map(s => ({ serial: s, mac: '' })),
          quantity: mode(l.product) === 'serial' ? l.serials.length : Number(l.amount || 0), length: Number(l.amount || 0),
          contract_no: l.contract, term_months: Number(l.term || 12), start_date: l.start, monthly_cost: Number(l.cost || 0) })) } });
      Alert.alert('Đã nhập kho', r.doc_no || ''); router.back();
    } catch (e: any) { Alert.alert('Không nhập kho được', e.message); }
    finally { setBusy(false); }
  }
  return (
    <FormScreen><Screen>
      <Picker label="Kho nhập" required value={wh} onChange={setWh} options={whs} filter={o => !me?.scoped_warehouse_id || o.id === me.scoped_warehouse_id} />
      <Picker label="Nhà cung cấp" value={sup} onChange={setSup} source="suppliers" allowClear />
      <Field label="Chứng từ gốc (số HĐ, phiếu giao...)" value={ref} onChangeText={setRef} />
      <Field label="Ghi chú" value={notes} onChangeText={setNotes} />
      <H>Hàng nhập</H>
      {lines.map((l, i) => {
        const m = mode(l.product);
        return (
          <Card key={l.product.id} style={{ gap: 8 }}>
            <View style={{ flexDirection: 'row', gap: 8 }}>
              <View style={{ flex: 1 }}><T weight="700">{l.product.name}</T><T size={12} color={t.muted}>{l.product.code} · {l.product.uom}</T></View>
              <Pressable hitSlop={10} onPress={() => setLines(lines.filter((_, j) => j !== i))}><Ionicons name="trash-outline" size={20} color={t.bad} /></Pressable>
            </View>
            {m === 'serial' ? (<>
              <View style={{ flexDirection: 'row', gap: 6 }}>
                <Field style={{ flex: 1 }} placeholder="Gõ/dán serial rồi Enter" autoCapitalize="characters" value={l.draft} onChangeText={v => upd(i, { draft: v })} onSubmitEditing={() => addSerials(i, l.draft)} />
                <Btn small icon="scan" title="Quét" onPress={() => { expectScan(c => addSerials(i, c)); router.push('/scan'); }} />
              </View>
              <T size={12} color={t.muted}>{l.serials.length} serial</T>
              <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
                {l.serials.map(s => <Pressable key={s} onPress={() => upd(i, { serials: l.serials.filter(x => x !== s) })}
                  style={{ paddingHorizontal: 8, paddingVertical: 4, borderRadius: 12, backgroundColor: t.accentSoft }}><T size={12} mono>{s}  ×</T></Pressable>)}
              </View>
            </>) : m === 'subscription' ? (<>
              <Field label="Số hợp đồng thuê bao" value={l.contract} onChangeText={v => upd(i, { contract: v })} />
              <View style={{ flexDirection: 'row', gap: 8 }}>
                <View style={{ flex: 1 }}><NumField label="Kỳ hạn (tháng)" value={l.term} onChange={v => upd(i, { term: v })} /></View>
                <View style={{ flex: 1.4 }}><MoneyField label="Cước / tháng" value={l.cost} onChange={v => upd(i, { cost: v })} /></View>
              </View>
              <DateField label="Ngày bắt đầu" value={l.start} onChange={v => upd(i, { start: v })} quick={[0]} />
            </>) : <NumField label={m === 'cable' ? 'Chiều dài cuộn (m)' : 'Số lượng'} value={l.amount} onChange={v => upd(i, { amount: v })} />}
            {m !== 'subscription' ? <Field placeholder="Số lô (nếu có)" value={l.lot} onChangeText={v => upd(i, { lot: v })} /> : null}
          </Card>);
      })}
      <Btn kind="ghost" icon="add-circle" title="Thêm mặt hàng" onPress={() => setPick(true)} />
      <Btn icon="arrow-down-circle" title="Lập phiếu nhập kho" loading={busy} onPress={save} />
      <PickerModal visible={pick} title="Chọn mặt hàng" source="products" onClose={() => setPick(false)} renderSub={o => [o.uom, o.stock_mode === 'serial' ? 'có serial' : o.stock_mode === 'cable' ? 'cáp' : ''].filter(Boolean).join(' · ')}
        onPick={o => { setPick(false); if (!lines.some(l => l.product.id === o.id)) setLines([...lines, { product: o, amount: '', lot: '', serials: [], draft: '', contract: '', term: '12', start: today(), cost: '' }]); }} />
    </Screen></FormScreen>
  );
}
