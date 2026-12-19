import { useState } from 'react';
import { View } from 'react-native';
import { router } from 'expo-router';
import { useApi } from '@/lib/useApi';
import { dt, useTheme, vnd, vndShort } from '@/lib/theme';
import { Badge, Card, Empty, H, ListItem, Screen, Segmented, statusTone, T } from '@/components/ui';

/** Doanh thu thực (WO đã duyệt/đang làm/xong) và dự tính (WO nháp/chờ duyệt). */
export default function Revenue() {
  const t = useTheme();
  const y = new Date().getFullYear();
  const [year, setYear] = useState(String(y));
  const [month, setMonth] = useState('');
  const [tab, setTab] = useState<'real' | 'estimate'>('real');
  const { data: d, loading, error, reload } = useApi<any>(`/api/v1/revenue?year=${year}&month=${month}`);
  const sum = (rows: any[]) => rows.reduce((s, r) => s + Number(r.grand_total || 0), 0);
  const monthly: any[] = d ? d[tab + '_monthly'] : [];
  const max = Math.max(1, ...monthly.map(m => Number(m.total)));
  return (
    <Screen refreshing={loading} onRefresh={reload}>
      <Segmented value={year} onChange={setYear} options={[y - 1, y].map(v => ({ value: String(v), label: String(v) }))} />
      <Segmented value={month} onChange={setMonth} options={[{ value: '', label: 'Cả năm' }, ...Array.from({ length: 12 }, (_, i) => ({ value: String(i + 1), label: 'T' + (i + 1) }))]} />
      {!d ? <Empty loading={loading} error={error} onRetry={reload} /> : (<>
        <View style={{ flexDirection: 'row', gap: 8 }}>
          <Card style={{ flex: 1, gap: 2 }}><T size={12} color={t.muted}>Doanh thu thực</T><T size={20} weight="800" color={t.good}>{vndShort(sum(d.real))}</T><T size={11} color={t.muted}>{d.real.length} WO</T></Card>
          <Card style={{ flex: 1, gap: 2 }}><T size={12} color={t.muted}>Dự tính</T><T size={20} weight="800" color={t.warn}>{vndShort(sum(d.estimate))}</T><T size={11} color={t.muted}>{d.estimate.length} WO</T></Card>
        </View>
        <Segmented value={tab} onChange={setTab} options={[{ value: 'real', label: 'Thực' }, { value: 'estimate', label: 'Dự tính' }]} />
        <H>Theo tháng ({year})</H>
        <Card style={{ gap: 8 }}>
          {monthly.length ? monthly.map(m => (
            <View key={m.ym} style={{ gap: 3 }}>
              <View style={{ flexDirection: 'row', justifyContent: 'space-between' }}><T size={13}>Tháng {m.ym.slice(5)} · {m.wo_count} WO</T><T size={13} weight="700">{vnd(m.total)} đ</T></View>
              <View style={{ height: 8, borderRadius: 4, backgroundColor: t.surface2 }}><View style={{ width: `${(Number(m.total) / max) * 100}%`, height: 8, borderRadius: 4, backgroundColor: tab === 'real' ? t.good : t.warn }} /></View>
            </View>)) : <T color={t.muted}>Chưa có số liệu</T>}
        </Card>
        {tab === 'real' && d.by_sales.length ? (<><H>Theo Sales</H>
          <Card>{d.by_sales.map((s: any, i: number) => <View key={i} style={{ flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 4 }}>
            <T size={13}>{s.sales_name} · {s.wo_count} WO</T><T size={13} weight="700">{vnd(s.total)} đ</T></View>)}</Card></>) : null}
        <H>{tab === 'real' ? 'WO đã ghi nhận doanh thu' : 'WO dự tính'}</H>
        {d[tab].map((r: any) => (
          <ListItem key={r.id} title={r.wo_code} subtitle={`${r.customer_name}\n${r.service_type || ''}${r.quote_code ? ' · ' + r.quote_code : ''}`}
            meta={`${dt(r.at)}${r.sales_name ? ' · ' + r.sales_name : ''} · ${vnd(r.grand_total || 0)} đ`}
            right={<Badge label={r.status} tone={statusTone(r.status)} />} onPress={() => router.push(`/doc/crm_wo/${r.id}`)} />
        ))}
      </>)}
    </Screen>
  );
}
