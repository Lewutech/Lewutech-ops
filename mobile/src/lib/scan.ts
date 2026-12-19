/** Kênh trả kết quả quét mã từ màn hình /scan về màn hình đã mở nó. */
type Cb = (code: string) => void;
let pending: Cb | null = null;
export function expectScan(cb: Cb) { pending = cb; }
export function deliverScan(code: string) { const cb = pending; pending = null; cb?.(code); }
export function cancelScan() { pending = null; }
