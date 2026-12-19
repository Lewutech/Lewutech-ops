import { Stack } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { AuthProvider } from '@/lib/auth';
import { I18nProvider, useI18n } from '@/lib/i18n';
import { PushManager } from '@/components/PushManager';
import { useTheme } from '@/lib/theme';

function RootStack() {
  const th = useTheme();
  const { t } = useI18n();
  return (
    <>
      <StatusBar style="auto" />
      <Stack screenOptions={{
        headerStyle: { backgroundColor: th.surface }, headerTintColor: th.text, headerTitleStyle: { fontWeight: '600', fontSize: 17 },
        headerShadowVisible: false, contentStyle: { backgroundColor: th.bg }, headerBackTitle: t('common.back'),
      }}>
        <Stack.Screen name="(tabs)" options={{ headerShown: false }} />
        <Stack.Screen name="login" options={{ headerShown: false }} />
        <Stack.Screen name="register" options={{ title: t('nav.register') }} />
        <Stack.Screen name="forgot" options={{ title: t('app.forgot_title') }} />
        <Stack.Screen name="request/new" options={{ title: t('req.new') }} />
        <Stack.Screen name="request/[id]" options={{ title: t('req.code') }} />
        <Stack.Screen name="profile" options={{ title: t('app.profile_edit') }} />
        <Stack.Screen name="password" options={{ title: t('app.change_password') }} />
      </Stack>
    </>
  );
}

export default function RootLayout() {
  return (
    <I18nProvider>
      <AuthProvider><RootStack /><PushManager /></AuthProvider>
    </I18nProvider>
  );
}
