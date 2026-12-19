import { Alert, Linking, View } from 'react-native';
import { router } from 'expo-router';
import Constants from 'expo-constants';
import { getServer } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { useI18n } from '@/lib/i18n';
import { pushAvailable } from '@/lib/push';
import { useTheme } from '@/lib/theme';
import { LangSwitch } from '@/components/Brand';
import { Btn, Card, H, ListItem, Notice, Row, Screen, T } from '@/components/ui';

export default function Account() {
  const { me, logout } = useAuth();
  const { t, cfg } = useI18n();
  const th = useTheme();
  const b = cfg?.brand || {};
  const hotline = b.company_hotline || b.company_phone;
  if (!me) return null;
  return (
    <Screen>
      <Card title={me.full_name} subtitle={me.email} icon="person-circle">
        <Row label={t('auth.phone')} value={me.phone || undefined} icon="call" />
        <Row label={t('auth.company')} value={me.company || undefined} icon="business" />
        <Row label={t('auth.tax_code')} value={me.tax_code || undefined} icon="receipt" mono />
        <Row label={t('auth.address')} value={me.address || undefined} icon="location" />
      </Card>
      <ListItem icon="create" title={t('app.profile_edit')} onPress={() => router.push('/profile')} />
      <ListItem icon="key" title={t('app.change_password')} onPress={() => router.push('/password')} />

      <H icon="language">{t('app.language')}</H>
      <LangSwitch />

      <H icon="notifications">{t('app.notif')}</H>
      <Notice tone={pushAvailable() ? 'good' : 'neutral'} title={pushAvailable() ? t('app.notif_on') : t('app.notif_off')} />

      {hotline || b.company_email || b.company_website ? <>
        <H icon="headset">{t('app.contact')}</H>
        <Card>
          {b.company_name ? <T weight="600" style={{ marginBottom: 6 }}>{b.company_name}</T> : null}
          <View style={{ gap: 8 }}>
            {hotline ? <Btn kind="secondary" icon="call" title={`${t('app.call')} ${hotline}`} onPress={() => Linking.openURL('tel:' + hotline.replace(/[^\d+]/g, ''))} /> : null}
            {b.company_email ? <Btn kind="ghost" icon="mail" title={b.company_email} onPress={() => Linking.openURL('mailto:' + b.company_email)} /> : null}
            {b.company_website ? <Btn kind="ghost" icon="globe" title={t('app.website')} onPress={() => Linking.openURL(b.company_website!)} /> : null}
          </View>
        </Card>
      </> : null}

      <Btn kind="danger" icon="log-out" title={t('nav.logout')} style={{ marginTop: 12 }}
        onPress={() => Alert.alert(t('nav.logout'), t('app.logout_confirm'), [
          { text: t('common.cancel'), style: 'cancel' }, { text: t('nav.logout'), style: 'destructive', onPress: logout }])} />
      <T size={11} color={th.muted} style={{ textAlign: 'center', marginTop: 8 }}>
        {t('app.version')} {Constants.expoConfig?.version} · {getServer().replace(/^https?:\/\//, '')}</T>
    </Screen>
  );
}
