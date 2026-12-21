"""Universal FastMCP (MCPServer) entrypoint for QuiK-Clip / dropzone_clipper (stdio, Streamable HTTP, SSE)."""

from __future__ import annotations

import argparse
import asyncio
import errno
import hmac
import json
import os
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any
from urllib.parse import urlparse

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from pydantic import Field
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response

from . import mcp_telemetry
from .audio_decode import inspect_audio as decode_inspect_audio
from .campaigns import list_campaigns, load_campaign
from .censor import VALID_CENSOR_MODES
from .config import Config, apply_overrides, config_to_dict, load_config
from .paths import PACKAGE_DIST_NAME, get_cache_root, get_install_mode, get_version
from .pipeline import (
    apply_campaign_to_config,
    check_environment,
    is_url,
    validate_source,
)
from .pipeline import (
    detect_highlights as pipeline_detect_highlights,
)
from .pipeline import (
    render_segment as pipeline_render_segment,
)
from .publish_kit import build_publish_kit
from .queue import JobQueue, _artifact_stem
from .render import CAPTION_PRESETS, SAFE_ZONE_PROFILES
from .signals import find_chat_file

FastMCP = MCPServer
DEFAULT_UI_PORT = 3000
_VALID_MODES = {"blur", "track", "split", "greenscreen", "pip", "dual", "dynamic"}
_VALID_CREDIT_PLATFORMS = {"auto", "youtube", "twitch", "kick", "none"}
_VALID_TRANSPORTS = ("stdio", "streamable-http", "sse")
_DOWNLOAD_MEDIA_TYPES = {
    ".mp4": "video/mp4",
    ".json": "application/json",
    ".jpg": "image/jpeg",
    ".zip": "application/zip",
    ".edl": "text/plain",
    ".fcpxml": "application/xml",
    ".txt": "text/plain; charset=utf-8",
    ".srt": "text/plain; charset=utf-8",
}
_RENDER_SEGMENT_LOCK = threading.Lock()
_VIDEO_EXTS = {".mp4", ".mkv", ".mov", ".webm", ".flv", ".ts", ".m4v"}
_REMOTE_URL_ERROR = "Remote authenticated callers must provide an http(s) URL"
_REMOTE_LOCAL_SCAN_ERROR = "list_recordings is disabled for remote authenticated callers"
_REMOTE_INSPECT_AUDIO_ERROR = "inspect_audio is only available for local files in local mode"
_REMOTE_WATERMARK_PATH_ERROR = "Remote authenticated callers cannot specify render.watermark.path; use a named campaign profile"
_REMOTE_BLOCKED_SECTIONS: frozenset[str] = frozenset({"paths", "queue", "server"})
_REMOTE_ALLOWED_LLM_KEYS: frozenset[str] = frozenset({"enabled", "trim_setup"})
_REMOTE_BLOCKED_KEYS: dict[str, frozenset[str]] = {
    "bg_music": frozenset({"track", "track_dir"}),
    "reframe": frozenset({"det_model", "seg_model"}),
}

_LAYOUT_MODE_CATALOG: tuple[dict[str, Any], ...] = (
    {
        "id": "split",
        "aliases": ["dual"],
        "label": "Smart Split — Default (Auto Blur Fallback)",
        "description": "Default main mode: stationary corner facecam top (35%) + YOLOv11-tracked gameplay bottom (65%), automatically falling back to Cinema Blur when no stationary facecam is confidently detected (pass alias 'dual' to force 50/50 dual-cam).",
        "best_for": "Gaming/reaction VODs with a stationary corner facecam (safely falls back to blur when facecam is absent or uncertain)",
    },
    {
        "id": "blur",
        "label": "Cinema Blur — Main / First Fallback (Full 16:9)",
        "description": "Recommended main mode and automatic first fallback: full 16:9 frame centered sharp over a darkened blurred 9:16 backdrop (zero crop, preserves HUD and full scene).",
        "best_for": "IRL / wide full-HUD moments, esports plays, or any clip without a stationary corner facecam",
    },
    {
        "id": "greenscreen",
        "aliases": ["pip"],
        "label": "Facecam PiP — Gameplay + Facecam",
        "description": "Rounded dual-bezel facecam PiP layered over 60Hz YOLOv11-tracked vertical gameplay; falls back to Cinema Blur if no stationary facecam is found.",
        "best_for": "Gameplay + corner facecam streams where floating PiP is preferred over split-stack",
    },
    {
        "id": "track",
        "label": "Auto-Follow — IRL / Facecam Focus",
        "description": "20 Hz YOLOv11n + ByteTrack fluid-head virtual camera with deadband, challenger hysteresis, and hard-cut resets.",
        "best_for": "IRL VODs or when the facecam/person is the main entertainment (stunts, walking, reactions)",
    },
)

_EXPERIMENTAL_MODE_CATALOG: tuple[dict[str, Any], ...] = (
    {
        "id": "dynamic",
        "label": "Dynamic Cut — Experimental Mid-Clip Cut",
        "experimental": True,
        "description": "Experimental: starts in rounded facecam PiP, cuts to fullscreen facecam on reaction/stunt spikes (or manual layout_cuts), and cuts back to PiP (falls back to Cinema Blur if no stationary facecam is found).",
        "best_for": "Reaction spikes, backflips, chair jumps, mid-clip IRL stunts",
    },
)

_SERVER_INSTRUCTIONS = (
    "QuiK-Clip (dropzone_clipper) turns 16:9 videos/livestreams into 9:16 vertical short-form clips "
    "(1080x1920, YOLOv11 tracking/cutout, faster-whisper karaoke captions, DMCA-safe ducked BG audio, NVENC).\n"
    "Workflow: 1) Call get_version and check_health to verify package version and GPU/FFmpeg readiness. "
    "2) Call list_styles or get_config (or read quikclip://guide and quikclip://config) to inspect modes and defaults. "
    "3) Optionally call list_recordings (local stdio only) to discover recent OBS/local captures. "
    "4) Call detect_highlights to preview ranked [start, end] windows without rendering, or submit_clip_job to queue "
    "async multi-clip rendering, then poll get_job_status(job_id) every poll_after_sec until terminal "
    "('completed', 'partial', 'failed', 'cancelled', 'interrupted'). Call cancel_job(job_id) to abort an active job. "
    "For a single known window, call render_segment directly. Pass export_kits=true to emit cover.jpg, post.txt, and .kit.zip.\n"
    "Layout modes: split (default main mode; corner facecam + tracked gameplay with auto blur fallback; alias dual forces 50/50 dual-cam), blur (main mode & first fallback; full 16:9 over blurred 9:16), greenscreen (alias pip; falls back to blur), track, dynamic (experimental mid-clip cut; falls back to blur).\n"
    "DMCA-safe BG audio presets (auto-fallback to FFmpeg anoisesrc when assets/music/ is empty): "
    "chill_ukulele (default), cozy_lofi, ambient_brown, ambient_rain, comedy_gaming, dreamy_ambient.\n"
    "Source & auth rules: local stdio callers may pass http(s) URLs or existing absolute local paths; "
    "authenticated remote HTTP callers must pass http(s) URLs only (local host paths and list_recordings are rejected) "
    "and their user_id and jobs are strictly scoped to their Bearer token.\n"
    "Tool failures always return {\"error\": \"...\"}."
)

_READ_ONLY_LOCAL = ToolAnnotations(
    read_only_hint=True,
    destructive_hint=False,
    idempotent_hint=True,
    open_world_hint=False,
)
_READ_ONLY_OPEN = ToolAnnotations(
    read_only_hint=True,
    destructive_hint=False,
    idempotent_hint=True,
    open_world_hint=True,
)
_WRITE_OPEN = ToolAnnotations(
    read_only_hint=False,
    destructive_hint=False,
    idempotent_hint=False,
    open_world_hint=True,
)
_WRITE_CANCEL = ToolAnnotations(
    read_only_hint=False,
    destructive_hint=True,
    idempotent_hint=True,
    open_world_hint=False,
)


def _verify_api_key(token: str, api_keys: dict[str, dict[str, str]]) -> dict[str, str] | None:
    """Constant-time API key lookup via hmac.compare_digest."""
    if not token or not api_keys:
        return None
    matched: dict[str, str] | None = None
    for candidate, meta in api_keys.items():
        if hmac.compare_digest(token, candidate):
            matched = meta
    return matched


