/** Ghi nhận người dùng đang thao tác (chạm màn hình, gõ phím) — dùng cho tự đăng xuất khi không sử dụng. */
let last = Date.now();
const subs = new Set<() => void>();
export function markActivity() {
  const n = Date.now();
  if (n - last < 2000) { last = n; return; }
  last = n;
  subs.forEach(f => f());
}
export function lastActivity() { return last; }
export function setLastActivity(v: number) { last = v; }
export function onActivity(f: () => void) { subs.add(f); return () => { subs.delete(f); }; }
