import { useState } from 'react';
import { Alert, View } from 'react-native';
import { api } from '@/lib/api';
import { useApi } from '@/lib/useApi';
import { useTheme, vnd } from '@/lib/theme';
import { Badge, Btn, Card, Empty, Screen, SearchBar, T } from '@/components/ui';
import { DateField, MoneyField, NumField } from '@/components/form';

export default function Subscriptions() {
  const t = useTheme();
  const { data, loading, error, reload } = useApi<any[]>('/api/v1/subscriptions');
  const [q, setQ] = useState('');
  const [open, setOpen] = useState<number | null>(null);
  const [f, setF] = useState({ term: '12', cost: '', start: '', contract: '' });
  const [busy, setBusy] = useState('');
  const rows = (data || []).filter(r => !q.trim() || JSON.stringify(r).toLowerCase().includes(q.trim().toLowerCase()));
  async function run(key: string, url: string, body: any, ok: string) {
    setBusy(key);
    try { await api(url, { body }); Alert.alert(ok); setOpen(null); reload(); }
    catch (e: any) { Alert.alert('Không thực hiện được', e.message); }
    finally { setBusy(''); }
  }
  return (
    <Screen refreshing={loading} onRefresh={reload}>
      <SearchBar value={q} onChangeText={setQ} placeholder="Hợp đồng, sản phẩm, NCC" />
      {!data ? <Empty loading={loading} error={error} onRetry={reload} /> : !rows.length ? <Empty text="Chưa có thuê bao đầu vào" /> : rows.map(r => {
        const active = r.status === 'active'; const dl = Number(r.days_left);
        return (
          <Card key={r.id} style={{ gap: 6 }}>
            <View style={{ flexDirection: 'row', gap: 8, alignItems: 'center' }}>
              <T weight="800" style={{ flex: 1 }}>{r.product_name}</T>
              <Badge label={active ? (dl < 0 ? 'Quá hạn' : dl <= 30 ? `Còn ${dl} ngày` : 'Đang dùng') : r.status_label} tone={!active ? 'neutral' : dl < 0 ? 'bad' : dl <= 30 ? 'warn' : 'good'} />
            </View>
            <T size={13} color={t.text2}>{[r.contract_no, r.supplier_name, r.warehouse_name].filter(Boolean).join(' · ')}</T>
            <T size={12} color={t.muted}>{r.start_date} → {r.end_date} · {r.term_months} tháng · {vnd(r.monthly_cost)} đ/tháng</T>
            {active ? (open === r.id ? (
              <View style={{ gap: 8 }}>
                <T weight="700">Gia hạn</T>
                <View style={{ flexDirection: 'row', gap: 8 }}>
                  <View style={{ flex: 1 }}><NumField label="Kỳ hạn (tháng)" value={f.term} onChange={v => setF({ ...f, term: v })} /></View>
                  <View style={{ flex: 1.4 }}><MoneyField label="Cước / tháng" value={f.cost} onChange={v => setF({ ...f, cost: v })} /></View>
                </View>
                <DateField label="Bắt đầu (mặc định = ngày hết hạn cũ)" value={f.start} onChange={v => setF({ ...f, start: v })} quick={[]} />
                <View style={{ flexDirection: 'row', gap: 8 }}>
                  <Btn kind="ghost" title="Đóng" onPress={() => setOpen(null)} style={{ flex: 1 }} />
                  <Btn title="Gia hạn" loading={busy === 'r' + r.id} style={{ flex: 1 }}
                    onPress={() => run('r' + r.id, `/wms/api/subscriptions/${r.id}/renew`, { term_months: Number(f.term || 12), monthly_cost: f.cost === '' ? null : Number(f.cost), start_date: f.start || null }, 'Đã gia hạn')} />
                </View>
              </View>
            ) : (
              <View style={{ flexDirection: 'row', gap: 8 }}>
                <Btn small kind="danger" title="Hủy thuê bao" style={{ flex: 1 }} loading={busy === 'c' + r.id}
                  onPress={() => Alert.alert('Hủy thuê bao này?', r.contract_no || '', [{ text: 'Không', style: 'cancel' }, { text: 'Hủy thuê bao', style: 'destructive', onPress: () => run('c' + r.id, `/wms/api/subscriptions/${r.id}/cancel`, {}, 'Đã hủy') }])} />
                <Btn small title="Gia hạn" style={{ flex: 1 }} onPress={() => { setF({ term: String(r.term_months || 12), cost: String(Math.round(Number(r.monthly_cost || 0))), start: '', contract: '' }); setOpen(r.id); }} />
              </View>)) : null}
          </Card>);
      })}
    </Screen>
  );
}