class ApiKeyTokenVerifier(TokenVerifier):
    """Bearer API-key verifier mapping tokens to bound user_id claims."""

    def __init__(self, api_keys: dict[str, dict[str, str]]) -> None:
        self._api_keys = api_keys

    async def verify_token(self, token: str) -> AccessToken | None:
        entry = _verify_api_key(token, self._api_keys)
        if entry is None:
            return None
        user_id = str(entry.get("user_id", "default"))
        return AccessToken(
            token=token,
            client_id=user_id,
            scopes=["clip"],
            claims={"user_id": user_id},
        )


def _redacted_config_dict(config: Config) -> dict[str, Any]:
    cfg_dict = config_to_dict(config)
    srv = cfg_dict.get("server")
    if isinstance(srv, dict):
        raw_keys = srv.pop("api_keys", {})
        srv["auth_enabled"] = bool(raw_keys)
        srv["api_key_count"] = len(raw_keys)
    return cfg_dict


def _token_user_id(tok: AccessToken) -> str:
    claims = tok.claims or {}
    return str(claims.get("user_id") or tok.client_id or "")


def _is_http_url(source: str) -> bool:
    s = (source or "").strip()
    if not is_url(s):
        return False
    parsed = urlparse(s)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def _resolve_valid_mode(mode: str | None, default_mode: str) -> tuple[str | None, str | None]:
    raw = mode if mode is not None else default_mode
    clean = raw.strip().lower() if isinstance(raw, str) else ""
    if clean not in _VALID_MODES:
        return None, f"Invalid mode '{raw}'. Must be one of {sorted(_VALID_MODES)}"
    return ("greenscreen" if clean == "pip" else clean), None


def _merge_caption_style(
    overrides: dict[str, Any] | None,
    caption_style: str,
) -> tuple[dict[str, Any] | None, str | None]:
    clean = (caption_style or "").strip().lower()
    if not clean:
        return overrides, None
    if clean not in CAPTION_PRESETS:
        return None, f"Invalid caption_style '{caption_style}'. Must be one of {sorted(CAPTION_PRESETS)}"
    merged: dict[str, Any] = dict(overrides) if isinstance(overrides, dict) else {}
    cap_ov = dict(merged.get("captions") or {}) if isinstance(merged.get("captions"), dict) else {}
    cap_ov["preset"] = clean
    merged["captions"] = cap_ov
    return merged, None


def _check_remote_overrides(
    overrides: dict[str, Any] | None,
    *,
    is_remote: bool,
) -> dict[str, Any] | None:
    """Reject SSRF, secret-exfiltration, and local-path overrides from remote authenticated callers."""
    if not is_remote or overrides is None:
        return overrides
    if not isinstance(overrides, dict):
        raise ValueError("overrides must be a JSON object")

    for section in sorted(_REMOTE_BLOCKED_SECTIONS):
        if section in overrides and overrides[section] is not None:
            raise ValueError(f"Remote authenticated callers cannot override '{section}' configuration")

    if "llm" in overrides and overrides["llm"] is not None:
        llm_ov = overrides["llm"]
        if not isinstance(llm_ov, dict):
            raise ValueError("Invalid overrides.llm: must be a JSON object")
        for key, val in llm_ov.items():
            if key not in _REMOTE_ALLOWED_LLM_KEYS:
                raise ValueError(f"Remote authenticated callers cannot override 'llm.{key}'")
            if not isinstance(val, bool):
                raise ValueError(f"Remote authenticated callers may only set boolean 'llm.{key}'")

    for section, blocked_keys in _REMOTE_BLOCKED_KEYS.items():
        sec_val = overrides.get(section)
        if isinstance(sec_val, dict):
            for key in sorted(blocked_keys):
                if key in sec_val:
                    raise ValueError(f"Remote authenticated callers cannot override '{section}.{key}'")

    ren = overrides.get("render")
    if isinstance(ren, dict):
        wm = ren.get("watermark")
        if isinstance(wm, dict) and "path" in wm:
            raise ValueError(_REMOTE_WATERMARK_PATH_ERROR)

    return overrides


def _merge_style_and_zoom(
    overrides: dict[str, Any] | None,
    caption_style: str = "",
    safe_zone: str = "",
    punch_zoom: bool | None = None,
    credit_text: str = "",
    credit_platform: str = "auto",
    no_credit: bool = False,
    censor: bool | None = None,
    censor_audio: str = "",
) -> tuple[dict[str, Any] | None, str | None]:
    eff, err = _merge_caption_style(overrides, caption_style)
    if err is not None:
        return None, err

    clean_sz = (safe_zone or "").strip().lower()
    if clean_sz:
        if clean_sz not in SAFE_ZONE_PROFILES:
            return None, f"Invalid safe_zone '{safe_zone}'. Must be one of {sorted(SAFE_ZONE_PROFILES)}"
        merged: dict[str, Any] = dict(eff) if isinstance(eff, dict) else {}
        cap_ov = dict(merged.get("captions") or {}) if isinstance(merged.get("captions"), dict) else {}
        cap_ov["safe_zone"] = clean_sz
        merged["captions"] = cap_ov
        eff = merged

    if punch_zoom is not None:
        merged = dict(eff) if isinstance(eff, dict) else {}
        ref_ov = dict(merged.get("reframe") or {}) if isinstance(merged.get("reframe"), dict) else {}
        ref_ov["punch_zoom"] = bool(punch_zoom)
        merged["reframe"] = ref_ov
        eff = merged

    clean_cp = (credit_platform or "auto").strip().lower()
    if clean_cp not in _VALID_CREDIT_PLATFORMS:
        return (
            None,
            f"Invalid credit_platform '{credit_platform}'. Must be one of {sorted(_VALID_CREDIT_PLATFORMS)}",
        )
    clean_ct = (credit_text or "").strip()
    if no_credit or clean_ct or clean_cp != "auto":
        merged = dict(eff) if isinstance(eff, dict) else {}
        cap_ov = dict(merged.get("captions") or {}) if isinstance(merged.get("captions"), dict) else {}
        if no_credit:
            cap_ov["credit_enabled"] = False
        else:
            if clean_ct:
                cap_ov["credit_text"] = clean_ct
                cap_ov["credit_enabled"] = True
            if clean_cp != "auto":
                cap_ov["credit_platform"] = clean_cp
        merged["captions"] = cap_ov
        eff = merged

    clean_ca = (censor_audio or "").strip().lower()
    if clean_ca and clean_ca not in VALID_CENSOR_MODES:
        return None, f"Invalid censor_audio '{censor_audio}'. Must be one of {list(VALID_CENSOR_MODES)}"
    if censor is not None or clean_ca:
        merged = dict(eff) if isinstance(eff, dict) else {}
        cen_ov = dict(merged.get("censor") or {}) if isinstance(merged.get("censor"), dict) else {}
        if clean_ca:
            cen_ov["audio_mode"] = clean_ca
            if clean_ca in ("mute", "bleep") and censor is None:
                cen_ov["enabled"] = True
        if censor is not None:
            cen_ov["enabled"] = bool(censor)
        merged["censor"] = cen_ov
        eff = merged

    return eff, None


