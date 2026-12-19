import { useState } from 'react';
import { View } from 'react-native';
import { router, Stack, useLocalSearchParams } from 'expo-router';
import { useApi } from '@/lib/useApi';
import { useTheme, vndShort } from '@/lib/theme';
import { Btn, Card, Empty, H, ListItem, Screen, Segmented, T } from '@/components/ui';

function pct(v: any) { return v == null ? '—' : `${Math.round(Number(v))}%`; }
function num(v: any, unit = '') { return v == null ? '—' : `${Number(v).toLocaleString('vi-VN', { maximumFractionDigits: 1 })}${unit}`; }

function Kpi({ label, value, tone }: { label: string; value: string; tone?: 'good' | 'warn' | 'bad' }) {
  const t = useTheme();
  const c = tone === 'good' ? t.good : tone === 'warn' ? t.warn : tone === 'bad' ? t.bad : t.text;
  return (
    <Card style={{ flexBasis: '47%', flexGrow: 1, gap: 2, padding: 12 }}>
      <T size={12} color={t.muted}>{label}</T>
      <T size={20} weight="800" color={c}>{value}</T>
    </Card>
  );
}

/** Cột chồng theo tháng (đúng hạn / trễ / chưa đặt hạn) — vẽ bằng View, không cần thư viện biểu đồ. */
function MonthBars({ months, series }: { months: string[]; series: { label: string; color: string; values: number[] }[] }) {
  const t = useTheme();
  const totals = months.map((_, i) => series.reduce((s, x) => s + (x.values[i] || 0), 0));
  const max = Math.max(1, ...totals);
  return (
    <Card style={{ gap: 8 }}>
      <View style={{ flexDirection: 'row', alignItems: 'flex-end', height: 140, gap: 4 }}>
        {months.map((m, i) => (
          <View key={m} style={{ flex: 1, alignItems: 'center', justifyContent: 'flex-end', height: '100%' }}>
            <T size={10} color={t.muted}>{totals[i] || ''}</T>
            <View style={{ width: '70%', maxWidth: 26, height: `${(totals[i] / max) * 85}%`, borderTopLeftRadius: 4, borderTopRightRadius: 4, overflow: 'hidden', gap: totals[i] ? 1 : 0, backgroundColor: t.surface }}>
              {series.map(s => s.values[i] ? <View key={s.label} style={{ flex: s.values[i], backgroundColor: s.color }} /> : null).reverse()}
            </View>
            <T size={10} color={t.muted} style={{ marginTop: 3 }}>{m.slice(5)}</T>
          </View>
        ))}
      </View>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 12 }}>
        {series.map(s => (
          <View key={s.label} style={{ flexDirection: 'row', alignItems: 'center', gap: 5 }}>
            <View style={{ width: 10, height: 10, borderRadius: 2, backgroundColor: s.color }} /><T size={12} color={t.text2}>{s.label}</T>
          </View>
        ))}
      </View>
    </Card>
  );
}

/** Thanh ngang có nhãn — cho xếp hạng / phễu / trạng thái. */
function HBars({ items, fmt = (v: number) => String(v) }: { items: { label: string; value: number; color?: string; sub?: string }[]; fmt?: (v: number) => string }) {
  const t = useTheme();
  const max = Math.max(1, ...items.map(i => i.value));
  return (
    <Card style={{ gap: 10 }}>
      {items.map((it, i) => (
        <View key={i} style={{ gap: 3 }}>
          <View style={{ flexDirection: 'row', justifyContent: 'space-between', gap: 8 }}>
            <T size={13} style={{ flex: 1 }} numberOfLines={1}>{it.label}</T>
            <T size={13} weight="700">{fmt(it.value)}{it.sub ? <T size={11} color={t.muted}>  {it.sub}</T> : null}</T>
          </View>
          <View style={{ height: 8, borderRadius: 4, backgroundColor: t.surface2 }}>
            <View style={{ width: `${(it.value / max) * 100}%`, height: 8, borderRadius: 4, backgroundColor: it.color || t.accent }} />
          </View>
        </View>
      ))}
    </Card>
  );
}

