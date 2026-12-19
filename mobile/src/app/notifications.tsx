import { Linking, View } from 'react-native';
import { router } from 'expo-router';
import { api } from '@/lib/api';
import { openLink } from '@/lib/links';
import { useApi } from '@/lib/useApi';
import { dt, useTheme } from '@/lib/theme';
import { Btn, Card, Empty, Screen, T } from '@/components/ui';

export default function Notifications() {
  const t = useTheme();
  const { data, loading, error, reload, setData } = useApi<any>('/api/notifications');
  const items: any[] = data?.items || (Array.isArray(data) ? data : []);
  async function tap(n: any) {
    if (!n.is_read) { api(`/api/notifications/${n.id}/read`, { body: {} }).catch(() => {}); setData({ ...data, items: items.map(x => x.id === n.id ? { ...x, is_read: 1 } : x) }); }
    openLink(n.link_url, n.type);
  }
  return (
    <Screen refreshing={loading} onRefresh={reload}>
      {items.some(n => !n.is_read && !n.live) ? <Btn small kind="ghost" icon="checkmark-done" title="Đánh dấu đã đọc tất cả" onPress={async () => { await api('/api/notifications/read-all', { body: {} }).catch(() => {}); reload(); }} /> : null}
      {!data ? <Empty loading={loading} error={error} onRetry={reload} />
        : !items.length ? <Empty text="Không có thông báo" />
        : items.map(n => (
          <Card key={n.id} onPress={() => tap(n)} style={{ flexDirection: 'row', gap: 10, opacity: n.is_read ? 0.65 : 1 }}>
            <View style={{ width: 8, height: 8, borderRadius: 4, marginTop: 6, backgroundColor: n.is_read ? 'transparent' : n.live ? t.warn : t.accent }} />
            <View style={{ flex: 1, gap: 2 }}>
              <T weight={n.is_read ? '400' : '700'}>{n.title}</T>
              {n.message ? <T size={13} color={t.text2}>{n.message}</T> : null}
              <T size={11} color={t.muted}>{n.live ? 'Cảnh báo hệ thống' : dt(n.created_at)}</T>
            </View>
          </Card>
        ))}
    </Screen>
  );
}
