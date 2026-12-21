import { useEffect, useRef } from 'react';
import { Database, ExternalLink, Lock, Scale, ShieldCheck, Terminal, X } from 'lucide-react';

export interface PrivacyPolicyModalProps {
  open: boolean;
  onClose: () => void;
  dbPath?: string;
}

const GITHUB_URL = 'https://github.com/kyrdevv/QuiK-Clip';

const CODE_CHIP_CLASS =
  'rounded bg-[var(--color-bg-raised)] px-1.5 py-0.5 font-mono text-xs text-[var(--color-text-primary)]';

const PRIVACY_ITEMS = [
  {
    title: '100% local processing & live telemetry',
    body: (
      <>
        Video decoding, Whisper transcription, YOLOv11 tracking, FFmpeg rendering, SQLite WAL job
        state (
        <code translate="no" className={CODE_CHIP_CLASS}>
          dropzone_jobs.db
        </code>
        ), and live SSE progress streaming (
        <code translate="no" className={CODE_CHIP_CLASS}>
          /api/live
        </code>
        ,{' '}
        <code translate="no" className={CODE_CHIP_CLASS}>
          /api/events
        </code>
        ) stay strictly on your device. No videos, audio, transcripts, or clips are ever uploaded
        to QuiK-Clip servers.
      </>
    ),
  },
  {
    title: 'Zero telemetry and zero cookies',
    body: (
      <>
        Neither QuiK-Clip, the Live Production Dashboard, nor this website collects analytics,
        usage metrics, tracking pixels, cookies, or accounts.
      </>
    ),
  },
  {
    title: 'User-initiated network requests only',
    body: (
      <>
        Outbound connections happen only when you pass a remote VOD URL to{' '}
        <code translate="no" className={CODE_CHIP_CLASS}>
          yt-dlp
        </code>{' '}
        or{' '}
        <code translate="no" className={CODE_CHIP_CLASS}>
          TwitchDownloaderCLI
        </code>{' '}
        (chat replay fetch), download Whisper/YOLO weights on first run, or explicitly opt into an
        external LLM via{' '}
        <code translate="no" className={CODE_CHIP_CLASS}>
          QUIK_CLIP_LLM_BASE_URL
        </code>{' '}
        (local Ollama or your chosen provider).
      </>
    ),
  },
  {
    title: 'Loopback-bound dashboard & self-hosted MCP',
    body: (
      <>
        The auto-launched Live Production Dashboard (
        <code translate="no" className={CODE_CHIP_CLASS}>
          127.0.0.1:3000/live
        </code>
        , opt-out via{' '}
        <code translate="no" className={CODE_CHIP_CLASS}>
          --no-ui
        </code>{' '}
        /{' '}
        <code translate="no" className={CODE_CHIP_CLASS}>
          --ui-port 0
        </code>
        ) binds strictly to loopback with same-origin CSRF checks and directory containment. If you
        self-host{' '}
        <code translate="no" className={CODE_CHIP_CLASS}>
          quik-clip-mcp
        </code>{' '}
        over HTTP/SSE, Bearer keys and rendered media stay solely on your own infrastructure.
      </>
    ),
  },
];

