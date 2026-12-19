import { router } from 'expo-router';
import { useApi } from '@/lib/useApi';
import { qty, useTheme } from '@/lib/theme';
import { Empty, ListItem, Screen, T } from '@/components/ui';

/** Chọn PO đã xác nhận để ghi nhận NCC giao hàng (GRN). */
export default function ReceivablePOs() {
  const t = useTheme();
  const { data, loading, error, reload } = useApi<any[]>('/api/v1/procurement/pos?status=receivable');
  return (
    <Screen refreshing={loading} onRefresh={reload}>
      <T color={t.text2}>Bước 1 (Mua hàng): ghi nhận số lượng NCC đã giao. Thủ kho lập phiếu nhập kho ở bước 2.</T>
      {!data ? <Empty loading={loading} error={error} onRetry={reload} />
        : !data.length ? <Empty text="Không có PO nào đang chờ nhận hàng" />
        : data.map(p => <ListItem key={p.id} icon="cube" title={p.code} subtitle={`${p.supplier_name || ''} · ${p.warehouse_name || ''}`}
            meta={`Đã nhận ${qty(p.total_received)}/${qty(p.total_ordered)} · ${p.status_label}`} onPress={() => router.push(`/proc/receive-po?id=${p.id}`)} />)}
    </Screen>
  );
}
