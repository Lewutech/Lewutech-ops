import { useMemo, useState } from 'react';
import { View } from 'react-native';
import { router } from 'expo-router';
import { useI18n } from '@/lib/i18n';
import { dt } from '@/lib/theme';
import { reqTone, TYPE_ICON, useApi } from '@/lib/useApi';
import { Badge, Btn, Empty, ListItem, Screen, Segmented } from '@/components/ui';

export default function Requests() {
  const { t, typeLabel, statusLabel } = useI18n();
  const [st, setSt] = useState<string>('');
  const { data, loading, error, reload } = useApi<{ items: any[] }>('/requests');
  const items = useMemo(() => (data?.items || []).filter(r => !st || r.status === st), [data, st]);
  return (
    <Screen refreshing={loading && !!data} onRefresh={reload}>
      <Btn icon="add-circle" title={t('req.new')} onPress={() => router.push('/request/new')} />
      <Segmented value={st} onChange={setSt} options={[{ value: '', label: t('app.all') },
        ...['new', 'processing', 'done', 'rejected'].map(s => ({ value: s, label: statusLabel(s) }))]} />
      {!data ? <Empty loading={loading} error={error} onRetry={reload} retryLabel={t('app.retry')} /> :
        items.length ? <View style={{ gap: 10 }}>{items.map(r => (
          <ListItem key={r.id} icon={TYPE_ICON[r.type]} overline={`${r.code} · ${dt(r.created_at)}`} title={r.subject}
            subtitle={r.staff_reply ? '↳ ' + r.staff_reply : undefined}
            badges={<><Badge label={statusLabel(r.status)} tone={reqTone(r.status)} /><Badge label={typeLabel(r.type)} dot={false} />
              {r.rating ? <Badge label={'★'.repeat(r.rating)} tone="warn" dot={false} /> : null}</>}
            onPress={() => router.push(`/request/${r.id}`)} />))}</View>
        : <Empty icon="chatbubbles" text={t('req.empty')} />}
    </Screen>
  );
}
