import { useEffect, useState } from 'react';
import { Alert, Pressable, View } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { api } from '@/lib/api';
import { useApi } from '@/lib/useApi';
import { qty, useTheme } from '@/lib/theme';
import { expectScan } from '@/lib/scan';
import { Btn, Card, Empty, Field, H, Screen, SearchBar, T } from '@/components/ui';
import { Opt, Picker } from '@/components/form';

type P = { id: number; code: string; name: string; uom: string; group_type: string; stock_mode: string; available: number; serials?: { id: number; serial: string; mac?: string }[] };

export default function CompleteWO() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const t = useTheme();

  const prods = useApi<P[]>('/api/v1/my-stock-products', { refocus: false });
  const [lines, setLines] = useState<Record<number, string>>({});
  // Thuê bao: chọn trong danh sách thuê bao của khách hàng (không gõ tay); dịch vụ tính cước tháng chưa có → tự cấp mã
  const subs = useApi<any>(`/wms/api/workorders/${id}/subscriber-options`, { refocus: false });
  const [sub, setSub] = useState<Opt | null>(null);
  const [newCode, setNewCode] = useState('');
  const subOpts: Opt[] = !subs.data?.ok ? [] : [
    ...(subs.data.can_auto ? [{ id: '__auto__', name: 'Tự cấp mã thuê bao mới khi nghiệm thu', sub: subs.data.auto_label }] : []),
    ...(subs.data.can_new ? [{ id: '__new__', name: 'Khai báo mã thuê bao mới cho dịch vụ này', sub: 'Nhập mã ở ô bên dưới' }] : []),
    ...(subs.data.items || []).map((i: any) => ({ id: i.code, code: i.code, name: i.service || 'Dịch vụ', sub: [i.bw, i.address, i.status !== 'active' ? i.status_label : ''].filter(Boolean).join(' · ') })),
  ];
  useEffect(() => {
    if (!subs.data?.ok || sub) return;
    const def = subs.data.current || (subs.data.can_auto ? '__auto__' : '');
    const o = subOpts.find(x => x.id === def); if (o) setSub(o);
  }, [subs.data]);
  // Thông số kỹ thuật của thuê bao (công nghệ, POP, thiết bị kết cuối, port, VLAN, IP, PPPoE) — ghi vào thuê bao khi nghiệm thu
  const TECH: [string, string, string][] = [['technology', 'Công nghệ', 'VD: GPON'], ['pop', 'POP / điểm tập trung', 'VD: POP Q1-01'], ['infra_device', 'Thiết bị kết cuối', 'OLT / switch'],
    ['infra_port', 'Port', 'VD: 0/3/12'], ['vlan', 'VLAN', ''], ['static_ip', 'IP tĩnh', ''], ['pppoe_account', 'Account PPPoE', '']];
  const [tech, setTech] = useState<Record<string, string>>({});
  useEffect(() => {
    const it = (subs.data?.items || []).find((i: any) => sub && i.code === sub.id);
    setTech(it?.tech ? { ...it.tech } : {});
  }, [sub?.id]);
  const [q, setQ] = useState('');
  const [busy, setBusy] = useState(false);

  const list = (prods.data || []).filter(p => !q.trim() || (p.code + ' ' + p.name).toLowerCase().includes(q.trim().toLowerCase()) || (p.serials || []).some(x => x.serial.toLowerCase().includes(q.trim().toLowerCase())));
  // Thiết bị serial: chọn đúng serial thực tế đã lắp (không nhập số lượng)
  const [sers, setSers] = useState<Record<number, number[]>>({});
  const toggleSer = (pid: number, sid: number) => { const cur = sers[pid] || []; setSers({ ...sers, [pid]: cur.includes(sid) ? cur.filter(x => x !== sid) : [...cur, sid] }); };
  const chosen = Object.entries(lines).filter(([pid, v]) => Number(v.replace(',', '.')) > 0 && !(prods.data || []).find(p => p.id === Number(pid) && p.stock_mode === 'serial'));
  const chosenSer = Object.entries(sers).filter(([, ids]) => ids.length);
  const hasEq = subs.data?.has_equipment;

  async function submit() {
    const pmap = new Map((prods.data || []).map(p => [p.id, p]));
    const materials: any[] = chosen.map(([pid, v]) => {
      const p = pmap.get(Number(pid))!; const n = Number(v.replace(',', '.'));
      return p.stock_mode === 'cable' || p.group_type === 'C' ? { product_id: p.id, length_used: n } : { product_id: p.id, quantity: n };
    }).concat(chosenSer.map(([pid, ids]) => ({ product_id: Number(pid), serial_item_ids: ids, quantity: ids.length })));
    if (hasEq === 1 && !chosenSer.length) { Alert.alert('Chưa chọn thiết bị', 'Dịch vụ có thiết bị lắp đặt — chọn serial thực tế đã lắp.'); return; }
    if (sub?.id === '__new__' && !/^[A-Za-z0-9][A-Za-z0-9._\/\-]{1,29}$/.test(newCode.trim())) { Alert.alert('Mã thuê bao chưa hợp lệ', '2–30 ký tự: chữ không dấu, số, . _ / -'); return; }
    if (!materials.length && hasEq !== 0) { Alert.alert('Chưa khai báo vật tư', 'Nhập số lượng cho ít nhất 1 vật tư/thiết bị đã dùng.'); return; }
    setBusy(true);
    try {
      const r: any = await api(`/wms/api/workorders/${id}/complete`, { body: { subscriber_id: !sub ? '' : sub.id === '__new__' ? '__new__:' + newCode.trim() : String(sub.id), materials,
        tech: sub ? Object.fromEntries(Object.entries(tech).filter(([, v]) => (v || '').trim()).map(([k, v]) => [k, v.trim()])) : {} } });
      Alert.alert('Đã nghiệm thu', r.message || (r.status === 'pending_allocation' ? 'WO chờ điều chuyển serial.' : 'WO đã hoàn thành.'));
      router.back();
    } catch (e: any) { Alert.alert('Không nghiệm thu được', e.message); }
    finally { setBusy(false); }
  }

  return (
    <Screen>
      <T color={t.text2}>Khai báo vật tư/thiết bị đã dùng (lấy từ kho của bạn). Hệ thống tự xuất kho; thiết bị serial tự điều chuyển nếu không có lựa chọn mơ hồ.</T>
      {subs.data?.missing ? <T color={t.bad}>⚠ Dịch vụ chưa có mã thuê bao — Kinh doanh phải khai báo mã trên WO kinh doanh {subs.data.crm_wo_code || ''} trước, sau đó mới nghiệm thu được.</T> : null}
      <Picker label="Thuê bao (dịch vụ của khách hàng)" value={sub} onChange={setSub} options={subOpts} allowClear
        placeholder={subs.data?.ok && !subs.data.customer_id ? 'WO không gắn khách hàng' : subOpts.length ? 'Không gắn thuê bao' : 'Khách hàng chưa có thuê bao'}
        renderSub={(o: Opt) => o.sub} />
      {sub?.id === '__new__' ? <Field label="Mã thuê bao mới" value={newCode} onChangeText={setNewCode} autoCapitalize="characters" placeholder="VD: HCM-LL-0012" /> : null}
      {sub ? <>
        <H>Thông số kỹ thuật thuê bao</H>
        <T color={t.muted}>Để trống ô không biết — NOC bổ sung sau ở trang thuê bao.</T>
        {TECH.map(([k, label, ph]) => <Field key={k} label={label} value={tech[k] || ''} onChangeText={v => setTech({ ...tech, [k]: v })} placeholder={ph} autoCapitalize="none" />)}
      </> : null}
      <H>Vật tư trong kho của bạn</H>
      <SearchBar value={q} onChangeText={setQ} placeholder="Lọc theo mã / tên" onScan={() => { expectScan(code => setQ(code)); router.push('/scan'); }} />
      {!prods.data ? <Empty loading={prods.loading} error={prods.error} onRetry={prods.reload} /> : !list.length ? <Empty text="Kho của bạn chưa có vật tư phù hợp" /> : (
        <View style={{ gap: 8 }}>
          {list.map(p => (
            p.stock_mode === 'serial' ? (
            <Card key={p.id} style={{ padding: 10, gap: 6 }}>
              <T weight="700" numberOfLines={1}>{p.name}</T>
              <T size={12} color={t.muted}>{p.code} · chọn serial thực tế đã lắp ({(sers[p.id] || []).length} đã chọn)</T>
              <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
                {(p.serials || []).filter(x => !q.trim() || x.serial.toLowerCase().includes(q.trim().toLowerCase()) || (p.code + ' ' + p.name).toLowerCase().includes(q.trim().toLowerCase())).map(x => {
                  const on = (sers[p.id] || []).includes(x.id);
                  return <Pressable key={x.id} onPress={() => toggleSer(p.id, x.id)} style={{ paddingHorizontal: 10, paddingVertical: 6, borderRadius: 8, borderWidth: 1, borderColor: on ? t.accent : t.border, backgroundColor: on ? t.accent : t.surface }}>
                    <T size={12} color={on ? t.onAccent : t.text}>{x.serial}</T></Pressable>;
                })}
              </View>
            </Card>) :
            <Card key={p.id} style={{ flexDirection: 'row', alignItems: 'center', gap: 10, padding: 10 }}>
              <View style={{ flex: 1 }}>
                <T weight="700" numberOfLines={1}>{p.name}</T>
                <T size={12} color={t.muted}>{p.code} · còn {qty(p.available)} {p.stock_mode === 'cable' ? 'm' : p.uom || ''}</T>
              </View>
              <Pressable onPress={() => setLines({ ...lines, [p.id]: String(Math.max(0, Number(lines[p.id] || 0) - 1)) })} hitSlop={8}><Ionicons name="remove-circle-outline" size={26} color={t.muted} /></Pressable>
              <Field value={lines[p.id] || ''} onChangeText={v => setLines({ ...lines, [p.id]: v })} keyboardType="decimal-pad" placeholder="0" style={{ width: 64, textAlign: 'center' }} />
              <Pressable onPress={() => setLines({ ...lines, [p.id]: String(Number(lines[p.id] || 0) + 1) })} hitSlop={8}><Ionicons name="add-circle" size={26} color={t.accent} /></Pressable>
            </Card>
          ))}
        </View>
      )}
      {hasEq === 1 ? <T color={t.text2}>🧰 Dịch vụ có thiết bị: bắt buộc chọn serial thiết bị đã lắp.</T> : hasEq === 0 ? <T color={t.text2}>🔌 Dịch vụ không có thiết bị (chỉ đấu nối).</T> : null}
      <Btn icon="checkmark-circle" kind="success" title={`Nghiệm thu (${chosen.length + chosenSer.length} dòng)`} loading={busy} onPress={submit} />
    </Screen>
  );
}
