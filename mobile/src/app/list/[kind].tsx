import { useEffect, useState } from 'react';
import { router, Stack, useLocalSearchParams } from 'expo-router';
import { useApi } from '@/lib/useApi';
import { expectScan } from '@/lib/scan';
import { dt, useTheme, vnd } from '@/lib/theme';
import { Badge, Btn, Empty, ListItem, Screen, SearchBar, Segmented, statusTone } from '@/components/ui';

const CFG: Record<string, { title: string; path: string; doc: string; statuses: { value: string; label: string }[] }> = {
  quotations: { title: 'Báo giá', path: '/api/v1/quotations', doc: 'quotation', statuses: [{ value: '', label: 'Tất cả' }, { value: 'pending_approval', label: 'Chờ duyệt' }, { value: 'approved', label: 'Đã duyệt' }, { value: 'sent', label: 'Đã gửi' }, { value: 'accepted', label: 'KH nhận' }] },
  contracts: { title: 'Hợp đồng', path: '/api/v1/contracts', doc: 'contract', statuses: [{ value: '', label: 'Tất cả' }, { value: 'pending_approval', label: 'Chờ duyệt' }, { value: 'active', label: 'Hiệu lực' }, { value: 'draft', label: 'Nháp' }] },
  crm_wo: { title: 'WO kinh doanh', path: '/api/v1/crm-workorders', doc: 'crm_wo', statuses: [{ value: '', label: 'Tất cả' }, { value: 'pending_approval', label: 'Chờ duyệt' }, { value: 'in_progress', label: 'Đang làm' }, { value: 'completed', label: 'Xong' }] },
  tickets: { title: 'Ticket', path: '/api/v1/tickets', doc: 'ticket', statuses: [{ value: 'open', label: 'Đang mở' }, { value: 'resolved', label: 'Đã xử lý' }, { value: 'closed', label: 'Đã đóng' }] },
  movements: { title: 'Phiếu nhập/xuất', path: '/api/v1/movements', doc: 'movement', statuses: [{ value: '', label: 'Tất cả' }, { value: 'in_transit', label: 'Đang chuyển' }, { value: 'confirmed', label: 'Đã xác nhận' }] },
};

const CREATE: Record<string, { label: string; href: string }> = {
  quotations: { label: 'Tạo báo giá', href: '/form/quotation' }, contracts: { label: 'Tạo hợp đồng từ báo giá đã duyệt', href: '/form/contract' }, crm_wo: { label: 'Tạo WO kinh doanh', href: '/form/crm-wo' },
  tickets: { label: 'Tạo ticket', href: '/form/ticket' }, movements: { label: 'Lập phiếu xuất / điều chuyển', href: '/form/outbound' },
};

export default function DocList() {
  const { kind } = useLocalSearchParams<{ kind: string }>();
  const cfg = CFG[kind] || CFG.quotations;
  const t = useTheme();
  const [status, setStatus] = useState(cfg.statuses[0].value);
  const [q, setQ] = useState('');
  const [query, setQuery] = useState('');
  useEffect(() => { const h = setTimeout(() => setQuery(q), 400); return () => clearTimeout(h); }, [q]);
  const [mvType, setMvType] = useState('');
  const [range, setRange] = useState('');
  const dfrom = range ? (() => { const d = new Date(); if (range === 'month') d.setDate(1); else d.setDate(d.getDate() - Number(range)); return d.toISOString().slice(0, 10); })() : '';
  const extra = kind === 'movements' ? `&type=${mvType}&date_from=${dfrom}` : '';
  const { data, loading, error, reload } = useApi<any[]>(`${cfg.path}?status=${status}&q=${encodeURIComponent(query.trim())}${extra}`);
  const filtered = data || [];

  return (
    <Screen refreshing={loading} onRefresh={reload}>
      <Stack.Screen options={{ title: cfg.title }} />
      {CREATE[kind] ? <Btn small kind="secondary" icon="add-circle-outline" title={CREATE[kind].label} onPress={() => router.push(CREATE[kind].href as any)} /> : null}
      <SearchBar value={q} onChangeText={setQ} placeholder={kind === 'movements' ? 'Số phiếu, mã/tên thiết bị, serial, MAC' : 'Tìm theo mã / khách hàng'}
        onScan={kind === 'movements' ? () => { expectScan(code => setQ(code)); router.push('/scan'); } : undefined} />
      <Segmented value={status} onChange={setStatus} options={cfg.statuses} />
      {kind === 'movements' ? (<>
        <Segmented value={mvType} onChange={setMvType} options={[{ value: '', label: 'Mọi loại' }, { value: 'inbound', label: 'Nhập' }, { value: 'transfer_out', label: 'Xuất điều chuyển' }, { value: 'consume', label: 'Xuất dùng' }, { value: 'recovery', label: 'Thu hồi' }]} />
        <Segmented value={range} onChange={setRange} options={[{ value: '', label: 'Mọi lúc' }, { value: '0', label: 'Hôm nay' }, { value: '7', label: '7 ngày' }, { value: '30', label: '30 ngày' }, { value: 'month', label: 'Tháng này' }]} />
      </>) : null}
      {!data ? <Empty loading={loading} error={error} onRetry={reload} />
        : !filtered.length ? <Empty text="Không có chứng từ" icon="documents-outline" />
        : filtered.map(r => kind === 'tickets' ? (
          <ListItem key={r.id} overline={`${r.ticket_no} · ${r.priority}`} title={r.title || '—'}
            badges={<Badge label={r.overdue ? 'Quá SLA' : r.status_label} tone={r.overdue ? 'bad' : statusTone(r.status)} />}
            info={[{ icon: 'business-outline', text: r.customer_name }, { icon: 'person-outline', text: r.assigned_name }]}
            onPress={() => router.push(`/doc/ticket/${r.id}`)} />
        ) : kind === 'movements' ? (
          <ListItem key={r.id} overline={r.type_label} title={r.doc_no}
            badges={<Badge label={r.status_label} tone={statusTone(r.status)} />}
            info={[
              { icon: 'swap-horizontal-outline', text: [r.from_wh, r.to_wh].filter(Boolean).join(' → ') },
              { icon: 'link-outline', text: r.ref_doc },
              { icon: 'calendar-outline', text: dt(r.created_at) },
              ...((r.matched_lines || []).slice(0, 3).map((l: string) => ({ icon: 'checkmark-circle-outline' as const, text: l, color: t.good }))),
            ]}
            onPress={() => router.push(`/doc/movement/${r.id}`)} />
        ) : (
          <ListItem key={r.id} overline={r.code} title={r.customer_name || '—'}
            badges={<Badge label={r.status_label} tone={statusTone(r.status)} />}
            info={[
              { icon: 'calendar-outline', text: dt(r.created_at) },
              { icon: 'cash-outline', text: r.grand_total != null ? vnd(r.grand_total) + ' đ' : null },
            ]}
            onPress={() => router.push(kind === 'contracts' ? `/contract/${r.id}` : `/doc/${cfg.doc}/${r.id}`)} />
        ))}
    </Screen>
  );
}
