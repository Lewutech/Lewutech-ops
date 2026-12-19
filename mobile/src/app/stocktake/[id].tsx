import { useRef, useState } from 'react';
import { Alert, Pressable, StyleSheet, Vibration, View } from 'react-native';
import { Stack, useLocalSearchParams } from 'expo-router';
import { CameraView, useCameraPermissions } from 'expo-camera';
import { api } from '@/lib/api';
import { useApi } from '@/lib/useApi';
import { dt, useTheme } from '@/lib/theme';
import { Badge, Btn, Card, Empty, Field, H, Row, Screen, T } from '@/components/ui';
import { Chips, NumField, PickerModal } from '@/components/form';

const n = (v: any) => (v == null ? '' : Number(v).toLocaleString('vi-VN', { maximumFractionDigits: 3 }));
const RES_TONE: Record<string, 'good' | 'warn' | 'bad' | 'neutral'> = { ok: 'good', duplicate: 'neutral', misplaced: 'warn', new: 'warn', need_product: 'bad', invalid: 'bad' };

export default function StocktakeDetail() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const t = useTheme();
  const { data, loading, error, reload } = useApi<any>(`/wms/api/stocktakes/${id}`);
  const [dirty, setDirty] = useState<Record<number, any>>({});
  const [busy, setBusy] = useState('');
  const [cam, setCam] = useState(false);
  const [perm, requestPerm] = useCameraPermissions();
  const [manual, setManual] = useState('');
  const [last, setLast] = useState<any[]>([]);
  const [needProd, setNeedProd] = useState<string[]>([]);
  const [rejecting, setRejecting] = useState(false);
  const [rejectReason, setRejectReason] = useState('');
  const lastCode = useRef<{ code: string; at: number }>({ code: '', at: 0 });
  const sending = useRef(false);

  if (!data) return <Screen><Stack.Screen options={{ title: 'Phiếu kiểm kê' }} /><Empty loading={loading} error={error} onRetry={reload} /></Screen>;
  const s = data.stocktake, tot = data.totals, ed = data.can_edit;
  const reasons = Object.entries(data.reasons as Record<string, string>).map(([value, label]) => ({ value, label }));
  const lines: any[] = data.lines;
  const mark = (lid: number, k: string, v: any) => setDirty(d => ({ ...d, [lid]: { ...(d[lid] || { id: lid }), [k]: v } }));
  const val = (l: any, k: string) => (dirty[l.id] && k in dirty[l.id] ? dirty[l.id][k] : l[k]);

  async function save(silent = false) {
    const ls = Object.values(dirty);
    if (!ls.length) return true;
    try { await api(`/wms/api/stocktakes/${id}/lines`, { method: 'PUT', body: { lines: ls } }); setDirty({}); if (!silent) Alert.alert('Đã lưu'); await reload(); return true; }
    catch (e: any) { Alert.alert('Không lưu được', e.message); return false; }
  }

  async function sendSerials(serials: string[], product_id?: number) {
    if (!serials.length || sending.current) return;
    sending.current = true;
    try {
      await save(true);
      const r: any = await api(`/wms/api/stocktakes/${id}/scan`, { body: { serials, product_id } });
      const res: any[] = r.results || [];
      setLast(res);
      Vibration.vibrate(res.some(x => x.result !== 'ok') ? [0, 80, 60, 80] : 60);
      setNeedProd(res.filter(x => x.result === 'need_product').map(x => x.serial));
      reload();
    } catch (e: any) { Alert.alert('Lỗi ghi nhận serial', e.message); }
    finally { sending.current = false; }
  }

  function onScanned(code: string) {
    const c = code.trim(); const now = Date.now();
    if (!c || (c === lastCode.current.code && now - lastCode.current.at < 2500)) return;
    lastCode.current = { code: c, at: now };
    sendSerials([c]);
  }

  async function act(path: string, body: any = {}, okMsg = 'Xong', confirm?: string) {
    const go = async () => {
      setBusy(path);
      try {
        if (path === 'submit' && !(await save(true))) return;
        const r: any = await api(`/wms/api/stocktakes/${id}/${path}`, { body });
        Alert.alert(okMsg, r.skipped?.length ? 'Bỏ qua: ' + r.skipped.join('; ') : undefined);
        setRejecting(false); reload();
      } catch (e: any) { Alert.alert('Không thực hiện được', e.message); }
      finally { setBusy(''); }
    };
    confirm ? Alert.alert('Xác nhận', confirm, [{ text: 'Không', style: 'cancel' }, { text: 'Đồng ý', onPress: go }]) : go();
  }

  async function unscan(sid: number) {
    try { await save(true); await api(`/wms/api/stocktakes/${id}/serials/${sid}`, { method: 'DELETE' }); reload(); }
    catch (e: any) { Alert.alert('Lỗi', e.message); }
  }

  const serialLines = lines.filter(l => l.mode === 'serial');
  const otherLines = lines.filter(l => l.mode !== 'serial');

  return (
    <Screen refreshing={loading} onRefresh={reload}>
      <Stack.Screen options={{ title: s.st_no }} />
      <Card style={{ gap: 4 }}>
        <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' }}>
          <T weight="800">{s.warehouse_name}</T>
          <Badge label={s.status_label} tone={s.status === 'approved' ? 'good' : s.status === 'reviewing' ? 'accent' : s.status === 'counting' ? 'warn' : 'neutral'} />
        </View>
        <Row label="Phạm vi" value={s.scope} />
        <Row label="Lập" value={`${s.creator_name || ''} · ${dt(s.created_at)}`} />
        {s.approver_name ? <Row label="Duyệt" value={`${s.approver_name} · ${dt(s.approved_at)}`} /> : null}
        {s.adj_in_no || s.adj_out_no ? <Row label="Phiếu điều chỉnh" value={[s.adj_in_no, s.adj_out_no].filter(Boolean).join('\n')} mono /> : null}
        <Row label="Dòng lệch / chưa đếm" value={`${tot.diff_lines} / ${tot.uncounted}`} />
        <Row label="Serial thiếu / thừa" value={`${tot.missing} / ${tot.surplus}`} />
        {s.reject_reason && s.status === 'counting' ? <T color={t.bad} size={13}>↩ Bị trả lại: {s.reject_reason}</T> : null}
      </Card>

      {ed ? (
        <Card style={{ gap: 8 }}>
          <H>Quét serial</H>
          {cam ? (perm?.granted ? (
            <View style={{ height: 220, borderRadius: 12, overflow: 'hidden' }}>
              <CameraView style={StyleSheet.absoluteFill} facing="back"
                barcodeScannerSettings={{ barcodeTypes: ['qr', 'code128', 'code39', 'code93', 'ean13', 'ean8', 'upc_a', 'datamatrix', 'itf14', 'pdf417'] }}
                onBarcodeScanned={({ data: d }) => onScanned(d)} />
            </View>
          ) : <Btn icon="camera" title="Cho phép dùng camera" onPress={requestPerm} />) : null}
          <Btn kind={cam ? 'ghost' : 'primary'} icon={cam ? 'stop-circle' : 'scan'} title={cam ? 'Tắt camera' : 'Quét liên tục bằng camera'} onPress={() => setCam(c => !c)} />
          <View style={{ flexDirection: 'row', gap: 8, alignItems: 'flex-end' }}>
            <Field style={{ flex: 1 }} placeholder="Hoặc gõ serial" value={manual} onChangeText={setManual} autoCapitalize="characters" onSubmitEditing={() => { sendSerials([manual]); setManual(''); }} />
            <Btn small title="Ghi nhận" disabled={!manual.trim()} onPress={() => { sendSerials([manual]); setManual(''); }} />
          </View>
          {last.map(x => (
            <View key={x.serial} style={{ flexDirection: 'row', gap: 8, alignItems: 'center' }}>
              <Badge label={x.serial} tone={RES_TONE[x.result] || 'neutral'} /><T size={12} color={t.text2} style={{ flex: 1 }}>{x.message}</T>
            </View>
          ))}
        </Card>
      ) : null}

      <H sub={`${serialLines.length} mặt hàng`}>Thiết bị có serial</H>
      {!serialLines.length ? <Empty text="Không có thiết bị serial" /> : serialLines.map(l => {
        const miss = l.serials.filter((x: any) => x.kind === 'missing');
        const sur = l.serials.filter((x: any) => x.kind === 'new' || x.kind === 'misplaced');
        return (
          <Card key={l.id} style={{ gap: 6, borderColor: l.has_diff ? t.warn : undefined, borderWidth: l.has_diff ? 1 : undefined }}>
            <T weight="700">{l.product_code} — {l.product_name}</T>
            <T size={13} color={t.text2}>Sổ sách {n(l.book_qty)} · Thực tế <T weight="800">{n(l.counted_qty)}</T>{l.has_diff ? `  ·  thiếu ${miss.length} / thừa ${sur.length}` : '  ·  khớp'}</T>
            {miss.length ? <T size={12} color={t.bad} mono>Thiếu: {miss.map((x: any) => x.serial).join(', ')}</T> : null}
            {sur.map((x: any) => (
              <Pressable key={x.id} disabled={!ed} onLongPress={() => Alert.alert('Bỏ ghi nhận ' + x.serial + '?', x.note || '', [{ text: 'Không' }, { text: 'Bỏ', style: 'destructive', onPress: () => unscan(x.id) }])}>
                <T size={12} color={t.warn} mono>+ {x.serial}{x.kind === 'new' ? ' (mới)' : ''} <T size={11} color={t.muted}>{x.note}</T></T>
              </Pressable>
            ))}
            {l.has_diff ? <Chips label="Lý do" value={val(l, 'reason') || ''} options={reasons} onChange={v => ed && mark(l.id, 'reason', v)} /> : null}
          </Card>
        );
      })}

      <H sub={`${otherLines.length} dòng`}>Vật tư số lượng & cuộn cáp</H>
      {!otherLines.length ? <Empty text="Không có vật tư số lượng / cáp" /> : otherLines.map(l => {
        const cv = val(l, 'counted_qty');
        const cnum = cv === '' || cv == null ? null : Number(cv);
        const diff = cnum == null ? null : Math.round((cnum - l.book_qty) * 1000) / 1000;
        return (
          <Card key={l.id} style={{ gap: 6, borderColor: diff ? t.warn : undefined, borderWidth: diff ? 1 : undefined }}>
            <T weight="700">{l.product_code} — {l.product_name}{l.roll_code ? ` · cuộn ${l.roll_code}` : ''}</T>
            <View style={{ flexDirection: 'row', gap: 10, alignItems: 'center' }}>
              <T size={13} color={t.text2} style={{ flex: 1 }}>Sổ sách {n(l.book_qty)} {l.uom}{diff == null ? ' · chưa đếm' : diff ? ` · lệch ${diff > 0 ? '+' : ''}${n(diff)}` : ' · khớp'}</T>
              {ed ? <NumField value={cv == null ? '' : String(cv)} onChange={v => mark(l.id, 'counted_qty', v)} placeholder="Đếm" style={{ width: 110 }} />
                : <T weight="800">{n(l.counted_qty)}</T>}
            </View>
            {diff ? <Chips label="Lý do" value={val(l, 'reason') || ''} options={reasons} onChange={v => ed && mark(l.id, 'reason', v)} /> : null}
          </Card>
        );
      })}

      {ed ? (
        <View style={{ gap: 8 }}>
          {Object.keys(dirty).length ? <Btn icon="save" title="Lưu số đếm" onPress={() => save()} /> : null}
          {tot.uncounted ? <Btn kind="ghost" title="Điền số sổ sách cho dòng chưa đếm" onPress={() => act('fill-book', {}, 'Đã điền', 'Điền số thực tế = số sổ sách cho mọi dòng vật tư/cáp chưa đếm?')} /> : null}
          <Btn icon="send" title="Gửi duyệt" loading={busy === 'submit'} onPress={() => act('submit', {}, 'Đã gửi duyệt', 'Gửi phiếu cho Admin/BGĐ duyệt? Sau khi gửi không sửa được số đếm.')} />
        </View>
      ) : null}
      {data.can_approve ? (
        <View style={{ gap: 8 }}>
          <Btn icon="checkmark-circle" title="Duyệt & điều chỉnh tồn" loading={busy === 'approve'}
            onPress={() => act('approve', {}, 'Đã duyệt & điều chỉnh tồn', `${tot.diff_lines} dòng lệch, serial thiếu ${tot.missing} / thừa ${tot.surplus}. Hệ thống sẽ lập phiếu ADJ-IN / ADJ-OUT.`)} />
          {rejecting ? (
            <Card style={{ gap: 8 }}>
              <Field label="Lý do trả lại" value={rejectReason} onChangeText={setRejectReason} placeholder="VD: đếm lại cáp" />
              <Btn kind="danger" title="Trả lại để đếm lại" disabled={!rejectReason.trim()} onPress={() => act('reject', { reason: rejectReason }, 'Đã trả lại')} />
            </Card>
          ) : <Btn kind="ghost" title="Trả lại" onPress={() => setRejecting(true)} />}
        </View>
      ) : null}
      {data.can_cancel ? <Btn kind="ghost" title="Hủy phiếu" onPress={() => act('cancel', {}, 'Đã hủy phiếu', 'Hủy phiếu kiểm kê? Tồn kho không thay đổi.')} /> : null}

      <PickerModal visible={!!needProd.length} title={`Serial mới ${needProd.join(', ')} — chọn sản phẩm`} onClose={() => setNeedProd([])}
        source="/wms/api/stocktakes/products" params={{ mode: 'serial' }}
        onPick={o => { const sns = needProd; setNeedProd([]); sendSerials(sns, o.id); }} />
    </Screen>
  );
}
