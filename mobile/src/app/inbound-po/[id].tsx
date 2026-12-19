import { useState } from 'react';
import { Alert, Pressable, View } from 'react-native';
import { router, Stack, useLocalSearchParams } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { api } from '@/lib/api';
import { useApi } from '@/lib/useApi';
import { qty, useTheme, vnd } from '@/lib/theme';
import { expectScan } from '@/lib/scan';
import { Btn, Card, Empty, Field, H, Row, Screen, T } from '@/components/ui';

type Line = { po_line_id: number; product_id: number; product_code: string; product_name: string; uom: string; stock_mode: string; qty: number; unit_price: number };

export default function PostInbound() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const t = useTheme();
  const { data, loading, error, reload } = useApi<{ po: any; lines: Line[]; grns: any[] }>(`/wms/api/po/${id}/pending-inbound`, { refocus: false });
  const [serials, setSerials] = useState<Record<number, string[]>>({});
  const [lots, setLots] = useState<Record<number, string>>({});
  const [draft, setDraft] = useState<Record<number, string>>({});
  const [notes, setNotes] = useState('');
  const [busy, setBusy] = useState(false);

  if (!data) return <Screen><Empty loading={loading} error={error} onRetry={reload} /></Screen>;
  const { po, lines, grns } = data;

  function addSerial(lid: number, raw: string, need: number) {
    const parts = raw.split(/[\s,;]+/).map(s => s.trim().toUpperCase()).filter(Boolean);
    if (!parts.length) return;
    const cur = serials[lid] || [];
    const all = Object.values(serials).flat();
    const dup = parts.filter(p => all.includes(p));
    const add = parts.filter(p => !all.includes(p)).slice(0, Math.max(0, need - cur.length));
    setSerials({ ...serials, [lid]: [...cur, ...add] });
    setDraft({ ...draft, [lid]: '' });
    if (dup.length) Alert.alert('Serial trùng', dup.join(', ') + ' đã có trong phiếu');
  }
  function scanLoop(lid: number, need: number) {
    expectScan(code => { addSerial(lid, code, need); });
    router.push('/scan');
  }

  async function submit() {
    for (const l of lines) {
      if (l.stock_mode === 'serial' && (serials[l.po_line_id] || []).length !== Math.round(l.qty)) {
        Alert.alert('Thiếu serial', `${l.product_code}: cần ${l.qty} serial (đang có ${(serials[l.po_line_id] || []).length})`); return;
      }
    }
    setBusy(true);
    try {
      const r: any = await api(`/wms/api/po/${id}/post-inbound`, {
        body: { notes, lines: lines.map(l => ({ po_line_id: l.po_line_id, lot_no: lots[l.po_line_id] || '', serials: serials[l.po_line_id] || [] })) },
      });
      Alert.alert('Đã nhập kho', r.doc_no ? `Phiếu ${r.doc_no}` : r.message || '');
      router.back();
    } catch (e: any) { Alert.alert('Không nhập kho được', e.message); }
    finally { setBusy(false); }
  }

  return (
    <Screen>
      <Stack.Screen options={{ title: 'Nhập kho ' + po.po_no }} />
      <Card>
        <Row label="Nhà cung cấp" value={po.supplier_name} />
        <Row label="Kho nhận" value={po.warehouse_name} />
        <Row label="Trạng thái PO" value={po.status_label} />
        <Row label="GRN chờ nhập" value={grns.map((g: any) => g.grn_no + (g.delivery_note_no ? ` (PGH ${g.delivery_note_no})` : '')).join('\n')} />
      </Card>
      <H sub="Nhập toàn bộ số lượng đã nhận hàng">Hàng nhập kho</H>
      {lines.map(l => {
        const need = Math.round(l.qty); const got = serials[l.po_line_id] || [];
        return (
          <Card key={l.po_line_id} style={{ gap: 6 }}>
            <T weight="700">{l.product_name}</T>
            <T size={12} color={t.muted}>{l.product_code} · {qty(l.qty)} {l.stock_mode === 'cable' ? 'm' : l.uom || ''} · đơn giá {vnd(l.unit_price)}</T>
            <Field placeholder="Số lô (nếu có)" value={lots[l.po_line_id] || ''} onChangeText={v => setLots({ ...lots, [l.po_line_id]: v })} />
            {l.stock_mode === 'serial' ? (<>
              <T size={13} weight="700" color={got.length === need ? t.good : t.warn}>Serial: {got.length}/{need}</T>
              <View style={{ flexDirection: 'row', gap: 6 }}>
                <Field style={{ flex: 1 }} placeholder="Gõ/dán serial (cách nhau dấu cách)" autoCapitalize="characters"
                  value={draft[l.po_line_id] || ''} onChangeText={v => setDraft({ ...draft, [l.po_line_id]: v })}
                  onSubmitEditing={() => addSerial(l.po_line_id, draft[l.po_line_id] || '', need)} />
                <Btn small icon="scan" title="Quét" onPress={() => scanLoop(l.po_line_id, need)} disabled={got.length >= need} />
              </View>
              <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
                {got.map(s => (
                  <Pressable key={s} onPress={() => setSerials({ ...serials, [l.po_line_id]: got.filter(x => x !== s) })}
                    style={{ flexDirection: 'row', alignItems: 'center', gap: 4, paddingHorizontal: 8, paddingVertical: 4, borderRadius: 12, backgroundColor: t.accentSoft }}>
                    <T size={12} mono>{s}</T><Ionicons name="close" size={12} color={t.muted} />
                  </Pressable>
                ))}
              </View>
            </>) : null}
          </Card>
        );
      })}
      <Field label="Ghi chú phiếu nhập" value={notes} onChangeText={setNotes} placeholder={'Nhập kho theo ' + po.po_no} />
      <Btn icon="archive" kind="success" title="Lập phiếu nhập kho" loading={busy} onPress={submit} />
    </Screen>
  );
}
