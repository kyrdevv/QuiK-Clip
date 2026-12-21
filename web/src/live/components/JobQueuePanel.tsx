import { useMemo, useRef, type KeyboardEvent } from 'react';
import {
  CheckCircle2,
  Clock,
  Film,
  Inbox,
  Loader2,
  Sparkles,
  XCircle,
} from 'lucide-react';
import type { JobFilter, LiveJob } from '../types';
import {
  formatPercent,
  formatRelativeTime,
  isActiveStatus,
  stageLabel,
  statusLabel,
} from '../utils/format';

export interface JobQueuePanelProps {
  jobs: LiveJob[];
  selectedJobId: string | null;
  filter: JobFilter;
  onFilterChange: (filter: JobFilter) => void;
  onSelectJob: (jobId: string) => void;
}

const FILTERS: { id: JobFilter; label: string }[] = [
  { id: 'all', label: 'All' },
  { id: 'active', label: 'Active' },
  { id: 'mcp', label: 'MCP' },
  { id: 'completed', label: 'Completed' },
  { id: 'failed', label: 'Failed' },
];

export default function JobQueuePanel({
  jobs,
  selectedJobId,
  filter,
  onFilterChange,
  onSelectJob,
}: JobQueuePanelProps) {
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([]);

  const handleTabKeyDown = (e: KeyboardEvent<HTMLButtonElement>, currentIndex: number) => {
    let nextIndex: number | null = null;
    if (e.key === 'ArrowRight') {
      nextIndex = (currentIndex + 1) % FILTERS.length;
    } else if (e.key === 'ArrowLeft') {
      nextIndex = (currentIndex - 1 + FILTERS.length) % FILTERS.length;
    } else if (e.key === 'Home') {
      nextIndex = 0;
    } else if (e.key === 'End') {
      nextIndex = FILTERS.length - 1;
    }

    if (nextIndex !== null) {
      e.preventDefault();
      onFilterChange(FILTERS[nextIndex].id);
      tabRefs.current[nextIndex]?.focus();
    }
  };

  const counts = useMemo(() => {
    let active = 0;
    let mcp = 0;
    let completed = 0;
    let failed = 0;
    for (const j of jobs) {
      if (isActiveStatus(j.status)) active += 1;
      if (j.origin === 'mcp') mcp += 1;
      if (j.status === 'completed' || j.status === 'partial') completed += 1;
      if (j.status === 'failed' || j.status === 'interrupted' || j.status === 'cancelled') failed += 1;
    }
    return { all: jobs.length, active, mcp, completed, failed };
  }, [jobs]);

  const filteredJobs = useMemo(() => {
    return jobs.filter((job) => {
      if (filter === 'active') return isActiveStatus(job.status);
      if (filter === 'mcp') return job.origin === 'mcp';
      if (filter === 'completed') return job.status === 'completed' || job.status === 'partial';
      if (filter === 'failed') {
        return job.status === 'failed' || job.status === 'interrupted' || job.status === 'cancelled';
      }
      return true;
    });
  }, [jobs, filter]);

  return (
    <section
      aria-label="Job Queue and History"
      className="surface-card flex min-w-0 flex-col rounded-2xl p-4 sm:p-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="font-display text-base font-semibold tracking-[-0.015em] text-[var(--color-text-primary)]">
            Job Queue &amp; History
          </h2>
          <p className="mt-0.5 text-xs text-[var(--color-text-muted)]">
            Select a job to inspect pipeline stages &amp; filter clips
          </p>
        </div>
        <span className="rounded-md bg-[var(--color-bg-raised)] px-2 py-0.5 font-mono text-xs text-[var(--color-text-secondary)] tabular">
          {filteredJobs.length} / {jobs.length}
        </span>
      </div>

      {/* Filter Bar */}
      <div
        role="tablist"
        aria-label="Filter jobs"
        className="mt-3.5 flex flex-wrap items-center gap-1.5"
      >
        {FILTERS.map((f, idx) => {
          const active = filter === f.id;
          const count = counts[f.id];
          return (
            <button
              key={f.id}
              ref={(el) => {
                tabRefs.current[idx] = el;
              }}
              id={`job-filter-tab-${f.id}`}
              type="button"
              role="tab"
              aria-selected={active}
              aria-controls="job-queue-tabpanel"
              tabIndex={active ? 0 : -1}
              onClick={() => onFilterChange(f.id)}
              onKeyDown={(e) => handleTabKeyDown(e, idx)}
              className={
                active
                  ? 'inline-flex items-center gap-1.5 rounded-lg border border-[var(--color-border-strong)] bg-[var(--color-bg-elevated)] px-2.5 py-1 text-xs font-medium text-[var(--color-text-primary)]'
                  : 'inline-flex items-center gap-1.5 rounded-lg border border-transparent bg-[var(--color-bg-raised)] px-2.5 py-1 text-xs font-medium text-[var(--color-text-muted)] transition-colors duration-150 hover:border-[var(--color-border-hairline)] hover:text-[var(--color-text-secondary)]'
              }
            >
              <span>{f.label}</span>
              <span className="font-mono text-xs tracking-tight tabular text-[var(--color-text-muted)]">{count}</span>
            </button>
          );
        })}
      </div>

      {/* Job Rows */}
      <div
        id="job-queue-tabpanel"
        role="tabpanel"
        aria-labelledby={`job-filter-tab-${filter}`}
        className="live-scroll mt-3.5 flex max-h-[640px] flex-col gap-2 overflow-y-auto pr-1"
      >
        {filteredJobs.length === 0 ? (
          <div className="flex flex-col items-center justify-center rounded-xl bg-[var(--color-bg-raised)] px-4 py-10 text-center">
            <Inbox className="h-6 w-6 text-[var(--color-text-muted)]" strokeWidth={1.5} aria-hidden="true" />
            <p className="mt-2.5 text-sm font-medium text-[var(--color-text-secondary)]">
              {jobs.length === 0 ? 'No production jobs recorded yet' : `No ${filter} jobs found`}
            </p>
            <p className="mt-1 text-xs text-[var(--color-text-muted)]">
              {jobs.length === 0
                ? 'Launch a job or connect an MCP agent to populate the queue.'
                : 'Try switching back to All jobs.'}
            </p>
            {filter !== 'all' && jobs.length > 0 && (
              <button
                type="button"
                onClick={() => onFilterChange('all')}
                className="btn-secondary mt-3 rounded-lg px-3 py-1.5 text-xs font-medium"
              >
                Show All Jobs
              </button>
            )}
          </div>
        ) : (
          filteredJobs.map((job) => {
            const selected = job.job_id === selectedJobId;
            const active = isActiveStatus(job.status);
            const isMcp = job.origin === 'mcp';
            const isCompleted = job.status === 'completed';
            const isFailed = job.status === 'failed' || job.status === 'interrupted';
            const pct = Math.max(0, Math.min(1, isCompleted ? 1 : job.progress ?? 0));

            return (
              <button
                key={job.job_id}
                type="button"
                onClick={() => onSelectJob(job.job_id)}
                className={`group relative w-full overflow-hidden rounded-xl border p-3 text-left transition-colors duration-150 ${
                  selected
                    ? 'border-[var(--color-border-strong)] bg-[var(--color-bg-elevated)]'
                    : 'border-[var(--color-border-hairline)] bg-[var(--color-bg-raised)] hover:border-[var(--color-border-hover)] hover:bg-[var(--color-bg-elevated)]'
                }`}
              >
                {/* Left selection bar */}
                {selected && (
                  <span
                    className={`absolute inset-y-2 left-0 w-0.5 rounded-r-full ${
                      isMcp ? 'bg-[var(--color-stream-text)]' : 'bg-[var(--color-accent)]'
                    }`}
                    aria-hidden="true"
                  />
                )}

                <div className="flex items-start justify-between gap-2">
                  <div className="flex min-w-0 flex-1 items-center gap-2">
                    <span
                      className={
                        isMcp
                          ? 'inline-flex shrink-0 items-center gap-1 rounded bg-[var(--color-stream-soft)] px-1.5 py-0.5 font-mono text-xs font-medium text-[var(--color-stream-text)]'
                          : 'inline-flex shrink-0 items-center gap-1 rounded bg-[var(--color-accent-soft)] px-1.5 py-0.5 font-mono text-xs font-medium text-[var(--color-accent-text)]'
                      }
                    >
                      {isMcp ? (
                        <Sparkles className="h-2.5 w-2.5" strokeWidth={2} aria-hidden="true" />
                      ) : (
                        <Film className="h-2.5 w-2.5" strokeWidth={2} aria-hidden="true" />
                      )}
                      {isMcp ? 'MCP' : 'STUDIO'}
                    </span>

                    <span
                      className="min-w-0 truncate text-sm font-medium text-[var(--color-text-primary)]"
                      title={job.source_name || job.source}
                    >
                      {job.source_name || job.source}
                    </span>
                  </div>

                  {/* Status Icon + Label */}
                  <span
                    className={`inline-flex shrink-0 items-center gap-1 font-mono text-xs font-medium ${
                      isCompleted
                        ? 'text-[var(--color-verified-text)]'
                        : isFailed
                          ? 'text-[var(--color-accent-text)]'
                          : active
                            ? isMcp
                              ? 'text-[var(--color-stream-text)]'
                              : 'text-[var(--color-accent-text)]'
                            : 'text-[var(--color-text-muted)]'
                    }`}
                  >
                    {active ? (
                      <Loader2 className="h-3 w-3 animate-spin" strokeWidth={2} aria-hidden="true" />
                    ) : isCompleted ? (
                      <CheckCircle2 className="h-3 w-3" strokeWidth={2} aria-hidden="true" />
                    ) : isFailed ? (
                      <XCircle className="h-3 w-3" strokeWidth={2} aria-hidden="true" />
                    ) : (
                      <Clock className="h-3 w-3" strokeWidth={2} aria-hidden="true" />
                    )}
                    <span>{statusLabel(job.status)}</span>
                  </span>
                </div>

                <div className="mt-2 flex flex-wrap items-center justify-between gap-2 font-mono text-xs text-[var(--color-text-muted)] tabular">
                  <div className="flex items-center gap-2.5">
                    <span className="text-[var(--color-text-secondary)]">{stageLabel(job.stage)}</span>
                    <span>{formatPercent(pct)}</span>
                    <span>
                      {job.clips_done}
                      {job.max_clips != null ? `/${job.max_clips}` : ''} clips
                    </span>
                  </div>
                  <span>{formatRelativeTime(job.updated_at || job.created_at)}</span>
                </div>

                {/* Subtle GPU-composited progress hairline on active rows */}
                {active && (
                  <div className="mt-2.5 h-1 w-full overflow-hidden rounded-full bg-[var(--color-bg-base)]">
                    <div
                      className={`h-full w-full origin-left rounded-full transition-transform duration-300 ${
                        isMcp ? 'bg-[var(--color-stream-text)]' : 'bg-[var(--color-accent)]'
                      }`}
                      style={{ transform: `scaleX(${pct})` }}
                    />
                  </div>
                )}
              </button>
            );
          })
        )}
      </div>
    </section>
  );
}
