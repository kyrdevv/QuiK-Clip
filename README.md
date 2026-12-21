<!-- mcp-name: io.github.kyrdevv/quik-clip-mcp -->

<p align="center">
  <img src="assets/banner.svg" alt="QuiK-Clip — Automated 16:9 to 9:16 Short-Form Clipper" width="100%" />
</p>

<p align="center">
  <a href="https://pypi.org/project/quik-clip-mcp/"><img src="https://img.shields.io/pypi/v/quik-clip-mcp?style=flat-square&color=FF0033&label=PyPI" alt="PyPI" /></a>
  <a href="https://github.com/kyrdevv/QuiK-Clip/releases/latest"><img src="https://img.shields.io/github/v/release/kyrdevv/QuiK-Clip?style=flat-square&color=18181B&label=Release" alt="Release" /></a>
  <img src="https://img.shields.io/badge/Python-3.12%2B-18181B?style=flat-square&logo=python&logoColor=white" alt="Python 3.12+" />
  <img src="https://img.shields.io/badge/FFmpeg-NVENC%20%C2%B7%20VideoToolbox%20%C2%B7%20AMF%20%C2%B7%20QSV%20%C2%B7%20VAAPI-18181B?style=flat-square&logo=ffmpeg&logoColor=007808" alt="FFmpeg" />
  <img src="https://img.shields.io/badge/YOLOv11-ByteTrack%2060Hz-18181B?style=flat-square&logoColor=white" alt="YOLOv11" />
  <img src="https://img.shields.io/badge/MCP-12%20Tools%20%7C%20FastMCP-9146FF?style=flat-square" alt="MCP Server" />
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-18181B?style=flat-square" alt="License: MIT" /></a>
  <a href="https://github.com/kyrdevv/QuiK-Clip/stargazers"><img src="https://img.shields.io/github/stars/kyrdevv/QuiK-Clip?style=flat-square&logo=github&color=18181B" alt="GitHub Stars" /></a>
</p>

<p align="center">
  <a href="https://quik-clip-rho.vercel.app/"><strong>Live Showcase</strong></a> &nbsp;·&nbsp;
  <a href="#60-second-quickstart">Quickstart</a> &nbsp;·&nbsp;
  <a href="#why-quik-clip">Why QuiK-Clip?</a> &nbsp;·&nbsp;
  <a href="#unified-3-tab-dashboard">3-Tab Dashboard</a> &nbsp;·&nbsp;
  <a href="#4-clip-styles">4 Clip Styles</a> &nbsp;·&nbsp;
  <a href="#features">Features</a> &nbsp;·&nbsp;
  <a href="#mcp-server">MCP Server</a> &nbsp;·&nbsp;
  <a href="CHANGELOG.md">Changelog</a>
</p>

<p align="center">
  <a href="https://github.com/kyrdevv/QuiK-Clip/releases/download/showcase-clips/demo-before-after.mp4">
    <img src="https://github.com/kyrdevv/QuiK-Clip/releases/download/showcase-clips/demo.gif" alt="QuiK-Clip Before & After Demo — 16:9 Raw Stream VOD to 9:16 Vertical Short with 60Hz Tracking, Facecam PiP, and Karaoke Captions" width="100%" />
  </a>
  <br />
  <sub><em>16:9 raw stream VOD &rarr; 9:16 post-ready Short in one local command (<a href="https://github.com/kyrdevv/QuiK-Clip/releases/download/showcase-clips/demo-before-after.mp4">watch HD MP4 with audio</a> &nbsp;·&nbsp; <a href="https://quik-clip-rho.vercel.app/">try all 4 styles live</a>).</em></sub>
</p>

<p align="center">
  <strong>Free, local, open-source (MIT) alternative to OpusClip, Powder.gg, and Eklipse — zero watermarks, zero caps, zero cloud lock-in.</strong>
</p>

**QuiK-Clip v3.4.0** turns 16:9 streams and VODs into post-ready **9:16 vertical Shorts** from a **CLI**, a unified **3-Tab Localhost Dashboard (`#live`, `#studio`, `#settings`)**, an **OBS Replay watcher**, or a **12-tool FastMCP server**. It skips multi-GB VOD downloads via Twitch chat-burst & YouTube heatmap fast-paths, runs **CUDA `faster-whisper`** + **60 Hz YOLOv11-ByteTrack** locally on a **6 GB GPU** (`NVENC`, `VideoToolbox`, `AMF`, `QSV`, `VAAPI`, or CPU), adds **brand-safety profanity censoring**, **reusable campaign/bounty profiles** with sponsor watermarks, and **optional LLM curiosity hooks & story setup**, and exports **FCPXML 1.10 / CMX 3600 EDL / `.srt`** Publish Kits.

> [!TIP]
> **Live on PyPI — zero clone required:** run `uvx quik-clip-mcp` to start the 12-tool MCP server + auto-launched Dashboard (`http://127.0.0.1:3000/live`), or `uv tool install quik-clip-mcp && quik-clip ui` for the standalone Studio (`http://127.0.0.1:8765`).

> For AI coding agents and cold-start operators, see [AGENTS.md](AGENTS.md), [agents/clippy.md](agents/clippy.md), [skills/quik-clip/SKILL.md](skills/quik-clip/SKILL.md), or the MCP resources `quikclip://guide` and `quikclip://config`.

---

## 60-Second Quickstart

