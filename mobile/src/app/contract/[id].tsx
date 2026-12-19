import { useState } from 'react';
import { Alert, Switch, View } from 'react-native';
import { router, Stack, useLocalSearchParams } from 'expo-router';
import * as DocumentPicker from 'expo-document-picker';
import { api, upload } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { openFile } from '@/lib/download';
import { useApi } from '@/lib/useApi';
import { useTheme, vnd } from '@/lib/theme';
import { Badge, Btn, Card, Empty, Field, H, ListItem, Row, Screen, statusTone, T } from '@/components/ui';
import { Chips, NumField } from '@/components/form';

const ST: Record<string, string> = { draft: 'Nháp', pending_approval: 'Chờ duyệt', approved: 'Đã duyệt', active: 'Đã ký / hiệu lực', expired: 'Hết hạn', terminated: 'Chấm dứt', cancelled: 'Đã hủy' };

/** Hợp đồng: trạng thái, xuất Word theo mẫu (viễn thông), file tự soạn, phụ lục. */
export default function ContractScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const t = useTheme();
  const { me } = useAuth();
  const { data, loading, error, reload } = useApi<any>(`/api/v1/contracts/${id}/files`);
  const [busy, setBusy] = useState('');
  const [addNo, setAddNo] = useState('');
  const [rnMonths, setRnMonths] = useState('12');
  const [rnNotes, setRnNotes] = useState('');
  const [showRenew, setShowRenew] = useState(false);
  const [rnAdd, setRnAdd] = useState(false);
  if (!data?.contract) return <Screen><Empty loading={loading} error={error} onRetry={reload} /></Screen>;
  const c = data.contract; const telecom = data.kind === 'telecom';
  const ro = me?.is_readonly;
  const addenda: any[] = data.addenda || [];
  const bundledPl = addenda.find(a => a.bundled);
  const isBundled = !!c.bundled;
  async function run(key: string, fn: () => Promise<any>, ok?: string) {
    setBusy(key);
    try { await fn(); if (ok) Alert.alert(ok); reload(); }
    catch (e: any) { Alert.alert('Không thực hiện được', e.message); }
    finally { setBusy(''); }
  }
  const status = (s: string, label: string, kind: any = 'primary') => (
    <Btn key={s} kind={kind} title={label} loading={busy === s} onPress={() => run(s, () => api(`/crm/api/contracts/${id}/status`, { method: 'PUT', body: { status: s } }), 'Đã cập nhật: ' + (ST[s] || s))} />);
  async function pickUpload() {
    const r = await DocumentPicker.getDocumentAsync({ type: ['application/pdf', 'application/msword', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document', 'image/*'], copyToCacheDirectory: true });
    if (r.canceled || !r.assets?.length) return;
    const a = r.assets[0];
    run('up', () => upload(`/crm/api/contracts/${id}/files`, { uri: a.uri, name: a.name, type: a.mimeType || 'application/octet-stream' }), 'Đã tải lên');
  }
  return (
    <Screen refreshing={loading} onRefresh={reload}>
      <Stack.Screen options={{ title: c.contract_no }} />
      <Card style={{ gap: 6 }}>
        <View style={{ flexDirection: 'row', gap: 6, flexWrap: 'wrap' }}>
          <Badge label={ST[c.status] || c.status} tone={statusTone(c.status)} />
          <Badge label={telecom ? 'Dịch vụ viễn thông – xuất mẫu' : 'Dịch vụ khác – HĐ tự soạn'} tone={telecom ? 'accent' : 'warn'} />
          {c.parent_contract_id ? <Badge label={'Phụ lục ' + (c.addendum_no || '') + (c.parent_no ? ' của ' + c.parent_no : '') + (isBundled ? ' · kèm HĐ' : '')} /> : null}
        </View>
        <T size={17} weight="800">{c.customer_name}</T>
        <Row label="Giá trị" value={vnd(c.total_value) + ' đ'} />
        <Row label="Ngày ký" value={c.signed_date} />
        <Row label="Hiệu lực" value={[c.start_date, c.end_date].filter(Boolean).join(' → ')} />
        <Row label="Chu kỳ TT" value={c.payment_cycle} />
      </Card>
      <Btn kind="ghost" icon="eye" title="Xem chi tiết & bảng giá" onPress={() => router.push(`/doc/contract/${id}`)} />
      {isBundled ? (
        <Card style={{ gap: 4 }}>
          <T weight="700">Phụ lục kèm hợp đồng {c.parent_no || ''}</T>
          <T size={12} color={t.muted}>Trình duyệt, duyệt và xác nhận đã ký cùng hợp đồng gốc.</T>
          <Btn small kind="ghost" title="Mở hợp đồng gốc" onPress={() => router.push(`/contract/${c.parent_contract_id}`)} />
        </Card>
      ) : null}
      {telecom && !c.parent_contract_id ? (
        bundledPl ? (
          <ListItem icon="attach" title={`Phụ lục ${bundledPl.addendum_no} kèm hợp đồng`} meta={`${bundledPl.contract_no} · ${ST[bundledPl.status] || bundledPl.status} · bảng giá, thiết bị`}
            onPress={() => router.push(`/contract/${bundledPl.id}`)} />
        ) : c.status === 'draft' && !ro ? (
          <Card style={{ gap: 6 }}>
            <T size={12} color={t.warn}>Hợp đồng viễn thông cần Phụ lục 01 (bảng giá, thiết bị) trình duyệt / ký cùng.</T>
            <Btn small kind="ghost" icon="add-circle" title="Tạo Phụ lục 01 kèm theo" loading={busy === 'bundle'}
              onPress={() => run('bundle', () => api(`/crm/api/contracts/${id}/bundle-appendix`, { body: {} }), 'Đã tạo phụ lục kèm theo')} />
          </Card>) : null
      ) : null}
      {!ro && !isBundled ? (
        <View style={{ gap: 8 }}>
          {c.status === 'draft' ? status('pending_approval', bundledPl ? 'Gửi duyệt hợp đồng + phụ lục' : 'Gửi duyệt hợp đồng') : null}
          {c.status === 'pending_approval' && me?.is_manager ? status('approved', 'Duyệt hợp đồng', 'success') : null}
          {c.status === 'approved' && data.can_sign ? status('active', bundledPl ? 'Xác nhận đã ký (HĐ + phụ lục)' : 'Xác nhận đã ký (hiệu lực)', 'success') : null}
          {['pending_approval', 'approved'].includes(c.status) ? status('draft', 'Trả về nháp', 'ghost') : null}
        </View>) : null}
      <H sub={telecom ? 'Tạo file Word từ Hợp đồng mẫu dịch vụ viễn thông' : 'Dịch vụ không phải viễn thông: tải lên hợp đồng tự soạn'}>File hợp đồng</H>
      {telecom ? <Btn icon="document-text" title="Xuất Word theo mẫu" onPress={() => openFile(`/crm/contracts/${id}/export.docx`)} /> : null}
      {data.files.length ? data.files.map((f: any) => (
        <ListItem key={f.name} icon="document-attach" title={f.display} meta={`${f.size_kb} KB · ${f.uploaded_at}`} onPress={() => openFile(`/crm/contracts/${id}/files/${encodeURIComponent(f.name)}?dl=1`)}
          right={!ro ? <Btn small kind="ghost" icon="trash" title="" onPress={() => Alert.alert('Xóa file?', f.display, [{ text: 'Hủy', style: 'cancel' },
            { text: 'Xóa', style: 'destructive', onPress: () => run('del', () => api(`/crm/api/contracts/${id}/files/${encodeURIComponent(f.name)}`, { method: 'DELETE' })) }])} /> : undefined} />
      )) : <T color={t.muted}>Chưa có file đính kèm</T>}
      {!ro ? <Btn kind={telecom ? 'ghost' : 'primary'} icon="cloud-upload" title={telecom ? 'Tải lên bản đã ký / file khác' : 'Tải lên hợp đồng tự soạn'} loading={busy === 'up'} onPress={pickUpload} /> : null}
      {['active', 'expired'].includes(c.status) && !c.parent_contract_id && !ro ? (
        showRenew ? (
          <Card style={{ gap: 8 }}>
            <T weight="700">Gia hạn hợp đồng</T>
            <T size={12} color={t.muted}>Gia hạn ngay trên hợp đồng này (không tạo hợp đồng mới). Hết hạn hiện tại: {c.end_date || '—'}</T>
            <Chips value={rnMonths} onChange={setRnMonths} options={[{ value: '6', label: '6 tháng' }, { value: '12', label: '12 tháng' }, { value: '24', label: '24 tháng' }, { value: '36', label: '36 tháng' }]} />
            <NumField label="Số tháng" value={rnMonths} onChange={setRnMonths} />
            <Field label="Ghi chú" value={rnNotes} onChangeText={setRnNotes} placeholder="VD: Giữ nguyên đơn giá" />
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}><T style={{ flex: 1 }} size={13}>Lập phụ lục kèm theo (thay đổi giá / dịch vụ)</T><Switch value={rnAdd} onValueChange={setRnAdd} /></View>
            <View style={{ flexDirection: 'row', gap: 8 }}>
              <Btn kind="ghost" title="Hủy" style={{ flex: 1 }} onPress={() => setShowRenew(false)} />
              <Btn kind="success" icon="refresh" title="Xác nhận gia hạn" style={{ flex: 1 }} loading={busy === 'rn'} disabled={!(Number(rnMonths) > 0)}
                onPress={() => run('rn', async () => { const r: any = await api(`/crm/api/contracts/${id}/renew`, { body: { months: Number(rnMonths), notes: rnNotes } });
                  setShowRenew(false); setRnNotes('');
                  if (rnAdd) { setRnAdd(false); const a: any = await api(`/crm/contracts/${id}/addendum`, { body: { contract_no: '' } }); router.push(`/contract/${a.id}`); return; }
                  Alert.alert('Đã gia hạn', 'Hết hạn mới: ' + r.new_end_date); })} />
            </View>
          </Card>
        ) : <Btn kind="success" icon="refresh" title="Gia hạn hợp đồng" onPress={() => setShowRenew(true)} />
      ) : null}
      {['active', 'expired'].includes(c.status) && !c.parent_contract_id && !ro ? (
        <Card style={{ gap: 8 }}>
          <T weight="700">Tạo phụ lục hợp đồng</T>
          <Field placeholder="Số phụ lục (để trống = tự đánh số)" value={addNo} onChangeText={setAddNo} autoCapitalize="characters" />
          <Btn kind="ghost" icon="add-circle" title="Tạo phụ lục" loading={busy === 'add'}
            onPress={() => run('add', async () => { const r: any = await api(`/crm/contracts/${id}/addendum`, { body: { contract_no: addNo.trim() } }); setAddNo(''); router.push(`/contract/${r.id}`); })} />
        </Card>) : null}
      {addenda.filter(a => !a.bundled).length ? <H>Phụ lục</H> : null}
      {addenda.filter(a => !a.bundled).map(a => (
        <ListItem key={a.id} icon="attach" title={`Phụ lục ${a.addendum_no}`} meta={`${a.contract_no || ''} · ${ST[a.status] || a.status}`} onPress={() => router.push(`/contract/${a.id}`)} />))}
    </Screen>
  );
}
