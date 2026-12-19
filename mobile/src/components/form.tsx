/** Thành phần dùng cho các form tạo mới: ô chọn có tìm kiếm, ô tiền có phân cách, ô ngày, dòng hàng. */
import React, { useEffect, useState } from 'react';
import { FlatList, KeyboardAvoidingView, Modal, Platform, Pressable, Text, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { api } from '@/lib/api';
import { useTheme, vnd } from '@/lib/theme';
import { Btn, Empty, Field, SearchBar, T } from './ui';

export type Opt = { id: any; name: string; code?: string; [k: string]: any };

function optLabel(o: Opt) { return o.code && o.code !== o.name ? `${o.code} — ${o.name}` : o.name; }

/** Hộp chọn: danh mục tĩnh (options) hoặc tải từ /api/v1/lookup/<source>. */
export function Picker({ label, value, onChange, source, params, options, placeholder, required, disabled, filter, renderSub, allowClear }: {
  label?: string; value: Opt | null; onChange: (o: Opt | null) => void; source?: string; params?: Record<string, any>;
  options?: Opt[]; placeholder?: string; required?: boolean; disabled?: boolean; filter?: (o: Opt) => boolean;
  renderSub?: (o: Opt) => string | undefined; allowClear?: boolean;
}) {
  const t = useTheme();
  const [open, setOpen] = useState(false);
  return (
    <View style={{ gap: 4 }}>
      {label ? <Text style={{ fontSize: 12, fontWeight: '600', color: t.muted }}>{label}{required ? ' *' : ''}</Text> : null}
      <Pressable disabled={disabled} onPress={() => setOpen(true)}
        style={{ backgroundColor: t.surface2, borderRadius: 10, borderWidth: 1, borderColor: t.border, paddingHorizontal: 12, minHeight: 44,
          flexDirection: 'row', alignItems: 'center', gap: 8, opacity: disabled ? 0.5 : 1 }}>
        <Text style={{ flex: 1, color: value ? t.text : t.muted, fontSize: 15, paddingVertical: 10 }} numberOfLines={2}>
          {value ? optLabel(value) : placeholder || 'Chọn...'}
        </Text>
        {value && allowClear ? <Pressable hitSlop={10} onPress={() => onChange(null)}><Ionicons name="close-circle" size={18} color={t.muted} /></Pressable>
          : <Ionicons name="chevron-down" size={18} color={t.muted} />}
      </Pressable>
      <PickerModal visible={open} title={label || placeholder || 'Chọn'} onClose={() => setOpen(false)} source={source} params={params}
        options={options} filter={filter} renderSub={renderSub} onPick={o => { onChange(o); setOpen(false); }} />
    </View>
  );
}

export function PickerModal({ visible, title, onClose, onPick, source, params, options, filter, renderSub }: {
  visible: boolean; title: string; onClose: () => void; onPick: (o: Opt) => void; source?: string; params?: Record<string, any>;
  options?: Opt[]; filter?: (o: Opt) => boolean; renderSub?: (o: Opt) => string | undefined;
}) {
  const t = useTheme();
  const insets = useSafeAreaInsets();
  const [q, setQ] = useState('');
  const [rows, setRows] = useState<Opt[] | null>(options || null);
  const [err, setErr] = useState<string | null>(null);
  const pkey = JSON.stringify(params || {});
  useEffect(() => {
    if (!visible) return;
    if (options) { setRows(options); return; }
    if (!source) return;
    setErr(null);
    const h = setTimeout(async () => {
      try {
        const qs = new URLSearchParams({ q, ...(params || {}) } as any).toString();
        const r: any = await api(source.startsWith('/') ? `${source}${source.includes('?') ? '&' : '?'}${qs}` : `/api/v1/lookup/${source}?${qs}`);
        const list = Array.isArray(r) ? r : r.data || [];
        setRows(list.map((o: any) => (o.name == null ? { ...o, name: o.serial ?? o.code ?? o.label ?? String(o.id) } : o)));
      } catch (e: any) { setErr(e.message); }
    }, rows ? 300 : 0);
    return () => clearTimeout(h);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [visible, q, source, pkey, options]);
  const norm = (s: string) => s.normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/đ/g, 'd').replace(/Đ/g, 'D').toLowerCase();
  const list = (rows || []).filter(o => (!filter || filter(o)) && (!options || !q.trim() || norm(optLabel(o) + ' ' + (renderSub?.(o) || '')).includes(norm(q.trim()))));
  return (
    <Modal visible={visible} animationType="slide" onRequestClose={onClose} presentationStyle="pageSheet">
      <View style={{ flex: 1, backgroundColor: t.bg, paddingTop: Platform.OS === 'android' ? insets.top + 8 : 14, paddingHorizontal: 14, gap: 10 }}>
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
          <T size={17} weight="800" style={{ flex: 1 }} numberOfLines={1}>{title}</T>
          <Pressable onPress={onClose} hitSlop={10}><Ionicons name="close" size={26} color={t.text} /></Pressable>
        </View>
        <SearchBar value={q} onChangeText={setQ} placeholder="Gõ để tìm (không cần dấu)" />
        {err ? <Empty error={err} /> : !rows ? <Empty loading /> : (
          <FlatList data={list} keyExtractor={(o, i) => String(o.id ?? i)} keyboardShouldPersistTaps="handled"
            contentContainerStyle={{ gap: 6, paddingBottom: insets.bottom + 30 }}
            ListEmptyComponent={<Empty text="Không có lựa chọn phù hợp" />}
            renderItem={({ item }) => (
              <Pressable onPress={() => onPick(item)} style={({ pressed }) => ({ backgroundColor: pressed ? t.surface2 : t.surface, borderRadius: 10, padding: 12, borderWidth: 1, borderColor: t.border })}>
                <T weight="600">{item.name}</T>
                {item.code || renderSub?.(item) ? <T size={12} color={t.muted}>{[item.code, renderSub?.(item)].filter(Boolean).join(' · ')}</T> : null}
              </Pressable>
            )} />
        )}
      </View>
    </Modal>
  );
}

/** Danh mục tĩnh dạng chip (ít lựa chọn). */
export function Chips<V extends string>({ label, value, options, onChange }: { label?: string; value: V; options: { value: V; label: string }[]; onChange: (v: V) => void }) {
  const t = useTheme();
  return (
    <View style={{ gap: 4 }}>
      {label ? <Text style={{ fontSize: 12, fontWeight: '600', color: t.muted }}>{label}</Text> : null}
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
        {options.map(o => {
          const on = o.value === value;
          return <Pressable key={o.value} onPress={() => onChange(o.value)}
            style={{ paddingHorizontal: 12, paddingVertical: 8, borderRadius: 20, backgroundColor: on ? t.accent : t.surface, borderWidth: 1, borderColor: on ? t.accent : t.border }}>
            <Text style={{ color: on ? '#fff' : t.text2, fontWeight: '600', fontSize: 13 }}>{o.label}</Text></Pressable>;
        })}
      </View>
    </View>
  );
}

/** Ô tiền: hiển thị 1.250.000, giá trị trả ra là chuỗi số thuần. */
export function MoneyField({ label, value, onChange, placeholder }: { label?: string; value: string; onChange: (v: string) => void; placeholder?: string }) {
  const shown = value ? Number(value).toLocaleString('vi-VN') : '';
  return <Field label={label} value={shown} placeholder={placeholder || '0'} keyboardType="number-pad"
    onChangeText={s => onChange(s.replace(/[^\d]/g, '').replace(/^0+(?=\d)/, ''))} />;
}

export function NumField({ label, value, onChange, placeholder, style }: { label?: string; value: string; onChange: (v: string) => void; placeholder?: string; style?: any }) {
  return <Field label={label} value={value} placeholder={placeholder || '0'} keyboardType="decimal-pad" style={style}
    onChangeText={s => onChange(s.replace(',', '.').replace(/[^\d.]/g, ''))} />;
}

export function today(offsetDays = 0) {
  const d = new Date(Date.now() + offsetDays * 86400000);
  const p = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

/** Ô ngày dạng YYYY-MM-DD kèm nút nhanh. */
export function DateField({ label, value, onChange, quick = [0, 1, 3, 7] }: { label?: string; value: string; onChange: (v: string) => void; quick?: number[] }) {
  return (
    <View style={{ gap: 6 }}>
      <Field label={label ? label + ' (YYYY-MM-DD)' : undefined} value={value} onChangeText={onChange} autoCapitalize="none" placeholder="YYYY-MM-DD" keyboardType="numbers-and-punctuation" />
      <View style={{ flexDirection: 'row', gap: 6, flexWrap: 'wrap' }}>
        {quick.map(n => <Btn key={n} small kind="ghost" title={n === 0 ? 'Hôm nay' : `+${n} ngày`} onPress={() => onChange(today(n))} />)}
        {value ? <Btn small kind="ghost" title="Xóa" onPress={() => onChange('')} /> : null}
      </View>
    </View>
  );
}

export type Line = { product: Opt; quantity: string; unit_price: string };

/** Bảng dòng hàng cho PR / PO. */
export function LinesEditor({ lines, setLines, withPrice = true }: { lines: Line[]; setLines: (l: Line[]) => void; withPrice?: boolean }) {
  const t = useTheme();
  const [open, setOpen] = useState(false);
  const total = lines.reduce((s, l) => s + Number(l.quantity || 0) * Number(l.unit_price || 0), 0);
  const upd = (i: number, patch: Partial<Line>) => setLines(lines.map((l, j) => j === i ? { ...l, ...patch } : l));
  return (
    <View style={{ gap: 8 }}>
      {lines.map((l, i) => (
        <View key={i} style={{ backgroundColor: t.surface, borderRadius: 12, borderWidth: 1, borderColor: t.border, padding: 12, gap: 8 }}>
          <View style={{ flexDirection: 'row', gap: 8, alignItems: 'flex-start' }}>
            <View style={{ flex: 1 }}>
              <T weight="700">{l.product.name}</T>
              <T size={12} color={t.muted}>{l.product.code}{l.product.uom ? ' · ' + l.product.uom : ''}</T>
            </View>
            <Pressable hitSlop={10} onPress={() => setLines(lines.filter((_, j) => j !== i))}><Ionicons name="trash-outline" size={20} color={t.bad} /></Pressable>
          </View>
          <View style={{ flexDirection: 'row', gap: 8 }}>
            <View style={{ flex: 1 }}><NumField label="Số lượng" value={l.quantity} onChange={v => upd(i, { quantity: v })} /></View>
            {withPrice ? <View style={{ flex: 1.4 }}><MoneyField label="Đơn giá (chưa VAT)" value={l.unit_price} onChange={v => upd(i, { unit_price: v })} /></View> : null}
          </View>
        </View>
      ))}
      <Btn kind="ghost" icon="add-circle" title="Thêm mặt hàng" onPress={() => setOpen(true)} />
      {withPrice && lines.length ? <T weight="700" style={{ textAlign: 'right' }}>Cộng tiền hàng: {vnd(total)} đ</T> : null}
      <PickerModal visible={open} title="Chọn mặt hàng" source="products" onClose={() => setOpen(false)}
        renderSub={o => o.uom}
        onPick={o => { setOpen(false); if (lines.some(l => l.product.id === o.id)) return; setLines([...lines, { product: o, quantity: '1', unit_price: '' }]); }} />
    </View>
  );
}

export function FormScreen({ children }: { children: React.ReactNode }) {
  return <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>{children}</KeyboardAvoidingView>;
}
