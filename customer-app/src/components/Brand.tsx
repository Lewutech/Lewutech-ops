import { Image, Pressable, View } from 'react-native';
import { absUrl } from '@/lib/api';
import { useI18n } from '@/lib/i18n';
import { useTheme } from '@/lib/theme';
import { T } from './ui';

/** Logo + tên công ty lấy từ Cấu hình chung trên web (đổi logo không cần build lại app). */
export function BrandHeader({ onLongPress, compact }: { onLongPress?: () => void; compact?: boolean }) {
  const { cfg, t } = useI18n();
  const th = useTheme();
  const b = cfg?.brand || {};
  const size = compact ? 44 : 64;
  return (
    <Pressable onLongPress={onLongPress} delayLongPress={1500} style={{ alignItems: 'center', gap: 8, marginBottom: compact ? 4 : 18 }}>
      {b.logo_url && b.logo_ext !== 'svg' ? (
        <Image source={{ uri: absUrl(b.logo_url) }} style={{ width: size * 2.6, height: size, resizeMode: 'contain' }} accessibilityLabel={b.company_short} />
      ) : (
        <View style={{ width: size, height: size, borderRadius: 16, backgroundColor: th.accent, alignItems: 'center', justifyContent: 'center' }}>
          <T size={compact ? 18 : 24} weight="800" color="#fff">{b.initials || 'LW'}</T>
        </View>
      )}
      {!compact ? <>
        <T size={22} weight="800">{b.company_short || 'LewuTech'}</T>
        <T size={13} color={th.muted}>{t('app.tagline')}</T>
      </> : null}
    </Pressable>
  );
}

/** Chọn ngôn ngữ (danh sách do quản trị cấu hình trên web) */
export function LangSwitch() {
  const { cfg, lang, setLang } = useI18n();
  const th = useTheme();
  const langs = cfg?.languages?.length ? cfg.languages : [{ code: 'vi', name: 'Tiếng Việt' }, { code: 'en', name: 'English' }];
  return (
    <View style={{ flexDirection: 'row', justifyContent: 'center', gap: 8, flexWrap: 'wrap' }}>
      {langs.map(l => (
        <Pressable key={l.code} onPress={() => setLang(l.code)} hitSlop={6}
          style={{ paddingHorizontal: 10, paddingVertical: 5, borderRadius: 6, borderWidth: 1,
            borderColor: l.code === lang ? th.accent : th.border2, backgroundColor: l.code === lang ? th.accentSoft : 'transparent' }}>
          <T size={12} weight={l.code === lang ? '600' : '400'} color={l.code === lang ? th.accent : th.text2}>{l.name}</T>
        </Pressable>
      ))}
    </View>
  );
}
