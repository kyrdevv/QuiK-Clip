import { useState } from 'react';
import {
  Award,
  Download,
  FileText,
  Flame,
  Package,
  ShieldCheck,
  X,
} from 'lucide-react';
import { StarBorder } from '@/components/reactbits';
import type { LiveClipItem, SafeZonePreset } from '../types';
import {
  deriveArtifactUrl,
  formatDuration,
  formatScore,
  modeLabel,
  normalizeScorePercent,
} from '../utils/format';

export interface BroadcastMonitorProps {
  clip: LiveClipItem;
  demoMode: boolean;
  onClose: () => void;
}

const SAFE_ZONE_PRESETS: {
  id: SafeZonePreset;
  label: string;
  topPct: number;
  bottomPct: number;
  rightPct: number;
}[] = [
  { id: 'off', label: 'Off', topPct: 0, bottomPct: 0, rightPct: 0 },
  { id: 'universal', label: 'Universal', topPct: 12, bottomPct: 24, rightPct: 18 },
  { id: 'tiktok', label: 'TikTok', topPct: 11, bottomPct: 25, rightPct: 19 },
  { id: 'reels', label: 'Reels', topPct: 13, bottomPct: 21, rightPct: 15 },
  { id: 'shorts', label: 'Shorts', topPct: 10, bottomPct: 23, rightPct: 17 },
];

