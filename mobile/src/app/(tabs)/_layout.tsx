import { Redirect, router, Tabs } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { ActivityIndicator, Pressable, View } from 'react-native';
import { useAuth } from '@/lib/auth';
import { useTheme } from '@/lib/theme';

export default function TabsLayout() {
  const { ready, me } = useAuth();
  const t = useTheme();
  if (!ready) return <View style={{ flex: 1, alignItems: 'center', justifyContent: 'center', backgroundColor: t.bg }}><ActivityIndicator /></View>;
  if (!me) return <Redirect href="/login" />;
  const showWork = me.modules.wms && !me.is_sales;
  const showWarehouse = me.modules.wms && !me.is_sales;
  const showSales = me.modules.crm;
  const showProc = !!(me.can_procure || me.can_receive_po);
  const showApprovals = !me.is_readonly && (me.is_manager || me.is_super || me.modules.procurement);
  type N = React.ComponentProps<typeof Ionicons>['name'];
  // Icon nét mảnh khi chưa chọn, đặc khi đang chọn
  const icon = (n: string) => ({ color, focused }: { color: any; focused: boolean }) =>
    <Ionicons name={(focused ? n : n + '-outline') as N} color={color} size={23} />;
  return (
    <Tabs screenOptions={{
      tabBarActiveTintColor: t.accent, tabBarInactiveTintColor: t.muted,
      tabBarStyle: { backgroundColor: t.surface, borderTopColor: t.border },
      tabBarLabelStyle: { fontSize: 11, fontWeight: '500' }, tabBarItemStyle: { paddingHorizontal: 0 },
      headerStyle: { backgroundColor: t.surface }, headerTintColor: t.text, headerTitleStyle: { fontWeight: '600', fontSize: 17 },
      headerShadowVisible: false, sceneStyle: { backgroundColor: t.bg },
    }}>
      <Tabs.Screen name="index" options={{ title: 'Trang chủ', tabBarIcon: icon('home'), headerRight: () => (
        <Pressable onPress={() => router.push('/more')} hitSlop={10} style={{ marginRight: 16 }} accessibilityLabel="Tài khoản">
          <Ionicons name="person-circle-outline" size={26} color={t.text2} /></Pressable>) }} />
      <Tabs.Screen name="work" options={{ title: 'Công việc', tabBarIcon: icon('construct'), href: showWork ? undefined : null }} />
      <Tabs.Screen name="warehouse" options={{ title: 'Kho', tabBarIcon: icon('cube'), href: showWarehouse ? undefined : null }} />
      <Tabs.Screen name="procurement" options={{ title: 'Mua hàng', tabBarIcon: icon('cart'), href: showProc ? undefined : null }} />
      <Tabs.Screen name="sales" options={{ title: 'Kinh doanh', tabBarIcon: icon('briefcase'), href: showSales ? undefined : null }} />
      <Tabs.Screen name="approvals" options={{ title: 'Duyệt', tabBarIcon: icon('checkmark-done-circle'), href: showApprovals ? undefined : null }} />
      <Tabs.Screen name="more" options={{ title: 'Thêm', headerTitle: 'Tất cả chức năng', tabBarIcon: icon('grid') }} />
    </Tabs>
  );
}
