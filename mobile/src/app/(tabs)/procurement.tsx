import { useEffect, useState } from 'react';
import { View } from 'react-native';
import { router } from 'expo-router';
import { useAuth } from '@/lib/auth';
import { useApi } from '@/lib/useApi';
import { dt, vnd, qty } from '@/lib/theme';
import { Badge, Btn, Empty, ListItem, Screen, SearchBar, Segmented, statusTone } from '@/components/ui';

type Kind = 'prs' | 'pos' | 'grns' | 'invoices' | 'payments' | 'returns' | 'balance';
const DOC: Record<string, string> = { prs: 'pr', pos: 'po', grns: 'grn', invoices: 'invoice', returns: 'return' };

export default function Procurement() {
  const { me } = useAuth();
  const [kind, setKind] = useState<Kind>('pos');
  const [q, setQ] = useState('');
  const [query, setQuery] = useState('');
  useEffect(() => { const h = setTimeout(() => setQuery(q), 400); return () => clearTimeout(h); }, [q]);
  const path = kind === 'balance' ? '/api/v1/supplier-balance' : `/api/v1/procurement/${kind}?q=${encodeURIComponent(query.trim())}`;
  const { data, loading, error, reload } = useApi<any[]>(path);
  const P = !!me?.can_procure;
  const actions = [
    { show: P, icon: 'document-text', title: 'PR', href: '/form/pr' }, { show: P, icon: 'cart', title: 'PO', href: '/form/po' },
    { show: P || me?.can_receive_po, icon: 'cube', title: 'Nhận hàng', href: '/proc/receive' }, { show: P, icon: 'receipt', title: 'Hóa đơn', href: '/form/invoice' },
    { show: P, icon: 'card', title: 'Thanh toán', href: '/form/payment' }, { show: P, icon: 'return-up-back', title: 'Trả NCC', href: '/form/return' },
  ].filter(a => a.show);
  const rows = (data || []).filter(r => kind !== 'balance' || !q.trim() || (r.name || '').toLowerCase().includes(q.trim().toLowerCase()));
  return (
    <Screen refreshing={loading} onRefresh={reload}>
      {actions.length ? (
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
          {actions.map(a => <Btn key={a.href} small icon={a.icon as any} title={'+ ' + a.title} onPress={() => router.push(a.href as any)} style={{ flexBasis: '31%', flexGrow: 1 }} />)}
        </View>) : null}
      {/* Thủ kho (không có phân hệ Mua hàng) chỉ xem PO và phiếu nhận hàng — khớp quyền API */}
      <Segmented value={kind} onChange={setKind} options={P ? [
        { value: 'prs', label: 'PR' }, { value: 'pos', label: 'PO' }, { value: 'grns', label: 'Nhận hàng' },
        { value: 'invoices', label: 'Hóa đơn' }, { value: 'payments', label: 'Thanh toán' }, { value: 'returns', label: 'Trả NCC' },
        { value: 'balance', label: 'Công nợ' }] : [{ value: 'pos', label: 'PO' }, { value: 'grns', label: 'Nhận hàng' }]} />
      <SearchBar value={q} onChangeText={setQ} placeholder={kind === 'balance' ? 'Nhà cung cấp' : 'Số chứng từ / nhà cung cấp'} />
      {!data ? <Empty loading={loading} error={error} onRetry={reload} />
        : !rows.length ? <Empty text="Chưa có dữ liệu" />
        : kind === 'balance' ? rows.map(r => (
          <ListItem key={r.id} title={r.name} subtitle={`Đã HĐ ${vnd(r.total_invoiced)} đ · đã trả ${vnd(r.total_paid)} đ`} meta={`${r.invoice_count} hóa đơn`}
            right={<Badge label={vnd(r.balance) + ' đ'} tone={Number(r.balance) > 0 ? 'warn' : 'good'} />} />
        )) : rows.map(r => (
          <ListItem key={r.id} title={r.code}
            subtitle={[r.supplier_name || (kind === 'prs' ? 'Chưa chọn NCC' : ''), r.warehouse_name].filter(Boolean).join(' · ')}
            meta={[dt(r.created_at), r.amount != null ? vnd(r.amount) + ' đ' : '', r.po_no, kind === 'pos' ? `nhận ${qty(r.total_received)}/${qty(r.total_ordered)}` : '',
              kind === 'invoices' && r.paid_amount ? 'đã trả ' + vnd(r.paid_amount) : '', r.movement_doc_no].filter(Boolean).join(' · ')}
            right={<Badge label={r.status_label} tone={r.status === 'pending_inbound' ? 'warn' : r.status === 'paid' && kind === 'invoices' ? 'good' : statusTone(r.status)} />}
            onPress={DOC[kind] ? () => router.push(`/doc/${DOC[kind]}/${r.id}`) : undefined} />
        ))}
    </Screen>
  );
}