def _build_operator_guide(config: Config) -> str:
    preset_lines = []
    for name, preset in config.bg_music.presets.items():
        note = f" — {preset.notes}" if preset.notes else ""
        preset_lines.append(f"- `{name}` (vol={preset.base_volume}, ambient={preset.ambient_type}){note}")
    presets_block = "\n".join(preset_lines)
    caption_list = ", ".join(f"`{name}`" for name in CAPTION_PRESETS)
    return (
        "# QuiK-Clip (Dropzone Stream Clipper) — Operator Guide\n\n"
        f"Version: `{get_version()}` (`{PACKAGE_DIST_NAME}`, mode=`{get_install_mode()}`)\n\n"
        "Turns 16:9 videos and livestreams into 9:16 vertical short-form clips with YOLOv11 tracking/facecam PiP, "
        "faster-whisper karaoke captions, DMCA-safe ducked background audio, and multi-GPU auto-detected hardware encoding "
        "(NVENC, VideoToolbox, AMF, QSV, VAAPI, or libx264 fallback).\n\n"
        "## Recommended Workflow\n"
        "1. `get_version()` & `check_health()` — verify installed package version, multi-GPU auto-detect summary, FFmpeg, yt-dlp, and cache readiness.\n"
        "2. `list_styles()` & `get_config()` (or read `quikclip://config`) — inspect layout modes, caption presets, BG presets, and active defaults.\n"
        "3. `list_recordings(directory?, limit?, since_hours?)` — discover local OBS/capture files sorted newest-first (local stdio only).\n"
        "4. `detect_highlights(source, overrides?)` — preview ranked `[start, end]` windows without rendering.\n"
        "5. `submit_clip_job(source, ..., caption_style?, export_kits?)` — enqueue async multi-clip rendering, "
        "then poll `get_job_status(job_id, export_kits?)` every `poll_after_sec` until `status` is terminal "
        "(`completed`, `partial`, `failed`, `cancelled`, `interrupted`). Use `cancel_job(job_id)` to stop an active job safely.\n"
        "6. `render_segment(source, start, end, ..., caption_style?, export_kits?)` — synchronously render one exact `[start, end]` clip.\n"
        "7. `inspect_audio(source, start?, duration?, transcribe?, low_conf_threshold?)` — decode local clip stream metadata, LUFS/true-peak loudness, Silero VAD speech map, and low-confidence ASR words for QA (local stdio only).\n"
        "8. `list_jobs(user_id?, limit?)` — inspect recent clip jobs.\n\n"
        "## Layout Modes (`mode`)\n"
        "- `split` (default main mode; alias `dual`): stationary corner facecam top + YOLOv11-tracked gameplay bottom; automatically falls back to `blur` when no stationary facecam is confidently detected (pass `dual` to force 50/50 side-by-side dual-cam).\n"
        "- `blur` (main mode & first fallback): centered full 16:9 frame over a darkened blurred 9:16 background (zero crop; automatic first fallback whenever facecam detection is absent or uncertain).\n"
        "- `greenscreen` (alias `pip`): rounded dual-bezel facecam PiP layered over 60Hz YOLOv11-tracked vertical gameplay (falls back to `blur` if no stationary facecam is found).\n"
        "- `track`: YOLOv11 + ByteTrack pan/crop for IRL VODs or when the facecam/person is the main entertainment.\n"
        "- `dynamic` *(experimental)*: starts in `pip`, cuts to fullscreen facecam on reaction/stunt spikes (or manual `layout_cuts`), cuts back to `pip` (falls back to `blur` if no stationary facecam is found).\n\n"
        "## Caption Style Presets (`caption_style` / `captions.preset`)\n"
        f"Available presets: {caption_list} (default: `{config.captions.preset}`).\n\n"
        "## DMCA-Safe BG Audio Presets (`bg_music.preset`)\n"
        f"{presets_block}\n"
        "When `assets/music/` has no matching track, FFmpeg `anoisesrc` synthesizes low-volume ambient noise automatically.\n\n"
        "## Publish Kits (`export_kits=true`)\n"
        "Generates `{stem}.cover.jpg`, `{stem}.post.txt` (caption + 3–4 hashtags), `{stem}.edl` (CMX 3600), "
        "`{stem}.fcpxml` (FCPXML 1.10 for DaVinci Resolve / Final Cut Pro / Premiere Pro), and `{stem}.kit.zip` bundling clip, cover, timelines, metadata, and subtitles.\n\n"
        "## Per-Call `overrides` Examples\n"
        "`overrides` deep-merges into the active `config.json` for a single call:\n"
        "```json\n"
        "{\"bg_music\": {\"preset\": \"cozy_lofi\"}, \"captions\": {\"preset\": \"hormozi\", \"export_srt\": true, \"llm_proofread\": false}, "
        "\"detection\": {\"max_clips\": 3}, \"render\": {\"fps\": 60, \"render_workers\": 2, \"trim_silence\": true, \"sfx_enabled\": true, \"sfx_preset\": \"subtle\"}}\n"
        "```\n"
        "v3.2 overrides: `render.trim_silence`, `render.sfx_enabled`, `render.sfx_preset` (`subtle`/`punchy`/`none`), `render.render_workers` (`1..4`), `captions.export_srt`, `captions.llm_proofread`.\n"
        "Disable background music/ambient fallback for a call: `{\"bg_music\": {\"enabled\": false}}`.\n\n"
        "## Environment Variables (`QUIK_CLIP_*`)\n"
        "- Server/config: `QUIK_CLIP_CONFIG`, `QUIK_CLIP_TRANSPORT`, `QUIK_CLIP_HOST`, `QUIK_CLIP_PORT`, `QUIK_CLIP_MCP_PATH`, `QUIK_CLIP_PUBLIC_BASE_URL`, `QUIK_CLIP_API_KEYS_JSON`.\n"
        "- Optional OpenAI-compatible LLM highlight & hook selection: `QUIK_CLIP_LLM_BASE_URL`, `QUIK_CLIP_LLM_MODEL`, `QUIK_CLIP_LLM_API_KEY`.\n\n"
        "## Auth, Remote URLs & Output Fields\n"
        "- **Local (`stdio`)**: `source` may be an `http(s)` URL or an existing absolute local file path.\n"
        "- **Remote (Bearer token over HTTP)**: `source` MUST be an `http(s)` URL (local host paths and `list_recordings` are rejected). "
        "`user_id`, `list_jobs`, `get_job_status`, and `cancel_job` are strictly scoped to the caller's Bearer token.\n"
        "- **Outputs**: clip objects include `clip`, `download_url`, `meta`, `srt`, `srt_download_url`, `music_credit`, `start`, `end`, `hook`, `mode`, "
        "`highlighted`, `virality_rank`, `badge` (plus `layout_segments` in `.meta.json` when using `mode=\"dynamic\"`), "
        "and when `export_kits=true`: `cover`, `cover_download_url`, `post_text`, `edl`, `fcpxml`, `kit_path`, `kit_download_url`.\n"
        "- **Unlimited Viral Detection & Top-5 Highlighting**: defaults to `max_clips=0` (unlimited non-overlapping viral clips per VOD "
        "meeting `min_virality_score=45.0`; set `max_clips > 0` to cap) and ranks/highlights the Top 5 clips by 0–100 Virality Score "
        "(`highlight_top_k=5`) via `highlighted=true`, `virality_rank`, `badge`, and the top-level `highlighted_clips` list.\n\n"
        "## Error Contract\n"
        "All tools return structured dicts and never raise raw errors to the caller: failures return `{\"error\": \"...\"}`.\n"
    )


def _attach_download_urls(payload: dict[str, Any], public_base_url: str) -> dict[str, Any]:
    base = (public_base_url or "").strip().rstrip("/")
    if not base or not isinstance(payload, dict):
        return payload

    def _enrich_clip(item: dict[str, Any]) -> None:
        mp4_path = item.get("clip") or item.get("mp4")
        if isinstance(mp4_path, str) and mp4_path:
            item["download_url"] = f"{base}/downloads/{Path(mp4_path).name}"
        cover_path = item.get("cover")
        if isinstance(cover_path, str) and cover_path:
            item["cover_download_url"] = f"{base}/downloads/{Path(cover_path).name}"
        kit_path = item.get("kit_path")
        if isinstance(kit_path, str) and kit_path:
            item["kit_download_url"] = f"{base}/downloads/{Path(kit_path).name}"
        edl_path = item.get("edl") or item.get("edl_path")
        if isinstance(edl_path, str) and edl_path:
            item["edl_download_url"] = f"{base}/downloads/{Path(edl_path).name}"
        fcpxml_path = item.get("fcpxml") or item.get("fcpxml_path")
        if isinstance(fcpxml_path, str) and fcpxml_path:
            item["fcpxml_download_url"] = f"{base}/downloads/{Path(fcpxml_path).name}"
        post_path = item.get("post_file")
        if isinstance(post_path, str) and post_path:
            item["post_text_download_url"] = f"{base}/downloads/{Path(post_path).name}"
        srt_path = item.get("srt")
        if isinstance(srt_path, str) and srt_path:
            item["srt_download_url"] = f"{base}/downloads/{Path(srt_path).name}"

    _enrich_clip(payload)
    res = payload.get("result")
    if isinstance(res, dict):
        for list_key in ("clips", "highlighted_clips"):
            items = res.get(list_key)
            if isinstance(items, list):
                for clip_item in items:
                    if isinstance(clip_item, dict):
                        _enrich_clip(clip_item)
    return payload


