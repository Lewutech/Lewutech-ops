import { Linking, ScrollView, View } from 'react-native';
import { Stack, useLocalSearchParams, router } from 'expo-router';
import { openFile } from '@/lib/download';
import { useApi } from '@/lib/useApi';
import { useTheme } from '@/lib/theme';
import { Badge, Btn, Card, Empty, H, Row, Screen, statusTone, T } from '@/components/ui';
import { DocActions } from '@/components/doc-actions';

/** Xem nhanh mọi loại chứng từ — dùng chung API quick-view của web. */
export default function DocView() {
  const { type, id } = useLocalSearchParams<{ type: string; id: string }>();
  const t = useTheme();
  const { data, loading, error, reload } = useApi<any>(`/wms/api/quick-view/${type}/${id}`);
  if (!data) return <Screen><Empty loading={loading} error={error} onRetry={reload} /></Screen>;
  const heads: string[] = data.lines?.headers || [];
  const rows: any[][] = data.lines?.rows || [];
  return (
    <Screen refreshing={loading} onRefresh={reload}>
      <Stack.Screen options={{ title: data.title }} />
      <Card style={{ gap: 6 }}>
        <T size={12} color={t.muted}>{data.type_label}</T>
        <T size={18} weight="800" selectable>{data.title}</T>
        {data.subtitle && data.subtitle !== data.type_label ? <T color={t.text2}>{data.subtitle}</T> : null}
        {data.status_label ? <View style={{ flexDirection: 'row' }}><Badge label={data.status_label} tone={statusTone(data.status)} /></View> : null}
      </Card>
      <Card>{(data.fields || []).map(([k, v]: [string, any], i: number) => <Row key={i} label={k} value={String(v)} />)}</Card>
      <DocActions type={type} id={id} status={data.status} reload={reload} />
      {type === 'wo' ? <Btn icon="construct" title="Mở WO để thao tác" onPress={() => router.push(`/wo/${id}`)} /> : null}
      {rows.length ? (<>
        <H sub={`${rows.length} dòng`}>Chi tiết</H>
        {rows.map((r, i) => (
          <Card key={i} style={{ gap: 2, padding: 10 }}>
            <T weight="700">{String(r[0] ?? '')}</T>
            {r.slice(1).map((v, j) => (v === '' || v == null ? null :
              <View key={j} style={{ flexDirection: 'row', justifyContent: 'space-between', gap: 8 }}>
                <T size={12} color={t.muted}>{heads[j + 1]}</T><T size={13} style={{ flexShrink: 1, textAlign: 'right' }}>{String(v)}</T>
              </View>))}
          </Card>
        ))}
      </>) : null}
      {(data.links || []).filter((l: any) => /export|\.docx|\.xlsx|\/print|\/files\//.test(l.href)).map((l: any, i: number) =>
        <Btn key={i} kind="ghost" icon="download" title={l.label.replace(/^⬇\s*/, '')} onPress={() => openFile(l.href)} />)}
    </Screen>
  );
}
