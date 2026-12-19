import { useMemo, useState } from 'react';
import { router, Stack, useLocalSearchParams } from 'expo-router';
import { entity, Meta } from '@/lib/catalog';
import { useApi } from '@/lib/useApi';
import { Badge, Btn, Empty, ListItem, Screen, SearchBar, Segmented } from '@/components/ui';

const norm = (s: string) => s.normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/đ/g, 'd').replace(/Đ/g, 'D').toLowerCase();

export default function AdminList() {
  const { entity: key } = useLocalSearchParams<{ entity: string }>();
  const E = entity(key)!;
  const meta = useApi<Meta>('/api/v1/admin/meta', { refocus: false });
  const { data, loading, error, reload } = useApi<any[]>(`/api/v1/admin/${key}`);
  const [q, setQ] = useState('');
  const [show, setShow] = useState<'active' | 'all'>('active');
  const rows = useMemo(() => (data || []).filter(r => (show === 'all' || r.active === undefined || r.active === null || Number(r.active) === 1)
    && (!q.trim() || norm(JSON.stringify(r)).includes(norm(q.trim())))), [data, q, show]);
  const hasActive = (data || []).some(r => r.active !== undefined && r.active !== null);
  const canWrite = meta.data ? E.canWrite(meta.data) : false;
  const roleName = (id: string) => meta.data?.roles.find(r => r.id === id)?.name || id;
  return (
    <Screen refreshing={loading} onRefresh={reload}>
      <Stack.Screen options={{ title: E.title }} />
      {canWrite && E.create ? <Btn small icon="add-circle" title={'Thêm ' + E.title.toLowerCase()} onPress={() => router.push(`/admin/edit?entity=${key}`)} /> : null}
      <SearchBar value={q} onChangeText={setQ} placeholder="Tìm (không cần dấu)" />
      {hasActive ? <Segmented value={show} onChange={setShow} options={[{ value: 'active', label: 'Đang dùng' }, { value: 'all', label: 'Tất cả (gồm đã ngừng)' }]} /> : null}
      {!data ? <Empty loading={loading} error={error} onRetry={reload} />
        : !rows.length ? <Empty text="Không có dữ liệu" />
        : rows.map(r => {
          const inactive = r.active !== undefined && r.active !== null && Number(r.active) === 0;
          const sub = key === 'users' ? E.sub_of?.({ ...r, role: roleName(r.role) }) : E.sub_of?.(r);
          return <ListItem key={r.id} title={E.title_of(r)} subtitle={sub}
            right={inactive ? <Badge label="Đã ngừng" tone="bad" /> : undefined}
            onPress={canWrite && E.update ? () => router.push(`/admin/edit?entity=${key}&id=${r.id}`) : undefined} />;
        })}
      {!canWrite && meta.data ? <Empty text="Bạn chỉ có quyền xem danh mục này" /> : null}
    </Screen>
  );
}
