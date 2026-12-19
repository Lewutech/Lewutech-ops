import { useEffect, useState } from 'react';
import { Alert, KeyboardAvoidingView, Platform, Pressable, ScrollView, View } from 'react-native';
import { router, useLocalSearchParams, useNavigation } from 'expo-router';
import * as DocumentPicker from 'expo-document-picker';
import * as ImagePicker from 'expo-image-picker';
import { Ionicons } from '@expo/vector-icons';
import { Picked, postForm } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { useI18n } from '@/lib/i18n';
import { R, useTheme } from '@/lib/theme';
import { TYPE_ICON } from '@/lib/useApi';
import { Btn, Field, H, Segmented, T } from '@/components/ui';

export default function NewRequest() {
  const p = useLocalSearchParams<{ type?: string }>();
  const nav = useNavigation();
  const { me } = useAuth();
  const { t, cfg, typeLabel } = useI18n();
  const th = useTheme();
  const types = cfg?.request_types?.map(x => x.code) || ['purchase', 'trial', 'incident', 'complaint', 'feedback'];
  const [type, setType] = useState(types.includes(p.type || '') ? p.type! : 'purchase');
  const [f, setF] = useState<Record<string, string>>({ site_address: me?.address || '' });
  const [file, setFile] = useState<Picked | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const set = (k: string) => (v: string) => setF(o => ({ ...o, [k]: v }));
  useEffect(() => { nav.setOptions({ title: typeLabel(type) }); }, [type, nav, typeLabel]);

  const withService = type === 'purchase' || type === 'trial';
  const withSite = withService || type === 'incident';
  const services = cfg?.services || [];

  async function pickPhoto(camera: boolean) {
    const perm = camera ? await ImagePicker.requestCameraPermissionsAsync() : await ImagePicker.requestMediaLibraryPermissionsAsync();
    if (!perm.granted) return;
    const r = camera ? await ImagePicker.launchCameraAsync({ quality: 0.6 })
      : await ImagePicker.launchImageLibraryAsync({ mediaTypes: ['images'], quality: 0.6 });
    if (r.canceled || !r.assets?.[0]) return;
    const a = r.assets[0];
    setFile({ uri: a.uri, name: a.fileName || `photo-${Date.now()}.jpg`, type: a.mimeType || 'image/jpeg' });
  }
  async function pickFile() {
    const r = await DocumentPicker.getDocumentAsync({ copyToCacheDirectory: true, multiple: false });
    if (r.canceled || !r.assets?.[0]) return;
    const a = r.assets[0];
    if ((a.size || 0) > 10 * 1024 * 1024) { Alert.alert('', '≤ 10 MB'); return; }
    setFile({ uri: a.uri, name: a.name, type: a.mimeType || 'application/octet-stream' });
  }

  async function submit() {
    setErr('');
    if (!f.subject?.trim() || !f.content?.trim()) { setErr(`${t('req.subject')} / ${t('req.content')} — ${t('common.required')}`); return; }
    setBusy(true);
    try {
      const r = await postForm<{ id: number; code: string; message: string }>('/requests', {
        type, subject: f.subject, content: f.content, service: withService ? f.service || '' : '', site_address: withSite ? f.site_address || '' : '',
      }, file);
      Alert.alert(`${t('app.sent_title')} · ${r.code}`, r.message);
      router.replace(`/request/${r.id}`);
    } catch (e: any) { setErr(e.message); }
    finally { setBusy(false); }
  }

  return (
    <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={{ flex: 1, backgroundColor: th.bg }} keyboardVerticalOffset={90}>
      <ScrollView contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }} keyboardShouldPersistTaps="handled">
        <Segmented value={type} onChange={setType} options={types.map(k => ({ value: k, label: typeLabel(k) }))} />
        {withService ? <>
          <Field label={t('req.service')} value={f.service || ''} onChangeText={set('service')} />
          {services.length ? <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 6 }}>
            {services.slice(0, 30).map(s => (
              <Pressable key={s} onPress={() => set('service')(s)} style={{ paddingHorizontal: 10, paddingVertical: 6, borderRadius: R.sm,
                backgroundColor: f.service === s ? th.accentSoft : th.surface, borderWidth: 1, borderColor: f.service === s ? th.accent : th.border }}>
                <T size={12} color={f.service === s ? th.accent : th.text2}>{s}</T></Pressable>))}
          </ScrollView> : null}
        </> : null}
        <Field label={t('req.subject') + ' *'} value={f.subject || ''} onChangeText={set('subject')} maxLength={255} />
        <Field label={t('req.content') + ' *'} value={f.content || ''} onChangeText={set('content')} multiline style={{ minHeight: 130 }} />
        {withSite ? <Field label={t('req.site')} value={f.site_address || ''} onChangeText={set('site_address')} multiline style={{ minHeight: 60 }} /> : null}

        <H icon="attach" sub={t('app.attach_hint')}>{t('req.attachment')}</H>
        {file ? (
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: th.surface, borderWidth: 1, borderColor: th.border, borderRadius: R.md, padding: 10 }}>
            <Ionicons name={file.type.startsWith('image/') ? 'image-outline' : 'document-outline'} size={20} color={th.accent} />
            <T style={{ flex: 1 }} numberOfLines={1}>{file.name}</T>
            <Btn small kind="ghost" title={t('app.remove')} onPress={() => setFile(null)} />
          </View>
        ) : (
          <View style={{ flexDirection: 'row', gap: 8, flexWrap: 'wrap' }}>
            <Btn small kind="secondary" icon="camera" title={t('app.attach_photo')} onPress={() => pickPhoto(true)} />
            <Btn small kind="secondary" icon="images" title={t('app.attach_library')} onPress={() => pickPhoto(false)} />
            <Btn small kind="secondary" icon="document" title={t('app.attach_file')} onPress={pickFile} />
          </View>
        )}
        {err ? <T color={th.bad} size={13}>{err}</T> : null}
        <Btn icon={(TYPE_ICON[type] || 'send') as any} title={t('req.submit')} onPress={submit} loading={busy} style={{ marginTop: 8 }} />
      </ScrollView>
    </KeyboardAvoidingView>
  );
}
