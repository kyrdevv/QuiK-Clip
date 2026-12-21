import { useMemo } from 'react';
import {
  Award,
  Download,
  FileText,
  Film,
  Flame,
  Package,
  Play,
} from 'lucide-react';
import { GlareHover, SpotlightCard } from '@/components/reactbits';
import type { LiveClipItem, LiveJob } from '../types';
import {
  deriveArtifactUrl,
  formatDuration,
  formatScore,
  modeLabel,
} from '../utils/format';
import BroadcastMonitor from './BroadcastMonitor';

export interface ClipsShowcasePanelProps {
  clipsFeed: LiveClipItem[];
  selectedJob: LiveJob | null;
  filterBySelectedJob: boolean;
  onToggleFilterByJob: (byJob: boolean) => void;
  selectedClip: LiveClipItem | null;
  onSelectClip: (clip: LiveClipItem | null) => void;
  demoMode: boolean;
}

export default function ClipsShowcasePanel({
  clipsFeed,
  selectedJob,
  filterBySelectedJob,
  onToggleFilterByJob,
  selectedClip,
  onSelectClip,
  demoMode,
}: ClipsShowcasePanelProps) {
  const displayedClips = useMemo(() => {
    if (filterBySelectedJob && selectedJob) {
      if (selectedJob.clips && selectedJob.clips.length > 0) {
        return selectedJob.clips;
      }
      return clipsFeed.filter((c) => c.job_id === selectedJob.job_id);
    }
    return clipsFeed;
  }, [clipsFeed, selectedJob, filterBySelectedJob]);

  return (
    <section
      aria-label="Produced 9:16 Clips Showcase"
      className="surface-card flex min-w-0 flex-col rounded-2xl p-4 sm:p-5"
    >
      {/* Panel Header */}
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="font-display text-base font-semibold tracking-[-0.015em] text-[var(--color-text-primary)]">
            Produced 9:16 Clips
          </h2>
          <p className="mt-0.5 text-xs text-[var(--color-text-muted)]">
            Click any clip to inspect in the 9:16 Broadcast Monitor with safe-zone overlays
          </p>
        </div>

        <div className="flex items-center gap-2">
          {selectedJob && (
            <div className="inline-flex rounded-lg bg-[var(--color-bg-raised)] p-0.5">
              <button
                type="button"
                onClick={() => onToggleFilterByJob(false)}
                className={
                  !filterBySelectedJob
                    ? 'rounded-md bg-[var(--color-bg-elevated)] px-2.5 py-1 text-xs font-medium text-[var(--color-text-primary)]'
                    : 'rounded-md px-2.5 py-1 text-xs text-[var(--color-text-muted)] transition-colors duration-150 hover:text-[var(--color-text-secondary)]'
                }
              >
                All Clips
              </button>
              <button
                type="button"
                onClick={() => onToggleFilterByJob(true)}
                className={
                  filterBySelectedJob
                    ? 'rounded-md bg-[var(--color-bg-elevated)] px-2.5 py-1 text-xs font-medium text-[var(--color-text-primary)]'
                    : 'rounded-md px-2.5 py-1 text-xs text-[var(--color-text-muted)] transition-colors duration-150 hover:text-[var(--color-text-secondary)]'
                }
              >
                Selected Job
              </button>
            </div>
          )}

          <span className="rounded-md bg-[var(--color-bg-raised)] px-2 py-0.5 font-mono text-xs text-[var(--color-text-secondary)] tabular">
            {displayedClips.length}
          </span>
        </div>
      </div>

      {/* Inline 9:16 Broadcast Monitor */}
      {selectedClip && (
        <BroadcastMonitor
          clip={selectedClip}
          demoMode={demoMode}
          onClose={() => onSelectClip(null)}
        />
      )}

      {/* Clips Grid */}
      {displayedClips.length === 0 ? (
        <div className="flex flex-col items-center justify-center rounded-xl bg-[var(--color-bg-raised)] px-4 py-14 text-center">
          <Film className="h-7 w-7 text-[var(--color-text-muted)]" strokeWidth={1.5} aria-hidden="true" />
          <p className="mt-3 text-sm font-medium text-[var(--color-text-secondary)]">
            {filterBySelectedJob && selectedJob
              ? 'No clips rendered for this job yet'
              : 'No 9:16 clips produced yet'}
          </p>
          <p className="mt-1 max-w-[42ch] text-xs text-[var(--color-text-muted)]">
            {filterBySelectedJob && selectedJob
              ? 'Clips appear here in real time as soon as the rendering stage completes each segment.'
              : 'Start a local VOD or recording job and rendered clips will appear here live.'}
          </p>
          {filterBySelectedJob && clipsFeed.length > 0 && (
            <button
              type="button"
              onClick={() => onToggleFilterByJob(false)}
              className="btn-secondary mt-3 rounded-lg px-3 py-1.5 text-xs font-medium"
            >
              View All {clipsFeed.length} Clips
            </button>
          )}
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 xl:grid-cols-3">
          {displayedClips.map((clip, idx) => {
            const clipKey = `${clip.job_id ?? 'job'}-${clip.clip_name}-${idx}`;
            const fileUrl = clip.file_url ?? '';
            const hasFileUrl = Boolean(clip.file_url);
            const isSelected =
              selectedClip != null &&
              (selectedClip.file_url ?? '') === fileUrl &&
              selectedClip.clip_name === clip.clip_name &&
              (selectedClip.job_id ?? '') === (clip.job_id ?? '');
            const isSimulated = demoMode || fileUrl.startsWith('#demo');
            const srtUrl = isSimulated ? null : deriveArtifactUrl(clip.file_url, clip.srt, clip.srt_url);
            const kitUrl = isSimulated ? null : deriveArtifactUrl(clip.file_url, clip.kit_path, clip.kit_url);
            const bd = clip.score_breakdown ?? {};

            return (
              <SpotlightCard
                key={clipKey}
                spotlightColor={clip.is_top_highlight ? '#F59E0B' : '#FF0033'}
                intensity={0.12}
                borderGlow={clip.is_top_highlight ? 0.55 : 0.35}
                className={`group flex flex-col overflow-hidden rounded-xl border transition-colors duration-150 ${
                  isSelected
                    ? 'border-[var(--color-border-strong)] ring-1 ring-[var(--color-accent-border)]'
                    : clip.is_top_highlight
                      ? 'border-[var(--color-gold-border)]'
                      : 'border-[var(--color-border-hairline)] hover:border-[var(--color-border-hover)]'
                }`}
              >
                {/* Clickable 9:16 Poster Area */}
                <button
                  type="button"
                  onClick={() => onSelectClip(clip)}
                  className="relative block w-full text-left focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-[var(--color-text-primary)]"
                >
                  <GlareHover
                    width="100%"
                    height="auto"
                    background="transparent"
                    borderRadius="0px"
                    borderColor="transparent"
                    glareColor={clip.is_top_highlight ? '#F59E0B' : '#FFFFFF'}
                    glareOpacity={0.18}
                    variant="sheen"
                    className="w-full"
                  >
                    <div className="relative aspect-[9/14] w-full overflow-hidden bg-[#0A080F]">
                      {clip.cover_url ? (
                        <img
                          src={clip.cover_url}
                          alt={clip.hook || clip.clip_name}
                          loading="lazy"
                          className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-[1.03]"
                        />
                      ) : !isSimulated && hasFileUrl ? (
                        <video
                          src={fileUrl}
                          muted
                          playsInline
                          preload="metadata"
                          className="h-full w-full object-cover"
                        />
                      ) : (
                        <div className="clip-poster-fallback flex h-full w-full flex-col items-center justify-center p-4 text-center">
                          <span className="flex h-11 w-11 items-center justify-center rounded-full border border-[var(--color-border-hover)] bg-[rgba(9,8,12,0.72)] text-[var(--color-text-primary)] transition-transform duration-200 group-hover:scale-105">
                            <Play className="ml-0.5 h-4 w-4 fill-current" aria-hidden="true" />
                          </span>
                          <span className="mt-2.5 font-mono text-xs tracking-tight text-[var(--color-text-muted)]">
                            9:16 MONITOR READY
                          </span>
                        </div>
                      )}

                      {/* Top Badges Row */}
                      <div className="pointer-events-none absolute inset-x-2.5 top-2.5 flex items-start justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-1.5">
                          {clip.is_top_highlight && (
                            <span className="inline-flex items-center gap-1 rounded-md border border-[var(--color-gold-border)] bg-[rgba(9,8,12,0.82)] px-1.5 py-0.5 font-mono text-xs leading-none font-semibold tracking-tight text-[var(--color-gold)]">
                              <Award className="h-3 w-3" strokeWidth={2} aria-hidden="true" />
                              TOP 5
                            </span>
                          )}
                          {clip.virality_score != null && (
                            <span className="inline-flex items-center gap-1 rounded-md border border-[var(--color-border-hover)] bg-[rgba(9,8,12,0.82)] px-1.5 py-0.5 font-mono text-xs leading-none font-semibold tracking-tight text-[var(--color-gold)] tabular">
                              <Flame className="h-3 w-3" strokeWidth={2} aria-hidden="true" />
                              {formatScore(clip.virality_score)}
                            </span>
                          )}
                        </div>

                        {clip.duration != null && (
                          <span className="rounded-md bg-[rgba(9,8,12,0.82)] px-1.5 py-0.5 font-mono text-xs leading-none tracking-tight text-[var(--color-text-primary)] tabular">
                            {formatDuration(clip.duration)}
                          </span>
                        )}
                      </div>

                      {/* Bottom Vignette & Hook */}
                      <div className="media-scrim-bottom pointer-events-none absolute inset-x-0 bottom-0 p-3 pt-10">
                        {clip.mode && (
                          <span className="inline-block rounded bg-[rgba(9,8,12,0.72)] px-1.5 py-0.5 font-mono text-xs leading-none tracking-tight text-[var(--color-text-secondary)]">
                            {modeLabel(clip.mode)}
                          </span>
                        )}
                        <p className="mt-1.5 line-clamp-2 text-xs font-semibold leading-snug text-[var(--color-text-primary)]">
                          {clip.hook || clip.clip_name}
                        </p>
                      </div>
                    </div>
                  </GlareHover>
                </button>

                {/* Card Telemetry Footer */}
                <div className="flex flex-1 flex-col justify-between gap-2.5 bg-[var(--color-bg-surface)] p-3">
                  {/* Score Breakdown Chips */}
                  <div className="flex flex-wrap items-center gap-1.5 font-mono text-xs tracking-tight tabular">
                    {bd.energy != null && (
                      <span className="rounded bg-[var(--color-bg-raised)] px-1.5 py-0.5 text-[var(--color-text-secondary)]">
                        Energy <strong className="text-[var(--color-text-primary)]">{formatScore(bd.energy)}</strong>
                      </span>
                    )}
                    {bd.hook != null && (
                      <span className="rounded bg-[var(--color-bg-raised)] px-1.5 py-0.5 text-[var(--color-text-secondary)]">
                        Hook <strong className="text-[var(--color-text-primary)]">{formatScore(bd.hook)}</strong>
                      </span>
                    )}
                    {bd.chat != null && (
                      <span className="rounded bg-[var(--color-bg-raised)] px-1.5 py-0.5 text-[var(--color-text-secondary)]">
                        Chat <strong className="text-[var(--color-text-primary)]">{formatScore(bd.chat)}</strong>
                      </span>
                    )}
                    {bd.energy == null && bd.hook == null && bd.chat == null && (
                      <span className="truncate text-[var(--color-text-muted)]" title={clip.clip_name}>
                        {clip.clip_name}
                      </span>
                    )}
                  </div>

                  {/* Direct Download Links */}
                  <div className="flex items-center justify-between gap-1.5 border-t border-[var(--color-border-hairline)] pt-2">
                    <button
                      type="button"
                      onClick={() => onSelectClip(clip)}
                      className="inline-flex items-center gap-1 rounded-md bg-[var(--color-bg-raised)] px-2 py-1 font-mono text-xs font-medium tracking-tight text-[var(--color-text-primary)] transition-colors duration-150 hover:bg-[var(--color-bg-elevated)]"
                    >
                      <Play className="h-3 w-3 fill-current text-[var(--color-accent-text)]" aria-hidden="true" />
                      <span>Monitor</span>
                    </button>

                    <div className="flex items-center gap-1">
                      {!isSimulated && hasFileUrl && (
                        <a
                          href={fileUrl}
                          download={clip.clip_name}
                          onClick={(e) => e.stopPropagation()}
                          className="inline-flex h-7 items-center gap-1 rounded-md border border-[var(--color-border-hairline)] bg-[var(--color-bg-raised)] px-1.5 font-mono text-xs tracking-tight text-[var(--color-text-secondary)] transition-colors duration-150 hover:border-[var(--color-border-hover)] hover:text-[var(--color-text-primary)]"
                          title="Download MP4 clip"
                        >
                          <Download className="h-3 w-3" strokeWidth={1.75} aria-hidden="true" />
                          <span>MP4</span>
                        </a>
                      )}
                      {srtUrl && (
                        <a
                          href={srtUrl}
                          download
                          onClick={(e) => e.stopPropagation()}
                          className="inline-flex h-7 items-center gap-1 rounded-md border border-[var(--color-border-hairline)] bg-[var(--color-bg-raised)] px-1.5 font-mono text-xs tracking-tight text-[var(--color-text-secondary)] transition-colors duration-150 hover:border-[var(--color-border-hover)] hover:text-[var(--color-text-primary)]"
                          title="Download SRT captions"
                        >
                          <FileText className="h-3 w-3" strokeWidth={1.75} aria-hidden="true" />
                          <span>SRT</span>
                        </a>
                      )}
                      {kitUrl && (
                        <a
                          href={kitUrl}
                          download
                          onClick={(e) => e.stopPropagation()}
                          className="inline-flex h-7 items-center gap-1 rounded-md border border-[var(--color-border-hairline)] bg-[var(--color-bg-raised)] px-1.5 font-mono text-xs tracking-tight text-[var(--color-text-secondary)] transition-colors duration-150 hover:border-[var(--color-border-hover)] hover:text-[var(--color-text-primary)]"
                          title="Download Publish Kit"
                        >
                          <Package className="h-3 w-3" strokeWidth={1.75} aria-hidden="true" />
                          <span>Kit</span>
                        </a>
                      )}
                    </div>
                  </div>
                </div>
              </SpotlightCard>
            );
          })}
        </div>
      )}
    </section>
  );
}