def _scan_recordings(directory: Path, limit: int, since_hours: float | None) -> dict[str, Any]:
    if not directory.exists():
        return {"ok": True, "directory": str(directory), "recordings": []}
    if not directory.is_dir():
        return {"error": f"Not a directory: {directory}"}

    lim = max(1, min(100, int(limit)))
    cutoff = (time.time() - float(since_hours) * 3600.0) if since_hours is not None else None
    found: list[tuple[float, Path]] = []
    for entry in directory.iterdir():
        if not entry.is_file():
            continue
        if entry.suffix.lower() not in _VIDEO_EXTS:
            continue
        try:
            st = entry.stat()
        except OSError:
            continue
        if cutoff is not None and st.st_mtime < cutoff:
            continue
        found.append((st.st_mtime, entry))

    found.sort(key=lambda item: item[0], reverse=True)
    recordings: list[dict[str, Any]] = []
    for mtime, path in found[:lim]:
        try:
            size_mb = round(path.stat().st_size / (1024 * 1024), 2)
        except OSError:
            size_mb = 0.0
        recordings.append(
            {
                "path": str(path.resolve()),
                "name": path.name,
                "size_mb": size_mb,
                "modified_at": datetime.fromtimestamp(mtime, tz=UTC).isoformat(),
                "has_chat": find_chat_file(path) is not None,
            }
        )
    return {"ok": True, "directory": str(directory.resolve()), "recordings": recordings}


def _build_transport_security(config: Config) -> TransportSecuritySettings | None:
    hosts = list(config.server.allowed_hosts)
    origins = list(config.server.allowed_origins)
    pub = config.server.public_base_url.strip()
    if pub:
        parsed = urlparse(pub)
        if parsed.netloc and parsed.netloc not in hosts:
            if not hosts:
                hosts.extend([f"{config.server.host}:{config.server.port}", "127.0.0.1:*", "localhost:*"])
            hosts.append(parsed.netloc)
    if not hosts and not origins:
        return None
    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=hosts,
        allowed_origins=origins,
    )


