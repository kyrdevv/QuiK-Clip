# Changelog

All notable changes to **QuiK-Clip** (`quik-clip-mcp` / `dropzone_clipper`) are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and [Semantic Versioning](https://semver.org/).

## [3.4.0] - 2026-12-21

### Added
- **Profanity / Brand-Safety Censor (`censor.py`, `render.py`, `publish_kit.py`, `config.py`, `pipeline.py`)**:
  - New `censor` config section (`enabled`, `mask_text`, `audio_mode`, `reject_profane_hooks`, `extra_words`, `allowlist`, `bleep_hz`, `pad_sec`) plus CLI (`--censor`, `--censor-audio none|mute|bleep`) and MCP (`censor`, `censor_audio` on `submit_clip_job` and `render_segment`) overrides.
  - Pure stdlib word-boundary Scunthorpe-safe masking across auto-derived hooks, kinetic `.ass` captions, `.srt` subtitles, `.post.txt` copy, `.edl`, `.fcpxml`, and `.meta.json`.
  - Pre-ducking FFmpeg audio splice (`build_audio_censor_filter`) supporting clean mute or `1000 Hz` bleep replacement on profane word windows (`pad_sec` configurable).
- **Reusable Campaign / Bounty Profiles (`campaigns.py`, `paths.py`, `campaigns/example_bounty.json`, `render.py`, `mcp_server.py`)**:
  - Named campaign JSON profiles discovered across `QUIK_CLIP_CAMPAIGNS_DIR`, `~/.config/quik-clip/campaigns`, `<data_root>/campaigns`, and bundled `data/campaigns/` (`example_bounty.json`), selectable via `--campaign <name>` (`detect`, `run`, `outputs`, `watch`) and MCP `campaign` parameter (`detect_highlights`, `submit_clip_job`, `render_segment`).
  - Sponsor PNG watermark overlay (`render.watermark` / `build_watermark_filter` with position, scale, opacity, and margins), campaign hashtag/CTA/handle templates, `detection.strict_duration` bounds enforcement (`enforce_strict_duration`) with a `--trim-silence` minimum-duration floor guard, and remote MCP SSRF/path override hardening.
- **LLM Hook & Story-Setup Pass (`llm_hooks.py`, `publish_kit.py`, `config.py`, `pipeline.py`)**:
  - New `llm` config section (`enabled`, `base_url`, `model`, `timeout_sec`, `max_tokens`, `trim_setup`) with local Ollama / `QUIK_CLIP_LLM_BASE_URL` (+ `QUIK_CLIP_LLM_TIMEOUT`) OpenAI-compatible support, `--no-llm-hooks` CLI opt-out, and reasoning `<think>` tag stripping.
  - Incorporates summarized Twitch chat reactions (`summarize_chat_reactions`), curiosity-hook anti-fragment validation (`validate_curiosity_hook`), single-line `story_setup` generation (`{setup}` placeholder in `.post.txt` and persisted in `.meta.json`), and bounded `llm.trim_setup` lead-in trimming.
- **Clip Detection Quality, 2-Stage Funnel & CUDA Whisper (`signals.py`, `selector.py`, `pipeline.py`, `config.py`, `pyproject.toml`)**:
  - Expanded comedy/shock chat & transcript tokens, cold-start `burst_z` fix, intro/greeting/giveaway dampening, and silence short-circuiting.
  - Thread-safe `faster-whisper` model cache, Linux `x86_64` `nvidia-cublas-cu12>=12.4` dependency + runtime preload for CUDA Whisper, and `asr.probe_model="auto"` fast stage-1 probing.
  - 2-stage oversample funnel with DMCA-muted/dead-air gating, post-ASR window tightening, anti-filler `compute_dialogue_quality` candidate ranking, and true VOD absolute timestamps persisted in `.meta.json`.
- **Unified 3-Tab Localhost Dashboard & Settings/Status (`studio_config.py`, `mcp_telemetry.py`, `system_status.py`, `ui_server.py`, `mcp_server.py`, `web/src/live/**` -> `data/live_ui/`)**:
  - Unified `#live` (Live Production), `#studio` (Studio Workbench), and `#settings` (Settings & Status) SPA served at `/live` (classic `GET /` Studio preserved).
  - Cross-process SQLite WAL MCP agent presence & tool-activity telemetry (`mcp_telemetry.py`) instrumented across all 12 MCP tools.
  - Validated live-reloading `GET/POST /api/config` settings editor (`studio_config.py`, with redacted secrets) and 16-component `GET /api/status` system health matrix (`system_status.py`).

## [3.3.0] - 2026-12-07

### Added
- **TwitchDownloaderCLI Chat Virality Detection & Fast-Path (`signals.py`, `selector.py`, `pipeline.py`)**:
  - Dedicated `TwitchDownloaderCLI` discovery (`QUIK_CLIP_TWITCH_CLI` / `PATH`), timeout/error handling (`QUIK_CLIP_TWITCH_TIMEOUT`), and `check_environment` reporting (`twitch_downloader_cli`).
  - Zero-download Twitch VOD `--chat-only` fast-path (`_resolve_twitch_vod_chat`) that fetches/caches `.chat.json` via `TwitchDownloaderCLI` and slices only winning windows without downloading full VODs.
  - Adaptive chat burst scoring (`burst_z` via rolling local MAD + global MAD), per-author repeat spam decay & unique-author diversity penalties, stretched hype/emote/bits/`clip_calls` weighting, stream sign-off/outro suppression, cross-signal chat+audio/hook synergy bonuses, and reaction-curve onset/tail window snapping (`_snap_chat_reaction_window`) with binary-search indexing.
- **In-Clip Streamer Credit Badge & Publish Kit Attribution (`render.py`, `pipeline.py`, `publish_kit.py`, `mcp_server.py`, `config.py`)**:
  - Persistent top-left safe-zone `.ass` streamer credit pill with ASS `\p1` vector platform logos (YouTube, Twitch, Kick), proportional glyph width estimation/truncation, and automatic hook collision avoidance.
  - Auto-resolved from VOD metadata (`.info.json`, `probe_url_metadata`, or header-only `extract_chat_streamer_metadata` for large `.chat.json` files) or configured via `captions.credit_enabled`, `captions.credit_text`, `captions.credit_platform`, CLI (`--credit`, `--credit-platform`, `--no-credit`), and MCP (`submit_clip_job`, `render_segment`).
  - Persisted in `{stem}.meta.json` (`credit_text`, `credit_platform`) and formatted as `Credit: <name> (<Platform>)` in Publish Kit `.post.txt`.
- **Website Social Preview & Showcase Credits (`web/`)**:
  - Added OpenGraph/Twitter card metadata and `web/public/social-preview.png` (`1280x640`), plus interactive platform-badged streamer credit links inside `StudioPreviewFrame`.

### Fixed
- **Opening Start-of-Clip Motion Tracking (`reframe.py`)**:
  - Replaced greedy first-frame track locking with offline per-scene opening look-ahead consensus (`_resolve_scene_track_targets`), spatial bridging for unconfirmed (`id=None`) ByteTrack detections, start-of-scene missed-detection backfill, linear mid-scene dropout bridging, clip-boundary scene-cut filtering, and velocity-matched opening lead-in so clips lock onto moving subjects cleanly from frame 0.

## [3.2.0] - 2026-12-06

### Added
- **Clip Polish & Retention (`clip_polish.py`, `sfx.py`)**:
  - `--trim-silence` dead-air jump-cutting with synchronized word and caption timestamp remapping.
  - SubRip (`.srt`) subtitle sidecar export enabled by default (`export_srt=True`, opt out via `--no-srt`), automatically bundled into Publish Kits (`.kit.zip`) and served via MCP `/downloads/`.
  - Optional `--proofread-captions` (`llm_proofread=False` default) LLM proofreading for low-confidence `faster-whisper` words using `QUIK_CLIP_LLM_*`.
  - Procedural DMCA-safe audio stingers (`--sfx`, `--sfx-preset subtle|punchy|none`; `sfx_enabled=False` default) triggered on hook intros and punch-in zooms with zero external assets.
- **Performance & Local Studio UX (`ui_server.py`, `pipeline.py`)**:
  - Thread-safe parallel clip rendering via `--workers 1..4` (`render_workers=1` default).
  - Local Studio Web UI per-clip **Tweak & Re-Render** (`POST /api/rerender`), inline **Audio QA** (`POST /api/inspect-audio`), and v3.2 advanced controls.
- **Audio QA, ASR Hotwords & Logo Protection (`audio_decode.py`, `signals.py`, `reframe.py`)**:
  - `quik-clip inspect-audio` CLI subcommand and `inspect_audio` MCP tool (**12 MCP tools** total) reporting `ffprobe` stream specs, EBU R128 LUFS/true-peak dynamics, Silero VAD speech/silence maps, and low-confidence ASR words.
  - Silero VAD speech ratio scoring and metadata/chat/OCR hotword glossary harvesting (`--hotwords`, `--no-ocr-vocab`).
  - Automatic static streamer logo detection and logo-safe crop framing (`--logo-box`, `--no-logo-protect`).
- **Experimental Mid-Clip Style Switching**:
  - `--mode dynamic` with auto reaction/stunt spike cuts or manual `--layout-cuts` for single-pass PiP ↔ fullscreen facecam cuts, persisted under `layout_segments` in `{stem}.meta.json`.

### Changed
- **Smart Split + Dual Merge**: merged `dual` into `split` (`build_smart_split_filter`: corner facecam top + tracked gameplay bottom, or automatic 50/50 side-by-side dual-cam fallback when no corner cam is found; legacy `--mode dual` alias preserved) with divider-aware `.ass` hook alignment (`35%` vs `50%`).
- **Unlimited Viral Detection + Top-5 Highlighting**: defaulted `max_clips=0` (`min_virality_score=45.0`) so full VODs surface all viral candidates without an artificial cap, automatically highlighting the Top 5 by Virality Score (`highlight_top_k=5`, `highlighted`, `virality_rank`, `badge`, `highlighted_clips`, and gold Studio UI cards).

## [3.0.0]

### Added
- Packaged PyPI & MCP Registry release (`quik-clip-mcp` / `uvx quik-clip-mcp`) with CLI (`quik-clip`), offline dark NLE Local Studio Web UI (`quik-clip ui`), OBS Replay Buffer auto-clipper (`quik-clip watch`), and FastMCP server (`stdio`, `streamable-http`, `sse`) with SQLite WAL job queue and Bearer API-key user isolation.
- Single-pass PNG-masked rounded dual-bezel facecam PiP (`--mode pip` / `--mode greenscreen`), 60 Hz YOLOv11n-ByteTrack PCHIP tracking, HDR10/HLG-to-SDR BT.709 tonemapping, 9:16 platform safe zones (`--safe-zone`), and cosine `sendcmd` audio-peak punch-in zooms (`--punch-zoom`).
- 5 kinetic word-synced `.ass` caption presets (`wordpop`, `hormozi`, `mrbeast`, `minimal`, `neon`), voice-triggered `"Clip It!"` bookmarks, emote-weighted bot-filtered chat spikes, optional LLM story-arc selection, 2-pass linear `-14 LUFS` DMCA-safe ducked audio (`CATALOG.json` + `anoisesrc` fallback), cross-platform `encoder: "auto"` / `device: "auto"` probing, and FCPXML 1.10 + CMX 3600 EDL Publish Kits (`.kit.zip`).
