import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Check,
  Clock,
  Copy,
  Film,
  FlaskConical,
  Loader2,
  Play,
  Radio,
  Sparkles,
  Square,
  Terminal,
  XCircle,
} from 'lucide-react';
import { ShinyText, StarBorder } from '@/components/reactbits';
import { DEFAULT_PIPELINE_STAGES, type LiveJob } from '../types';
import {
  formatDuration,
  formatEta,
  formatPercent,
  isActiveStatus,
  modeLabel,
  stageLabel,
  statusLabel,
} from '../utils/format';
import DecryptedText from './DecryptedText';

export interface PipelineHeroStageProps {
  selectedJob: LiveJob | null;
  activeJobs: LiveJob[];
  totalJobs: number;
  demoMode: boolean;
  cancellingJobId: string | null;
  onSelectJob: (jobId: string) => void;
  onCancelJob: (jobId: string) => Promise<void>;
  onOpenNewJob: () => void;
  onToggleDemo: () => void;
}

const MCP_SNIPPETS = [
  {
    id: 'stdio',
    label: 'Claude / Cursor (stdio)',
    cmd: 'uvx quik-clip-mcp',
  },
  {
    id: 'http',
    label: 'Streamable HTTP MCP',
    cmd: 'quik-clip mcp --transport streamable-http --port 8000',
  },
];

