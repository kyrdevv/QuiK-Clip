import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react';
import {
  Activity,
  AlertTriangle,
  AudioLines,
  Award,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Download,
  FileText,
  Film,
  Flame,
  FolderOpen,
  Image as ImageIcon,
  Link2,
  Loader2,
  Package,
  Play,
  RefreshCw,
  ShieldCheck,
  SlidersHorizontal,
  Wrench,
} from 'lucide-react';
import { DEMO_PRESETS } from '../data/demoSnapshot';
import type {
  AudioQaResult,
  LiveClipItem,
  LiveJob,
  McpPresence,
  PresetsResponse,
  RecordingItem,
  SafeZonePreset,
} from '../types';
import {
  deriveArtifactUrl,
  formatDuration,
  formatFileSize,
  formatRelativeTime,
  formatScore,
  modeLabel,
} from '../utils/format';
import ClipTweakDrawer from './ClipTweakDrawer';
import FrameCalibrationCanvas from './FrameCalibrationCanvas';
import McpAgentBanner from './McpAgentBanner';

export interface StudioWorkbenchViewProps {
  allJobs: LiveJob[];
  clipsFeed: LiveClipItem[];
  mcp: McpPresence | undefined;
  mcpConnectedCount: number;
  demoMode: boolean;
  onJobLaunched: (jobId?: string) => void;
  onNavigateLive: () => void;
  onRefreshLive: () => Promise<void>;
}

