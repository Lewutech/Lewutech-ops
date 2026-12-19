import { useCallback, useEffect, useRef, useState } from 'react';
import { useFocusEffect } from 'expo-router';
import { api } from './api';

/** Gọi API GET, tự tải lại khi quay lại màn hình; trả {data, loading, error, reload}. */
export function useApi<T = any>(path: string | null) {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(!!path);
  const [error, setError] = useState<string | null>(null);
  const seq = useRef(0);
  const loaded = useRef(false);
  const load = useCallback(async () => {
    if (!path) return;
    const my = ++seq.current;
    setLoading(true); setError(null);
    try {
      const r = await api<T>(path);
      if (my === seq.current) { setData(r); loaded.current = true; }
    } catch (e: any) {
      if (my === seq.current) setError(e.message || 'Error');
    } finally {
      if (my === seq.current) setLoading(false);
    }
  }, [path]);
  useEffect(() => { load(); }, [load]);
  useFocusEffect(useCallback(() => { if (loaded.current) load(); }, [load]));
  return { data, loading, error, reload: load, setData };
}

/** Sắc thái theo trạng thái yêu cầu portal / ticket / hợp đồng */
export function reqTone(s?: string): 'accent' | 'warn' | 'good' | 'bad' | 'neutral' {
  switch (s) {
    case 'new': case 'open': return 'accent';
    case 'processing': case 'in_progress': case 'pending': case 'approved': return 'warn';
    case 'done': case 'resolved': case 'closed': case 'active': return 'good';
    case 'rejected': case 'cancelled': case 'expired': return 'bad';
    default: return 'neutral';
  }
}

export const TYPE_ICON: Record<string, any> = {
  purchase: 'cart', trial: 'flask', incident: 'warning', complaint: 'chatbox-ellipses', feedback: 'paper-plane',
};
