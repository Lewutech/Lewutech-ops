import { router } from 'expo-router';
import { useApi } from '@/lib/useApi';
import { Empty, ListItem, Screen, T } from '@/components/ui';
import { useTheme } from '@/lib/theme';

export default function InboundPOs() {
  const t = useTheme();
  const { data, loading, error, reload } = useApi<any[]>('/api/v1/inbound-pos');
  return (
    <Screen refreshing={loading} onRefresh={reload}>
      <T color={t.text2}>PO đã được mua hàng ghi nhận nhận hàng (GRN) nhưng chưa lập phiếu nhập kho.</T>
      {!data ? <Empty loading={loading} error={error} onRetry={reload} />
        : !data.length ? <Empty text="Không có PO nào chờ nhập kho" />
        : data.map(p => (
          <ListItem key={p.id} icon="download" title={p.po_no} subtitle={`${p.supplier_name || '—'} · ${p.warehouse_name || '—'}`}
            meta={`${p.pending_grn} GRN chờ`} onPress={() => router.push(`/inbound-po/${p.id}`)} />
        ))}
    </Screen>
  );
}
