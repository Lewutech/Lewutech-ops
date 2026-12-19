import { useState } from 'react';
import { Alert, Switch, View } from 'react-native';
import { router, Stack, useLocalSearchParams } from 'expo-router';
import { api } from '@/lib/api';
import { useApi } from '@/lib/useApi';
import { useTheme } from '@/lib/theme';
import { Btn, Card, Empty, Field, H, Notice, Screen, T } from '@/components/ui';
import { NumField, Opt, Picker } from '@/components/form';

type Dev = { id: number; serial: string; mac?: string; product_name: string; subscriber_id?: string };
type Rep = { old: Opt | null; neu: Opt | null; rma: boolean; issue: string };
type Cons = { p: Opt | null; q: string };
type Add = { dev: Opt | null; sub: string };
type Cab = { p: Opt | null; len: string };

const toOpt = (d: Dev): Opt => ({ id: d.id, name: `${d.product_name} · ${d.serial}`, mac: d.mac, subscriber_id: d.subscriber_id });

/** Hoàn tất WO sự cố: kết quả, thiết bị thay thế (thu hồi / lắp mới), lắp thêm thiết bị, RMA, vật tư tiêu hao, cáp. */
export default function IncidentComplete() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const t = useTheme();
  const { data, error, loading, reload } = useApi<any>(`/wms/api/workorders/${id}/incident-devices`, { refocus: false });
  const [result, setResult] = useState('');
  const [root, setRoot] = useState('');
  const [reps, setReps] = useState<Rep[]>([]);
  const [cons, setCons] = useState<Cons[]>([]);
  const [adds, setAdds] = useState<Add[]>([]);
  // Thuê bao của khách hàng (chọn trong danh sách, không gõ tay)
  const subsApi = useApi<any>(`/wms/api/workorders/${id}/subscriber-options`, { refocus: false });
  const subOpts: Opt[] = (subsApi.data?.items || []).map((x: any) => ({ id: x.code, code: x.code, name: x.service || 'Dịch vụ', sub: [x.bw, x.address].filter(Boolean).join(' · ') }));
  const [cabs, setCabs] = useState<Cab[]>([]);
  const [resolve, setResolve] = useState(true);
  const [busy, setBusy] = useState(false);
  if (!data) return <Screen><Empty loading={loading} error={error} onRetry={reload} /></Screen>;
  const installed: Opt[] = (data.installed || []).map(toOpt);
  const stock: Opt[] = (data.stock || []).map(toOpt);
  const consOpts: Opt[] = (data.consumables || []).map((c: any) => ({ id: c.product_id, name: `${c.product_name} (còn ${c.quantity})` }));
  const setRep = (i: number, p: Partial<Rep>) => setReps(reps.map((r, k) => (k === i ? { ...r, ...p } : r)));
  const setCon = (i: number, p: Partial<Cons>) => setCons(cons.map((r, k) => (k === i ? { ...r, ...p } : r)));
  const setAdd = (i: number, p: Partial<Add>) => setAdds(adds.map((r, k) => (k === i ? { ...r, ...p } : r)));
  const setCab = (i: number, p: Partial<Cab>) => setCabs(cabs.map((r, k) => (k === i ? { ...r, ...p } : r)));
  const cabOpts: Opt[] = (data.cables || []).map((c: any) => ({ id: c.product_id, name: `${c.product_name} (còn ${c.length} m)` }));

  async function submit() {
    if (!result.trim()) return Alert.alert('Nhập kết quả xử lý');
    if (reps.some(r => !r.old)) return Alert.alert('Chọn thiết bị lỗi cho mỗi dòng thay thế');
    if (cabs.some(c => c.p && !(Number(c.len) > 0))) return Alert.alert('Nhập số mét cáp đã dùng');
    setBusy(true);
    try {
      await api(`/wms/api/workorders/${id}/incident-complete`, { body: {
        result, root_cause: root, resolve_ticket: resolve,
        replacements: reps.map(r => ({ old_serial_id: r.old!.id, new_serial_id: r.neu?.id || null, rma: r.rma, issue: r.issue })),
        consumables: cons.filter(c => c.p && Number(c.q) > 0).map(c => ({ product_id: c.p!.id, quantity: Number(c.q) })),
        new_devices: adds.filter(a => a.dev).map(a => ({ serial_id: a.dev!.id, subscriber_id: a.sub })),
        cables: cabs.filter(c => c.p && Number(c.len) > 0).map(c => ({ product_id: c.p!.id, length: Number(c.len) })),
      } });
      Alert.alert('Đã hoàn tất WO sự cố', data.other_open_wos?.length ? 'Ticket còn WO khác chưa hoàn tất.' : resolve ? 'Ticket chuyển sang Đã khắc phục.' : '');
      router.back();
    } catch (e: any) { Alert.alert('Không hoàn tất được', e.message); }
    finally { setBusy(false); }
  }

  return (
    <Screen>
      <Stack.Screen options={{ title: 'Hoàn tất xử lý sự cố' }} />
      <Field label="Kết quả xử lý *" value={result} onChangeText={setResult} multiline placeholder="Đã làm gì, tình trạng dịch vụ sau xử lý" />
      <Field label="Nguyên nhân" value={root} onChangeText={setRoot} placeholder="VD: ONT hỏng nguồn, đứt cáp drop" />

      <H sub="Thiết bị lỗi thu hồi về kho của bạn; thiết bị mới xuất từ kho của bạn, lắp đúng thuê bao / hợp đồng cũ">Thay thế / thu hồi thiết bị</H>
      {!data.has_warehouse ? <T color={t.bad} size={12}>Bạn chưa được gán kho — báo Admin trước khi khai thiết bị / vật tư.</T> : null}
      {reps.map((r, i) => (
        <Card key={i} style={{ gap: 8 }}>
          <Picker label="Thiết bị lỗi (đang lắp cho KH)" required value={r.old} onChange={o => setRep(i, { old: o })} options={installed}
            renderSub={o => o.subscriber_id ? `TB ${o.subscriber_id}` : o.mac} />
          <Picker label="Thiết bị lắp mới (kho của bạn)" value={r.neu} onChange={o => setRep(i, { neu: o })} options={stock} allowClear placeholder="Không thay — chỉ thu hồi" renderSub={o => o.mac} />
          <View style={{ flexDirection: 'row', alignItems: 'center' }}><T style={{ flex: 1 }} size={13}>Tạo phiếu RMA (bảo hành) cho thiết bị lỗi</T><Switch value={r.rma} onValueChange={v => setRep(i, { rma: v })} /></View>
          {r.rma ? <Field placeholder="Mô tả lỗi thiết bị" value={r.issue} onChangeText={v => setRep(i, { issue: v })} /> : null}
          <Btn small kind="ghost" icon="trash" title="Bỏ dòng" onPress={() => setReps(reps.filter((_, k) => k !== i))} />
        </Card>
      ))}
      <Btn kind="ghost" icon="swap-horizontal" title="Thêm thiết bị thay thế" onPress={() => setReps([...reps, { old: null, neu: null, rma: true, issue: '' }])} />

      <H sub={`Xuất từ kho của bạn, chuyển Đã lắp đặt${data.contract_no ? ' — gắn hợp đồng ' + data.contract_no : ''}`}>Lắp thêm thiết bị mới</H>
      {adds.map((a, i) => (
        <Card key={i} style={{ gap: 8 }}>
          <Picker label="Thiết bị (kho của bạn)" value={a.dev} onChange={o => setAdd(i, { dev: o })} options={stock} renderSub={o => o.mac} />
          <Picker label="Thuê bao (dịch vụ của khách hàng)" value={subOpts.find(o => o.id === a.sub) || null} onChange={o => setAdd(i, { sub: o ? String(o.id) : '' })}
            options={subOpts} allowClear placeholder={subOpts.length ? 'Không gắn thuê bao' : 'Khách hàng chưa có thuê bao'} renderSub={(o: Opt) => o.sub} />
          <Btn small kind="ghost" icon="trash" title="Bỏ dòng" onPress={() => setAdds(adds.filter((_, k) => k !== i))} />
        </Card>
      ))}
      <Btn kind="ghost" icon="add-circle" title="Thêm thiết bị lắp mới" disabled={!stock.length}
        onPress={() => setAdds([...adds, { dev: null, sub: '' }])} />
      {!stock.length && data.has_warehouse ? <T size={12} color={t.muted}>Kho của bạn chưa có thiết bị — nhờ thủ kho điều chuyển trước.</T> : null}

      <H>Vật tư tiêu hao đã dùng</H>
      {cons.map((c, i) => (
        <Card key={i} style={{ gap: 8 }}>
          <Picker label="Vật tư" value={c.p} onChange={o => setCon(i, { p: o })} options={consOpts} />
          <NumField label="Số lượng" value={c.q} onChange={v => setCon(i, { q: v })} />
          <Btn small kind="ghost" icon="trash" title="Bỏ dòng" onPress={() => setCons(cons.filter((_, k) => k !== i))} />
        </Card>
      ))}
      <Btn kind="ghost" icon="add-circle" title="Thêm vật tư" onPress={() => setCons([...cons, { p: null, q: '1' }])} />

      <H>Cáp đã dùng</H>
      {cabs.map((c, i) => (
        <Card key={i} style={{ gap: 8 }}>
          <Picker label="Loại cáp" value={c.p} onChange={o => setCab(i, { p: o })} options={cabOpts} />
          <NumField label="Số mét" value={c.len} onChange={v => setCab(i, { len: v })} />
          <Btn small kind="ghost" icon="trash" title="Bỏ dòng" onPress={() => setCabs(cabs.filter((_, k) => k !== i))} />
        </Card>
      ))}
      <Btn kind="ghost" icon="add-circle" title="Thêm cáp" disabled={!cabOpts.length} onPress={() => setCabs([...cabs, { p: null, len: '' }])} />

      {data.other_open_wos?.length ? (
        <Notice tone="warn" title={`Ticket còn ${data.other_open_wos.length} WO khác chưa hoàn tất`}
          text={`${data.other_open_wos.join(', ')} — ticket tự chuyển Đã khắc phục khi WO cuối cùng hoàn tất.`} />
      ) : (
        <Card style={{ flexDirection: 'row', alignItems: 'center' }}>
          <T style={{ flex: 1 }}>Chuyển ticket sang Đã khắc phục</T><Switch value={resolve} onValueChange={setResolve} />
        </Card>
      )}
      <T size={12} color={t.muted}>Cần ít nhất 1 ảnh hiện trường / biên bản đã tải lên WO.</T>
      <Btn icon="checkmark-circle" kind="success" title="Hoàn tất" loading={busy} onPress={submit} />
    </Screen>
  );
}
