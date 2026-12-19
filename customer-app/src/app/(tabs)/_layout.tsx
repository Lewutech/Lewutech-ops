import { Redirect, Tabs } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { ActivityIndicator, View } from 'react-native';
import { useAuth } from '@/lib/auth';
import { useI18n } from '@/lib/i18n';
import { useTheme } from '@/lib/theme';

export default function TabsLayout() {
  const { ready, me } = useAuth();
  const { t } = useI18n();
  const th = useTheme();
  if (!ready) return <View style={{ flex: 1, alignItems: 'center', justifyContent: 'center', backgroundColor: th.bg }}><ActivityIndicator /></View>;
  if (!me) return <Redirect href="/login" />;
  type N = React.ComponentProps<typeof Ionicons>['name'];
  const icon = (n: string) => ({ color, focused }: { color: any; focused: boolean }) =>
    <Ionicons name={(focused ? n : n + '-outline') as N} color={color} size={23} />;
  return (
    <Tabs screenOptions={{
      tabBarActiveTintColor: th.accent, tabBarInactiveTintColor: th.muted,
      tabBarStyle: { backgroundColor: th.surface, borderTopColor: th.border },
      tabBarLabelStyle: { fontSize: 11, fontWeight: '500' },
      headerStyle: { backgroundColor: th.surface }, headerTintColor: th.text, headerTitleStyle: { fontWeight: '600', fontSize: 17 },
      headerShadowVisible: false, sceneStyle: { backgroundColor: th.bg },
    }}>
      <Tabs.Screen name="index" options={{ title: t('nav.home'), tabBarIcon: icon('home') }} />
      <Tabs.Screen name="requests" options={{ title: t('nav.requests'), tabBarIcon: icon('chatbubbles') }} />
      <Tabs.Screen name="services" options={{ title: t('app.services'), tabBarIcon: icon('briefcase') }} />
      <Tabs.Screen name="account" options={{ title: t('nav.profile'), tabBarIcon: icon('person-circle') }} />
    </Tabs>
  );
}
