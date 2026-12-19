import { Pressable, View } from 'react-native';
import { router } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { useAuth } from '@/lib/auth';
import { useI18n } from '@/lib/i18n';
import { R, dt, useTheme } from '@/lib/theme';
import { reqTone, TYPE_ICON, useApi } from '@/lib/useApi';
import { Badge, Card, Empty, H, ListItem, Notice, Screen, Stat, T } from '@/components/ui';
import { BrandHeader } from '@/components/Brand';

type Home = { counts: Record<string, number>; requests: any[]; contracts: any[]; tickets: any[]; linked: boolean };

export default function HomeScreen() {
  const { me } = useAuth();
  const { t, cfg, typeLabel, statusLabel } = useI18n();
  const th = useTheme();
  const { data, loading, error, reload } = useApi<Home>('/home');
  const types = cfg?.request_types?.length ? cfg.request_types.map(x => x.code) : ['purchase', 'trial', 'incident', 'complaint', 'feedback'];
  const c = data?.counts || {};
  const open = (c.new || 0) + (c.processing || 0);

  return (
    <Screen refreshing={loading && !!data} onRefresh={reload}>
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12 }}>
        <View style={{ flex: 1 }}>
          <T size={13} color={th.muted}>{t('app.welcome')},</T>
          <T size={20} weight="700" numberOfLines={1}>{me?.full_name}</T>
          {me?.company ? <T size={13} color={th.text2} numberOfLines={1}>{me.company}</T> : null}
        </View>
        <BrandHeader compact />
      </View>

      <H>{t('app.quick')}</H>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 10 }}>
        {types.map(k => (
          <Pressable key={k} onPress={() => router.push({ pathname: '/request/new', params: { type: k } })}
            style={({ pressed }) => ({ width: '48%', flexGrow: 1, backgroundColor: pressed ? th.surface2 : th.surface, borderWidth: 1,
              borderColor: k === 'incident' ? th.bad + '55' : th.border, borderRadius: R.lg, padding: 14, gap: 8 })}>
            <View style={{ width: 36, height: 36, borderRadius: 10, alignItems: 'center', justifyContent: 'center',
              backgroundColor: k === 'incident' ? th.badSoft : th.accentSoft }}>
              <Ionicons name={(TYPE_ICON[k] || 'chatbubble') + '-outline' as any} size={19} color={k === 'incident' ? th.bad : th.accent} />
            </View>
            <T weight="600" size={14} numberOfLines={2}>{typeLabel(k)}</T>
          </Pressable>
        ))}
      </View>

      {error && !data ? <Empty error={error} onRetry={reload} retryLabel={t('app.retry')} /> : null}
      {data ? <>
        <View style={{ flexDirection: 'row', gap: 10 }}>
          <Stat style={{ flex: 1 }} icon="time" tone="warn" value={open} label={statusLabel('processing')} onPress={() => router.push('/requests')} />
          <Stat style={{ flex: 1 }} icon="checkmark-circle" tone="good" value={c.done || 0} label={statusLabel('done')} onPress={() => router.push('/requests')} />
        </View>
        {!data.linked ? <Notice tone="info" icon="link" title={t('app.not_linked_title')} text={t('app.not_linked')} /> : null}

        <H right={data.requests.length ? <Pressable onPress={() => router.push('/requests')}><T size={13} color={th.accent}>{t('app.see_all')}</T></Pressable> : undefined}>
          {t('app.recent')}</H>
        {data.requests.length ? data.requests.map(r => (
          <ListItem key={r.id} icon={TYPE_ICON[r.type]} overline={`${r.code} · ${dt(r.created_at)}`} title={r.subject}
            badges={<><Badge label={statusLabel(r.status)} tone={reqTone(r.status)} /><Badge label={typeLabel(r.type)} dot={false} /></>}
            onPress={() => router.push(`/request/${r.id}`)} />
        )) : <Empty icon="chatbubbles" text={t('req.empty')} />}

        {data.linked && data.tickets.length ? <>
          <H>{t('nav.tickets')}</H>
          <Card>{data.tickets.map((k, i) => (
            <View key={k.id} style={{ paddingVertical: 8, borderTopWidth: i ? 1 : 0, borderColor: th.border, gap: 4 }}>
              <T size={12} color={th.muted}>{k.ticket_no} · {dt(k.created_at)}</T>
              <T weight="600" numberOfLines={2}>{k.title}</T>
              <Badge label={t('tk.' + (k.status || 'open'))} tone={reqTone(k.status || 'open')} />
            </View>))}
          </Card>
        </> : null}
      </> : null}
    </Screen>
  );
}
