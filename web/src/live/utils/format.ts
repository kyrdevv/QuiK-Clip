import type { JobStatus } from '../types';

export function formatDuration(seconds: number | null | undefined): string {
  if (seconds == null || !Number.isFinite(seconds) || seconds < 0) return '—';
  const total = Math.round(seconds);
  const hrs = Math.floor(total / 3600);
  const mins = Math.floor((total % 3600) / 60);
  const secs = total % 60;
  if (hrs > 0) {
    return `${hrs}:${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
  }
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
}

export function formatEta(seconds: number | null | undefined): string {
  if (seconds == null || !Number.isFinite(seconds) || seconds < 0) return 'Calculating';
  const total = Math.round(seconds);
  if (total < 60) return `${total}s left`;
  const mins = Math.floor(total / 60);
  const secs = total % 60;
  if (mins < 60) return `${mins}m ${String(secs).padStart(2, '0')}s left`;
  const hrs = Math.floor(mins / 60);
  const remMins = mins % 60;
  return `${hrs}h ${remMins}m left`;
}

export function formatPercent(progress: number | null | undefined): string {
  if (progress == null || !Number.isFinite(progress)) return '0%';
  const clamped = Math.max(0, Math.min(1, progress));
  return `${Math.round(clamped * 100)}%`;
}

export function formatRelativeTime(isoOrEpoch: string | number | null | undefined): string {
  if (isoOrEpoch == null || isoOrEpoch === '') return '—';
  const timestamp =
    typeof isoOrEpoch === 'number'
      ? isoOrEpoch > 1e12
        ? isoOrEpoch
        : isoOrEpoch * 1000
      : Date.parse(isoOrEpoch);
  if (!Number.isFinite(timestamp)) return '—';

  const diffSec = Math.round((Date.now() - timestamp) / 1000);
  if (diffSec < 5) return 'just now';
  if (diffSec < 60) return `${diffSec}s ago`;
  const mins = Math.floor(diffSec / 60);
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  const days = Math.floor(hrs / 24);
  if (days < 30) return `${days}d ago`;
  return new Date(timestamp).toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
}

export function formatFileSize(mb: number | null | undefined): string {
  if (mb == null || !Number.isFinite(mb)) return '—';
  if (mb >= 1024) return `${(mb / 1024).toFixed(2)} GB`;
  return `${mb.toFixed(1)} MB`;
}

export function formatScore(score: number | null | undefined): string {
  if (score == null || !Number.isFinite(score)) return '—';
  return score <= 10 ? score.toFixed(1) : String(Math.round(score));
}

export function normalizeScorePercent(score: number | null | undefined): number {
  if (score == null || !Number.isFinite(score)) return 0;
  if (score <= 1) return Math.round(score * 100);
  if (score <= 10) return Math.round(score * 10);
  return Math.max(0, Math.min(100, Math.round(score)));
}

const STAGE_LABELS: Record<string, string> = {
  queued: 'Queued',
  probing: 'Probing',
  ingesting: 'Ingesting',
  analyzing: 'Analyzing',
  reframing: 'Reframing',
  rendering: 'Rendering',
  packaging: 'Packaging',
  completed: 'Completed',
  failed: 'Failed',
  cancelled: 'Cancelled',
};

export function stageLabel(stage: string | null | undefined): string {
  if (!stage) return 'Standby';
  const key = stage.toLowerCase().trim();
  return STAGE_LABELS[key] ?? key.charAt(0).toUpperCase() + key.slice(1);
}

const MODE_LABELS: Record<string, string> = {
  split: 'Split Facecam',
  blur: 'Blur Stack',
  track: 'YOLO Track',
  greenscreen: 'Greenscreen',
  dynamic: 'Dynamic Switch',
};

export function modeLabel(mode: string | null | undefined): string {
  if (!mode) return 'Auto';
  const key = mode.toLowerCase().trim();
  return MODE_LABELS[key] ?? key;
}

const STATUS_LABELS: Record<JobStatus, string> = {
  queued: 'Queued',
  running: 'Running',
  completed: 'Completed',
  failed: 'Failed',
  cancelled: 'Cancelled',
  partial: 'Partial',
  interrupted: 'Interrupted',
};

export function statusLabel(status: JobStatus): string {
  return STATUS_LABELS[status] ?? status;
}

export function isActiveStatus(status: JobStatus): boolean {
  return status === 'running' || status === 'queued';
}

export function deriveArtifactUrl(
  fileUrl: string | null | undefined,
  artifactPath: string | null | undefined,
  explicitUrl?: string | null
): string | null {
  const trimmedExplicit = explicitUrl?.trim();
  if (trimmedExplicit) {
    if (trimmedExplicit.startsWith('#demo')) return null;
    return trimmedExplicit;
  }
  if ((fileUrl ?? '').startsWith('#demo')) return null;
  const trimmedPath = artifactPath?.trim();
  if (!trimmedPath) return null;
  if (
    trimmedPath.startsWith('/api/') ||
    trimmedPath.startsWith('http://') ||
    trimmedPath.startsWith('https://')
  ) {
    return trimmedPath;
  }
  return `/api/file?path=${encodeURIComponent(trimmedPath)}`;
}