export default function BroadcastMonitor({ clip, demoMode, onClose }: BroadcastMonitorProps) {
  const [safeZone, setSafeZone] = useState<SafeZonePreset>('universal');

  const fileUrl = clip.file_url ?? '';
  const hasFileUrl = Boolean(clip.file_url);
  const isSimulated = demoMode || fileUrl.startsWith('#demo');
  const activePreset = SAFE_ZONE_PRESETS.find((p) => p.id === safeZone) ?? SAFE_ZONE_PRESETS[0];
  const srtUrl = isSimulated ? null : deriveArtifactUrl(clip.file_url, clip.srt, clip.srt_url);
  const kitUrl = isSimulated ? null : deriveArtifactUrl(clip.file_url, clip.kit_path, clip.kit_url);

  const breakdown = clip.score_breakdown ?? {};
  const breakdownItems = [
    { label: 'Energy', value: breakdown.energy, color: 'bg-[var(--color-accent-text)]' },
    { label: 'Hook', value: breakdown.hook, color: 'bg-[var(--color-gold)]' },
    { label: 'Chat Spike', value: breakdown.chat, color: 'bg-[var(--color-stream-text)]' },
    { label: 'Voice Bookmark', value: breakdown.voice_bookmark, color: 'bg-[var(--color-verified-text)]' },
  ].filter((item) => item.value != null && Number.isFinite(item.value));

  return (
    <div className="mb-4">
      <StarBorder
        as="div"
        color={clip.is_top_highlight ? '#F59E0B' : '#FF0033'}
        trailColor={clip.is_top_highlight ? '#FDE68A' : '#FF4D6D'}
        duration={9}
        thickness={1.2}
        radius={16}
        glow={0.32}
        sparkle={false}
        hover="brighten"
        className="w-full"
      >
        <div className="p-4 sm:p-5">
          {/* Monitor Bezel Top Chrome */}
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2 border-b border-[var(--color-border-hairline)] pb-3">
            <div className="flex items-center gap-2.5">
              <span className="rec-dot" aria-hidden="true" />
              <span className="font-mono text-xs font-semibold text-[var(--color-text-primary)]">
                9:16 BROADCAST MONITOR
              </span>
              {clip.duration != null && (
                <span className="rounded bg-[var(--color-bg-raised)] px-1.5 py-0.5 font-mono text-xs leading-none tracking-tight text-[var(--color-text-secondary)] tabular">
                  {formatDuration(clip.duration)}
                </span>
              )}
              {clip.is_top_highlight && (
                <span className="inline-flex items-center gap-1 rounded bg-[var(--color-gold-soft)] px-1.5 py-0.5 font-mono text-xs leading-none font-semibold tracking-tight text-[var(--color-gold)]">
                  <Award className="h-3 w-3" strokeWidth={2} aria-hidden="true" />
                  TOP 5
                </span>
              )}
            </div>

            <div className="flex items-center gap-2">
              <div className="flex flex-wrap items-center gap-1 rounded-lg bg-[var(--color-bg-raised)] p-0.5">
                {SAFE_ZONE_PRESETS.map((preset) => {
                  const selected = safeZone === preset.id;
                  return (
                    <button
                      key={preset.id}
                      type="button"
                      onClick={() => setSafeZone(preset.id)}
                      className={
                        selected
                          ? 'rounded-md bg-[var(--color-bg-elevated)] px-2 py-1 font-mono text-xs font-medium tracking-tight text-[var(--color-text-primary)] shadow-[inset_0_1px_0_var(--color-border-specular)]'
                          : 'rounded-md px-2 py-1 font-mono text-xs tracking-tight text-[var(--color-text-muted)] transition-colors duration-150 hover:text-[var(--color-text-secondary)]'
                      }
                    >
                      {preset.label}
                    </button>
                  );
                })}
              </div>

              <button
                type="button"
                onClick={onClose}
                className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-[var(--color-border-hairline)] bg-[var(--color-bg-raised)] text-[var(--color-text-muted)] transition-colors duration-150 hover:border-[var(--color-border-hover)] hover:text-[var(--color-text-primary)]"
                aria-label="Close broadcast monitor"
              >
                <X className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
              </button>
            </div>
          </div>

          {/* Monitor Content: 9:16 Player + Telemetry Inspector */}
          <div className="grid grid-cols-1 gap-5 md:grid-cols-[232px_minmax(0,1fr)]">
            {/* 9:16 Viewport */}
            <div className="mx-auto w-full max-w-[248px] md:mx-0">
              <div className="relative aspect-[9/16] w-full overflow-hidden rounded-xl border border-[var(--color-border-hover)] bg-[#07060A]">
                {isSimulated || !hasFileUrl ? (
                  <div className="clip-poster-fallback flex h-full w-full flex-col items-center justify-between p-4 text-center">
                    <div className="flex w-full items-center justify-between font-mono text-xs tracking-tight text-[var(--color-text-secondary)]">
                      <span>1080×1920</span>
                      <span>60 FPS</span>
                    </div>
                    <div className="space-y-2 px-2">
                      <span className="inline-flex items-center gap-1 rounded-md border border-[var(--color-gold-border)] bg-[var(--color-gold-soft)] px-2 py-0.5 font-mono text-xs leading-none font-semibold tracking-tight text-[var(--color-gold)]">
                        {isSimulated ? 'SIMULATED PREVIEW' : 'MEDIA PENDING'}
                      </span>
                      <p className="font-display text-sm font-semibold leading-snug text-[var(--color-text-primary)]">
                        {clip.hook || clip.clip_name}
                      </p>
                      <p className="font-mono text-xs text-[var(--color-text-muted)]">
                        {isSimulated
                          ? 'Real local MP4 plays natively here once rendered'
                          : 'Media file URL unavailable for this clip'}
                      </p>
                    </div>
                    <div className="w-full rounded-md bg-[rgba(9,8,12,0.75)] px-2 py-1 font-mono text-xs tracking-tight text-[var(--color-text-secondary)] tabular">
                      TC {formatDuration(clip.start)} → {formatDuration(clip.end)}
                    </div>
                  </div>
                ) : (
                  <video
                    key={fileUrl}
                    src={fileUrl}
                    poster={clip.cover_url ?? undefined}
                    controls
                    playsInline
                    preload="metadata"
                    className="h-full w-full object-cover"
                  />
                )}

                {/* Safe-Zone HUD Overlay (pointer-events-none so video controls remain usable) */}
                {safeZone !== 'off' && (
                  <div className="pointer-events-none absolute inset-0 z-10" aria-hidden="true">
                    {/* Top obstructed zone */}
                    <div
                      className="safe-zone-danger absolute inset-x-0 top-0 border-b"
                      style={{ height: `${activePreset.topPct}%` }}
                    >
                      <span className="absolute bottom-1 left-2 font-mono text-xs leading-none font-medium tracking-tight text-[var(--color-accent-text)]">
                        TOP HUD
                      </span>
                    </div>

                    {/* Right action column */}
                    <div
                      className="safe-zone-danger absolute right-0 border-l"
                      style={{
                        top: `${activePreset.topPct}%`,
                        bottom: `${activePreset.bottomPct}%`,
                        width: `${activePreset.rightPct}%`,
                      }}
                    />

                    {/* Bottom caption / chrome zone */}
                    <div
                      className="safe-zone-danger absolute inset-x-0 bottom-0 border-t"
                      style={{ height: `${activePreset.bottomPct}%` }}
                    >
                      <span className="absolute top-1 left-2 font-mono text-xs leading-none font-medium tracking-tight text-[var(--color-accent-text)]">
                        {activePreset.label.toUpperCase()} CHROME
                      </span>
                    </div>

                    {/* Safe title/action box */}
                    <div
                      className="safe-zone-safe-box absolute left-1.5"
                      style={{
                        top: `calc(${activePreset.topPct}% + 4px)`,
                        bottom: `calc(${activePreset.bottomPct}% + 4px)`,
                        right: `calc(${activePreset.rightPct}% + 4px)`,
                      }}
                    >
                      <span className="absolute top-1 left-1.5 inline-flex items-center gap-1 rounded bg-[rgba(9,8,12,0.72)] px-1.5 py-0.5 font-mono text-xs leading-none font-medium tracking-tight text-[var(--color-verified-text)]">
                        <ShieldCheck className="h-3 w-3" strokeWidth={2} />
                        SAFE
                      </span>
                    </div>
                  </div>
                )}
              </div>
            </div>

            {/* Right Metadata & Downloads */}
            <div className="flex min-w-0 flex-col justify-between gap-4">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  {clip.virality_score != null && (
                    <span className="inline-flex items-center gap-1 rounded-md border border-[var(--color-gold-border)] bg-[var(--color-gold-soft)] px-2 py-0.5 font-mono text-xs font-semibold text-[var(--color-gold)] tabular">
                      <Flame className="h-3.5 w-3.5" strokeWidth={2} aria-hidden="true" />
                      <span>Virality {formatScore(clip.virality_score)}</span>
                    </span>
                  )}
                  {clip.mode && (
                    <span className="rounded-md bg-[var(--color-bg-raised)] px-2 py-0.5 font-mono text-xs text-[var(--color-text-secondary)]">
                      {modeLabel(clip.mode)}
                    </span>
                  )}
                  {clip.start != null && clip.end != null && (
                    <span className="rounded-md bg-[var(--color-bg-raised)] px-2 py-0.5 font-mono text-xs text-[var(--color-text-muted)] tabular">
                      {formatDuration(clip.start)} – {formatDuration(clip.end)}
                    </span>
                  )}
                </div>

                <h3 className="font-display mt-3 text-base font-semibold leading-snug text-[var(--color-text-primary)] sm:text-lg">
                  {clip.hook || clip.clip_name}
                </h3>
                <p className="mt-1 truncate font-mono text-xs text-[var(--color-text-muted)]" title={clip.clip_name}>
                  {clip.clip_name}
                </p>

                {/* Score Breakdown */}
                {breakdownItems.length > 0 && (
                  <div className="mt-4 space-y-2.5 rounded-xl bg-[var(--color-bg-raised)] p-3.5">
                    <div className="font-mono text-xs font-medium text-[var(--color-text-muted)]">
                      Signal Breakdown
                    </div>
                    <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                      {breakdownItems.map((item) => {
                        const pct = normalizeScorePercent(item.value);
                        return (
                          <div key={item.label}>
                            <div className="mb-1 flex items-center justify-between text-xs">
                              <span className="text-[var(--color-text-secondary)]">{item.label}</span>
                              <span className="font-mono font-medium text-[var(--color-text-primary)] tabular">
                                {formatScore(item.value)}
                              </span>
                            </div>
                            <div className="score-bar-track">
                              <div
                                className={`score-bar-fill ${item.color}`}
                                style={{ transform: `scaleX(${pct / 100})` }}
                              />
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                )}
              </div>

              {/* Direct Export Links */}
              <div className="flex flex-wrap items-center gap-2 border-t border-[var(--color-border-hairline)] pt-3">
                {!isSimulated && hasFileUrl ? (
                  <a
                    href={fileUrl}
                    download={clip.clip_name}
                    className="btn-primary inline-flex h-9 items-center gap-1.5 rounded-lg px-3.5 text-xs font-semibold"
                  >
                    <Download className="h-3.5 w-3.5" strokeWidth={2} aria-hidden="true" />
                    <span>Download MP4</span>
                  </a>
                ) : (
                  <span className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-[var(--color-border-hairline)] bg-[var(--color-bg-raised)] px-3.5 font-mono text-xs text-[var(--color-text-muted)]">
                    {isSimulated ? 'Demo export disabled' : 'MP4 unavailable'}
                  </span>
                )}

                {srtUrl && (
                  <a
                    href={srtUrl}
                    download
                    className="btn-secondary inline-flex h-9 items-center gap-1.5 rounded-lg px-3 font-mono text-xs font-medium"
                  >
                    <FileText className="h-3.5 w-3.5 text-[var(--color-text-muted)]" strokeWidth={1.75} aria-hidden="true" />
                    <span>.SRT</span>
                  </a>
                )}

                {kitUrl && (
                  <a
                    href={kitUrl}
                    download
                    className="btn-secondary inline-flex h-9 items-center gap-1.5 rounded-lg px-3 font-mono text-xs font-medium"
                  >
                    <Package className="h-3.5 w-3.5 text-[var(--color-text-muted)]" strokeWidth={1.75} aria-hidden="true" />
                    <span>Publish Kit</span>
                  </a>
                )}
              </div>
            </div>
          </div>
        </div>
      </StarBorder>
    </div>
  );
}
