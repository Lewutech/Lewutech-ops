import { useEffect, useRef, useState } from 'react';
import { Animated, Pressable, View } from 'react-native';
import { router } from 'expo-router';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useAuth } from '@/lib/auth';
import { attachPushListeners, registerPush, RemoteMessage } from '@/lib/push';
import { useTheme } from '@/lib/theme';
import { T } from './ui';

/** Link trong thông báo của máy chủ ("/requests/12") → màn hình trên app */
export function openLink(link?: string) {
  const m = (link || '').match(/\/requests\/(\d+)/);
  if (m) router.push(`/request/${m[1]}`);
  else router.push('/requests');
}

type Banner = { title: string; body: string; link?: string };

/** Đăng ký nhận thông báo sau khi đăng nhập; hiện banner khi có tin lúc đang mở app. */
export function PushManager() {
  const { me } = useAuth();
  const t = useTheme();
  const insets = useSafeAreaInsets();
  const [banner, setBanner] = useState<Banner | null>(null);
  const y = useRef(new Animated.Value(-160)).current;
  const pending = useRef<string | undefined | null>(null);

  useEffect(() => { if (me) registerPush(); }, [me?.id]);

  useEffect(() => attachPushListeners(
    (m: RemoteMessage) => show({ title: m.notification?.title || '', body: m.notification?.body || '', link: m.data?.link }),
    (m: RemoteMessage) => { if (me) openLink(m.data?.link); else pending.current = m.data?.link || ''; },
  ), [me?.id]);

  useEffect(() => {
    if (me && pending.current != null) { const l = pending.current; pending.current = null; setTimeout(() => openLink(l || undefined), 400); }
  }, [me?.id]);

  function show(b: Banner) {
    setBanner(b);
    Animated.spring(y, { toValue: 0, useNativeDriver: true }).start();
    setTimeout(hide, 6000);
  }
  function hide() { Animated.timing(y, { toValue: -160, duration: 200, useNativeDriver: true }).start(() => setBanner(null)); }

  if (!banner) return null;
  return (
    <Animated.View style={{ position: 'absolute', left: 10, right: 10, top: insets.top + 6, transform: [{ translateY: y }], zIndex: 1000, elevation: 10 }}>
      <Pressable onPress={() => { hide(); openLink(banner.link); }}
        style={{ flexDirection: 'row', gap: 10, padding: 12, borderRadius: 14, backgroundColor: t.surface, borderWidth: 1, borderColor: t.accent,
          shadowColor: '#000', shadowOpacity: 0.25, shadowRadius: 10, shadowOffset: { width: 0, height: 4 } }}>
        <Ionicons name="notifications" size={22} color={t.accent} />
        <View style={{ flex: 1 }}>
          <T weight="700" numberOfLines={1}>{banner.title}</T>
          {banner.body ? <T size={13} color={t.text2} numberOfLines={2}>{banner.body}</T> : null}
        </View>
      </Pressable>
    </Animated.View>
  );
}
