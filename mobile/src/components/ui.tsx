import React, { useState } from 'react';
import {
  ActivityIndicator, Platform, Pressable, RefreshControl, ScrollView, StyleSheet, Text, TextInput, TextInputProps, View, ViewStyle,
} from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { R, Theme, useTheme } from '@/lib/theme';
import { markActivity } from '@/lib/activity';

export type IconName = React.ComponentProps<typeof Ionicons>['name'];
export type Tone = 'neutral' | 'good' | 'warn' | 'bad' | 'accent' | 'info';

/** Dùng bản nét mảnh (-outline) của icon nếu có → toàn app đồng nhất 1 phong cách icon */
const GLYPHS: Record<string, number> = (Ionicons as any).glyphMap || {};
export function ol(name?: IconName): IconName | undefined {
  if (!name || /-(outline|sharp)$/.test(name)) return name;
  return (GLYPHS[name + '-outline'] != null ? name + '-outline' : name) as IconName;
}

/** Màu nền / chữ theo sắc thái trạng thái */
export function toneColors(t: Theme, tone: Tone = 'neutral'): [string, string] {
  switch (tone) {
    case 'good': return [t.goodSoft, t.good];
    case 'warn': return [t.warnSoft, t.warn];
    case 'bad': return [t.badSoft, t.bad];
    case 'accent': return [t.accentSoft, t.accent];
    case 'info': return [t.infoSoft, t.info];
    default: return [t.surface3, t.text2];
  }
}

const shadow = Platform.select<ViewStyle>({
  ios: { shadowColor: '#101828', shadowOpacity: 0.05, shadowRadius: 3, shadowOffset: { width: 0, height: 1 } },
  default: {},
});

export function Screen({ children, refreshing, onRefresh, padded = true, scroll = true }:
  { children: React.ReactNode; refreshing?: boolean; onRefresh?: () => void; padded?: boolean; scroll?: boolean }) {
  const t = useTheme();
  if (!scroll) return <View style={{ flex: 1, backgroundColor: t.bg, padding: padded ? 16 : 0 }}>{children}</View>;
  return (
    <ScrollView
      style={{ flex: 1, backgroundColor: t.bg }}
      contentContainerStyle={{ padding: padded ? 16 : 0, paddingBottom: 48, gap: 12 }}
      contentInsetAdjustmentBehavior="automatic"
      keyboardShouldPersistTaps="handled"
      refreshControl={onRefresh ? <RefreshControl refreshing={!!refreshing} onRefresh={onRefresh} tintColor={t.muted} colors={[t.accent]} /> : undefined}>
      {children}
    </ScrollView>
  );
}

/** Thẻ nội dung. Có thể kèm tiêu đề (icon + tên + phần phải) phân cách bằng đường kẻ. */
export function Card({ children, style, onPress, title, icon, right, subtitle }:
  { children?: React.ReactNode; style?: ViewStyle; onPress?: () => void; title?: string; icon?: IconName; right?: React.ReactNode; subtitle?: string }) {
  const t = useTheme();
  const base: ViewStyle = { backgroundColor: t.surface, borderColor: t.border, borderWidth: 1, borderRadius: R.lg, padding: 14, ...shadow };
  const head = title ? (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8, paddingBottom: 10, marginBottom: 4, borderBottomWidth: StyleSheet.hairlineWidth, borderColor: t.border }}>
      {icon ? <Ionicons name={ol(icon)!} size={17} color={t.muted} /> : null}
      <View style={{ flex: 1 }}>
        <Text style={{ fontSize: 14, fontWeight: '600', color: t.text }} numberOfLines={1}>{title}</Text>
        {subtitle ? <Text style={{ fontSize: 12, color: t.muted, marginTop: 1 }} numberOfLines={2}>{subtitle}</Text> : null}
      </View>
      {right}
    </View>
  ) : null;
  if (onPress) return <Pressable onPress={onPress} style={({ pressed }) => [base, pressed && { backgroundColor: t.surface2 }, style]}>{head}{children}</Pressable>;
  return <View style={[base, style]}>{head}{children}</View>;
}

