import { View } from 'react-native';
import { useI18n } from '@/lib/i18n';
import { dt, vnd, useTheme } from '@/lib/theme';
import { reqTone, useApi } from '@/lib/useApi';
import { Badge, Card, Empty, H, InfoLine, Notice, Screen, T } from '@/components/ui';

/** Hợp đồng & ticket hỗ trợ kỹ thuật — chỉ có khi tài khoản đã liên kết với hồ sơ khách hàng. */
export default function Services() {
  const { t } = useI18n();
  const th = useTheme();
  const ct = useApi<{ items: any[]; linked: boolean }>('/contracts');
  const tk = useApi<{ items: any[]; linked: boolean }>('/tickets');
  const reload = () => { ct.reload(); tk.reload(); };
  if (!ct.data) return <Screen><Empty loading={ct.loading} error={ct.error} onRetry={reload} retryLabel={t('app.retry')} /></Screen>;
  if (!ct.data.linked) return <Screen onRefresh={reload}><Notice tone="info" icon="link" title={t('app.not_linked_title')} text={t('app.not_linked')} /></Screen>;
  return (
    <Screen refreshing={ct.loading || tk.loading} onRefresh={reload}>
      <H icon="document-text">{t('nav.contracts')}</H>
      {ct.data.items.length ? ct.data.items.map(c => (
        <Card key={c.id}>
          <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
            <T weight="700" style={{ flex: 1 }} selectable>{c.contract_no}</T>
            <Badge label={t('ct.' + c.status, c.status)} tone={reqTone(c.status)} />
          </View>
          <View style={{ gap: 4, marginTop: 8 }}>
            <InfoLine icon="calendar" text={`${dt(c.start_date)} → ${dt(c.end_date)}`} />
            {c.total_value ? <InfoLine icon="cash" text={`${t('app.value')}: ${vnd(c.total_value)} đ`} /> : null}
          </View>
        </Card>)) : <Empty icon="document-text" text={t('app.no_contracts')} />}

      <H icon="construct">{t('nav.tickets')}</H>
      {tk.data?.items.length ? tk.data.items.map(k => (
        <Card key={k.id}>
          <T size={12} color={th.muted}>{k.ticket_no} · {dt(k.created_at, true)}</T>
          <T weight="600" style={{ marginVertical: 4 }}>{k.title}</T>
          <View style={{ flexDirection: 'row', gap: 6, flexWrap: 'wrap' }}>
            <Badge label={t('tk.' + (k.status || 'open'))} tone={reqTone(k.status || 'open')} />
            {k.resolved_at ? <Badge label={`${t('app.resolved')}: ${dt(k.resolved_at)}`} dot={false} /> : null}
          </View>
        </Card>)) : <Empty icon="construct" text={t('app.no_tickets')} loading={tk.loading && !tk.data} />}
    </Screen>
  );
}
