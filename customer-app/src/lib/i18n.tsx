/**
 * Ngôn ngữ & cấu hình từ máy chủ (GET /config): thương hiệu, danh sách ngôn ngữ, bản dịch, loại yêu cầu, dịch vụ.
 * Bản dịch của máy chủ (Cấu hình chung › Ngôn ngữ trên web) ghi đè bản mặc định trong app, nên quản trị đổi câu chữ
 * hoặc thêm ngôn ngữ mới không cần build lại app. Ngôn ngữ mới thiếu chuỗi → dùng tiếng Anh.
 */
import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { api, getLang, loadSession, setLang as storeLang } from './api';

type Opt = { code: string; label: string };
export type Brand = {
  company_name?: string; company_name_en?: string; company_short?: string; company_tagline?: string; company_hotline?: string;
  company_phone?: string; company_email?: string; company_website?: string; company_address?: string; initials?: string; logo_url?: string | null; logo_ext?: string | null;
};
type Config = {
  lang: string; brand: Brand; languages: { code: string; name: string }[]; strings: Record<string, string>;
  request_types: Opt[]; statuses: Opt[]; services: string[]; email_verification: boolean;
};

/** Chuỗi riêng của app (máy chủ có thể ghi đè nếu khai báo cùng khóa). Khóa trùng với portal web dùng bản của máy chủ. */
const LOCAL: Record<'vi' | 'en', Record<string, string>> = {
  vi: {
    'nav.home': 'Trang chủ', 'nav.requests': 'Yêu cầu của tôi', 'nav.contracts': 'Hợp đồng', 'nav.tickets': 'Sự cố / hỗ trợ',
    'nav.profile': 'Tài khoản', 'nav.login': 'Đăng nhập', 'nav.register': 'Đăng ký', 'nav.logout': 'Đăng xuất',
    'auth.email': 'Email', 'auth.password': 'Mật khẩu', 'auth.password2': 'Nhập lại mật khẩu', 'auth.full_name': 'Họ và tên',
    'auth.phone': 'Số điện thoại', 'auth.company': 'Công ty / tổ chức', 'auth.tax_code': 'Mã số thuế', 'auth.address': 'Địa chỉ',
    'auth.agree': 'Tôi đồng ý với điều khoản sử dụng và chính sách bảo mật', 'auth.submit_register': 'Tạo tài khoản',
    'auth.submit_login': 'Đăng nhập', 'auth.forgot': 'Quên mật khẩu?', 'auth.reset_send': 'Gửi liên kết đặt lại',
    'req.new': 'Gửi yêu cầu mới', 'req.type': 'Loại yêu cầu', 'req.service': 'Dịch vụ quan tâm', 'req.subject': 'Tiêu đề',
    'req.content': 'Nội dung chi tiết', 'req.site': 'Địa chỉ lắp đặt / sử dụng', 'req.attachment': 'Tệp đính kèm',
    'req.submit': 'Gửi yêu cầu', 'req.status': 'Trạng thái', 'req.code': 'Mã yêu cầu', 'req.date': 'Ngày gửi',
    'req.reply': 'Phản hồi từ chúng tôi', 'req.empty': 'Bạn chưa gửi yêu cầu nào.', 'rating.title': 'Đánh giá chất lượng xử lý',
    'st.new': 'Mới', 'st.processing': 'Đang xử lý', 'st.done': 'Đã xử lý', 'st.rejected': 'Từ chối',
    'common.save': 'Lưu', 'common.cancel': 'Hủy', 'common.back': 'Quay lại', 'common.required': 'Bắt buộc', 'common.hotline': 'Hotline',
    'app.welcome': 'Xin chào', 'app.quick': 'Bạn cần hỗ trợ gì?', 'app.recent': 'Yêu cầu gần đây', 'app.all': 'Tất cả',
    'app.see_all': 'Xem tất cả', 'app.retry': 'Thử lại', 'app.no_account': 'Chưa có tài khoản?', 'app.have_account': 'Đã có tài khoản?',
    'app.resend': 'Gửi lại email xác nhận', 'app.services': 'Dịch vụ của tôi', 'app.not_linked_title': 'Chưa liên kết hợp đồng',
    'app.not_linked': 'Tài khoản của bạn chưa được liên kết với hồ sơ khách hàng. Sau khi chúng tôi xác nhận, hợp đồng và lịch sử hỗ trợ sẽ hiện ở đây.',
    'app.contract_until': 'Hiệu lực đến', 'app.no_contracts': 'Chưa có hợp đồng.', 'app.no_tickets': 'Chưa có yêu cầu hỗ trợ kỹ thuật.',
    'app.attach_photo': 'Chụp ảnh', 'app.attach_library': 'Chọn ảnh', 'app.attach_file': 'Chọn tệp', 'app.remove': 'Bỏ',
    'app.attach_hint': 'PDF, ảnh, Word, Excel — tối đa 10 MB', 'app.open_attachment': 'Mở tệp đính kèm',
    'app.ticket_linked': 'Đã chuyển thành ticket kỹ thuật', 'app.rate_send': 'Gửi đánh giá', 'app.rated': 'Cảm ơn bạn đã đánh giá!',
    'app.rating_comment': 'Góp ý thêm (không bắt buộc)', 'app.language': 'Ngôn ngữ', 'app.profile_edit': 'Thông tin cá nhân',
    'app.change_password': 'Đổi mật khẩu', 'app.current_password': 'Mật khẩu hiện tại', 'app.new_password': 'Mật khẩu mới',
    'app.saved': 'Đã lưu', 'app.contact': 'Liên hệ', 'app.call': 'Gọi hotline', 'app.website': 'Trang web',
    'app.logout_confirm': 'Đăng xuất khỏi thiết bị này?', 'app.version': 'Phiên bản', 'app.server': 'Máy chủ',
    'app.change_server': 'Đổi máy chủ', 'app.pw_rule': 'Tối thiểu 8 ký tự, gồm chữ và số', 'app.sent_title': 'Đã gửi',
    'app.notif': 'Thông báo', 'app.notif_off': 'Chưa bật thông báo', 'app.notif_on': 'Đã bật thông báo về yêu cầu của bạn',
    'app.processing_ticket': 'Mã ticket', 'app.updated': 'Cập nhật', 'app.forgot_title': 'Đặt lại mật khẩu',
    'app.forgot_hint': 'Nhập email đã đăng ký, chúng tôi sẽ gửi liên kết đặt mật khẩu mới.', 'app.tagline': 'Cổng dịch vụ khách hàng',
    'app.value': 'Giá trị', 'app.priority': 'Ưu tiên', 'app.created': 'Ngày tạo', 'app.resolved': 'Hoàn tất',
    'tk.open': 'Mới tiếp nhận', 'tk.assigned': 'Đã phân công', 'tk.in_progress': 'Đang xử lý', 'tk.pending': 'Chờ phản hồi',
    'tk.resolved': 'Đã khắc phục', 'tk.closed': 'Đã đóng', 'tk.cancelled': 'Đã hủy',
    'ct.active': 'Đang hiệu lực', 'ct.approved': 'Đã duyệt', 'ct.expired': 'Hết hạn',
  },
  en: {
    'nav.home': 'Home', 'nav.requests': 'My requests', 'nav.contracts': 'Contracts', 'nav.tickets': 'Support tickets',
    'nav.profile': 'Account', 'nav.login': 'Sign in', 'nav.register': 'Sign up', 'nav.logout': 'Sign out',
    'auth.email': 'Email', 'auth.password': 'Password', 'auth.password2': 'Confirm password', 'auth.full_name': 'Full name',
    'auth.phone': 'Phone', 'auth.company': 'Company / organization', 'auth.tax_code': 'Tax code', 'auth.address': 'Address',
    'auth.agree': 'I agree to the terms of use and privacy policy', 'auth.submit_register': 'Create account',
    'auth.submit_login': 'Sign in', 'auth.forgot': 'Forgot password?', 'auth.reset_send': 'Send reset link',
    'req.new': 'New request', 'req.type': 'Request type', 'req.service': 'Service of interest', 'req.subject': 'Subject',
    'req.content': 'Details', 'req.site': 'Installation / service address', 'req.attachment': 'Attachment',
    'req.submit': 'Send request', 'req.status': 'Status', 'req.code': 'Request ID', 'req.date': 'Sent on',
    'req.reply': 'Our response', 'req.empty': 'You have not sent any requests yet.', 'rating.title': 'Rate our service',
    'st.new': 'New', 'st.processing': 'In progress', 'st.done': 'Resolved', 'st.rejected': 'Rejected',
    'common.save': 'Save', 'common.cancel': 'Cancel', 'common.back': 'Back', 'common.required': 'Required', 'common.hotline': 'Hotline',
    'app.welcome': 'Hello', 'app.quick': 'How can we help?', 'app.recent': 'Recent requests', 'app.all': 'All',
    'app.see_all': 'See all', 'app.retry': 'Retry', 'app.no_account': "Don't have an account?", 'app.have_account': 'Already have an account?',
    'app.resend': 'Resend verification email', 'app.services': 'My services', 'app.not_linked_title': 'Not linked yet',
    'app.not_linked': 'Your account is not linked to a customer record yet. Once we confirm it, your contracts and support history will appear here.',
    'app.contract_until': 'Valid until', 'app.no_contracts': 'No contracts yet.', 'app.no_tickets': 'No support tickets yet.',
    'app.attach_photo': 'Take photo', 'app.attach_library': 'Choose photo', 'app.attach_file': 'Choose file', 'app.remove': 'Remove',
    'app.attach_hint': 'PDF, image, Word, Excel — up to 10 MB', 'app.open_attachment': 'Open attachment',
    'app.ticket_linked': 'Converted to a support ticket', 'app.rate_send': 'Send rating', 'app.rated': 'Thanks for your feedback!',
    'app.rating_comment': 'Comments (optional)', 'app.language': 'Language', 'app.profile_edit': 'Personal details',
    'app.change_password': 'Change password', 'app.current_password': 'Current password', 'app.new_password': 'New password',
    'app.saved': 'Saved', 'app.contact': 'Contact', 'app.call': 'Call hotline', 'app.website': 'Website',
    'app.logout_confirm': 'Sign out from this device?', 'app.version': 'Version', 'app.server': 'Server',
    'app.change_server': 'Change server', 'app.pw_rule': 'At least 8 characters with letters and digits', 'app.sent_title': 'Sent',
    'app.notif': 'Notifications', 'app.notif_off': 'Notifications are off', 'app.notif_on': 'You will be notified about your requests',
    'app.processing_ticket': 'Ticket', 'app.updated': 'Updated', 'app.forgot_title': 'Reset password',
    'app.forgot_hint': 'Enter your registered email and we will send you a link to set a new password.', 'app.tagline': 'Customer service portal',
    'app.value': 'Value', 'app.priority': 'Priority', 'app.created': 'Created', 'app.resolved': 'Resolved',
    'tk.open': 'Received', 'tk.assigned': 'Assigned', 'tk.in_progress': 'In progress', 'tk.pending': 'Awaiting reply',
    'tk.resolved': 'Resolved', 'tk.closed': 'Closed', 'tk.cancelled': 'Cancelled',
    'ct.active': 'Active', 'ct.approved': 'Approved', 'ct.expired': 'Expired',
  },
};

