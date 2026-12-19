import { useState } from 'react';
import { Alert, Platform, View } from 'react-native';
import { router } from 'expo-router';
import { api } from '@/lib/api';
import { useApi } from '@/lib/useApi';
import { dt, useTheme } from '@/lib/theme';
import { Btn, Card, Empty, Screen, T } from '@/components/ui';

export default function Transfers() {
  const t = useTheme();
  const { data, loading, error, reload } = useApi<any[]>('/api/v1/movements?incoming=1');
  const [busy, setBusy] = useState('');

  async function run(id: number, action: 'accept' | 'reject', body: any = {}) {
    setBusy(action + id);
    try { const r: any = await api(`/wms/api/movements/${id}/${action}`, { body }); Alert.alert(r.message || (action === 'accept' ? 'Đã nhận hàng' : 'Đã từ chối phiếu')); reload(); }
    catch (e: any) { Alert.alert('Không thực hiện được', e.message); }
    finally { setBusy(''); }
  }
  function reject(id: number, doc: string) {
    Platform.OS === 'ios' ? Alert.prompt('Từ chối ' + doc, 'Lý do từ chối (hàng sẽ hoàn về kho nguồn)', reason => run(id, 'reject', { reason }))
      : Alert.alert('Từ chối ' + doc + '?', 'Hàng sẽ hoàn về kho nguồn.', [{ text: 'Hủy', style: 'cancel' }, { text: 'Từ chối', style: 'destructive', onPress: () => run(id, 'reject', { reason: 'Từ chối trên app' }) }]);
  }

  return (
    <Screen refreshing={loading} onRefresh={reload}>
      <T color={t.text2}>Phiếu điều chuyển/xuất đang trên đường đến kho của bạn. Kiểm đếm hàng rồi bấm Nhận để cộng tồn.</T>
      {!data ? <Empty loading={loading} error={error} onRetry={reload} />
        : !data.length ? <Empty text="Không có phiếu nào chờ nhận" />
        : data.map(m => (
          <Card key={m.id} style={{ gap: 6 }}>
            <View style={{ flexDirection: 'row', justifyContent: 'space-between' }}>
              <T weight="800">{m.doc_no}</T><T size={12} color={t.muted}>{dt(m.created_at)}</T>
            </View>
            <T color={t.text2}>{m.type_label} · {m.from_wh || '—'} → {m.to_wh || '—'}</T>
            <T size={12} color={t.muted}>{m.line_count} dòng hàng{m.creator ? ' · lập bởi ' + m.creator : ''}{m.ref_doc ? ' · ' + m.ref_doc : ''}</T>
            <View style={{ flexDirection: 'row', gap: 8, marginTop: 4 }}>
              <Btn small kind="ghost" title="Xem" icon="eye" onPress={() => router.push(`/doc/movement/${m.id}`)} style={{ flex: 1 }} />
              <Btn small kind="danger" title="Từ chối" loading={busy === 'reject' + m.id} onPress={() => reject(m.id, m.doc_no)} style={{ flex: 1 }} />
              <Btn small kind="success" title="Nhận" icon="checkmark" loading={busy === 'accept' + m.id}
                onPress={() => Alert.alert('Xác nhận đã nhận đủ hàng?', m.doc_no, [{ text: 'Hủy', style: 'cancel' }, { text: 'Nhận hàng', onPress: () => run(m.id, 'accept') }])} style={{ flex: 1 }} />
            </View>
          </Card>
        ))}
    </Screen>
  );
}
