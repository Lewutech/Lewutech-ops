import { useEffect, useState } from 'react';
import { Alert, Linking, Pressable, View } from 'react-native';
import { useLocalSearchParams, useNavigation } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { absUrl, api } from '@/lib/api';
import { useI18n } from '@/lib/i18n';
import { dt, useTheme } from '@/lib/theme';
import { reqTone, useApi } from '@/lib/useApi';
import { Badge, Btn, Card, Empty, Field, Notice, Row, Screen, T } from '@/components/ui';

export default function RequestView() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const nav = useNavigation();
  const { t, typeLabel, statusLabel } = useI18n();
  const th = useTheme();
  const { data, loading, error, reload, setData } = useApi<{ item: any; ticket: any }>(`/requests/${id}`);
  const [stars, setStars] = useState(0);
  const [comment, setComment] = useState('');
  const [busy, setBusy] = useState(false);
  const r = data?.item;
  useEffect(() => { if (r) nav.setOptions({ title: r.code }); }, [r?.code, nav]);

  if (!r) return <Screen><Empty loading={loading} error={error} onRetry={reload} retryLabel={t('app.retry')} /></Screen>;
  const canRate = (r.status === 'done' || r.status === 'rejected') && !r.rating;

  async function rate() {
    setBusy(true);
    try {
      const x = await api<{ item: any }>(`/requests/${id}/rating`, { body: { rating: stars, comment } });
      setData(d => d ? { ...d, item: x.item } : d);
      Alert.alert('', t('app.rated'));
    } catch (e: any) { Alert.alert('', e.message); }
    finally { setBusy(false); }
  }

  return (
    <Screen refreshing={loading} onRefresh={reload}>
      <Card>
        <View style={{ flexDirection: 'row', gap: 6, flexWrap: 'wrap', marginBottom: 8 }}>
          <Badge label={statusLabel(r.status)} tone={reqTone(r.status)} />
          <Badge label={typeLabel(r.type)} dot={false} />
        </View>
        <T size={17} weight="700" selectable>{r.subject}</T>
        <T color={th.text2} style={{ marginTop: 8 }} selectable>{r.content}</T>
        <View style={{ marginTop: 8 }}>
          <Row label={t('req.code')} value={r.code} mono />
          <Row label={t('req.date')} value={dt(r.created_at, true)} />
          <Row label={t('req.service')} value={r.service || undefined} />
          <Row label={t('req.site')} value={r.site_address || undefined} />
          {data?.ticket ? <Row label={t('app.processing_ticket')} value={`${data.ticket.ticket_no} · ${t('tk.' + (data.ticket.status || 'open'))}`} mono /> : null}
        </View>
        {r.attachment_url ? <Btn small kind="ghost" icon="attach" title={r.attachment_name || t('app.open_attachment')} style={{ marginTop: 10 }}
          onPress={() => Linking.openURL(absUrl(r.attachment_url))} /> : null}
      </Card>

      {data?.ticket ? <Notice tone="info" icon="construct" title={t('app.ticket_linked')} text={data.ticket.ticket_no} /> : null}

      {r.staff_reply ? (
        <Card title={t('req.reply')} icon="chatbubble-ellipses" subtitle={r.replied_at ? dt(r.replied_at, true) : undefined}>
          <T selectable style={{ marginTop: 4 }}>{r.staff_reply}</T>
        </Card>
      ) : null}

      {r.rating ? (
        <Card title={t('rating.title')} icon="star">
          <T size={20} color={th.warn}>{'★'.repeat(r.rating)}<T size={20} color={th.border2}>{'★'.repeat(5 - r.rating)}</T></T>
          {r.rating_comment ? <T color={th.text2} style={{ marginTop: 4 }}>{r.rating_comment}</T> : null}
        </Card>
      ) : canRate ? (
        <Card title={t('rating.title')} icon="star">
          <View style={{ flexDirection: 'row', gap: 8, justifyContent: 'center', marginVertical: 8 }}>
            {[1, 2, 3, 4, 5].map(n => (
              <Pressable key={n} onPress={() => setStars(n)} hitSlop={6} accessibilityLabel={`${n}/5`}>
                <Ionicons name={n <= stars ? 'star' : 'star-outline'} size={34} color={n <= stars ? th.warn : th.dim} />
              </Pressable>))}
          </View>
          <Field placeholder={t('app.rating_comment')} value={comment} onChangeText={setComment} multiline style={{ minHeight: 60 }} />
          <Btn title={t('app.rate_send')} onPress={rate} loading={busy} disabled={!stars} style={{ marginTop: 10 }} />
        </Card>
      ) : null}
    </Screen>
  );
}
