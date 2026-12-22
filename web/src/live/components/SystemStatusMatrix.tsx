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
import type { NvidiaGpuInfo, SystemComponentStatus, SystemStatusResponse } from '../types';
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
          <HardwareCapabilityMeta component={component} />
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

function parseNvidiaGpus(raw: unknown): NvidiaGpuInfo[] {
  if (!Array.isArray(raw)) return [];
  const out: NvidiaGpuInfo[] = [];
  for (const item of raw) {
    if (!item || typeof item !== 'object') continue;
    const obj = item as Record<string, unknown>;
    if (typeof obj.name !== 'string' || !obj.name.trim()) continue;
    out.push({
      index: typeof obj.index === 'number' && Number.isFinite(obj.index) ? obj.index : out.length,
      name: obj.name.trim(),
      compute_cap: typeof obj.compute_cap === 'string' ? obj.compute_cap : '',
      vram_mb: typeof obj.vram_mb === 'number' && Number.isFinite(obj.vram_mb) ? obj.vram_mb : 0,
      driver_version: typeof obj.driver_version === 'string' ? obj.driver_version : '',
      architecture: typeof obj.architecture === 'string' ? obj.architecture : '',
      tier: typeof obj.tier === 'string' ? obj.tier : '',
      nvenc_gen: typeof obj.nvenc_gen === 'number' && Number.isFinite(obj.nvenc_gen) ? obj.nvenc_gen : 0,
      nvenc_engines:
        typeof obj.nvenc_engines === 'number' && Number.isFinite(obj.nvenc_engines)
          ? obj.nvenc_engines
          : 0,
      supports_hevc: Boolean(obj.supports_hevc),
      supports_av1: Boolean(obj.supports_av1),
      ...(typeof obj.supports_bframes_hint === 'boolean'
        ? { supports_bframes_hint: obj.supports_bframes_hint }
        : {}),
      recommended_max_sessions:
        typeof obj.recommended_max_sessions === 'number' &&
        Number.isFinite(obj.recommended_max_sessions)
          ? obj.recommended_max_sessions
          : 0,
    });
  }
  return out;
}

function formatTierLabel(tier: string): string {
  const clean = tier.trim();
  if (!clean || clean.toLowerCase() === 'none') return '';
  if (!clean.includes('_') && /[A-Z]/.test(clean)) return clean;
  return clean
    .split(/[_\s-]+/)
    .filter(Boolean)
    .map((part) => {
      const upper = part.toUpperCase();
      if (['GTX', 'RTX', 'NVENC', 'GPU', 'CPU', 'MPS', 'AMD', 'QSV', 'VAAPI'].includes(upper)) {
        return upper;
      }
      if (/^\d+[a-z]*$/i.test(part)) return upper;
      return part.charAt(0).toUpperCase() + part.slice(1).toLowerCase();
    })
    .join(' ');
}

function formatCodecLabel(codec: string): string {
  const c = codec.trim().toLowerCase();
  if (c === 'h264' || c === 'avc') return 'H.264';
  if (c === 'hevc' || c === 'h265') return 'HEVC';
  if (c === 'av1') return 'AV1';
  return codec.trim().toUpperCase();
}

function formatVramGb(vramMb: number): string {
  const gb = vramMb / 1024;
  return `${gb >= 10 ? gb.toFixed(0) : gb.toFixed(1)} GB VRAM`;
}