type Ctx = {
  ready: boolean; lang: string; cfg: Config | null; error: string;
  t: (k: string, fb?: string) => string;
  setLang: (l: string) => Promise<void>;
  reload: () => Promise<void>;
  typeLabel: (c: string) => string; statusLabel: (c: string) => string;
};
const I18nCtx = createContext<Ctx>({} as Ctx);
export const useI18n = () => useContext(I18nCtx);

export function I18nProvider({ children }: { children: React.ReactNode }) {
  const [ready, setReady] = useState(false);
  const [cfg, setCfg] = useState<Config | null>(null);
  const [lang, setLangState] = useState('vi');
  const [error, setError] = useState('');

  const reload = useCallback(async () => {
    try {
      const r = await api<Config>('/config');
      setCfg(r); setError('');
      if (!getLang()) setLangState(r.lang);
    } catch (e: any) { setError(e.message || 'Error'); }
  }, []);

  useEffect(() => {
    (async () => {
      const s = await loadSession();
      if (s.lang) setLangState(s.lang);
      await reload();
      setReady(true);
    })();
  }, [reload]);

  const setLang = useCallback(async (l: string) => {
    await storeLang(l); setLangState(l);
    await reload();
  }, [reload]);

  const v = useMemo<Ctx>(() => {
    const base = LOCAL[lang === 'vi' ? 'vi' : 'en'];
    const srv = cfg && cfg.lang === lang ? cfg.strings : {};
    const t = (k: string, fb?: string) => srv[k] || base[k] || fb || k;
    const typeLabel = (c: string) => cfg?.request_types.find(x => x.code === c)?.label || t('req.type.' + c, c);
    const statusLabel = (c: string) => t('st.' + c, c);
    return { ready, lang, cfg, error, t, setLang, reload, typeLabel, statusLabel };
  }, [ready, lang, cfg, error, setLang, reload]);

  return <I18nCtx.Provider value={v}>{children}</I18nCtx.Provider>;
}