function statusColor(t: ReturnType<typeof useTheme>, s?: string) {
  return s === 'critical' ? t.bad : s === 'serious' || s === 'warning' ? t.warn : s === 'good' ? t.good : t.muted;
}

function Tech() {
  const t = useTheme();
  const [months, setMonths] = useState('6');
  const { data: d, loading, error, reload } = useApi<any>(`/tech/api/analytics?months=${months}`);
  return (
    <Screen refreshing={loading} onRefresh={reload}>
      <Stack.Screen options={{ title: 'Dashboard kỹ thuật' }} />
      <Segmented value={months} onChange={setMonths} options={[{ value: '3', label: '3 tháng' }, { value: '6', label: '6 tháng' }, { value: '12', label: '12 tháng' }]} />
      {!d ? <Empty loading={loading} error={error} onRetry={reload} /> : (<>
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
          <Kpi label="SLA đúng hạn" value={pct(d.kpi.on_time_pct)} tone={d.kpi.on_time_pct >= 90 ? 'good' : d.kpi.on_time_pct >= 75 ? 'warn' : 'bad'} />
          <Kpi label="WO hoàn thành" value={num(d.kpi.done)} />
          <Kpi label="Đang quá hạn" value={num(d.kpi.open_overdue)} tone={d.kpi.open_overdue ? 'bad' : 'good'} />
          <Kpi label="Sắp đến hạn" value={num(d.kpi.due_soon)} tone={d.kpi.due_soon ? 'warn' : undefined} />
          <Kpi label="Thời gian xử lý (trung vị)" value={num(d.kpi.median_hours, ' giờ')} />
          <Kpi label="Lượt dời hẹn" value={num(d.kpi.reschedules)} />
        </View>
        <H>WO hoàn thành theo tháng</H>
        <MonthBars months={d.months} series={[
          { label: 'Đúng hạn', color: t.good, values: d.on_time_by_month },
          { label: 'Trễ hạn', color: t.bad, values: d.late_by_month },
          { label: 'Chưa đặt hạn', color: t.muted, values: d.no_deadline_by_month },
        ]} />
        <H>WO đang mở</H>
        <HBars items={d.open_state.map((s: any) => ({ label: s.label, value: s.value, color: statusColor(t, s.status) }))} />
        {d.by_tech?.length ? (<><H>Theo kỹ thuật viên</H>
          <HBars items={d.by_tech.map((x: any) => ({ label: x.name, value: x.on_time + x.late + x.no_deadline, sub: x.pct == null ? '' : `SLA ${pct(x.pct)}` }))} /></>) : null}
        {d.overdue_list?.length ? (<><H>WO quá hạn</H>
          {d.overdue_list.map((w: any) => <ListItem key={w.id} title={w.wo_code} subtitle={`${w.customer_name || ''}\n${w.tech_name} · hạn ${w.deadline}`} meta={`${Math.round(w.late_hours)}h`} onPress={() => router.push(`/wo/${w.id}`)} />)}</>) : null}
      </>)}
    </Screen>
  );
}

