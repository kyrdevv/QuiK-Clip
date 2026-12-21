import { Activity, Film, Flame, Layers } from 'lucide-react';
import { CountUp, SpotlightCard } from '@/components/reactbits';
import type { LiveSummary } from '../types';

export interface TelemetryStripProps {
  summary: LiveSummary;
}

export default function TelemetryStrip({ summary }: TelemetryStripProps) {
  const hasActive = summary.active_count > 0;
  const hasAvgVirality = summary.avg_virality != null && Number.isFinite(summary.avg_virality);
  const mcpConnected = summary.mcp_connected_count > 0;

  return (
    <section aria-label="Production Telemetry Summary" className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
      {/* 1. Active Production */}
      <SpotlightCard
        spotlightColor={hasActive ? '#FF0033' : '#9F9AB2'}
        intensity={hasActive ? 0.14 : 0.08}
        borderGlow={hasActive ? 0.5 : 0.25}
        className="rounded-xl border border-[var(--color-border-hairline)] p-4"
      >
        <div className="flex items-start justify-between gap-2">
          <span className="text-xs font-medium text-[var(--color-text-muted)]">Active Production</span>
          <Activity
            className={hasActive ? 'h-4 w-4 shrink-0 text-[var(--color-accent-text)]' : 'h-4 w-4 shrink-0 text-[var(--color-text-muted)]'}
            strokeWidth={1.75}
            aria-hidden="true"
          />
        </div>
        <div className="mt-2.5 flex items-baseline gap-2">
          <CountUp
            to={summary.active_count}
            duration={0.65}
            trigger="load"
            className="font-display text-3xl font-bold tracking-[-0.03em] text-[var(--color-text-primary)] tabular"
          />
          <span className="font-mono text-xs text-[var(--color-text-muted)] tabular">
            {summary.running_count} running / {summary.queued_count} queued
          </span>
        </div>
        <div className="mt-2.5 flex items-center gap-2 text-xs">
          {hasActive ? (
            <span className="inline-flex items-center gap-1.5 font-mono text-xs font-medium text-[var(--color-accent-text)]">
              <span className="rec-dot" aria-hidden="true" />
              Pipeline encoding locally
            </span>
          ) : (
            <span className="font-mono text-xs text-[var(--color-text-muted)]">
              Standby — ready for next ingest
            </span>
          )}
        </div>
      </SpotlightCard>

      {/* 2. Clips Produced */}
      <SpotlightCard
        spotlightColor="#10B981"
        intensity={0.12}
        borderGlow={0.35}
        className="rounded-xl border border-[var(--color-border-hairline)] p-4"
      >
        <div className="flex items-start justify-between gap-2">
          <span className="text-xs font-medium text-[var(--color-text-muted)]">Clips Produced</span>
          <Film className="h-4 w-4 shrink-0 text-[var(--color-verified-text)]" strokeWidth={1.75} aria-hidden="true" />
        </div>
        <div className="mt-2.5 flex items-baseline gap-2">
          <CountUp
            to={summary.total_clips_produced}
            duration={0.75}
            trigger="load"
            className="font-display text-3xl font-bold tracking-[-0.03em] text-[var(--color-text-primary)] tabular"
          />
          <span className="font-mono text-xs text-[var(--color-text-muted)]">9:16 exports</span>
        </div>
        <div className="mt-2.5 font-mono text-xs text-[var(--color-text-muted)] tabular">
          Local MP4 + SRT + Publish Kits
        </div>
      </SpotlightCard>

      {/* 3. Avg Virality Score */}
      <SpotlightCard
        spotlightColor="#F59E0B"
        intensity={0.13}
        borderGlow={0.4}
        className="rounded-xl border border-[var(--color-border-hairline)] p-4"
      >
        <div className="flex items-start justify-between gap-2">
          <span className="text-xs font-medium text-[var(--color-text-muted)]">Avg Virality Score</span>
          <Flame className="h-4 w-4 shrink-0 text-[var(--color-gold)]" strokeWidth={1.75} aria-hidden="true" />
        </div>
        <div className="mt-2.5 flex items-baseline gap-2">
          {hasAvgVirality ? (
            <>
              <CountUp
                to={summary.avg_virality ?? 0}
                decimals={1}
                duration={0.75}
                trigger="load"
                className="font-display text-3xl font-bold tracking-[-0.03em] text-[var(--color-gold)] tabular"
              />
              <span className="font-mono text-xs text-[var(--color-text-muted)]">/ 100</span>
            </>
          ) : (
            <span className="font-display text-3xl font-bold tracking-[-0.03em] text-[var(--color-text-muted)] tabular">
              —
            </span>
          )}
        </div>
        <div className="mt-2.5 font-mono text-xs text-[var(--color-text-muted)]">
          {hasAvgVirality ? 'Weighted hook, audio & chat rank' : 'Awaiting scored highlight clips'}
        </div>
      </SpotlightCard>

      {/* 4. MCP & Queue Throughput */}
      <SpotlightCard
        spotlightColor="#9146FF"
        intensity={mcpConnected ? 0.14 : 0.09}
        borderGlow={mcpConnected ? 0.45 : 0.25}
        className="rounded-xl border border-[var(--color-border-hairline)] p-4"
      >
        <div className="flex items-start justify-between gap-2">
          <span className="text-xs font-medium text-[var(--color-text-muted)]">Queue Throughput</span>
          <Layers className="h-4 w-4 shrink-0 text-[var(--color-stream-text)]" strokeWidth={1.75} aria-hidden="true" />
        </div>
        <div className="mt-2.5 flex items-baseline gap-1.5">
          <CountUp
            to={summary.completed_count}
            duration={0.7}
            trigger="load"
            className="font-display text-3xl font-bold tracking-[-0.03em] text-[var(--color-text-primary)] tabular"
          />
          <span className="font-mono text-sm text-[var(--color-text-muted)] tabular">
            / {summary.total_jobs}
          </span>
          <span className="ml-1 font-mono text-xs text-[var(--color-text-muted)]">done</span>
        </div>
        <div className="mt-2.5 flex items-center justify-between gap-2 font-mono text-xs tabular">
          <span className={mcpConnected ? 'text-[var(--color-stream-text)]' : 'text-[var(--color-text-muted)]'}>
            {mcpConnected ? `${summary.mcp_connected_count} MCP live` : 'MCP idle'}
          </span>
          {summary.failed_count > 0 && (
            <span className="text-[var(--color-accent-text)]">{summary.failed_count} failed</span>
          )}
        </div>
      </SpotlightCard>
    </section>
  );
}
