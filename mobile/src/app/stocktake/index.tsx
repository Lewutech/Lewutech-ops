import { useState } from 'react';
import { Alert, View } from 'react-native';
import { router, Stack } from 'expo-router';
import { api } from '@/lib/api';
import { useApi } from '@/lib/useApi';
import { dt, useTheme } from '@/lib/theme';
import { Badge, Btn, Card, Empty, Field, H, ListItem, Screen, Segmented, T } from '@/components/ui';
import { Opt, Picker } from '@/components/form';

const TONE: Record<string, any> = { counting: 'warn', reviewing: 'accent', approved: 'good', cancelled: 'neutral' };

export default function StocktakeList() {
  const t = useTheme();
  const [status, setStatus] = useState('');
  const { data, loading, error, reload } = useApi<any[]>(`/wms/api/stocktakes?status=${status}`);
  const { data: whs } = useApi<any>('/wms/api/stocktakes/warehouses');
  const [creating, setCreating] = useState(false);
  const [wh, setWh] = useState<Opt | null>(null);
  const [notes, setNotes] = useState('');
  const [busy, setBusy] = useState(false);
  const meta: any = whs as any;

  async function create() {
    if (!wh) return Alert.alert('Chọn kho cần kiểm kê');
    setBusy(true);
    try {
      const r: any = await api('/wms/api/stocktakes', { body: { warehouse_id: wh.id, notes } });
      setCreating(false); setNotes('');
      router.push(`/stocktake/${r.id}`);
    } catch (e: any) { Alert.alert('Không lập được phiếu', e.message); }
    finally { setBusy(false); }
  }

  return (
    <Screen refreshing={loading} onRefresh={reload}>
      <Stack.Screen options={{ title: 'Kiểm kê kho' }} />
      <T size={13} color={t.text2}>Lập phiếu → đếm / quét serial → gửi duyệt → Admin/BGĐ duyệt thì hệ thống tự lập phiếu điều chỉnh ADJ và cập nhật tồn.</T>
      {creating ? (
        <Card style={{ gap: 10 }}>
          <H>Lập phiếu kiểm kê</H>
          <Picker label="Kho kiểm kê" required value={wh} onChange={setWh} options={(meta?.data || []) as Opt[]} placeholder="Chọn kho" />
          <Field label="Ghi chú" value={notes} onChangeText={setNotes} placeholder="VD: Kiểm kê cuối tháng" />
          <T size={12} color={t.warn}>Hệ thống chốt số sổ sách ngay khi lập phiếu. Hạn chế nhập/xuất kho này cho đến khi đếm xong.</T>
          <View style={{ flexDirection: 'row', gap: 8 }}>
            <Btn kind="ghost" title="Hủy" onPress={() => setCreating(false)} style={{ flex: 1 }} />
            <Btn title="Lập phiếu" loading={busy} onPress={create} style={{ flex: 1 }} />
          </View>
        </Card>
      ) : meta?.can_edit ? <Btn small icon="add-circle" title="Lập phiếu kiểm kê" onPress={() => setCreating(true)} /> : null}
      <Segmented value={status} onChange={setStatus} options={[{ value: '', label: 'Tất cả' }, { value: 'counting', label: 'Đang đếm' }, { value: 'reviewing', label: 'Chờ duyệt' }, { value: 'approved', label: 'Đã duyệt' }]} />
      {!data ? <Empty loading={loading} error={error} onRetry={reload} />
        : !data.length ? <Empty text="Chưa có phiếu kiểm kê" />
        : data.map(s => (
          <ListItem key={s.id} title={s.st_no} subtitle={`${s.warehouse_name} · ${s.scope}`} meta={`${dt(s.created_at)} · ${s.creator_name || ''} · ${s.line_count} dòng`}
            right={<Badge label={s.status_label} tone={TONE[s.status] || 'neutral'} />} onPress={() => router.push(`/stocktake/${s.id}`)} />
        ))}
    </Screen>
  );
}
