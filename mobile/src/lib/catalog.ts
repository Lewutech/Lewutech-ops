/** Cấu hình màn hình Quản trị & Danh mục (native) — mỗi mục dùng đúng API web hiện có. */
export type FieldType = 'text' | 'number' | 'money' | 'select' | 'ref' | 'bool' | 'password' | 'modules' | 'multiline';
export type Field = {
  name: string; label: string; type?: FieldType; required?: boolean; createOnly?: boolean; editOnly?: boolean; hint?: string;
  options?: { id: string; name: string }[];            // select tĩnh
  ref?: { entity: string; value: string; label: string; filter?: (row: any, form: any) => boolean }; // chọn từ danh mục khác
  metaOptions?: 'roles';                                // lấy từ /api/v1/admin/meta
  keyboard?: 'default' | 'email-address' | 'phone-pad' | 'numeric';
  default?: any;
};
export type Meta = { roles: { id: string; name: string; modules: string[] }[]; modules: { id: string; name: string }[]; is_admin: boolean; is_super: boolean; role: string; crm_settings: boolean; crm_catalog?: boolean };
export type Entity = {
  key: string; title: string; icon: string; group: string;
  allow: (m: Meta) => boolean;          // được xem mục này
  canWrite: (m: Meta) => boolean;       // được thêm / sửa
  create?: string; update?: (id: any) => string; updateMethod?: 'PUT' | 'POST';
  remove?: (id: any) => string; removeLabel?: string;
  reactivate?: (id: any) => { url: string; method: 'PUT' | 'POST'; body: any };
  fields: Field[];
  title_of: (r: any) => string; sub_of?: (r: any) => string;
  toBody?: (form: any, isNew: boolean) => any;
};

const STOCK_MODES = [{ id: 'serial', name: 'Theo serial' }, { id: 'qty', name: 'Theo số lượng' }, { id: 'cable', name: 'Theo chiều dài (cáp)' }, { id: 'subscription', name: 'Thuê bao' }];
const CYCLES = [{ id: 'monthly', name: 'Hàng tháng' }, { id: 'quarterly', name: 'Hàng quý' }, { id: 'yearly', name: 'Hàng năm' }, { id: 'one_time', name: 'Một lần' }];
const notTechSales = (m: Meta) => !['technician', 'noc', 'rma', 'team_leader', 'sales', 'sales_manager'].includes(m.role);
// Khớp API web: thêm/sửa Sản phẩm, Danh mục SP, NCC chỉ chặn tài khoản chỉ xem; xóa do máy chủ kiểm tra riêng.
const catalogWriter = (m: Meta) => notTechSales(m) && m.role !== 'viewer';
const crmWriter = (m: Meta) => ['admin', 'director', 'sales', 'sales_manager', 'team_leader', 'accountant', 'warehouse_central'].includes(m.role);
const activate = (base: string) => (id: any) => ({ url: `${base}/${id}`, method: 'PUT' as const, body: { activate: true } });

