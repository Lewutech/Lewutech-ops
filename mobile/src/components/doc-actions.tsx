/** Nút thao tác theo loại chứng từ & trạng thái (hiển thị dưới màn hình xem nhanh). */
import { useState } from 'react';
import { Alert, View } from 'react-native';
import { router } from 'expo-router';
import { api } from '@/lib/api';
import { openFile } from '@/lib/download';
import { useAuth } from '@/lib/auth';
import { Btn, Card, Field, T } from './ui';
import { Chips, Opt, Picker } from './form';

type Props = { type: string; id: string; status?: string; reload: () => void };

export function DocActions({ type, id, status, reload }: Props) {
  const { me } = useAuth();
  const [busy, setBusy] = useState('');
  if (!me) return null;
  if (me.is_readonly) {
    if (type === 'movement') return <Btn kind="ghost" icon="grid" title="Xuất Excel" onPress={() => openFile(`/wms/movements/${id}/export.xlsx`)} />;
    if (type === 'contract') return <Btn icon="folder-open" title="Hợp đồng & file" onPress={() => router.push(`/contract/${id}`)} />;
    return null;
  }

  async function run(key: string, path: string, opts: { method?: string; body?: any } = {}, ok?: string, after?: (r: any) => void) {
    setBusy(key);
    try { const r = await api(path, { method: opts.method || 'POST', body: opts.body || {} }); if (ok) Alert.alert(ok); after ? after(r) : reload(); }
    catch (e: any) { Alert.alert('Không thực hiện được', e.message); }
    finally { setBusy(''); }
  }
  const confirm = (title: string, fn: () => void) => Alert.alert(title, '', [{ text: 'Hủy', style: 'cancel' }, { text: 'Đồng ý', onPress: fn }]);
  const btns: React.ReactNode[] = [];

  if (type === 'pr' && me.can_procure) {
    if (status === 'draft') btns.push(<Btn key="e" kind="ghost" icon="create" title="Sửa PR" onPress={() => router.push(`/form/pr?id=${id}`)} />);
    if (status === 'draft') btns.push(<Btn key="s" icon="send" title="Gửi duyệt PR" loading={busy === 's'} onPress={() => run('s', `/wms/api/pr/${id}/submit`, {}, 'Đã gửi duyệt')} />);
    if (status === 'approved') btns.push(<Btn key="c" icon="cart" title="Chuyển thành PO" loading={busy === 'c'}
      onPress={() => confirm('Tạo PO từ PR này?', () => run('c', `/wms/api/pr/${id}/convert`, {}, undefined, r => router.replace(`/doc/po/${r.po_id}`)))} />);
  }
  if (type === 'po') {
    if (status === 'draft' && me.can_procure) btns.push(<Btn key="cf" icon="checkmark-circle" title="Xác nhận PO (gửi NCC)" loading={busy === 'cf'}
      onPress={() => confirm('Xác nhận PO?', () => run('cf', `/wms/api/po/${id}/confirm`, {}, 'Đã xác nhận PO'))} />);
    if (status === 'draft' && me.can_procure) btns.push(<Btn key="pe" kind="ghost" icon="create" title="Sửa PO" onPress={() => router.push(`/form/po?id=${id}`)} />);
    if (['confirmed', 'partial_received', 'received'].includes(status || '') && me.can_procure)
      btns.push(<Btn key="iv" kind="ghost" icon="receipt" title="Lập hóa đơn NCC từ PO" onPress={() => router.push(`/form/invoice?po_id=${id}`)} />);
    if ((status === 'confirmed' || status === 'partial_received') && me.can_receive_po)
      btns.push(<Btn key="rv" icon="cube" title="Ghi nhận NCC giao hàng (GRN)" onPress={() => router.push(`/proc/receive-po?id=${id}`)} />);
  }
  if (type === 'invoice' && me.can_procure && ['approved', 'partial_paid'].includes(status || ''))
    btns.push(<Btn key="pay" icon="card" title="Ghi nhận thanh toán" onPress={() => router.push(`/form/payment?invoice_id=${id}`)} />);
  if (type === 'invoice' && me.can_procure && ['draft', 'verified'].includes(status || ''))
    btns.push(<Btn key="ia" kind="success" icon="checkmark-circle" title="Duyệt hóa đơn" loading={busy === 'ia'} onPress={() => run('ia', `/wms/api/invoice/${id}/approve`, {}, 'Đã duyệt hóa đơn')} />);
  if (type === 'return' && me.can_procure && status === 'draft')
    btns.push(<Btn key="rc" kind="success" icon="checkmark-circle" title="Xác nhận trả hàng (xuất kho)" loading={busy === 'rc'}
      onPress={() => confirm('Xác nhận xuất kho trả NCC?', () => run('rc', `/wms/api/supplier-return/${id}/confirm`, {}, 'Đã xác nhận trả hàng'))} />);
  if (type === 'quotation') {
    if (status === 'draft') {
      btns.push(<Btn key="it" kind="ghost" icon="add-circle" title="Thêm / xem dòng dịch vụ" onPress={() => router.push(`/form/quote-items?id=${id}`)} />);
      btns.push(<Btn key="sb" icon="send" title="Gửi duyệt" loading={busy === 'sb'} onPress={() => run('sb', `/crm/api/quotations/${id}/status`, { method: 'PUT', body: { status: 'pending_approval' } }, 'Đã gửi duyệt')} />);
    }
    if (status === 'approved') btns.push(<Btn key="se" icon="mail" title="Đánh dấu đã gửi khách" loading={busy === 'se'} onPress={() => run('se', `/crm/api/quotations/${id}/status`, { method: 'PUT', body: { status: 'sent' } })} />);
    if (status === 'sent') btns.push(
      <View key="ac" style={{ flexDirection: 'row', gap: 8 }}>
        <Btn kind="danger" title="KH từ chối" style={{ flex: 1 }} loading={busy === 'rj'} onPress={() => confirm('Khách từ chối báo giá?', () => run('rj', `/crm/api/quotations/${id}/status`, { method: 'PUT', body: { status: 'rejected' } }))} />
        <Btn kind="success" title="KH chấp nhận" style={{ flex: 1 }} loading={busy === 'ok'} onPress={() => run('ok', `/crm/api/quotations/${id}/status`, { method: 'PUT', body: { status: 'accepted' } }, 'Đã ghi nhận khách chấp nhận')} />
      </View>);
  }
  if (type === 'quotation' && ['approved', 'sent', 'accepted'].includes(status || ''))
    btns.push(<Btn key="ct" icon="ribbon" title="Tạo hợp đồng từ báo giá" onPress={() => router.push(`/form/contract?quotation_id=${id}`)} />);
  if (type === 'contract') btns.push(<Btn key="cm" icon="folder-open" title="Quản lý hợp đồng & file" onPress={() => router.push(`/contract/${id}`)} />);
  if (type === 'movement') btns.push(
    <View key="mv" style={{ flexDirection: 'row', gap: 8 }}>
      <Btn kind="ghost" icon="print" title="In phiếu (PDF)" style={{ flex: 1 }} onPress={() => openFile(`/wms/movements/${id}/print`)} />
      <Btn kind="ghost" icon="grid" title="Xuất Excel" style={{ flex: 1 }} onPress={() => openFile(`/wms/movements/${id}/export.xlsx`)} />
    </View>);
  if (type === 'crm_wo' && status === 'draft')
    btns.push(<Btn key="sw" icon="send" title="Gửi duyệt WO" loading={busy === 'sw'} onPress={() => run('sw', `/crm/api/work-orders/${id}/status`, { method: 'PUT', body: { status: 'pending_approval' } }, 'Đã gửi duyệt')} />);
  if (type === 'ticket' && me.modules.ticket && status !== 'closed') btns.push(<TicketActions key="tk" id={id} status={status} reload={reload} />);

  if (!btns.length) return null;
  return <View style={{ gap: 8 }}>{btns}</View>;
}