export default function PipelineHeroStage({
  selectedJob,
  activeJobs,
  totalJobs,
  demoMode,
  cancellingJobId,
  onSelectJob,
  onCancelJob,
  onOpenNewJob,
  onToggleDemo,
}: PipelineHeroStageProps) {
  const [confirmCancelId, setConfirmCancelId] = useState<string | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  useEffect(() => {
    setConfirmCancelId(null);
  }, [selectedJob?.job_id]);

  const handleCopy = async (id: string, cmd: string) => {
    try {
      await navigator.clipboard.writeText(cmd);
      setCopiedId(id);
      window.setTimeout(() => {
        setCopiedId((prev) => (prev === id ? null : prev));
      }, 1800);
    } catch {
      // Clipboard API may be unavailable on non-HTTPS origins
    }
  };

  if (!selectedJob) {
    return (
      <section aria-label="Live Production Pipeline Standby" className="surface-card rounded-2xl p-5 sm:p-6">
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)] lg:items-center">
          <div className="min-w-0">
            <div className="inline-flex items-center gap-2 rounded-lg border border-[var(--color-border-hairline)] bg-[var(--color-bg-raised)] px-2.5 py-1 font-mono text-xs text-[var(--color-text-secondary)]">
              <Radio className="h-3.5 w-3.5 shrink-0 text-[var(--color-stream-text)]" strokeWidth={1.75} aria-hidden="true" />
              <span>Control Room Standby</span>
            </div>

            <h1 className="font-display mt-3 text-xl font-semibold tracking-[-0.025em] text-[var(--color-text-primary)] sm:text-2xl">
              Waiting for MCP agent or Studio job
            </h1>
            <p className="mt-2 max-w-[58ch] text-sm leading-relaxed text-[var(--color-text-secondary)]">
              Launch a local recording from this console, start a render in Studio Workbench, or connect an AI agent via FastMCP. Every pipeline stage and rendered 9:16 clip streams here live.
            </p>

            <div className="mt-4 flex flex-wrap items-center gap-2.5">
              <button
                type="button"
                onClick={onOpenNewJob}
                className="btn-secondary inline-flex h-9 items-center gap-2 rounded-lg px-3.5 text-sm font-medium"
              >
                <Play className="h-3.5 w-3.5 shrink-0 text-[var(--color-accent-text)]" strokeWidth={2} aria-hidden="true" />
                <span>Launch Local Job</span>
              </button>

              {totalJobs === 0 && !demoMode && (
                <button
                  type="button"
                  onClick={onToggleDemo}
                  className="inline-flex h-9 items-center gap-2 rounded-lg border border-[var(--color-gold-border)] bg-[var(--color-gold-soft)] px-3.5 text-sm font-medium text-[var(--color-gold)] transition-colors duration-150 hover:bg-[rgba(245,158,11,0.18)]"
                >
                  <FlaskConical className="h-3.5 w-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                  <span>Preview Demo Telemetry</span>
                </button>
              )}
            </div>
          </div>

          <div className="min-w-0 space-y-2.5">
            <div className="flex items-center justify-between text-xs text-[var(--color-text-muted)]">
              <span className="inline-flex items-center gap-1.5 font-medium text-[var(--color-text-secondary)]">
                <Terminal className="h-3.5 w-3.5 shrink-0 text-[var(--color-stream-text)]" strokeWidth={1.75} aria-hidden="true" />
                Connect FastMCP Agent
              </span>
              <span className="font-mono text-xs tracking-tight text-[var(--color-text-muted)]">12 local tools</span>
            </div>

            {MCP_SNIPPETS.map((snippet) => {
              const isCopied = copiedId === snippet.id;
              return (
                <div
                  key={snippet.id}
                  className="live-inset-well flex items-center justify-between gap-3 rounded-xl px-3.5 py-2.5"
                >
                  <div className="min-w-0">
                    <div className="text-xs font-medium text-[var(--color-text-muted)]">{snippet.label}</div>
                    <code className="mt-0.5 block truncate font-mono text-xs text-[var(--color-text-primary)]">
                      {snippet.cmd}
                    </code>
                  </div>
                  <button
                    type="button"
                    onClick={() => void handleCopy(snippet.id, snippet.cmd)}
                    className="inline-flex h-8 shrink-0 items-center gap-1.5 rounded-lg border border-[var(--color-border-hairline)] bg-[var(--color-bg-raised)] px-2.5 font-mono text-xs text-[var(--color-text-secondary)] transition-colors duration-150 hover:border-[var(--color-border-hover)] hover:text-[var(--color-text-primary)]"
                    aria-label={`Copy ${snippet.label} command`}
                  >
                    {isCopied ? (
                      <>
                        <Check className="h-3.5 w-3.5 text-[var(--color-verified-text)]" strokeWidth={2} aria-hidden="true" />
                        <span className="text-[var(--color-verified-text)]">Copied</span>
                      </>
                    ) : (
                      <>
                        <Copy className="h-3.5 w-3.5" strokeWidth={1.75} aria-hidden="true" />
                        <span>Copy</span>
                      </>
                    )}
                  </button>
                </div>
              );
            })}
          </div>
        </div>
      </section>
    );
  }

  const isActive = isActiveStatus(selectedJob.status);
  const isMcp = selectedJob.origin === 'mcp';
  const isCompleted = selectedJob.status === 'completed';
  const isCancelled = selectedJob.status === 'cancelled';
  const isFailed = selectedJob.status === 'failed' || selectedJob.status === 'interrupted';
  const isHalted = isFailed || isCancelled;
  const isCancelling = cancellingJobId === selectedJob.job_id;
  const stages = selectedJob.stages && selectedJob.stages.length > 0 ? selectedJob.stages : [...DEFAULT_PIPELINE_STAGES];
  const progressClamped = Math.max(0, Math.min(1, isCompleted ? 1 : selectedJob.progress ?? 0));

  // Derive reliable stage index (never blame stage 7 "Completed" on failed/cancelled jobs unless stage_index === 7 explicitly)
  const lastStageIdx = stages.length - 1;
  const stageIdxByName = stages.findIndex(
    (s) => s.toLowerCase() === (selectedJob.stage ?? '').toLowerCase()
  );
  const rawStageIndex =
    typeof selectedJob.stage_index === 'number' && Number.isFinite(selectedJob.stage_index)
      ? Math.trunc(selectedJob.stage_index)
      : null;

  let currentStageIndex: number;
  if (isCompleted) {
    currentStageIndex = lastStageIdx;
  } else if (isHalted) {
    if (rawStageIndex !== null && rawStageIndex >= 0 && rawStageIndex <= lastStageIdx) {
      currentStageIndex = rawStageIndex;
    } else if (stageIdxByName >= 0 && stageIdxByName < lastStageIdx) {
      currentStageIndex = stageIdxByName;
    } else {
      currentStageIndex = Math.max(
        0,
        Math.min(lastStageIdx - 1, Math.floor(progressClamped * lastStageIdx))
      );
    }
  } else if (stageIdxByName >= 0) {
    currentStageIndex = stageIdxByName;
  } else {
    currentStageIndex = Math.max(0, Math.min(lastStageIdx, rawStageIndex ?? 0));
  }

  const progressFillClass = isCompleted
    ? 'bg-[var(--color-verified)]'
    : isFailed
      ? 'bg-[var(--color-accent)]'
      : isCancelled
        ? 'bg-[var(--color-gold)]'
        : isMcp
          ? 'bg-gradient-to-r from-[#9146FF] via-[#B380FF] to-[#FF4D6D]'
          : 'bg-gradient-to-r from-[#C40029] to-[#FF4D6D]';

  const statusTone = isCompleted
    ? 'border-[var(--color-verified-border)] bg-[var(--color-verified-soft)] text-[var(--color-verified-text)]'
    : isFailed
      ? 'border-[var(--color-accent-border)] bg-[var(--color-accent-soft)] text-[var(--color-accent-text)]'
      : isCancelled
        ? 'border-[var(--color-gold-border)] bg-[var(--color-gold-soft)] text-[var(--color-gold)]'
        : isActive
          ? isMcp
            ? 'border-[var(--color-stream-border)] bg-[var(--color-stream-soft)] text-[var(--color-stream-text)]'
            : 'border-[var(--color-accent-border)] bg-[var(--color-accent-soft)] text-[var(--color-accent-text)]'
          : 'border-[var(--color-border-hover)] bg-[var(--color-bg-raised)] text-[var(--color-text-secondary)]';

  const innerContent = (
    <div className="p-5 sm:p-6">
      {/* Concurrent Active Jobs Switcher */}
      {activeJobs.length > 1 && (
        <div className="mb-4 flex flex-wrap items-center gap-2 border-b border-[var(--color-border-hairline)] pb-3">
          <span className="font-mono text-xs font-medium tracking-tight text-[var(--color-text-muted)]">
            Active Streams ({activeJobs.length})
          </span>
          <div className="flex flex-wrap items-center gap-1.5">
            {activeJobs.map((aj) => {
              const isSelected = aj.job_id === selectedJob.job_id;
              return (
                <button
                  key={aj.job_id}
                  type="button"
                  onClick={() => onSelectJob(aj.job_id)}
                  className={
                    isSelected
                      ? 'inline-flex items-center gap-1.5 rounded-md border border-[var(--color-border-strong)] bg-[var(--color-bg-elevated)] px-2.5 py-1 font-mono text-xs font-medium text-[var(--color-text-primary)]'
                      : 'inline-flex items-center gap-1.5 rounded-md border border-[var(--color-border-hairline)] bg-[var(--color-bg-raised)] px-2.5 py-1 font-mono text-xs text-[var(--color-text-muted)] transition-colors duration-150 hover:border-[var(--color-border-hover)] hover:text-[var(--color-text-secondary)]'
                  }
                >
                  <span
                    className={`h-1.5 w-1.5 rounded-full ${aj.origin === 'mcp' ? 'bg-[var(--color-stream-text)]' : 'bg-[var(--color-accent)]'}`}
                    aria-hidden="true"
                  />
                  <span className="max-w-[140px] truncate">{aj.source_name}</span>
                  <span className="tabular text-xs tracking-tight text-[var(--color-text-muted)]">
                    {formatPercent(aj.progress)}
                  </span>
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* Header Row: Metadata + Controls */}
      <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            {/* Origin Badge */}
            <span
              className={
                isMcp
                  ? 'inline-flex items-center gap-1.5 rounded-md border border-[var(--color-stream-border)] bg-[var(--color-stream-soft)] px-2 py-0.5 font-mono text-xs leading-tight font-medium tracking-tight text-[var(--color-stream-text)]'
                  : 'inline-flex items-center gap-1.5 rounded-md border border-[var(--color-accent-border)] bg-[var(--color-accent-soft)] px-2 py-0.5 font-mono text-xs leading-tight font-medium tracking-tight text-[var(--color-accent-text)]'
              }
            >
              {isMcp ? (
                <Sparkles className="h-3 w-3 shrink-0" strokeWidth={1.75} aria-hidden="true" />
              ) : (
                <Film className="h-3 w-3 shrink-0" strokeWidth={1.75} aria-hidden="true" />
              )}
              <span>{isMcp ? 'MCP AGENT' : 'STUDIO'}</span>
            </span>

            {/* Status Pill */}
            <span className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 font-mono text-xs leading-tight font-medium tracking-tight ${statusTone}`}>
              {isActive && <Loader2 className="h-3 w-3 animate-spin" strokeWidth={2} aria-hidden="true" />}
              <span>{statusLabel(selectedJob.status)}</span>
            </span>

            {/* Job ID Decrypted Readout */}
            <span className="rounded-md border border-[var(--color-border-hairline)] bg-[var(--color-bg-raised)] px-2 py-0.5 font-mono text-xs leading-tight tracking-tight text-[var(--color-text-secondary)]">
              <DecryptedText text={selectedJob.job_id} speed={22} maxIterations={7} />
            </span>

            {/* Mode Pill */}
            <span className="rounded-md bg-[var(--color-bg-raised)] px-2 py-0.5 font-mono text-xs leading-tight tracking-tight text-[var(--color-text-muted)]">
              {modeLabel(selectedJob.mode)}
            </span>

            {selectedJob.owner_pid != null && (
              <span className="hidden rounded-md bg-[var(--color-bg-raised)] px-2 py-0.5 font-mono text-xs leading-tight tracking-tight text-[var(--color-text-muted)] sm:inline-block tabular">
                PID {selectedJob.owner_pid} {selectedJob.owner_alive ? 'alive' : 'exited'}
              </span>
            )}
          </div>

          <h1
            className="font-display mt-2.5 truncate text-lg font-semibold tracking-[-0.02em] text-[var(--color-text-primary)] sm:text-2xl"
            title={selectedJob.source_name || selectedJob.source}
          >
            {selectedJob.source_name || selectedJob.source}
          </h1>
          <p className="mt-1 truncate font-mono text-xs text-[var(--color-text-muted)]" title={selectedJob.source}>
            {selectedJob.source}
          </p>
        </div>

        {/* Right Telemetry Metrics + Cancel Action */}
        <div className="flex flex-wrap items-center gap-4 lg:flex-nowrap lg:justify-end">
          <div className="grid grid-cols-3 gap-4 rounded-xl bg-[var(--color-bg-raised)] px-4 py-2.5">
            <div>
              <div className="text-xs text-[var(--color-text-muted)]">Elapsed</div>
              <div className="mt-0.5 flex items-center gap-1 font-mono text-sm font-medium text-[var(--color-text-primary)] tabular">
                <Clock className="h-3.5 w-3.5 shrink-0 text-[var(--color-text-muted)]" strokeWidth={1.75} aria-hidden="true" />
                <span>{formatDuration(selectedJob.elapsed_sec)}</span>
              </div>
            </div>

            <div>
              <div className="text-xs text-[var(--color-text-muted)]">ETA</div>
              <div className="mt-0.5 font-mono text-sm font-medium text-[var(--color-text-primary)] tabular">
                {isActive ? formatEta(selectedJob.eta_sec) : isCompleted ? 'Done' : '—'}
              </div>
            </div>

            <div>
              <div className="text-xs text-[var(--color-text-muted)]">Clips</div>
              <div className="mt-0.5 font-mono text-sm font-medium text-[var(--color-text-primary)] tabular">
                {selectedJob.clips_done}
                {selectedJob.max_clips != null ? (
                  <span className="text-[var(--color-text-muted)]">/{selectedJob.max_clips}</span>
                ) : null}
              </div>
            </div>
          </div>

          {isActive && (
            <div className="flex items-center gap-2">
              {confirmCancelId === selectedJob.job_id ? (
                <>
                  <button
                    type="button"
                    disabled={isCancelling}
                    onClick={() => {
                      void onCancelJob(selectedJob.job_id).then(() => {
                        setConfirmCancelId(null);
                      });
                    }}
                    className="btn-primary inline-flex h-9 items-center gap-1.5 rounded-lg px-3 font-mono text-xs font-semibold"
                    title={demoMode ? 'Simulate cancelling active demo job' : 'Confirm cancelling active job'}
                  >
                    {isCancelling ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                    ) : (
                      <Square className="h-3.5 w-3.5 fill-current" aria-hidden="true" />
                    )}
                    <span>{isCancelling ? 'Stopping...' : 'Confirm Stop'}</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => setConfirmCancelId(null)}
                    className="btn-secondary inline-flex h-9 items-center rounded-lg px-2.5 text-xs font-medium"
                  >
                    Keep
                  </button>
                </>
              ) : (
                <button
                  type="button"
                  onClick={() => setConfirmCancelId(selectedJob.job_id)}
                  className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-[var(--color-accent-border)] bg-[var(--color-accent-soft)] px-3 text-xs font-medium text-[var(--color-accent-text)] transition-colors duration-150 hover:bg-[rgba(255,0,51,0.2)] disabled:opacity-50"
                  title={demoMode ? 'Preview 2-step cancel confirmation (simulated)' : 'Cancel this running job'}
                >
                  <Square className="h-3 w-3 fill-current" aria-hidden="true" />
                  <span>Cancel Job</span>
                </button>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Master Progress Bar (GPU scaleX) */}
      <div className="mt-5">
        <div className="mb-2 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-xs">
            <span className="text-[var(--color-text-muted)]">Current Stage:</span>
            {isActive ? (
              <ShinyText
                text={stageLabel(selectedJob.stage)}
                color={isMcp ? '#B380FF' : '#FF4D6D'}
                shineColor="#F5F4F8"
                speed={3.2}
                className="font-mono text-xs font-semibold"
              />
            ) : (
              <span className="font-mono font-medium text-[var(--color-text-primary)]">
                {stageLabel(selectedJob.stage)}
              </span>
            )}
          </div>
          <span className="font-mono text-sm font-semibold text-[var(--color-text-primary)] tabular">
            {formatPercent(progressClamped)}
          </span>
        </div>

        <div
          className="pipeline-progress-track"
          role="progressbar"
          aria-valuenow={Math.round(progressClamped * 100)}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-label={`Pipeline progress ${formatPercent(progressClamped)}`}
        >
          <div
            className={`pipeline-progress-fill ${progressFillClass}`}
            style={{ transform: `scaleX(${progressClamped})` }}
          />
        </div>
      </div>

      {/* 8-Stage Visual Pipeline Rail */}
      <ol
        aria-label="Production Pipeline Stages"
        className="mt-5 grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-8"
      >
        {stages.map((stage, idx) => {
          const isStageDone = isCompleted || idx < currentStageIndex;
          const isStageActive = isActive && idx === currentStageIndex;
          const isStageFailed = isFailed && idx === currentStageIndex;
          const isStageCancelled = isCancelled && idx === currentStageIndex;
          const isStageSkipped = isHalted && idx > currentStageIndex;

          const stageStateLabel = isStageDone
            ? 'completed'
            : isStageFailed
              ? 'failed'
              : isStageCancelled
                ? 'cancelled'
                : isStageActive
                  ? 'active'
                  : isStageSkipped
                    ? 'skipped'
                    : 'pending';

          const nodeClasses = isStageDone
            ? 'border-[var(--color-verified-border)] bg-[var(--color-verified-soft)] text-[var(--color-verified-text)]'
            : isStageFailed
              ? 'border-[var(--color-accent-border)] bg-[var(--color-accent-soft)] text-[var(--color-accent-text)]'
              : isStageCancelled
                ? 'border-[var(--color-gold-border)] bg-[var(--color-gold-soft)] text-[var(--color-gold)]'
                : isStageActive
                  ? isMcp
                    ? 'border-[var(--color-stream-border)] bg-[var(--color-stream-soft)] text-[var(--color-stream-text)] stage-node-active-mcp'
                    : 'border-[var(--color-accent-border)] bg-[var(--color-accent-soft)] text-[var(--color-accent-text)] stage-node-active-studio'
                  : isStageSkipped
                    ? 'border-[var(--color-border-hairline)] bg-[var(--color-bg-raised)] text-[var(--color-text-muted)] opacity-55'
                    : 'border-[var(--color-border-hairline)] bg-[var(--color-bg-raised)] text-[var(--color-text-muted)]';

          return (
            <li
              key={stage}
              data-stage-state={stageStateLabel}
              aria-label={`${stageLabel(stage)} (${stageStateLabel})`}
              className={`flex items-center gap-1.5 rounded-lg border px-2 py-2 transition-colors duration-150 ${nodeClasses}`}
            >
              <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-[rgba(9,8,12,0.55)] font-mono text-xs leading-none font-semibold tracking-tight tabular">
                {isStageDone ? (
                  <Check className="h-3 w-3 text-[var(--color-verified-text)]" strokeWidth={2.4} aria-hidden="true" />
                ) : isStageFailed ? (
                  <XCircle className="h-3 w-3 text-[var(--color-accent-text)]" strokeWidth={2.2} aria-hidden="true" />
                ) : isStageCancelled ? (
                  <XCircle className="h-3 w-3 text-[var(--color-gold)]" strokeWidth={2.2} aria-hidden="true" />
                ) : (
                  idx + 1
                )}
              </span>
              <div className="min-w-0 flex-1">
                {isStageActive ? (
                  <ShinyText
                    text={stageLabel(stage)}
                    color={isMcp ? '#B380FF' : '#FF4D6D'}
                    shineColor="#F5F4F8"
                    speed={2.8}
                    className="block truncate font-mono text-xs leading-tight font-semibold tracking-tight"
                  />
                ) : (
                  <span
                    className={`block truncate font-mono text-xs leading-tight tracking-tight ${
                      isStageDone ? 'font-medium text-[var(--color-text-primary)]' : ''
                    }`}
                  >
                    {stageLabel(stage)}
                  </span>
                )}
              </div>
            </li>
          );
        })}
      </ol>

      {/* Error Detail Banner */}
      {selectedJob.error && (
        <div
          role="alert"
          className="mt-4 flex items-start gap-2.5 rounded-xl border border-[var(--color-accent-border)] bg-[var(--color-accent-soft)] px-3.5 py-2.5 text-xs text-[var(--color-text-primary)]"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[var(--color-accent-text)]" strokeWidth={1.75} aria-hidden="true" />
          <div className="min-w-0">
            <span className="font-semibold text-[var(--color-accent-text)]">Pipeline Error: </span>
            <span className="break-words font-mono text-[var(--color-text-primary)]">{selectedJob.error}</span>
          </div>
        </div>
      )}
    </div>
  );

  if (isActive) {
    return (
      <section aria-label="Active Production Pipeline">
        <StarBorder
          as="div"
          color={isMcp ? '#9146FF' : '#FF0033'}
          trailColor={isMcp ? '#B380FF' : '#FF4D6D'}
          duration={7.5}
          thickness={1.25}
          radius={16}
          glow={0.35}
          sparkle={false}
          hover="brighten"
          className="w-full"
        >
          {innerContent}
        </StarBorder>
      </section>
    );
  }

  return (
    <section aria-label="Selected Job Pipeline" className="surface-card rounded-2xl">
      {innerContent}
    </section>
  );
}
