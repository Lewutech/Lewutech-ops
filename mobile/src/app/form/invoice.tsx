import { useEffect, useState } from 'react';
import { Alert, View } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { api } from '@/lib/api';
import { qty, useTheme, vnd } from '@/lib/theme';
import { Btn, Card, Field, H, Row, Screen, T } from '@/components/ui';
import { Chips, DateField, FormScreen, Line, LinesEditor, NumField, Opt, Picker, today } from '@/components/form';

/** Hóa đơn NCC: theo PO (lấy phần chưa lập hóa đơn) hoặc nhập tay. */
export default function InvoiceForm() {
  const p = useLocalSearchParams<{ po_id?: string; po_no?: string }>();
  const t = useTheme();
  const [mode, setMode] = useState<'po' | 'manual'>('po');
  const [po, setPo] = useState<Opt | null>(p.po_id ? { id: Number(p.po_id), name: p.po_no || 'PO' } : null);
  const [poData, setPoData] = useState<any>(null);
  const [inv, setInv] = useState<Record<number, string>>({});
  const [sup, setSup] = useState<Opt | null>(null);
  const [lines, setLines] = useState<Line[]>([]);
  const [vat, setVat] = useState('10');
  const [no, setNo] = useState('');
  const [date, setDate] = useState(today());
  const [due, setDue] = useState('');
  const [notes, setNotes] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setPoData(null); if (!po) return;
    api<any>(`/wms/api/po/${po.id}`).then(r => {
      setPoData(r.data);
      const m: Record<number, string> = {};
      r.data.lines.forEach((l: any) => { const left = Number(l.quantity) - Number(l.qty_invoiced || 0); m[l.id] = left > 0 ? String(left) : '0'; });
      setInv(m);
    }).catch(e => Alert.alert('Không tải được PO', e.message));
  }, [po]);

  const poTotal = poData ? poData.lines.reduce((s: number, l: any) => { const q = Number(inv[l.id] || 0); return s + q * Number(l.unit_price) * (1 + Number(l.vat_rate ?? 10) / 100); }, 0) : 0;
  const manTotal = lines.reduce((s, l) => s + Number(l.quantity || 0) * Number(l.unit_price || 0), 0) * (1 + Number(vat) / 100);

  async function save() {
    if (!no.trim()) return Alert.alert('Nhập số hóa đơn');
    let body: any = { invoice_no: no.trim(), invoice_date: date, due_date: due || null, notes };
    if (mode === 'po') {
      if (!po) return Alert.alert('Chọn PO');
      body.po_id = po.id;
      body.lines = poData.lines.map((l: any) => ({ po_line_id: l.id, quantity: Number(inv[l.id] || 0) })).filter((l: any) => l.quantity > 0);
      if (!body.lines.length) return Alert.alert('Không có dòng nào để lập hóa đơn');
    } else {
      if (!sup || !lines.length) return Alert.alert('Chọn nhà cung cấp và thêm mặt hàng');
      body.supplier_id = sup.id;
      body.lines = lines.map(l => ({ product_id: l.product.id, quantity: Number(l.quantity), unit_price: Number(l.unit_price || 0), vat_rate: Number(vat) }));
    }
    setBusy(true);
    try { const r: any = await api('/wms/api/invoice', { body }); Alert.alert('Đã lập hóa đơn', no); router.replace(`/doc/invoice/${r.id}`); }
    catch (e: any) { Alert.alert('Không lưu được', e.message); }
    finally { setBusy(false); }
  }

  return (
    <FormScreen><Screen>
      <Chips value={mode} onChange={setMode} options={[{ value: 'po', label: 'Theo PO' }, { value: 'manual', label: 'Không theo PO' }]} />
      <Field label="Số hóa đơn *" value={no} onChangeText={setNo} autoCapitalize="characters" />
      <DateField label="Ngày hóa đơn" value={date} onChange={setDate} quick={[0, -1]} />
      <DateField label="Hạn thanh toán" value={due} onChange={setDue} quick={[15, 30, 45]} />
      {mode === 'po' ? (<>
        <Picker label="PO" required value={po} onChange={setPo} source="/api/v1/procurement/pos" renderSub={o => o.supplier_name} />
        {poData ? (<>
          <Card><Row label="Nhà cung cấp" value={poData.supplier_name} /></Card>
          <H sub="Mặc định = phần chưa lập hóa đơn">Số lượng lập hóa đơn</H>
          {poData.lines.map((l: any) => (
            <Card key={l.id} style={{ flexDirection: 'row', gap: 10, alignItems: 'center' }}>
              <View style={{ flex: 1 }}>
                <T weight="700">{l.product_name}</T>
                <T size={12} color={t.muted}>đặt {qty(l.quantity)} · đã HĐ {qty(l.qty_invoiced || 0)} · {vnd(l.unit_price)} đ · VAT {Number(l.vat_rate ?? 10)}%</T>
              </View>
              <NumField value={inv[l.id] || ''} onChange={v => setInv({ ...inv, [l.id]: v })} style={{ width: 80, textAlign: 'center' }} />
            </Card>))}
          <T weight="700" style={{ textAlign: 'right' }}>Tổng (gồm VAT): {vnd(poTotal)} đ</T>
        </>) : null}
      </>) : (<>
        <Picker label="Nhà cung cấp" required value={sup} onChange={setSup} source="suppliers" />
        <Chips label="VAT" value={vat} onChange={setVat} options={[{ value: '0', label: '0%' }, { value: '5', label: '5%' }, { value: '8', label: '8%' }, { value: '10', label: '10%' }]} />
        <LinesEditor lines={lines} setLines={setLines} />
        <T weight="700" style={{ textAlign: 'right' }}>Tổng (gồm VAT): {vnd(manTotal)} đ</T>
      </>)}
      <Field label="Ghi chú" value={notes} onChangeText={setNotes} />
      <Btn icon="receipt" title="Lập hóa đơn" loading={busy} onPress={save} />
    </Screen></FormScreen>
  );
}