function HardwareCapabilityMeta({ component }: { component: SystemComponentStatus }) {
  const detail = component.detail;
  if (!detail || typeof detail !== 'object') return null;

  if (component.id === 'gpu_cuda') {
    const gpus = parseNvidiaGpus(detail.gpus);
    const primaryGpu = gpus.find((g) => g.nvenc_engines > 0) ?? gpus[0];
    const candidateTier =
      typeof detail.primary_tier === 'string' && detail.primary_tier.trim()
        ? detail.primary_tier.trim()
        : primaryGpu?.tier ?? '';
    const rawTier = candidateTier.toLowerCase() === 'none' ? '' : candidateTier;
    const tierLabel = formatTierLabel(rawTier);
    const arch = formatTierLabel(primaryGpu?.architecture ?? '');
    const tierArchLabel =
      tierLabel && arch
        ? tierLabel.toLowerCase().includes(arch.toLowerCase())
          ? tierLabel
          : `${tierLabel} · ${arch}`
        : tierLabel || arch;

    const vramLabel = primaryGpu && primaryGpu.vram_mb > 0 ? formatVramGb(primaryGpu.vram_mb) : '';
    const driver =
      typeof detail.driver_version === 'string' && detail.driver_version.trim()
        ? detail.driver_version.trim()
        : primaryGpu?.driver_version?.trim() ?? '';
    const gpuCount =
      typeof detail.gpu_count === 'number' && Number.isFinite(detail.gpu_count)
        ? detail.gpu_count
        : gpus.length;

    const hasPills = Boolean(tierArchLabel || vramLabel || driver || gpuCount > 1);
    if (!hasPills && gpus.length <= 1) return null;

    return (
      <div className="mt-1.5 space-y-1.5 pl-4">
        {hasPills && (
          <div className="flex flex-wrap items-center gap-1.5 font-mono text-[11px] tabular">
            {tierArchLabel && (
              <span className="rounded border border-[var(--color-border-hairline)] bg-[var(--color-bg-raised)] px-1.5 py-0.5 font-medium text-[var(--color-text-primary)]">
                {tierArchLabel}
              </span>
            )}
            {vramLabel && (
              <span className="rounded bg-[var(--color-bg-base)] px-1.5 py-0.5 text-[var(--color-text-secondary)]">
                {vramLabel}
              </span>
            )}
            {driver && (
              <span className="rounded bg-[var(--color-bg-base)] px-1.5 py-0.5 text-[var(--color-text-muted)]">
                Driver {driver}
              </span>
            )}
            {gpuCount > 1 && (
              <span className="rounded bg-[var(--color-ok-soft)] px-1.5 py-0.5 font-medium text-[var(--color-ok)]">
                {gpuCount} GPUs
              </span>
            )}
          </div>
        )}

        {gpus.length > 1 && (
          <ul className="space-y-1 rounded-lg border border-[var(--color-border-hairline)] bg-[var(--color-bg-base)]/75 px-2.5 py-1.5 font-mono text-[11px] tabular">
            {gpus.map((gpu) => (
              <li
                key={`${gpu.index}-${gpu.name}`}
                className="flex flex-wrap items-center justify-between gap-x-2 gap-y-0.5"
              >
                <span className="min-w-0 truncate text-[var(--color-text-primary)]">
                  <span className="text-[var(--color-text-muted)]">#{gpu.index}</span> {gpu.name}
                </span>
                <span className="shrink-0 text-[var(--color-text-muted)]">
                  {[
                    gpu.vram_mb > 0 ? `${(gpu.vram_mb / 1024).toFixed(1)} GB` : '',
                    formatTierLabel(gpu.architecture),
                    gpu.nvenc_gen > 0
                      ? `NVENC G${gpu.nvenc_gen}${gpu.nvenc_engines > 0 ? `×${gpu.nvenc_engines}` : ''}`
                      : '',
                  ]
                    .filter(Boolean)
                    .join(' · ')}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
    );
  }

  if (component.id === 'video_encoder') {
    const gpus = parseNvidiaGpus(detail.gpus);
    const nvencGen =
      typeof detail.nvenc_gen === 'number' && Number.isFinite(detail.nvenc_gen) && detail.nvenc_gen > 0
        ? detail.nvenc_gen
        : 0;
    const nvencEngines =
      typeof detail.nvenc_engines === 'number' &&
      Number.isFinite(detail.nvenc_engines) &&
      detail.nvenc_engines > 0
        ? detail.nvenc_engines
        : 0;
    const supportedCodecs = Array.isArray(detail.supported_codecs)
      ? detail.supported_codecs
          .filter((c): c is string => typeof c === 'string' && c.trim().length > 0)
          .map((c) => c.trim().toLowerCase())
      : [];
    const configuredCodec =
      typeof detail.configured_codec === 'string' ? detail.configured_codec.trim().toLowerCase() : '';
    const configuredProfile =
      typeof detail.configured_profile === 'string' ? detail.configured_profile.trim() : '';
    const configuredGpuDevices = Array.isArray(detail.configured_gpu_devices)
      ? detail.configured_gpu_devices.filter((d): d is number => typeof d === 'number' && Number.isInteger(d))
      : [];
    const recommendedMaxWorkers =
      typeof detail.recommended_max_workers === 'number' &&
      Number.isFinite(detail.recommended_max_workers) &&
      detail.recommended_max_workers > 0
        ? detail.recommended_max_workers
        : 0;

    const totalGpuEngines = gpus.reduce((sum, g) => sum + (g.nvenc_engines > 0 ? g.nvenc_engines : 0), 0);

    const hasAny = Boolean(
      nvencGen > 0 ||
        supportedCodecs.length > 0 ||
        configuredProfile ||
        recommendedMaxWorkers > 0 ||
        configuredGpuDevices.length > 0 ||
        gpus.length > 1
    );
    if (!hasAny) return null;

    return (
      <div className="mt-1.5 flex flex-wrap items-center gap-1.5 pl-4 font-mono text-[11px] tabular">
        {nvencGen > 0 && (
          <span className="rounded border border-[var(--color-border-hairline)] bg-[var(--color-bg-raised)] px-1.5 py-0.5 font-medium text-[var(--color-text-primary)]">
            NVENC Gen {nvencGen}
            {nvencEngines > 0 ? ` · ${nvencEngines} ${nvencEngines === 1 ? 'engine' : 'engines'}` : ''}
          </span>
        )}
        {supportedCodecs.map((codec) => {
          const isActive = configuredCodec === codec;
          return (
            <span
              key={codec}
              className={`rounded px-1.5 py-0.5 font-medium ${
                isActive
                  ? 'border border-[var(--color-ok-border)] bg-[var(--color-ok-soft)] text-[var(--color-ok)]'
                  : 'bg-[var(--color-ok-soft)] text-[var(--color-ok)]'
              }`}
            >
              {formatCodecLabel(codec)}
            </span>
          );
        })}
        {configuredProfile && (
          <span className="rounded bg-[var(--color-bg-base)] px-1.5 py-0.5 text-[var(--color-text-secondary)]">
            Profile: {configuredProfile}
          </span>
        )}
        {recommendedMaxWorkers > 0 && (
          <span className="rounded bg-[var(--color-bg-base)] px-1.5 py-0.5 text-[var(--color-text-muted)]">
            Max {recommendedMaxWorkers} {recommendedMaxWorkers === 1 ? 'worker' : 'workers'}
          </span>
        )}
        {configuredGpuDevices.length > 0 && (
          <span className="rounded bg-[var(--color-bg-base)] px-1.5 py-0.5 text-[var(--color-text-secondary)]">
            GPUs: {configuredGpuDevices.join(', ')}
          </span>
        )}
        {gpus.length > 1 && (
          <span className="rounded bg-[var(--color-bg-raised)] px-1.5 py-0.5 text-[var(--color-text-secondary)]">
            {gpus.length}× GPUs{totalGpuEngines > 0 ? ` · ${totalGpuEngines} NVENC` : ''}
          </span>
        )}
      </div>
    );
  }

  return null;
}
