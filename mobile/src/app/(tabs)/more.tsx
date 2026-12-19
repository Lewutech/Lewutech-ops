import { Alert, View } from 'react-native';
import { router } from 'expo-router';
import Constants from 'expo-constants';
import { useAuth, ROLE_VN } from '@/lib/auth';
import { api } from '@/lib/api';
import { pushAvailable, registerPush } from '@/lib/push';
import { ENTITIES, Meta } from '@/lib/catalog';
import { useApi } from '@/lib/useApi';
import { useTheme } from '@/lib/theme';
import { Btn, Card, H, ListItem, Screen, T } from '@/components/ui';

type Item = { icon: any; title: string; href: string; show?: boolean };

export default function More() {
  const { me, logout, server } = useAuth();
  const t = useTheme();
  const meta = useApi<Meta>('/api/v1/admin/meta', { refocus: false });
  if (!me) return null;
  const wms = me.modules.wms && !me.is_sales;
  const groups: { label: string; items: Item[] }[] = [
    { label: 'Chung', items: [{ icon: 'notifications', title: 'Thông báo', href: '/notifications' }] },
    { label: 'Mua hàng', items: [
      { icon: 'receipt', title: 'Lập hóa đơn NCC', href: '/form/invoice', show: !!me.can_procure },
      { icon: 'card', title: 'Thanh toán NCC', href: '/form/payment', show: !!me.can_procure },
      { icon: 'return-up-back', title: 'Trả hàng NCC', href: '/form/return', show: !!me.can_procure },
    ] },
    { label: 'Kinh doanh', items: [
      { icon: 'stats-chart', title: 'Dashboard kinh doanh', href: '/dashboard/sales', show: me.modules.crm },
      { icon: 'document-text', title: 'Báo giá', href: '/list/quotations', show: me.modules.crm },
      { icon: 'ribbon', title: 'Hợp đồng', href: '/list/contracts', show: me.modules.crm },
      { icon: 'clipboard', title: 'WO kinh doanh', href: '/list/crm_wo', show: me.modules.crm },
      { icon: 'cash', title: 'Doanh thu', href: '/revenue', show: me.modules.crm },
    ] },
    { label: 'Kỹ thuật & Hỗ trợ', items: [
      { icon: 'speedometer', title: 'Dashboard kỹ thuật', href: '/dashboard/tech', show: wms && me.role !== 'accountant' },
      { icon: 'construct', title: 'WO kỹ thuật', href: '/work', show: wms },
      { icon: 'pulse', title: 'Dashboard hỗ trợ (ticket)', href: '/dashboard/ticket', show: me.modules.ticket },
      { icon: 'headset', title: 'Ticket sự cố', href: '/list/tickets', show: me.modules.ticket },
      { icon: 'refresh-circle', title: 'Bảo hành / RMA', href: '/rma', show: wms },
      { icon: 'swap-horizontal', title: 'Thay thiết bị cho thuê bao', href: '/form/replace', show: wms && !me.is_readonly && !['technician', 'noc', 'rma'].includes(me.role) },
    ] },
    { label: 'Kho vật tư', items: [
      { icon: 'grid', title: 'Dashboard & báo cáo kho', href: '/dashboard/wms', show: wms },
      { icon: 'layers', title: 'Tồn kho', href: '/stock', show: wms },
      { icon: 'arrow-down-circle', title: 'Nhập kho thủ công', href: '/form/inbound', show: !!me.can_outbound },
      { icon: 'wifi', title: 'Thuê bao đầu vào', href: '/subscriptions', show: wms && !['technician', 'noc', 'rma', 'team_leader'].includes(me.role) },
      { icon: 'scan', title: 'Tra cứu serial', href: '/serial', show: wms },
      { icon: 'swap-vertical', title: 'Phiếu nhập / xuất', href: '/list/movements', show: wms && !['technician', 'noc', 'rma'].includes(me.role) },
      { icon: 'arrow-up-circle', title: 'Lập phiếu xuất / điều chuyển', href: '/form/outbound', show: !!me.can_outbound },
      { icon: 'swap-horizontal', title: 'Hàng chuyển đến chờ nhận', href: '/transfers', show: wms },
      { icon: 'clipboard', title: 'Kiểm kê kho / điều chỉnh tồn', href: '/stocktake', show: wms && ['admin', 'director', 'warehouse_central', 'warehouse_branch', 'team_leader', 'accountant'].includes(me.role) },
      { icon: 'download', title: 'Nhập kho theo PO', href: '/inbound-po', show: me.can_receive_po },
    ] },
  ];
  const ents = meta.data ? ENTITIES.filter(e => e.allow(meta.data!) && (!['services', 'service_groups', 'provinces'].includes(e.key) || meta.data!.crm_catalog)) : [];
  const catalog = ents.filter(e => e.group === 'Danh mục');
  const sys = ents.filter(e => e.group !== 'Danh mục');
  return (
    <Screen refreshing={meta.loading} onRefresh={meta.reload}>
      <Card style={{ gap: 10 }}>
        <View style={{ gap: 2 }}>
          <T size={17} weight="800">{me.full_name}</T>
          <T color={t.muted}>{me.username} · {ROLE_VN[me.role] || me.role}</T>
          <T size={12} color={t.muted}>Máy chủ: {server}</T>
        </View>
        <Btn kind="ghost" icon="notifications" title="Bật & gửi thử thông báo" onPress={async () => {
          if (!pushAvailable()) return Alert.alert('Chưa bật thông báo', 'Bản app này được build khi chưa cấu hình Firebase. Cài bản mới hơn sau khi Admin thêm cấu hình Firebase.');
          const r = await registerPush();
          if (!r.ok) return Alert.alert('Không bật được thông báo', r.reason || '');
          try { await api('/api/v1/push/test', { body: {} }); Alert.alert('Đã gửi thử', 'Thông báo thử sẽ đến trong vài giây.'); }
          catch (e: any) { Alert.alert('Máy chủ chưa gửi được', e.message); }
        }} />
        <Btn kind="ghost" icon="key" title="Đổi mật khẩu" onPress={() => router.push('/password')} />
        <Btn kind="danger" icon="log-out" title="Đăng xuất"
          onPress={() => Alert.alert('Đăng xuất khỏi app?', '', [{ text: 'Hủy', style: 'cancel' }, { text: 'Đăng xuất', style: 'destructive', onPress: () => logout() }])} />
      </Card>
      {groups.map(g => {
        const items = g.items.filter(i => i.show !== false);
        if (!items.length) return null;
        return (
          <View key={g.label} style={{ gap: 8 }}>
            <H>{g.label}</H>
            {items.map(i => <ListItem key={i.href} icon={i.icon} title={i.title} onPress={() => router.push(i.href as any)} />)}
          </View>);
      })}
      {catalog.length ? <View style={{ gap: 8 }}><H>Danh mục</H>
        {catalog.map(e => <ListItem key={e.key} icon={e.icon as any} title={e.title} onPress={() => router.push(`/admin/${e.key}`)} />)}</View> : null}
      {sys.length || meta.data?.is_admin || (!me.is_readonly && !['technician', 'noc', 'rma', 'sales', 'sales_manager'].includes(me.role)) ? <View style={{ gap: 8 }}><H>Hệ thống / Quản trị</H>
        {sys.map(e => <ListItem key={e.key} icon={e.icon as any} title={e.title} onPress={() => router.push(`/admin/${e.key}`)} />)}
        {!me.is_readonly && !['technician', 'noc', 'rma', 'sales', 'sales_manager'].includes(me.role) ? <ListItem icon="cloud-upload" title="Import Excel" onPress={() => router.push('/import')} /> : null}
        {meta.data?.is_admin ? <ListItem icon="time" title="Nhật ký hoạt động" onPress={() => router.push('/admin/audit')} /> : null}</View> : null}
      <T size={11} color={t.muted} style={{ textAlign: 'center' }}>LewuTech mobile v{Constants.expoConfig?.version}</T>
    </Screen>
  );
}
