import { useState } from 'react';
import { Alert, TextInput, View } from 'react-native';
import { router } from 'expo-router';
import { api } from '@/lib/api';
import { useApi } from '@/lib/useApi';
import { dt, useTheme, vnd } from '@/lib/theme';
import { Btn, Card, Empty, Screen, T } from '@/components/ui';

type Act = { method: string; url: string; body: Record<string, any>; label?: string; need_reason?: boolean };
type Item = { type: string; type_label: string; id: number; code: string; subtitle?: string; amount?: number; created_at?: string;
  approve: Act; reject?: Act; approve_label?: string };

export default function Approvals() {
  const t = useTheme();
  const { data, loading, error, reload } = useApi<Item[]>('/api/v1/approvals');
  const [busy, setBusy] = useState<string>('');
  const [reasons, setReasons] = useState<Record<string, string>>({});

  async function run(it: Item, act: Act, kind: 'ok' | 'no') {
    const key = it.type + it.id;
    const body = { ...act.body };
    if (act.need_reason) {
      if (!reasons[key]?.trim()) { Alert.alert('Nhập lý do', 'Vui lòng nhập lý do trước khi từ chối.'); return; }
      body.reason = reasons[key].trim();
    }
    setBusy(key + kind);
    try {
      await api(act.url, { method: act.method, body });
      reload();
    } catch (e: any) { Alert.alert('Không thực hiện được', e.message); }
    finally { setBusy(''); }
  }
  function confirm(it: Item, act: Act, kind: 'ok' | 'no') {
    const label = kind === 'ok' ? (it.approve_label || 'Duyệt') : (act.label || 'Từ chối');
    Alert.alert(`${label} ${it.code}?`, it.subtitle || '', [{ text: 'Hủy', style: 'cancel' }, { text: label, style: kind === 'no' ? 'destructive' : 'default', onPress: () => run(it, act, kind) }]);
  }
  return (
    <Screen refreshing={loading} onRefresh={reload}>
      {!data || !data.length ? <Empty loading={loading && !data} error={error} onRetry={reload} text="Không có việc nào chờ duyệt" icon="checkmark-done-circle-outline" /> : data.map(it => {
        const key = it.type + it.id;
        return (
          <Card key={key} style={{ gap: 8 }}>
            <View style={{ flexDirection: 'row', justifyContent: 'space-between', gap: 8 }}>
              <T size={12} color={t.muted} weight="700">{it.type_label.toUpperCase()}</T>
              <T size={12} color={t.muted}>{dt(it.created_at)}</T>
            </View>
            <T size={16} weight="800" mono>{it.code}</T>
            {it.subtitle ? <T color={t.text2}>{it.subtitle}</T> : null}
            {it.amount ? <T weight="700">{vnd(it.amount)} đ</T> : null}
            {it.reject?.need_reason ? (
              <TextInput placeholder="Lý do từ chối (bắt buộc khi từ chối)" placeholderTextColor={t.muted} value={reasons[key] || ''}
                onChangeText={s => setReasons({ ...reasons, [key]: s })}
                style={{ borderWidth: 1, borderColor: t.border, borderRadius: 8, padding: 10, color: t.text, backgroundColor: t.surface2 }} />
            ) : null}
            <View style={{ flexDirection: 'row', gap: 8, flexWrap: 'wrap' }}>
              <Btn small title="Xem" kind="ghost" icon="eye" onPress={() => router.push(`/doc/${it.type}/${it.id}`)} />
              <Btn small title={it.approve_label || 'Duyệt'} kind="success" icon="checkmark" loading={busy === key + 'ok'} onPress={() => confirm(it, it.approve, 'ok')} style={{ flex: 1 }} />
              {it.reject ? <Btn small title={it.reject.label || 'Từ chối'} kind="danger" icon="close" loading={busy === key + 'no'} onPress={() => confirm(it, it.reject!, 'no')} style={{ flex: 1 }} /> : null}
            </View>
          </Card>
        );
      })}
    </Screen>
  );
}