/** Tiêu đề nhóm nội dung */
export function H({ children, sub, icon, right }: { children: React.ReactNode; sub?: string; icon?: IconName; right?: React.ReactNode }) {
  const t = useTheme();
  return (
    <View style={{ marginTop: 8, flexDirection: 'row', alignItems: 'flex-end', gap: 8 }}>
      <View style={{ flex: 1 }}>
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
          {icon ? <Ionicons name={ol(icon)!} size={14} color={t.muted} /> : null}
          <Text style={{ fontSize: 12, fontWeight: '600', color: t.muted, textTransform: 'uppercase', letterSpacing: 0.6 }}>{children}</Text>
        </View>
        {sub ? <Text style={{ fontSize: 12, color: t.muted, marginTop: 3, lineHeight: 17 }}>{sub}</Text> : null}
      </View>
      {right}
    </View>
  );
}

export function T({ children, size = 14, weight, color, style, numberOfLines, mono, selectable }:
  { children: React.ReactNode; size?: number; weight?: '400' | '500' | '600' | '700' | '800'; color?: string; style?: any; numberOfLines?: number; mono?: boolean; selectable?: boolean }) {
  const t = useTheme();
  const w = weight === '800' ? '700' : weight;
  return <Text selectable={selectable} numberOfLines={numberOfLines}
    style={[{ fontSize: size, fontWeight: w, color: color || t.text, lineHeight: Math.round(size * 1.4),
      fontVariant: ['tabular-nums'], fontFamily: mono ? (Platform.OS === 'ios' ? 'Menlo' : 'monospace') : undefined }, style]}>{children}</Text>;
}

/** Nhãn trạng thái: chấm màu + chữ */
export function Badge({ label, tone = 'neutral', icon, dot = true }: { label: string; tone?: Tone; icon?: IconName; dot?: boolean }) {
  const t = useTheme();
  const [bg, fg] = toneColors(t, tone);
  return (
    <View style={{ backgroundColor: bg, paddingHorizontal: 8, paddingVertical: 3, borderRadius: R.sm, alignSelf: 'flex-start', flexDirection: 'row', alignItems: 'center', gap: 5 }}>
      {icon ? <Ionicons name={ol(icon)!} size={12} color={fg} /> : dot ? <View style={{ width: 6, height: 6, borderRadius: 3, backgroundColor: fg }} /> : null}
      <Text style={{ color: fg, fontSize: 12, fontWeight: '600' }}>{label}</Text>
    </View>
  );
}

export function statusTone(s?: string): Tone {
  if (!s) return 'neutral';
  if (['completed', 'confirmed', 'approved', 'accepted', 'active', 'received', 'resolved', 'closed', 'converted'].includes(s)) return 'good';
  if (['pending', 'pending_approval', 'submitted', 'in_transit', 'draft', 'partial_received', 'pending_allocation', 'sent', 'verified'].includes(s)) return 'warn';
  if (['cancelled', 'rejected', 'expired', 'terminated'].includes(s)) return 'bad';
  return 'accent';
}

export function Btn({ title, onPress, kind = 'primary', icon, disabled, loading, small, style }:
  { title: string; onPress?: () => void; kind?: 'primary' | 'secondary' | 'ghost' | 'danger' | 'success'; icon?: IconName; disabled?: boolean; loading?: boolean; small?: boolean; style?: ViewStyle }) {
  const t = useTheme();
  const bg = kind === 'primary' ? t.accent : kind === 'danger' ? t.bad : kind === 'success' ? t.good : kind === 'secondary' ? t.accentSoft : t.surface;
  const fg = kind === 'ghost' ? t.text2 : kind === 'secondary' ? t.accent : t.onAccent;
  return (
    <Pressable disabled={disabled || loading} onPress={onPress} accessibilityRole="button"
      style={({ pressed }) => [{
        backgroundColor: bg, borderRadius: R.md, paddingVertical: small ? 7 : 11, paddingHorizontal: small ? 12 : 16, minHeight: small ? 36 : 46,
        flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 7,
        borderWidth: kind === 'ghost' ? 1 : 0, borderColor: t.border2, opacity: disabled ? 0.45 : pressed ? 0.85 : 1,
      }, kind !== 'ghost' && kind !== 'secondary' ? shadow : null, style]}>
      {loading ? <ActivityIndicator color={fg} /> : icon ? <Ionicons name={ol(icon)!} size={small ? 16 : 18} color={fg} /> : null}
      <Text style={{ color: fg, fontWeight: '600', fontSize: small ? 13 : 15 }} numberOfLines={1}>{title}</Text>
    </Pressable>
  );
}

