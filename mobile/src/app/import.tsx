import { useState } from 'react';
import { Alert } from 'react-native';
import * as DocumentPicker from 'expo-document-picker';
import { upload } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { openFile } from '@/lib/download';
import { useTheme } from '@/lib/theme';
import { Btn, Card, H, Screen, T } from '@/components/ui';
import { Chips } from '@/components/form';

const TYPES = [
  { value: 'products', label: 'Sản phẩm / vật tư', tpl: '/wms/static/WMS_VatTu_Import_Template.xlsx' },
  { value: 'categories', label: 'Danh mục SP', tpl: '/wms/static/WMS_MasterData_Import_Template.xlsx' },
  { value: 'suppliers', label: 'Nhà cung cấp', tpl: '/wms/static/WMS_NhaCungCap_Import_Template.xlsx' },
  { value: 'warehouses', label: 'Kho', tpl: '/wms/static/WMS_MasterData_Import_Template.xlsx' },
  { value: 'users', label: 'Người dùng (Admin)', tpl: '/wms/static/WMS_MasterData_Import_Template.xlsx' },
];

/** Import dữ liệu từ file Excel theo đúng template của hệ thống. */
export default function ImportExcel() {
  const t = useTheme();
  const { me } = useAuth();
  const [type, setType] = useState('products');
  const [group, setGroup] = useState('A');
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<string | null>(null);
  const cfg = TYPES.find(x => x.value === type)!;
  async function pick() {
    const r = await DocumentPicker.getDocumentAsync({ type: ['application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'application/vnd.ms-excel'], copyToCacheDirectory: true });
    if (r.canceled || !r.assets?.length) return;
    const a = r.assets[0];
    setBusy(true); setResult(null);
    try {
      const d: any = await upload(`/wms/api/import/${type}`, { uri: a.uri, name: a.name, type: a.mimeType || 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' }, type === 'products' ? { group } : {});
      setResult(`Thêm: ${d.added ?? 0} · Bỏ qua: ${d.skipped ?? 0} · Lỗi: ${d.errors ?? 0}${d.message ? '\n' + d.message : ''}`);
    } catch (e: any) { Alert.alert('Import thất bại', e.message); }
    finally { setBusy(false); }
  }
  return (
    <Screen>
      <T color={t.text2}>Dùng đúng template Excel của hệ thống. Xóa các dòng ví dụ (màu xanh) trước khi import. Mã trùng sẽ bị bỏ qua.</T>
      <Chips label="Loại dữ liệu" value={type} onChange={v => { setType(v); setResult(null); }} options={TYPES.filter(x => x.value !== 'users' || me?.role === 'admin')} />
      {type === 'products' ? <Chips label="Nhóm sản phẩm" value={group} onChange={setGroup} options={[{ value: 'A', label: 'A – có serial' }, { value: 'B', label: 'B – số lượng' }, { value: 'C', label: 'C – cáp' }, { value: 'D', label: 'D – thuê bao' }]} /> : null}
      <Btn kind="ghost" icon="download" title="Tải template Excel" onPress={() => openFile(cfg.tpl)} />
      <Btn icon="cloud-upload" title={'Chọn file & import ' + cfg.label.toLowerCase()} loading={busy} onPress={pick} />
      {result ? <Card><H>Kết quả</H><T>{result}</T></Card> : null}
    </Screen>
  );
}
