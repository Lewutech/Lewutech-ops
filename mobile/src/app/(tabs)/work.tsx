import { useState } from 'react';
import { View } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { useAuth } from '@/lib/auth';
import { useApi } from '@/lib/useApi';
import { dt, useTheme } from '@/lib/theme';
import { Badge, Btn, Empty, ListItem, Screen, SearchBar, Segmented, statusTone, T } from '@/components/ui';

type WO = { id: number; wo_code: string; status: string; status_label: string; customer_name: string; address: string;
  deadline: string | null; overdue: boolean; service_name: string; technician_name: string };

export default function Work() {
  const { me } = useAuth();
  const t = useTheme();
  const p = useLocalSearchParams<{ filter?: string }>();
  const [tab, setTab] = useState<'open' | 'overdue' | 'pending_allocation' | 'completed' | 'all'>(p.filter === 'overdue' ? 'overdue' : 'open');
  const [mine, setMine] = useState<'1' | '0'>(me?.role === 'technician' ? '1' : (me?.is_technician ? '1' : '0'));
  const [q, setQ] = useState('');
  const qs = new URLSearchParams();
  if (tab === 'overdue') qs.set('filter', 'overdue'); else if (tab !== 'all') qs.set('status', tab);
  if (mine === '1') qs.set('mine', '1');
  if (q.trim()) qs.set('q', q.trim());
  const { data, loading, error, reload } = useApi<WO[]>('/api/v1/workorders?' + qs.toString());
  return (
    <Screen refreshing={loading} onRefresh={reload}>
      {me?.can_create_tech_wo ? <Btn small kind="secondary" icon="add-circle-outline" title="Tạo WO kỹ thuật" onPress={() => router.push('/form/wo')} /> : null}
      <SearchBar value={q} onChangeText={setQ} placeholder="Mã WO, khách hàng, địa chỉ..." />
      <Segmented value={tab} onChange={setTab} options={[
        { value: 'open', label: 'Đang mở' }, { value: 'overdue', label: 'Quá hạn' }, { value: 'pending_allocation', label: 'Chờ điều chuyển' },
        { value: 'completed', label: 'Hoàn thành' }, { value: 'all', label: 'Tất cả' }]} />
      {me?.role !== 'technician' ? <Segmented value={mine} onChange={setMine} options={[{ value: '1', label: 'WO của tôi' }, { value: '0', label: 'Mọi WO' }]} /> : null}
      {data?.length ? <T size={12} color={t.muted}>{data.length} WO</T> : null}
      {!data || !data.length ? <Empty loading={loading && !data} error={error} onRetry={reload} text="Không có WO" icon="construct-outline" /> : (
        <View style={{ gap: 8 }}>
          {data.map(w => (
            <ListItem key={w.id} overline={w.wo_code} title={w.customer_name || '—'}
              badges={<>
                <Badge label={w.status_label} tone={statusTone(w.status)} />
                {w.overdue ? <Badge label="Quá hạn" tone="bad" icon="alarm-outline" /> : null}
              </>}
              info={[
                { icon: 'construct-outline', text: w.service_name },
                { icon: 'location-outline', text: w.address, lines: 2 },
                { icon: 'time-outline', text: w.deadline ? 'Hạn: ' + dt(w.deadline) : 'Chưa đặt hạn', color: w.overdue ? t.bad : undefined },
                { icon: 'person-outline', text: mine === '0' ? w.technician_name || 'Chưa giao KTV' : null },
              ]}
              onPress={() => router.push(`/wo/${w.id}`)} />
          ))}
        </View>
      )}
    </Screen>
  );
}
