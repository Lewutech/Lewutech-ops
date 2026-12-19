import { router } from 'expo-router';
import { View } from 'react-native';
import { useAuth } from '@/lib/auth';
import { useApi } from '@/lib/useApi';
import { dt } from '@/lib/theme';
import { Badge, Empty, H, ListItem, Screen, statusTone } from '@/components/ui';

const ST_ROLES = ['admin', 'director', 'warehouse_central', 'warehouse_branch', 'team_leader', 'accountant'];

export default function Warehouse() {
  const { me } = useAuth();
  const { data, loading, error, reload } = useApi<any[]>('/api/v1/movements');
  return (
    <Screen refreshing={loading} onRefresh={reload}>
      <View style={{ gap: 8 }}>
        {me?.can_outbound ? <ListItem icon="arrow-up-circle" title="Lập phiếu xuất / điều chuyển" subtitle="Quét serial, xuất cho KTV / kho con" onPress={() => router.push('/form/outbound')} /> : null}
        {me?.can_outbound ? <ListItem icon="arrow-down-circle" title="Nhập kho thủ công" subtitle="Không theo PO: quét serial mới, số lượng, cáp" onPress={() => router.push('/form/inbound')} /> : null}
        <ListItem icon="grid" title="Dashboard & báo cáo kho" subtitle="Tồn thấp, serial theo trạng thái, KTV giữ thiết bị" onPress={() => router.push('/dashboard/wms')} />
        {me && !['technician', 'noc', 'rma', 'team_leader'].includes(me.role) ? <ListItem icon="wifi" title="Thuê bao đầu vào" subtitle="Hạn dùng, gia hạn, hủy" onPress={() => router.push('/subscriptions')} /> : null}
        <ListItem icon="scan" title="Quét / tra cứu serial" subtitle="Vị trí, trạng thái, lịch sử nhập xuất" onPress={() => router.push('/serial')} />
        <ListItem icon="layers" title="Tồn kho" subtitle="Tìm theo mã / tên sản phẩm" onPress={() => router.push('/stock')} />
        {me && ST_ROLES.includes(me.role) ? <ListItem icon="clipboard" title="Kiểm kê kho" subtitle="Đếm, quét serial, điều chỉnh tồn (cần duyệt)" onPress={() => router.push('/stocktake')} /> : null}
        <ListItem icon="swap-horizontal" title="Hàng chuyển đến chờ nhận" subtitle="Xác nhận / từ chối phiếu điều chuyển" onPress={() => router.push('/transfers')} />
        {me?.can_receive_po ? <ListItem icon="download" title="Nhập kho theo PO" subtitle="PO đã nhận hàng, chờ lập phiếu nhập" onPress={() => router.push('/inbound-po')} /> : null}
      </View>
      <H>Phiếu nhập / xuất gần đây</H>
      {!data || !data.length ? <Empty loading={loading && !data} error={error} onRetry={reload} text="Chưa có phiếu" /> : (
        <View style={{ gap: 8 }}>
          {data.slice(0, 40).map(m => (
            <ListItem key={m.id} title={m.doc_no} subtitle={`${m.type_label}: ${m.from_wh || '—'} → ${m.to_wh || '—'}`}
              meta={`${dt(m.created_at)} · ${m.line_count} dòng${m.ref_doc ? ' · ' + m.ref_doc : ''}`}
              right={<Badge label={m.status_label} tone={statusTone(m.status)} />}
              onPress={() => router.push(`/doc/movement/${m.id}`)} />
          ))}
        </View>
      )}
    </Screen>
  );
}
