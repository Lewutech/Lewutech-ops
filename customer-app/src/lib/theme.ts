import { useColorScheme } from 'react-native';

/** Bảng màu — đồng bộ với app nhân viên (mobile/src/lib/theme.ts) và portal web. */
const light = {
  bg: '#F5F6F8', surface: '#FFFFFF', surface2: '#F8FAFC', surface3: '#F1F5F9', border: '#E4E7EC', border2: '#D0D5DD',
  text: '#101828', text2: '#344054', muted: '#667085', dim: '#98A2B3',
  accent: '#1D5FD1', accentSoft: '#EEF4FF', good: '#12804A', goodSoft: '#ECFDF3', warn: '#B54708', warnSoft: '#FFFAEB',
  bad: '#C8322D', badSoft: '#FEF3F2', info: '#0E7090', infoSoft: '#ECFDFF', onAccent: '#FFFFFF',
};
const dark: typeof light = {
  bg: '#0C111D', surface: '#121826', surface2: '#171F2F', surface3: '#1D2638', border: '#263043', border2: '#344054',
  text: '#F2F4F7', text2: '#CDD5DF', muted: '#94A3B8', dim: '#667085',
  accent: '#5B9BFF', accentSoft: '#172A4A', good: '#3CCB7F', goodSoft: '#0F2E20', warn: '#FDB022', warnSoft: '#33260B',
  bad: '#F97066', badSoft: '#3A1A1A', info: '#22CCEE', infoSoft: '#0C2D36', onAccent: '#0C111D',
};
/** Bo góc / khoảng cách dùng chung */
export const R = { sm: 6, md: 10, lg: 12, xl: 16 };
export type Theme = typeof light;
export function useTheme(): Theme { return useColorScheme() === 'dark' ? dark : light; }

export function vnd(n?: number | null) { return Math.round(Number(n || 0)).toLocaleString('vi-VN'); }
export function dt(s?: string | null, withTime = false) {
  if (!s) return '—';
  const m = String(s).match(/^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{2}):(\d{2}))?/);
  if (!m) return String(s);
  return `${m[3]}/${m[2]}/${m[1]}` + (withTime && m[4] ? ` ${m[4]}:${m[5]}` : '');
}
