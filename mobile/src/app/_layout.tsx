import { Stack } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { AuthProvider } from '@/lib/auth';
import { PushManager } from '@/components/PushManager';
import { useTheme } from '@/lib/theme';
import { View } from 'react-native';
import { markActivity } from '@/lib/activity';

function RootStack() {
  const t = useTheme();
  return (
    <>
      <StatusBar style="auto" />
      <Stack screenOptions={{
        headerStyle: { backgroundColor: t.surface }, headerTintColor: t.text, headerTitleStyle: { fontWeight: '600', fontSize: 17 },
        headerShadowVisible: false,
        contentStyle: { backgroundColor: t.bg }, headerBackTitle: 'Quay lại',
      }}>
        <Stack.Screen name="(tabs)" options={{ headerShown: false }} />
        <Stack.Screen name="login" options={{ headerShown: false }} />
        <Stack.Screen name="scan" options={{ presentation: 'fullScreenModal', headerShown: false }} />
        <Stack.Screen name="wo/[id]" options={{ title: 'WO' }} />
        <Stack.Screen name="wo/complete" options={{ title: 'Nghiệm thu WO' }} />
        <Stack.Screen name="wo/incident" options={{ title: 'Hoàn tất xử lý sự cố' }} />
        <Stack.Screen name="stock" options={{ title: 'Tồn kho' }} />
        <Stack.Screen name="serial" options={{ title: 'Tra cứu serial' }} />
        <Stack.Screen name="transfers" options={{ title: 'Hàng chuyển đến' }} />
        <Stack.Screen name="stocktake/index" options={{ title: 'Kiểm kê kho' }} />
        <Stack.Screen name="stocktake/[id]" options={{ title: 'Phiếu kiểm kê' }} />
        <Stack.Screen name="inbound-po/index" options={{ title: 'Nhập kho theo PO' }} />
        <Stack.Screen name="inbound-po/[id]" options={{ title: 'Lập phiếu nhập' }} />
        <Stack.Screen name="customer/[id]" options={{ title: 'Khách hàng' }} />
        <Stack.Screen name="list/[kind]" options={{ title: 'Danh sách' }} />
        <Stack.Screen name="doc/[type]/[id]" options={{ title: 'Chi tiết' }} />
        <Stack.Screen name="notifications" options={{ title: 'Thông báo' }} />
        <Stack.Screen name="dashboard/[kind]" options={{ title: 'Dashboard' }} />
        <Stack.Screen name="form/pr" options={{ title: 'Tạo yêu cầu mua (PR)' }} />
        <Stack.Screen name="form/po" options={{ title: 'Tạo đơn đặt hàng (PO)' }} />
        <Stack.Screen name="proc/receive" options={{ title: 'Nhận hàng từ NCC' }} />
        <Stack.Screen name="proc/receive-po" options={{ title: 'Ghi nhận nhận hàng' }} />
        <Stack.Screen name="form/outbound" options={{ title: 'Xuất kho / điều chuyển' }} />
        <Stack.Screen name="form/customer" options={{ title: 'Khách hàng mới' }} />
        <Stack.Screen name="form/contact" options={{ title: 'Thêm liên hệ / địa điểm' }} />
        <Stack.Screen name="form/quotation" options={{ title: 'Tạo báo giá' }} />
        <Stack.Screen name="form/quote-items" options={{ title: 'Dịch vụ báo giá' }} />
        <Stack.Screen name="form/crm-wo" options={{ title: 'Tạo WO kinh doanh' }} />
        <Stack.Screen name="form/wo" options={{ title: 'Tạo WO kỹ thuật' }} />
        <Stack.Screen name="form/invoice" options={{ title: 'Lập hóa đơn NCC' }} />
        <Stack.Screen name="form/payment" options={{ title: 'Thanh toán NCC' }} />
        <Stack.Screen name="form/return" options={{ title: 'Trả hàng NCC' }} />
        <Stack.Screen name="form/inbound" options={{ title: 'Nhập kho thủ công' }} />
        <Stack.Screen name="subscriptions" options={{ title: 'Thuê bao đầu vào' }} />
        <Stack.Screen name="form/contract" options={{ title: 'Tạo hợp đồng' }} />
        <Stack.Screen name="contract/[id]" options={{ title: 'Hợp đồng' }} />
        <Stack.Screen name="revenue" options={{ title: 'Doanh thu' }} />
        <Stack.Screen name="rma" options={{ title: 'Bảo hành / RMA' }} />
        <Stack.Screen name="form/replace" options={{ title: 'Thay thiết bị' }} />
        <Stack.Screen name="import" options={{ title: 'Import Excel' }} />
        <Stack.Screen name="password" options={{ title: 'Đổi mật khẩu' }} />
        <Stack.Screen name="admin/[entity]" options={{ title: 'Danh mục' }} />
        <Stack.Screen name="admin/edit" options={{ title: 'Chi tiết' }} />
        <Stack.Screen name="admin/audit" options={{ title: 'Nhật ký hoạt động' }} />
        <Stack.Screen name="form/ticket" options={{ title: 'Tạo ticket' }} />
      </Stack>
    </>
  );
}

export default function RootLayout() {
  // Mọi lần chạm màn hình đều tính là thao tác (không chặn sự kiện của thành phần con)
  return (
    <View style={{ flex: 1 }} onStartShouldSetResponderCapture={() => { markActivity(); return false; }}>
      <AuthProvider><RootStack /><PushManager /></AuthProvider>
    </View>
  );
}
