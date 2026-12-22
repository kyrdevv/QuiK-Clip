export type DashboardTab = 'live' | 'studio' | 'settings';

export interface ScoreBreakdown {
  virality?: number;
  energy?: number;
  hook?: number;
  chat?: number;
  voice_bookmark?: number;
}

export interface LiveClipItem {
  clip: string;
  clip_name: string;
  hook?: string;
  start?: number;
  end?: number;
  duration?: number;
  mode?: string;
  caption_style?: string;
  safe_zone?: string;
  campaign?: string;
  censor_count?: number;
  virality?: number | null;
  virality_score?: number | null;
  virality_rank?: number | null;
  highlighted?: boolean;
  score_breakdown?: ScoreBreakdown;
  is_top_highlight?: boolean;
  cover?: string | null;
  srt?: string | null;
  srt_url?: string | null;
  kit_path?: string | null;
  kit_url?: string | null;
  edl_path?: string | null;
  fcpxml_path?: string | null;
  file_url?: string | null;
  cover_url?: string | null;
  job_id?: string;
  job_status?: string;
  source_name?: string;
  origin?: 'mcp' | 'studio';
  updated_at?: string;
}

export type JobStatus =
  | 'queued'
  | 'running'
  | 'completed'
  | 'failed'
  | 'cancelled'
  | 'partial'
  | 'interrupted';

export interface LiveJob {
  job_id: string;
  user_id: string;
  origin: 'mcp' | 'studio';
  owner_pid?: number | null;
  owner_alive: boolean;
  source: string;
  source_name: string;
  status: JobStatus;
  stage: string;
  stage_index: number;
  stages: string[];
  progress: number;
  eta_sec: number | null;
  elapsed_sec: number | null;
  mode: string;
  max_clips: number | null;
  clips_done: number;
  clips: LiveClipItem[];
  error: string | null;
  created_at: string;
  updated_at: string;
}

export interface LiveSummary {
  total_jobs: number;
  active_count: number;
  queued_count: number;
  running_count: number;
  completed_count: number;
  failed_count: number;
  cancelled_count: number;
  total_clips_produced: number;
  avg_virality: number | null;
  mcp_connected_count: number;
}

export interface LiveHealth {
  ok?: boolean;
  gpu?: string;
  nvenc?: boolean;
  ffmpeg?: boolean;
}

export interface McpSessionInfo {
  pid: number;
  transport: string;
  client_name: string;
  last_tool: string | null;
  last_seen_at: string;
  tool_call_count: number;
  alive: boolean;
}

export interface McpPresence {
  state: 'agent_connected' | 'server_ready' | 'offline';
  server_running: boolean;
  agent_connected: boolean;
  connected_agents: number;
  active_server_pids: number[];
  transport: string;
  http_reachable: boolean;
  http_latency_ms: number | null;
  mcp_url: string;
  health_url: string;
  stdio_command: string;
  http_command: string;
  agent_prompt: string;
  last_tool: string | null;
  last_tool_at: string | null;
  tool_call_count: number;
  sessions: McpSessionInfo[];
}

export interface LiveSnapshot {
  ok: boolean;
  server_time: string;
  version: string;
  db_path: string;
  summary: LiveSummary;
  active_jobs: LiveJob[];
  recent_jobs: LiveJob[];
  clips_feed: LiveClipItem[];
  health: LiveHealth;
  mcp?: McpPresence;
}

export interface RecordingItem {
  name: string;
  path: string;
  size?: number;
  size_mb?: number;
  mtime: number | string;
}

export interface ModePresetOption {
  id: string;
  label: string;
  description?: string;
}

export interface CaptionPresetOption {
  id: string;
  label: string;
  description?: string;
}

export interface BgPresetOption {
  id: string;
  mood_dir?: string;
  base_volume?: number;
  notes?: string;
}

export interface CampaignSummary {
  name: string;
  description?: string;
  strict_duration?: boolean;
  has_watermark?: boolean;
  censor_enabled?: boolean;
  source_path?: string;
}