def build_server(
    config: Config,
    queue: JobQueue | None = None,
    *,
    dashboard_url: str | None = None,
) -> MCPServer:
    """Construct and register all MCP tools, resources, prompts, and HTTP routes on a fresh MCPServer instance."""
    api_keys = config.server.api_keys
    verifier = ApiKeyTokenVerifier(api_keys) if api_keys else None
    auth_settings: AuthSettings | None = None
    if verifier is not None:
        base_url = (
            config.server.public_base_url.strip().rstrip("/")
            or f"http://{config.server.host}:{config.server.port}"
        )
        auth_settings = AuthSettings(
            issuer_url=base_url,
            resource_server_url=base_url,
            required_scopes=["clip"],
            validate_token_resource=False,
        )

    server = FastMCP(
        name="quik-clip",
        instructions=_SERVER_INSTRUCTIONS,
        token_verifier=verifier,
        auth=auth_settings,
    )
    job_queue = queue or JobQueue(config)
    segment_owners: dict[str, set[str]] = {}
    segment_owners_lock = threading.Lock()

    def _touch_mcp(tool_name: str) -> None:
        try:
            mcp_telemetry.record_mcp_activity(
                job_queue.db_path,
                pid=os.getpid(),
                tool_name=tool_name,
            )
        except Exception:  # noqa: BLE001
            pass

    def _record_segment_owner(user_id: str, result: dict[str, Any]) -> None:
        if not user_id or not isinstance(result, dict):
            return
        keys = ("clip", "mp4", "meta", "srt", "cover", "kit_path", "edl", "edl_path", "fcpxml", "fcpxml_path", "post_file")
        with segment_owners_lock:
            for k in keys:
                val = result.get(k)
                if isinstance(val, str) and val:
                    stem = _artifact_stem(Path(val).name)
                    segment_owners.setdefault(stem, set()).add(user_id)

    def _lookup_segment_owners(filename: str) -> set[str]:
        stem = _artifact_stem(Path(filename).name)
        with segment_owners_lock:
            return set(segment_owners.get(stem, set()))

    @server.custom_route("/health", methods=["GET"])
    async def http_health(_request: Request) -> Response:
        return JSONResponse({"ok": True, "service": "dropzone-clipper"})

    @server.custom_route("/downloads/{filename}", methods=["GET"])
    async def http_download(request: Request) -> Response:
        caller_user_id: str | None = None
        if api_keys:
            auth_hdr = request.headers.get("authorization", "")
            token = ""
            if auth_hdr.lower().startswith("bearer "):
                token = auth_hdr[7:].strip()
            else:
                token = request.query_params.get("token", "").strip()
            key_meta = _verify_api_key(token, api_keys)
            if key_meta is None:
                return JSONResponse({"error": "Unauthorized"}, status_code=401)
            caller_user_id = str(key_meta.get("user_id", "default"))

        filename = request.path_params.get("filename", "")
        if not filename or "/" in filename or "\\" in filename or ".." in filename:
            return JSONResponse({"error": "Invalid filename"}, status_code=400)

        out_dir = config.resolve_path(config.paths.output_dir).resolve()
        target = (out_dir / filename).resolve()
        if not target.is_relative_to(out_dir):
            return JSONResponse({"error": "Invalid path"}, status_code=400)

        ext = target.suffix.lower()
        media_type = _DOWNLOAD_MEDIA_TYPES.get(ext)
        if media_type is None or (ext == ".txt" and not target.name.lower().endswith(".post.txt")):
            return JSONResponse({"error": "Unsupported file type"}, status_code=400)
        if not target.is_file():
            return JSONResponse({"error": "File not found"}, status_code=404)

        if caller_user_id is not None:
            owners = await asyncio.to_thread(job_queue.find_artifact_owners, target.name)
            owners |= _lookup_segment_owners(target.name)
            if owners and caller_user_id not in owners:
                return JSONResponse({"error": "Forbidden"}, status_code=403)

        return FileResponse(target, media_type=media_type, filename=target.name)

    # Resources (canonical quikclip:// + backwards-compatible dropzone://)
    @server.resource(
        "quikclip://guide",
        name="quikclip_operator_guide",
        title="QuiK-Clip Operator Guide",
        description="Cold-start guide covering QuiK-Clip workflow, 4 layout modes (+ experimental dynamic), 6 DMCA-safe BG presets, Publish Kits, and error contract.",
        mime_type="text/markdown",
    )
    def resource_quikclip_guide() -> str:
        return _build_operator_guide(config)

    @server.resource(
        "quikclip://config",
        name="quikclip_active_config",
        title="QuiK-Clip Active Config (Redacted)",
        description="Live 9-section QuiK-Clip config JSON with server API keys redacted.",
        mime_type="application/json",
    )
    def resource_quikclip_config() -> str:
        return json.dumps(_redacted_config_dict(config), indent=2)

    @server.resource(
        "dropzone://guide",
        name="operator_guide",
        title="Dropzone Stream Clipper Operator Guide",
        description="Backwards-compatible alias for quikclip://guide.",
        mime_type="text/markdown",
    )
    def resource_guide() -> str:
        return _build_operator_guide(config)

    @server.resource(
        "dropzone://config",
        name="active_config",
        title="Active Pipeline Config (Redacted)",
        description="Backwards-compatible alias for quikclip://config.",
        mime_type="application/json",
    )
    def resource_config() -> str:
        return json.dumps(_redacted_config_dict(config), indent=2)

    # Prompts (reusable agent recipes)
    @server.prompt(
        name="clip_gaming_vod",
        description="Clip a 16:9 gaming/livestream VOD or URL into 9:16 vertical shorts with Publish Kits.",
    )
    def prompt_clip_gaming_vod(
        source: str,
        mode: str = "split",
        max_clips: int = 5,
        bg_preset: str = "chill_ukulele",
    ) -> str:
        return (
            f"Use QuiK-Clip to turn `{source}` into vertical 9:16 shorts:\n"
            f"1. Call `get_version()` and `check_health()` to confirm GPU/NVENC and tool readiness.\n"
            f"2. Call `submit_clip_job(source=\"{source}\", mode=\"{mode}\", max_clips={max_clips}, "
            f"export_kits=true, overrides={{\"bg_music\": {{\"preset\": \"{bg_preset}\"}}}})`.\n"
            f"3. Poll `get_job_status(job_id=...)` every `poll_after_sec` seconds, reporting `stage`, `progress`, and `eta_sec`.\n"
            f"4. Once terminal (`completed` or `partial`), deliver each clip's `clip`, `cover`, `kit_path`, and one combined description + hashtags block (3-4 hashtags max)."
        )

    @server.prompt(
        name="clip_chat_spikes",
        description="Fast-path clip a Twitch/YouTube VOD using chat-spike density without full-VOD scan.",
    )
    def prompt_clip_chat_spikes(
        source: str,
        mode: str = "split",
        max_clips: int = 5,
    ) -> str:
        return (
            f"Use QuiK-Clip to extract top hype moments from `{source}`:\n"
            f"1. Call `detect_highlights(source=\"{source}\")` to preview ranked highlight windows and chat/audio peaks.\n"
            f"2. Pick the strongest moments or submit `submit_clip_job(source=\"{source}\", mode=\"{mode}\", max_clips={max_clips}, export_kits=true)`.\n"
            f"3. Poll `get_job_status` until terminal and return clip paths, covers, and publish copy."
        )

    @server.prompt(
        name="batch_clip_folder",
        description="Scan a local OBS/recordings folder and sequentially clip recent captures into Publish Kits.",
    )
    def prompt_batch_clip_folder(
        directory: str = "",
        mode: str = "split",
        max_clips: int = 3,
    ) -> str:
        dir_arg = f'directory="{directory}", ' if directory else ""
        return (
            "Batch-clip recent local recordings one at a time (never in parallel):\n"
            f"1. Call `list_recordings({dir_arg}limit=20)` and confirm the shortlist with the user.\n"
            f"2. For each approved file, call `submit_clip_job(source=..., mode=\"{mode}\", max_clips={max_clips}, export_kits=true)` "
            "and poll `get_job_status` until terminal before moving to the next file.\n"
            "3. Summarize results in a table (source, job_id, status, clip/kit paths) and list any failed files separately."
        )

    # Tools
    @server.tool(name="get_version", annotations=_READ_ONLY_LOCAL)
    async def get_version_info() -> dict[str, Any]:
        """Return the installed QuiK-Clip package version, install mode ('repo' or 'package'), and data/cache roots."""
        _touch_mcp("get_version")
        try:
            return {
                "ok": True,
                "name": PACKAGE_DIST_NAME,
                "version": get_version(),
                "install_mode": get_install_mode(),
                "data_root": str(config.root_dir),
                "cache_root": str(get_cache_root()),
            }
        except Exception as exc:  # noqa: BLE001
            return {"error": str(exc)}

    @server.tool(annotations=_READ_ONLY_LOCAL)
    async def check_health() -> dict[str, Any]:
        """Verify CUDA GPU, PyTorch, FFmpeg, yt-dlp, faster-whisper, model cache, and pipeline tool readiness."""
        _touch_mcp("check_health")
        try:
            res = await asyncio.to_thread(check_environment, config)
            if dashboard_url and isinstance(res, dict):
                res = dict(res)
                res["dashboard_url"] = dashboard_url
            return res
        except Exception as exc:  # noqa: BLE001
            return {"error": str(exc)}

    @server.tool(annotations=_READ_ONLY_LOCAL)
    async def get_config() -> dict[str, Any]:
        """Return the active 9-section pipeline config (detection, asr, captions, reframe, bg_music, render, queue, paths, server) with API keys redacted."""
        _touch_mcp("get_config")
        try:
            return {"ok": True, "config": _redacted_config_dict(config)}
        except Exception as exc:  # noqa: BLE001
            return {"error": str(exc)}

    @server.tool(annotations=_READ_ONLY_LOCAL)
    async def list_styles() -> dict[str, Any]:
        """List the 4 vertical 9:16 layout modes (with aliases pip/dual, plus experimental dynamic mode), 5 caption style presets, and 6 DMCA-safe background audio presets with active defaults."""
        _touch_mcp("list_styles")
        try:
            presets = [
                {
                    "id": name,
                    "mood_dir": p.mood_dir,
                    "base_volume": p.base_volume,
                    "ambient_type": p.ambient_type,
                    "ducking_ratio": p.ducking_ratio,
                    "notes": p.notes,
                }
                for name, p in config.bg_music.presets.items()
            ]
            modes = [
                ({**m, "aliases": list(m["aliases"])} if "aliases" in m else dict(m))
                for m in _LAYOUT_MODE_CATALOG
            ]
            experimental_modes = [dict(m) for m in _EXPERIMENTAL_MODE_CATALOG]
            caption_presets = [
                {
                    "id": name,
                    "font_size": p["font_size"],
                    "primary_color": p["primary_color"],
                    "secondary_color": p["secondary_color"],
                    "outline": p["outline"],
                    "max_words": p["max_words"],
                    "uppercase": p["uppercase"],
                }
                for name, p in CAPTION_PRESETS.items()
            ]
            is_remote = get_access_token() is not None
            campaigns = list_campaigns(config.root_dir)
            if is_remote:
                campaigns = [
                    {k: v for k, v in entry.items() if k != "source_path"}
                    for entry in campaigns
                ]
            return {
                "ok": True,
                "default_mode": config.reframe.default_mode,
                "modes": modes,
                "experimental_modes": experimental_modes,
                "default_caption_preset": config.captions.preset,
                "caption_presets": caption_presets,
                "default_safe_zone": config.captions.safe_zone,
                "safe_zones": list(SAFE_ZONE_PROFILES.keys()),
                "default_bg_preset": config.bg_music.preset,
                "bg_presets": presets,
                "campaigns": campaigns,
            }
        except Exception as exc:  # noqa: BLE001
            return {"error": str(exc)}

    @server.tool(annotations=_READ_ONLY_LOCAL)
    async def list_recordings(
        directory: Annotated[
            str,
            Field(description="Optional absolute local directory to scan (defaults to configured input_dir)."),
        ] = "",
        limit: Annotated[
            int,
            Field(description="Maximum number of video files to return sorted newest-first (clamped to 1..100, default 20)."),
        ] = 20,
        since_hours: Annotated[
            float | None,
            Field(description="Optional filter returning only recordings modified within the last N hours."),
        ] = None,
    ) -> dict[str, Any]:
        """Scan a local OBS/recording folder newest-first (local stdio only; disabled for remote authenticated callers)."""
        _touch_mcp("list_recordings")
        try:
            if get_access_token() is not None:
                return {"error": _REMOTE_LOCAL_SCAN_ERROR}
            target_dir = (
                Path(directory).expanduser().resolve()
                if directory and directory.strip()
                else config.resolve_path(config.paths.input_dir)
            )
            return await asyncio.to_thread(_scan_recordings, target_dir, limit, since_hours)
        except Exception as exc:  # noqa: BLE001
            return {"error": str(exc)}

    @server.tool(annotations=_WRITE_OPEN)
    async def submit_clip_job(
        source: Annotated[
            str,
            Field(
                description=(
                    "Video or livestream URL (http/https) or existing absolute local file path. "
                    "Authenticated remote HTTP callers must provide an http(s) URL."
                )
            ),
        ],
        user_id: Annotated[
            str,
            Field(description="User identifier for job ownership/filtering (overridden by Bearer token when authenticated)."),
        ] = "default",
        mode: Annotated[
            str | None,
            Field(
                description=(
                    "9:16 layout mode: 'split' (default main mode; corner facecam + tracked gameplay with auto blur fallback; "
                    "alias 'dual' forces 50/50 dual-cam), 'blur' (main mode & first fallback; full 16:9 over blurred backdrop), "
                    "'greenscreen' (alias 'pip'), 'track', or 'dynamic' (experimental mid-clip cut). "
                    "Omit to use config.reframe.default_mode."
                )
            ),
        ] = None,
        max_clips: Annotated[
            int | None,
            Field(
                description=(
                    "Maximum number of non-overlapping highlight clips to render "
                    "(0 = unlimited viral moments; defaults to config.detection.max_clips)."
                )
            ),
        ] = None,
        caption_style: Annotated[
            str,
            Field(
                description="Optional caption style preset: 'wordpop', 'hormozi', 'mrbeast', 'minimal', or 'neon'."
            ),
        ] = "",
        safe_zone: Annotated[
            str,
            Field(
                description="Optional 9:16 platform safe-zone profile: 'universal', 'tiktok', 'shorts', 'reels', or 'none'."
            ),
        ] = "",
        punch_zoom: Annotated[
            bool | None,
            Field(
                description="Optional toggle for dynamic audio-peak punch-in zooms via single-pass FFmpeg sendcmd."
            ),
        ] = None,
        overrides: Annotated[
            dict[str, Any] | None,
            Field(
                description=(
                    "Optional nested dict deep-merged into config.json for this job, e.g. "
                    "{'bg_music': {'preset': 'cozy_lofi'}, 'render': {'fps': 60, 'render_workers': 2, "
                    "'trim_silence': true, 'sfx_enabled': true, 'sfx_preset': 'subtle'}, "
                    "'captions': {'export_srt': true, 'llm_proofread': false}}."
                )
            ),
        ] = None,
        export_kits: Annotated[
            bool | None,
            Field(
                description=(
                    "When true, generate cover.jpg, post.txt, and .kit.zip Publish Kits for each rendered clip. "
                    "Pass false to explicitly disable even if a campaign sets export_kits=true; omit to inherit campaign default."
                )
            ),
        ] = None,
        fresh: Annotated[
            bool,
            Field(description="When true, bypass cached pipeline_stamp/signal artifacts and re-analyze from scratch."),
        ] = False,
        credit_text: Annotated[
            str,
            Field(description="Optional streamer credit badge override (e.g. 'IShowSpeed'). Leave empty to auto-detect from VOD metadata."),
        ] = "",
        credit_platform: Annotated[
            str,
            Field(description="Streamer credit platform icon: 'auto' (default), 'youtube', 'twitch', 'kick', or 'none'."),
        ] = "auto",
        no_credit: Annotated[
            bool,
            Field(description="When true, disable the in-clip streamer credit badge."),
        ] = False,
        chat_only: Annotated[
            bool,
            Field(
                description=(
                    "When true, force the zero-full-download chat-burst fast-path (e.g. Twitch chat JSON) "
                    "instead of downloading and transcribing the entire VOD."
                )
            ),
        ] = False,
        campaign: Annotated[
            str,
            Field(description="Optional reusable campaign/bounty profile name (local callers may also pass a file path)."),
        ] = "",
        censor: Annotated[
            bool | None,
            Field(description="Optional toggle to enable profanity censoring on captions, hooks, and audio."),
        ] = None,
        censor_audio: Annotated[
            str,
            Field(description="Optional audio censor mode: 'none', 'mute', or 'bleep'."),
        ] = "",
    ) -> dict[str, Any]:
        """Enqueue an async multi-clip vertical render job (supports v3.2 overrides like render.trim_silence, render.sfx_enabled, render.sfx_preset, render.render_workers, captions.export_srt, captions.llm_proofread; clip outputs include srt and srt_download_url). Poll get_job_status(job_id) every poll_after_sec."""
        _touch_mcp("submit_clip_job")
        try:
            tok = get_access_token()
            is_remote = tok is not None
            if is_remote:
                eff_user_id = _token_user_id(tok) or "default"
                if not _is_http_url(source):
                    return {"error": _REMOTE_URL_ERROR}
            else:
                eff_user_id = user_id

            if max_clips is not None and int(max_clips) < 0:
                return {"error": "max_clips must be >= 0 (0 = unlimited)"}
            safe_overrides = _check_remote_overrides(overrides, is_remote=is_remote)
            clean_campaign = (campaign or "").strip()
            camp_profile = None
            if clean_campaign:
                camp_profile = load_campaign(
                    clean_campaign,
                    root_dir=config.root_dir,
                    allow_file_path=not is_remote,
                )
            default_mode = (camp_profile.mode if (camp_profile is not None and camp_profile.mode) else config.reframe.default_mode)
            eff_mode, mode_err = _resolve_valid_mode(mode, default_mode)
            if mode_err is not None or eff_mode is None:
                return {"error": mode_err or "Invalid mode"}
            eff_overrides, opt_err = _merge_style_and_zoom(
                safe_overrides,
                caption_style=caption_style,
                safe_zone=safe_zone,
                punch_zoom=punch_zoom,
                credit_text=credit_text,
                credit_platform=credit_platform,
                no_credit=bool(no_credit),
                censor=censor,
                censor_audio=censor_audio,
            )
            if opt_err is not None:
                return {"error": opt_err}
            apply_campaign_to_config(
                config,
                clean_campaign or None,
                overrides=eff_overrides,
                allow_file_path=not is_remote,
            )
            ok, err = validate_source(source, require_absolute_local=True)
            if not ok:
                return {"error": err}
            eff_export_kits: bool | None = export_kits

            res = await asyncio.to_thread(
                job_queue.enqueue,
                source=source,
                user_id=eff_user_id,
                mode=eff_mode,
                max_clips=max_clips,
                overrides=eff_overrides,
                require_absolute_local=True,
                export_kits=eff_export_kits,
                fresh=bool(fresh),
                origin="mcp",
                chat_only=bool(chat_only),
                campaign=clean_campaign,
                allow_campaign_file_path=not is_remote,
            )
            if dashboard_url and isinstance(res, dict) and res.get("ok"):
                res = dict(res)
                res["dashboard_url"] = dashboard_url
            return res
        except Exception as exc:  # noqa: BLE001
            return {"error": str(exc)}

    @server.tool(annotations=_READ_ONLY_LOCAL)
    async def get_job_status(
        job_id: Annotated[
            str,
            Field(description="Job ID returned by submit_clip_job."),
        ],
        export_kits: Annotated[
            bool,
            Field(description="When true on a finished/partial job, build missing Publish Kits (.cover.jpg, .post.txt, .kit.zip) on demand."),
        ] = False,
    ) -> dict[str, Any]:
        """Fetch status, stage, progress, eta_sec, poll_after_sec, and clip outputs for a job. Returns {ok, job_id, status, stage, progress, eta_sec, poll_after_sec, result, ...} or {error}."""
        _touch_mcp("get_job_status")
        try:
            clean_id = (job_id or "").strip()
            if not clean_id:
                return {"error": "job_id cannot be empty"}
            res = await asyncio.to_thread(job_queue.get_status, clean_id)
            tok = get_access_token()
            is_remote = tok is not None
            if tok is not None and res.get("ok"):
                if res.get("user_id") != _token_user_id(tok):
                    return {"error": f"Job not found: {clean_id}"}

            if export_kits and res.get("ok") and isinstance(res.get("result"), dict):
                clips = res["result"].get("clips")
                if isinstance(clips, list):
                    job_params = res.get("params") if isinstance(res.get("params"), dict) else {}
                    job_campaign = str(job_params.get("campaign") or "").strip()
                    raw_job_ov = job_params.get("overrides")
                    job_ov = dict(raw_job_ov) if isinstance(raw_job_ov, dict) else None
                    if job_ov is not None:
                        job_ov.pop("_ui", None)
                        job_ov = _check_remote_overrides(job_ov, is_remote=is_remote)
                    eff_cfg, _job_camp_profile = apply_campaign_to_config(
                        config,
                        job_campaign or None,
                        overrides=job_ov or None,
                        allow_file_path=not is_remote,
                    )

                    def _ensure_kits() -> None:
                        changed = False
                        for clip_item in clips:
                            if isinstance(clip_item, dict) and not clip_item.get("kit_path"):
                                kit = build_publish_kit(
                                    clip_item,
                                    default_hashtags=eff_cfg.render.default_hashtags,
                                    credit_text=str(clip_item.get("credit_text") or ""),
                                    credit_platform=str(clip_item.get("credit_platform") or ""),
                                    description=eff_cfg.render.post_description,
                                    extra_lines=eff_cfg.render.post_extra_lines,
                                    max_hashtags=eff_cfg.render.max_hashtags,
                                    handle=eff_cfg.reframe.handle,
                                    story_setup=str(clip_item.get("story_setup") or ""),
                                    censor_config=eff_cfg.censor,
                                )
                                if kit:
                                    clip_item.update(kit)
                                    changed = True
                        if changed:
                            job_queue.update_result_json(clean_id, res["result"])

                    await asyncio.to_thread(_ensure_kits)

            return _attach_download_urls(res, config.server.public_base_url)
        except Exception as exc:  # noqa: BLE001
            return {"error": str(exc)}

    @server.tool(annotations=_WRITE_CANCEL)
    async def cancel_job(
        job_id: Annotated[
            str,
            Field(description="Job ID returned by submit_clip_job to cancel."),
        ],
    ) -> dict[str, Any]:
        """Safely cancel an active job, terminate child FFmpeg/yt-dlp processes, and preserve any already-completed clips."""
        _touch_mcp("cancel_job")
        try:
            clean_id = (job_id or "").strip()
            if not clean_id:
                return {"error": "job_id cannot be empty"}
            tok = get_access_token()
            scoped_user = _token_user_id(tok) if tok is not None else None
            res = await asyncio.to_thread(job_queue.cancel_job, clean_id, scoped_user)
            return _attach_download_urls(res, config.server.public_base_url)
        except Exception as exc:  # noqa: BLE001
            return {"error": str(exc)}

    @server.tool(annotations=_READ_ONLY_LOCAL)
    async def list_jobs(
        user_id: Annotated[
            str | None,
            Field(description="Optional user ID filter (overridden by Bearer token when authenticated)."),
        ] = None,
        limit: Annotated[
            int,
            Field(description="Maximum number of recent jobs to return (clamped to 1..100, default 20)."),
        ] = 20,
    ) -> dict[str, Any]:
        """List recent clip jobs (most recent first)."""
        _touch_mcp("list_jobs")
        try:
            tok = get_access_token()
            if tok is not None:
                eff_user_id: str | None = _token_user_id(tok) or "default"
            else:
                eff_user_id = user_id
            return await asyncio.to_thread(job_queue.list_jobs, eff_user_id, limit)
        except Exception as exc:  # noqa: BLE001
            return {"error": str(exc)}

    @server.tool(annotations=_READ_ONLY_OPEN)
    async def detect_highlights(
        source: Annotated[
            str,
            Field(
                description=(
                    "Video or livestream URL (http/https) or existing absolute local file path. "
                    "Authenticated remote HTTP callers must provide an http(s) URL."
                )
            ),
        ],
        max_clips: Annotated[
            int | None,
            Field(
                description=(
                    "Maximum highlight candidates to return "
                    "(0 = unlimited viral moments; defaults to config.detection.max_clips)."
                )
            ),
        ] = None,
        overrides: Annotated[
            dict[str, Any] | None,
            Field(
                description=(
                    "Optional nested dict deep-merged into config.json for analysis, e.g. "
                    "{'detection': {'max_clips': 0}, 'asr': {'model': 'small'}}."
                )
            ),
        ] = None,
        campaign: Annotated[
            str,
            Field(description="Optional reusable campaign/bounty profile name (local callers may also pass a file path)."),
        ] = "",
    ) -> dict[str, Any]:
        """Analyze a video/VOD and return virality-ranked highlight [start, end] candidates without rendering MP4s."""
        _touch_mcp("detect_highlights")
        try:
            tok = get_access_token()
            is_remote = tok is not None
            if is_remote and not _is_http_url(source):
                return {"error": _REMOTE_URL_ERROR}
            if max_clips is not None and int(max_clips) < 0:
                return {"error": "max_clips must be >= 0 (0 = unlimited)"}
            safe_overrides = _check_remote_overrides(overrides, is_remote=is_remote)
            cfg, camp_profile = apply_campaign_to_config(
                config,
                campaign,
                overrides=safe_overrides,
                allow_file_path=not is_remote,
            )
            return await asyncio.to_thread(
                pipeline_detect_highlights,
                source,
                cfg,
                max_clips=max_clips,
                require_absolute_local=True,
                **({"campaign_profile": camp_profile} if camp_profile is not None else {}),
            )
        except Exception as exc:  # noqa: BLE001
            return {"error": str(exc)}

    @server.tool(annotations=_WRITE_OPEN)
    async def render_segment(
        source: Annotated[
            str,
            Field(
                description=(
                    "Video or livestream URL (http/https) or existing absolute local file path. "
                    "Authenticated remote HTTP callers must provide an http(s) URL."
                )
            ),
        ],
        start: Annotated[
            float,
            Field(description="Segment start timestamp in seconds (>= 0)."),
        ],
        end: Annotated[
            float,
            Field(description="Segment end timestamp in seconds (must be > start)."),
        ],
        mode: Annotated[
            str | None,
            Field(
                description=(
                    "9:16 layout mode: 'split' (default main mode; corner facecam + tracked gameplay with auto blur fallback; "
                    "alias 'dual' forces 50/50 dual-cam), 'blur' (main mode & first fallback), "
                    "'greenscreen' (alias 'pip'), 'track', or 'dynamic' (experimental mid-clip cut). "
                    "Defaults to config.reframe.default_mode ('split')."
                )
            ),
        ] = None,
        hook: Annotated[
            str,
            Field(description="Optional top hook banner text. Leave empty to auto-derive from speech transcript."),
        ] = "",
        bg_music: Annotated[
            bool | None,
            Field(description="Override background music/ambient audio on (true) or off (false). Defaults to config.bg_music.enabled."),
        ] = None,
        caption_style: Annotated[
            str,
            Field(
                description="Optional caption style preset: 'wordpop', 'hormozi', 'mrbeast', 'minimal', or 'neon'."
            ),
        ] = "",
        safe_zone: Annotated[
            str,
            Field(
                description="Optional 9:16 platform safe-zone profile: 'universal', 'tiktok', 'shorts', 'reels', or 'none'."
            ),
        ] = "",
        punch_zoom: Annotated[
            bool | None,
            Field(
                description="Optional toggle for dynamic audio-peak punch-in zooms via single-pass FFmpeg sendcmd."
            ),
        ] = None,
        overrides: Annotated[
            dict[str, Any] | None,
            Field(
                description=(
                    "Optional nested dict deep-merged into config.json for this render, e.g. "
                    "{'bg_music': {'preset': 'cozy_lofi'}, 'captions': {'enabled': true, 'export_srt': true, 'llm_proofread': false}, "
                    "'render': {'trim_silence': true, 'sfx_enabled': true, 'sfx_preset': 'subtle', 'render_workers': 1}}."
                )
            ),
        ] = None,
        export_kits: Annotated[
            bool | None,
            Field(
                description=(
                    "When true, generate cover.jpg, post.txt, and .kit.zip Publish Kit alongside the MP4. "
                    "Pass false to explicitly disable even if a campaign sets export_kits=true; omit to inherit campaign default."
                )
            ),
        ] = None,
        layout_cuts: Annotated[
            str,
            Field(
                description="Optional experimental mid-clip cuts for mode='dynamic', e.g. '0:pip,11.5:fullscreen,16.5:pip'."
            ),
        ] = "",
        credit_text: Annotated[
            str,
            Field(description="Optional streamer credit badge override (e.g. 'IShowSpeed'). Leave empty to auto-detect from VOD metadata."),
        ] = "",
        credit_platform: Annotated[
            str,
            Field(description="Streamer credit platform icon: 'auto' (default), 'youtube', 'twitch', 'kick', or 'none'."),
        ] = "auto",
        no_credit: Annotated[
            bool,
            Field(description="When true, disable the in-clip streamer credit badge."),
        ] = False,
        chat_only: Annotated[
            bool,
            Field(
                description=(
                    "When true, force the zero-full-download chat-burst fast-path (e.g. Twitch chat JSON) "
                    "instead of downloading and transcribing the entire VOD."
                )
            ),
        ] = False,
        campaign: Annotated[
            str,
            Field(description="Optional reusable campaign/bounty profile name (local callers may also pass a file path)."),
        ] = "",
        censor: Annotated[
            bool | None,
            Field(description="Optional toggle to enable profanity censoring on captions, hooks, and audio."),
        ] = None,
        censor_audio: Annotated[
            str,
            Field(description="Optional audio censor mode: 'none', 'mute', or 'bleep'."),
        ] = "",
    ) -> dict[str, Any]:
        """Synchronously render one [start, end] 9:16 vertical clip (supports v3.2 overrides render.trim_silence, render.sfx_enabled, render.sfx_preset, render.render_workers, captions.export_srt, captions.llm_proofread). Returns {ok, clip, download_url?, srt?, srt_download_url?, meta, music_credit, start, end, hook, mode, kit_path?} or {error}."""
        _touch_mcp("render_segment")
        try:
            tok = get_access_token()
            is_remote = tok is not None
            if is_remote and not _is_http_url(source):
                return {"error": _REMOTE_URL_ERROR}
            safe_overrides = _check_remote_overrides(overrides, is_remote=is_remote)
            clean_campaign = (campaign or "").strip()
            camp_profile = None
            if clean_campaign:
                camp_profile = load_campaign(
                    clean_campaign,
                    root_dir=config.root_dir,
                    allow_file_path=not is_remote,
                )
            default_mode = (camp_profile.mode if (camp_profile is not None and camp_profile.mode) else config.reframe.default_mode)
            eff_mode, mode_err = _resolve_valid_mode(mode, default_mode)
            if mode_err is not None or eff_mode is None:
                return {"error": mode_err or "Invalid mode"}
            eff_overrides, opt_err = _merge_style_and_zoom(
                safe_overrides,
                caption_style=caption_style,
                safe_zone=safe_zone,
                punch_zoom=punch_zoom,
                credit_text=credit_text,
                credit_platform=credit_platform,
                no_credit=bool(no_credit),
                censor=censor,
                censor_audio=censor_audio,
            )
            if opt_err is not None:
                return {"error": opt_err}
            eff_export_kits: bool | None = export_kits

            def _locked_render() -> dict[str, Any]:
                with _RENDER_SEGMENT_LOCK:
                    return pipeline_render_segment(
                        source,
                        float(start),
                        float(end),
                        config,
                        mode=eff_mode,
                        hook=hook,
                        bg_music=bg_music,
                        require_absolute_local=True,
                        overrides=eff_overrides,
                        export_kits=eff_export_kits,
                        layout_cuts=layout_cuts or None,
                        credit_text=credit_text or None,
                        credit_platform=credit_platform,
                        no_credit=bool(no_credit),
                        campaign=clean_campaign,
                        allow_campaign_file_path=not is_remote,
                    )

            res = await asyncio.to_thread(_locked_render)
            if tok is not None and isinstance(res, dict) and res.get("ok"):
                _record_segment_owner(_token_user_id(tok) or "default", res)
            return _attach_download_urls(res, config.server.public_base_url)
        except Exception as exc:  # noqa: BLE001
            return {"error": str(exc)}

    @server.tool(annotations=_READ_ONLY_LOCAL)
    async def inspect_audio(
        source: Annotated[
            str,
            Field(
                description=(
                    "Existing absolute local audio/video file path to inspect "
                    "(local stdio mode only; disabled for remote authenticated callers)."
                )
            ),
        ],
        start: Annotated[
            float,
            Field(description="Optional start offset in seconds (>= 0.0, default 0.0)."),
        ] = 0.0,
        duration: Annotated[
            float | None,
            Field(description="Optional window duration in seconds (> 0.0). Omit to inspect the full audio track."),
        ] = None,
        transcribe: Annotated[
            bool,
            Field(description="When true, run faster-whisper ASR and flag low-confidence words below low_conf_threshold."),
        ] = True,
        low_conf_threshold: Annotated[
            float,
            Field(description="Word probability threshold (0.0..1.0, default 0.75) below which words are flagged for QA."),
        ] = 0.75,
    ) -> dict[str, Any]:
        """Decode stream specs, EBU R128 loudness/dynamics, Silero VAD voice map, and optional low-confidence ASR word flags for a local file."""
        _touch_mcp("inspect_audio")
        try:
            if get_access_token() is not None:
                return {"error": _REMOTE_INSPECT_AUDIO_ERROR}
            clean_src = (source or "").strip()
            if not clean_src:
                return {"error": "source cannot be empty"}
            if is_url(clean_src):
                return {"error": "inspect_audio requires an existing absolute local file path"}
            target = Path(clean_src).expanduser()
            if not target.is_absolute():
                return {"error": f"Local path must be absolute: {clean_src}"}
            resolved = target.resolve()
            if not resolved.is_file():
                return {"error": f"Audio source file not found: {resolved}"}
            return await asyncio.to_thread(
                decode_inspect_audio,
                resolved,
                config=config,
                start=float(start),
                duration=duration,
                transcribe=bool(transcribe),
                low_conf_threshold=float(low_conf_threshold),
            )
        except Exception as exc:  # noqa: BLE001
            return {"error": str(exc)}

    return server


