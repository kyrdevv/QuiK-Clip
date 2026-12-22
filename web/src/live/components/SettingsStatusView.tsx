import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  FolderOpen,
  Lock,
  RefreshCw,
  RotateCcw,
  Save,
  ShieldAlert,
  Loader2,
} from 'lucide-react';
import { DEMO_CONFIG_RESPONSE } from '../data/demoSnapshot';
import type { ConfigApiResponse, ConfigSaveResponse, ResolvedPathInfo } from '../types';
import SystemStatusMatrix from './SystemStatusMatrix';

export interface SettingsStatusViewProps {
  demoMode: boolean;
}

type ConfigRecord = Record<string, Record<string, unknown>>;

function deepClone<T>(val: T): T {
  return JSON.parse(JSON.stringify(val)) as T;
}

function getStr(cfg: ConfigRecord, section: string, key: string, fallback = ''): string {
  const val = cfg[section]?.[key];
  if (val == null) return fallback;
  return String(val);
}

function getNum(cfg: ConfigRecord, section: string, key: string, fallback = 0): number {
  const val = cfg[section]?.[key];
  if (val == null || val === '') return fallback;
  const n = Number(val);
  return Number.isFinite(n) ? n : fallback;
}

function parseClampedInt(raw: string, min: number, max: number, fallback: number): number {
  if (raw.trim() === '') return fallback;
  const n = Number(raw);
  if (!Number.isFinite(n)) return fallback;
  return Math.max(min, Math.min(max, Math.round(n)));
}

function parseClampedFloat(raw: string, min: number, max: number, fallback: number): number {
  if (raw.trim() === '') return fallback;
  const n = Number(raw);
  if (!Number.isFinite(n)) return fallback;
  return Math.max(min, Math.min(max, n));
}

function parseHashtags(raw: string): string[] {
  return raw
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean);
}

interface GpuDevicesParseResult {
  valid: boolean;
  devices: number[];
  invalidTokens: string[];
  error: string | null;
}

function validateGpuDevices(raw: string): GpuDevicesParseResult {
  const trimmed = raw.trim();
  if (!trimmed || trimmed.toLowerCase() === 'auto') {
    return { valid: true, devices: [], invalidTokens: [], error: null };
  }
  const seen = new Set<number>();
  const devices: number[] = [];
  const invalidTokens: string[] = [];
  for (const part of trimmed.split(/[\s,]+/)) {
    if (!part) continue;
    if (!/^\d+$/.test(part)) {
      invalidTokens.push(part);
      continue;
    }
    const idx = Number.parseInt(part, 10);
    if (Number.isInteger(idx) && idx >= 0) {
      if (!seen.has(idx)) {
        seen.add(idx);
        devices.push(idx);
      }
    } else {
      invalidTokens.push(part);
    }
  }
  if (invalidTokens.length > 0) {
    return {
      valid: false,
      devices: [],
      invalidTokens,
      error: `Invalid GPU index (${invalidTokens.join(', ')}). Use "auto" or non-negative integers like "0, 1".`,
    };
  }
  return { valid: true, devices, invalidTokens: [], error: null };
}

function parseGpuDevicesValue(val: unknown): number[] {
  if (Array.isArray(val)) {
    const seen = new Set<number>();
    const indices: number[] = [];
    for (const item of val) {
      const idx = typeof item === 'number' ? item : Number.parseInt(String(item), 10);
      if (Number.isInteger(idx) && idx >= 0 && !seen.has(idx)) {
        seen.add(idx);
        indices.push(idx);
      }
    }
    return indices;
  }
  if (typeof val === 'string') {
    const parsed = validateGpuDevices(val);
    return parsed.valid ? parsed.devices : [];
  }
  return [];
}

function formatGpuDevices(cfg: ConfigRecord): string {
  const list = parseGpuDevicesValue(cfg.render?.gpu_devices);
  return list.length > 0 ? list.join(', ') : 'auto';
}

function getBool(cfg: ConfigRecord, section: string, key: string, fallback = false): boolean {
  const val = cfg[section]?.[key];
  if (typeof val === 'boolean') return val;
  return fallback;
}

function getNestedRecord(cfg: ConfigRecord, section: string, key: string): Record<string, unknown> {
  const val = cfg[section]?.[key];
  return val && typeof val === 'object' && !Array.isArray(val)
    ? (val as Record<string, unknown>)
    : {};
}

function getStringList(cfg: ConfigRecord, section: string, key: string): string {
  const val = cfg[section]?.[key];
  if (Array.isArray(val)) return val.map(String).join(', ');
  if (typeof val === 'string') return val;
  return '';
}

function countDiffs(base: ConfigRecord, draft: ConfigRecord): number {
  const sections = new Set([...Object.keys(base), ...Object.keys(draft)]);
  let count = 0;
  for (const sec of sections) {
    const a = base[sec] ?? {};
    const b = draft[sec] ?? {};
    const keys = new Set([...Object.keys(a), ...Object.keys(b)]);
    for (const k of keys) {
      if (JSON.stringify(a[k]) !== JSON.stringify(b[k])) {
        count += 1;
      }
    }
  }
  return count;
}

const RESOLUTION_PRESETS = [
  { id: '1080x1920', label: '1080×1920 (Full HD Vertical)', w: 1080, h: 1920 },
  { id: '720x1280', label: '720×1280 (HD Vertical)', w: 720, h: 1280 },
  { id: 'custom', label: 'Custom W×H', w: 0, h: 0 },
];