export default function PrivacyPolicyModal({ open, onClose, dbPath }: PrivacyPolicyModalProps) {
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const closeButtonRef = useRef<HTMLButtonElement | null>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;

  useEffect(() => {
    if (!open) return;
    previousFocusRef.current =
      document.activeElement instanceof HTMLElement ? document.activeElement : null;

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

  const boundOrigin =
    typeof window !== 'undefined' && window.location?.origin
      ? window.location.origin
      : 'http://127.0.0.1:3000';
  const resolvedDbPath = dbPath?.trim() || 'Local SQLite WAL (dropzone_jobs.db)';

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[rgba(9,8,12,0.78)] p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-labelledby="privacy-policy-modal-title"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        ref={dialogRef}
        tabIndex={-1}
        className="surface-card flex max-h-[90dvh] w-full max-w-2xl flex-col overflow-hidden rounded-2xl shadow-[0_24px_80px_-16px_rgba(0,0,0,0.85)] focus:outline-none"
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-4 border-b border-[var(--color-border-hairline)] px-5 py-4">
          <div className="flex min-w-0 items-center gap-3">
            <span
              className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border border-[var(--color-verified-border)] bg-[var(--color-verified-soft)] text-[var(--color-verified)]"
              aria-hidden="true"
            >
              <ShieldCheck className="h-5 w-5" strokeWidth={1.6} />
            </span>
            <div className="min-w-0">
              <h2
                id="privacy-policy-modal-title"
                className="font-display text-lg font-semibold tracking-[-0.02em] text-[var(--color-text-primary)]"
              >
                Local-first privacy policy
              </h2>
              <p className="mt-0.5 text-xs text-[var(--color-text-muted)]">
                CLI, Live Production Dashboard, Local Studio UI, OBS watcher, MCP server, and
                website
              </p>
            </div>
          </div>

          <button
            ref={closeButtonRef}
            type="button"
            onClick={onClose}
            className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-[var(--color-border-hairline)] bg-[var(--color-bg-raised)] text-[var(--color-text-muted)] transition-colors duration-150 hover:border-[var(--color-border-hover)] hover:text-[var(--color-text-primary)]"
            aria-label="Close privacy policy modal"
          >
            <X className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
          </button>
        </div>

        {/* Scrollable Content */}
        <div className="live-scroll flex-1 space-y-5 overflow-y-auto px-5 py-5">
          {/* Live Local-Binding Verification Strip */}
          <div
            aria-label="Local binding verification"
            className="live-inset-well overflow-hidden rounded-xl"
          >
            <div className="grid grid-cols-1 divide-y divide-[var(--color-border-hairline)] sm:grid-cols-2 sm:divide-x sm:divide-y-0">
              <div className="min-w-0 px-3.5 py-2.5">
                <div className="flex items-center gap-1.5 text-xs font-medium text-[var(--color-verified-text)]">
                  <Lock className="h-3.5 w-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                  <span>Bound origin (loopback 127.0.0.1)</span>
                </div>
                <p
                  translate="no"
                  title={boundOrigin}
                  className="mt-1 truncate font-mono text-xs text-[var(--color-text-primary)]"
                >
                  {boundOrigin}
                </p>
              </div>

              <div className="min-w-0 px-3.5 py-2.5">
                <div className="flex items-center gap-1.5 text-xs font-medium text-[var(--color-text-muted)]">
                  <Terminal className="h-3.5 w-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                  <span>Disable auto-launch UI</span>
                </div>
                <p translate="no" className="mt-1 font-mono text-xs text-[var(--color-text-primary)]">
                  --no-ui / QUIK_CLIP_UI_PORT=0
                </p>
              </div>
            </div>

            <div className="min-w-0 border-t border-[var(--color-border-hairline)] px-3.5 py-2.5">
              <div className="flex items-center gap-1.5 text-xs font-medium text-[var(--color-text-muted)]">
                <Database className="h-3.5 w-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                <span>Active SQLite store</span>
              </div>
              <p
                translate="no"
                title={resolvedDbPath}
                className="mt-1 truncate font-mono text-xs text-[var(--color-text-secondary)]"
              >
                {resolvedDbPath}
              </p>
            </div>
          </div>

          {/* 4 Local-First Commitments */}
          <dl className="divide-y divide-[var(--color-border-hairline)] border-t border-[var(--color-border-hairline)]">
            {PRIVACY_ITEMS.map((item) => (
              <div key={item.title} className="py-3.5 first:pt-3.5 last:pb-0">
                <dt className="text-sm font-medium text-[var(--color-text-primary)]">
                  {item.title}
                </dt>
                <dd className="mt-1.5 text-xs leading-relaxed text-[var(--color-text-secondary)]">
                  {item.body}
                </dd>
              </div>
            ))}
          </dl>
        </div>

        {/* Footer */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[var(--color-border-hairline)] bg-[var(--color-bg-base)]/60 px-5 py-3.5 text-xs">
          <div className="flex flex-wrap items-center gap-4">
            <span className="font-medium text-[var(--color-verified-text)]">
              Effective December 2026
            </span>
            <a
              href={`${GITHUB_URL}/issues`}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 font-medium text-[var(--color-text-secondary)] transition-colors duration-150 hover:text-[var(--color-text-primary)]"
            >
              <span>GitHub Issues</span>
              <ExternalLink
                className="h-3.5 w-3.5 shrink-0 text-[var(--color-text-muted)]"
                strokeWidth={1.6}
                aria-hidden="true"
              />
            </a>
            <a
              href={`${GITHUB_URL}/blob/main/LICENSE`}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 font-medium text-[var(--color-text-secondary)] transition-colors duration-150 hover:text-[var(--color-text-primary)]"
            >
              <Scale
                className="h-3.5 w-3.5 shrink-0 text-[var(--color-text-muted)]"
                strokeWidth={1.6}
                aria-hidden="true"
              />
              <span>MIT License</span>
              <ExternalLink
                className="h-3.5 w-3.5 shrink-0 text-[var(--color-text-muted)]"
                strokeWidth={1.6}
                aria-hidden="true"
              />
            </a>
          </div>

          <button
            type="button"
            onClick={onClose}
            className="btn-secondary inline-flex h-8 items-center rounded-lg px-3.5 text-xs font-medium"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
}