const SAFE_ZONE_OVERLAYS: {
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

function getRecordingSizeMb(rec: RecordingItem): number | undefined {
  if (rec.size_mb != null && Number.isFinite(rec.size_mb)) return rec.size_mb;
  if (rec.size != null && Number.isFinite(rec.size)) return rec.size / 1048576;
  return undefined;
}

export default function StudioWorkbenchView({
  allJobs,
  clipsFeed,
  mcp,
  mcpConnectedCount,
  demoMode,
  onJobLaunched,
  onNavigateLive,
  onRefreshLive,
}: StudioWorkbenchViewProps) {
  const [presets, setPresets] = useState<PresetsResponse>(DEMO_PRESETS);
  const [recordings, setRecordings] = useState<RecordingItem[]>([]);
  const [loadingRecs, setLoadingRecs] = useState(false);
  const [recsError, setRecsError] = useState<string | null>(null);

  // Source state
  const [sourceMode, setSourceMode] = useState<'url' | 'local'>('url');
  const [vodUrl, setVodUrl] = useState('');
  const [chatOnly, setChatOnly] = useState(false);
  const [selectedLocalPath, setSelectedLocalPath] = useState('');
  const [customLocalPath, setCustomLocalPath] = useState('');

  // Calibration state
  const [camBox, setCamBox] = useState('');
  const [logoBox, setLogoBox] = useState('');

  // Core Controls
  const [campaign, setCampaign] = useState('');
  const [mode, setMode] = useState('split');
  const [captionStyle, setCaptionStyle] = useState('wordpop');
  const [safeZone, setSafeZone] = useState('universal');
  const [clipLen, setClipLen] = useState<number>(30);
  const [maxClips, setMaxClips] = useState<number>(0);
  const [hookOverride, setHookOverride] = useState('');
  const [bgMusic, setBgMusic] = useState<boolean>(true);
  const [bgPreset, setBgPreset] = useState<string>('chill_ukulele');
  const [censorAudio, setCensorAudio] = useState<'none' | 'mute' | 'bleep'>('none');
  const [exportKits, setExportKits] = useState<boolean>(true);

  // Advanced v3.2+
  const [advancedOpen, setAdvancedOpen] = useState(false);
  const [workers, setWorkers] = useState<number>(1);
  const [trimSilence, setTrimSilence] = useState<boolean>(false);
  const [sfxPreset, setSfxPreset] = useState<string>('none');
  const [punchZoom, setPunchZoom] = useState<boolean>(true);
  const [llmProofread, setLlmProofread] = useState<boolean>(false);
  const [hotwords, setHotwords] = useState('');
  const [layoutCuts, setLayoutCuts] = useState('');

  // Submission state
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [launchedJobId, setLaunchedJobId] = useState<string | null>(null);

  // Right column: Job Clip Deck + Preview + QA + Tweak
  const [selectedJobId, setSelectedJobId] = useState<string>('');
  const [previewSafeZone, setPreviewSafeZone] = useState<SafeZonePreset>('universal');
  const [selectedClipKey, setSelectedClipKey] = useState<string | null>(null);
  const [tweakClipKey, setTweakClipKey] = useState<string | null>(null);
  const [localClipOverrides, setLocalClipOverrides] = useState<Record<string, LiveClipItem>>({});
  const [qaByClip, setQaByClip] = useState<Record<string, AudioQaResult>>({});
  const [qaLoadingKey, setQaLoadingKey] = useState<string | null>(null);

  const fetchPresets = useCallback(async () => {
    if (demoMode) {
      setPresets(DEMO_PRESETS);
      return;
    }
    try {
      const res = await fetch('/api/presets', { cache: 'no-store' });
      if (!res.ok) return;
      const data = (await res.json()) as PresetsResponse;
      if (data && data.ok) {
        setPresets(data);
        setMode(data.default_mode || 'split');
        setCaptionStyle(data.default_caption_preset || 'wordpop');
        setSafeZone(data.default_safe_zone || 'universal');
        setMaxClips(typeof data.default_max_clips === 'number' ? data.default_max_clips : 0);
        setPunchZoom(Boolean(data.default_punch_zoom));
        setWorkers(data.default_workers || 1);
        setTrimSilence(Boolean(data.default_trim_silence));
        setSfxPreset(data.default_sfx_enabled ? data.default_sfx_preset || 'subtle' : 'none');
        setLlmProofread(Boolean(data.default_llm_proofread));
        if (data.bg_music) {
          setBgMusic(Boolean(data.bg_music.enabled));
          setBgPreset(data.bg_music.default_preset || 'chill_ukulele');
        }
      }
    } catch {
      // Keep defaults when offline
    }
  }, [demoMode]);

  const fetchRecordings = useCallback(async () => {
    if (demoMode) {
      setRecordings([
        {
          name: 'twitch_ranked_ascent_vod_2026-12-15.mp4',
          path: '/mnt/storage/recordings/twitch_ranked_ascent_vod_2026-12-15.mp4',
          size_mb: 2418.4,
          mtime: Date.now() - 1800_000,
        },
        {
          name: 'OBS_Replay_2026-12-15_22-14-09.mkv',
          path: '/mnt/storage/recordings/OBS_Replay_2026-12-15_22-14-09.mkv',
          size_mb: 612.8,
          mtime: Date.now() - 7200_000,
        },
      ]);
      setRecsError(null);
      return;
    }
    setLoadingRecs(true);
    setRecsError(null);
    try {
      const res = await fetch('/api/recordings', { cache: 'no-store' });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = (await res.json()) as { ok?: boolean; recordings?: RecordingItem[] };
      const list = Array.isArray(data.recordings) ? data.recordings : [];
      setRecordings(list);
      if (list.length > 0 && !selectedLocalPath) {
        setSelectedLocalPath(list[0].path);
      }
    } catch (err) {
      setRecsError(err instanceof Error ? err.message : 'Unable to scan local recordings');
    } finally {
      setLoadingRecs(false);
    }
  }, [demoMode, selectedLocalPath]);

  useEffect(() => {
    void fetchPresets();
  }, [fetchPresets]);

  useEffect(() => {
    void fetchRecordings();
  }, [fetchRecordings]);

  // Active local or URL source string
  const activeSource = useMemo(() => {
    if (sourceMode === 'url') return vodUrl.trim();
    return customLocalPath.trim() || selectedLocalPath.trim();
  }, [sourceMode, vodUrl, customLocalPath, selectedLocalPath]);

  const isUrlSource = sourceMode === 'url' || /^https?:\/\//i.test(activeSource);

  // Pick a default job for the right-side Clip Deck
  const effectiveJob = useMemo<LiveJob | null>(() => {
    if (selectedJobId) {
      const match = allJobs.find((j) => j.job_id === selectedJobId);
      if (match) return match;
    }
    const withClips = allJobs.find((j) => j.clips && j.clips.length > 0);
    return withClips ?? allJobs[0] ?? null;
  }, [allJobs, selectedJobId]);

  const deckClips = useMemo<LiveClipItem[]>(() => {
    const base = effectiveJob && effectiveJob.clips.length > 0 ? effectiveJob.clips : clipsFeed;
    return base.map((c) => localClipOverrides[c.clip] ?? c);
  }, [effectiveJob, clipsFeed, localClipOverrides]);

  const activeClip = useMemo<LiveClipItem | null>(() => {
    if (deckClips.length === 0) return null;
    if (selectedClipKey) {
      const found = deckClips.find((c) => c.clip === selectedClipKey);
      if (found) return found;
    }
    return deckClips[0];
  }, [deckClips, selectedClipKey]);

  const bgPresetKeys = useMemo(() => {
    const map = presets.bg_music?.presets || presets.bg_presets || {};
    const keys = Object.keys(map);
    return keys.length > 0 ? keys : ['chill_ukulele', 'cozy_lofi', 'comedy_gaming', 'ambient_rain'];
  }, [presets]);

  const handleLaunchJob = async (e: FormEvent) => {
    e.preventDefault();
    setSubmitError(null);
    setLaunchedJobId(null);

    if (!activeSource) {
      setSubmitError('Paste a Twitch/YouTube VOD link or select a local recording first.');
      return;
    }

    if (demoMode) {
      setSubmitError('Demo mode active — exit Demo Preview to submit a live production job.');
      return;
    }

    const payload: Record<string, unknown> = {
      source: activeSource,
      mode,
      clip_len: Math.max(5, Number(clipLen) || 30),
      max_clips: Math.max(0, Number(maxClips) || 0),
      hook: hookOverride.trim(),
      bg_music: bgMusic,
      bg_preset: bgMusic ? bgPreset : 'none',
      caption_preset: captionStyle,
      caption_style: captionStyle,
      safe_zone: safeZone,
      punch_zoom: punchZoom,
      workers: Math.max(1, Math.min(4, Number(workers) || 1)),
      trim_silence: trimSilence,
      sfx_enabled: sfxPreset !== 'none',
      sfx_preset: sfxPreset,
      llm_proofread: llmProofread,
      export_kits: exportKits,
      chat_only: isUrlSource ? chatOnly : false,
      censor: censorAudio !== 'none',
      censor_audio: censorAudio,
    };

    if (campaign) payload.campaign = campaign;
    if (camBox.trim()) payload.cam_box = camBox.trim();
    if (logoBox.trim()) payload.logo_box = logoBox.trim();
    if (hotwords.trim()) payload.hotwords = hotwords.trim();
    if (layoutCuts.trim() && mode === 'dynamic') payload.layout_cuts = layoutCuts.trim();

    setSubmitting(true);
    try {
      const res = await fetch('/api/jobs', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = (await res.json().catch(() => ({}))) as {
        ok?: boolean;
        job_id?: string;
        error?: string;
        detail?: string;
      };
      if (!res.ok || data.ok === false) {
        throw new Error(data.error || data.detail || `Failed to launch job (HTTP ${res.status})`);
      }
      const jid = data.job_id || '';
      setLaunchedJobId(jid || 'queued');
      if (jid) setSelectedJobId(jid);
      onJobLaunched(jid || undefined);
    } catch (err) {
      setSubmitError(err instanceof Error ? err.message : 'Unable to submit clip job');
    } finally {
      setSubmitting(false);
    }
  };

  const handleInspectAudio = async (clip: LiveClipItem) => {
    if (!clip.clip) return;
    if (demoMode) {
      setQaByClip((prev) => ({
        ...prev,
        [clip.clip]: {
          ok: true,
          loudness: { lufs: -14.1, true_peak_db: -1.8, clipped_samples: 0 },
          vad: { speech_pct: 84, silence_pct: 16 },
          asr: { low_confidence_words: [] },
          warnings: [],
        },
      }));
      return;
    }

    setQaLoadingKey(clip.clip);
    try {
      const res = await fetch('/api/inspect-audio', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ path: clip.clip, transcribe: false }),
      });
      const data = (await res.json().catch(() => ({}))) as AudioQaResult;
      if (!res.ok || data.error) {
        setQaByClip((prev) => ({
          ...prev,
          [clip.clip]: { error: data.error || `Audio QA failed (HTTP ${res.status})` },
        }));
      } else {
        setQaByClip((prev) => ({ ...prev, [clip.clip]: data }));
      }
    } catch (err) {
      setQaByClip((prev) => ({
        ...prev,
        [clip.clip]: { error: err instanceof Error ? err.message : 'Audio QA request failed' },
      }));
    } finally {
      setQaLoadingKey(null);
    }
  };

  const activeOverlay =
    SAFE_ZONE_OVERLAYS.find((o) => o.id === previewSafeZone) ?? SAFE_ZONE_OVERLAYS[0];

  const activeClipSimulated =
    demoMode || Boolean(activeClip?.file_url?.startsWith('#demo'));
  const activeClipSrtUrl =
    activeClip && !activeClipSimulated
      ? deriveArtifactUrl(activeClip.file_url, activeClip.srt, activeClip.srt_url)
      : null;
  const activeClipKitUrl =
    activeClip && !activeClipSimulated
      ? deriveArtifactUrl(activeClip.file_url, activeClip.kit_path, activeClip.kit_url)
      : null;
  const activeClipCoverUrl =
    activeClip && !activeClipSimulated
      ? deriveArtifactUrl(activeClip.file_url, activeClip.cover, activeClip.cover_url)
      : null;

  return (
    <div className="space-y-5">
      {/* Compact Autopilot Strip */}
      <McpAgentBanner
        mcp={mcp}
        fallbackConnectedCount={mcpConnectedCount}
        variant="compact"
      />

      {/* 2-Column NLE Studio Workbench */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1.08fr)_minmax(0,0.92fr)] xl:items-start">
        {/* LEFT COLUMN: Source + Calibration + Job Controls */}
        <form
          onSubmit={handleLaunchJob}
          className="surface-card divide-y divide-[var(--color-border-hairline)] rounded-2xl"
        >
          {/* Section 1: Source Selection */}
          <div className="space-y-3.5 p-4 sm:p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="font-display text-base font-semibold tracking-[-0.015em] text-[var(--color-text-primary)]">
                  Source & Frame Calibration
                </h2>
                <p className="text-xs text-[var(--color-text-muted)]">
                  Paste a Twitch, YouTube, or Kick VOD URL or pick a local OBS recording
                </p>
              </div>

              <div className="inline-flex rounded-lg border border-[var(--color-border-hairline)] bg-[var(--color-bg-base)] p-0.5">
                <button
                  type="button"
                  onClick={() => setSourceMode('url')}
                  className={`inline-flex h-7 items-center gap-1.5 rounded-md px-2.5 text-xs font-medium transition-colors duration-150 ${
                    sourceMode === 'url'
                      ? 'bg-[var(--color-bg-elevated)] text-[var(--color-text-primary)]'
                      : 'text-[var(--color-text-muted)] hover:text-[var(--color-text-secondary)]'
                  }`}
                >
                  <Link2 className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>VOD URL</span>
                </button>
                <button
                  type="button"
                  onClick={() => setSourceMode('local')}
                  className={`inline-flex h-7 items-center gap-1.5 rounded-md px-2.5 text-xs font-medium transition-colors duration-150 ${
                    sourceMode === 'local'
                      ? 'bg-[var(--color-bg-elevated)] text-[var(--color-text-primary)]'
                      : 'text-[var(--color-text-muted)] hover:text-[var(--color-text-secondary)]'
                  }`}
                >
                  <FolderOpen className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Local Recordings</span>
                </button>
              </div>
            </div>

            {sourceMode === 'url' ? (
              <div className="space-y-2.5">
                <label className="block space-y-1">
                  <span className="sr-only">VOD URL</span>
                  <input
                    type="text"
                    value={vodUrl}
                    onChange={(e) => setVodUrl(e.target.value)}
                    placeholder="https://www.twitch.tv/videos/... or https://youtube.com/watch?v=..."
                    className="studio-input font-mono text-xs"
                  />
                </label>
                <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-[var(--color-text-secondary)]">
                  <input
                    type="checkbox"
                    checked={chatOnly}
                    onChange={(e) => setChatOnly(e.target.checked)}
                    className="h-4 w-4 accent-[#C40029]"
                  />
                  <span>
                    Chat-only fast path{' '}
                    <span className="text-[var(--color-text-muted)]">
                      (Twitch VODs: scan chat spikes first, download only winning segments)
                    </span>
                  </span>
                </label>
              </div>
            ) : (
              <div className="space-y-2.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-xs text-[var(--color-text-muted)] tabular">
                    {recordings.length} local file{recordings.length === 1 ? '' : 's'} detected
                  </span>
                  <button
                    type="button"
                    onClick={() => void fetchRecordings()}
                    disabled={loadingRecs}
                    className="inline-flex items-center gap-1.5 rounded-md px-2 py-1 font-mono text-xs text-[var(--color-text-secondary)] hover:bg-[var(--color-bg-raised)] hover:text-[var(--color-text-primary)]"
                  >
                    <RefreshCw
                      className={`h-3.5 w-3.5 ${loadingRecs ? 'animate-spin' : ''}`}
                      aria-hidden="true"
                    />
                    <span>Refresh</span>
                  </button>
                </div>

                <div className="live-inset-well live-scroll max-h-40 overflow-y-auto rounded-xl p-1">
                  {loadingRecs ? (
                    <div className="flex items-center justify-center gap-2 py-6 font-mono text-xs text-[var(--color-text-muted)]">
                      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                      <span>Scanning input directory...</span>
                    </div>
                  ) : recsError ? (
                    <div className="px-3 py-4 text-xs text-[var(--color-warn)]">{recsError}</div>
                  ) : recordings.length === 0 ? (
                    <div className="px-3 py-5 text-center text-xs text-[var(--color-text-muted)]">
                      No local videos found in input_dir. Enter an absolute file path below.
                    </div>
                  ) : (
                    <div className="space-y-0.5">
                      {recordings.map((rec) => {
                        const picked = !customLocalPath.trim() && selectedLocalPath === rec.path;
                        const sizeMb = getRecordingSizeMb(rec);
                        return (
                          <button
                            key={rec.path}
                            type="button"
                            onClick={() => {
                              setSelectedLocalPath(rec.path);
                              setCustomLocalPath('');
                            }}
                            className={`flex w-full items-center justify-between gap-3 rounded-lg px-2.5 py-2 text-left transition-colors duration-150 ${
                              picked
                                ? 'bg-[var(--color-accent-soft)] text-[var(--color-text-primary)]'
                                : 'text-[var(--color-text-secondary)] hover:bg-[var(--color-bg-raised)]'
                            }`}
                          >
                            <span className="flex min-w-0 items-center gap-2">
                              <Film className="h-3.5 w-3.5 shrink-0 text-[var(--color-text-muted)]" aria-hidden="true" />
                              <span className="truncate text-xs font-medium">{rec.name}</span>
                            </span>
                            <span className="shrink-0 font-mono text-xs text-[var(--color-text-muted)] tabular">
                              {formatFileSize(sizeMb)} · {formatRelativeTime(rec.mtime)}
                            </span>
                          </button>
                        );
                      })}
                    </div>
                  )}
                </div>

                <input
                  type="text"
                  value={customLocalPath}
                  onChange={(e) => setCustomLocalPath(e.target.value)}
                  placeholder="Or enter a custom absolute local video path (/path/to/capture.mkv)"
                  className="studio-input font-mono text-xs"
                />
              </div>
            )}

            {/* 16:9 Interactive Frame Calibration Canvas */}
            <div className="pt-1">
              <FrameCalibrationCanvas
                source={activeSource}
                isUrlSource={isUrlSource}
                camBox={camBox}
                logoBox={logoBox}
                onCamBoxChange={setCamBox}
                onLogoBoxChange={setLogoBox}
                demoMode={demoMode}
              />
            </div>
          </div>

          {/* Section 2: Core Production Controls */}
          <div className="space-y-4 p-4 sm:p-5">
            <h3 className="font-display text-sm font-semibold text-[var(--color-text-primary)]">
              Reframe, Captions & Packaging
            </h3>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
              <label className="space-y-1">
                <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                  Campaign Profile
                </span>
                <select
                  value={campaign}
                  onChange={(e) => setCampaign(e.target.value)}
                  className="studio-select text-xs"
                >
                  <option value="">None (use config defaults)</option>
                  {presets.campaigns.map((c) => (
                    <option key={c.name} value={c.name}>
                      {c.name}
                      {c.description ? ` — ${c.description}` : ''}
                    </option>
                  ))}
                </select>
              </label>

              <label className="space-y-1">
                <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                  Layout Mode
                </span>
                <select
                  value={mode}
                  onChange={(e) => setMode(e.target.value)}
                  className="studio-select text-xs"
                >
                  {presets.modes.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.label}
                    </option>
                  ))}
                </select>
              </label>

              <label className="space-y-1">
                <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                  Caption Style
                </span>
                <select
                  value={captionStyle}
                  onChange={(e) => setCaptionStyle(e.target.value)}
                  className="studio-select text-xs"
                >
                  {presets.caption_presets.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.label}
                    </option>
                  ))}
                </select>
              </label>

              <label className="space-y-1">
                <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                  Safe Zone
                </span>
                <select
                  value={safeZone}
                  onChange={(e) => setSafeZone(e.target.value)}
                  className="studio-select text-xs"
                >
                  {presets.safe_zones.map((sz) => (
                    <option key={sz} value={sz}>
                      {sz}
                    </option>
                  ))}
                </select>
              </label>

              <label className="space-y-1">
                <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                  Target Clip Length (s)
                </span>
                <input
                  type="number"
                  min={8}
                  max={180}
                  value={clipLen}
                  onChange={(e) => setClipLen(Number(e.target.value) || 30)}
                  className="studio-input font-mono text-xs tabular"
                />
              </label>

              <label className="space-y-1">
                <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                  Max Clips <span className="text-[var(--color-text-muted)]">(0 = Unlimited)</span>
                </span>
                <input
                  type="number"
                  min={0}
                  max={100}
                  value={maxClips}
                  onChange={(e) => setMaxClips(Math.max(0, Number(e.target.value) || 0))}
                  className="studio-input font-mono text-xs tabular"
                />
              </label>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <label className="space-y-1">
                <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                  Hook Override (Optional)
                </span>
                <input
                  type="text"
                  value={hookOverride}
                  onChange={(e) => setHookOverride(e.target.value)}
                  placeholder="Leave blank for auto-detected punchline"
                  className="studio-input text-xs"
                />
              </label>

              <label className="space-y-1">
                <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                  Profanity Censor Audio
                </span>
                <select
                  value={censorAudio}
                  onChange={(e) => setCensorAudio(e.target.value as 'none' | 'mute' | 'bleep')}
                  className="studio-select text-xs"
                >
                  <option value="none">None (off)</option>
                  <option value="mute">Mute profane spans</option>
                  <option value="bleep">1 kHz Bleep profane spans</option>
                </select>
              </label>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-[var(--color-bg-raised)] px-3.5 py-2.5">
                <label className="inline-flex cursor-pointer items-center gap-2 text-xs font-medium text-[var(--color-text-primary)]">
                  <input
                    type="checkbox"
                    checked={bgMusic}
                    onChange={(e) => setBgMusic(e.target.checked)}
                    className="h-4 w-4 accent-[#C40029]"
                  />
                  <span>BG Music Bed</span>
                </label>
                <select
                  value={bgPreset}
                  disabled={!bgMusic}
                  onChange={(e) => setBgPreset(e.target.value)}
                  className="studio-select max-w-[165px] py-1 text-xs"
                  aria-label="Background music preset"
                >
                  {bgPresetKeys.map((k) => (
                    <option key={k} value={k}>
                      {k}
                    </option>
                  ))}
                </select>
              </div>

              <label className="flex cursor-pointer items-center justify-between gap-3 rounded-xl bg-[var(--color-bg-raised)] px-3.5 py-2.5">
                <div>
                  <div className="text-xs font-medium text-[var(--color-text-primary)]">
                    Export Publish Kits
                  </div>
                  <div className="text-xs text-[var(--color-text-muted)]">
                    SRT + cover frame + hashtags ZIP
                  </div>
                </div>
                <input
                  type="checkbox"
                  checked={exportKits}
                  onChange={(e) => setExportKits(e.target.checked)}
                  className="h-4 w-4 accent-[#C40029]"
                />
              </label>
            </div>
          </div>

          {/* Section 3: Collapsible Advanced (v3.2+) */}
          <div className="p-4 sm:p-5">
            <button
              type="button"
              onClick={() => setAdvancedOpen((prev) => !prev)}
              aria-expanded={advancedOpen}
              className="flex w-full items-center justify-between gap-2 text-left"
            >
              <span className="inline-flex items-center gap-2 text-xs font-semibold text-[var(--color-text-secondary)]">
                <SlidersHorizontal className="h-3.5 w-3.5 text-[var(--color-text-muted)]" aria-hidden="true" />
                <span>Advanced Engine Controls (v3.2+)</span>
              </span>
              {advancedOpen ? (
                <ChevronUp className="h-4 w-4 text-[var(--color-text-muted)]" aria-hidden="true" />
              ) : (
                <ChevronDown className="h-4 w-4 text-[var(--color-text-muted)]" aria-hidden="true" />
              )}
            </button>

            {advancedOpen && (
              <div className="mt-4 space-y-3">
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <label className="space-y-1">
                    <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                      Parallel Render Workers (1–4)
                    </span>
                    <input
                      type="number"
                      min={1}
                      max={4}
                      value={workers}
                      onChange={(e) =>
                        setWorkers(Math.max(1, Math.min(4, Number(e.target.value) || 1)))
                      }
                      className="studio-input font-mono text-xs tabular"
                    />
                  </label>

                  <label className="space-y-1">
                    <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                      Procedural SFX
                    </span>
                    <select
                      value={sfxPreset}
                      onChange={(e) => setSfxPreset(e.target.value)}
                      className="studio-select text-xs"
                    >
                      {presets.sfx_presets.map((p) => (
                        <option key={p} value={p}>
                          {p}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>

                <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                  <label className="flex cursor-pointer items-center gap-2 rounded-lg bg-[var(--color-bg-raised)] px-3 py-2 text-xs text-[var(--color-text-secondary)]">
                    <input
                      type="checkbox"
                      checked={trimSilence}
                      onChange={(e) => setTrimSilence(e.target.checked)}
                      className="h-4 w-4 accent-[#C40029]"
                    />
                    <span>Trim Silence</span>
                  </label>

                  <label className="flex cursor-pointer items-center gap-2 rounded-lg bg-[var(--color-bg-raised)] px-3 py-2 text-xs text-[var(--color-text-secondary)]">
                    <input
                      type="checkbox"
                      checked={punchZoom}
                      onChange={(e) => setPunchZoom(e.target.checked)}
                      className="h-4 w-4 accent-[#C40029]"
                    />
                    <span>Punch Zoom</span>
                  </label>

                  <label className="flex cursor-pointer items-center gap-2 rounded-lg bg-[var(--color-bg-raised)] px-3 py-2 text-xs text-[var(--color-text-secondary)]">
                    <input
                      type="checkbox"
                      checked={llmProofread}
                      onChange={(e) => setLlmProofread(e.target.checked)}
                      className="h-4 w-4 accent-[#C40029]"
                    />
                    <span>LLM Proofread</span>
                  </label>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <label className="space-y-1">
                    <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                      ASR Hotwords (comma-separated)
                    </span>
                    <input
                      type="text"
                      value={hotwords}
                      onChange={(e) => setHotwords(e.target.value)}
                      placeholder="Valorant, Reyna, Jett, Ascent"
                      className="studio-input text-xs"
                    />
                  </label>

                  <label className="space-y-1">
                    <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                      Dynamic Layout Cuts (when mode=dynamic)
                    </span>
                    <input
                      type="text"
                      value={layoutCuts}
                      onChange={(e) => setLayoutCuts(e.target.value)}
                      placeholder="0-8:split,8-20:track"
                      className="studio-input font-mono text-xs"
                    />
                  </label>
                </div>
              </div>
            )}
          </div>

          {/* Section 4: Submit Bar */}
          <div className="space-y-3 p-4 sm:p-5">
            {submitError && (
              <div
                role="alert"
                className="flex items-start gap-2 rounded-xl border border-[var(--color-down-border)] bg-[var(--color-down-soft)] px-3.5 py-2.5 text-xs text-[var(--color-down-text)]"
              >
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                <span>{submitError}</span>
              </div>
            )}

            {launchedJobId && (
              <div
                role="status"
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[var(--color-ok-border)] bg-[var(--color-ok-soft)] px-3.5 py-2.5 text-xs text-[var(--color-ok)]"
              >
                <span className="inline-flex items-center gap-2 font-medium">
                  <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>
                    Job queued (<code className="font-mono">{launchedJobId}</code>) — rendering locally.
                  </span>
                </span>
                <button
                  type="button"
                  onClick={onNavigateLive}
                  className="inline-flex items-center gap-1 rounded-md border border-[var(--color-ok-border)] bg-[rgba(9,8,12,0.55)] px-2.5 py-1 font-mono text-xs text-[var(--color-ok)] hover:bg-[rgba(9,8,12,0.85)]"
                >
                  <Activity className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Watch Live Pipeline</span>
                </button>
              </div>
            )}

            <div className="flex flex-wrap items-center justify-between gap-3">
              <p className="font-mono text-xs text-[var(--color-text-muted)]">
                100% local NVENC/FFmpeg execution · Zero cloud upload
              </p>
              <button
                type="submit"
                disabled={submitting || !activeSource}
                className="btn-primary inline-flex h-10 items-center gap-2 rounded-lg px-5 text-sm font-semibold"
              >
                {submitting ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                    <span>Queuing Job...</span>
                  </>
                ) : (
                  <>
                    <Play className="h-4 w-4 fill-current" aria-hidden="true" />
                    <span>Launch Clip Job</span>
                  </>
                )}
              </button>
            </div>
          </div>
        </form>

        {/* RIGHT COLUMN: Job Clip Deck + 9:16 Preview + Inline Tweak & Audio QA */}
        <section
          aria-label="Job Clip Deck and 9:16 Preview Monitor"
          className="surface-card divide-y divide-[var(--color-border-hairline)] rounded-2xl"
        >
          {/* Job Selector Header */}
          <div className="flex flex-wrap items-center justify-between gap-3 p-4 sm:p-5">
            <div className="min-w-0 flex-1">
              <h2 className="font-display text-base font-semibold tracking-[-0.015em] text-[var(--color-text-primary)]">
                9:16 Preview Monitor & Clip Deck
              </h2>
              <p className="text-xs text-[var(--color-text-muted)]">
                Inspect safe zones, run inline Audio QA, or tweak and re-render individual clips
              </p>
            </div>

            <div className="flex items-center gap-2">
              <select
                value={effectiveJob?.job_id ?? ''}
                onChange={(e) => {
                  setSelectedJobId(e.target.value);
                  setSelectedClipKey(null);
                  setTweakClipKey(null);
                }}
                aria-label="Select job to inspect"
                className="studio-select max-w-[230px] font-mono text-xs"
              >
                {allJobs.length === 0 ? (
                  <option value="">No jobs yet</option>
                ) : (
                  allJobs.map((j) => (
                    <option key={j.job_id} value={j.job_id}>
                      {j.job_id} ({j.clips.length} clips · {j.status})
                    </option>
                  ))
                )}
              </select>
              <button
                type="button"
                onClick={() => void onRefreshLive()}
                className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-[var(--color-border-hairline)] bg-[var(--color-bg-raised)] text-[var(--color-text-muted)] hover:border-[var(--color-border-hover)] hover:text-[var(--color-text-primary)]"
                aria-label="Refresh job list"
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
            </div>
          </div>

          {/* 9:16 Video Monitor + Safe-Zone HUD */}
          <div className="p-4 sm:p-5">
            {activeClip ? (
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-[204px_minmax(0,1fr)]">
                {/* 9:16 Player Frame */}
                <div className="mx-auto w-full max-w-[210px] sm:mx-0">
                  <div className="relative aspect-[9/16] w-full overflow-hidden rounded-xl border border-[var(--color-border-hover)] bg-[#07060A]">
                    {activeClipSimulated || !activeClip.file_url ? (
                      <div className="clip-poster-fallback flex h-full w-full flex-col items-center justify-between p-3 text-center">
                        <div className="flex w-full items-center justify-between font-mono text-xs text-[var(--color-text-secondary)]">
                          <span>9:16</span>
                          <span>{formatDuration(activeClip.duration)}</span>
                        </div>
                        <p className="font-display text-sm font-semibold leading-snug text-[var(--color-text-primary)]">
                          {activeClip.hook || activeClip.clip_name}
                        </p>
                        <span className="rounded bg-[rgba(9,8,12,0.8)] px-2 py-0.5 font-mono text-xs text-[var(--color-warn)]">
                          {activeClipSimulated ? 'Demo Preview' : 'No MP4 URL'}
                        </span>
                      </div>
                    ) : (
                      <video
                        key={activeClip.file_url}
                        src={activeClip.file_url}
                        poster={activeClipCoverUrl ?? undefined}
                        controls
                        playsInline
                        preload="metadata"
                        className="h-full w-full object-cover"
                      />
                    )}

                    {/* Safe-Zone HUD Overlay */}
                    {previewSafeZone !== 'off' && (
                      <div className="pointer-events-none absolute inset-0 z-10" aria-hidden="true">
                        <div
                          className="safe-zone-danger absolute inset-x-0 top-0 border-b"
                          style={{ height: `${activeOverlay.topPct}%` }}
                        />
                        <div
                          className="safe-zone-danger absolute right-0 border-l"
                          style={{
                            top: `${activeOverlay.topPct}%`,
                            bottom: `${activeOverlay.bottomPct}%`,
                            width: `${activeOverlay.rightPct}%`,
                          }}
                        />
                        <div
                          className="safe-zone-danger absolute inset-x-0 bottom-0 border-t"
                          style={{ height: `${activeOverlay.bottomPct}%` }}
                        />
                        <div
                          className="safe-zone-safe-box absolute left-1.5"
                          style={{
                            top: `calc(${activeOverlay.topPct}% + 3px)`,
                            bottom: `calc(${activeOverlay.bottomPct}% + 3px)`,
                            right: `calc(${activeOverlay.rightPct}% + 3px)`,
                          }}
                        >
                          <span className="absolute left-1 top-1 inline-flex items-center gap-1 rounded bg-[rgba(9,8,12,0.8)] px-1.5 py-0.5 font-mono text-xs leading-none text-[var(--color-ok)]">
                            <ShieldCheck className="h-3 w-3" aria-hidden="true" />
                            <span>SAFE</span>
                          </span>
                        </div>
                      </div>
                    )}
                  </div>
                </div>

                {/* Monitor Controls + Artifact Links */}
                <div className="flex min-w-0 flex-col justify-between gap-3">
                  <div className="space-y-2.5">
                    <div className="flex flex-wrap items-center gap-1 rounded-lg bg-[var(--color-bg-base)] p-0.5 border border-[var(--color-border-hairline)]">
                      {SAFE_ZONE_OVERLAYS.map((preset) => (
                        <button
                          key={preset.id}
                          type="button"
                          onClick={() => setPreviewSafeZone(preset.id)}
                          className={`rounded-md px-2 py-1 font-mono text-xs transition-colors duration-150 ${
                            previewSafeZone === preset.id
                              ? 'bg-[var(--color-bg-elevated)] font-medium text-[var(--color-text-primary)]'
                              : 'text-[var(--color-text-muted)] hover:text-[var(--color-text-secondary)]'
                          }`}
                        >
                          {preset.label}
                        </button>
                      ))}
                    </div>

                    <h3 className="font-display text-sm font-semibold leading-snug text-[var(--color-text-primary)] sm:text-base">
                      {activeClip.hook || activeClip.clip_name}
                    </h3>
                    <p
                      className="truncate font-mono text-xs text-[var(--color-text-muted)]"
                      title={activeClip.clip_name}
                    >
                      {activeClip.clip_name}
                    </p>

                    <div className="flex flex-wrap items-center gap-1.5 font-mono text-xs tabular">
                      {(activeClip.virality_score ?? activeClip.virality) != null && (
                        <span className="inline-flex items-center gap-1 rounded bg-[var(--color-warn-soft)] px-2 py-0.5 font-semibold text-[var(--color-warn)]">
                          <Flame className="h-3 w-3" aria-hidden="true" />
                          <span>{formatScore(activeClip.virality_score ?? activeClip.virality)}</span>
                        </span>
                      )}
                      {activeClip.mode && (
                        <span className="rounded bg-[var(--color-bg-raised)] px-2 py-0.5 text-[var(--color-text-secondary)]">
                          {modeLabel(activeClip.mode)}
                        </span>
                      )}
                      {activeClip.start != null && activeClip.end != null && (
                        <span className="rounded bg-[var(--color-bg-raised)] px-2 py-0.5 text-[var(--color-text-muted)]">
                          {formatDuration(activeClip.start)} – {formatDuration(activeClip.end)}
                        </span>
                      )}
                    </div>
                  </div>

                  {/* Direct Artifact Downloads */}
                  <div className="flex flex-wrap items-center gap-2 border-t border-[var(--color-border-hairline)] pt-3">
                    {!activeClipSimulated && activeClip.file_url ? (
                      <a
                        href={activeClip.file_url}
                        download={activeClip.clip_name}
                        className="btn-secondary inline-flex h-8 items-center gap-1.5 rounded-lg px-2.5 font-mono text-xs font-medium"
                      >
                        <Download className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>.MP4</span>
                      </a>
                    ) : (
                      <span className="rounded-md bg-[var(--color-bg-raised)] px-2.5 py-1 font-mono text-xs text-[var(--color-text-muted)]">
                        {activeClipSimulated ? 'Demo file' : 'MP4 pending'}
                      </span>
                    )}
                    {activeClipSrtUrl && (
                      <a
                        href={activeClipSrtUrl}
                        download
                        className="btn-secondary inline-flex h-8 items-center gap-1.5 rounded-lg px-2.5 font-mono text-xs"
                      >
                        <FileText className="h-3.5 w-3.5 text-[var(--color-text-muted)]" aria-hidden="true" />
                        <span>.SRT</span>
                      </a>
                    )}
                    {activeClipKitUrl && (
                      <a
                        href={activeClipKitUrl}
                        download
                        className="btn-secondary inline-flex h-8 items-center gap-1.5 rounded-lg px-2.5 font-mono text-xs"
                      >
                        <Package className="h-3.5 w-3.5 text-[var(--color-text-muted)]" aria-hidden="true" />
                        <span>.kit.zip</span>
                      </a>
                    )}
                    {activeClipCoverUrl && (
                      <a
                        href={activeClipCoverUrl}
                        download
                        className="btn-secondary inline-flex h-8 items-center gap-1.5 rounded-lg px-2.5 font-mono text-xs"
                      >
                        <ImageIcon className="h-3.5 w-3.5 text-[var(--color-text-muted)]" aria-hidden="true" />
                        <span>.cover.jpg</span>
                      </a>
                    )}
                  </div>
                </div>
              </div>
            ) : (
              <div className="flex flex-col items-center justify-center gap-2 rounded-xl bg-[var(--color-bg-base)] px-4 py-10 text-center">
                <Film className="h-7 w-7 text-[var(--color-text-muted)]" strokeWidth={1.5} aria-hidden="true" />
                <p className="text-sm font-medium text-[var(--color-text-primary)]">
                  No rendered clips in this job yet
                </p>
                <p className="max-w-sm text-xs text-[var(--color-text-muted)]">
                  Launch a clip job from the workbench or send a link to your MCP agent — clips appear here immediately as they finish rendering.
                </p>
              </div>
            )}
          </div>

          {/* Rendered Clips List with Audio QA + Tweak Drawer */}
          <div className="p-4 sm:p-5">
            <div className="mb-3 flex items-center justify-between gap-2">
              <span className="font-mono text-xs font-semibold text-[var(--color-text-secondary)] tabular">
                Rendered Clips ({deckClips.length})
              </span>
              {effectiveJob && (
                <span className="truncate font-mono text-xs text-[var(--color-text-muted)]">
                  {effectiveJob.source_name}
                </span>
              )}
            </div>

            {deckClips.length === 0 ? (
              <p className="text-xs text-[var(--color-text-muted)]">
                Clips from completed or running jobs will list here with per-clip Audio QA and Tweak & Re-Render controls.
              </p>
            ) : (
              <div className="live-scroll max-h-[460px] divide-y divide-[var(--color-border-hairline)] overflow-y-auto pr-1">
                {deckClips.map((clip) => {
                  const isSelected = activeClip?.clip === clip.clip;
                  const isTweaking = tweakClipKey === clip.clip;
                  const qa = qaByClip[clip.clip];
                  const isQaLoading = qaLoadingKey === clip.clip;
                  const vir = clip.virality_score ?? clip.virality ?? clip.score_breakdown?.virality;

                  return (
                    <div
                      key={clip.clip}
                      className={`py-3 transition-colors duration-150 ${
                        isSelected ? 'bg-[rgba(255,255,255,0.025)] -mx-2 px-2 rounded-lg' : ''
                      }`}
                    >
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div className="min-w-0 flex-1 space-y-1">
                          <div className="flex flex-wrap items-center gap-1.5 font-mono text-xs tabular">
                            {vir != null && (
                              <span className="inline-flex items-center gap-1 rounded bg-[var(--color-warn-soft)] px-1.5 py-0.5 font-semibold text-[var(--color-warn)]">
                                <Flame className="h-3 w-3" aria-hidden="true" />
                                {formatScore(vir)}
                              </span>
                            )}
                            {clip.is_top_highlight && (
                              <span className="inline-flex items-center gap-1 rounded bg-[var(--color-ok-soft)] px-1.5 py-0.5 font-semibold text-[var(--color-ok)]">
                                <Award className="h-3 w-3" aria-hidden="true" />
                                TOP
                              </span>
                            )}
                            {clip.campaign && (
                              <span className="rounded bg-[var(--color-stream-soft)] px-1.5 py-0.5 text-[var(--color-stream-text)]">
                                {clip.campaign}
                              </span>
                            )}
                            {typeof clip.censor_count === 'number' && clip.censor_count > 0 && (
                              <span className="rounded bg-[var(--color-accent-soft)] px-1.5 py-0.5 text-[var(--color-accent-text)]">
                                {clip.censor_count} censored
                              </span>
                            )}
                            {clip.duration != null && (
                              <span className="text-[var(--color-text-muted)]">
                                {formatDuration(clip.duration)}
                              </span>
                            )}
                          </div>

                          <p className="text-sm font-medium leading-snug text-[var(--color-text-primary)]">
                            {clip.hook || clip.clip_name}
                          </p>
                        </div>

                        <div className="flex shrink-0 items-center gap-1.5">
                          <button
                            type="button"
                            onClick={() => setSelectedClipKey(clip.clip)}
                            className={`inline-flex h-7 items-center gap-1 rounded-md px-2 font-mono text-xs font-medium transition-colors duration-150 ${
                              isSelected
                                ? 'bg-[var(--color-accent-soft)] text-[var(--color-accent-text)]'
                                : 'bg-[var(--color-bg-raised)] text-[var(--color-text-secondary)] hover:bg-[var(--color-bg-elevated)] hover:text-[var(--color-text-primary)]'
                            }`}
                          >
                            <Play className="h-3 w-3" aria-hidden="true" />
                            <span>{isSelected ? 'Loaded' : 'Preview'}</span>
                          </button>

                          <button
                            type="button"
                            onClick={() => void handleInspectAudio(clip)}
                            disabled={isQaLoading}
                            className="inline-flex h-7 items-center gap-1 rounded-md bg-[var(--color-bg-raised)] px-2 font-mono text-xs text-[var(--color-text-secondary)] transition-colors duration-150 hover:bg-[var(--color-bg-elevated)] hover:text-[var(--color-text-primary)]"
                          >
                            {isQaLoading ? (
                              <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
                            ) : (
                              <AudioLines className="h-3 w-3" aria-hidden="true" />
                            )}
                            <span>Audio QA</span>
                          </button>

                          <button
                            type="button"
                            onClick={() => setTweakClipKey(isTweaking ? null : clip.clip)}
                            className={`inline-flex h-7 items-center gap-1 rounded-md px-2 font-mono text-xs transition-colors duration-150 ${
                              isTweaking
                                ? 'bg-[var(--color-bg-elevated)] text-[var(--color-text-primary)]'
                                : 'bg-[var(--color-bg-raised)] text-[var(--color-text-secondary)] hover:bg-[var(--color-bg-elevated)] hover:text-[var(--color-text-primary)]'
                            }`}
                          >
                            <Wrench className="h-3 w-3" aria-hidden="true" />
                            <span>Tweak</span>
                          </button>
                        </div>
                      </div>

                      {/* Inline Audio QA Output */}
                      {qa && <InlineAudioQaSummary qa={qa} />}

                      {/* Inline Tweak & Re-Render Drawer */}
                      {isTweaking && (
                        <ClipTweakDrawer
                          clip={clip}
                          source={effectiveJob?.source || activeSource}
                          presets={presets}
                          defaultCamBox={camBox}
                          defaultLogoBox={logoBox}
                          defaultBgMusic={bgMusic}
                          defaultBgPreset={bgPreset}
                          defaultExportKits={exportKits}
                          demoMode={demoMode}
                          onClose={() => setTweakClipKey(null)}
                          onRerendered={(updated) => {
                            setLocalClipOverrides((prev) => ({
                              ...prev,
                              [clip.clip]: updated,
                              [updated.clip]: updated,
                            }));
                            setSelectedClipKey(updated.clip);
                            setQaByClip((prev) => {
                              const next = { ...prev };
                              delete next[clip.clip];
                              delete next[updated.clip];
                              return next;
                            });
                          }}
                        />
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}

function InlineAudioQaSummary({ qa }: { qa: AudioQaResult }) {
  if (qa.error) {
    return (
      <div className="mt-2 rounded-lg bg-[var(--color-down-soft)] px-2.5 py-1.5 font-mono text-xs text-[var(--color-down-text)]">
        Audio QA error: {qa.error}
      </div>
    );
  }

  const lufs = qa.loudness?.lufs;
  const peak = qa.loudness?.true_peak_db ?? qa.loudness?.peak_level_db;
  const speechPct = qa.vad?.speech_pct;
  const silencePct = qa.vad?.silence_pct;
  const lowWords = qa.asr?.low_confidence_words ?? [];
  const warnings = qa.warnings ?? [];
  const clipped = Number(qa.loudness?.clipped_samples ?? 0) > 0;
  const hasWarn = warnings.length > 0 || lowWords.length > 0 || clipped;

  return (
    <div
      className={`mt-2 space-y-1 rounded-lg px-2.5 py-2 font-mono text-xs tabular ${
        hasWarn
          ? 'bg-[var(--color-warn-soft)] text-[var(--color-warn)]'
          : 'bg-[var(--color-ok-soft)] text-[var(--color-ok)]'
      }`}
    >
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        {lufs != null && <span>{Number(lufs).toFixed(1)} LUFS</span>}
        {peak != null && <span>True Peak {Number(peak).toFixed(1)} dB</span>}
        {speechPct != null && <span>{Math.round(Number(speechPct))}% speech</span>}
        {silencePct != null && <span>{Math.round(Number(silencePct))}% silence</span>}
        {clipped && <span className="font-semibold text-[var(--color-down-text)]">CLIPPING</span>}
        {lowWords.length > 0 && <span>{lowWords.length} low-conf word(s)</span>}
        {!hasWarn && lufs == null && peak == null && <span>Audio QA passed</span>}
      </div>
      {warnings.length > 0 && (
        <div className="text-xs text-[var(--color-text-secondary)]">
          {warnings.join(' · ')}
        </div>
      )}
    </div>
  );
}