export function Field({ label, ...p }: TextInputProps & { label?: string }) {
  const t = useTheme();
  const [focus, setFocus] = useState(false);
  return (
    <View style={{ gap: 6 }}>
      {label ? <Text style={{ fontSize: 13, fontWeight: '500', color: t.text2 }}>{label}</Text> : null}
      <TextInput placeholderTextColor={t.dim} {...p}
        onFocus={e => { setFocus(true); p.onFocus?.(e); }} onBlur={e => { setFocus(false); p.onBlur?.(e); }}
        onChangeText={v => { markActivity(); p.onChangeText?.(v); }}
        style={[{ backgroundColor: p.editable === false ? t.surface2 : t.surface, color: t.text, borderRadius: R.md, borderWidth: 1,
          borderColor: focus ? t.accent : t.border2, paddingHorizontal: 12, paddingVertical: 10, fontSize: 15, minHeight: 46 },
          p.multiline ? { minHeight: 88, textAlignVertical: 'top' } : null, p.style]} />
    </View>
  );
}

export function SearchBar({ value, onChangeText, placeholder, onScan }: { value: string; onChangeText: (s: string) => void; placeholder?: string; onScan?: () => void }) {
  const t = useTheme();
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
      <View style={{ flex: 1, flexDirection: 'row', alignItems: 'center', backgroundColor: t.surface, borderRadius: R.md, borderWidth: 1, borderColor: t.border2, paddingHorizontal: 12, minHeight: 44 }}>
        <Ionicons name="search-outline" size={18} color={t.muted} />
        <TextInput value={value} onChangeText={onChangeText} placeholder={placeholder || 'Tìm kiếm...'} placeholderTextColor={t.dim}
          autoCapitalize="none" autoCorrect={false} returnKeyType="search" clearButtonMode="while-editing"
          style={{ flex: 1, color: t.text, paddingVertical: 10, paddingHorizontal: 8, fontSize: 15 }} />
        {value && Platform.OS !== 'ios' ? <Pressable hitSlop={10} onPress={() => onChangeText('')}><Ionicons name="close-circle" size={18} color={t.dim} /></Pressable> : null}
      </View>
      {onScan ? <Pressable onPress={onScan} accessibilityLabel="Quét mã" style={{ backgroundColor: t.accent, borderRadius: R.md, width: 44, height: 44, alignItems: 'center', justifyContent: 'center' }}>
        <Ionicons name="scan-outline" size={20} color={t.onAccent} /></Pressable> : null}
    </View>
  );
}

/** Dòng thông tin: nhãn trái – giá trị phải (có thể kèm icon) */
export function Row({ label, value, mono, icon }: { label: string; value?: React.ReactNode; mono?: boolean; icon?: IconName }) {
  const t = useTheme();
  if (value == null || value === '' || value === '—') return null;
  return (
    <View style={{ flexDirection: 'row', paddingVertical: 9, gap: 10, borderBottomWidth: StyleSheet.hairlineWidth, borderColor: t.border, alignItems: 'flex-start' }}>
      <View style={{ width: 128, flexDirection: 'row', gap: 6, alignItems: 'center' }}>
        {icon ? <Ionicons name={ol(icon)!} size={15} color={t.dim} /> : null}
        <Text style={{ color: t.muted, fontSize: 13, flexShrink: 1 }}>{label}</Text>
      </View>
      {typeof value === 'string' || typeof value === 'number'
        ? <Text selectable style={{ flex: 1, color: t.text, fontSize: 14, fontWeight: '500', lineHeight: 20, fontVariant: ['tabular-nums'],
            fontFamily: mono ? (Platform.OS === 'ios' ? 'Menlo' : 'monospace') : undefined }}>{String(value)}</Text>
        : <View style={{ flex: 1 }}>{value}</View>}
    </View>
  );
}

