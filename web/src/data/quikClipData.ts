export type ReframeModeId = 'greenscreen' | 'track' | 'split' | 'blur';

export interface StreamerCredit {
  platform: 'youtube' | 'twitch' | 'kick';
  channelName: string;
  channelUrl: string;
}

export interface NormalizedRect {
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface FramingRegionSpec {
  id: string;
  label: string;
  ratio: string;
  role: 'facecam' | 'gameplay' | 'subject' | 'backdrop' | 'caption';
  sourceRect?: NormalizedRect;
  outputRect: NormalizedRect;
}

export interface ReframeGeometrySpec {
  sourceAspect: '16:9';
  outputAspect: '9:16';
  outputResolution: '1080x1920';
  layoutRatioLabel: string;
  captionZone: string;
  safeZoneClearance: string;
  fallbackBehavior: string;
  cameraMotion: string;
  regions: FramingRegionSpec[];
}

export interface ReframeModeSpec {
  id: ReframeModeId;
  displayName: string;
  shortLabel: string;
  tag: string;
  isCliDefault?: boolean;
  summary: string;
  bestFor: string;
  cliFlag: string;
  timecode: string;
  localVideoSrc: string;
  videoSrc: string;
  posterSrc: string;
  credit?: StreamerCredit;
  framing: ReframeGeometrySpec;
}

export interface PipelineStageSpec {
  step: string;
  title: string;
  detail: string;
  artifacts: string[];
}

export interface SpecMetric {
  label: string;
  value: string;
  note: string;
}

export interface QuickstartTab {
  id: string;
  label: string;
  hint: string;
  code: string;
}

export interface McpToolSpec {
  name: string;
  access: 'Read' | 'Write';
  summary: string;
}

export type StudioSurfaceId = 'studio-ui' | 'obs-watch';

export type DashboardTabId = 'live' | 'studio' | 'settings';

export type DashboardTone = 'verified' | 'accent' | 'stream';

export interface DashboardTabSpec {
  id: DashboardTabId;
  hash: `#${DashboardTabId}`;
  url: string;
  step: string;
  label: string;
  shortTag: string;
  statusPill: string;
  tone: DashboardTone;
  imageSrc: string;
  imageAlt: string;
  headline: string;
  summary: string;
  callouts: string[];
  telemetry: Array<{ label: string; value: string }>;
}

export interface PipelineCaptureSpec {
  id: 'reframing' | 'rendering' | 'completed';
  step: string;
  shortTitle: string;
  progressLabel: string;
  stagePill: string;
  tone: DashboardTone;
  imageSrc: string;
  imageAlt: string;
  elapsed: string;
  clips: string;
  virality: string;
  summary: string;
}

export interface StudioCapabilitySpec {
  label: string;
  detail: string;
}

export interface StudioSurfaceSpec {
  id: StudioSurfaceId;
  title: string;
  badge: string;
  command: string;
  target: string;
  headline: string;
  summary: string;
  highlights: string[];
  capabilities: StudioCapabilitySpec[];
}

export interface MasteringUpgradeSpec {
  id: string;
  label: string;
  badge: string;
  flagOrEnv: string;
  spec: string;
  summary: string;
}

export type WorkflowPlatformId = 'twitch' | 'youtube';

export interface WorkflowStepSpec {
  step: string;
  title: string;
  toolCall: string;
  detail: string;
  artifacts: string[];
}

export interface WorkflowSignalSpec {
  label: string;
  note: string;
  weight: number;
  emphasis: 'primary' | 'secondary' | 'muted';
}

export interface WorkflowPlatformSpec {
  id: WorkflowPlatformId;
  label: string;
  badge: string;
  headline: string;
  summary: string;
  tradeoffNote?: string;
  agentPrompt: string;
  cliCommand: string;
  steps: WorkflowStepSpec[];
  signals: WorkflowSignalSpec[];
}

export const PACKAGE_VERSION = '3.4.0';
export const GITHUB_URL = 'https://github.com/kyrdevv/QuiK-Clip';
export const SHOWCASE_CDN = 'https://github.com/kyrdevv/QuiK-Clip/releases/download/showcase-clips';
export const HERO_DEFAULT_MODE: ReframeModeId = 'track';

const SHOWCASE_CREDIT: StreamerCredit = {
  platform: 'youtube',
  channelName: 'IShowSpeed',
  channelUrl: 'https://www.youtube.com/channel/UCWsDFcIhY2DBi3GB5uykGXA'
};

export const REFRAME_MODES: ReframeModeSpec[] = [
  {
    id: 'split',
    displayName: 'Smart split stack',
    shortLabel: 'Smart split',
    tag: 'CLI default',
    isCliDefault: true,
    summary:
      'Stacks a confident stationary corner facecam (35%) above 60 Hz tracked vertical gameplay (65%), automatically falling back to Cinema blur when no corner cam is detected (use --mode dual for explicit 50/50 dual-cam).',
    bestFor: 'Gaming streams, Twitch VODs, horror games, reactions, commentary',
    cliFlag: '--mode split',
    timecode: '08:25:46 -> 08:26:16',
    localVideoSrc: './clips/split.mp4',
    videoSrc: `${SHOWCASE_CDN}/split.mp4`,
    posterSrc: './clips/split.jpg',
    credit: SHOWCASE_CREDIT,
    framing: {
      sourceAspect: '16:9',
      outputAspect: '9:16',
      outputResolution: '1080x1920',
      layoutRatioLabel: '35% facecam / 65% gameplay',
      captionZone: 'Split seam · 35% Y',
      safeZoneClearance: 'Universal 9:16 safe-zone clamped',
      fallbackBehavior: 'Auto-falls back to Cinema blur if no stationary corner cam passes gating',
      cameraMotion: '60 Hz YOLOv11-ByteTrack PCHIP on lower pane + 1.14x punch-zoom',
      regions: [
        {
          id: 'facecam',
          label: 'Corner Facecam',
          ratio: '35% height',
          role: 'facecam',
          sourceRect: { x: 2, y: 58, w: 24, h: 36 },
          outputRect: { x: 0, y: 0, w: 100, h: 35 }
        },
        {
          id: 'gameplay',
          label: 'Tracked Gameplay',
          ratio: '65% height',
          role: 'gameplay',
          sourceRect: { x: 28, y: 0, w: 46, h: 100 },
          outputRect: { x: 0, y: 35, w: 100, h: 65 }
        },
        {
          id: 'caption',
          label: 'ASS Captions',
          ratio: 'Seam anchor',
          role: 'caption',
          outputRect: { x: 10, y: 31, w: 80, h: 10 }
        }
      ]
    }
  },
  {
    id: 'blur',
    displayName: 'Cinema blur',
    shortLabel: 'Cinema blur',
    tag: 'Primary fallback',
    summary:
      'Centers the complete 16:9 frame sharp over a darkened blurred vertical backdrop with zero crop — the automatic primary fallback for split, pip, and dynamic when no confident corner facecam is found.',
    bestFor: 'HUD-heavy esports, non-facecam clips, slides, cinematic plays',
    cliFlag: '--mode blur',
    timecode: '08:40:17 -> 08:40:35',
    localVideoSrc: './clips/blur.mp4',
    videoSrc: `${SHOWCASE_CDN}/blur.mp4`,
    posterSrc: './clips/blur.jpg',
    credit: SHOWCASE_CREDIT,
    framing: {
      sourceAspect: '16:9',
      outputAspect: '9:16',
      outputResolution: '1080x1920',
      layoutRatioLabel: '100% 16:9 sharp / blurred 9:16 fill',
      captionZone: 'Upper backdrop · 20% Y',
      safeZoneClearance: 'Zero HUD crop · top/bottom UI bars clear',
      fallbackBehavior: 'Zero-crop baseline; never loses minimaps, kill feeds, or wide HUDs',
      cameraMotion: 'Locked full-frame with optional 1.0x -> 1.14x audio-peak punch-zoom',
      regions: [
        {
          id: 'backdrop',
          label: 'Darkened Blur Fill',
          ratio: '9:16 canvas',
          role: 'backdrop',
          sourceRect: { x: 0, y: 0, w: 100, h: 100 },
          outputRect: { x: 0, y: 0, w: 100, h: 100 }
        },
        {
          id: 'gameplay',
          label: 'Full 16:9 Frame',
          ratio: 'Zero crop',
          role: 'gameplay',
          sourceRect: { x: 0, y: 0, w: 100, h: 100 },
          outputRect: { x: 0, y: 34, w: 100, h: 32 }
        },
        {
          id: 'caption',
          label: 'ASS Captions',
          ratio: 'Top safe band',
          role: 'caption',
          outputRect: { x: 10, y: 18, w: 80, h: 10 }
        }
      ]
    }
  },
  {
    id: 'greenscreen',
    displayName: 'Facecam over gameplay',
    shortLabel: 'Facecam PiP',
    tag: 'Optional PiP',
    summary:
      'Frames a detected stationary corner webcam in a rounded dual-bezel PiP bottom-left over 60 Hz tracked gameplay, automatically falling back to Cinema blur if no confident corner cam is present.',
    bestFor: 'Corner-facecam gameplay streams when you prefer a floating PiP overlay',
    cliFlag: '--mode pip',
    timecode: '02:00:50 -> 02:01:24',
    localVideoSrc: './clips/greenscreen.mp4',
    videoSrc: `${SHOWCASE_CDN}/greenscreen.mp4`,
    posterSrc: './clips/greenscreen.jpg',
    credit: SHOWCASE_CREDIT,
    framing: {
      sourceAspect: '16:9',
      outputAspect: '9:16',
      outputResolution: '1080x1920',
      layoutRatioLabel: '100% gameplay + floating corner PiP',
      captionZone: 'Mid-lower safe band · 60% Y',
      safeZoneClearance: 'PiP clamped above TikTok/Reels/Shorts bottom bar',
      fallbackBehavior: 'Auto-falls back to Cinema blur if no stationary corner cam passes gating',
      cameraMotion: '60 Hz ByteTrack gameplay crop + static rounded dual-bezel PiP',
      regions: [
        {
          id: 'gameplay',
          label: 'Full-Bleed Gameplay',
          ratio: '100% canvas',
          role: 'gameplay',
          sourceRect: { x: 30, y: 0, w: 40, h: 100 },
          outputRect: { x: 0, y: 0, w: 100, h: 100 }
        },
        {
          id: 'facecam',
          label: 'Dual-Bezel PiP',
          ratio: '34% width',
          role: 'facecam',
          sourceRect: { x: 2, y: 58, w: 24, h: 36 },
          outputRect: { x: 5, y: 69, w: 36, h: 18 }
        },
        {
          id: 'caption',
          label: 'ASS Captions',
          ratio: 'Above PiP',
          role: 'caption',
          outputRect: { x: 10, y: 56, w: 80, h: 10 }
        }
      ]
    }
  },
  {
    id: 'track',
    displayName: 'Auto-follow camera',
    shortLabel: 'Auto-follow',
    tag: '60 Hz PCHIP',
    summary:
      'Spring-damped virtual camera tracks the active subject across 16:9 footage with deadzone filtering, challenger hysteresis, and instant hard-cut snaps.',
    bestFor: 'IRL streams, vlogs, tutorials, solo commentary',
    cliFlag: '--mode track',
    timecode: '00:34:38 -> 00:35:08',
    localVideoSrc: './clips/track.mp4',
    videoSrc: `${SHOWCASE_CDN}/track.mp4`,
    posterSrc: './clips/track.jpg',
    credit: SHOWCASE_CREDIT,
    framing: {
      sourceAspect: '16:9',
      outputAspect: '9:16',
      outputResolution: '1080x1920',
      layoutRatioLabel: '100% 9:16 dynamic subject crop',
      captionZone: 'Upper safe band · 18% Y',
      safeZoneClearance: 'Universal 9:16 safe-zone clamped (clear of right action rail)',
      fallbackBehavior: 'Smooth center hold when no primary subject is detected',
      cameraMotion: '60 Hz YOLOv11n + ByteTrack PCHIP curve + hard-cut snap',
      regions: [
        {
          id: 'subject',
          label: 'Tracked 9:16 Window',
          ratio: '100% canvas',
          role: 'subject',
          sourceRect: { x: 34, y: 0, w: 32, h: 100 },
          outputRect: { x: 0, y: 0, w: 100, h: 100 }
        },
        {
          id: 'caption',
          label: 'ASS Captions',
          ratio: 'Upper safe band',
          role: 'caption',
          outputRect: { x: 10, y: 15, w: 80, h: 10 }
        }
      ]
    }
  }
];

export const SPEC_METRICS: SpecMetric[] = [
  {
    label: 'Output master',
    value: '1080x1920',
    note: 'NVENC / VideoToolbox / AMF / QSV / VAAPI · -14 LUFS'
  },
  {
    label: 'License',
    value: '100% Free OSS',
    note: 'MIT licensed · zero limits · optional local Ollama/LLM'
  },
  {
    label: 'Layout modes',
    value: '4 styles',
    note: '5 kinetic caption presets + 6 ducked BG presets'
  },
  {
    label: 'Agent interface',
    value: '12 MCP tools',
    note: 'stdio, Streamable HTTP, SSE · 3-Tab /live Dashboard + OBS'
  }
];

export const RUNTIME_STACK: string[] = [
  'Python 3.12',
  'FFmpeg Auto-HW',
  'YOLOv11n ByteTrack',
  'faster-whisper',
  'PySceneDetect',
  'yt-dlp',
  'SQLite WAL',
  'FastMCP'
];

export const STUDIO_SURFACES: StudioSurfaceSpec[] = [
  {
    id: 'studio-ui',
    title: 'Unified 3-Tab Localhost Dashboard',
    badge: '#live · #studio · #settings',
    command: 'quik-clip ui',
    target: 'http://127.0.0.1:3000/live',
    headline: 'Live Production, Studio NLE, and 16-component System Status in one local SPA',
    summary:
      'Auto-launches with MCP or runs directly via quik-clip ui — switch seamlessly between #live telemetry with live MCP Agent status, #studio framing and re-render controls, and #settings with a 16-component health matrix and live-reloading config.json editor.',
    highlights: [
      'Live MCP Agent indicator',
      'Drag-to-select --cam-box',
      '16-component Status matrix',
      'Live-reloading config.json',
      'Per-clip Tweak & Re-Render'
    ],
    capabilities: [
      {
        label: '#live · Real-time SSE & MCP indicator',
        detail: 'Tracks active agent tool calls, 8-stage pipeline progress, and streaming 9:16 renders live.'
      },
      {
        label: '#studio · Visual NLE & Safe-Zone HUD',
        detail: 'Drag-select --cam-box coordinates, toggle platform safe zones, inspect Top-5 cards, and re-render.'
      },
      {
        label: '#settings · 16-component System Status',
        detail: 'Probes GPU NVENC, CUDA Whisper (libcublas.so.12), FFmpeg, yt-dlp, MCP, and storage health.'
      },
      {
        label: 'Live-reloading config.json & Audio QA',
        detail: 'Edit censor, campaign, LLM, and render settings live without restarts, plus inline LUFS/VAD QA.'
      }
    ]
  },
  {
    id: 'obs-watch',
    title: 'OBS Replay Buffer Auto-Clipper',
    badge: 'Background Watcher',
    command: 'quik-clip watch ~/Videos/Replays --mode split --export-kits',
    target: '~/Videos/Replays',
    headline: 'Save a replay hotkey in OBS — get a 9:16 Publish Kit seconds later',
    summary:
      'Runs a lightweight folder watcher against your OBS Replay Buffer directory and automatically renders every saved replay into a brand-safe 9:16 vertical clip and full Publish Kit in the background.',
    highlights: [
      'Zero-touch OBS hotkey flow',
      'Auto 9:16 + Publish Kit',
      'Campaign & Censor ready',
      'Local GPU auto-encode'
    ],
    capabilities: [
      {
        label: 'Instant replay trigger',
        detail: 'Detects newly flushed OBS Replay Buffer files once writes settle and queues them automatically.'
      },
      {
        label: 'Ready-to-post Publish Kits',
        detail: 'Outputs .mp4, .cover.jpg, .post.txt, .srt, .fcpxml, .edl, and .kit.zip without manual prompts.'
      },
      {
        label: 'Campaign & censor compatible',
        detail: 'Applies saved --campaign sponsor watermarks, CTA templates, and --censor audio mute/bleep automatically.'
      },
      {
        label: '100% local hardware encode',
        detail: 'Auto-probes NVENC, VideoToolbox, AMF, QSV, or VAAPI so background renders stay off your game thread.'
      }
    ]
  }
];

export const MASTERING_UPGRADES: MasteringUpgradeSpec[] = [
  {
    id: 'brand-censor',
    label: 'Profanity & brand-safety censor',
    badge: 'Brand safety',
    flagOrEnv: '--censor --censor-audio none|mute|bleep',
    spec: 'Captions + mute/bleep + hook guard',
    summary:
      'Masks profanity across ASS and SRT captions, optionally mutes or bleeps spoken spans in-pass, and rejects profane top hooks before delivery.'
  },
  {
    id: 'campaign-profiles',
    label: 'Reusable campaign & bounty profiles',
    badge: 'Sponsor & bounty',
    flagOrEnv: '--campaign <slug>',
    spec: 'PNG watermark · CTA · duration bounds',
    summary:
      'Bundles sponsor PNG watermark overlays, custom CTA and hashtag templates, strict min/max duration bounds, and .post.txt placeholders per campaign.'
  },
  {
    id: 'oversample-funnel',
    label: '2-stage oversample & DMCA gate',
    badge: 'Smart ranking',
    flagOrEnv: 'nvidia-cublas-cu12 CUDA Whisper',
    spec: 'Dead-air · anti-filler · CUDA preload',
    summary:
      'Oversamples candidate moments, filters DMCA music and dead air, applies anti-filler dialogue ranking, and auto-preloads CUDA Whisper libraries.'
  },
  {
    id: 'punch-zoom-hdr',
    label: 'Punch-in zooms & HDR10/HLG tonemap',
    badge: 'Single-pass master',
    flagOrEnv: '--punch-zoom · auto BT.709',
    spec: '1.14x pulse · BT.2020 -> BT.709',
    summary:
      'Fires smooth 1.0x -> 1.14x cosine zoom pulses on reaction spikes while tonemapping HDR10 and HLG captures to crisp SDR BT.709 automatically.'
  },
  {
    id: 'safe-zones-credits',
    label: '9:16 safe zones & streamer credits',
    badge: 'Platform fit',
    flagOrEnv: '--safe-zone universal|tiktok|shorts|reels',
    spec: 'UI dead-zone clamp · vector badge',
    summary:
      'Keeps hooks, captions, and facecam PiP clear of TikTok, Shorts, and Reels overlays while stamping platform-badged streamer credits.'
  },
  {
    id: 'parallel-workers',
    label: 'Parallel workers, jump-cuts & SFX',
    badge: 'Batch throughput',
    flagOrEnv: '--workers 1..4 · --trim-silence · --sfx',
    spec: 'Multi-clip encode · DMCA-safe SFX',
    summary:
      'Encodes winning VOD clips concurrently alongside optional silence jump-cuts and procedural DMCA-safe audio stingers.'
  },
  {
    id: 'llm-assist',
    label: 'LLM hook, story-setup & caption proofread',
    badge: 'Local Ollama or API',
    flagOrEnv: 'QUIK_CLIP_LLM_BASE_URL',
    spec: 'Curiosity hooks · {setup} · proofread',
    summary:
      'Connect local Ollama or any OpenAI-compatible API to generate curiosity-gap hooks, inject {setup} story context, select complete arcs, and proofread low-confidence Whisper words.'
  }
];

export const PIPELINE_STAGES: PipelineStageSpec[] = [
  {
    step: '01',
    title: 'Ingest & signal fusion',
    detail:
      'Probes local OBS captures or stream URLs, auto-activates the zero-download chat-burst fast-path on Twitch VODs (>= 30 min) and YouTube heatmaps, preloads CUDA Whisper (nvidia-cublas-cu12), and caches stage stamps.',
    artifacts: ['16 kHz WAV', 'CUDA Whisper', 'pipeline_stamp.json']
  },
  {
    step: '02',
    title: '2-stage funnel & LLM hook pass',
    detail:
      'Oversamples peaks across RMS dBFS, Silero VAD, and emote spikes, drops DMCA/dead-air windows, applies anti-filler dialogue ranking, and runs optional local Ollama/OpenAI curiosity hook and {setup} story passes.',
    artifacts: ['2-stage funnel', 'DMCA/dead-air gate', 'LLM hooks + {setup}']
  },
  {
    step: '03',
    title: 'Vertical reframing & camera',
    detail:
      'Applies stationary corner-cam gating for Smart Split (35/65) with automatic Cinema blur fallback, plus optional dual-bezel PiP, 60 Hz YOLOv11-ByteTrack PCHIP tracking, safe-zone clamping, and 1.14x punch-zooms.',
    artifacts: ['split (default)', 'blur (fallback)', 'pip', 'track', 'dynamic (exp)']
  },
  {
    step: '04',
    title: 'Brand-safe master & Publish Kit',
    detail:
      'Burns kinetic ASS captions with optional --censor mute/bleep, overlays --campaign sponsor PNGs and CTA templates, tonemaps HDR10/HLG to BT.709, masters to -14 LUFS across --workers 1..4, and bundles the Publish Kit.',
    artifacts: ['--censor', '--campaign', '.mp4', '.post.txt', '.fcpxml', '.kit.zip']
  }
];

export const QUICKSTART_TABS: QuickstartTab[] = [
  {
    id: 'uvx',
    label: 'uvx / PyPI',
    hint: 'Auto-launches /live UI + CLI',
    code: `# Run FastMCP over stdio — auto-launches Live UI at http://127.0.0.1:3000/live
uvx quik-clip-mcp

# Opt out of the auto-launched dashboard in headless environments
uvx quik-clip-mcp --no-ui

# Or install CLI, Live Dashboard, Studio UI, OBS watcher, and MCP globally
uv tool install quik-clip-mcp
quik-clip check --json`
  },
  {
    id: 'studio',
    label: '3-Tab UI & Watch',
    hint: '#live · #studio · #settings + OBS',
    code: `# Unified 3-Tab Dashboard auto-starts with MCP (#live, #studio, #settings)
uvx quik-clip-mcp  # -> http://127.0.0.1:3000/live (opt-out: --no-ui)

# Launch localhost Studio, 16-component System Status & live config.json editor
quik-clip ui

# Watch OBS Replay Buffer saves and auto-render brand-safe 9:16 Publish Kits
quik-clip watch ~/Videos/Replays --mode split --censor --export-kits`
  },
  {
    id: 'claude',
    label: 'Claude Code',
    hint: 'One-command registration',
    code: `# Register QuiK-Clip MCP in Claude Code
claude mcp add quik-clip -- uvx quik-clip-mcp

# Or install directly from GitHub Release v3.4.0
claude mcp add quik-clip -- uvx --from git+https://github.com/kyrdevv/QuiK-Clip@v3.4.0 quik-clip-mcp`
  },
  {
    id: 'cursor',
    label: 'Cursor / Codex',
    hint: '.mcp.json config',
    code: `{
  "mcpServers": {
    "quik-clip": {
      "command": "uvx",
      "args": ["quik-clip-mcp"],
      "startup_timeout_sec": 120
    }
  }
}`
  },
  {
    id: 'cli',
    label: 'CLI & Publish Kits',
    hint: 'Censor + Campaigns + ZIP kit',
    code: `# Preview highlight timestamps (2-stage oversample + DMCA/dead-air gate)
quik-clip detect /abs/path/stream.mp4 --top 5 --json

# Render brand-safe 9:16 clips with campaign watermark, censor bleep & Publish Kits
quik-clip run /abs/path/stream.mp4 \\
  --mode split \\
  --caption-style hormozi \\
  --censor --censor-audio bleep \\
  --campaign sponsor-bounty \\
  --safe-zone universal \\
  --workers 2 \\
  --export-kits --json`
  },
  {
    id: 'remote',
    label: 'Remote HTTP',
    hint: 'Bearer auth + user isolation',
    code: `export QUIK_CLIP_API_KEYS_JSON='{"qc_live_key":{"user_id":"creator1"}}'
export QUIK_CLIP_PUBLIC_BASE_URL="https://clip.example.com"

quik-clip mcp \\
  --transport streamable-http \\
  --host 0.0.0.0 \\
  --port 8000 \\
  --stateless`
  }
];

export const MCP_TOOLS: McpToolSpec[] = [
  { name: 'get_version', access: 'Read', summary: 'Package version, install mode, and data/cache paths' },
  { name: 'check_health', access: 'Read', summary: 'GPU/HW encoders, FFmpeg, yt-dlp, Whisper/YOLO cache check, and auto-launched dashboard_url' },
  { name: 'get_config', access: 'Read', summary: '9-section config JSON with API keys redacted' },
  { name: 'list_styles', access: 'Read', summary: 'All 4 vertical layout modes, 5 caption presets, and 6 DMCA-safe audio presets' },
  { name: 'list_recordings', access: 'Read', summary: 'Scan local OBS capture folder newest-first (stdio only)' },
  { name: 'detect_highlights', access: 'Read', summary: 'Rank [start, end] clip windows with 0–100 Virality Score without rendering' },
  { name: 'submit_clip_job', access: 'Write', summary: 'Enqueue async shared SQLite WAL render job; returns live dashboard_url, progress & cancellation' },
  { name: 'get_job_status', access: 'Read', summary: 'Poll stage, progress, ETA, poll_after_sec, and Publish Kits' },
  { name: 'cancel_job', access: 'Write', summary: 'Terminate active FFmpeg/yt-dlp procs and keep finished clips' },
  { name: 'list_jobs', access: 'Read', summary: 'List recent jobs (scoped to caller on remote HTTP)' },
  { name: 'render_segment', access: 'Write', summary: 'Synchronously render one [start, end] clip + optional kit' },
  { name: 'inspect_audio', access: 'Read', summary: 'LUFS/true-peak loudness, Silero VAD speech map, and low-confidence ASR QA' }
];

export const WORKFLOW_PLATFORMS: WorkflowPlatformSpec[] = [
  {
    id: 'twitch',
    label: 'Twitch VOD',
    badge: 'Recommended',
    headline: 'Auto chat-burst fast-path on long Twitch VODs (>= 30 min) with zero full-VOD download',
    summary:
      'Give your AI agent or CLI a Twitch VOD URL. Long VODs (>= 30 min) automatically activate the zero-download chat-burst fast-path via TwitchDownloaderCLI (no manual flag needed), scoring emote spikes (2.5–3x) and slicing only the winning 1080p60 windows while streaming live to 127.0.0.1:3000/live.',
    agentPrompt:
      'Scan https://www.twitch.tv/videos/2345678901 for Top 5 viral highlights, then render in Smart Split with hormozi captions and Publish Kits.',
    cliCommand:
      'quik-clip run "https://www.twitch.tv/videos/2345678901" --mode split --caption-style hormozi --export-kits',
    steps: [
      {
        step: '01',
        title: 'Send Twitch VOD URL',
        toolCall: 'check_health() -> detect_highlights(source)',
        detail:
          'Checks local HW encoders and returns dashboard_url (127.0.0.1:3000/live). On Twitch VODs >= 30 min, automatically skips full video download and fetches .chat.json via TwitchDownloaderCLI.',
        artifacts: ['auto >=30m fast-path', '.chat.json', 'dashboard_url']
      },
      {
        step: '02',
        title: 'Review Top-5 Virality picks',
        toolCall: 'detect_highlights -> 0–100 Virality',
        detail:
          'Returns ranked [start, end] timestamps scored from emote spikes, Silero VAD peaks, Whisper transcripts, and "Clip It!" voice cues before encoding.',
        artifacts: ['Top-5 ranked', 'Virality breakdown', 'hook preview']
      },
      {
        step: '03',
        title: 'Render winners & watch live',
        toolCall: 'submit_clip_job() -> get_job_status() -> inspect_audio()',
        detail:
          'Slices only winning windows via yt-dlp --download-sections, streams live clip progress over SSE at 127.0.0.1:3000/live, renders Smart Split 9:16 Publish Kits, and runs optional inline Audio QA.',
        artifacts: ['--download-sections', '127.0.0.1:3000/live', '9:16 Publish Kits']
      }
    ],
    signals: [
      {
        label: 'Chat spike velocity',
        note: 'TwitchDownloaderCLI · emotes 2.5–3x',
        weight: 0.96,
        emphasis: 'primary'
      },
      {
        label: 'Whisper ASR & voice cues',
        note: 'Sentence snap + "Clip It!" bookmarks',
        weight: 0.88,
        emphasis: 'secondary'
      },
      {
        label: 'Audio RMS & Silero VAD',
        note: 'Speech bursts & reaction peaks',
        weight: 0.84,
        emphasis: 'secondary'
      },
      {
        label: 'Scene cut boundaries',
        note: 'PySceneDetect instant camera snaps',
        weight: 0.72,
        emphasis: 'muted'
      }
    ]
  },
  {
    id: 'youtube',
    label: 'YouTube VOD',
    badge: 'Supported',
    headline: 'Zero-OOM Most-Replayed heatmap fast-path for multi-hour streams',
    summary:
      'Pass any YouTube VOD link. probe_url_metadata() activates the zero-OOM Most-Replayed heatmap fast-path on long VODs (>1h without live chat, or >2h with heatmap) so multi-GB downloads are skipped completely.',
    tradeoffNote:
      'YouTube VODs often lack downloadable live chat replay, so Twitch VODs deliver higher chat-spike precision.',
    agentPrompt:
      'Find the Top 5 moments from https://www.youtube.com/watch?v=qSyo5d-dVzA and render Smart Split clips with Publish Kits.',
    cliCommand:
      'quik-clip run "https://www.youtube.com/watch?v=qSyo5d-dVzA" --mode split --caption-style wordpop --export-kits',
    steps: [
      {
        step: '01',
        title: 'Probe heatmap fast-path',
        toolCall: 'probe_url_metadata(source)',
        detail:
          'Reads Most-Replayed peaks directly from VOD metadata on long streams (>1h without chat or >2h with heatmap), skipping multi-GB source fetches.',
        artifacts: ['heatmap JSON', 'zero-OOM fast-path', 'auto-subs']
      },
      {
        step: '02',
        title: 'Confirm Top-5 windows',
        toolCall: 'detect_highlights(source)',
        detail:
          'Blends Most-Replayed spikes with audio-only RMS, Silero VAD speech maps, and Whisper word alignment to surface Top-5 clip candidates.',
        artifacts: ['Top-5 Virality', '16 kHz WAV', 'Whisper JSON']
      },
      {
        step: '03',
        title: 'Slice & export Publish Kits',
        toolCall: 'submit_clip_job() / render_segment()',
        detail:
          'Pulls only winning timestamp ranges via yt-dlp --download-sections, reframes to 9:16 with safe zones, and delivers full Publish Kits.',
        artifacts: ['--download-sections', '9:16 .mp4', '.kit.zip']
      }
    ],
    signals: [
      {
        label: 'Most-Replayed heatmap',
        note: 'Zero-OOM fast-path on long VODs',
        weight: 0.92,
        emphasis: 'primary'
      },
      {
        label: 'Audio RMS & Silero VAD',
        note: 'Lightweight audio-only hype score',
        weight: 0.86,
        emphasis: 'secondary'
      },
      {
        label: 'Whisper ASR & voice cues',
        note: 'Word-level sentence alignment',
        weight: 0.84,
        emphasis: 'secondary'
      },
      {
        label: 'Live chat / auto-subs',
        note: 'Used automatically when available',
        weight: 0.44,
        emphasis: 'muted'
      }
    ]
  }
];

export const DASHBOARD_TABS: readonly DashboardTabSpec[] = [
  {
    id: 'live',
    hash: '#live',
    url: 'http://127.0.0.1:3000/live#live',
    step: '01',
    label: 'Live Production',
    shortTag: 'SSE + MCP',
    statusPill: 'MCP READY / SSE LIVE',
    tone: 'verified',
    imageSrc: './showcase/dashboard-live.png',
    imageAlt:
      'QuiK-Clip Unified Dashboard Live Production tab (#live) showing MCP Autopilot banner at 1.4 ms latency, 4 KPI telemetry cards, 8-stage emerald pipeline tracker, SSE job queue, and 9:16 produced clip feed with Virality scores.',
    headline: 'Real-time MCP autopilot, 8-stage telemetry, and streaming 9:16 clip feed',
    summary:
      'Auto-launches when an AI agent connects via MCP. Monitor live FastMCP tool calls, 4 KPI counters, an 8-stage pipeline tracker (Queued to Completed), SSE job history, and produced 9:16 vertical clips with Virality scores as they render.',
    callouts: [
      'MCP Autopilot Banner (1.4 ms)',
      '4 Live KPI Cards',
      '8-Stage Pipeline Tracker',
      'SSE Job Queue & History',
      '9:16 Clip Feed + Virality'
    ],
    telemetry: [
      { label: 'Transport', value: 'streamable-http (1.4 ms)' },
      { label: 'Exports', value: '16 clips, Avg 73.4/100' },
      { label: 'Pipeline', value: '8/8 stages SSE Live' }
    ]
  },
  {
    id: 'studio',
    hash: '#studio',
    url: 'http://127.0.0.1:3000/live#studio',
    step: '02',
    label: 'Studio Workbench',
    shortTag: 'NLE Canvas',
    statusPill: '16:9 CALIBRATION / 9:16 HUD',
    tone: 'accent',
    imageSrc: './showcase/dashboard-studio.png',
    imageAlt:
      'QuiK-Clip Unified Dashboard Studio Workbench tab (#studio) showing the 16:9 drag-to-calibrate Facecam Box and Logo Protect canvas over GTA gameplay alongside the 9:16 Universal Safe-Zone preview monitor and Rendered Clips deck with Audio QA and Tweak buttons.',
    headline: 'Drag-to-calibrate 16:9 facecam canvas, 9:16 Safe-Zone monitor, and per-clip Tweak',
    summary:
      'Browse local OBS recordings or paste any VOD URL, draw exact Facecam Box and Logo Protect boxes directly on a 1920x1080 frame, toggle Universal/TikTok/Reels/Shorts safe-zone HUDs, inspect Audio QA, and export .MP4, .SRT, .cover.jpg, or .kit.zip.',
    callouts: [
      'Drag Facecam & Logo Protect',
      'Local OBS & VOD Browser',
      '9:16 Universal Safe-Zone HUD',
      'Inline Audio QA & Tweak',
      'Direct .MP4 / .SRT / .kit.zip'
    ],
    telemetry: [
      { label: 'Canvas', value: '1920x1080 Auto-Detect' },
      { label: 'Safe Zones', value: 'Universal / TikTok / Reels / Shorts' },
      { label: 'Deck Actions', value: 'Preview, Audio QA, Tweak' }
    ]
  },
  {
    id: 'settings',
    hash: '#settings',
    url: 'http://127.0.0.1:3000/live#settings',
    step: '03',
    label: 'Settings & Status',
    shortTag: '16 Probes',
    statusPill: '16-PROBE MATRIX / CONFIG',
    tone: 'stream',
    imageSrc: './showcase/dashboard-settings.png',
    imageAlt:
      'QuiK-Clip Unified Dashboard Settings and Status tab (#settings) showing the FastAPI and MCP live probe at 1.8 ms latency and the 16-component system health matrix covering GTX 1660 SUPER CUDA, h264_nvenc, Faster-Whisper ASR, FFmpeg, yt-dlp, YOLO models, and writable studio config.',
    headline: '16-component GPU & MCP health matrix plus live-reloading config.json editor',
    summary:
      'Verify every local dependency in one screen — FastAPI/MCP /health latency (1.8 ms), NVIDIA GTX 1660 SUPER CUDA, h264_nvenc, Faster-Whisper large-v3-turbo, FFmpeg, yt-dlp, YOLO weights, and writable storage — then tweak config.json live with zero restarts.',
    callouts: [
      'FastAPI / MCP /health (1.8 ms)',
      'GTX 1660 SUPER + h264_nvenc',
      'CUDA Whisper large-v3-turbo',
      '16-Component Health Matrix',
      'Live-Reloading config.json'
    ],
    telemetry: [
      { label: 'GPU & Encode', value: 'GTX 1660 SUPER (h264_nvenc)' },
      { label: 'ASR Engine', value: 'CUDA large-v3-turbo (int8_float16)' },
      { label: 'MCP Probe', value: '/health REACHABLE (1.8 ms)' }
    ]
  }
] as const;

export const LIVE_PIPELINE_CAPTURES: readonly PipelineCaptureSpec[] = [
  {
    id: 'reframing',
    step: '01',
    shortTitle: 'MCP Ingest & Reframing',
    progressLabel: '45%',
    stagePill: 'Stage 5/8 — Reframing',
    tone: 'stream',
    imageSrc: './showcase/live-reframing.png',
    imageAlt:
      'QuiK-Clip Live Production Dashboard at 45% progress during Stage 5 Reframing on Twitch VOD 2913223522 after 26 seconds elapsed, showing MCP Agent active and GTX 1660 SUPER NVENC detected.',
    elapsed: '00:26',
    clips: '0/4 clips',
    virality: 'Scoring live',
    summary:
      'AI agent calls submit_clip_job on a 3h 51m Twitch VOD (#2913223522); long-VOD chat fast-path skips full multi-GB download and hits YOLOv11 Reframing in 26s.'
  },
  {
    id: 'rendering',
    step: '02',
    shortTitle: 'Live NVENC Rendering & Monitor',
    progressLabel: '73%',
    stagePill: 'Stage 6/8 — Rendering',
    tone: 'accent',
    imageSrc: './showcase/live-rendering.png',
    imageAlt:
      'QuiK-Clip Live Production Dashboard at 73% progress during Stage 6 Rendering with 2 of 4 clips streamed live, 84.0 average Virality Score, and the 9:16 Broadcast Monitor showing the Universal Safe-Zone HUD.',
    elapsed: '09:51',
    clips: '2/4 clips',
    virality: 'Avg 84.0/100',
    summary:
      'Completed 9:16 clips stream in live over SSE (/api/events) while remaining clips render on GTX 1660 SUPER NVENC — inspect the 9:16 Broadcast Monitor and Universal Safe-Zone HUD mid-run.'
  },
  {
    id: 'completed',
    step: '03',
    shortTitle: '100% Packaged & Ready to Post',
    progressLabel: '4/4',
    stagePill: 'Stage 8/8 — Completed',
    tone: 'verified',
    imageSrc: './showcase/live-completed.png',
    imageAlt:
      'QuiK-Clip Live Production Dashboard at 100% completion after 11 minutes 55 seconds with all 8 pipeline stages emerald, 4 of 4 clips exported, and 81.5 average Virality Score.',
    elapsed: '11:55',
    clips: '4/4 clips',
    virality: 'Avg 81.5/100',
    summary:
      'All 8 pipeline stages turn emerald (Queued -> Completed), avg Virality 81.5/100, with local .mp4, .srt, .fcpxml, .edl, and .kit.zip downloads ready.'
  }
] as const;