export const ENTITIES: Entity[] = [
  {
    key: 'users', title: 'Người dùng & phân quyền', icon: 'people', group: 'Hệ thống / Quản trị',
    allow: m => m.is_admin, canWrite: m => m.is_admin,
    create: '/wms/api/users', update: id => `/wms/api/users/${id}`, remove: id => `/wms/api/users/${id}`, removeLabel: 'Khóa tài khoản',
    reactivate: id => ({ url: `/wms/api/users/${id}/reactivate`, method: 'PUT', body: {} }),
    fields: [
      { name: 'username', label: 'Tên đăng nhập', required: true },
      { name: 'password', label: 'Mật khẩu', type: 'password', required: true, createOnly: true },
      { name: 'full_name', label: 'Họ tên', required: true },
      { name: 'role', label: 'Vai trò', type: 'select', metaOptions: 'roles', required: true },
      { name: 'warehouse_id', label: 'Kho được gán', type: 'ref', ref: { entity: 'warehouses', value: 'id', label: 'name' }, hint: 'Thủ kho chi nhánh / KTV / Trưởng nhóm: kho của mình' },
      { name: 'module_access', label: 'Phân hệ được dùng', type: 'modules' },
    ],
    title_of: r => r.full_name, sub_of: r => [r.username, r.role, r.warehouse_name].filter(Boolean).join(' · '),
  },
  {
    key: 'tax_rates', title: 'Thuế VAT', icon: 'calculator', group: 'Hệ thống / Quản trị',
    allow: m => m.is_admin, canWrite: m => m.is_admin,
    create: '/wms/api/tax-rates', update: id => `/wms/api/tax-rates/${id}`, remove: id => `/wms/api/tax-rates/${id}`, removeLabel: 'Ngừng dùng',
    reactivate: activate('/wms/api/tax-rates'),
    fields: [{ name: 'code', label: 'Mã', required: true }, { name: 'name', label: 'Tên', required: true }, { name: 'rate', label: 'Thuế suất (%)', type: 'number', required: true }],
    title_of: r => `${r.name} (${Number(r.rate)}%)`, sub_of: r => r.code,
  },
  {
    key: 'products', title: 'Sản phẩm / vật tư', icon: 'pricetag', group: 'Danh mục',
    allow: notTechSales, canWrite: catalogWriter,
    create: '/wms/api/products', update: id => `/wms/api/products/${id}`, remove: id => `/wms/api/products/${id}`, removeLabel: 'Xóa sản phẩm',
    fields: [
      { name: 'code', label: 'Mã (để trống = tự sinh)', createOnly: true },
      { name: 'name', label: 'Tên sản phẩm', required: true },
      { name: 'group_type', label: 'Nhóm sản phẩm', type: 'ref', required: true, ref: { entity: 'product_groups', value: 'code', label: 'name' } },
      { name: 'category_id', label: 'Danh mục', type: 'ref', ref: { entity: 'categories', value: 'id', label: 'name', filter: (r, f) => !f.group_type || r.group_type === f.group_type } },
      { name: 'uom', label: 'Đơn vị tính', type: 'ref', required: true, ref: { entity: 'uoms', value: 'name', label: 'name' }, default: 'cái' },
      { name: 'uom_secondary', label: 'Đơn vị phụ' },
    ],
    title_of: r => r.name, sub_of: r => [r.code, r.group_type, r.uom, r.category_name].filter(Boolean).join(' · '),
  },
  {
    key: 'categories', title: 'Danh mục sản phẩm', icon: 'folder', group: 'Danh mục',
    allow: notTechSales, canWrite: catalogWriter,
    create: '/wms/api/categories', update: id => `/wms/api/categories/${id}`, remove: id => `/wms/api/categories/${id}`, removeLabel: 'Ngừng dùng',
    fields: [
      { name: 'code', label: 'Mã', required: true }, { name: 'name', label: 'Tên', required: true },
      { name: 'group_type', label: 'Nhóm sản phẩm', type: 'ref', required: true, ref: { entity: 'product_groups', value: 'code', label: 'name' } },
      { name: 'description', label: 'Mô tả', type: 'multiline' },
    ],
    title_of: r => r.name, sub_of: r => [r.code, 'Nhóm ' + r.group_type].join(' · '),
  },
  {
    key: 'suppliers', title: 'Nhà cung cấp', icon: 'storefront', group: 'Danh mục',
    allow: notTechSales, canWrite: catalogWriter,
    create: '/wms/api/suppliers', update: id => `/wms/api/suppliers/${id}`, remove: id => `/wms/api/suppliers/${id}`, removeLabel: 'Ngừng giao dịch',
    fields: [
      { name: 'name', label: 'Tên nhà cung cấp', required: true }, { name: 'tax_code', label: 'Mã số thuế' },
      { name: 'contact_person', label: 'Người liên hệ' }, { name: 'phone', label: 'Điện thoại', keyboard: 'phone-pad' },
      { name: 'email', label: 'Email', keyboard: 'email-address' }, { name: 'address', label: 'Địa chỉ' }, { name: 'website', label: 'Website' },
    ],
    title_of: r => r.name, sub_of: r => [r.code, r.tax_code, r.phone].filter(Boolean).join(' · '),
  },
  {
    key: 'warehouses', title: 'Kho', icon: 'home', group: 'Danh mục',
    allow: notTechSales, canWrite: m => m.is_super,
    create: '/wms/api/warehouses', update: id => `/wms/api/warehouses/${id}`, remove: id => `/wms/api/warehouses/${id}`, removeLabel: 'Ngừng dùng kho',
    fields: [
      { name: 'code', label: 'Mã kho', required: true }, { name: 'name', label: 'Tên kho', required: true },
      { name: 'type', label: 'Loại kho', type: 'ref', required: true, ref: { entity: 'warehouse_types', value: 'code', label: 'name' } },
      { name: 'parent_id', label: 'Kho cha', type: 'ref', ref: { entity: 'warehouses', value: 'id', label: 'name' }, hint: 'Chỉ điều chuyển được giữa kho cha và kho con trực tiếp' },
      { name: 'address', label: 'Địa chỉ' },
    ],
    title_of: r => r.name, sub_of: r => [r.code, r.type, r.parent_name ? 'thuộc ' + r.parent_name : '', r.owner_name].filter(Boolean).join(' · '),
  },
  {
    key: 'product_groups', title: 'Nhóm sản phẩm', icon: 'apps', group: 'Danh mục',
    allow: m => m.is_super, canWrite: m => m.is_super,
    create: '/wms/api/product-groups', update: id => `/wms/api/product-groups/${id}`, remove: id => `/wms/api/product-groups/${id}`, removeLabel: 'Ngừng dùng',
    reactivate: activate('/wms/api/product-groups'),
    fields: [
      { name: 'code', label: 'Mã nhóm', required: true }, { name: 'name', label: 'Tên nhóm', required: true },
      { name: 'stock_mode', label: 'Cách theo dõi tồn', type: 'select', options: STOCK_MODES, required: true, default: 'qty' },
      { name: 'sort_order', label: 'Thứ tự', type: 'number' }, { name: 'description', label: 'Mô tả', type: 'multiline' },
    ],
    title_of: r => `${r.code} — ${r.name}`, sub_of: r => STOCK_MODES.find(x => x.id === r.stock_mode)?.name || r.stock_mode,
  },
  {
    key: 'uoms', title: 'Đơn vị tính', icon: 'resize', group: 'Danh mục',
    allow: m => m.is_super, canWrite: m => m.is_super,
    create: '/wms/api/uoms', update: id => `/wms/api/uoms/${id}`, remove: id => `/wms/api/uoms/${id}`, removeLabel: 'Ngừng dùng',
    reactivate: activate('/wms/api/uoms'),
    fields: [{ name: 'name', label: 'Tên đơn vị', required: true }, { name: 'sort_order', label: 'Thứ tự', type: 'number' }],
    title_of: r => r.name,
  },
  {
    key: 'warehouse_types', title: 'Loại kho', icon: 'pricetags', group: 'Danh mục',
    allow: m => m.is_super, canWrite: m => m.is_super,
    create: '/wms/api/warehouse-types', update: id => `/wms/api/warehouse-types/${id}`, remove: id => `/wms/api/warehouse-types/${id}`, removeLabel: 'Xóa loại kho',
    fields: [{ name: 'code', label: 'Mã (không dấu)', required: true, createOnly: true }, { name: 'name', label: 'Tên loại kho', required: true }],
    toBody: f => ({ code: f.code, label: f.name }),
    title_of: r => r.name, sub_of: r => r.code + (r.is_system ? ' · hệ thống' : ''),
  },
  {
    key: 'services', title: 'Dịch vụ', icon: 'briefcase', group: 'Danh mục',
    allow: m => !!m, canWrite: crmWriter,
    create: '/crm/api/services', update: id => `/crm/api/services/${id}`, remove: id => `/crm/api/services/${id}`, removeLabel: 'Ngừng cung cấp',
    fields: [
      { name: 'code', label: 'Mã dịch vụ', required: true }, { name: 'name', label: 'Tên dịch vụ', required: true },
      { name: 'group_id', label: 'Nhóm dịch vụ', type: 'ref', ref: { entity: 'service_groups', value: 'id', label: 'name' } },
      { name: 'spec', label: 'Thông số' }, { name: 'unit', label: 'Đơn vị', default: 'thuê bao' },
      { name: 'monthly_price', label: 'Giá theo chu kỳ (đ)', type: 'money' }, { name: 'setup_fee', label: 'Phí lắp đặt (đ)', type: 'money' },
      { name: 'default_discount_pct', label: 'Chiết khấu mặc định (%)', type: 'number' },
      { name: 'min_contract_months', label: 'Số tháng HĐ tối thiểu', type: 'number', default: '12' },
      { name: 'billing_cycle', label: 'Chu kỳ thanh toán', type: 'select', options: CYCLES, default: 'monthly' },
      { name: 'description', label: 'Mô tả', type: 'multiline' },
    ],
    title_of: r => r.name, sub_of: r => [r.code, r.group_name, r.monthly_price ? Number(r.monthly_price).toLocaleString('vi-VN') + ' đ' : ''].filter(Boolean).join(' · '),
  },
  {
    key: 'service_groups', title: 'Nhóm dịch vụ', icon: 'file-tray-stacked', group: 'Danh mục',
    allow: m => !!m, canWrite: crmWriter,
    create: '/crm/api/service-groups', update: id => `/crm/api/service-groups/${id}`, remove: id => `/crm/api/service-groups/${id}`, removeLabel: 'Ngừng dùng',
    fields: [
      { name: 'code', label: 'Mã (dùng ghép account WO)', required: true }, { name: 'name', label: 'Tên nhóm', required: true },
      { name: 'vat_rate', label: 'VAT (%)', type: 'number', default: '10' }, { name: 'is_telecom', label: 'Dịch vụ viễn thông (dùng hợp đồng mẫu)', type: 'bool', default: true },
      { name: 'sort_order', label: 'Thứ tự', type: 'number' }, { name: 'description', label: 'Mô tả', type: 'multiline' },
    ],
    title_of: r => r.name, sub_of: r => [r.code, `VAT ${Number(r.vat_rate ?? 10)}%`, r.is_telecom ? 'Viễn thông' : 'Không viễn thông'].join(' · '),
  },
  {
    key: 'provinces', title: 'Mã tỉnh / thành', icon: 'map', group: 'Danh mục',
    allow: m => !!m, canWrite: m => m.crm_settings,
    update: id => `/crm/api/province-codes/${id}`,
    fields: [{ name: 'code', label: 'Mã tỉnh (không dấu, dùng ghép account WO)', required: true }],
    title_of: r => r.name, sub_of: r => r.code ? 'Mã: ' + r.code : 'Chưa cấu hình mã',
  },
];

export const entity = (k: string) => ENTITIES.find(e => e.key === k);
