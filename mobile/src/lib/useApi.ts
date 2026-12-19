import { useCallback, useEffect, useRef, useState } from 'react';
import { useFocusEffect } from 'expo-router';
import { api } from './api';

/** Gọi API GET, tự tải lại khi màn hình được mở lại; trả về {data, loading, error, reload}. */
export function useApi<T = any>(path: string | null, opts: { refocus?: boolean } = { refocus: true }) {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(!!path);
  const [error, setError] = useState<string | null>(null);
  const seq = useRef(0);
  const load = useCallback(async () => {
    if (!path) return;
    const my = ++seq.current;
    setLoading(true); setError(null);
    try {
      const r = await api<any>(path);
      if (my === seq.current) setData((r && 'data' in r ? r.data : r) as T);
    } catch (e: any) {
      if (my === seq.current) setError(e.message || 'Lỗi');
    } finally {
      if (my === seq.current) setLoading(false);
    }
  }, [path]);
  useEffect(() => { load(); }, [load]);
  useFocusEffect(useCallback(() => { if (opts.refocus !== false && data) load(); // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [load]));
  return { data, loading, error, reload: load, setData };
}