**Prerequisites:** **Python 3.12+**, **[uv](https://docs.astral.sh/uv/)**, and **FFmpeg** on `PATH` (first run downloads ~1.5 GB of local YOLOv11 + `faster-whisper` weights; optional [`TwitchDownloaderCLI`](https://github.com/lay295/TwitchDownloader) unlocks the Twitch chat-burst fast-path).

<details>
<summary>Install prerequisites (macOS, Windows, Arch/Omarchy, Ubuntu)</summary>

```bash
# macOS (Homebrew)
brew install ffmpeg uv

# Windows (winget)
winget install Gyan.FFmpeg astral-sh.uv

# Arch Linux / Omarchy (pacman)
sudo pacman -S ffmpeg uv

# Ubuntu / Debian (apt)
sudo apt update && sudo apt install -y ffmpeg && curl -LsSf https://astral.sh/uv/install.sh | sh
```

</details>

```bash
# 1. Zero-clone MCP server (live on PyPI)
uvx quik-clip-mcp

# 2. Or install the CLI, Studio UI, OBS watcher, and MCP server globally
uv tool install quik-clip-mcp

# 3. Verify GPU/HW encoders, FFmpeg, YOLOv11, and faster-whisper
quik-clip check

# 4. Launch the offline Local Studio Web UI (http://127.0.0.1:8765)
quik-clip ui

# 5. Render 9:16 clips + Publish Kits from a local video or Twitch/YouTube URL
quik-clip run input.mp4 --mode split --caption-style hormozi --export-kits

# 6. Auto-clip OBS Replay Buffer saves in the background
quik-clip watch ~/Videos/Replays --mode split --export-kits
```

<details>
<summary>Install from source (development)</summary>

```bash
git clone https://github.com/kyrdevv/QuiK-Clip.git
cd QuiK-Clip
uv sync
cp config.example.json config.json   # optional local overrides (gitignored)
uv run python clip.py check
uv run pytest -q
```

</details>

---

## Why QuiK-Clip?

| Capability | **QuiK-Clip v3.4.0** | **OpusClip / Powder.gg / Eklipse** | **AutoClip** |
| --- | --- | --- | --- |
| **Cost & License** | **$0 · MIT** | Freemium / paid subscriptions (proprietary) | Open-source |
| **Limits & Watermarks** | **Unlimited · None** | Usage caps · watermarks on free tiers | Unlimited · None |
| **Local GPU & CUDA ASR** | **100% Local · CUDA `faster-whisper` (`large-v3-turbo`) · NVENC / VideoToolbox / AMF / QSV / VAAPI · 6 GB GPU** | Cloud processing / account required | Local processing |
| **Zero-Full-VOD Ingest** | **Twitch chat fast-path + YT heatmaps + `--download-sections`** | Cloud ingest | Local / full-file input |
| **Brand Safety & Campaigns** | **Word-boundary text + FFmpeg mute/bleep censor · reusable bounty profiles & sponsor watermarks** | Manual / paid brand kits | Not built-in |
| **Hooks & NLE Handoff** | **Optional LLM curiosity hooks & story setup · FCPXML 1.10 + CMX 3600 EDL + `.srt` Publish Kits** | Cloud titles · limited paid exports | Publish Kits / EDL |
| **Surfaces** | **3-Tab Localhost Dashboard (`#live`/`#studio`/`#settings`) + CLI + OBS Watch + 12-tool FastMCP** | Web / desktop app (no MCP) | CLI + MCP server |

---

## Unified 3-Tab Dashboard

Starting `quik-clip-mcp` automatically serves a zero-dependency **Unified 3-Tab Dashboard** (`#live`, `#studio`, `#settings`) at `http://127.0.0.1:3000/live` (also served at `/live` by `quik-clip ui` on `http://127.0.0.1:8765`, with the classic Studio preserved at `GET /` — no external Node/Vite server required).

<p align="center">
  <img src="assets/dashboard-live.png" alt="QuiK-Clip v3.4.0 Unified Dashboard — #live Live Production view with MCP Autopilot banner, KPI cards, 8-stage pipeline tracker, and 9:16 Clip Feed" width="100%" />
  <br />
  <sub><em><code>#live</code> — Live Production: MCP Autopilot status &amp; prompt copy, throughput KPIs, 8-stage SSE pipeline tracker, cross-process job cancellation, and 9:16 Clip Feed.</em></sub>
</p>

<table>
  <tr>
    <td align="center" width="33%">
      <img src="assets/dashboard-live.png" alt="Tab 1 (#live): Live Production, MCP Autopilot Banner, KPIs, 8-Stage Pipeline Tracker, and 9:16 Clip Feed" width="100%" />
      <br />
      <strong>1. Live Production (<code>#live</code>)</strong><br />
      <sub>MCP Autopilot banner, KPI cards, 8-stage SSE pipeline tracker &amp; 9:16 Clip Feed</sub>
    </td>
    <td align="center" width="33%">
      <img src="assets/dashboard-studio.png" alt="Tab 2 (#studio): Studio Workbench with 16:9 Drag-to-Calibrate Facecam/Logo Canvas, 9:16 Safe-Zone Monitor, and Audio QA &amp; Tweak" width="100%" />
      <br />
      <strong>2. Studio Workbench (<code>#studio</code>)</strong><br />
      <sub>16:9 drag-to-calibrate facecam/logo canvas, 9:16 Safe-Zone monitor, Audio QA &amp; Tweak</sub>
    </td>
    <td align="center" width="33%">
      <img src="assets/dashboard-settings.png" alt="Tab 3 (#settings): 16-Component System &amp; MCP Health Matrix and Live-Reloading config.json Editor" width="100%" />
      <br />
      <strong>3. Settings &amp; Status (<code>#settings</code>)</strong><br />
      <sub>16-component System &amp; MCP Health matrix + live-reloading <code>config.json</code> editor</sub>
    </td>
  </tr>
</table>

- **`#live` — Live Production & MCP Telemetry**: Streams active jobs over `GET /api/events` (SSE) and `GET /api/live` with SQLite WAL MCP agent presence/tool telemetry across all 12 tools. Multiple AI agents share one dashboard cleanly (`EADDRINUSE` attaches to the running instance), and cancelling a job cleanly kills active FFmpeg/`yt-dlp` subprocesses while keeping finished clips.
- **`#studio` — Studio Workbench**: Pick a local OBS recording or VOD URL, drag directly on the 16:9 frame to calibrate facecam & logo-protect boxes, toggle `Universal` / `TikTok` / `Reels` / `Shorts` 9:16 safe-zone overlays, run inline **Audio QA** (`/api/inspect-audio`), fine-tune clips via **Tweak & Re-Render** (`/api/rerender`), and download `.mp4`, `.srt`, `.cover.jpg`, and `.kit.zip` Publish Kits.
- **`#settings` — Health Diagnostics & Live Config**: Inspect the 16-component GPU/CUDA, NVENC, `faster-whisper`, FFmpeg, YOLO, and MCP health matrix (`GET /api/status`) and edit live-reloading `config.json` settings (`GET/POST /api/config`) without restarting the server.
- **Auto-Launched MCP Sidecar (`dashboard_url`)**: `quik-clip-mcp` returns `"dashboard_url"` in `check_health()` and `submit_clip_job()` responses. Opt out with `--no-ui` or `--ui-port 0` (or customize via `--ui-port <port>` / `QUIK_CLIP_UI_PORT`).

<details>
<summary>Real-Time 3-Stage Pipeline Progression (Reframing → Rendering → Completed)</summary>

<table>
  <tr>
    <td align="center" width="33%">
      <img src="assets/live-production-reframing.png" alt="Stage 1: Live Reframing in QuiK-Clip Production Dashboard" width="100%" />
      <br />
      <strong>1. Reframing</strong><br />
      <sub>60 Hz YOLOv11-ByteTrack + corner facecam lock</sub>
    </td>
    <td align="center" width="33%">
      <img src="assets/live-production-rendering.png" alt="Stage 2: Live Rendering in QuiK-Clip Production Dashboard" width="100%" />
      <br />
      <strong>2. Rendering</strong><br />
      <sub>Live HW encode, kinetic captions &amp; -14 LUFS audio</sub>
    </td>
    <td align="center" width="33%">
      <img src="assets/live-production-completed.png" alt="Stage 3: Completed Clip Monitor in QuiK-Clip Production Dashboard" width="100%" />
      <br />
      <strong>3. Completed Monitor</strong><br />
      <sub>9:16 playback, Virality Rank &amp; Publish Kits</sub>
    </td>
  </tr>
</table>

</details>

---

## 4 Clip Styles

**Smart Split (`split`, default)** and **Cinema Blur (`blur`, primary fallback)** are the two core vertical modes. Tighter stationary corner facecam gating increases `blur`'s automatic fallback rate whenever no confident corner webcam is detected.

<table>
  <tr>
    <td align="center" width="25%">
      <a href="https://quik-clip-rho.vercel.app/">
        <img src="web/public/clips/split.jpg" alt="Smart Split 9:16 Clip Style" width="100%" />
      </a>
      <br />
      <strong>Smart Split</strong><br />
      <code>--mode split</code>
    </td>
    <td align="center" width="25%">
      <a href="https://quik-clip-rho.vercel.app/">
        <img src="web/public/clips/blur.jpg" alt="Cinema Blur 9:16 Clip Style" width="100%" />
      </a>
      <br />
      <strong>Cinema Blur</strong><br />
      <code>--mode blur</code>
    </td>
    <td align="center" width="25%">
      <a href="https://quik-clip-rho.vercel.app/">
        <img src="web/public/clips/greenscreen.jpg" alt="Facecam PiP 9:16 Clip Style" width="100%" />
      </a>
      <br />
      <strong>Facecam PiP</strong><br />
      <code>--mode pip</code>
    </td>
    <td align="center" width="25%">
      <a href="https://quik-clip-rho.vercel.app/">
        <img src="web/public/clips/track.jpg" alt="Auto-Follow 9:16 Clip Style" width="100%" />
      </a>
      <br />
      <strong>Auto-Follow</strong><br />
      <code>--mode track</code>
    </td>
  </tr>
</table>

| Style | CLI Flag | Layout | Best For |
| --- | --- | --- | --- |
| **Smart Split** *(default · main)* | `--mode split` *(or `--mode dual` for forced 50/50)* | Stacks a confident corner facecam top (35%) over 60 Hz tracked gameplay bottom (65%); auto-falls back cleanly to `blur` when no corner cam is detected | Gaming streams, reaction VODs, horror games, commentary (`dual` for podcasts & co-op) |
| **Cinema Blur** *(main · primary fallback)* | `--mode blur` | Full 16:9 frame centered sharp over a darkened blurred 9:16 backdrop (zero crop); first automatic fallback for `split`, `pip`, and `dynamic` | Full-HUD esports plays, non-facecam clips, wide IRL shots, slides, cinematics |
| **Facecam PiP** | `--mode pip` / `--mode greenscreen` | Rounded dual-bezel facecam PiP over 60 Hz YOLOv11-tracked vertical gameplay (falls back to `blur` if no confident corner cam is found) | Gameplay + corner facecam streams preferring a floating PiP overlay |
| **Auto-Follow** | `--mode track` | 60 Hz YOLOv11n + ByteTrack PCHIP virtual camera with deadzone, challenger hysteresis, and hard-cut resets | IRL VODs, vlogs, tutorials, stunts, and person-led action |

> **Experimental mid-clip style switching (`--mode dynamic` — Dynamic Cut):** starts in rounded facecam PiP, cuts to fullscreen facecam on automatic reaction/stunt spikes or explicit timestamps (`--layout-cuts '0:pip,11.5:fullscreen,16.5:pip'`), and returns to PiP (falls back to `blur` without a confident corner cam; resolved segments saved under `layout_segments` in `{stem}.meta.json`).

---

## Features

- **2-Stage Viral Funnel, Chat & Voice Detection** — Combines audio RMS/spectral peaks, thread-safe CUDA `faster-whisper` (`large-v3-turbo`, `asr.probe_model="auto"`, Linux `nvidia-cublas-cu12` preload, Silero VAD), `PySceneDetect` cuts, YouTube heatmaps, **emote-weighted bot-filtered chat spikes** (`KEKW`, `LUL`, `POG`, `CLUTCH` weighted 2.5–3× with intro/giveaway dampening & DMCA-muted/dead-air gating), anti-filler dialogue-quality ranking, and `"Clip It!"` voice bookmarks.
- **LLM Curiosity Hooks, Story Setup & Unlimited Top-5 Virality** — Optional OpenAI/Ollama-compatible LLM pass (`llm` config / `QUIK_CLIP_LLM_BASE_URL`) strips `<think>` tags, uses Twitch chat reaction context to write validated curiosity hooks + single-line `story_setup` (`{setup}` placeholder in `.post.txt`), and optionally trims lead-in setup (`llm.trim_setup`); exports unlimited viral moments (`>= 45.0`) by default and highlights the **Top 5** automatically.
- **Brand-Safety Censor & Reusable Campaign / Bounty Profiles** — Word-boundary Scunthorpe-safe profanity masking across hooks, `.ass`/`.srt`, `.post.txt`, `.edl`/`.fcpxml`, and `.meta.json` plus pre-ducking FFmpeg `mute` or `bleep` audio splicing (`--censor`, `--censor-audio`); reusable `--campaign <name>` profiles (`campaigns/example_bounty.json`) bundle sponsor PNG watermarks, strict duration bounds (`strict_duration`), and standardized CTA/hashtag templates.
- **60 Hz Tracking, Punch-In Zooms & HDR-to-SDR** — YOLOv11n + ByteTrack PCHIP camera panning across 4 core vertical layouts (+ experimental `dynamic`), automatic HDR10/HLG-to-SDR BT.709 tonemapping, and single-pass cosine `sendcmd` audio-peak punch-in zooms (`1.0x -> 1.14x`).
- **Kinetic Captions, Streamer Credits & Safe Zones** — 5 word-synced `.ass` karaoke presets (`wordpop`, `hormozi`, `mrbeast`, `minimal`, `neon`) with active-word bounce and power-word accents, vector platform-badged streamer credits, 9:16 platform safe zones (`universal`, `tiktok`, `shorts`, `reels`), and optional HyperFrames GSAP hook overlays.
- **Unified 3-Tab Dashboard, Studio UI & OBS Replay Watcher** — `#live`, `#studio`, and `#settings` SPA (`GET /live`, live `GET/POST /api/config`, 16-component `GET /api/status`, live MCP agent telemetry) + classic dark NLE workbench (`GET /`) with drag-to-select facecam, safe-zone overlay, Tweak & Re-Render, and Audio QA — plus `quik-clip watch` to auto-render OBS Replay Buffer saves.
- **Clip Polish, NLE Publish Kits & `-14 LUFS` Mastering** — Optional `--trim-silence` jump-cutting (with `strict_duration` floor guard), LLM caption proofreading, procedural DMCA-safe SFX stingers, parallel `--workers 1..4`, 6 sidechain-ducked DMCA-safe audio presets with true 2-pass `-14 LUFS` mastering, and Publish Kits (`.cover.jpg`, configurable `.post.txt`, `.srt`, **FCPXML 1.10**, **CMX 3600 EDL**, `.kit.zip`).
- **Cross-Platform HW Acceleration & 12-Tool FastMCP** — Live FFmpeg probes for NVENC/CUDA, Apple VideoToolbox/MPS, AMD AMF/VAAPI, Intel QSV, and CPU fallback; universal FastMCP (`stdio`, `streamable-http`, `sse`) with SQLite WAL job queueing, MCP telemetry, Bearer auth & SSRF/path override hardening, and `quik-clip clean` cache pruning.

---

## Suggested Workflow

**VOD URL → AI Agent → 9:16 Publish Kits** — QuiK-Clip never requires downloading a full multi-GB stream upfront.

### Step 1 — Send a VOD link to your AI agent (or CLI)

- **Twitch VODs *(Recommended for best clip detection)*** — `https://www.twitch.tv/videos/<vod_id>`
  Auto-fetches timestamped chat replay via `TwitchDownloaderCLI` (`.chat.json`), combining emote-weighted (2.5–3×) bot-filtered chat spikes with Silero VAD audio energy, `faster-whisper` transcripts, and `"Clip It!"` voice bookmarks. **Long Twitch VODs (`>= 30 min`) automatically activate the zero-download chat-burst fast-path** (skipping full VOD download/transcription and slicing only winning moments via `--download-sections`; also selectable on any VOD via `--chat-only` on CLI or `chat_only=true` on `submit_clip_job`).
- **YouTube VODs *(Also supported)*** — `https://www.youtube.com/watch?v=<id>`
  Reads YouTube Most-Replayed heatmaps for a **zero-OOM heatmap fast-path** on long VODs (`>1h` without live chat, or `>2h` with a heatmap), falling back to lightweight audio + `live_chat`/subs + `--download-sections` slicing.

### Step 2 — AI inspects & ranks highlights first

Send a single prompt in **Claude Code, Cursor, Codex, or Hermes** with `quik-clip` attached:

> *"Scan `https://www.twitch.tv/videos/2458193012` for viral highlights first, show me the Top 5 ranked moments, then render them in Smart Split with `hormozi` captions and Publish Kits."*

1. `check_health()` verifies your HW encoder (`NVENC`, `VideoToolbox`, `AMF`, `QSV`, `VAAPI`, or CPU) and binary readiness.
2. `detect_highlights(source)` scores every window (0–100 Virality Score) and flags the **Top 5** (`highlighted_clips`, `virality_rank`, `badge`).

### Step 3 — Slice winning ranges only & export Publish Kits

1. `submit_clip_job(source, mode="split", export_kits=true)` (or `render_segment(...)`) downloads **only** the winning 1080p60 timestamp ranges (`yt-dlp --download-sections --force-keyframes-at-cuts`) and renders 9:16 vertical clips with captions and `-14 LUFS` audio.
2. Polls `get_job_status(job_id)`, optionally runs `inspect_audio()` QA (local `stdio`), and outputs `.mp4`, `.cover.jpg`, `.post.txt`, `.srt`, `.fcpxml`, `.edl`, and `.kit.zip`.

```bash
# CLI equivalent (preview first anytime with `quik-clip detect "<url>" --json`)
quik-clip run "https://www.twitch.tv/videos/<vod_id>" --mode split --caption-style hormozi --export-kits
quik-clip run "https://www.youtube.com/watch?v=<id>" --mode split --caption-style wordpop --export-kits
```

---

## Pipeline & Architecture

```text
Source (MP4 / URL / OBS Watch) ──► CLI / Unified Dashboard & Studio UI / FastMCP + SQLite Queue (mcp_server.py / queue.py)
  └─► 1. Config & Profiles (config.py / campaigns.py / pipeline.py) — 11-section config.json, campaign/bounty profiles, auto HW/CUDA detection
  └─► 2. Signals & 2-Stage Funnel (signals.py / selector.py) — ffprobe, yt-dlp, CUDA faster-whisper, RMS/VAD, chat spikes, DMCA/dead-air gate, dialogue quality, LLM hooks/setup
  └─► 3. Reframe (reframe.py)          — 4 core layouts (+ experimental dynamic), 60Hz YOLOv11-ByteTrack PCHIP, safe-zone clamping, cosine sendcmd punch-in zooms
  └─► 4. Censor & Render (censor.py / render.py) — word-boundary text & mute/bleep audio censor, 5 kinetic .ass presets, sponsor watermark, BG ducking/loudnorm, auto HW encode, .meta.json
  └─► 5. Publish Kit & Telemetry (publish_kit.py / studio_config.py / mcp_telemetry.py / system_status.py) — .cover.jpg, .post.txt, .srt, FCPXML, EDL, .kit.zip, live Settings/Status
```

<details>
<summary>Core Modules (33 files)</summary>

| Path | Responsibility |
| --- | --- |
| [CHANGELOG.md](CHANGELOG.md) | Release notes for QuiK-Clip v3.4.0, v3.3.0, v3.2.0, and v3.0.0 |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Contributor dev setup, high-impact PR ideas, code invariants, and PR checklist |
| [AGENTS.md](AGENTS.md) | Concise cold-start reference for AI coding agents (module map, run/verify commands, hard invariants) |
| [agents/clippy.md](agents/clippy.md) | Portable Clippy specialist agent (9:16 clipping workflow, framing/audio guardrails, visual/technical QA checklist) |
| [server.json](server.json) / [.mcp.json](.mcp.json) | Official MCP Registry manifest (`io.github.kyrdevv/quik-clip-mcp`) and zero-clone `uvx quik-clip-mcp` config |
| [skills/quik-clip/SKILL.md](skills/quik-clip/SKILL.md) | Bundled agent skill + Claude Code / Codex plugin marketplace manifests (`.claude-plugin/plugin.json`) |
| [Dockerfile](Dockerfile) | Slim self-hosted container running `quik-clip-mcp` over Streamable HTTP with `/health` |
| [config.example.json](config.example.json) | 11-section config template (`detection`, `asr`, `captions`, `reframe`, `bg_music`, `render`, `queue`, `paths`, `server`, `censor`, `llm`) |
| [campaigns/example_bounty.json](campaigns/example_bounty.json) | Reusable creator bounty campaign template (strict duration bounds, censor, hashtags, CTA copy) |
| [assets/music/CATALOG.json](assets/music/CATALOG.json) | DMCA-safe music pack attribution catalog (also bundled in wheel `data/music/`) |
| [clip.py](clip.py) | Repo-root CLI wrapper calling `dropzone_clipper:main` (`check`, `ingest`, `detect`, `run`, `outputs`, `clean`, `ui`, `watch`, `inspect-audio`, `mcp`) |
| [src/dropzone_clipper/__init__.py](src/dropzone_clipper/__init__.py) | `quik-clip` CLI (`check`, `ingest`, `detect`, `run`, `outputs`, `clean`, `ui`, `watch`, `inspect-audio`, `mcp`, `--campaign`, `--censor`, `--censor-audio`, `--no-llm-hooks`, `--caption-style`, `--json`, `--version`, `--export-kits`, `--fresh`) |
| [src/dropzone_clipper/paths.py](src/dropzone_clipper/paths.py) | Relocatable `QUIK_CLIP_HOME` / XDG data + model cache + campaign search dirs (`QUIK_CLIP_CAMPAIGNS_DIR`) + `importlib.resources` bundled fonts/catalog resolver |
| [src/dropzone_clipper/resume.py](src/dropzone_clipper/resume.py) | `pipeline_stamp.json` stage-artifact resume and `--fresh` cache invalidation |
| [src/dropzone_clipper/censor.py](src/dropzone_clipper/censor.py) | Pure stdlib word-boundary Scunthorpe-safe profanity text masking & pre-ducking FFmpeg mute/bleep audio splice |
| [src/dropzone_clipper/campaigns.py](src/dropzone_clipper/campaigns.py) | Reusable campaign/bounty profile loader, `strict_duration` bounds enforcer, and sponsor PNG watermark filter builder |
| [src/dropzone_clipper/llm_hooks.py](src/dropzone_clipper/llm_hooks.py) | Standalone OpenAI/Ollama LLM curiosity-hook & `story_setup` generator with `<think>` stripping, Twitch chat context, and `trim_setup` |
| [src/dropzone_clipper/publish_kit.py](src/dropzone_clipper/publish_kit.py) | Cover frame (`.cover.jpg`), censored post copy (`.post.txt` with `{setup}`), `.srt` subtitles, FCPXML 1.10 (`.fcpxml`), CMX 3600 EDL (`.edl`), and Publish Kit (`.kit.zip`) generator |
| [src/dropzone_clipper/clip_polish.py](src/dropzone_clipper/clip_polish.py) | SubRip (`.srt`) sidecar export, optional LLM low-confidence caption proofreading (`--proofread-captions`), and `--trim-silence` jump-cutting with synced word remapping |
| [src/dropzone_clipper/sfx.py](src/dropzone_clipper/sfx.py) | Procedural DMCA-safe FFmpeg SFX stinger generator (`subtle` / `punchy` / `none`) for hook & punch-zoom impacts |
| [src/dropzone_clipper/config.py](src/dropzone_clipper/config.py) | Frozen 11-section `Config` dataclass, JSON loader, `apply_overrides()`, `encoder: "auto"` / `device: "auto"`, `resolve_bg_music_config()`, `QUIK_CLIP_API_KEYS_JSON` |
| [src/dropzone_clipper/pipeline.py](src/dropzone_clipper/pipeline.py) | Stdout-clean orchestration, 2-stage oversample funnel, DMCA/dead-air gate, post-ASR tightening, campaign/censor/LLM-hook wiring, progress/cancel callbacks |
| [src/dropzone_clipper/signals.py](src/dropzone_clipper/signals.py) | `ffprobe`, `yt-dlp` ingest & duration probe, 16 kHz WAV extraction, silence short-circuit, thread-safe CUDA `faster-whisper` cache (`nvidia-cublas-cu12` preload), heatmap & chat parsers |
| [src/dropzone_clipper/selector.py](src/dropzone_clipper/selector.py) | `score_windows()`, `compute_dialogue_quality()`, `select_chat_spike_windows()`, optional LLM story-arc selection (`QUIK_CLIP_LLM_*`), cut/speech snapping, filler-filtered `derive_hook_text()` |
| [src/dropzone_clipper/reframe.py](src/dropzone_clipper/reframe.py) | 2 main vertical layouts (`split` default + `blur` primary fallback) plus `pip`/`greenscreen`, `track`, explicit `dual`, and experimental `dynamic`; tighter stationary corner facecam gating -> `blur` fallback, 60 Hz YOLOv11n + ByteTrack PCHIP panning, studio rounded dual-bezel PiP |
| [src/dropzone_clipper/render.py](src/dropzone_clipper/render.py) | 5 `.ass` caption presets, sponsor PNG watermark, pre-ducking censor audio splice, HyperFrames VP9 overlay runner, BG music + `anoisesrc` + EQ/ducking/loudnorm/limiter filtergraph, cross-platform HW encode (`encoder: "auto"`), `.meta.json` |
| [src/dropzone_clipper/queue.py](src/dropzone_clipper/queue.py) | SQLite WAL `JobQueue`, bounded `ThreadPoolExecutor`, stage/ETA/`poll_after_sec`, `cancel_job` subprocess kill, `partial`/`interrupted` recovery |
| [src/dropzone_clipper/studio_config.py](src/dropzone_clipper/studio_config.py) | Validated Studio configuration persistence, secret redaction, and path inspection for `GET/POST /api/config` |
| [src/dropzone_clipper/mcp_telemetry.py](src/dropzone_clipper/mcp_telemetry.py) | Cross-process SQLite WAL MCP server presence and tool-activity telemetry across all 12 tools |
| [src/dropzone_clipper/system_status.py](src/dropzone_clipper/system_status.py) | Unified 16-component system health diagnostics backing `GET /api/status` |
| [src/dropzone_clipper/ui_server.py](src/dropzone_clipper/ui_server.py) | Unified 3-tab Dashboard SPA (`/live`: `#live`, `#studio`, `#settings`), preserved classic Studio (`/`), `/api/config`, `/api/status`, `/api/live`, SSE `/api/events`, CSRF protection |
| [src/dropzone_clipper/mcp_server.py](src/dropzone_clipper/mcp_server.py) | Universal FastMCP server (`stdio`, `streamable-http`, `sse`), 12 tools with telemetry, 4 resources, 3 prompts, Bearer auth + SSRF/path override hardening, `/health` & `/downloads/{filename}` |
| [hyperframes/compositions/hook-banner.html](hyperframes/compositions/hook-banner.html) | Animated top hook pill (0–4s) + persistent `@handle` watermark driven by GSAP |

</details>

---

## CLI Reference

Defaults from `config.json`: **30s**, `1080x1920@30fps`, `mode=split` (auto-falls back to `blur` without a confident corner facecam), `caption_style=wordpop`, `max_clips=0` (unlimited viral clips `>= 45.0`, Top 5 highlighted), `bg_preset=chill_ukulele`, `encoder=auto`, `device=auto`.

```bash
# 1. Quick run with Hormozi captions, lo-fi bed, and Publish Kits
quik-clip run input.mp4 --mode split --caption-style hormozi --bg-preset cozy_lofi --export-kits

# 2. Full studio options with HyperFrames overlay & custom handle
quik-clip run input.mp4 \
  --mode split \
  --caption-style mrbeast \
  --bg-preset cozy_lofi \
  --overlay hyperframes \
  --handle '@yourhandle' \
  --len 30 --top 3 --export-kits --output-dir output

# 3. Experimental mid-clip style switching + cache cleanup
quik-clip run input.mp4 --mode dynamic --layout-cuts '0:pip,11.5:fullscreen,16.5:pip' --export-kits
quik-clip clean --max-age-days 7 --dry-run
```

> **Optional LLM story-arc highlight selection:** set `QUIK_CLIP_LLM_BASE_URL="http://127.0.0.1:11434/v1"` and `QUIK_CLIP_LLM_MODEL="qwen2.5:14b"` (plus `QUIK_CLIP_LLM_API_KEY` for hosted OpenAI/DeepSeek/Gemini endpoints) before running `quik-clip run`.

<details>
<summary>Full CLI Flags Reference (quik-clip run)</summary>

| Flag | Default (`config.json`) | Purpose |
| --- | --- | --- |
| `--config` | `./config.json` | Optional path to a custom config JSON |
| `--mode` | `split` | Main modes: `split` (default; corner-cam + tracked gameplay, auto-falls back to `blur`) & `blur` (zero-crop primary fallback); plus `pip` / `greenscreen`, `track`, explicit `dual` (forces 50/50 dual-cam), and experimental `dynamic` (`pip`/`dynamic` also fall back to `blur`) |
| `--layout-cuts` | `""` | Optional manual mid-clip cuts for experimental `--mode dynamic` (e.g. `0:pip,11.5:fullscreen,16.5:pip`) |
| `--caption-style` | `wordpop` | `.ass` caption preset with kinetic word bounce & power-word accent: `wordpop`, `hormozi`, `mrbeast`, `minimal`, `neon` |
| `--safe-zone` | `universal` | 9:16 platform safe zone (`universal`, `tiktok`, `shorts`, `reels`, `none`) keeping hooks, captions, and facecam PiP clear of UI bars |
| `--punch-zoom` / `--no-punch-zoom` | `true` | Toggle smooth single-pass cosine `sendcmd` punch-in zooms (`1.0x -> 1.14x`) on audio energy spikes |
| `--cam-box` | `""` | Manual webcam crop `x,y,w,h` for `pip`/`greenscreen`/`split`/`dynamic` (auto-detected if omitted) |
| `--section` | `""` | Optional `yt-dlp --download-sections` range (e.g. `*815-850`) |
| `--len` | `30.0` | Target clip duration in seconds |
| `--top` | `0` (unlimited) | Max non-overlapping clips to render; `0` = unlimited viral clips above `min_virality_score` (`45.0`), with Top 5 highlighted (`highlight_top_k=5`) |
| `--fps` | `30` | Output constant frame rate |
| `--whisper` | `large-v3-turbo` | `faster-whisper` model (`tiny`, `base`, `small`, `medium`, `large-v3-turbo`) |
| `--hook` | `""` | Top hook banner text (auto-derived from clip speech or LLM if omitted) |
| `--overlay` | `none` | `none` or `hyperframes` (animated VP9 WebM hook pill + watermark) |
| `--handle` | `@yourhandle` | Creator watermark handle for HyperFrames (configure in `config.json` -> `reframe.handle`) |
| `--bg-preset` | `chill_ukulele` | DMCA-safe BG preset (`chill_ukulele`, `cozy_lofi`, `ambient_brown`, `ambient_rain`, `comedy_gaming`, `dreamy_ambient`) |
| `--no-bg-music` | `false` | Disable background music and `anoisesrc` ambient fallback |
| `--no-asr` | `false` | Skip Whisper transcription and burned-in captions |
| `--no-srt` | `false` | Disable SubRip (`.srt`) sidecar subtitle export (`export_srt=true` by default; bundled in Publish Kits) |
| `--credit` | `""` (auto) | Override in-clip streamer credit badge text (auto-detected from VOD/chat metadata by default; also written to `.post.txt`) |
| `--credit-platform` | `auto` | Streamer credit vector badge icon: `auto`, `youtube`, `twitch`, `kick`, or `none` |
| `--no-credit` | `false` | Disable the in-clip streamer credit badge |
| `--campaign` | `""` | Apply a reusable campaign/bounty profile by name (e.g. `example_bounty`) or local JSON path (sponsor watermark, duration bounds, censor, hashtags/CTA) |
| `--censor` | `false` | Enable word-boundary Scunthorpe-safe profanity masking across hooks, captions, `.srt`, `.post.txt`, `.edl`/`.fcpxml`, and `.meta.json` |
| `--censor-audio` | `mute` | Audio censor mode when `--censor` is active: `none`, `mute`, or `bleep` (pre-ducking FFmpeg splice) |
| `--no-llm-hooks` | `false` | Disable the optional LLM curiosity-hook & `story_setup` generation pass |
| `--proofread-captions` | `false` | Run optional LLM proofreading on low-confidence Whisper words (requires `QUIK_CLIP_LLM_*`) |
| `--trim-silence` | `false` | Jump-cut dead-air pauses with synchronized word/caption timestamp remapping (respects `strict_duration` floor) |
| `--sfx` / `--sfx-preset` | `false` / `subtle` | Enable procedural DMCA-safe hook & punch-zoom audio stingers (`subtle`, `punchy`, `none`) |
| `--workers` | `1` | Parallel clip render workers (`1..4`) |
| `--trim-idle` | `false` | Strip static idle frames first via `auto-editor` |
| `--chat` | `""` | Path to TwitchDownloader chat JSON or `yt-dlp` `.live_chat.json` (emote-weighted 2.5–3×, bot & `!command` filtered) |
| `--chat-only` | `false` | Select clips directly from chat spikes without scanning full VOD |
| `--chat-bin` | `10.0` | Chat spike bin width in seconds |
| `--pre-roll` | `20.0` | Seconds before chat spike to start clip |
| `--export-kits` / `--no-kits` | `false` | Generate (or explicitly disable over a campaign) `.cover.jpg`, `.post.txt`, `.srt`, `.fcpxml`, `.edl`, and `.kit.zip` Publish Kits |
| `--fresh` | `false` | Bypass cached signal/stamp files and re-analyze from scratch |
| `--work-dir` | `./work` | Intermediate `.wav`, `.ass`, `.sendcmd`, `.webm`, and signal cache directory |
| `--output-dir` | `./output` | Destination folder for final MP4s, `.meta.json` sidecars, and Publish Kits |

</details>

<details>
<summary>Configurable Post Copy (.post.txt &amp; Delivery Copy)</summary>

Every Publish Kit `.post.txt` (and clip delivery block) renders in order: **hook/title**, optional **post description** (`render.post_description`), any number of **extra lines** (`render.post_extra_lines` — CTAs, channel links, socials, promo codes, sponsors), **streamer credit** (`Credit: <name> (<Platform>)`), **music credit**, and **hashtags** (`render.default_hashtags`, capped by `render.max_hashtags`, default `4`). Both `post_description` and `post_extra_lines` support `{hook}`, `{setup}` (LLM `story_setup`), `{credit}`, `{platform}`, and `{handle}` placeholders (unknown braces stay literal).

Set defaults in `config.json` (`render.*`) or override per call via MCP `overrides`:

```json
{
  "render": {
    "post_description": "Best moment from {credit} live on {platform}!",
    "post_extra_lines": [
      "Follow {handle} for daily clips",
      "Full VOD on {platform}"
    ],
    "default_hashtags": ["#shorts", "#gaming", "#clips"],
    "max_hashtags": 4
  }
}
```

</details>

<details>
<summary>Manual Long-VOD Slicing (yt-dlp Power-User Recipe)</summary>

`quik-clip detect` and `quik-clip run` already automate lightweight audio/chat ingest, the YouTube heatmap fast-path, and section-only downloads (see [Suggested Workflow](#suggested-workflow)). For manual `yt-dlp` slicing before rendering:

```bash
# 1. Grab audio + auto-subs for fast keyword/energy scanning
yt-dlp -x --audio-format m4a --write-auto-sub --sub-lang en --sub-format json3 -o 'work/vod.%(ext)s' "URL"

# 2. Download only candidate ~35s sections in 1080p60
yt-dlp -f '299+140/bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best' \
  --merge-output-format mp4 \
  --download-sections '*815-850' --force-keyframes-at-cuts \
  -o 'work/seg_815.mp4' "URL"

# 3. Render 30s vertical clip
uv run python clip.py run work/seg_815.mp4 --overlay hyperframes --top 1 --output-dir output
```

</details>

---

## MCP Server

`quik-clip-mcp` exposes the full pipeline to AI agents over **stdio** (local desktop/CLI clients) and **Streamable HTTP / SSE** (remote/hosted clients).

### Exposed Tools (12), Resources (4) & Prompts (3)

| Tool | Access | Description |
| --- | --- | --- |
| `get_version()` | Read | Returns installed `quik-clip-mcp` version, install mode (`repo`/`package`), and data/cache roots |
| `check_health()` | Read | Verifies GPU/HW encoders (NVENC, VideoToolbox, AMF, QSV, VAAPI), PyTorch, FFmpeg, `yt-dlp`, `faster-whisper`, model cache, and binary readiness |
| `get_config()` | Read | Returns the active 11-section config dict with `server.api_keys` redacted |
| `list_styles()` | Read | Lists all 4 core vertical layout modes (+ experimental `dynamic`), 5 caption presets, and 6 DMCA-safe background audio presets |
| `list_recordings(directory?, limit?, since_hours?)` | Read | Scans local OBS/recording folder newest-first (local `stdio` only; disabled for remote HTTP callers) |
| `detect_highlights(source, max_clips?, overrides?, campaign?)` | Read | Previews ranked `[start, end]` highlight candidates with Virality Score (0–100) breakdown (`energy`, `hook`, `chat`, `voice_bookmark`) without rendering |
| `submit_clip_job(source, ..., export_kits?, fresh?, chat_only?, campaign?, censor?, censor_audio?)` | Write | Enqueues an async multi-clip render job in the SQLite WAL queue with progress, cross-process cancellation, `dashboard_url`, campaign/censor support, auto long-Twitch-VOD (`>= 30 min`) chat fast-path, and optional `chat_only=true` |
| `get_job_status(job_id, export_kits?)` | Read | Polls `status`, `stage`, `progress`, `eta_sec`, `poll_after_sec`, rendered clips, and optional Publish Kits |
| `cancel_job(job_id)` | Write | Safely terminates active FFmpeg/`yt-dlp` subprocesses and keeps already-rendered clips |
| `list_jobs(user_id?, limit?)` | Read | Lists recent jobs (scoped to caller on remote HTTP) |
| `render_segment(source, start, end, ..., export_kits?, campaign?, censor?, censor_audio?)` | Write | Synchronously renders one exact `[start, end]` clip with optional campaign, censor, and Publish Kit |
| `inspect_audio(source, start?, duration?, transcribe?, low_conf_threshold?)` | Read | Decodes stream specs, EBU R128 LUFS/true-peak loudness, Silero VAD speech map, and low-confidence ASR words (local `stdio` only) |

- **Resources**: `quikclip://guide`, `quikclip://config` (plus `dropzone://guide` and `dropzone://config` aliases).
- **Prompts**: `clip_gaming_vod`, `clip_chat_spikes`, `batch_clip_folder`.
- **HTTP Routes**: `GET /health` and `GET /downloads/{filename}` (`.mp4`, `.json`, `.jpg`, `.zip`, `.srt`, `.edl`, `.fcpxml`, `.post.txt` only, Bearer-protected when API keys are configured); local `127.0.0.1:3000` sidecar serves the unified 3-tab SPA at `GET /live` (`#live`, `#studio`, `#settings`), `GET/POST /api/config`, `GET /api/status`, `GET /api/live`, and `GET /api/events` (SSE) unless disabled with `--no-ui` / `--ui-port 0`.

### Local Clients (`stdio` — Zero-Clone `uvx`)

Pass `--config /path/to/config.json` or set `QUIK_CLIP_CONFIG` if you want custom config overrides:

- **Claude Desktop / Cursor / Windsurf / Cline** (`mcpServers` JSON):
  ```json
  {
    "mcpServers": {
      "quik-clip": {
        "command": "uvx",
        "args": ["quik-clip-mcp"]
      }
    }
  }
  ```

- **Claude Code**:
  ```bash
  claude mcp add quik-clip -- uvx quik-clip-mcp
  ```

- **VS Code / GitHub Copilot** (`.vscode/mcp.json`):
  ```json
  {
    "servers": {
      "quik-clip": {
        "type": "stdio",
        "command": "uvx",
        "args": ["quik-clip-mcp"]
      }
    }
  }
  ```

- **Hermes Agent** (`~/.hermes/config.yaml`):
  ```yaml
  mcp_servers:
    quik-clip:
      command: uvx
      args: ["quik-clip-mcp"]
  ```

<details>
<summary>Run from a local git checkout (development)</summary>

```json
{
  "mcpServers": {
    "quik-clip": {
      "command": "uv",
      "args": ["--directory", "/path/to/QuiK-Clip", "run", "quik-clip-mcp"]
    }
  }
}
```

```bash
# Claude Code (local checkout)
claude mcp add quik-clip -- uv --directory "/path/to/QuiK-Clip" run quik-clip-mcp
```

</details>

### Remote Clients (`streamable-http` / `sse`)

Start the HTTP server with Bearer API-key auth and a public base URL so clips return authenticated `/downloads/{filename}` links (remote authenticated callers are restricted to `http(s)` URLs and isolated per user):

```bash
export QUIK_CLIP_API_KEYS_JSON='{"qc_live_secret": {"user_id": "creator1"}}'
export QUIK_CLIP_PUBLIC_BASE_URL="https://clip.example.com"

uvx quik-clip-mcp \
  --transport streamable-http \
  --host 0.0.0.0 \
  --port 8000 \
  --stateless
```

> Legacy `DROPZONE_*` environment variables (`DROPZONE_API_KEYS_JSON`, `DROPZONE_PUBLIC_BASE_URL`, `DROPZONE_CONFIG`) and the `dropzone_clipper` module / `dropzone-clipper-mcp` entrypoint remain supported for backwards compatibility.

Connect remote MCP clients to `https://clip.example.com/mcp` with header `Authorization: Bearer <token>` (or `/sse` with `--transport sse`).

---

## Static Website (`web/`)

Live interactive 4-style studio showcase: **[https://quik-clip-rho.vercel.app/](https://quik-clip-rho.vercel.app/)** (deployed on Vercel; HQ 1080x1920@30fps showcase clips stream from the [`showcase-clips`](https://github.com/kyrdevv/QuiK-Clip/releases/tag/showcase-clips) GitHub Release so `git clone` stays lightweight).

```bash
cd web && npm install && npm run dev   # npm run build -> web/dist/
```

---

## Privacy

QuiK-Clip runs **100% locally** with **zero telemetry, analytics, or user tracking**. Network requests only occur when you pass a remote URL to `yt-dlp`, download Whisper/YOLO weights on first run, or explicitly opt into `QUIK_CLIP_LLM_BASE_URL` for LLM story-arc highlight selection and hook polishing.

---

## Community & Contributing

Contributions, bug reports, and ideas are welcome:

- Read **[CONTRIBUTING.md](CONTRIBUTING.md)** for dev setup, invariants, and PR checks.
- Join **[GitHub Discussions](https://github.com/kyrdevv/QuiK-Clip/discussions)** for workflow tips, presets, and feature requests.
- Browse **[`good first issue`](https://github.com/kyrdevv/QuiK-Clip/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22)** tasks — easiest PRs include new `.ass` caption presets, DMCA-safe background audio packs, and cross-platform HW encoder profiles.

---

## Credits & Acknowledgments

QuiK-Clip builds on and draws inspiration from these open-source projects:

- **Packaging & MCP Inspiration**: [AutoClip](https://github.com/zhouxiaoka/autoclip) (`zhouxiaoka/autoclip`) — inspired `uvx` / MCP Registry packaging (`server.json`, `.mcp.json`), stage-stamp resume (`pipeline_stamp.json`), async `cancel_job` / `poll_after_sec` lifecycle, local recording discovery, and Publish Kits / CMX 3600 EDL exports.
- **Core Pipeline**: [FFmpeg](https://ffmpeg.org/), [Ultralytics YOLOv11](https://github.com/ultralytics/ultralytics), [faster-whisper](https://github.com/SYSTRAN/faster-whisper), [PySceneDetect](https://github.com/Breakthrough/PySceneDetect), [yt-dlp](https://github.com/yt-dlp/yt-dlp), [auto-editor](https://github.com/WyattBlue/auto-editor), [TwitchDownloader](https://github.com/lay295/TwitchDownloader), [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk), and [HyperFrames](https://www.npmjs.com/package/hyperframes).
- **Web UI & Design**: [React Bits](https://github.com/DavidHDev/react-bits) (`SoftAurora`, `BorderGlow`, `BlurText`, `GlareHover`, `DotGrid`, `RotatingText`, `SpotlightCard`, `DecryptedText`, `ClickSpark`), [Lucide](https://lucide.dev/), **Hallmark**, [unslop](https://heydamir.design/unslop) by Damir Sokolovsky (`@heydamir`, CC BY 4.0), and design inspiration from [Horizon](https://playhorizon.dev/) (`playhorizon.dev`).
- **Fonts & Audio Attribution**: [Fira Sans](https://github.com/mozilla/Fira) & [Noto Sans](https://github.com/notofonts/noto-fonts) (OFL), plus DMCA-safe attribution templates for StreamBeats, Lukrembo, massobeats, and Kevin MacLeod (Incompetech) in [`assets/music/CATALOG.json`](assets/music/CATALOG.json).

---

## License

Released under the [MIT License](LICENSE) — Copyright (c) 2026 kyrdevv.
