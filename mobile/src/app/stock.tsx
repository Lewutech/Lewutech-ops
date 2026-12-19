import { useEffect, useState } from 'react';
import { router } from 'expo-router';
import { useApi } from '@/lib/useApi';
import { qty } from '@/lib/theme';
import { expectScan } from '@/lib/scan';
import { Empty, ListItem, Screen, SearchBar } from '@/components/ui';

export default function Stock() {
  const [q, setQ] = useState('');
  const [query, setQuery] = useState('');
  useEffect(() => { const h = setTimeout(() => setQuery(q), 400); return () => clearTimeout(h); }, [q]);
  const { data, loading, error, reload } = useApi<any[]>(`/api/v1/stock?q=${encodeURIComponent(query.trim())}`);
  return (
    <Screen refreshing={loading} onRefresh={reload}>
      <SearchBar value={q} onChangeText={setQ} placeholder="Mã / tên vật tư"
        onScan={() => { expectScan(code => setQ(code)); router.push('/scan'); }} />
      {!data ? <Empty loading={loading} error={error} onRetry={reload} />
        : !data.length ? <Empty text="Không có tồn kho phù hợp" />
        : data.map((r, i) => (
          <ListItem key={i} icon={r.kind === 'serial' ? 'barcode' : r.kind === 'cable' ? 'git-commit' : 'cube'}
            title={r.name} subtitle={`${r.code} · ${r.warehouse_name}`}
            meta={`${qty(r.qty)} ${r.kind === 'cable' ? 'm' : r.uom || ''}`} />
        ))}
    </Screen>
  );
}
