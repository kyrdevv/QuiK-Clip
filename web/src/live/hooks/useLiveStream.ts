import { useCallback, useEffect, useRef, useState } from 'react';
import type { ConnectionStatus, LiveSnapshot } from '../types';

export interface UseLiveStreamResult {
  snapshot: LiveSnapshot | null;
  connectionStatus: ConnectionStatus;
  lastUpdatedAt: number | null;
  error: string | null;
  refreshNow: () => Promise<void>;
}

const POLL_INTERVAL_MS = 2000;
const INITIAL_BACKOFF_MS = 1000;
const MAX_BACKOFF_MS = 10000;

export function useLiveStream(paused = false): UseLiveStreamResult {
  const [snapshot, setSnapshot] = useState<LiveSnapshot | null>(null);
  const [connectionStatus, setConnectionStatus] = useState<ConnectionStatus>('connecting');
  const [lastUpdatedAt, setLastUpdatedAt] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const esRef = useRef<EventSource | null>(null);
  const pollTimerRef = useRef<number | null>(null);
  const reconnectTimerRef = useRef<number | null>(null);
  const backoffRef = useRef<number>(INITIAL_BACKOFF_MS);
  const mountedRef = useRef<boolean>(true);
  const sseHealthyRef = useRef<boolean>(false);

  const applySnapshot = useCallback((data: LiveSnapshot) => {
    if (!mountedRef.current) return;
    setSnapshot(data);
    setLastUpdatedAt(Date.now());
    setError(null);
  }, []);

  const fetchSnapshot = useCallback(
    async (markAsPolling = false) => {
      try {
        const res = await fetch('/api/live', {
          headers: { Accept: 'application/json' },
          cache: 'no-store',
        });
        if (!res.ok) {
          throw new Error(`HTTP ${res.status}`);
        }
        const data = (await res.json()) as LiveSnapshot;
        applySnapshot(data);
        if (markAsPolling && !sseHealthyRef.current && mountedRef.current) {
          setConnectionStatus('polling');
        }
      } catch (err) {
        if (!mountedRef.current) return;
        const msg = err instanceof Error ? err.message : 'Unable to reach QuiK-Clip server';
        setError(msg);
      }
    },
    [applySnapshot]
  );

  const stopPolling = useCallback(() => {
    if (pollTimerRef.current !== null) {
      window.clearInterval(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  }, []);

  const startPolling = useCallback(() => {
    if (pollTimerRef.current !== null) return;
    void fetchSnapshot(true);
    pollTimerRef.current = window.setInterval(() => {
      void fetchSnapshot(true);
    }, POLL_INTERVAL_MS);
  }, [fetchSnapshot]);

  useEffect(() => {
    mountedRef.current = true;

    if (paused) {
      stopPolling();
      if (esRef.current) {
        esRef.current.close();
        esRef.current = null;
      }
      if (reconnectTimerRef.current !== null) {
        window.clearTimeout(reconnectTimerRef.current);
        reconnectTimerRef.current = null;
      }
      return;
    }

    const clearReconnect = () => {
      if (reconnectTimerRef.current !== null) {
        window.clearTimeout(reconnectTimerRef.current);
        reconnectTimerRef.current = null;
      }
    };

    const connectSSE = () => {
      if (!mountedRef.current) return;

      if (esRef.current) {
        esRef.current.close();
        esRef.current = null;
      }

      if (typeof EventSource === 'undefined') {
        startPolling();
        return;
      }

      try {
        const es = new EventSource('/api/events');
        esRef.current = es;

        const handlePayload = (event: MessageEvent<string>) => {
          try {
            const parsed = JSON.parse(event.data) as LiveSnapshot;
            sseHealthyRef.current = true;
            backoffRef.current = INITIAL_BACKOFF_MS;
            stopPolling();
            clearReconnect();
            setConnectionStatus('live');
            applySnapshot(parsed);
          } catch {
            // Ignore malformed keepalive frames
          }
        };

        es.addEventListener('live', handlePayload as EventListener);
        es.onmessage = handlePayload;

        es.onopen = () => {
          if (!mountedRef.current) return;
          sseHealthyRef.current = true;
          backoffRef.current = INITIAL_BACKOFF_MS;
          stopPolling();
          setConnectionStatus('live');
          setError(null);
        };

        es.onerror = () => {
          if (!mountedRef.current) return;
          sseHealthyRef.current = false;
          es.close();
          if (esRef.current === es) {
            esRef.current = null;
          }
          setConnectionStatus('reconnecting');
          startPolling();

          clearReconnect();
          const delay = backoffRef.current;
          backoffRef.current = Math.min(MAX_BACKOFF_MS, delay * 2);
          reconnectTimerRef.current = window.setTimeout(() => {
            connectSSE();
          }, delay);
        };
      } catch {
        setConnectionStatus('polling');
        startPolling();
      }
    };

    // Immediate HTTP hydration so UI never stalls while SSE handshakes
    void fetchSnapshot(false);
    connectSSE();

    return () => {
      mountedRef.current = false;
      sseHealthyRef.current = false;
      stopPolling();
      clearReconnect();
      if (esRef.current) {
        esRef.current.close();
        esRef.current = null;
      }
    };
  }, [paused, applySnapshot, fetchSnapshot, startPolling, stopPolling]);

  const refreshNow = useCallback(async () => {
    await fetchSnapshot(false);
  }, [fetchSnapshot]);

  return {
    snapshot,
    connectionStatus,
    lastUpdatedAt,
    error,
    refreshNow,
  };
}
