import { router } from 'expo-router';
import * as Linking from 'expo-linking';
import { absUrl } from './api';

/** Đổi đường dẫn web (link_url của thông báo) sang màn hình tương ứng trên app. */
export function openLink(url?: string | null, type?: string | null) {
  if (type && ['pr_submitted', 'crm_wo_pending', 'quote_pending', 'contract_pending', 'invoice_pending'].includes(type)) { router.push('/approvals'); return; }
  if (!url) { router.push('/notifications'); return; }
  // Trao đổi nội bộ chưa có màn hình trên app → mở trang chat trên trình duyệt
  if (/^\/chat/.test(url)) { Linking.openURL(absUrl(url)); return; }
  const m: [RegExp, (x: string) => string][] = [
    [/^\/wms\/workorders\/(\d+)/, x => `/wo/${x}`],
    [/^\/crm\/quotations\/(\d+)/, x => `/doc/quotation/${x}`],
    [/^\/crm\/contracts\/(\d+)/, x => `/contract/${x}`],
    [/^\/crm\/work-orders\/(\d+)/, x => `/doc/crm_wo/${x}`],
    [/^\/ticket\/(\d+)/, x => `/doc/ticket/${x}`],
    [/^\/wms\/movements\/(\d+)/, x => `/doc/movement/${x}`],
    [/^\/wms\/movements\?inbound_po/, () => '/inbound-po'],
    [/^\/wms\/movements/, () => '/transfers'],
    [/^\/wms\/procurement/, () => '/procurement'],
    [/^\/wms\/stock/, () => '/stock'],
    [/^\/wms\/rma/, () => '/rma'],
    [/^\/notifications/, () => '/notifications'],
  ];
  for (const [re, to] of m) { const r = url.match(re); if (r) { router.push(to(r[1]) as any); return; } }
  router.push('/notifications');
}