export interface PresetsResponse {
  ok: boolean;
  default_mode: string;
  modes: ModePresetOption[];
  default_caption_preset: string;
  caption_presets: CaptionPresetOption[];
  safe_zones: string[];
  default_safe_zone: string;
  default_punch_zoom: boolean;
  default_max_clips: number;
  default_min_virality_score: number;
  default_highlight_top_k: number;
  default_workers: number;
  default_trim_silence: boolean;
  default_sfx_enabled: boolean;
  default_sfx_preset: string;
  sfx_presets: string[];
  default_llm_proofread: boolean;
  default_export_srt: boolean;
  bg_music?: {
    enabled: boolean;
    default_preset: string;
    presets: Record<string, BgPresetOption>;
  };
  bg_presets: Record<string, BgPresetOption>;
  campaigns: CampaignSummary[];
}

export interface AudioQaResult {
  ok?: boolean;
  error?: string;
  loudness?: {
    lufs?: number | null;
    true_peak_db?: number | null;
    peak_level_db?: number | null;
    clipped_samples?: number | null;
  };
  vad?: {
    speech_pct?: number | null;
    silence_pct?: number | null;
    speech_sec?: number | null;
    silence_sec?: number | null;
  };
  asr?: {
    low_confidence_words?: Array<string | { word?: string; prob?: number }>;
  };
  warnings?: string[];
}

export interface ResolvedPathInfo {
  configured: string;
  resolved: string;
  exists: boolean;
  is_dir: boolean;
  writable: boolean;
  free_gb: number | null;
  file_count?: number | null;
}

export interface ConfigApiResponse {
  ok: boolean;
  config_path: string;
  config_exists: boolean;
  config_writable: boolean;
  config: Record<string, Record<string, unknown>>;
  resolved_paths: Record<'input_dir' | 'work_dir' | 'output_dir', ResolvedPathInfo>;
  error?: string;
}

export interface ConfigSaveResponse {
  ok: boolean;
  saved_path?: string;
  restart_required?: boolean;
  restart_fields?: string[];
  config?: Record<string, Record<string, unknown>>;
  resolved_paths?: Record<'input_dir' | 'work_dir' | 'output_dir', ResolvedPathInfo>;
  error?: string;
}

export type RenderCodec = 'h264' | 'hevc' | 'av1';

export type RendererProfile = 'auto' | 'balanced' | 'quality' | 'speed' | 'legacy';

export interface NvidiaGpuInfo {
  index: number;
  name: string;
  compute_cap: string;
  vram_mb: number;
  driver_version: string;
  architecture: string;
  tier: string;
  nvenc_gen: number;
  nvenc_engines: number;
  supports_hevc: boolean;
  supports_av1: boolean;
  supports_bframes_hint?: boolean;
  recommended_max_sessions: number;
}

export interface GpuCudaDetail {
  cuda?: boolean;
  gpu?: string | null;
  torch?: string;
  torch_device?: string;
  gpus?: NvidiaGpuInfo[];
  gpu_count?: number;
  primary_tier?: string;
  driver_version?: string;
}

export interface VideoEncoderDetail {
  best_encoder?: string;
  configured_encoder?: string;
  available_encoders?: string[];
  configured_codec?: string;
  configured_profile?: string;
  configured_gpu_devices?: number[];
  nvenc_gen?: number;
  nvenc_engines?: number;
  supported_codecs?: string[];
  recommended_max_workers?: number;
  gpus?: NvidiaGpuInfo[];
}

export interface SystemComponentStatus {
  id: string;
  category: 'services' | 'hardware' | 'tools' | 'storage';
  label: string;
  status: 'ok' | 'degraded' | 'down' | 'disabled' | 'offline';
  summary: string;
  hint?: string;
  detail?: Record<string, unknown>;
}

export interface SystemStatusResponse {
  ok: boolean;
  overall: 'ok' | 'degraded' | 'down';
  checked_at: string;
  version: string;
  install_mode: string;
  mcp: McpPresence;
  components: SystemComponentStatus[];
}

export type ConnectionStatus = 'connecting' | 'live' | 'polling' | 'reconnecting';

export type JobFilter = 'all' | 'active' | 'mcp' | 'completed' | 'failed';

export type SafeZonePreset = 'off' | 'universal' | 'tiktok' | 'reels' | 'shorts';

export type ClipMode = 'split' | 'blur' | 'track' | 'greenscreen' | 'dynamic';

export const DEFAULT_PIPELINE_STAGES: readonly string[] = [
  'queued',
  'probing',
  'ingesting',
  'analyzing',
  'reframing',
  'rendering',
  'packaging',
  'completed',
] as const;