/** Dòng thông tin ngắn có icon (dùng trong thẻ danh sách) */
export function InfoLine({ icon, text, color, numberOfLines = 1 }: { icon: IconName; text?: string | null; color?: string; numberOfLines?: number }) {
  const t = useTheme();
  if (!text) return null;
  return (
    <View style={{ flexDirection: 'row', gap: 6, alignItems: 'flex-start' }}>
      <Ionicons name={ol(icon)!} size={14} color={color || t.dim} style={{ marginTop: 2 }} />
      <Text style={{ flex: 1, color: color || t.text2, fontSize: 13, lineHeight: 18 }} numberOfLines={numberOfLines}>{text}</Text>
    </View>
  );
}

export type Info = { icon: IconName; text?: string | null; color?: string; lines?: number };

export function ListItem({ title, subtitle, meta, right, onPress, icon, badges, info, overline }:
  { title: string; subtitle?: string; meta?: string; right?: React.ReactNode; onPress?: () => void; icon?: IconName;
    badges?: React.ReactNode; info?: Info[]; overline?: string }) {
  const t = useTheme();
  return (
    <Pressable onPress={onPress} disabled={!onPress} style={({ pressed }) => ({
      backgroundColor: pressed ? t.surface2 : t.surface, borderRadius: R.lg, borderWidth: 1, borderColor: t.border,
      padding: 14, flexDirection: 'row', alignItems: info?.length ? 'flex-start' : 'center', gap: 12, ...shadow })}>
      {icon ? <View style={{ width: 38, height: 38, borderRadius: R.md, backgroundColor: t.accentSoft, alignItems: 'center', justifyContent: 'center' }}>
        <Ionicons name={ol(icon)!} size={19} color={t.accent} /></View> : null}
      <View style={{ flex: 1, gap: 3 }}>
        {overline ? <Text style={{ color: t.muted, fontSize: 12, fontWeight: '600', letterSpacing: 0.2, fontVariant: ['tabular-nums'] }} numberOfLines={1}>{overline}</Text> : null}
        <Text style={{ color: t.text, fontWeight: '600', fontSize: 15, lineHeight: 21 }} numberOfLines={2}>{title}</Text>
        {subtitle ? <Text style={{ color: t.text2, fontSize: 13, lineHeight: 18 }} numberOfLines={3}>{subtitle}</Text> : null}
        {badges ? <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: 3 }}>{badges}</View> : null}
        {info?.length ? <View style={{ gap: 4, marginTop: 6 }}>{info.map((i, k) => <InfoLine key={k} icon={i.icon} text={i.text} color={i.color} numberOfLines={i.lines || 1} />)}</View> : null}
        {meta ? <Text style={{ color: t.muted, fontSize: 12, marginTop: 1 }} numberOfLines={1}>{meta}</Text> : null}
      </View>
      {right}
      {onPress ? <Ionicons name="chevron-forward" size={18} color={t.dim} style={info?.length ? { marginTop: 2 } : undefined} /> : null}
    </Pressable>
  );
}

/** Ô số liệu (KPI) */
export function Stat({ label, value, icon, tone = 'accent', sub, onPress, style }:
  { label: string; value: React.ReactNode; icon?: IconName; tone?: Tone; sub?: string; onPress?: () => void; style?: ViewStyle }) {
  const t = useTheme();
  const [bg, fg] = toneColors(t, tone);
  return (
    <Pressable onPress={onPress} disabled={!onPress} style={({ pressed }) => [{ backgroundColor: pressed ? t.surface2 : t.surface, borderRadius: R.lg, borderWidth: 1,
      borderColor: t.border, padding: 14, gap: 10, ...shadow }, style]}>
      <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }}>
        {icon ? <View style={{ width: 32, height: 32, borderRadius: 8, backgroundColor: bg, alignItems: 'center', justifyContent: 'center' }}>
          <Ionicons name={ol(icon)!} size={17} color={fg} /></View> : <View />}
        {onPress ? <Ionicons name="arrow-forward" size={15} color={t.dim} /> : null}
      </View>
      <View>
        <Text style={{ fontSize: 24, fontWeight: '700', color: tone === 'bad' ? t.bad : t.text, fontVariant: ['tabular-nums'], letterSpacing: -0.3 }}>{value}</Text>
        <Text style={{ fontSize: 13, color: t.text2, marginTop: 2 }} numberOfLines={2}>{label}</Text>
        {sub ? <Text style={{ fontSize: 12, color: t.muted, marginTop: 2 }} numberOfLines={1}>{sub}</Text> : null}
      </View>
    </Pressable>
  );
}

