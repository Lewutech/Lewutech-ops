import { useEffect, useState } from 'react';
import { Alert } from 'react-native';
import { router, Stack, useLocalSearchParams } from 'expo-router';
import { api } from '@/lib/api';
import { vnd } from '@/lib/theme';
import { Btn, Card, Field, H, Row, Screen } from '@/components/ui';
import { Chips, DateField, FormScreen, Line, LinesEditor, MoneyField, Opt, Picker } from '@/components/form';

export default function POForm() {
  const { id } = useLocalSearchParams<{ id?: string }>();
  const [sup, setSup] = useState<Opt | null>(null);
  const [wh, setWh] = useState<Opt | null>(null);
  const [vat, setVat] = useState<'0' | '5' | '8' | '10'>('10');
  const [discount, setDiscount] = useState('');
  const [expected, setExpected] = useState('');
  const [notes, setNotes] = useState('');
  const [lines, setLines] = useState<Line[]>([]);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!id) return;
    api<any>(`/wms/api/po/${id}`).then(r => {
      const d = r.data;
      setSup({ id: d.supplier_id, name: d.supplier_name }); setWh({ id: d.warehouse_id, name: d.warehouse_name });
      setVat(String(Math.round(Number(d.vat_rate ?? 10))) as any); setDiscount(d.discount_amount ? String(Math.round(Number(d.discount_amount))) : '');
      setExpected(d.expected_date || ''); setNotes(d.notes || '');
      setLines(d.lines.map((l: any) => ({ product: { id: l.product_id, name: l.product_name, code: l.product_code, uom: l.uom }, quantity: String(Number(l.quantity)), unit_price: String(Math.round(Number(l.unit_price || 0))) })));
    }).catch(e => Alert.alert('Không tải được PO', e.message));
  }, [id]);
  const sub = lines.reduce((s, l) => s + Number(l.quantity || 0) * Number(l.unit_price || 0), 0);
  const vatAmt = sub * Number(vat) / 100;
  const grand = sub + vatAmt - Number(discount || 0);

  async function save() {
    if (!sup || !wh) return Alert.alert('Thiếu thông tin', 'Chọn nhà cung cấp và kho nhận');
    if (!lines.length) return Alert.alert('Thiếu thông tin', 'Thêm ít nhất 1 mặt hàng');
    if (lines.some(l => !(Number(l.quantity) > 0))) return Alert.alert('Số lượng không hợp lệ', 'Mỗi dòng phải có số lượng > 0');
    setBusy(true);
    try {
      const body = { supplier_id: sup.id, warehouse_id: wh.id, vat_rate: Number(vat), discount_amount: Number(discount || 0),
        expected_date: expected || null, notes,
        lines: lines.map(l => ({ product_id: l.product.id, quantity: Number(l.quantity), unit_price: Number(l.unit_price || 0) })) };
      if (id) { await api(`/wms/api/po/${id}`, { method: 'PUT', body }); Alert.alert('Đã lưu PO'); router.replace(`/doc/po/${id}`); return; }
      const r: any = await api('/wms/api/po', { body });
      Alert.alert('Đã tạo PO (nháp)', `${r.po_no} — bấm "Xác nhận PO" để gửi NCC`);
      router.replace(`/doc/po/${r.id}`);
    } catch (e: any) { Alert.alert('Không lưu được', e.message); }
    finally { setBusy(false); }
  }

  return (
    <FormScreen><Screen>
      {id ? <Stack.Screen options={{ title: 'Sửa PO (nháp)' }} /> : null}
      <Picker label="Nhà cung cấp" required value={sup} onChange={setSup} source="suppliers" />
      <Picker label="Kho nhận hàng" required value={wh} onChange={setWh} source="warehouses" />
      <Chips label="Thuế VAT" value={vat} onChange={setVat} options={[{ value: '0', label: '0%' }, { value: '5', label: '5%' }, { value: '8', label: '8%' }, { value: '10', label: '10%' }]} />
      <DateField label="Ngày dự kiến nhận" value={expected} onChange={setExpected} quick={[3, 7, 14]} />
      <Field label="Ghi chú" value={notes} onChangeText={setNotes} multiline />
      <H>Mặt hàng</H>
      <LinesEditor lines={lines} setLines={setLines} />
      <MoneyField label="Chiết khấu (đ)" value={discount} onChange={setDiscount} />
      <Card>
        <Row label="Tiền hàng" value={vnd(sub) + ' đ'} />
        <Row label={`VAT ${vat}%`} value={vnd(vatAmt) + ' đ'} />
        {Number(discount) ? <Row label="Chiết khấu" value={'-' + vnd(Number(discount)) + ' đ'} /> : null}
        <Row label="Tổng cộng" value={vnd(grand) + ' đ'} />
      </Card>
      <Btn icon="save" title={id ? 'Lưu PO' : 'Tạo PO'} loading={busy} onPress={save} />
    </Screen></FormScreen>
  );
}