def _parse_bool_env(val: str | None) -> bool | None:
    if val is None or not val.strip():
        return None
    return val.strip().lower() in ("1", "true", "yes", "on")


def _env_first(*names: str) -> str | None:
    for name in names:
        val = os.environ.get(name)
        if val is not None and val.strip():
            return val.strip()
    return None


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="quik-clip-mcp", description="QuiK-Clip Universal MCP Server")
    parser.add_argument("-V", "--version", action="version", version=f"{PACKAGE_DIST_NAME} {get_version()}")
    parser.add_argument("--config", default=None, help="Path to config.json")
    parser.add_argument("--transport", choices=_VALID_TRANSPORTS, default=None)
    parser.add_argument("--host", default=None)
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--path", default=None)
    parser.add_argument("--stateless", action="store_true", default=None)
    parser.add_argument("--public-base-url", default=None)
    parser.add_argument(
        "--ui-port",
        type=int,
        default=None,
        help=f"Port for the auto-launched Live Production Dashboard sidecar on 127.0.0.1 (default: {DEFAULT_UI_PORT}, 0 = disabled)",
    )
    parser.add_argument(
        "--no-ui",
        action="store_true",
        help="Disable the auto-launched Live Production Dashboard sidecar",
    )
    args = parser.parse_args(argv)

    cfg_path = args.config or _env_first("QUIK_CLIP_CONFIG", "DROPZONE_CONFIG")
    cfg = load_config(cfg_path)

    transport = args.transport or _env_first("QUIK_CLIP_TRANSPORT", "DROPZONE_TRANSPORT") or cfg.server.transport
    host = args.host or _env_first("QUIK_CLIP_HOST", "DROPZONE_HOST") or cfg.server.host
    env_port = _env_first("QUIK_CLIP_PORT", "DROPZONE_PORT")
    port = args.port if args.port is not None else (int(env_port) if env_port else cfg.server.port)
    path = args.path or _env_first("QUIK_CLIP_MCP_PATH", "DROPZONE_MCP_PATH") or cfg.server.path
    env_stateless = _parse_bool_env(_env_first("QUIK_CLIP_STATELESS_HTTP", "DROPZONE_STATELESS_HTTP"))
    stateless = args.stateless if args.stateless is not None else (
        env_stateless if env_stateless is not None else cfg.server.stateless_http
    )
    public_base_url = (
        args.public_base_url
        if args.public_base_url is not None
        else (_env_first("QUIK_CLIP_PUBLIC_BASE_URL", "DROPZONE_PUBLIC_BASE_URL") or cfg.server.public_base_url)
    )
    env_ui_port = _env_first("QUIK_CLIP_UI_PORT", "DROPZONE_UI_PORT")
    if args.no_ui:
        ui_port = 0
    elif args.ui_port is not None:
        ui_port = args.ui_port
    elif env_ui_port is not None:
        ui_port = int(env_ui_port)
    else:
        ui_port = DEFAULT_UI_PORT

    cfg = apply_overrides(
        cfg,
        {
            "server": {
                "transport": transport,
                "host": host,
                "port": port,
                "path": path,
                "stateless_http": stateless,
                "public_base_url": public_base_url,
            }
        },
    )
    job_queue = JobQueue(cfg)
    ui_server = None
    ui_thread: threading.Thread | None = None
    mcp_registered = False
    try:
        dashboard_url: str | None = None
        if ui_port > 0:
            from .pipeline import log_err
            from .ui_server import create_ui_server

            try:
                ui_server = create_ui_server(
                    cfg,
                    host="127.0.0.1",
                    port=ui_port,
                    queue=job_queue,
                    config_path=cfg_path,
                )
            except OSError as exc:
                if exc.errno == errno.EADDRINUSE or "address already in use" in str(exc).lower():
                    dashboard_url = f"http://127.0.0.1:{ui_port}/live"
                    log_err(
                        f"[mcp] Live Production Dashboard port {ui_port} already in use; "
                        f"assuming existing dashboard at {dashboard_url}"
                    )
                else:
                    raise
            else:
                bound_ui_port = int(ui_server.server_address[1])
                ui_thread = threading.Thread(
                    target=ui_server.serve_forever,
                    kwargs={"poll_interval": 0.5},
                    name="dz-live-ui",
                    daemon=True,
                )
                ui_thread.start()
                dashboard_url = f"http://127.0.0.1:{bound_ui_port}/live"
                log_err(f"[mcp] Live Production Dashboard at {dashboard_url}")

        server = build_server(cfg, queue=job_queue, dashboard_url=dashboard_url)

        try:
            mcp_telemetry.register_mcp_server(
                job_queue.db_path,
                pid=os.getpid(),
                transport=transport,
                host=host,
                port=port,
                path=path,
            )
            mcp_registered = True
        except Exception:  # noqa: BLE001
            pass

        if transport == "stdio":
            server.run(transport="stdio")
            return

        ts = _build_transport_security(cfg)
        if transport == "streamable-http":
            kwargs: dict[str, Any] = {
                "host": host,
                "port": port,
                "streamable_http_path": path,
                "stateless_http": stateless,
            }
            if ts is not None:
                kwargs["transport_security"] = ts
            server.run(transport="streamable-http", **kwargs)
        else:
            kwargs = {"host": host, "port": port}
            if ts is not None:
                kwargs["transport_security"] = ts
            server.run(transport="sse", **kwargs)
    finally:
        if mcp_registered:
            try:
                mcp_telemetry.unregister_mcp_server(job_queue.db_path, pid=os.getpid())
            except Exception:  # noqa: BLE001
                pass
        if ui_server is not None:
            from .ui_server import shutdown_ui_server

            shutdown_ui_server(ui_server)
            if ui_thread is not None:
                ui_thread.join(timeout=2.0)
        job_queue.shutdown(wait=False)


if __name__ == "__main__":
    main()