/** Thông báo nổi bật trong trang (cảnh báo / thông tin) */
export function Notice({ tone = 'info', icon, title, text, onPress }: { tone?: Tone; icon?: IconName; title: string; text?: string; onPress?: () => void }) {
  const t = useTheme();
  const [bg, fg] = toneColors(t, tone);
  return (
    <Pressable onPress={onPress} disabled={!onPress} style={({ pressed }) => ({ backgroundColor: bg, borderRadius: R.lg, padding: 12, flexDirection: 'row', gap: 10,
      alignItems: 'center', borderWidth: 1, borderColor: fg + '33', opacity: pressed ? 0.85 : 1 })}>
      <Ionicons name={ol(icon) || (tone === 'bad' ? 'alert-circle-outline' : tone === 'warn' ? 'warning-outline' : 'information-circle-outline')} size={20} color={fg} />
      <View style={{ flex: 1 }}>
        <Text style={{ color: t.text, fontWeight: '600', fontSize: 14 }}>{title}</Text>
        {text ? <Text style={{ color: t.text2, fontSize: 13, marginTop: 2 }}>{text}</Text> : null}
      </View>
      {onPress ? <Ionicons name="chevron-forward" size={18} color={fg} /> : null}
    </Pressable>
  );
}

export function Empty({ text, loading, error, onRetry, icon }: { text?: string; loading?: boolean; error?: string | null; onRetry?: () => void; icon?: IconName }) {
  const t = useTheme();
  if (loading) return <View style={{ padding: 32, alignItems: 'center' }}><ActivityIndicator color={t.muted} /></View>;
  if (error) return (
    <View style={{ padding: 24, alignItems: 'center', gap: 10 }}>
      <View style={{ width: 48, height: 48, borderRadius: 24, backgroundColor: t.badSoft, alignItems: 'center', justifyContent: 'center' }}>
        <Ionicons name="cloud-offline-outline" size={24} color={t.bad} /></View>
      <Text style={{ color: t.text2, textAlign: 'center', fontSize: 14 }}>{error}</Text>
      {onRetry ? <Btn small kind="ghost" icon="refresh" title="Thử lại" onPress={onRetry} /> : null}
    </View>);
  return (
    <View style={{ padding: 32, alignItems: 'center', gap: 10 }}>
      <View style={{ width: 48, height: 48, borderRadius: 24, backgroundColor: t.surface3, alignItems: 'center', justifyContent: 'center' }}>
        <Ionicons name={ol(icon) || 'file-tray-outline'} size={22} color={t.muted} /></View>
      <Text style={{ color: t.muted, fontSize: 14, textAlign: 'center' }}>{text || 'Không có dữ liệu'}</Text>
    </View>
  );
}

export function Segmented<T extends string>({ value, options, onChange }: { value: T; options: { value: T; label: string }[]; onChange: (v: T) => void }) {
  const t = useTheme();
  return (
    <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 6 }}>
      {options.map(o => {
        const on = o.value === value;
        return <Pressable key={o.value} onPress={() => onChange(o.value)}
          style={{ paddingHorizontal: 12, height: 34, justifyContent: 'center', borderRadius: R.md, backgroundColor: on ? t.accentSoft : t.surface,
            borderWidth: 1, borderColor: on ? t.accent : t.border2 }}>
          <Text style={{ color: on ? t.accent : t.text2, fontWeight: on ? '600' : '500', fontSize: 13 }}>{o.label}</Text></Pressable>;
      })}
    </ScrollView>
  );
}