function Sales() {
  const t = useTheme();
  const y = new Date().getFullYear();
  const [year, setYear] = useState(String(y));
  const { data: d, loading, error, reload } = useApi<any>(`/crm/api/analytics?year=${year}`);
  return (
    <Screen refreshing={loading} onRefresh={reload}>
      <Stack.Screen options={{ title: 'Dashboard kinh doanh' }} />
      <Segmented value={year} onChange={setYear} options={[{ value: String(y - 1), label: String(y - 1) }, { value: String(y), label: String(y) }]} />
      {!d ? <Empty loading={loading} error={error} onRetry={reload} /> : (<>
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
          <Kpi label="Doanh thu" value={vndShort(d.kpi.revenue)} />
          <Kpi label="Giá trị HĐ đã ký" value={vndShort(d.kpi.signed_value)} />
          <Kpi label="Pipeline báo giá" value={vndShort(d.kpi.pipeline)} />
          <Kpi label="Tỷ lệ chốt" value={pct(d.kpi.win_rate)} />
          <Kpi label={`SLA duyệt BG (≤${d.sla.quote_approve_hours}h)`} value={pct(d.kpi.approve_sla_pct)} tone={d.kpi.approve_sla_pct >= 90 ? 'good' : 'warn'} />
          <Kpi label={`SLA ký HĐ (≤${d.sla.contract_sign_days} ngày)`} value={pct(d.kpi.sign_sla_pct)} tone={d.kpi.sign_sla_pct >= 80 ? 'good' : 'warn'} />
          <Kpi label="BG chờ duyệt quá hạn" value={num(d.kpi.pending_overdue)} tone={d.kpi.pending_overdue ? 'bad' : 'good'} />
          <Kpi label="WO KD quá hạn" value={num(d.kpi.crm_wo_overdue)} tone={d.kpi.crm_wo_overdue ? 'bad' : 'good'} />
        </View>
        <H>Doanh thu theo tháng</H>
        <MonthBars months={d.months} series={[{ label: 'Doanh thu (triệu đ)', color: t.accent, values: d.revenue_by_month.map((v: number) => Math.round(v / 1e6)) }]} />
        <H>Phễu báo giá → hợp đồng</H>
        <HBars items={d.funnel.map((f: any) => ({ label: f.label, value: f.value }))} />
        <H>SLA ký hợp đồng</H>
        <HBars items={d.sign_buckets.map((s: any) => ({ label: s.label, value: s.value, color: statusColor(t, s.status) }))} />
        {d.by_service?.length ? (<><H>Doanh thu theo dịch vụ</H><HBars fmt={vndShort} items={d.by_service.map((s: any) => ({ label: s.name, value: s.value }))} /></>) : null}
        {d.by_sales?.length ? (<><H>Doanh thu theo Sales</H><HBars fmt={vndShort} items={d.by_sales.map((s: any) => ({ label: s.name, value: s.value }))} /></>) : null}
        {d.pending_overdue?.length ? (<><H>Báo giá chờ duyệt quá SLA</H>
          {d.pending_overdue.map((q: any) => <ListItem key={q.id} title={q.code} subtitle={q.customer_name} meta={`${Math.round(q.hours)}h`} onPress={() => router.push(`/doc/quotation/${q.id}`)} />)}</>) : null}
      </>)}
    </Screen>
  );
}

function Wms() {
  const t = useTheme();
  const { data: d, loading, error, reload } = useApi<any>('/api/v1/wms-report');
  const TL: Record<string, string> = { inbound: 'Nhập kho', outbound: 'Xuất kho', transfer: 'Điều chuyển', recovery: 'Thu hồi' };
  return (
    <Screen refreshing={loading} onRefresh={reload}>
      <Stack.Screen options={{ title: 'Dashboard & báo cáo kho' }} />
      {!d ? <Empty loading={loading} error={error} onRetry={reload} /> : (<>
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
          <Kpi label="Phiếu đang chuyển" value={num(d.in_transit)} tone={d.in_transit ? 'warn' : undefined} />
          <Kpi label="Mặt hàng dưới tồn tối thiểu" value={num(d.low_stock.length)} tone={d.low_stock.length ? 'bad' : 'good'} />
          {(d.movements_30d || []).map((m: any) => <Kpi key={m.type} label={(TL[m.type] || m.type) + ' (30 ngày)'} value={num(m.n)} />)}
        </View>
        {d.device_location ? (<>
          <H>Vị trí thiết bị</H>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
            <Kpi label="Tồn tại Kho Tổng" value={num(d.device_location.central)} />
            <Kpi label="Đã xuất (chưa lắp)" value={num(d.device_location.exported)} tone="warn" />
            <Kpi label="Đang chuyển" value={num(d.device_location.in_transit)} />
          </View>
          <Btn small icon="search" title="Tra cứu vị trí theo serial" onPress={() => router.push('/serial')} />
          {(d.device_location.by_location || []).map((r: any) => (
            <ListItem key={r.warehouse_id} title={r.warehouse + (r.owner ? ` (${r.owner})` : '')} subtitle={r.kind}
              meta={`Trong kho ${r.in_stock} · KTV giữ ${r.allocated} · Đang chuyển ${r.in_transit}${r.rma ? ' · BH ' + r.rma : ''} · Tổng ${r.total}`} />))}
        </>) : null}
        <H>Serial theo trạng thái</H>
        <HBars items={(d.serial_status || []).map((s: any) => ({ label: s.label, value: s.n, color: s.status === 'in_stock' ? t.good : s.status === 'installed' ? t.accent : s.status === 'in_transit' ? t.warn : t.muted }))} />
        {d.low_stock.length ? (<><H>Cảnh báo tồn thấp</H>
          {d.low_stock.map((r: any, i: number) => <ListItem key={i} title={r.product} subtitle={`${r.code} · ${r.warehouse}`} meta={`còn ${num(r.quantity)} / tối thiểu ${num(r.min_stock)} ${r.uom || ''}`} />)}</>) : null}
        <H>Tồn theo kho (vật tư số lượng)</H>
        <HBars items={(d.by_warehouse || []).map((w: any) => ({ label: w.warehouse, value: Number(w.qty), sub: `${w.products} mã` }))} fmt={v => num(v)} />
        {d.by_technician?.length ? (<><H>KTV đang giữ thiết bị</H>
          <HBars items={d.by_technician.map((x: any) => ({ label: x.technician, value: Number(x.holding), sub: `${x.completed_wo} WO xong` }))} /></>) : null}
        <H>Thiết bị serial theo mặt hàng</H>
        {(d.serial_by_product || []).slice(0, 30).map((p: any, i: number) => (
          <ListItem key={i} title={p.name} subtitle={`${p.code} · tổng ${p.total}`} meta={`Tồn ${p.in_stock} · KTV giữ ${p.allocated} · Đã lắp ${p.installed} · Thu hồi/RMA ${p.returned}`} />))}
      </>)}
    </Screen>
  );
}

