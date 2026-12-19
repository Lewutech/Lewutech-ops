import { useState } from 'react';
import { router } from 'expo-router';
import { View } from 'react-native';
import { useApi } from '@/lib/useApi';
import { Badge, Btn, Empty, H, ListItem, Screen, SearchBar } from '@/components/ui';
import { useAuth } from '@/lib/auth';

export default function Sales() {
  const { me } = useAuth();
  const [q, setQ] = useState('');
  const { data, loading, error, reload } = useApi<any[]>('/api/v1/customers?q=' + encodeURIComponent(q.trim()));
  return (
    <Screen refreshing={loading} onRefresh={reload}>
      {!me?.is_readonly ? (
        <View style={{ flexDirection: 'row', gap: 8 }}>
          <Btn small icon="person-add" title="Khách hàng" onPress={() => router.push('/form/customer')} style={{ flex: 1 }} />
          <Btn small icon="document-text" title="Báo giá" onPress={() => router.push('/form/quotation')} style={{ flex: 1 }} />
          <Btn small icon="clipboard" title="WO KD" onPress={() => router.push('/form/crm-wo')} style={{ flex: 1 }} />
        </View>) : null}
      <View style={{ gap: 8 }}>
        <ListItem icon="document-text" title="Báo giá" onPress={() => router.push('/list/quotations')} />
        <ListItem icon="ribbon" title="Hợp đồng" onPress={() => router.push('/list/contracts')} />
        <ListItem icon="clipboard" title="WO kinh doanh" onPress={() => router.push('/list/crm_wo')} />
        <ListItem icon="cash" title="Doanh thu" onPress={() => router.push('/revenue')} />
        <ListItem icon="stats-chart" title="Dashboard kinh doanh" onPress={() => router.push('/dashboard/sales')} />
      </View>
      <H>Khách hàng</H>
      <SearchBar value={q} onChangeText={setQ} placeholder="Tên, mã KH, MST..." />
      {!data || !data.length ? <Empty loading={loading && !data} error={error} onRetry={reload} text="Không tìm thấy khách hàng" /> : (
        <View style={{ gap: 8 }}>
          {data.map(c => (
            <ListItem key={c.id} title={c.name} subtitle={[c.code, c.phone].filter(Boolean).join(' · ')} meta={c.address || ''}
              right={<Badge label={c.status_label || ''} tone={c.status === 'lead' ? 'warn' : 'good'} />}
              onPress={() => router.push(`/customer/${c.id}`)} />
          ))}
        </View>
      )}
    </Screen>
  );
}
