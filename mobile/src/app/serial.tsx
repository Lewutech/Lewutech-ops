import { useState } from 'react';
import { View } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { useApi } from '@/lib/useApi';
import { dt, useTheme } from '@/lib/theme';
import { expectScan } from '@/lib/scan';
import { Badge, Card, Empty, Row, Screen, SearchBar, statusTone, T } from '@/components/ui';

export default function SerialLookup() {
  const p = useLocalSearchParams<{ q?: string }>();
  const t = useTheme();
  const [q, setQ] = useState(p.q || '');
  const [query, setQuery] = useState(p.q || '');
  const { data, loading, error, reload } = useApi<any[]>(query.trim().length >= 3 ? `/api/v1/serial?q=${encodeURIComponent(query.trim())}` : null);
  return (
    <Screen>
      <SearchBar value={q} onChangeText={v => { setQ(v); if (v.trim().length >= 3 || !v) setQuery(v); }} placeholder="Nhập serial / MAC (≥ 3 ký tự)"
        onScan={() => { expectScan(code => { setQ(code); setQuery(code); }); router.push('/scan'); }} />
      {query.trim().length < 3 ? <Empty text="Quét mã hoặc gõ serial để tra cứu vị trí, trạng thái và lịch sử luân chuyển" />
        : !data ? <Empty loading={loading} error={error} onRetry={reload} />
        : !data.length ? <Empty text="Không tìm thấy serial" />
        : data.map(it => (
          <Card key={it.id} style={{ gap: 4 }}>
            <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' }}>
              <T weight="800" mono selectable>{it.serial}</T>
              <Badge label={it.status_label} tone={statusTone(it.status)} />
            </View>
            <T color={t.text2}>{it.product_code} — {it.product_name}</T>
            {it.location ? <T weight="600" color={t.accent}>Vị trí: {it.location}</T> : null}
            <Row label="Kho hiện tại" value={it.warehouse_name} />
            <Row label="KTV / người giữ" value={it.owner_name} />
            <Row label="Khách hàng" value={it.customer_name} />
            <Row label="WO" value={it.wo_no} />
            <Row label="Hợp đồng" value={it.contract_id} />
            <Row label="MAC" value={it.mac} mono />
            <Row label="Thuê bao" value={it.subscriber_id} />
            <Row label="Lô" value={it.lot_no} />
            <Row label="Bảo hành đến" value={it.warranty_until ? dt(it.warranty_until).slice(0, 10) : undefined} />
            {it.history?.length ? <T weight="700" style={{ marginTop: 6 }}>Lịch sử luân chuyển</T> : null}
            {it.history?.map((h: any) => (
              <Card key={h.id} onPress={() => router.push(`/doc/movement/${h.id}`)} style={{ padding: 8, gap: 2 }}>
                <T size={13} weight="700">{h.doc_no} · {dt(h.created_at)}</T>
                <T size={12} color={t.muted}>{[h.from_wh, h.to_wh].filter(Boolean).join(' → ')}{h.ref_doc ? ' · ' + h.ref_doc : ''}</T>
              </Card>
            ))}
          </Card>
        ))}
    </Screen>
  );
}