function Ticket() {
  const t = useTheme();
  const { data: d, loading, error, reload } = useApi<any>('/api/v1/ticket-dashboard');
  return (
    <Screen refreshing={loading} onRefresh={reload}>
      <Stack.Screen options={{ title: 'Dashboard hỗ trợ' }} />
      {!d ? <Empty loading={loading} error={error} onRetry={reload} /> : (<>
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
          <Kpi label="Ticket mới" value={num(d.open)} tone={d.open ? 'warn' : undefined} />
          <Kpi label="Đang xử lý" value={num(d.in_progress)} />
          <Kpi label="P1 đang mở" value={num(d.p1)} tone={d.p1 ? 'bad' : 'good'} />
          <Kpi label="Vi phạm SLA" value={num(d.breached)} tone={d.breached ? 'bad' : 'good'} />
          <Kpi label="Chờ KH xác nhận" value={num(d.wait_confirm)} />
        </View>
        <H>Ticket đang mở theo mức ưu tiên</H>
        <HBars items={d.by_priority.map((p: any) => ({ label: p.priority, value: p.n, color: p.priority === 'P1' ? t.bad : p.priority === 'P2' ? t.warn : t.accent }))} />
        <H>Theo người xử lý</H>
        <HBars items={d.by_assignee.map((a: any) => ({ label: a.name, value: a.n }))} />
        {d.overdue.length ? (<><H>Quá hạn khắc phục</H>
          {d.overdue.map((x: any) => <ListItem key={x.id} title={`${x.ticket_no} · ${x.priority}`} subtitle={`${x.title}\n${x.customer_name}`} meta={`hạn ${x.sla_resolve_due}${x.assigned_name ? ' · ' + x.assigned_name : ''}`} onPress={() => router.push(`/doc/ticket/${x.id}`)} />)}</>) : null}
        {d.sla.length ? (<><H>Quy định SLA</H>
          <Card>{d.sla.map((s: any) => <T key={s.priority} size={13}>{s.priority}: phản hồi {s.response_hours}h · khắc phục {s.resolve_hours}h</T>)}</Card></>) : null}
      </>)}
    </Screen>
  );
}

export default function Dashboard() {
  const { kind } = useLocalSearchParams<{ kind: string }>();
  return kind === 'tech' ? <Tech /> : kind === 'wms' ? <Wms /> : kind === 'ticket' ? <Ticket /> : <Sales />;
}
