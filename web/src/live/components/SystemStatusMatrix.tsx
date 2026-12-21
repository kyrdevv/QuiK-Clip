import { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Copy,
  Cpu,
  HardDrive,
  Loader2,
  Radio,
  RefreshCw,
  Server,
  Terminal,
  XCircle,
} from 'lucide-react';
import { buildDemoSystemStatus } from '../data/demoSnapshot';
import type { SystemComponentStatus, SystemStatusResponse } from '../types';
import { formatRelativeTime } from '../utils/format';

export interface SystemStatusMatrixProps {
  demoMode: boolean;
}

const CATEGORIES: {
  id: SystemComponentStatus['category'];
  label: string;
  icon: typeof Server;
}[] = [
  { id: 'services', label: 'Services', icon: Server },
  { id: 'hardware', label: 'Hardware & GPU', icon: Cpu },
  { id: 'tools', label: 'CLI & Models', icon: Terminal },
  { id: 'storage', label: 'Storage & Config', icon: HardDrive },
];

export default function SystemStatusMatrix({ demoMode }: SystemStatusMatrixProps) {
  const [statusData, setStatusData] = useState<SystemStatusResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [refreshing, setRefreshing] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [copiedUrl, setCopiedUrl] = useState(false);

  const loadStatus = useCallback(
    async (forceRefresh = false) => {
      if (demoMode) {
        setStatusData(buildDemoSystemStatus());
        setLoading(false);
        setRefreshing(false);
        setError(null);
        return;
      }

      if (forceRefresh) {
        setRefreshing(true);
      } else {
        setLoading(true);
      }
      setError(null);

      try {
        const res = await fetch(forceRefresh ? '/api/status?refresh=1' : '/api/status', {
          cache: 'no-store',
        });
        if (!res.ok) {
          throw new Error(`Status endpoint returned HTTP ${res.status}`);
        }
        const data = (await res.json()) as SystemStatusResponse;
        setStatusData(data);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Unable to fetch system status');
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [demoMode]
  );

  useEffect(() => {
    void loadStatus(false);
  }, [loadStatus]);

  const handleCopyMcpUrl = async (url: string) => {
    try {
      await navigator.clipboard.writeText(url);
    } catch {
      // ignore clipboard fallback
    }
    setCopiedUrl(true);
    window.setTimeout(() => setCopiedUrl(false), 1600);
  };

  const overallMeta =
    statusData?.overall === 'ok'
      ? {
          label: 'ALL SYSTEMS OPERATIONAL',
          badgeClass:
            'border-[var(--color-ok-border)] bg-[var(--color-ok-soft)] text-[var(--color-ok)]',
          Icon: CheckCircle2,
        }
      : statusData?.overall === 'degraded'
        ? {
            label: 'DEGRADED',
            badgeClass:
              'border-[var(--color-warn-border)] bg-[var(--color-warn-soft)] text-[var(--color-warn)]',
            Icon: AlertTriangle,
          }
        : {
            label: 'ACTION NEEDED',
            badgeClass:
              'border-[var(--color-down-border)] bg-[var(--color-down-soft)] text-[var(--color-down-text)]',
            Icon: XCircle,
          };

  const OverallIcon = overallMeta.Icon;
  const mcp = statusData?.mcp;

  return (
    <section
      aria-label="Live System and FastAPI MCP Health Matrix"
      className="surface-card divide-y divide-[var(--color-border-hairline)] rounded-2xl"
    >
      {/* Top Status Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 p-4 sm:p-5">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2.5">
            <h2 className="font-display text-lg font-semibold tracking-[-0.02em] text-[var(--color-text-primary)]">
              Live System & MCP Health
            </h2>
            {statusData && (
              <span
                className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-0.5 font-mono text-xs font-semibold ${overallMeta.badgeClass}`}
              >
                <OverallIcon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>{overallMeta.label}</span>
              </span>
            )}
          </div>
          <p className="font-mono text-xs text-[var(--color-text-muted)] tabular">
            {statusData ? (
              <>
                v{statusData.version} · {statusData.install_mode} · Checked{' '}
                {formatRelativeTime(statusData.checked_at)}
              </>
            ) : (
              'Probing local services, CUDA/NVENC encoder, CLI dependencies, and storage...'
            )}
          </p>
        </div>

        <button
          type="button"
          onClick={() => void loadStatus(true)}
          disabled={loading || refreshing}
          className="btn-secondary inline-flex h-9 items-center gap-2 rounded-lg px-3.5 font-mono text-xs font-medium"
        >
          {refreshing || loading ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
          ) : (
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
          )}
          <span>{refreshing ? 'Probing...' : 'Refresh Status'}</span>
        </button>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-center gap-2 bg-[var(--color-down-soft)] px-5 py-3 text-xs text-[var(--color-down-text)]"
        >
          <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      {/* Highlighted FastAPI / MCP Live Connection Panel */}
      {mcp && (
        <div className="bg-[var(--color-bg-raised)]/40 p-4 sm:p-5">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="space-y-1.5">
              <div className="flex flex-wrap items-center gap-2">
                <Radio
                  className={`h-4 w-4 shrink-0 ${
                    mcp.state === 'agent_connected'
                      ? 'text-[var(--color-ok)]'
                      : mcp.state === 'server_ready'
                        ? 'text-[var(--color-warn)]'
                        : 'text-[var(--color-down-text)]'
                  }`}
                  aria-hidden="true"
                />
                <span className="font-display text-sm font-semibold text-[var(--color-text-primary)]">
                  FastAPI / MCP Live Connection
                </span>
                <span
                  className={`rounded px-2 py-0.5 font-mono text-xs font-medium ${
                    mcp.http_reachable
                      ? 'bg-[var(--color-ok-soft)] text-[var(--color-ok)]'
                      : mcp.server_running
                        ? 'bg-[var(--color-warn-soft)] text-[var(--color-warn)]'
                        : 'bg-[var(--color-down-soft)] text-[var(--color-down-text)]'
                  }`}
                >
                  {mcp.http_reachable
                    ? '/health REACHABLE'
                    : mcp.server_running
                      ? 'STDIO ACTIVE'
                      : 'OFFLINE'}
                </span>
              </div>

              <div className="flex flex-wrap items-center gap-x-4 gap-y-1 font-mono text-xs text-[var(--color-text-secondary)] tabular">
                <span>
                  Transport: <strong className="text-[var(--color-text-primary)]">{mcp.transport || 'stdio'}</strong>
                </span>
                <span>
                  Latency:{' '}
                  <strong className="text-[var(--color-ok)]">
                    {mcp.http_latency_ms != null ? `${mcp.http_latency_ms.toFixed(1)} ms` : '—'}
                  </strong>
                </span>
                <span>
                  Agents:{' '}
                  <strong className="text-[var(--color-text-primary)]">{mcp.connected_agents}</strong>
                </span>
                <span>
                  PIDs:{' '}
                  <strong className="text-[var(--color-text-primary)]">
                    {mcp.active_server_pids.length > 0 ? mcp.active_server_pids.join(', ') : 'none'}
                  </strong>
                </span>
                {mcp.last_tool && (
                  <span>
                    Last Tool: <strong className="text-[var(--color-text-primary)]">{mcp.last_tool}</strong>
                  </span>
                )}
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <code className="rounded-lg bg-[var(--color-bg-base)] px-2.5 py-1.5 font-mono text-xs text-[var(--color-text-primary)]">
                {mcp.mcp_url}
              </code>
              <button
                type="button"
                onClick={() => void handleCopyMcpUrl(mcp.mcp_url)}
                className="btn-secondary inline-flex h-8 items-center gap-1.5 rounded-lg px-2.5 font-mono text-xs"
              >
                {copiedUrl ? (
                  <>
                    <Check className="h-3.5 w-3.5 text-[var(--color-ok)]" aria-hidden="true" />
                    <span className="text-[var(--color-ok)]">Copied</span>
                  </>
                ) : (
                  <>
                    <Copy className="h-3.5 w-3.5 text-[var(--color-text-muted)]" aria-hidden="true" />
                    <span>Copy URL</span>
                  </>
                )}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* 4-Category System Component Matrix (flat grouped columns, zero nested cards) */}
      <div className="p-4 sm:p-5">
        {loading && !statusData ? (
          <div className="flex items-center justify-center gap-2 py-10 font-mono text-xs text-[var(--color-text-muted)]">
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            <span>Running local health checks...</span>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            {CATEGORIES.map((cat) => {
              const Icon = cat.icon;
              const items = (statusData?.components ?? []).filter((c) => c.category === cat.id);
              return (
                <div key={cat.id} className="space-y-2.5">
                  <div className="flex items-center gap-2 border-b border-[var(--color-border-hairline)] pb-2">
                    <Icon className="h-4 w-4 text-[var(--color-text-muted)]" strokeWidth={1.75} aria-hidden="true" />
                    <h3 className="font-display text-sm font-semibold text-[var(--color-text-primary)]">
                      {cat.label}
                    </h3>
                    <span className="ml-auto font-mono text-xs text-[var(--color-text-muted)] tabular">
                      {items.filter((i) => i.status === 'ok').length}/{items.length} OK
                    </span>
                  </div>

                  {items.length === 0 ? (
                    <p className="py-2 text-xs text-[var(--color-text-muted)]">No checks reported.</p>
                  ) : (
                    <ul className="divide-y divide-[var(--color-border-hairline)]">
                      {items.map((comp) => (
                        <StatusComponentRow key={comp.id} component={comp} />
                      ))}
                    </ul>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </section>
  );
}

function StatusComponentRow({ component }: { component: SystemComponentStatus }) {
  const tone =
    component.status === 'ok'
      ? {
          dot: 'bg-[var(--color-ok)]',
          badge: 'bg-[var(--color-ok-soft)] text-[var(--color-ok)]',
          label: 'OK',
        }
      : component.status === 'degraded'
        ? {
            dot: 'bg-[var(--color-warn)]',
            badge: 'bg-[var(--color-warn-soft)] text-[var(--color-warn)]',
            label: 'DEGRADED',
          }
        : component.status === 'down'
          ? {
              dot: 'bg-[var(--color-down)]',
              badge: 'bg-[var(--color-down-soft)] text-[var(--color-down-text)]',
              label: 'DOWN',
            }
          : component.status === 'offline'
            ? {
                dot: 'bg-[var(--color-text-muted)]',
                badge: 'bg-[var(--color-bg-raised)] text-[var(--color-text-secondary)]',
                label: 'OFFLINE',
              }
            : {
                dot: 'bg-[var(--color-text-muted)]',
                badge: 'bg-[var(--color-bg-raised)] text-[var(--color-text-muted)]',
                label: 'OFF',
              };

  return (
    <li className="py-2.5">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <span className={`h-2 w-2 shrink-0 rounded-full ${tone.dot}`} aria-hidden="true" />
            <span className="text-sm font-medium text-[var(--color-text-primary)]">
              {component.label}
            </span>
          </div>
          <p className="mt-0.5 pl-4 font-mono text-xs text-[var(--color-text-secondary)] break-words">
            {component.summary}
          </p>
          {component.hint && (
            <p className="mt-1 pl-4 text-xs text-[var(--color-warn)]">
              Hint: {component.hint}
            </p>
          )}
        </div>
        <span
          className={`shrink-0 rounded px-2 py-0.5 font-mono text-xs font-medium ${tone.badge}`}
        >
          {tone.label}
        </span>
      </div>
    </li>
  );
}
