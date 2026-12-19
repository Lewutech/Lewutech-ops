import { Alert, Linking } from 'react-native';
import { api, getServer } from './api';

/** Mở file Excel / Word / PDF / ảnh của hệ thống bằng trình duyệt điện thoại (link ký số, 5 phút). */
export async function openFile(path: string) {
  try {
    const r: any = await api('/api/v1/download-link', { body: { path } });
    await Linking.openURL(getServer() + r.url);
  } catch (e: any) { Alert.alert('Không mở được file', e.message); }
}
