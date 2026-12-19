import { useEffect, useState } from 'react';
import { View } from 'react-native';
import { api } from '@/lib/api';
import { dt, useTheme } from '@/lib/theme';
import { Btn, Card, Empty, Screen, SearchBar, T } from '@/components/ui';

export default function AuditLog() {
  const t = useTheme();
  const [q, setQ] = useState('');
  const [rows, setRows] = useState<any[] | null>(null);
  const [page, setPage] = useState(1);
  const [more, setMore] = useState(true);
  const [err, setErr] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  async function load(p: number, query: string, reset: boolean) {
    setLoading(true); setErr(null);
    try {
      const r: any = await api(`/api/v1/admin/audit-log?page=${p}&q=${encodeURIComponent(query)}`);
      setRows(prev => reset || !prev ? r.data : [...prev, ...r.data]); setMore(r.data.length === 50); setPage(p);
    } catch (e: any) { setErr(e.message); }
    finally { setLoading(false); }
  }
  useEffect(() => { const h = setTimeout(() => load(1, q.trim(), true), 400); return () => clearTimeout(h); }, [q]);
  return (
    <Screen refreshing={loading && page === 1} onRefresh={() => load(1, q.trim(), true)}>
      <SearchBar value={q} onChangeText={setQ} placeholder="Hành động / người dùng" />
      {!rows ? <Empty loading={loading} error={err} /> : !rows.length ? <Empty text="Không có nhật ký" /> : rows.map(r => (
        <Card key={r.id} style={{ padding: 10, gap: 2 }}>
          <View style={{ flexDirection: 'row', justifyContent: 'space-between', gap: 8 }}>
            <T weight="700" style={{ flex: 1 }}>{r.full_name || r.username}</T><T size={12} color={t.muted}>{dt(r.created_at)}</T>
          </View>
          <T size={13}>{r.action}</T>
          {r.table_name ? <T size={11} color={t.muted}>{r.table_name}{r.record_id ? ' #' + r.record_id : ''}{r.ip_address ? ' · ' + r.ip_address : ''}</T> : null}
        </Card>
      ))}
      {rows && more ? <Btn kind="ghost" title="Xem thêm" loading={loading} onPress={() => load(page + 1, q.trim(), false)} /> : null}
    </Screen>
  );
}
