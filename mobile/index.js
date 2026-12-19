// File vào của app: đăng ký nhận thông báo Firebase khi app chạy nền / đã tắt,
// rồi chạy expo-router như bình thường.
import { registerBackgroundHandler } from './src/lib/push';

registerBackgroundHandler();

import 'expo-router/entry';
