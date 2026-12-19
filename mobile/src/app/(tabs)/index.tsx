import { router } from 'expo-router';
import { Pressable, Text, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useAuth, ROLE_VN } from '@/lib/auth';
import { useApi } from '@/lib/useApi';
import { R, useTheme } from '@/lib/theme';
import { Empty, H, IconName, Notice, Screen, Stat, T, Tone } from '@/components/ui';

type Home = { cards: { key: string; label: string; value: number; tone?: string }[]; approvals: number; unread: number };

const CARD_ROUTE: Record<string, string> = {
  my_wo: '/work', my_wo_overdue: '/work?filter=overdue', open_wo: '/work', transfers: '/transfers',
  inbound_po: '/inbound-po', my_quotes: '/list/quotations', quotes: '/list/quotations', tickets: '/list/tickets',
};
const CARD_ICON: Record<string, [IconName, Tone]> = {
  my_wo: ['construct-outline', 'accent'], my_wo_overdue: ['alarm-outline', 'bad'], open_wo: ['construct-outline', 'accent'],
  transfers: ['swap-horizontal-outline', 'info'], inbound_po: ['download-outline', 'info'], my_quotes: ['document-text-outline', 'accent'],
  quotes: ['document-text-outline', 'accent'], tickets: ['headset-outline', 'warn'],
};

const WD = ['Chủ nhật', 'Thứ hai', 'Thứ ba', 'Thứ tư', 'Thứ năm', 'Thứ sáu', 'Thứ bảy'];

function Tile({ icon, label, sub, onPress, badge }: { icon: IconName; label: string; sub?: string; onPress: () => void; badge?: number }) {
  const t = useTheme();
  return (
    <Pressable onPress={onPress} style={({ pressed }) => ({ width: '48.5%', backgroundColor: pressed ? t.surface2 : t.surface, borderRadius: R.lg,
      borderWidth: 1, borderColor: t.border, padding: 14, gap: 10, minHeight: 104 })}>
      <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'flex-start' }}>
        <View style={{ width: 36, height: 36, borderRadius: R.md, backgroundColor: t.accentSoft, alignItems: 'center', justifyContent: 'center' }}>
          <Ionicons name={icon} size={19} color={t.accent} />
        </View>
        {badge ? <View style={{ backgroundColor: t.bad, borderRadius: 10, minWidth: 20, height: 20, paddingHorizontal: 6, alignItems: 'center', justifyContent: 'center' }}>
          <Text style={{ color: '#fff', fontSize: 11, fontWeight: '700' }}>{badge > 99 ? '99+' : badge}</Text></View> : null}
      </View>
      <View>
        <Text style={{ color: t.text, fontSize: 14, fontWeight: '600' }} numberOfLines={2}>{label}</Text>
        {sub ? <Text style={{ color: t.muted, fontSize: 12, marginTop: 2 }} numberOfLines={2}>{sub}</Text> : null}
      </View>
    </Pressable>
  );
}

export default function HomeScreen() {
  const { me } = useAuth();
  const t = useTheme();
  const { data, loading, error, reload } = useApi<Home>('/api/v1/home');
  if (!me) return null;
  const now = new Date();
  const today = `${WD[now.getDay()]}, ${String(now.getDate()).padStart(2, '0')}/${String(now.getMonth() + 1).padStart(2, '0')}/${now.getFullYear()}`;
  const initials = (me.full_name || me.username || '?').trim().split(/\s+/).slice(-2).map(w => w[0]).join('').toUpperCase();
  const isTech = me.modules.wms && !me.is_sales;
  return (
    <Screen refreshing={loading} onRefresh={reload}>
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: t.surface, borderRadius: R.lg, borderWidth: 1, borderColor: t.border, padding: 14 }}>
        <View style={{ width: 44, height: 44, borderRadius: 22, backgroundColor: t.accentSoft, alignItems: 'center', justifyContent: 'center' }}>
          <Text style={{ color: t.accent, fontWeight: '700', fontSize: 16 }}>{initials}</Text>
        </View>
        <View style={{ flex: 1 }}>
          <T size={12} color={t.muted}>{today}</T>
          <T size={17} weight="600" numberOfLines={1}>Xin chào, {me.full_name}</T>
          <T size={13} color={t.text2}>{ROLE_VN[me.role] || me.role}</T>
        </View>
      </View>

      {error ? <Empty error={error} onRetry={reload} /> : null}
      {data && data.approvals > 0 ? (
        <Notice tone="warn" icon="checkmark-done-circle-outline" title={`${data.approvals} việc đang chờ bạn duyệt`} text="Báo giá, hợp đồng, phiếu, đề nghị mua…" onPress={() => router.push('/approvals')} />
      ) : null}

      {data?.cards?.length ? <H>Tổng quan công việc</H> : null}
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 10 }}>
        {(data?.cards || []).map(c => {
          const [ic, tone] = CARD_ICON[c.key] || ['albums-outline', 'accent'];
          const crit = c.tone === 'critical' && c.value > 0;
          return <Stat key={c.key} style={{ width: '48.5%' }} label={c.label} value={c.value} icon={ic} tone={crit ? 'bad' : c.tone === 'critical' ? 'neutral' : tone}
            onPress={CARD_ROUTE[c.key] ? () => router.push(CARD_ROUTE[c.key] as any) : undefined} />;
        })}
      </View>

      <H>Phân hệ</H>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 10 }}>
        {me.modules.crm ? <Tile icon="briefcase-outline" label="Kinh doanh" sub="Khách hàng, báo giá, hợp đồng" onPress={() => router.push('/sales')} /> : null}
        {isTech ? <Tile icon="construct-outline" label="Kỹ thuật & Hỗ trợ" sub="WO, ticket, bảo hành" onPress={() => router.push('/work')} />
          : me.modules.ticket ? <Tile icon="headset-outline" label="Hỗ trợ" sub="Ticket sự cố" onPress={() => router.push('/list/tickets')} /> : null}
        {isTech ? <Tile icon="cube-outline" label="Kho vật tư" sub="Tồn kho, nhập – xuất, kiểm kê" onPress={() => router.push('/warehouse')} /> : null}
        {me.can_procure || me.can_receive_po ? <Tile icon="cart-outline" label="Mua hàng" sub="PR, PO, nhận hàng, công nợ" onPress={() => router.push('/procurement')} /> : null}
        {!me.is_readonly && (me.is_manager || me.is_super || me.modules.procurement) ? <Tile icon="checkmark-done-circle-outline" label="Phê duyệt" sub="Chứng từ chờ duyệt" badge={data?.approvals} onPress={() => router.push('/approvals')} /> : null}
        <Tile icon="grid-outline" label="Danh mục & Hệ thống" sub="Danh mục, thông báo, tài khoản" badge={data?.unread} onPress={() => router.push('/more')} />
      </View>
    </Screen>
  );
}
