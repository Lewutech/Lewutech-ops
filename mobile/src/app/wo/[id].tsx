import { useState } from 'react';
import { Alert, Image, Linking, Pressable, View } from 'react-native';
import { router, Stack, useLocalSearchParams } from 'expo-router';
import * as ImagePicker from 'expo-image-picker';
import * as DocumentPicker from 'expo-document-picker';
import { Ionicons } from '@expo/vector-icons';
import { absUrl, api, authHeaders, upload } from '@/lib/api';
import { useApi } from '@/lib/useApi';
import { dt, qty, useTheme } from '@/lib/theme';
import { Badge, Btn, Card, Empty, Field, H, InfoLine, Row, Screen, Segmented, statusTone, T } from '@/components/ui';
import { Opt, Picker } from '@/components/form';
import { useAuth } from '@/lib/auth';
import { openFile } from '@/lib/download';

function ymd(d: Date) { return d.toISOString().slice(0, 10); }

/** Chọn serial trong kho KTV để điều chuyển cho dòng vật tư đã khai lúc nghiệm thu. */
function AllocModal({ m, onClose, onDone }: { m: any; onClose: () => void; onDone: () => void }) {
  const t = useTheme();
  const { data, error } = useApi<any[]>(`/api/v1/wo-material/${m.id}/serials`, { refocus: false });
  const [sel, setSel] = useState<number[]>([]);
  const [busy, setBusy] = useState(false);
  const need = Math.round(Number(m.quantity || 0));
  async function go() {
    setBusy(true);
    try { await api(`/wms/api/wo-materials/${m.id}/allocate`, { body: { serial_item_ids: sel } }); Alert.alert('Đã điều chuyển'); onDone(); }
    catch (e: any) { Alert.alert('Không điều chuyển được', e.message); }
    finally { setBusy(false); }
  }
  return (
    <Card style={{ gap: 8, borderColor: t.accent }}>
      <T weight="700">{m.product_name}: chọn {need} serial ({sel.length}/{need})</T>
      {error ? <T color={t.bad}>{error}</T> : !data ? <T color={t.muted}>Đang tải...</T> : !data.length ? <T color={t.muted}>Kho KTV không còn serial của mặt hàng này</T> :
        data.map((s: any) => {
          const on = sel.includes(s.id);
          return <Pressable key={s.id} onPress={() => setSel(on ? sel.filter(x => x !== s.id) : sel.length < need ? [...sel, s.id] : sel)}
            style={{ flexDirection: 'row', gap: 10, alignItems: 'center', paddingVertical: 4 }}>
            <Ionicons name={on ? 'checkbox' : 'square-outline'} size={22} color={on ? t.accent : t.muted} /><T mono>{s.serial}</T>
          </Pressable>;
        })}
      <View style={{ flexDirection: 'row', gap: 8 }}>
        <Btn kind="ghost" title="Đóng" onPress={onClose} style={{ flex: 1 }} />
        <Btn title="Điều chuyển" disabled={sel.length !== need} loading={busy} onPress={go} style={{ flex: 1 }} />
      </View>
    </Card>
  );
}

