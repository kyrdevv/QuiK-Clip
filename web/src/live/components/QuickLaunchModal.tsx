import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import {
  AlertTriangle,
  Film,
  FolderOpen,
  Link2,
  Loader2,
  Play,
  RefreshCw,
  X,
} from 'lucide-react';
import type { ClipMode, RecordingItem } from '../types';
import { formatFileSize, formatRelativeTime } from '../utils/format';

export interface QuickLaunchModalProps {
  open: boolean;
  onClose: () => void;
  onJobLaunched: (jobId?: string) => void;
}

const MODES: { id: ClipMode; label: string; hint: string }[] = [
  { id: 'split', label: 'Split Facecam', hint: 'Facecam top + gameplay bottom' },
  { id: 'track', label: 'YOLO Track', hint: 'Dynamic subject crop' },
  { id: 'blur', label: 'Blur Stack', hint: '16:9 center + blurred fill' },
  { id: 'dynamic', label: 'Dynamic', hint: 'Auto-switch per scene' },
  { id: 'greenscreen', label: 'Greenscreen', hint: 'Chroma-key webcam overlay' },
];

export default function QuickLaunchModal({ open, onClose, onJobLaunched }: QuickLaunchModalProps) {
  const [sourceTab, setSourceTab] = useState<'local' | 'url'>('local');
  const [recordings, setRecordings] = useState<RecordingItem[]>([]);
  const [loadingRecs, setLoadingRecs] = useState(false);
  const [recsError, setRecsError] = useState<string | null>(null);

  const [selectedPath, setSelectedPath] = useState('');
  const [manualSource, setManualSource] = useState('');
  const [mode, setMode] = useState<ClipMode>('split');
  const [maxClips, setMaxClips] = useState<number>(5);
  const [exportKits, setExportKits] = useState<boolean>(true);

  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  const dialogRef = useRef<HTMLDivElement | null>(null);
  const closeButtonRef = useRef<HTMLButtonElement | null>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;

  const fetchRecordings = useCallback(async () => {
    setLoadingRecs(true);
    setRecsError(null);
    try {
      const res = await fetch('/api/recordings', { cache: 'no-store' });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = (await res.json()) as { ok?: boolean; recordings?: RecordingItem[] };
      const list = Array.isArray(data.recordings) ? data.recordings : [];
      setRecordings(list);
      if (list.length > 0) {
        setSelectedPath((prev) => prev || list[0].path);
      }
    } catch (err) {
      setRecsError(err instanceof Error ? err.message : 'Unable to load local recordings');
    } finally {
      setLoadingRecs(false);
    }
  }, []);

  useEffect(() => {
    if (!open) return;
    setSubmitError(null);
    void fetchRecordings();
  }, [open, fetchRecordings]);

  useEffect(() => {
    if (!open) return;
    previousFocusRef.current =
      document.activeElement instanceof HTMLElement ? document.activeElement : null;

    // Move focus inside modal on open
    const focusTarget = closeButtonRef.current ?? dialogRef.current;
    focusTarget?.focus();

    const focusableSelector =
      'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        onCloseRef.current();
        return;
      }

      if (e.key === 'Tab' && dialogRef.current) {
        const focusables = Array.from(
          dialogRef.current.querySelectorAll<HTMLElement>(focusableSelector)
        ).filter((el) => el.offsetParent !== null || el === document.activeElement);

        if (focusables.length === 0) {
          e.preventDefault();
          return;
        }

        const first = focusables[0];
        const last = focusables[focusables.length - 1];
        const activeEl = document.activeElement;

        if (e.shiftKey) {
          if (activeEl === first || !dialogRef.current.contains(activeEl)) {
            e.preventDefault();
            last.focus();
          }
        } else if (activeEl === last || !dialogRef.current.contains(activeEl)) {
          e.preventDefault();
          first.focus();
        }
      }
    };

    window.addEventListener('keydown', onKeyDown);
    return () => {
      window.removeEventListener('keydown', onKeyDown);
      const prev = previousFocusRef.current;
      previousFocusRef.current = null;
      if (prev && document.contains(prev)) {
        prev.focus();
      }
    };
  }, [open]);

  if (!open) return null;

  const activeSource = sourceTab === 'local' ? selectedPath.trim() : manualSource.trim();

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!activeSource) {
      setSubmitError('Select a local recording or enter a VOD URL / file path.');
      return;
    }

    setSubmitting(true);
    setSubmitError(null);
    try {
      const res = await fetch('/api/jobs', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          source: activeSource,
          mode,
          max_clips: Math.max(1, Math.min(30, Number(maxClips) || 5)),
          export_kits: exportKits,
        }),
      });
      const payload = (await res.json().catch(() => ({}))) as {
        ok?: boolean;
        job_id?: string;
        error?: string;
        detail?: string;
      };
      if (!res.ok || payload.ok === false) {
        throw new Error(payload.error || payload.detail || `Failed to start job (HTTP ${res.status})`);
      }
      onJobLaunched(payload.job_id);
      onClose();
    } catch (err) {
      setSubmitError(err instanceof Error ? err.message : 'Failed to queue job');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[rgba(9,8,12,0.78)] p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-labelledby="quick-launch-title"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        ref={dialogRef}
        tabIndex={-1}
        className="surface-card w-full max-w-xl overflow-hidden rounded-2xl shadow-[0_24px_80px_-16px_rgba(0,0,0,0.85)] focus:outline-none"
      >
        {/* Header */}
        <div className="flex items-center justify-between border-b border-[var(--color-border-hairline)] px-5 py-4">
          <div>
            <h2
              id="quick-launch-title"
              className="font-display text-lg font-semibold tracking-[-0.02em] text-[var(--color-text-primary)]"
            >
              Quick Launch Production Job
            </h2>
            <p className="mt-0.5 text-xs text-[var(--color-text-muted)]">
              Queue a local recording or stream VOD directly to the QuiK-Clip pipeline
            </p>
          </div>
          <button
            ref={closeButtonRef}
            type="button"
            onClick={onClose}
            className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-[var(--color-border-hairline)] bg-[var(--color-bg-raised)] text-[var(--color-text-muted)] transition-colors duration-150 hover:border-[var(--color-border-hover)] hover:text-[var(--color-text-primary)]"
            aria-label="Close modal"
          >
            <X className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4 p-5">
          {/* Source Selector Tabs */}
          <div>
            <div className="mb-2 flex items-center justify-between gap-2">
              <div className="inline-flex rounded-lg bg-[var(--color-bg-raised)] p-0.5">
                <button
                  type="button"
                  onClick={() => setSourceTab('local')}
                  className={
                    sourceTab === 'local'
                      ? 'inline-flex items-center gap-1.5 rounded-md bg-[var(--color-bg-elevated)] px-3 py-1.5 text-xs font-medium text-[var(--color-text-primary)]'
                      : 'inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs text-[var(--color-text-muted)] hover:text-[var(--color-text-secondary)]'
                  }
                >
                  <FolderOpen className="h-3.5 w-3.5" strokeWidth={1.75} aria-hidden="true" />
                  <span>Local Recordings</span>
                </button>
                <button
                  type="button"
                  onClick={() => setSourceTab('url')}
                  className={
                    sourceTab === 'url'
                      ? 'inline-flex items-center gap-1.5 rounded-md bg-[var(--color-bg-elevated)] px-3 py-1.5 text-xs font-medium text-[var(--color-text-primary)]'
                      : 'inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs text-[var(--color-text-muted)] hover:text-[var(--color-text-secondary)]'
                  }
                >
                  <Link2 className="h-3.5 w-3.5" strokeWidth={1.75} aria-hidden="true" />
                  <span>VOD URL / Path</span>
                </button>
              </div>

              {sourceTab === 'local' && (
                <button
                  type="button"
                  onClick={() => void fetchRecordings()}
                  disabled={loadingRecs}
                  className="inline-flex items-center gap-1.5 rounded-md px-2 py-1 font-mono text-xs text-[var(--color-text-muted)] hover:text-[var(--color-text-primary)]"
                >
                  <RefreshCw className={`h-3.5 w-3.5 ${loadingRecs ? 'animate-spin' : ''}`} strokeWidth={1.75} aria-hidden="true" />
                  <span>Refresh</span>
                </button>
              )}
            </div>

            {sourceTab === 'local' ? (
              <div className="live-inset-well live-scroll max-h-48 overflow-y-auto rounded-xl p-1.5">
                {loadingRecs ? (
                  <div className="flex items-center justify-center gap-2 py-8 font-mono text-xs text-[var(--color-text-muted)]">
                    <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                    <span>Scanning recordings directory...</span>
                  </div>
                ) : recsError ? (
                  <div className="px-3 py-6 text-center text-xs text-[var(--color-accent-text)]">
                    {recsError} — switch to URL / Path tab to enter a file path manually.
                  </div>
                ) : recordings.length === 0 ? (
                  <div className="px-3 py-6 text-center text-xs text-[var(--color-text-muted)]">
                    No local recordings detected. Switch to URL / Path to paste a Twitch/YouTube VOD or local file path.
                  </div>
                ) : (
                  <div className="space-y-1">
                    {recordings.map((rec) => {
                      const picked = selectedPath === rec.path;
                      return (
                        <button
                          key={rec.path}
                          type="button"
                          onClick={() => setSelectedPath(rec.path)}
                          className={`flex w-full items-center justify-between gap-3 rounded-lg px-3 py-2 text-left transition-colors duration-150 ${
                            picked
                              ? 'border border-[var(--color-accent-border)] bg-[var(--color-accent-soft)] text-[var(--color-text-primary)]'
                              : 'border border-transparent hover:bg-[var(--color-bg-raised)] text-[var(--color-text-secondary)]'
                          }`}
                        >
                          <div className="flex min-w-0 items-center gap-2">
                            <Film className="h-3.5 w-3.5 shrink-0 text-[var(--color-text-muted)]" strokeWidth={1.75} aria-hidden="true" />
                            <span className="truncate text-xs font-medium">{rec.name}</span>
                          </div>
                          <span className="inline-flex shrink-0 items-center gap-2 font-mono text-xs text-[var(--color-text-muted)] tabular">
                            <span>
                              {formatFileSize(
                                rec.size_mb ?? (rec.size != null ? rec.size / 1048576 : undefined)
                              )}
                            </span>
                            <span aria-hidden="true" className="text-[var(--color-border-strong)]">
                              |
                            </span>
                            <span>{formatRelativeTime(rec.mtime)}</span>
                          </span>
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>
            ) : (
              <div>
                <label htmlFor="live-source-input" className="sr-only">
                  VOD URL or Local Path
                </label>
                <input
                  id="live-source-input"
                  type="text"
                  value={manualSource}
                  onChange={(e) => setManualSource(e.target.value)}
                  placeholder="https://twitch.tv/videos/... or /path/to/recording.mkv"
                  className="live-inset-well w-full rounded-xl px-3.5 py-2.5 font-mono text-xs text-[var(--color-text-primary)] placeholder:text-[var(--color-text-muted)] focus:border-[var(--color-border-strong)] focus:outline-none"
                />
              </div>
            )}
          </div>

          {/* Layout Mode */}
          <div>
            <span className="mb-2 block text-xs font-medium text-[var(--color-text-secondary)]">
              9:16 Reframe Mode
            </span>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              {MODES.map((m) => {
                const active = mode === m.id;
                return (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => setMode(m.id)}
                    className={`rounded-xl border px-3 py-2 text-left transition-colors duration-150 ${
                      active
                        ? 'border-[var(--color-border-strong)] bg-[var(--color-bg-elevated)]'
                        : 'border-[var(--color-border-hairline)] bg-[var(--color-bg-raised)] hover:border-[var(--color-border-hover)]'
                    }`}
                  >
                    <div className="text-xs font-semibold text-[var(--color-text-primary)]">{m.label}</div>
                    <div className="mt-0.5 text-xs text-[var(--color-text-muted)]">{m.hint}</div>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Max Clips + Export Kits */}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <label className="flex flex-col gap-1.5 rounded-xl bg-[var(--color-bg-raised)] px-3.5 py-2.5">
              <span className="text-xs font-medium text-[var(--color-text-secondary)]">Max Clips</span>
              <input
                type="number"
                min={1}
                max={30}
                value={maxClips}
                onChange={(e) => setMaxClips(Number(e.target.value))}
                className="live-inset-well w-full rounded-lg px-2.5 py-1.5 font-mono text-sm text-[var(--color-text-primary)] tabular focus:border-[var(--color-border-strong)] focus:outline-none"
              />
            </label>

            <label className="flex cursor-pointer items-center justify-between gap-3 rounded-xl bg-[var(--color-bg-raised)] px-3.5 py-2.5">
              <div>
                <div className="text-xs font-medium text-[var(--color-text-secondary)]">Export Publish Kits</div>
                <div className="mt-0.5 text-xs text-[var(--color-text-muted)]">Include SRT + cover + ZIP bundle</div>
              </div>
              <input
                type="checkbox"
                checked={exportKits}
                onChange={(e) => setExportKits(e.target.checked)}
                className="h-4 w-4 accent-[#C40029]"
              />
            </label>
          </div>

          {submitError && (
            <div
              role="alert"
              className="flex items-start gap-2 rounded-xl border border-[var(--color-accent-border)] bg-[var(--color-accent-soft)] px-3 py-2 text-xs text-[var(--color-text-primary)]"
            >
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[var(--color-accent-text)]" aria-hidden="true" />
              <span>{submitError}</span>
            </div>
          )}

          {/* Footer Actions */}
          <div className="flex items-center justify-end gap-2.5 border-t border-[var(--color-border-hairline)] pt-4">
            <button
              type="button"
              onClick={onClose}
              className="btn-secondary inline-flex h-9 items-center rounded-lg px-4 text-sm font-medium"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting || !activeSource}
              className="btn-primary inline-flex h-9 items-center gap-2 rounded-lg px-4 text-sm font-semibold"
            >
              {submitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  <span>Starting...</span>
                </>
              ) : (
                <>
                  <Play className="h-3.5 w-3.5 fill-current" aria-hidden="true" />
                  <span>Start Production</span>
                </>
              )}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
