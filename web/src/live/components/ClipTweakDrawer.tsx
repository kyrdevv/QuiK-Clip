import { useState, type FormEvent } from 'react';
import { AlertTriangle, Loader2, RefreshCw, X } from 'lucide-react';
import type { LiveClipItem, PresetsResponse } from '../types';

export interface ClipTweakDrawerProps {
  clip: LiveClipItem;
  source: string;
  presets: PresetsResponse;
  defaultCamBox?: string;
  defaultLogoBox?: string;
  defaultBgMusic?: boolean;
  defaultBgPreset?: string;
  defaultExportKits?: boolean;
  demoMode: boolean;
  onClose: () => void;
  onRerendered: (updatedClip: LiveClipItem) => void;
}

export default function ClipTweakDrawer({
  clip,
  source,
  presets,
  defaultCamBox = '',
  defaultLogoBox = '',
  defaultBgMusic = true,
  defaultBgPreset = '',
  defaultExportKits = true,
  demoMode,
  onClose,
  onRerendered,
}: ClipTweakDrawerProps) {
  const [startSec, setStartSec] = useState<string>(
    clip.start != null ? String(Number(clip.start).toFixed(1)) : '0'
  );
  const [endSec, setEndSec] = useState<string>(
    clip.end != null ? String(Number(clip.end).toFixed(1)) : '30'
  );
  const [hook, setHook] = useState<string>(clip.hook ?? '');
  const [mode, setMode] = useState<string>(clip.mode || presets.default_mode || 'split');
  const [captionStyle, setCaptionStyle] = useState<string>(
    clip.caption_style || presets.default_caption_preset || 'wordpop'
  );
  const [safeZone, setSafeZone] = useState<string>(
    clip.safe_zone || presets.default_safe_zone || 'universal'
  );
  const [camBox, setCamBox] = useState<string>(defaultCamBox);
  const [censorAudio, setCensorAudio] = useState<'none' | 'mute' | 'bleep'>('none');
  const [trimSilence, setTrimSilence] = useState<boolean>(presets.default_trim_silence);
  const [sfxPreset, setSfxPreset] = useState<string>(
    presets.default_sfx_enabled ? presets.default_sfx_preset : 'none'
  );

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);

    if (demoMode) {
      setError('Demo mode active — exit Demo Preview to re-render real local clips.');
      return;
    }

    const src = source.trim();
    if (!src) {
      setError('Missing source path or URL for re-render.');
      return;
    }

    const startVal = Number(startSec);
    const endVal = Number(endSec);
    if (!Number.isFinite(startVal) || !Number.isFinite(endVal) || startVal < 0 || endVal <= startVal) {
      setError('End time must be greater than Start time (>= 0).');
      return;
    }

    const body: Record<string, unknown> = {
      source: src,
      start: startVal,
      end: endVal,
      hook: hook.trim(),
      mode,
      caption_style: captionStyle,
      caption_preset: captionStyle,
      safe_zone: safeZone,
      censor: censorAudio !== 'none',
      censor_audio: censorAudio,
      trim_silence: trimSilence,
      sfx_enabled: sfxPreset !== 'none',
      sfx_preset: sfxPreset,
      bg_music: defaultBgMusic,
      bg_preset: defaultBgMusic ? defaultBgPreset : 'none',
      export_kits: defaultExportKits,
    };

    if (camBox.trim()) body.cam_box = camBox.trim();
    if (defaultLogoBox.trim()) body.logo_box = defaultLogoBox.trim();

    setSubmitting(true);
    try {
      const res = await fetch('/api/rerender', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      const data = (await res.json().catch(() => ({}))) as {
        ok?: boolean;
        clip?: LiveClipItem;
        error?: string;
      };
      if (!res.ok || !data.ok || !data.clip) {
        throw new Error(data.error || `Re-render failed (HTTP ${res.status})`);
      }

      const rawClip = data.clip;
      const updatedFileUrl =
        rawClip.file_url ||
        (rawClip.clip ? `/api/file?path=${encodeURIComponent(rawClip.clip)}&_t=${Date.now()}` : clip.file_url);

      onRerendered({
        ...clip,
        ...rawClip,
        hook: hook.trim() || rawClip.hook || clip.hook,
        start: startVal,
        end: endVal,
        duration: Math.max(0, endVal - startVal),
        mode,
        caption_style: captionStyle,
        safe_zone: safeZone,
        file_url: updatedFileUrl,
      });
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Re-render request failed');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <form
      onSubmit={handleSubmit}
      className="mt-3 space-y-3 border-t border-[var(--color-border-hairline)] pt-3"
    >
      <div className="flex items-center justify-between gap-2">
        <span className="font-mono text-xs font-semibold text-[var(--color-text-primary)]">
          Tweak & Re-Render Clip
        </span>
        <button
          type="button"
          onClick={onClose}
          className="inline-flex h-6 w-6 items-center justify-center rounded-md text-[var(--color-text-muted)] hover:bg-[var(--color-bg-elevated)] hover:text-[var(--color-text-primary)]"
          aria-label="Close tweak panel"
        >
          <X className="h-3.5 w-3.5" aria-hidden="true" />
        </button>
      </div>

      <div className="grid grid-cols-2 gap-2.5">
        <label className="space-y-1">
          <span className="block text-xs text-[var(--color-text-muted)]">Start (s)</span>
          <input
            type="number"
            step="0.1"
            min="0"
            value={startSec}
            onChange={(e) => setStartSec(e.target.value)}
            className="studio-input font-mono text-xs tabular"
          />
        </label>
        <label className="space-y-1">
          <span className="block text-xs text-[var(--color-text-muted)]">End (s)</span>
          <input
            type="number"
            step="0.1"
            min="0.5"
            value={endSec}
            onChange={(e) => setEndSec(e.target.value)}
            className="studio-input font-mono text-xs tabular"
          />
        </label>
      </div>

      <label className="block space-y-1">
        <span className="block text-xs text-[var(--color-text-muted)]">Hook Headline Override</span>
        <input
          type="text"
          value={hook}
          onChange={(e) => setHook(e.target.value)}
          placeholder="Top punchline hook text"
          className="studio-input text-xs"
        />
      </label>

      <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
        <label className="space-y-1">
          <span className="block text-xs text-[var(--color-text-muted)]">Mode</span>
          <select value={mode} onChange={(e) => setMode(e.target.value)} className="studio-select text-xs">
            {presets.modes.map((m) => (
              <option key={m.id} value={m.id}>
                {m.label}
              </option>
            ))}
          </select>
        </label>

        <label className="space-y-1">
          <span className="block text-xs text-[var(--color-text-muted)]">Caption Style</span>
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
          <span className="block text-xs text-[var(--color-text-muted)]">Safe Zone</span>
          <select value={safeZone} onChange={(e) => setSafeZone(e.target.value)} className="studio-select text-xs">
            {presets.safe_zones.map((sz) => (
              <option key={sz} value={sz}>
                {sz}
              </option>
            ))}
          </select>
        </label>
      </div>

      <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
        <label className="space-y-1">
          <span className="block text-xs text-[var(--color-text-muted)]">Facecam Box</span>
          <input
            type="text"
            value={camBox}
            onChange={(e) => setCamBox(e.target.value)}
            placeholder="x,y,w,h"
            className="studio-input font-mono text-xs tabular"
          />
        </label>

        <label className="space-y-1">
          <span className="block text-xs text-[var(--color-text-muted)]">Profanity Audio</span>
          <select
            value={censorAudio}
            onChange={(e) => setCensorAudio(e.target.value as 'none' | 'mute' | 'bleep')}
            className="studio-select text-xs"
          >
            <option value="none">None</option>
            <option value="mute">Mute</option>
            <option value="bleep">Bleep (1kHz)</option>
          </select>
        </label>

        <label className="space-y-1">
          <span className="block text-xs text-[var(--color-text-muted)]">Procedural SFX</span>
          <select value={sfxPreset} onChange={(e) => setSfxPreset(e.target.value)} className="studio-select text-xs">
            {presets.sfx_presets.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>
        </label>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
        <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-[var(--color-text-secondary)]">
          <input
            type="checkbox"
            checked={trimSilence}
            onChange={(e) => setTrimSilence(e.target.checked)}
            className="h-4 w-4 accent-[#C40029]"
          />
          <span>Trim Silence (auto-editor)</span>
        </label>

        <button
          type="submit"
          disabled={submitting}
          className="btn-primary inline-flex h-8 items-center gap-1.5 rounded-lg px-3.5 text-xs font-semibold"
        >
          {submitting ? (
            <>
              <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              <span>Re-Rendering...</span>
            </>
          ) : (
            <>
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Re-Render Clip</span>
            </>
          )}
        </button>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-lg border border-[var(--color-down-border)] bg-[var(--color-down-soft)] px-3 py-2 text-xs text-[var(--color-down-text)]"
        >
          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}
    </form>
  );
}