export default function WODetail() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const t = useTheme();
  const { data, loading, error, reload } = useApi<any>(`/api/v1/workorders/${id}`);
  const [busy, setBusy] = useState('');
  const [showResch, setShowResch] = useState(false);
  const [newDate, setNewDate] = useState(ymd(new Date(Date.now() + 86400000)));
  const [reason, setReason] = useState('');
  const [survey, setSurvey] = useState<'pass' | 'fail'>('pass');
  const [surveyNote, setSurveyNote] = useState('');
  const { me } = useAuth();
  const [tech, setTech] = useState<Opt | null>(null);
  const [alloc, setAlloc] = useState<any>(null);

  if (!data) return <Screen><Empty loading={loading} error={error} onRetry={reload} /></Screen>;
  const wo = data.wo;
  const open = ['pending', 'in_progress'].includes(wo.status);
  const canUpload = data.can_act && !['completed', 'cancelled'].includes(wo.status);

  async function act(key: string, fn: () => Promise<any>, ok?: string) {
    setBusy(key);
    try { await fn(); if (ok) Alert.alert(ok); reload(); }
    catch (e: any) { Alert.alert('Không thực hiện được', e.message); }
    finally { setBusy(''); }
  }

  async function addFile(kind: 'photo' | 'handover' | 'survey_photo', source: 'camera' | 'library' | 'pdf') {
    let file: { uri: string; name: string; type: string } | null = null;
    if (source === 'pdf') {
      const r = await DocumentPicker.getDocumentAsync({ type: ['application/pdf', 'image/*'], copyToCacheDirectory: true });
      if (r.canceled || !r.assets?.length) return;
      const a = r.assets[0];
      file = { uri: a.uri, name: a.name || 'bien_ban.pdf', type: a.mimeType || 'application/pdf' };
    } else {
      if (source === 'camera') {
        const perm = await ImagePicker.requestCameraPermissionsAsync();
        if (!perm.granted) { Alert.alert('Cần quyền camera', 'Vào Cài đặt để cho phép LewuTech dùng camera.'); return; }
      }
      const opts: ImagePicker.ImagePickerOptions = { mediaTypes: ['images'], quality: 0.6 };
      const r = source === 'camera' ? await ImagePicker.launchCameraAsync(opts) : await ImagePicker.launchImageLibraryAsync(opts);
      if (r.canceled) return;
      const a = r.assets[0];
      file = { uri: a.uri, name: a.fileName || `anh_${Date.now()}.jpg`, type: a.mimeType || 'image/jpeg' };
    }
    await act('up_' + kind, () => upload(`/wms/api/workorders/${id}/attachments`, file!, { kind }), 'Đã tải lên');
  }

  function pickSource(kind: 'photo' | 'handover' | 'survey_photo') {
    const btns: any[] = [
      { text: 'Chụp ảnh', onPress: () => addFile(kind, 'camera') },
      { text: 'Chọn từ thư viện', onPress: () => addFile(kind, 'library') },
    ];
    if (kind === 'handover') btns.push({ text: 'Chọn file PDF', onPress: () => addFile(kind, 'pdf') });
    btns.push({ text: 'Hủy', style: 'cancel' });
    Alert.alert(kind === 'handover' ? 'Biên bản bàn giao' : 'Ảnh hiện trường', '', btns);
  }

  const photos = data.attachments.filter((a: any) => a.kind !== 'handover');
  const handovers = data.attachments.filter((a: any) => a.kind === 'handover');

  return (
    <Screen refreshing={loading} onRefresh={reload}>
      <Stack.Screen options={{ title: wo.wo_code }} />
      <Card style={{ gap: 8 }}>
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
          <T size={13} weight="600" color={t.muted} style={{ flex: 1 }} selectable>{wo.wo_code}</T>
          {data.is_incident ? <Badge label="Sự cố" tone="bad" icon="warning-outline" /> : null}
          {data.is_survey ? <Badge label="Khảo sát" tone="info" icon="clipboard-outline" /> : null}
        </View>
        <T size={18} weight="600">{wo.customer_name || '—'}</T>
        <View style={{ flexDirection: 'row', gap: 6, flexWrap: 'wrap' }}>
          <Badge label={wo.status_label} tone={statusTone(wo.status)} />
          {wo.overdue ? <Badge label="Quá hạn" tone="bad" icon="alarm-outline" /> : null}
        </View>
        <View style={{ gap: 5, marginTop: 2 }}>
          <InfoLine icon="construct-outline" text={wo.service_name} />
          <InfoLine icon="location-outline" text={wo.address} numberOfLines={3} />
          <InfoLine icon="time-outline" text={wo.deadline ? 'Hạn hoàn thành: ' + dt(wo.deadline) : 'Chưa đặt hạn'} color={wo.overdue ? t.bad : undefined} />
          {wo.scheduled_at ? <InfoLine icon="calendar-outline" text={'Hẹn tại chỗ: ' + dt(wo.scheduled_at)} /> : null}
        </View>
        {wo.customer_phone || wo.address ? (
          <View style={{ flexDirection: 'row', gap: 8, marginTop: 6 }}>
            {wo.customer_phone ? <Btn small kind="secondary" icon="call-outline" title="Gọi khách hàng" style={{ flex: 1 }} onPress={() => Linking.openURL('tel:' + wo.customer_phone)} /> : null}
            {wo.address ? <Btn small kind="secondary" icon="navigate-outline" title="Chỉ đường" style={{ flex: 1 }} onPress={() => Linking.openURL('https://www.google.com/maps/search/?api=1&query=' + encodeURIComponent(wo.address))} /> : null}
          </View>
        ) : null}
      </Card>
      <Card title="Thông tin công việc" icon="information-circle-outline">
        <Row icon="person-outline" label="Kỹ thuật viên" value={wo.technician_name || 'Chưa giao'} />
        <Row icon="call-outline" label="Điện thoại KH" value={wo.customer_phone} />
        <Row icon="briefcase-outline" label="WO kinh doanh" value={wo.crm_wo_code} />
        <Row icon="list-outline" label="Chi tiết dịch vụ" value={wo.crm_service_detail} />
        {data.ticket ? <Row icon="headset-outline" label="Ticket sự cố" value={`${data.ticket.ticket_no} · ${data.ticket.priority}\n${data.ticket.title || ''}`} /> : null}
        <Row icon="create-outline" label="Ngày tạo" value={dt(wo.created_at)} />
        <Row icon="checkmark-done-outline" label="Nghiệm thu" value={wo.nghiem_thu_at ? dt(wo.nghiem_thu_at) : undefined} />
        {wo.incident_result ? <Row icon="construct-outline" label="Kết quả xử lý" value={wo.incident_result} /> : null}
        <Row icon="chatbox-ellipses-outline" label="Ghi chú" value={wo.notes} />
      </Card>
      {wo.survey_result ? (
        <Card title="Kết quả khảo sát" icon="clipboard-outline" style={{ gap: 6 }}>
          <Badge label={wo.survey_result === 'pass' ? 'Đạt — triển khai được' : 'Không đạt'} tone={wo.survey_result === 'pass' ? 'good' : 'bad'} />
          <T>{wo.survey_note || '(Không có ghi chú)'}</T>
          <T size={12} color={t.muted}>{wo.technician_name || ''}{wo.nghiem_thu_at ? ' · ' + dt(wo.nghiem_thu_at) : ''}</T>
        </Card>
      ) : null}

      {me?.can_create_tech_wo && open ? (
        <Card style={{ gap: 8 }}>
          <Picker label={wo.technician_name ? 'Đổi KTV thực hiện' : 'Giao KTV thực hiện'} value={tech} onChange={setTech} source="technicians" />
          <Btn kind="ghost" icon="person-add" title="Giao việc" disabled={!tech} loading={busy === 'assign'}
            onPress={() => act('assign', () => api(`/wms/api/workorders/${id}/assign`, { method: 'PUT', body: { technician_user_id: tech!.id } }), 'Đã giao WO cho ' + tech!.name)} />
        </Card>
      ) : null}

      {data.can_act && wo.status === 'pending' ? (
        <Btn icon="play" title="Bắt đầu thực hiện" loading={busy === 'start'}
          onPress={() => act('start', () => api(`/wms/api/workorders/${id}/start`, { method: 'POST', body: {} }), 'Đã chuyển sang Đang thực hiện')} />
      ) : null}

      <H icon="images-outline" sub={data.is_survey ? 'Ảnh hiện trường khảo sát' : `Bắt buộc trước khi nghiệm thu: ảnh hiện trường (${data.photo_count}) và biên bản bàn giao (${data.handover_count})`}>Hình ảnh & biên bản</H>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        {photos.map((a: any) => (
          <Pressable key={a.id} onPress={() => a.url && openFile(a.url)}>
            <Image source={{ uri: absUrl(a.url), headers: authHeaders() }} style={{ width: 96, height: 96, borderRadius: 8, backgroundColor: t.surface2 }} />
          </Pressable>
        ))}
        {canUpload ? (
          <Pressable onPress={() => pickSource(data.is_survey ? 'survey_photo' : 'photo')}
            style={{ width: 96, height: 96, borderRadius: 8, borderWidth: 1.5, borderStyle: 'dashed', borderColor: t.accent, alignItems: 'center', justifyContent: 'center', gap: 4 }}>
            <Ionicons name="camera-outline" size={24} color={t.accent} /><T size={11} color={t.accent}>{busy.startsWith('up_') ? 'Đang tải...' : 'Thêm ảnh'}</T>
          </Pressable>
        ) : null}
      </View>
      {!data.is_survey ? (
        <View style={{ gap: 6 }}>
          {handovers.map((a: any) => (
            <Card key={a.id} onPress={() => a.url && openFile(a.url)} style={{ flexDirection: 'row', alignItems: 'center', gap: 10, padding: 10 }}>
              <Ionicons name="document-text-outline" size={20} color={t.accent} /><T style={{ flex: 1 }} numberOfLines={1}>{a.original_name}</T>
            </Card>
          ))}
          {canUpload ? <Btn kind="ghost" icon="document-attach" title="Thêm biên bản bàn giao" onPress={() => pickSource('handover')} /> : null}
        </View>
      ) : null}

      {data.materials?.length ? (<>
        <H icon="cube-outline">Vật tư / thiết bị đã khai báo</H>
        <Card>{data.materials.map((m: any) => (
          <View key={m.id} style={{ gap: 4 }}>
            <Row label={m.product_code} value={`${m.product_name} — ${m.length_used ? qty(m.length_used) + ' m' : qty(m.quantity) + ' ' + (m.uom || '')}${m.status === 'allocated' ? ' · đã điều chuyển' : ''}`} />
            {m.status !== 'allocated' && wo.status === 'pending_allocation' && !me?.is_readonly ? (
              <Btn small kind="ghost" icon="git-compare" title={m.group_type === 'A' ? 'Chọn serial & điều chuyển' : 'Xác nhận xuất kho dòng này'} loading={busy === 'al' + m.id}
                onPress={() => m.group_type === 'A' ? setAlloc(m) : act('al' + m.id, () => api(`/wms/api/wo-materials/${m.id}/allocate`, { body: {} }), 'Đã điều chuyển')} />) : null}
          </View>))}</Card>
        {alloc ? <AllocModal m={alloc} onClose={() => setAlloc(null)} onDone={() => { setAlloc(null); reload(); }} /> : null}
      </>) : null}

      {data.can_act && wo.status === 'in_progress' && data.is_incident ? (
        <Btn icon="checkmark-circle" kind="success" title="Hoàn tất xử lý sự cố" onPress={() => router.push(`/wo/incident?id=${id}`)} />
      ) : data.can_act && wo.status === 'in_progress' && !data.is_survey ? (
        <Btn icon="checkmark-circle" kind="success" title="Nghiệm thu (khai báo vật tư)" onPress={() => router.push(`/wo/complete?id=${id}`)} />
      ) : null}

      {data.can_act && wo.status === 'in_progress' && data.is_survey ? (
        <Card style={{ gap: 10 }}>
          <T weight="600">Trả kết quả khảo sát</T>
          <Segmented value={survey} onChange={setSurvey} options={[{ value: 'pass', label: 'Đạt' }, { value: 'fail', label: 'Không đạt' }]} />
          <Field placeholder="Ghi chú kết quả khảo sát" value={surveyNote} onChangeText={setSurveyNote} multiline />
          <Btn title="Gửi kết quả" loading={busy === 'survey'} onPress={() => act('survey', () => api(`/wms/api/workorders/${id}/survey-result`, { body: { result: survey, note: surveyNote } }), 'Đã gửi kết quả khảo sát')} />
        </Card>
      ) : null}

      {data.can_act && open ? (
        showResch ? (
          <Card style={{ gap: 10 }}>
            <T weight="600">Dời lịch hẹn</T>
            <View style={{ flexDirection: 'row', gap: 6 }}>
              {[1, 2, 3, 7].map(n => <Btn key={n} small kind="ghost" title={`+${n} ngày`} onPress={() => setNewDate(ymd(new Date(Date.now() + n * 86400000)))} />)}
            </View>
            <Field label="Ngày hẹn mới (YYYY-MM-DD)" value={newDate} onChangeText={setNewDate} autoCapitalize="none" />
            <Field label="Lý do" value={reason} onChangeText={setReason} placeholder="VD: Khách hẹn lại" />
            <View style={{ flexDirection: 'row', gap: 8 }}>
              <Btn kind="ghost" title="Hủy" onPress={() => setShowResch(false)} style={{ flex: 1 }} />
              <Btn title="Lưu" loading={busy === 'resch'} style={{ flex: 1 }}
                onPress={() => act('resch', async () => { await api(`/wms/api/workorders/${id}/reschedule`, { method: 'PUT', body: { new_deadline: newDate.length === 10 ? newDate + 'T17:00' : newDate, reason } }); setShowResch(false); setReason(''); }, 'Đã dời lịch hẹn')} />
            </View>
          </Card>
        ) : <Btn kind="ghost" icon="calendar" title="Dời lịch hẹn" onPress={() => setShowResch(true)} />
      ) : null}

      {me?.can_create_tech_wo && open ? (
        <Btn kind="danger" icon="close-circle" title="Hủy WO" loading={busy === 'cancel'}
          onPress={() => Alert.alert('Hủy WO này?', wo.wo_code, [{ text: 'Không', style: 'cancel' },
            { text: 'Hủy WO', style: 'destructive', onPress: () => act('cancel', () => api(`/wms/api/workorders/${id}/cancel`, { body: { reason: 'Hủy trên app' } }), 'Đã hủy WO') }])} />
      ) : null}

      {data.reschedules?.length ? (<>
        <H icon="time-outline">Lịch sử dời hẹn</H>
        <Card>{data.reschedules.map((r: any) => <Row key={r.id} label={dt(r.rescheduled_at)} value={`${dt(r.old_deadline)} → ${dt(r.new_deadline)}\n${r.reason || ''}${r.by_name ? ' (' + r.by_name + ')' : ''}`} />)}</Card>
      </>) : null}
    </Screen>
  );
}