export default function SettingsStatusView({ demoMode }: SettingsStatusViewProps) {
  const [meta, setMeta] = useState<ConfigApiResponse | null>(null);
  const [baseConfig, setBaseConfig] = useState<ConfigRecord>({});
  const [draftConfig, setDraftConfig] = useState<ConfigRecord>({});
  const [hashtagsText, setHashtagsText] = useState<string>('');
  const [gpuDevicesText, setGpuDevicesText] = useState<string>('auto');
  const [createMissingDirs, setCreateMissingDirs] = useState<boolean>(true);

  const [loading, setLoading] = useState<boolean>(true);
  const [saving, setSaving] = useState<boolean>(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [saveNotice, setSaveNotice] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);
  const [restartRequired, setRestartRequired] = useState<boolean>(false);
  const [restartFields, setRestartFields] = useState<string[]>([]);

  const loadConfig = useCallback(async () => {
    setSaveNotice(null);
    if (demoMode) {
      setMeta(DEMO_CONFIG_RESPONSE);
      setBaseConfig(deepClone(DEMO_CONFIG_RESPONSE.config));
      setDraftConfig(deepClone(DEMO_CONFIG_RESPONSE.config));
      setHashtagsText(getStringList(DEMO_CONFIG_RESPONSE.config, 'render', 'default_hashtags'));
      setGpuDevicesText(formatGpuDevices(DEMO_CONFIG_RESPONSE.config));
      setLoading(false);
      setLoadError(null);
      return;
    }

    setLoading(true);
    setLoadError(null);
    try {
      const res = await fetch('/api/config', { cache: 'no-store' });
      const data = (await res.json().catch(() => ({}))) as ConfigApiResponse;
      if (!res.ok || !data.ok) {
        throw new Error(data.error || `Failed to load config (HTTP ${res.status})`);
      }
      setMeta(data);
      const loaded = data.config || {};
      setBaseConfig(deepClone(loaded));
      setDraftConfig(deepClone(loaded));
      setHashtagsText(getStringList(loaded, 'render', 'default_hashtags'));
      setGpuDevicesText(formatGpuDevices(loaded));
    } catch (err) {
      setLoadError(err instanceof Error ? err.message : 'Unable to load config.json');
    } finally {
      setLoading(false);
    }
  }, [demoMode]);

  useEffect(() => {
    void loadConfig();
  }, [loadConfig]);

  const updateField = useCallback((section: string, key: string, value: unknown) => {
    setDraftConfig((prev) => ({
      ...prev,
      [section]: {
        ...(prev[section] ?? {}),
        [key]: value,
      },
    }));
  }, []);

  const updateNestedField = useCallback(
    (section: string, parentKey: string, childKey: string, value: unknown) => {
      setDraftConfig((prev) => {
        const currentParent =
          prev[section]?.[parentKey] && typeof prev[section][parentKey] === 'object'
            ? (prev[section][parentKey] as Record<string, unknown>)
            : {};
        return {
          ...prev,
          [section]: {
            ...(prev[section] ?? {}),
            [parentKey]: {
              ...currentParent,
              [childKey]: value,
            },
          },
        };
      });
    },
    []
  );

  const gpuDevicesValidation = useMemo(
    () => validateGpuDevices(gpuDevicesText),
    [gpuDevicesText]
  );

  const unsavedCount = useMemo(() => {
    const parsedGpuDevices = gpuDevicesValidation.devices;
    const hasBaseGpuDevices = baseConfig.render?.gpu_devices !== undefined;
    const baseGpuDevices = parseGpuDevicesValue(baseConfig.render?.gpu_devices);
    const gpuChanged =
      !gpuDevicesValidation.valid ||
      JSON.stringify(parsedGpuDevices) !== JSON.stringify(baseGpuDevices);
    const effectiveRender: Record<string, unknown> = {
      ...(draftConfig.render ?? {}),
      default_hashtags: parseHashtags(hashtagsText),
    };
    if (
      gpuDevicesValidation.valid &&
      (hasBaseGpuDevices || gpuChanged || draftConfig.render?.gpu_devices !== undefined)
    ) {
      effectiveRender.gpu_devices = parsedGpuDevices;
    }
    const effectiveDraft: ConfigRecord = {
      ...draftConfig,
      render: effectiveRender,
    };
    const baseDiffs = countDiffs(baseConfig, effectiveDraft);
    const baseTagsText = getStringList(baseConfig, 'render', 'default_hashtags');
    const tagsRawDirty = hashtagsText !== baseTagsText;
    const gpuRawDirty = gpuDevicesText.trim() !== formatGpuDevices(baseConfig);
    if (baseDiffs === 0 && (tagsRawDirty || gpuRawDirty || !gpuDevicesValidation.valid)) return 1;
    return baseDiffs;
  }, [baseConfig, draftConfig, hashtagsText, gpuDevicesText, gpuDevicesValidation]);

  const handleDiscard = () => {
    setDraftConfig(deepClone(baseConfig));
    setHashtagsText(getStringList(baseConfig, 'render', 'default_hashtags'));
    setGpuDevicesText(formatGpuDevices(baseConfig));
    setSaveNotice(null);
  };

  const handleSave = async () => {
    setSaveNotice(null);
    const gpuCheck = validateGpuDevices(gpuDevicesText);
    if (!gpuCheck.valid) {
      setSaveNotice({
        type: 'err',
        text: gpuCheck.error || 'GPU Devices must be "auto" or comma-separated non-negative indices (e.g. "0, 1").',
      });
      return;
    }
    const parsedHashtags = parseHashtags(hashtagsText);
    const parsedGpuDevices = gpuCheck.devices;
    const committedDraft: ConfigRecord = {
      ...draftConfig,
      render: {
        ...(draftConfig.render ?? {}),
        default_hashtags: parsedHashtags,
        gpu_devices: parsedGpuDevices,
      },
    };
    setDraftConfig(committedDraft);
    setHashtagsText(parsedHashtags.join(', '));
    setGpuDevicesText(parsedGpuDevices.length > 0 ? parsedGpuDevices.join(', ') : 'auto');

    if (demoMode) {
      setSaveNotice({
        type: 'ok',
        text: 'Demo mode: changes validated locally (exit Demo Preview to write real config.json).',
      });
      setBaseConfig(deepClone(committedDraft));
      return;
    }

    // Build partial diff payload covering only editable sections
    const editableSections = [
      'paths',
      'render',
      'reframe',
      'captions',
      'censor',
      'detection',
      'asr',
      'llm',
      'server',
    ];
    const patch: ConfigRecord = {};
    for (const sec of editableSections) {
      if (committedDraft[sec]) {
        const secCopy = { ...committedDraft[sec] };
        if (sec === 'server') {
          delete secCopy.auth_enabled;
          delete secCopy.api_key_count;
          delete secCopy.api_keys;
        }
        patch[sec] = secCopy;
      }
    }

    setSaving(true);
    try {
      const res = await fetch('/api/config', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          config: patch,
          create_missing_dirs: createMissingDirs,
        }),
      });
      const data = (await res.json().catch(() => ({}))) as ConfigSaveResponse;
      if (!res.ok || !data.ok) {
        throw new Error(data.error || `Save failed (HTTP ${res.status})`);
      }

      if (data.config) {
        setBaseConfig(deepClone(data.config));
        setDraftConfig(deepClone(data.config));
        setHashtagsText(getStringList(data.config, 'render', 'default_hashtags'));
        setGpuDevicesText(formatGpuDevices(data.config));
      } else {
        setBaseConfig(deepClone(committedDraft));
      }

      if (data.resolved_paths) {
        setMeta((prev) =>
          prev
            ? {
                ...prev,
                config_path: data.saved_path || prev.config_path,
                config_exists: true,
                resolved_paths: data.resolved_paths!,
              }
            : prev
        );
      }

      setRestartRequired(Boolean(data.restart_required));
      setRestartFields(Array.isArray(data.restart_fields) ? data.restart_fields : []);
      setSaveNotice({
        type: 'ok',
        text: `Saved to ${data.saved_path || meta?.config_path || 'config.json'}`,
      });
    } catch (err) {
      setSaveNotice({
        type: 'err',
        text: err instanceof Error ? err.message : 'Unable to save config.json',
      });
    } finally {
      setSaving(false);
    }
  };

  // Current render resolution helper
  const renderW = getNum(draftConfig, 'render', 'width', 1080);
  const renderH = getNum(draftConfig, 'render', 'height', 1920);
  const resPresetId =
    renderW === 1080 && renderH === 1920
      ? '1080x1920'
      : renderW === 720 && renderH === 1280
        ? '720x1280'
        : 'custom';

  const watermark = getNestedRecord(draftConfig, 'render', 'watermark');
  const authEnabled = getBool(draftConfig, 'server', 'auth_enabled', false);
  const apiKeyCount = getNum(draftConfig, 'server', 'api_key_count', 0);

  return (
    <div className="space-y-5">
      {/* Top: Live System & FastAPI/MCP Health Matrix */}
      <SystemStatusMatrix demoMode={demoMode} />

      {/* Bottom: config.json Live Settings Editor */}
      <section
        aria-label="config.json Live Settings Editor"
        className="surface-card divide-y divide-[var(--color-border-hairline)] rounded-2xl"
      >
        {/* Editor Sticky Action Header */}
        <div className="flex flex-wrap items-center justify-between gap-3 p-4 sm:p-5">
          <div className="min-w-0 space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="font-display text-lg font-semibold tracking-[-0.02em] text-[var(--color-text-primary)]">
                config.json Live Settings
              </h2>
              {meta && (
                <span
                  className={`rounded px-2 py-0.5 font-mono text-xs font-medium ${
                    meta.config_writable
                      ? 'bg-[var(--color-ok-soft)] text-[var(--color-ok)]'
                      : 'bg-[var(--color-warn-soft)] text-[var(--color-warn)]'
                  }`}
                >
                  {meta.config_writable ? 'WRITABLE' : 'READ-ONLY'}
                </span>
              )}
              {unsavedCount > 0 && (
                <span className="rounded bg-[var(--color-warn-soft)] px-2 py-0.5 font-mono text-xs font-semibold text-[var(--color-warn)] tabular">
                  {unsavedCount} unsaved change{unsavedCount === 1 ? '' : 's'}
                </span>
              )}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <p
                className="truncate font-mono text-xs text-[var(--color-text-muted)]"
                title={meta?.config_path || 'Loading path...'}
              >
                {meta?.config_path || 'Loading config.json path...'}
              </p>
              {meta && meta.config_exists === false && (
                <span className="shrink-0 rounded border border-[var(--color-warn-border)] bg-[var(--color-warn-soft)] px-2 py-0.5 font-mono text-xs font-medium text-[var(--color-warn)]">
                  Not yet created
                </span>
              )}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => void loadConfig()}
              disabled={loading || saving}
              className="btn-secondary inline-flex h-9 items-center gap-1.5 rounded-lg px-3 text-xs font-medium"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} aria-hidden="true" />
              <span>Reload</span>
            </button>

            <button
              type="button"
              onClick={handleDiscard}
              disabled={unsavedCount === 0 || saving}
              className="btn-secondary inline-flex h-9 items-center gap-1.5 rounded-lg px-3 text-xs font-medium"
            >
              <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Discard</span>
            </button>

            <button
              type="button"
              onClick={() => void handleSave()}
              disabled={
                saving ||
                loading ||
                !gpuDevicesValidation.valid ||
                (meta !== null && !meta.config_writable && !demoMode)
              }
              className="btn-primary inline-flex h-9 items-center gap-2 rounded-lg px-4 text-xs font-semibold sm:text-sm"
            >
              {saving ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  <span>Saving...</span>
                </>
              ) : (
                <>
                  <Save className="h-4 w-4" aria-hidden="true" />
                  <span>Save to config.json</span>
                </>
              )}
            </button>
          </div>
        </div>

        {/* Notices: Load Error / Save Toast / Conditional Restart Banner */}
        {(loadError || saveNotice || restartRequired) && (
          <div className="space-y-2.5 px-4 py-3 sm:px-5">
            {loadError && (
              <div
                role="alert"
                className="flex items-center gap-2 rounded-xl border border-[var(--color-down-border)] bg-[var(--color-down-soft)] px-3.5 py-2.5 text-xs text-[var(--color-down-text)]"
              >
                <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>{loadError}</span>
              </div>
            )}

            {saveNotice && (
              <div
                role="status"
                className={`flex items-center gap-2 rounded-xl border px-3.5 py-2.5 text-xs ${
                  saveNotice.type === 'ok'
                    ? 'border-[var(--color-ok-border)] bg-[var(--color-ok-soft)] text-[var(--color-ok)]'
                    : 'border-[var(--color-down-border)] bg-[var(--color-down-soft)] text-[var(--color-down-text)]'
                }`}
              >
                {saveNotice.type === 'ok' ? (
                  <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
                ) : (
                  <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
                )}
                <span>{saveNotice.text}</span>
              </div>
            )}

            {restartRequired && (
              <div
                role="status"
                className="flex flex-wrap items-center gap-2 rounded-xl border border-[var(--color-warn-border)] bg-[var(--color-warn-soft)] px-3.5 py-2.5 text-xs text-[var(--color-warn)]"
              >
                <ShieldAlert className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>
                  Restart MCP/UI to apply server/queue changes
                  {restartFields.length > 0 ? ` (${restartFields.join(', ')})` : ''}.
                </span>
              </div>
            )}
          </div>
        )}

        {loading && !meta ? (
          <div className="flex items-center justify-center gap-2 py-12 font-mono text-xs text-[var(--color-text-muted)]">
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            <span>Loading config.json...</span>
          </div>
        ) : (
          <>
            {/* SECTION 1: Folder Locations (paths) */}
            <div className="space-y-4 p-4 sm:p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="font-display text-base font-semibold text-[var(--color-text-primary)]">
                    1. Folder Locations
                  </h3>
                  <p className="text-xs text-[var(--color-text-muted)]">
                    Configure where recordings are scanned, temporary render files live, and finished 9:16 clips are written
                  </p>
                </div>

                <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-[var(--color-text-secondary)]">
                  <input
                    type="checkbox"
                    checked={createMissingDirs}
                    onChange={(e) => setCreateMissingDirs(e.target.checked)}
                    className="h-4 w-4 accent-[#C40029]"
                  />
                  <span>Create missing folders on save</span>
                </label>
              </div>

              <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
                {(
                  [
                    { key: 'input_dir', label: 'Input Folder (Recordings)' },
                    { key: 'work_dir', label: 'Work / Cache Folder' },
                    { key: 'output_dir', label: 'Output Folder (Finished Clips)' },
                  ] as const
                ).map(({ key, label }) => {
                  const info: ResolvedPathInfo | undefined = meta?.resolved_paths?.[key];
                  return (
                    <div key={key} className="space-y-2 rounded-xl bg-[var(--color-bg-raised)]/55 p-3.5">
                      <label className="block space-y-1">
                        <span className="flex items-center gap-1.5 text-xs font-semibold text-[var(--color-text-primary)]">
                          <FolderOpen className="h-3.5 w-3.5 text-[var(--color-text-muted)]" aria-hidden="true" />
                          <span>{label}</span>
                        </span>
                        <input
                          type="text"
                          value={getStr(draftConfig, 'paths', key)}
                          onChange={(e) => updateField('paths', key, e.target.value)}
                          className="studio-input font-mono text-xs"
                        />
                      </label>

                      {info && (
                        <div className="space-y-1 font-mono text-xs tabular">
                          <p
                            className="truncate text-[var(--color-text-muted)]"
                            title={info.resolved}
                          >
                            {info.resolved}
                          </p>
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span
                              className={`rounded px-1.5 py-0.5 ${
                                info.exists
                                  ? 'bg-[var(--color-ok-soft)] text-[var(--color-ok)]'
                                  : 'bg-[var(--color-warn-soft)] text-[var(--color-warn)]'
                              }`}
                            >
                              {info.exists ? 'Exists' : 'Missing'}
                            </span>
                            <span
                              className={`rounded px-1.5 py-0.5 ${
                                info.writable
                                  ? 'bg-[var(--color-ok-soft)] text-[var(--color-ok)]'
                                  : 'bg-[var(--color-down-soft)] text-[var(--color-down-text)]'
                              }`}
                            >
                              {info.writable ? 'Writable' : 'Read-only'}
                            </span>
                            {info.free_gb != null && (
                              <span className="rounded bg-[var(--color-bg-base)] px-1.5 py-0.5 text-[var(--color-text-secondary)]">
                                {info.free_gb.toFixed(1)} GB free
                              </span>
                            )}
                            {info.file_count != null && (
                              <span className="rounded bg-[var(--color-bg-base)] px-1.5 py-0.5 text-[var(--color-text-muted)]">
                                {info.file_count} files
                              </span>
                            )}
                          </div>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>

            {/* SECTION 2: Video & Audio Output (render) */}
            <div className="space-y-4 p-4 sm:p-5">
              <div>
                <h3 className="font-display text-base font-semibold text-[var(--color-text-primary)]">
                  2. Video & Audio Output
                </h3>
                <p className="text-xs text-[var(--color-text-muted)]">
                  Resolution, output codec, renderer profile, GPU encoders, loudness mastering (-14 LUFS), workers, hashtags, and sponsor watermark
                </p>
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <label className="space-y-1">
                  <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                    Resolution Preset
                  </span>
                  <select
                    value={resPresetId}
                    onChange={(e) => {
                      const pick = RESOLUTION_PRESETS.find((r) => r.id === e.target.value);
                      if (pick && pick.w > 0) {
                        updateField('render', 'width', pick.w);
                        updateField('render', 'height', pick.h);
                      }
                    }}
                    className="studio-select text-xs"
                  >
                    {RESOLUTION_PRESETS.map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.label}
                      </option>
                    ))}
                  </select>
                </label>

                <div className="grid grid-cols-2 gap-2">
                  <label className="space-y-1">
                    <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                      Width
                    </span>
                    <input
                      type="number"
                      min={360}
                      max={3840}
                      value={renderW}
                      onChange={(e) =>
                        updateField('render', 'width', parseClampedInt(e.target.value, 360, 3840, 1080))
                      }
                      className="studio-input font-mono text-xs tabular"
                    />
                  </label>
                  <label className="space-y-1">
                    <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                      Height
                    </span>
                    <input
                      type="number"
                      min={640}
                      max={3840}
                      value={renderH}
                      onChange={(e) =>
                        updateField('render', 'height', parseClampedInt(e.target.value, 640, 3840, 1920))
                      }
                      className="studio-input font-mono text-xs tabular"
                    />
                  </label>
                </div>

                <label className="space-y-1">
                  <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                    Frame Rate (FPS)
                  </span>
                  <select
                    value={String(getNum(draftConfig, 'render', 'fps', 30))}
                    onChange={(e) => updateField('render', 'fps', Number(e.target.value))}
                    className="studio-select font-mono text-xs tabular"
                  >
                    <option value="30">30 fps</option>
                    <option value="60">60 fps</option>
                  </select>
                </label>

                <label className="space-y-1">
                  <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                    Quality CQ (0–51)
                  </span>
                  <input
                    type="number"
                    min={0}
                    max={51}
                    value={getNum(draftConfig, 'render', 'cq', 25)}
                    onChange={(e) =>
                      updateField('render', 'cq', parseClampedInt(e.target.value, 0, 51, 25))
                    }
                    className="studio-input font-mono text-xs tabular"
                  />
                </label>

                <label className="space-y-1">
                  <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                    Output Codec
                  </span>
                  <select
                    value={getStr(draftConfig, 'render', 'codec', 'h264')}
                    onChange={(e) => updateField('render', 'codec', e.target.value)}
                    className="studio-select font-mono text-xs"
                  >
                    <option value="h264">h264 (Universal H.264)</option>
                    <option value="hevc">hevc (H.265 High-Efficiency)</option>
                    <option value="av1">av1 (AV1 RTX 40/50)</option>
                  </select>
                </label>

                <label className="space-y-1">
                  <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                    Renderer Profile
                  </span>
                  <select
                    value={getStr(draftConfig, 'render', 'renderer_profile', 'auto')}
                    onChange={(e) => updateField('render', 'renderer_profile', e.target.value)}
                    className="studio-select font-mono text-xs"
                  >
                    <option value="auto">auto (Auto GTX/RTX)</option>
                    <option value="balanced">balanced</option>
                    <option value="quality">quality</option>
                    <option value="speed">speed</option>
                    <option value="legacy">legacy</option>
                  </select>
                </label>

                <label className="space-y-1">
                  <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                    Primary Video Encoder
                  </span>
                  <select
                    value={getStr(draftConfig, 'render', 'encoder', 'auto')}
                    onChange={(e) => updateField('render', 'encoder', e.target.value)}
                    className="studio-select font-mono text-xs"
                  >
                    <option value="auto">auto (detect GPU & codec)</option>
                    <option value="h264_nvenc">h264_nvenc (NVIDIA NVENC)</option>
                    <option value="hevc_nvenc">hevc_nvenc (NVIDIA NVENC)</option>
                    <option value="av1_nvenc">av1_nvenc (NVIDIA NVENC)</option>
                    <option value="h264_videotoolbox">h264_videotoolbox (Apple VideoToolbox)</option>
                    <option value="hevc_videotoolbox">hevc_videotoolbox (Apple VideoToolbox)</option>
                    <option value="h264_amf">h264_amf (AMD AMF)</option>
                    <option value="hevc_amf">hevc_amf (AMD AMF)</option>
                    <option value="av1_amf">av1_amf (AMD AMF)</option>
                    <option value="h264_qsv">h264_qsv (Intel QSV)</option>
                    <option value="hevc_qsv">hevc_qsv (Intel QSV)</option>
                    <option value="av1_qsv">av1_qsv (Intel QSV)</option>
                    <option value="h264_vaapi">h264_vaapi (Linux VAAPI)</option>
                    <option value="hevc_vaapi">hevc_vaapi (Linux VAAPI)</option>
                    <option value="av1_vaapi">av1_vaapi (Linux VAAPI)</option>
                    <option value="libx264">libx264 (CPU)</option>
                    <option value="libx265">libx265 (CPU)</option>
                    <option value="libsvtav1">libsvtav1 (CPU)</option>
                  </select>
                </label>

                <label className="space-y-1">
                  <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                    Fallback Encoder
                  </span>
                  <select
                    value={getStr(draftConfig, 'render', 'fallback_encoder', 'libx264')}
                    onChange={(e) => updateField('render', 'fallback_encoder', e.target.value)}
                    className="studio-select font-mono text-xs"
                  >
                    <option value="libx264">libx264 (CPU)</option>
                    <option value="libx265">libx265 (CPU)</option>
                    <option value="libsvtav1">libsvtav1 (CPU)</option>
                    <option value="h264_nvenc">h264_nvenc (NVIDIA)</option>
                    <option value="h264_vaapi">h264_vaapi (Linux VAAPI)</option>
                    <option value="h264_qsv">h264_qsv (Intel QSV)</option>
                  </select>
                </label>

                <label className="space-y-1">
                  <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                    GPU Devices
                  </span>
                  <input
                    type="text"
                    value={gpuDevicesText}
                    aria-invalid={!gpuDevicesValidation.valid}
                    onChange={(e) => setGpuDevicesText(e.target.value)}
                    onBlur={() => {
                      const checked = validateGpuDevices(gpuDevicesText);
                      if (!checked.valid) return;
                      updateField('render', 'gpu_devices', checked.devices);
                      setGpuDevicesText(
                        checked.devices.length > 0 ? checked.devices.join(', ') : 'auto'
                      );
                    }}
                    placeholder="auto or 0, 1"
                    className={`studio-input font-mono text-xs tabular ${
                      !gpuDevicesValidation.valid
                        ? '!border-[var(--color-down-border)] bg-[var(--color-down-soft)]/40'
                        : ''
                    }`}
                  />
                  {gpuDevicesValidation.error && (
                    <span
                      role="alert"
                      className="block font-mono text-[11px] leading-snug text-[var(--color-down-text)]"
                    >
                      {gpuDevicesValidation.error}
                    </span>
                  )}
                </label>

                <label className="space-y-1">
                  <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                    Audio Bitrate
                  </span>
                  <select
                    value={getStr(draftConfig, 'render', 'audio_bitrate', '192k')}
                    onChange={(e) => updateField('render', 'audio_bitrate', e.target.value)}
                    className="studio-select font-mono text-xs"
                  >
                    <option value="128k">128k</option>
                    <option value="192k">192k</option>
                    <option value="256k">256k</option>
                    <option value="320k">320k</option>
                  </select>
                </label>

                <label className="space-y-1">
                  <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                    Audio Sample Rate
                  </span>
                  <select
                    value={String(getNum(draftConfig, 'render', 'audio_sample_rate', 48000))}
                    onChange={(e) => updateField('render', 'audio_sample_rate', Number(e.target.value))}
                    className="studio-select font-mono text-xs tabular"
                  >
                    <option value="48000">48000 Hz</option>
                    <option value="44100">44100 Hz</option>
                  </select>
                </label>

                <label className="space-y-1">
                  <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                    Render Workers (1–4)
                  </span>
                  <input
                    type="number"
                    min={1}
                    max={4}
                    value={getNum(draftConfig, 'render', 'render_workers', 1)}
                    onChange={(e) =>
                      updateField(
                        'render',
                        'render_workers',
                        parseClampedInt(e.target.value, 1, 4, 1)
                      )
                    }
                    className="studio-input font-mono text-xs tabular"
                  />
                </label>

                <label className="space-y-1">
                  <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                    Procedural SFX Preset
                  </span>
                  <select
                    value={getStr(draftConfig, 'render', 'sfx_preset', 'subtle')}
                    onChange={(e) => updateField('render', 'sfx_preset', e.target.value)}
                    className="studio-select text-xs"
                  >
                    <option value="none">none</option>
                    <option value="subtle">subtle</option>
                    <option value="punchy">punchy</option>
                  </select>
                </label>

                <label className="space-y-1">
                  <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                    Default Hashtags
                  </span>
                  <input
                    type="text"
                    value={hashtagsText}
                    onChange={(e) => setHashtagsText(e.target.value)}
                    onBlur={() => {
                      const parsed = parseHashtags(hashtagsText);
                      updateField('render', 'default_hashtags', parsed);
                      setHashtagsText(parsed.join(', '));
                    }}
                    placeholder="#shorts, #gaming, #clips"
                    className="studio-input font-mono text-xs"
                  />
                </label>

                <label className="space-y-1">
                  <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                    Max Hashtags
                  </span>
                  <input
                    type="number"
                    min={0}
                    max={15}
                    value={getNum(draftConfig, 'render', 'max_hashtags', 4)}
                    onChange={(e) =>
                      updateField('render', 'max_hashtags', parseClampedInt(e.target.value, 0, 15, 0))
                    }
                    className="studio-input font-mono text-xs tabular"
                  />
                </label>
              </div>

              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
                <ToggleChip
                  label="2-Pass -14 LUFS Loudnorm"
                  checked={getBool(draftConfig, 'render', 'loudnorm_enabled', true)}
                  onChange={(v) => updateField('render', 'loudnorm_enabled', v)}
                />
                <ToggleChip
                  label="True-Peak Limiter"
                  checked={getBool(draftConfig, 'render', 'limiter_enabled', true)}
                  onChange={(v) => updateField('render', 'limiter_enabled', v)}
                />
                <ToggleChip
                  label="Trim Silence (auto-editor)"
                  checked={getBool(draftConfig, 'render', 'trim_silence', false)}
                  onChange={(v) => updateField('render', 'trim_silence', v)}
                />
                <ToggleChip
                  label="Enable Procedural SFX"
                  checked={getBool(draftConfig, 'render', 'sfx_enabled', false)}
                  onChange={(v) => updateField('render', 'sfx_enabled', v)}
                />
              </div>

              {/* Sponsor Watermark Sub-row */}
              <div className="grid grid-cols-1 gap-3 border-t border-[var(--color-border-hairline)] pt-3 sm:grid-cols-2 lg:grid-cols-4">
                <label className="space-y-1">
                  <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                    Sponsor Watermark PNG Path
                  </span>
                  <input
                    type="text"
                    value={String(watermark.path ?? '')}
                    onChange={(e) => updateNestedField('render', 'watermark', 'path', e.target.value)}
                    placeholder="Optional ./assets/logo.png"
                    className="studio-input font-mono text-xs"
                  />
                </label>

                <label className="space-y-1">
                  <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                    Watermark Position
                  </span>
                  <select
                    value={String(watermark.position ?? 'top-right')}
                    onChange={(e) =>
                      updateNestedField('render', 'watermark', 'position', e.target.value)
                    }
                    className="studio-select text-xs"
                  >
                    <option value="top-right">top-right</option>
                    <option value="top-left">top-left</option>
                    <option value="bottom-right">bottom-right</option>
                    <option value="bottom-left">bottom-left</option>
                    <option value="top-center">top-center</option>
                    <option value="bottom-center">bottom-center</option>
                  </select>
                </label>

                <label className="space-y-1">
                  <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                    Watermark Scale (0.03–0.60)
                  </span>
                  <input
                    type="number"
                    step="0.01"
                    min="0.03"
                    max="0.60"
                    value={Number(watermark.scale ?? 0.18)}
                    onChange={(e) =>
                      updateNestedField(
                        'render',
                        'watermark',
                        'scale',
                        parseClampedFloat(e.target.value, 0.03, 0.6, 0.18)
                      )
                    }
                    className="studio-input font-mono text-xs tabular"
                  />
                </label>

                <label className="space-y-1">
                  <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                    Watermark Opacity (0–1)
                  </span>
                  <input
                    type="number"
                    step="0.05"
                    min="0.05"
                    max="1"
                    value={Number(watermark.opacity ?? 0.85)}
                    onChange={(e) =>
                      updateNestedField(
                        'render',
                        'watermark',
                        'opacity',
                        parseClampedFloat(e.target.value, 0.05, 1, 0.85)
                      )
                    }
                    className="studio-input font-mono text-xs tabular"
                  />
                </label>
              </div>
            </div>

            {/* SECTION 3: Reframe, Captions & Brand Safety */}
            <div className="space-y-4 p-4 sm:p-5">
              <div>
                <h3 className="font-display text-base font-semibold text-[var(--color-text-primary)]">
                  3. Reframe, Captions & Brand Safety
                </h3>
                <p className="text-xs text-[var(--color-text-muted)]">
                  Default vertical layout, creator branding, caption typography preset, streamer credits, and profanity censoring
                </p>
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <label className="space-y-1">
                  <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                    Default Reframe Mode
                  </span>
                  <select
                    value={getStr(draftConfig, 'reframe', 'default_mode', 'split')}
                    onChange={(e) => updateField('reframe', 'default_mode', e.target.value)}
                    className="studio-select text-xs"
                  >
                    <option value="split">split</option>
                    <option value="blur">blur</option>
                    <option value="greenscreen">greenscreen</option>
                    <option value="track">track</option>
                    <option value="dynamic">dynamic</option>
                  </select>
                </label>

                <label className="space-y-1">
                  <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                    Creator @handle
                  </span>
                  <input
                    type="text"
                    value={getStr(draftConfig, 'reframe', 'handle', '@dropzoneclips')}
                    onChange={(e) => updateField('reframe', 'handle', e.target.value)}
                    className="studio-input font-mono text-xs"
                  />
                </label>

                <label className="space-y-1">
                  <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                    Caption Preset
                  </span>
                  <select
                    value={getStr(draftConfig, 'captions', 'preset', 'wordpop')}
                    onChange={(e) => updateField('captions', 'preset', e.target.value)}
                    className="studio-select text-xs"
                  >
                    <option value="wordpop">wordpop</option>
                    <option value="hormozi">hormozi</option>
                    <option value="mrbeast">mrbeast</option>
                    <option value="minimal">minimal</option>
                    <option value="neon">neon</option>
                  </select>
                </label>

                <label className="space-y-1">
                  <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                    Caption Safe Zone
                  </span>
                  <select
                    value={getStr(draftConfig, 'captions', 'safe_zone', 'universal')}
                    onChange={(e) => updateField('captions', 'safe_zone', e.target.value)}
                    className="studio-select text-xs"
                  >
                    <option value="none">none</option>
                    <option value="universal">universal</option>
                    <option value="tiktok">tiktok</option>
                    <option value="reels">reels</option>
                    <option value="shorts">shorts</option>
                  </select>
                </label>

                <label className="space-y-1">
                  <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                    Streamer Credit Platform
                  </span>
                  <select
                    value={getStr(draftConfig, 'captions', 'credit_platform', 'auto')}
                    onChange={(e) => updateField('captions', 'credit_platform', e.target.value)}
                    className="studio-select text-xs"
                  >
                    <option value="auto">auto</option>
                    <option value="twitch">twitch</option>
                    <option value="youtube">youtube</option>
                    <option value="kick">kick</option>
                  </select>
                </label>

                <label className="space-y-1">
                  <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                    Profanity Audio Mode
                  </span>
                  <select
                    value={getStr(draftConfig, 'censor', 'audio_mode', 'mute')}
                    onChange={(e) => updateField('censor', 'audio_mode', e.target.value)}
                    className="studio-select text-xs"
                  >
                    <option value="none">none</option>
                    <option value="mute">mute</option>
                    <option value="bleep">bleep</option>
                  </select>
                </label>
              </div>

              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
                <ToggleChip
                  label="Punch Zoom"
                  checked={getBool(draftConfig, 'reframe', 'punch_zoom', false)}
                  onChange={(v) => updateField('reframe', 'punch_zoom', v)}
                />
                <ToggleChip
                  label="Logo Protect"
                  checked={getBool(draftConfig, 'reframe', 'logo_protect', true)}
                  onChange={(v) => updateField('reframe', 'logo_protect', v)}
                />
                <ToggleChip
                  label="Export .SRT Subtitles"
                  checked={getBool(draftConfig, 'captions', 'export_srt', true)}
                  onChange={(v) => updateField('captions', 'export_srt', v)}
                />
                <ToggleChip
                  label="LLM Proofread Captions"
                  checked={getBool(draftConfig, 'captions', 'llm_proofread', false)}
                  onChange={(v) => updateField('captions', 'llm_proofread', v)}
                />
                <ToggleChip
                  label="Streamer Credit Badge"
                  checked={getBool(draftConfig, 'captions', 'credit_enabled', true)}
                  onChange={(v) => updateField('captions', 'credit_enabled', v)}
                />
                <ToggleChip
                  label="Profanity Censor Enabled"
                  checked={getBool(draftConfig, 'censor', 'enabled', false)}
                  onChange={(v) => updateField('censor', 'enabled', v)}
                />
                <ToggleChip
                  label="Reject Profane Hooks"
                  checked={getBool(draftConfig, 'censor', 'reject_profane_hooks', true)}
                  onChange={(v) => updateField('censor', 'reject_profane_hooks', v)}
                />
              </div>
            </div>

            {/* SECTION 4: Detection, Whisper ASR, Local LLM & Server */}
            <div className="space-y-4 p-4 sm:p-5">
              <div>
                <h3 className="font-display text-base font-semibold text-[var(--color-text-primary)]">
                  4. Detection, Whisper ASR, Local LLM & MCP Server
                </h3>
                <p className="text-xs text-[var(--color-text-muted)]">
                  Highlight scoring thresholds, faster-whisper model selection, optional local Ollama endpoint, and FastMCP bind settings
                </p>
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <label className="space-y-1">
                  <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                    Max Clips (0 = Unlimited)
                  </span>
                  <input
                    type="number"
                    min={0}
                    max={100}
                    value={getNum(draftConfig, 'detection', 'max_clips', 0)}
                    onChange={(e) =>
                      updateField('detection', 'max_clips', parseClampedInt(e.target.value, 0, 100, 0))
                    }
                    className="studio-input font-mono text-xs tabular"
                  />
                </label>

                <label className="space-y-1">
                  <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                    Default Clip Length (s)
                  </span>
                  <input
                    type="number"
                    min={8}
                    max={180}
                    value={getNum(draftConfig, 'detection', 'clip_len_sec', 30)}
                    onChange={(e) =>
                      updateField(
                        'detection',
                        'clip_len_sec',
                        parseClampedInt(e.target.value, 8, 180, 30)
                      )
                    }
                    className="studio-input font-mono text-xs tabular"
                  />
                </label>

                <label className="space-y-1">
                  <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                    Min Virality Score
                  </span>
                  <input
                    type="number"
                    min={0}
                    max={100}
                    value={getNum(draftConfig, 'detection', 'min_virality_score', 45)}
                    onChange={(e) =>
                      updateField(
                        'detection',
                        'min_virality_score',
                        parseClampedInt(e.target.value, 0, 100, 0)
                      )
                    }
                    className="studio-input font-mono text-xs tabular"
                  />
                </label>

                <label className="space-y-1">
                  <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                    Whisper ASR Model
                  </span>
                  <select
                    value={getStr(draftConfig, 'asr', 'model', 'large-v3-turbo')}
                    onChange={(e) => updateField('asr', 'model', e.target.value)}
                    className="studio-select font-mono text-xs"
                  >
                    <option value="large-v3-turbo">large-v3-turbo</option>
                    <option value="medium">medium</option>
                    <option value="small">small</option>
                    <option value="base">base</option>
                    <option value="tiny">tiny</option>
                  </select>
                </label>

                <label className="space-y-1">
                  <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                    Stage-1 Probe Model
                  </span>
                  <select
                    value={getStr(draftConfig, 'asr', 'probe_model', 'auto')}
                    onChange={(e) => updateField('asr', 'probe_model', e.target.value)}
                    className="studio-select font-mono text-xs"
                  >
                    <option value="auto">auto</option>
                    <option value="base">base</option>
                    <option value="small">small</option>
                    <option value="large-v3-turbo">large-v3-turbo</option>
                  </select>
                </label>

                <label className="space-y-1">
                  <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                    ASR Device
                  </span>
                  <select
                    value={getStr(draftConfig, 'asr', 'device', 'auto')}
                    onChange={(e) => updateField('asr', 'device', e.target.value)}
                    className="studio-select font-mono text-xs"
                  >
                    <option value="auto">auto</option>
                    <option value="cuda">cuda</option>
                    <option value="cpu">cpu</option>
                  </select>
                </label>

                <label className="space-y-1">
                  <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                    Local LLM Base URL
                  </span>
                  <input
                    type="text"
                    value={getStr(draftConfig, 'llm', 'base_url', '')}
                    onChange={(e) => updateField('llm', 'base_url', e.target.value)}
                    placeholder="http://127.0.0.1:11434"
                    className="studio-input font-mono text-xs"
                  />
                </label>

                <label className="space-y-1">
                  <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                    Local LLM Model
                  </span>
                  <input
                    type="text"
                    value={getStr(draftConfig, 'llm', 'model', '')}
                    onChange={(e) => updateField('llm', 'model', e.target.value)}
                    placeholder="qwen2.5:7b-instruct"
                    className="studio-input font-mono text-xs"
                  />
                </label>
              </div>

              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
                <ToggleChip
                  label="Local LLM Enabled"
                  checked={getBool(draftConfig, 'llm', 'enabled', true)}
                  onChange={(v) => updateField('llm', 'enabled', v)}
                />
                <ToggleChip
                  label="LLM Trim Setup Lead-in"
                  checked={getBool(draftConfig, 'llm', 'trim_setup', false)}
                  onChange={(v) => updateField('llm', 'trim_setup', v)}
                />
              </div>

              {/* MCP Server Bind & Auth Summary (restart required) */}
              <div className="space-y-3 border-t border-[var(--color-border-hairline)] pt-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono text-xs font-semibold text-[var(--color-text-secondary)]">
                    MCP Server Binding <span className="text-[var(--color-warn)]">(restart required)</span>
                  </span>
                  <span className="inline-flex items-center gap-1.5 rounded bg-[var(--color-bg-raised)] px-2.5 py-1 font-mono text-xs text-[var(--color-text-secondary)] tabular">
                    <Lock className="h-3.5 w-3.5 text-[var(--color-text-muted)]" aria-hidden="true" />
                    <span>
                      Auth: {authEnabled ? `Enabled (${apiKeyCount} key${apiKeyCount === 1 ? '' : 's'})` : 'Local Loopback (no API keys)'}
                    </span>
                  </span>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                  <label className="space-y-1">
                    <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                      Transport
                    </span>
                    <select
                      value={getStr(draftConfig, 'server', 'transport', 'stdio')}
                      onChange={(e) => updateField('server', 'transport', e.target.value)}
                      className="studio-select font-mono text-xs"
                    >
                      <option value="stdio">stdio</option>
                      <option value="streamable-http">streamable-http</option>
                      <option value="sse">sse</option>
                    </select>
                  </label>

                  <label className="space-y-1">
                    <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                      Host
                    </span>
                    <input
                      type="text"
                      value={getStr(draftConfig, 'server', 'host', '127.0.0.1')}
                      onChange={(e) => updateField('server', 'host', e.target.value)}
                      className="studio-input font-mono text-xs"
                    />
                  </label>

                  <label className="space-y-1">
                    <span className="block text-xs font-medium text-[var(--color-text-secondary)]">
                      Port
                    </span>
                    <input
                      type="number"
                      min={1024}
                      max={65535}
                      value={getNum(draftConfig, 'server', 'port', 8000)}
                      onChange={(e) =>
                        updateField('server', 'port', parseClampedInt(e.target.value, 1024, 65535, 8000))
                      }
                      className="studio-input font-mono text-xs tabular"
                    />
                  </label>
                </div>
              </div>
            </div>
          </>
        )}
      </section>
    </div>
  );
}

function ToggleChip({
  label,
  checked,
  onChange,
}: {
  label: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}) {
  return (
    <label className="flex cursor-pointer items-center justify-between gap-2.5 rounded-lg bg-[var(--color-bg-raised)] px-3 py-2 text-xs text-[var(--color-text-secondary)] transition-colors duration-150 hover:bg-[var(--color-bg-elevated)]">
      <span className="font-medium">{label}</span>
      <input
        type="checkbox"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
        className="h-4 w-4 shrink-0 accent-[#C40029]"
      />
    </label>
  );
}
