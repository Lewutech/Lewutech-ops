import { Linking, View } from 'react-native';
import { router, Stack, useLocalSearchParams } from 'expo-router';
import { useApi } from '@/lib/useApi';
import { dt, useTheme, vnd } from '@/lib/theme';
import { Btn, Card, Empty, H, ListItem, Row, Screen, T } from '@/components/ui';

export default function Customer() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const t = useTheme();
  const { data, loading, error, reload } = useApi<any>(`/api/v1/customers/${id}`);
  if (!data) return <Screen><Empty loading={loading} error={error} onRetry={reload} /></Screen>;
  const cu = data.customer;
  return (
    <Screen refreshing={loading} onRefresh={reload}>
      <Stack.Screen options={{ title: cu.short_name || cu.name }} />
      <Card style={{ gap: 4 }}>
        <T size={17} weight="800">{cu.name}</T>
        <Row label="Mã KH" value={cu.code} mono />
        <Row label="MST" value={cu.tax_code} mono />
        <Row label="Địa chỉ" value={cu.address} />
        <Row label="Sales phụ trách" value={cu.sales_name} />
      </Card>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        <Btn small kind="ghost" icon="create" title="Sửa KH" onPress={() => router.push(`/form/customer?id=${id}`)} />
        <Btn small kind="ghost" icon="ribbon" title="Hợp đồng" onPress={() => router.push(`/form/contract?customer_id=${id}`)} />
        <Btn small kind="ghost" icon="document-text" title="Báo giá" onPress={() => router.push(`/form/quotation?customer_id=${id}&customer_name=${encodeURIComponent(cu.name)}`)} />
        <Btn small kind="ghost" icon="clipboard" title="WO KD" onPress={() => router.push(`/form/crm-wo?customer_id=${id}&customer_name=${encodeURIComponent(cu.name)}`)} />
        <Btn small kind="ghost" icon="headset" title="Ticket" onPress={() => router.push(`/form/ticket?customer_id=${id}&customer_name=${encodeURIComponent(cu.name)}`)} />
        <Btn small kind="ghost" icon="person-add" title="Liên hệ" onPress={() => router.push(`/form/contact?customer_id=${id}`)} />
        <Btn small kind="ghost" icon="location" title="Điểm lắp đặt" onPress={() => router.push(`/form/contact?customer_id=${id}&kind=site`)} />
      </View>
      {data.contacts?.length ? (<>
        <H>Liên hệ</H>
        {data.contacts.map((c: any) => (
          <Card key={c.id} onPress={() => router.push(`/form/contact?customer_id=${id}&id=${c.id}&data=${encodeURIComponent(JSON.stringify(c))}`)} style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}>
            <View style={{ flex: 1 }}>
              <T weight="700">{c.name || c.full_name}{c.is_primary ? ' · Liên hệ chính' : ''}</T>
              <T size={12} color={t.muted}>{[c.title || c.position, c.email].filter(Boolean).join(' · ')}</T>
            </View>
            {c.phone ? <Btn small kind="ghost" icon="call" title={c.phone} onPress={() => Linking.openURL('tel:' + c.phone)} /> : null}
          </Card>
        ))}
      </>) : null}
      {data.sites?.length ? (<>
        <H>Địa điểm</H>
        {data.sites.map((s: any) => (
          <ListItem key={s.id} icon="location" title={s.site_name || s.name || s.address} subtitle={[s.address, s.district, s.province].filter(Boolean).join(', ')}
            meta={[s.site_code, s.contact_name, s.contact_phone].filter(Boolean).join(' · ')}
            right={s.address ? <Btn small kind="ghost" icon="navigate" title="" onPress={() => Linking.openURL('https://www.google.com/maps/search/?api=1&query=' + encodeURIComponent(s.address))} /> : undefined}
            onPress={() => router.push(`/form/contact?customer_id=${id}&kind=site&id=${s.id}&data=${encodeURIComponent(JSON.stringify(s))}`)} />
        ))}
      </>) : null}
      <H>Báo giá ({data.quotations.length})</H>
      {data.quotations.length ? data.quotations.map((q: any) => (
        <ListItem key={q.id} title={q.code} subtitle={`${q.status_label} · ${dt(q.created_at)}`} meta={vnd(q.grand_total)} onPress={() => router.push(`/doc/quotation/${q.id}`)} />
      )) : <T color={t.muted}>Chưa có</T>}
      <H>Hợp đồng ({data.contracts.length})</H>
      {data.contracts.length ? data.contracts.map((c: any) => (
        <ListItem key={c.id} title={c.contract_no} subtitle={`${c.status_label}${c.end_date ? ' · hết hạn ' + dt(c.end_date).slice(0, 10) : ''}`} meta={vnd(c.total_value)} onPress={() => router.push(`/contract/${c.id}`)} />
      )) : <T color={t.muted}>Chưa có</T>}
      <H>WO kinh doanh ({data.work_orders.length})</H>
      {data.work_orders.length ? data.work_orders.map((w: any) => (
        <ListItem key={w.id} title={w.wo_code} subtitle={`${w.status_label} · ${w.service_type || ''}`} onPress={() => router.push(`/doc/crm_wo/${w.id}`)} />
      )) : <T color={t.muted}>Chưa có</T>}
    </Screen>
  );
}