function TicketActions({ id, status, reload }: { id: string; status?: string; reload: () => void }) {
  const [action, setAction] = useState('note');
  const [content, setContent] = useState('');
  const [rootCause, setRootCause] = useState('');
  const [assignee, setAssignee] = useState<Opt | null>(null);
  const [busy, setBusy] = useState('');
  async function run(key: string, path: string, body: any, ok: string) {
    setBusy(key);
    try { await api(path, { body }); Alert.alert(ok); setContent(''); setRootCause(''); reload(); }
    catch (e: any) { Alert.alert('Không thực hiện được', e.message); }
    finally { setBusy(''); }
  }
  return (
    <View style={{ gap: 8 }}>
      <Card style={{ gap: 8 }}>
        <T weight="700">Cập nhật xử lý</T>
        <Chips value={action} onChange={setAction} options={[{ value: 'note', label: 'Ghi chú' }, { value: 'remote', label: 'Xử lý từ xa' }, { value: 'onsite', label: 'Xử lý tại chỗ' }, { value: 'resolved', label: 'Đã khắc phục' }]} />
        <Field placeholder="Nội dung đã làm / kết quả" value={content} onChangeText={setContent} multiline />
        {action === 'resolved' ? <Field placeholder="Nguyên nhân gốc" value={rootCause} onChangeText={setRootCause} /> : null}
        <Btn title="Lưu cập nhật" loading={busy === 'log'} disabled={!content.trim()}
          onPress={() => run('log', `/ticket/api/tickets/${id}/log`, { action_type: action, content, root_cause: rootCause, resolution: action === 'resolved' ? content : '' }, 'Đã cập nhật ticket')} />
      </Card>
      <Card style={{ gap: 8 }}>
        <Picker label="Phân công người xử lý" value={assignee} onChange={setAssignee} source="users" />
        <Btn kind="ghost" icon="person-add" title="Phân công" disabled={!assignee} loading={busy === 'as'}
          onPress={() => run('as', `/ticket/api/tickets/${id}/assign`, { user_id: assignee!.id, note: 'Phân công trên app' }, 'Đã phân công')} />
      </Card>
      <Btn kind="ghost" icon="trending-up" title="Leo thang ưu tiên (+1 cấp)" loading={busy === 'es'}
        onPress={() => run('es', `/ticket/api/tickets/${id}/escalate`, { reason: 'Leo thang trên app' }, 'Đã nâng mức ưu tiên')} />
      {status === 'resolved' ? <Btn kind="success" icon="lock-closed" title="Đóng ticket (KH đã xác nhận)" loading={busy === 'cl'}
        onPress={() => run('cl', `/ticket/api/tickets/${id}/close`, { customer_confirmed: true, note: 'Đóng ticket trên app' }, 'Đã đóng ticket')} /> : null}
    </View>
  );
}
