"""Unified system diagnostics and /api/status builder for QuiK-Clip Studio."""

from __future__ import annotations

import ctypes
import os
import re
import shutil
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from . import llm_hooks, signals
from .config import Config
from .mcp_telemetry import get_mcp_presence_snapshot
from .paths import get_install_mode, get_version
from .pipeline import check_environment
from .studio_config import inspect_studio_paths, resolve_config_path

SYSTEM_COMPONENT_IDS: tuple[str, ...] = (
    # services (4)
    "studio_server",
    "mcp_server",
    "sqlite_queue",
    "llm_endpoint",
    # hardware (3)
    "gpu_cuda",
    "video_encoder",
    "whisper_asr",
    # tools (6)
    "ffmpeg",
    "ffprobe",
    "yt_dlp",
    "auto_editor",
    "twitch_cli",
    "hyperframes",
    # storage (3)
    "storage_dirs",
    "yolo_models",
    "fonts",
)

CRITICAL_COMPONENT_IDS: frozenset[str] = frozenset({
    "ffmpeg",
    "ffprobe",
    "sqlite_queue",
})

_VERSION_SUFFIX_RE = re.compile(r"/v\d+(?:alpha|beta)?$", flags=re.IGNORECASE)


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _nearest_existing_path(path: Path) -> Path | None:
    cur = path
    while True:
        if cur.exists():
            return cur
        parent = cur.parent
        if parent == cur:
            return None
        cur = parent


def _make_component(
    *,
    comp_id: str,
    category: str,
    label: str,
    status: str,
    summary: str,
    hint: str = "",
    detail: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "id": comp_id,
        "category": category,
        "label": label,
        "status": status,
        "summary": summary,
        "hint": hint,
        "detail": detail if detail is not None else {},
    }


def probe_whisper_cuda_status(cfg: Config) -> dict[str, Any]:
    """Probe CTranslate2 CUDA readiness, libcublas.so.12 availability, and sticky fallback state."""
    if not cfg.asr.enabled:
        return {
            "status": "disabled",
            "summary": "ASR disabled in config",
            "hint": "Enable asr.enabled for word-level captions and transcript hooks",
            "detail": {
                "enabled": False,
                "model": cfg.asr.model,
                "configured_device": cfg.asr.device,
                "effective_device": "disabled",
                "effective_compute_type": "",
                "ctranslate2_cuda_devices": 0,
                "libcublas_ok": False,
                "cuda_broken": bool(getattr(signals, "_WHISPER_CUDA_BROKEN", False)),
            },
        }

    ct2_cuda_devices = 0
    try:
        import ctranslate2

        ct2_cuda_devices = int(ctranslate2.get_cuda_device_count())
    except Exception:  # noqa: BLE001
        ct2_cuda_devices = 0

    is_linux = sys.platform.startswith("linux")
    if is_linux:
        try:
            signals._preload_cuda_libs()
        except Exception:  # noqa: BLE001
            pass
        try:
            ctypes.CDLL("libcublas.so.12")
            libcublas_ok = True
        except OSError:
            libcublas_ok = False
    else:
        libcublas_ok = ct2_cuda_devices > 0

    try:
        eff_device, eff_compute = signals.resolve_effective_whisper_device(
            cfg.asr.device,
            cfg.asr.compute_type,
        )
    except Exception:  # noqa: BLE001
        eff_device, eff_compute = "cpu", "int8"

    cuda_broken = bool(getattr(signals, "_WHISPER_CUDA_BROKEN", False))
    eff_is_cuda = eff_device == "cuda" or eff_device.startswith("cuda:")

    detail = {
        "enabled": True,
        "model": cfg.asr.model,
        "configured_device": cfg.asr.device,
        "effective_device": eff_device,
        "effective_compute_type": eff_compute,
        "ctranslate2_cuda_devices": ct2_cuda_devices,
        "libcublas_ok": libcublas_ok,
        "cuda_broken": cuda_broken,
    }

    if eff_is_cuda and libcublas_ok and not cuda_broken and ct2_cuda_devices > 0:
        return {
            "status": "ok",
            "summary": f"CUDA ready ({cfg.asr.model}, {eff_compute})",
            "hint": "",
            "detail": detail,
        }

    if cuda_broken:
        return {
            "status": "degraded",
            "summary": f"CPU fallback after CUDA runtime error ({cfg.asr.model})",
            "hint": "Install nvidia-cublas-cu12 / CUDA 12 runtime libraries and restart",
            "detail": detail,
        }

    if eff_is_cuda and not libcublas_ok:
        return {
            "status": "degraded",
            "summary": "CUDA device found, libcublas.so.12 missing",
            "hint": "Install nvidia-cublas-cu12 so faster-whisper can run on GPU",
            "detail": detail,
        }

    if str(cfg.asr.device or "").strip().lower() == "cpu":
        return {
            "status": "degraded",
            "summary": f"CPU mode configured ({cfg.asr.model}, {eff_compute})",
            "hint": "Set asr.device to 'auto' or 'cuda' to enable GPU transcription",
            "detail": detail,
        }

    return {
        "status": "degraded",
        "summary": f"CPU fallback ({cfg.asr.model}, {eff_compute})",
        "hint": "No CUDA device detected by CTranslate2; running Whisper on CPU",
        "detail": detail,
    }


def _build_llm_probe_urls(base_url: str) -> list[str]:
    cleaned = base_url.strip().rstrip("/")
    if cleaned.endswith("/chat/completions"):
        api_base = cleaned[: -len("/chat/completions")].rstrip("/")
        return [f"{api_base}/models", api_base]
    if _VERSION_SUFFIX_RE.search(cleaned):
        return [f"{cleaned}/models", cleaned]
    return [f"{cleaned}/api/tags", f"{cleaned}/v1/models", cleaned]


def probe_llm_endpoint(cfg: Config, *, timeout_sec: float = 0.8) -> dict[str, Any]:
    """Probe configured Ollama / OpenAI-compatible LLM endpoint with a short non-blocking GET."""
    llm_cfg = llm_hooks.resolve_llm_config(cfg.llm)
    if llm_cfg is None:
        return {
            "status": "disabled",
            "summary": "Not configured (optional)",
            "hint": "Set LLM Base URL & Model (e.g. Ollama http://127.0.0.1:11434) for curiosity hooks",
            "detail": {
                "configured": False,
                "enabled": bool(cfg.llm.enabled),
                "base_url": cfg.llm.base_url,
                "model": cfg.llm.model,
                "reachable": False,
                "latency_ms": None,
            },
        }

    try:
        llm_hooks.normalize_chat_completions_url(llm_cfg.base_url)
    except ValueError as exc:
        return {
            "status": "degraded",
            "summary": "Invalid LLM Base URL",
            "hint": str(exc),
            "detail": {
                "configured": True,
                "enabled": True,
                "base_url": llm_cfg.base_url,
                "model": llm_cfg.model,
                "reachable": False,
                "latency_ms": None,
                "error": str(exc),
            },
        }

    headers: dict[str, str] = {"Accept": "application/json"}
    if llm_cfg.api_key:
        headers["Authorization"] = f"Bearer {llm_cfg.api_key}"

    eff_timeout = max(0.05, float(timeout_sec))
    last_error = ""
    probed_url = ""
    http_status: int | None = None

    for candidate in _build_llm_probe_urls(llm_cfg.base_url):
        probed_url = candidate
        req = urllib.request.Request(candidate, headers=headers, method="GET")
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=eff_timeout) as resp:
                http_status = int(getattr(resp, "status", 200) or 200)
                latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            if 200 <= http_status < 300:
                return {
                    "status": "ok",
                    "summary": f"Reachable ({llm_cfg.model}, {latency_ms:.0f}ms)",
                    "hint": "",
                    "detail": {
                        "configured": True,
                        "enabled": True,
                        "base_url": llm_cfg.base_url,
                        "probe_url": probed_url,
                        "model": llm_cfg.model,
                        "reachable": True,
                        "http_status": http_status,
                        "latency_ms": latency_ms,
                    },
                }
            last_error = f"HTTP {http_status}"
        except urllib.error.HTTPError as exc:
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            http_status = int(exc.code)
            if http_status in (401, 403):
                return {
                    "status": "ok",
                    "summary": f"Reachable ({llm_cfg.model}, auth required)",
                    "hint": "",
                    "detail": {
                        "configured": True,
                        "enabled": True,
                        "base_url": llm_cfg.base_url,
                        "probe_url": probed_url,
                        "model": llm_cfg.model,
                        "reachable": True,
                        "http_status": http_status,
                        "latency_ms": latency_ms,
                    },
                }
            last_error = f"HTTP {http_status}"
            if http_status in (404, 405):
                continue
            break
        except Exception as exc:  # noqa: BLE001
            last_error = str(exc)
            break

    return {
        "status": "degraded",
        "summary": f"Unreachable ({llm_cfg.base_url})",
        "hint": f"Verify LLM server is running at {llm_cfg.base_url} ({last_error or 'connection failed'})",
        "detail": {
            "configured": True,
            "enabled": True,
            "base_url": llm_cfg.base_url,
            "probe_url": probed_url,
            "model": llm_cfg.model,
            "reachable": False,
            "http_status": http_status,
            "latency_ms": None,
            "error": last_error,
        },
    }


def probe_sqlite_queue(db_path: Path | str) -> dict[str, Any]:
    """Inspect SQLite job queue DB journal mode, job counts, and directory writability."""
    p = Path(db_path).expanduser().resolve()
    parent_anchor = _nearest_existing_path(p.parent)
    parent_writable = bool(parent_anchor is not None and os.access(parent_anchor, os.W_OK))

    if p.exists() and p.is_dir():
        return {
            "status": "down",
            "summary": "Queue db_path points to a directory",
            "hint": f"Set queue.db_path to a SQLite file path instead of {p}",
            "detail": {
                "path": str(p),
                "exists": True,
                "writable": False,
                "journal_mode": "",
                "total_jobs": 0,
                "running_jobs": 0,
                "queued_jobs": 0,
            },
        }

    if not p.exists():
        if not parent_writable:
            return {
                "status": "down",
                "summary": "Queue directory not writable",
                "hint": f"Grant write permission to {p.parent}",
                "detail": {
                    "path": str(p),
                    "exists": False,
                    "writable": False,
                    "journal_mode": "",
                    "total_jobs": 0,
                    "running_jobs": 0,
                    "queued_jobs": 0,
                },
            }
        return {
            "status": "ok",
            "summary": "Ready (database initializes on first job)",
            "hint": "",
            "detail": {
                "path": str(p),
                "exists": False,
                "writable": True,
                "journal_mode": "",
                "total_jobs": 0,
                "running_jobs": 0,
                "queued_jobs": 0,
            },
        }

    file_writable = bool(os.access(p, os.W_OK)) and parent_writable
    if not file_writable:
        return {
            "status": "down",
            "summary": "SQLite queue database not writable",
            "hint": f"Grant write permission to {p} and {p.parent}",
            "detail": {
                "path": str(p),
                "exists": True,
                "writable": False,
                "journal_mode": "",
                "total_jobs": 0,
                "running_jobs": 0,
                "queued_jobs": 0,
            },
        }

    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(str(p), timeout=5.0)
        conn.execute("PRAGMA busy_timeout=5000;")
        jm_row = conn.execute("PRAGMA journal_mode;").fetchone()
        journal_mode = str(jm_row[0]).lower() if jm_row and jm_row[0] is not None else ""

        has_jobs = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='jobs'"
        ).fetchone()
        total_jobs = 0
        running_jobs = 0
        queued_jobs = 0
        if has_jobs is not None:
            row = conn.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    SUM(CASE WHEN status = 'running' THEN 1 ELSE 0 END) AS running,
                    SUM(CASE WHEN status = 'queued' THEN 1 ELSE 0 END) AS queued
                FROM jobs
                """
            ).fetchone()
            if row is not None:
                total_jobs = int(row[0] or 0)
                running_jobs = int(row[1] or 0)
                queued_jobs = int(row[2] or 0)
    except sqlite3.Error as exc:
        return {
            "status": "down",
            "summary": "SQLite queue unreadable",
            "hint": f"Inspect or repair SQLite database at {p}: {exc}",
            "detail": {
                "path": str(p),
                "exists": True,
                "writable": file_writable,
                "journal_mode": "",
                "total_jobs": 0,
                "running_jobs": 0,
                "queued_jobs": 0,
                "error": str(exc),
            },
        }
    finally:
        if conn is not None:
            conn.close()

    mode_label = "WAL active" if journal_mode == "wal" else f"{(journal_mode or 'unknown').upper()} mode"
    return {
        "status": "ok",
        "summary": f"{mode_label} ({total_jobs} jobs, {running_jobs} running, {queued_jobs} queued)",
        "hint": "",
        "detail": {
            "path": str(p),
            "exists": True,
            "writable": True,
            "journal_mode": journal_mode,
            "total_jobs": total_jobs,
            "running_jobs": running_jobs,
            "queued_jobs": queued_jobs,
        },
    }


def build_system_status(
    cfg: Config,
    *,
    config_path: Path | str | None = None,
    db_path: Path | str | None = None,
    sse_clients: int = 0,
    env_health: dict[str, Any] | None = None,
    mcp_presence: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Assemble full /api/status telemetry payload across all 16 Studio components."""
    eff_db_path = Path(db_path).expanduser().resolve() if db_path is not None else cfg.resolve_path(cfg.queue.db_path)
    eff_cfg_path = resolve_config_path(cfg, config_path)

    env = env_health if env_health is not None else check_environment(cfg)
    if not isinstance(env, dict):
        env = {}

    mcp = (
        mcp_presence
        if mcp_presence is not None
        else get_mcp_presence_snapshot(cfg, eff_db_path)
    )
    resolved_paths = inspect_studio_paths(cfg)
    whisper_probe = probe_whisper_cuda_status(cfg)
    llm_probe = probe_llm_endpoint(cfg)
    sqlite_probe = probe_sqlite_queue(eff_db_path)
    ffprobe_path = shutil.which("ffprobe")

    tools_map = env.get("tools") if isinstance(env.get("tools"), dict) else {}
    hw_map = env.get("hardware") if isinstance(env.get("hardware"), dict) else {}
    ren_map = env.get("renderers") if isinstance(env.get("renderers"), dict) else {}
    models_map = env.get("models") if isinstance(env.get("models"), dict) else {}

    # --- Category: services (4) ---
    sse_cnt = max(0, int(sse_clients))
    studio_comp = _make_component(
        comp_id="studio_server",
        category="services",
        label="Studio Web UI",
        status="ok",
        summary=f"Running ({sse_cnt} live SSE client{'s' if sse_cnt != 1 else ''})",
        detail={"sse_clients": sse_cnt, "config_path": str(eff_cfg_path)},
    )

    mcp_state = str(mcp.get("state") or "offline")
    if mcp_state == "agent_connected":
        mcp_status = "ok"
        mcp_summary = f"Agent connected ({int(mcp.get('connected_agents') or 0)} active)"
        mcp_hint = ""
    elif mcp_state == "server_ready":
        mcp_status = "ok"
        mcp_summary = "MCP server ready (waiting for agent)"
        mcp_hint = f"Connect your AI agent to {mcp.get('mcp_url') or 'MCP'}"
    else:
        mcp_status = "offline"
        mcp_summary = "Offline (no MCP server running)"
        mcp_hint = str(mcp.get("http_command") or "quik-clip mcp --transport streamable-http --port 8000")

    mcp_comp = _make_component(
        comp_id="mcp_server",
        category="services",
        label="MCP Server & Agent",
        status=mcp_status,
        summary=mcp_summary,
        hint=mcp_hint,
        detail={
            "state": mcp_state,
            "connected_agents": int(mcp.get("connected_agents") or 0),
            "transport": mcp.get("transport"),
            "mcp_url": mcp.get("mcp_url"),
            "http_reachable": bool(mcp.get("http_reachable")),
        },
    )

    sqlite_comp = _make_component(
        comp_id="sqlite_queue",
        category="services",
        label="SQLite Job Queue",
        status=str(sqlite_probe["status"]),
        summary=str(sqlite_probe["summary"]),
        hint=str(sqlite_probe["hint"]),
        detail=dict(sqlite_probe.get("detail") or {}),
    )

    llm_comp = _make_component(
        comp_id="llm_endpoint",
        category="services",
        label="LLM Hook Engine",
        status=str(llm_probe["status"]),
        summary=str(llm_probe["summary"]),
        hint=str(llm_probe["hint"]),
        detail=dict(llm_probe.get("detail") or {}),
    )

    # --- Category: hardware (3) ---
    cuda_ok = bool(env.get("cuda"))
    gpu_name = env.get("gpu")
    torch_ver = str(env.get("torch") or "")
    torch_dev = str(hw_map.get("torch_device") or ("cuda" if cuda_ok else "cpu"))
    ren_gpus = list(ren_map.get("gpus") or []) if isinstance(ren_map.get("gpus"), list) else []
    gpu_count = int(ren_map.get("gpu_count") or len(ren_gpus))
    primary_tier = str(ren_map.get("primary_tier") or "none")
    driver_version = str(ren_map.get("driver_version") or "")
    primary_gpu = next(
        (g for g in ren_gpus if isinstance(g, dict) and int(g.get("nvenc_engines") or 0) > 0),
        ren_gpus[0] if ren_gpus and isinstance(ren_gpus[0], dict) else None,
    )
    if cuda_ok:
        gpu_status = "ok"
        if primary_gpu is not None:
            p_name = str(primary_gpu.get("name") or gpu_name or "CUDA GPU")
            p_arch = str(primary_gpu.get("architecture") or "").replace("_", " ").title()
            p_vram = int(primary_gpu.get("vram_mb") or 0)
            parts = [p_name]
            if p_arch and p_arch.lower() != "unknown":
                parts.append(p_arch)
            if p_vram > 0:
                parts.append(f"{p_vram / 1024:.0f} GB" if p_vram >= 1024 else f"{p_vram} MB")
            if gpu_count > 1:
                parts.append(f"+{gpu_count - 1} more")
            gpu_summary = " · ".join(parts)
        else:
            gpu_summary = f"{gpu_name or 'CUDA GPU'} (PyTorch {torch_ver})" if torch_ver else f"{gpu_name or 'CUDA GPU'}"
        gpu_hint = ""
    elif torch_dev == "mps":
        gpu_status = "ok"
        gpu_summary = f"Apple MPS (PyTorch {torch_ver})" if torch_ver else "Apple MPS"
        gpu_hint = ""
    else:
        gpu_status = "degraded"
        gpu_summary = f"CPU only (PyTorch {torch_ver})" if torch_ver else "CPU only"
        gpu_hint = "No CUDA/MPS GPU detected; YOLO reframing will run on CPU"
    gpu_comp = _make_component(
        comp_id="gpu_cuda",
        category="hardware",
        label="GPU / PyTorch CUDA",
        status=gpu_status,
        summary=gpu_summary,
        hint=gpu_hint,
        detail={
            "cuda": cuda_ok,
            "gpu": gpu_name,
            "torch": torch_ver,
            "torch_device": torch_dev,
            "gpus": ren_gpus,
            "gpu_count": gpu_count,
            "primary_tier": primary_tier,
            "driver_version": driver_version,
        },
    )

    best_encoder = str(hw_map.get("best_encoder") or "libx264")
    avail_encoders = list(hw_map.get("available_encoders") or [])
    nvenc_gen = int(ren_map.get("nvenc_gen") or 0)
    nvenc_engines = int(ren_map.get("nvenc_engines") or 0)
    supported_codecs = (
        [str(c) for c in ren_map.get("supported_codecs", [])]
        if isinstance(ren_map.get("supported_codecs"), list)
        else []
    )
    recommended_max_workers = int(ren_map.get("recommended_max_workers") or 2)
    if best_encoder and best_encoder != "libx264":
        enc_status = "ok"
        if nvenc_gen > 0:
            codec_lbl = "/".join(c.upper() for c in supported_codecs) if supported_codecs else "H264"
            enc_summary = f"NVENC Gen {nvenc_gen} ({best_encoder} · {codec_lbl})"
        else:
            enc_summary = f"Hardware accelerated ({best_encoder})"
        enc_hint = ""
    else:
        enc_status = "degraded"
        enc_summary = "CPU fallback (libx264)"
        enc_hint = "No hardware H.264 encoder detected; renders will use CPU libx264"
    enc_comp = _make_component(
        comp_id="video_encoder",
        category="hardware",
        label="Video Encoder",
        status=enc_status,
        summary=enc_summary,
        hint=enc_hint,
        detail={
            "best_encoder": best_encoder,
            "configured_encoder": cfg.render.encoder,
            "configured_codec": cfg.render.codec,
            "configured_profile": cfg.render.renderer_profile,
            "configured_gpu_devices": list(cfg.render.gpu_devices),
            "available_encoders": avail_encoders,
            "nvenc_gen": nvenc_gen,
            "nvenc_engines": nvenc_engines,
            "supported_codecs": supported_codecs,
            "recommended_max_workers": recommended_max_workers,
            "gpus": ren_gpus,
        },
    )

    whisper_comp = _make_component(
        comp_id="whisper_asr",
        category="hardware",
        label="Faster-Whisper ASR",
        status=str(whisper_probe["status"]),
        summary=str(whisper_probe["summary"]),
        hint=str(whisper_probe["hint"]),
        detail=dict(whisper_probe.get("detail") or {}),
    )

    # --- Category: tools (6) ---
    ff_info = tools_map.get("ffmpeg") if isinstance(tools_map.get("ffmpeg"), dict) else {}
    if ff_info.get("ok"):
        ffmpeg_comp = _make_component(
            comp_id="ffmpeg",
            category="tools",
            label="FFmpeg",
            status="ok",
            summary=str(ff_info.get("version") or "Available"),
            detail=dict(ff_info),
        )
    else:
        ffmpeg_comp = _make_component(
            comp_id="ffmpeg",
            category="tools",
            label="FFmpeg",
            status="down",
            summary="FFmpeg not found",
            hint="Install FFmpeg and ensure `ffmpeg` is on PATH",
            detail=dict(ff_info),
        )

    if ffprobe_path:
        ffprobe_comp = _make_component(
            comp_id="ffprobe",
            category="tools",
            label="FFprobe",
            status="ok",
            summary="Available",
            detail={"path": ffprobe_path},
        )
    else:
        ffprobe_comp = _make_component(
            comp_id="ffprobe",
            category="tools",
            label="FFprobe",
            status="down",
            summary="FFprobe not found",
            hint="Install FFmpeg/FFprobe and ensure `ffprobe` is on PATH",
            detail={"path": None},
        )

    yt_info = tools_map.get("yt_dlp") if isinstance(tools_map.get("yt_dlp"), dict) else {}
    if yt_info.get("ok"):
        yt_comp = _make_component(
            comp_id="yt_dlp",
            category="tools",
            label="yt-dlp",
            status="ok",
            summary=str(yt_info.get("version") or "Available"),
            detail=dict(yt_info),
        )
    else:
        yt_comp = _make_component(
            comp_id="yt_dlp",
            category="tools",
            label="yt-dlp",
            status="degraded",
            summary="yt-dlp not found",
            hint="Install yt-dlp for YouTube/Twitch/Kick URL ingestion",
            detail=dict(yt_info),
        )

    ae_info = tools_map.get("auto_editor") if isinstance(tools_map.get("auto_editor"), dict) else {}
    if ae_info.get("ok"):
        ae_comp = _make_component(
            comp_id="auto_editor",
            category="tools",
            label="auto-editor",
            status="ok",
            summary=str(ae_info.get("version") or "Available"),
            detail=dict(ae_info),
        )
    else:
        ae_comp = _make_component(
            comp_id="auto_editor",
            category="tools",
            label="auto-editor",
            status="degraded",
            summary="auto-editor not found",
            hint="Install auto-editor for optional silence trimming",
            detail=dict(ae_info),
        )

    tw_cli = str(env.get("twitch_downloader_cli") or "").strip()
    if tw_cli:
        tw_comp = _make_component(
            comp_id="twitch_cli",
            category="tools",
            label="TwitchDownloaderCLI",
            status="ok",
            summary="Available",
            detail={"path": tw_cli},
        )
    else:
        tw_comp = _make_component(
            comp_id="twitch_cli",
            category="tools",
            label="TwitchDownloaderCLI",
            status="disabled",
            summary="Not installed (optional)",
            hint="Install TwitchDownloaderCLI for Twitch VOD chat velocity scoring",
            detail={"path": ""},
        )

    hf_info = tools_map.get("hyperframes") if isinstance(tools_map.get("hyperframes"), dict) else {}
    if hf_info.get("ok"):
        hf_comp = _make_component(
            comp_id="hyperframes",
            category="tools",
            label="HyperFrames CLI",
            status="ok",
            summary=str(hf_info.get("version") or "Available"),
            detail=dict(hf_info),
        )
    else:
        hf_comp = _make_component(
            comp_id="hyperframes",
            category="tools",
            label="HyperFrames CLI",
            status="disabled",
            summary="Not installed (optional)",
            hint="Install HyperFrames CLI for motion-graphics hook overlays",
            detail=dict(hf_info),
        )

    # --- Category: storage (3) ---
    free_values = [
        p["free_gb"]
        for p in resolved_paths.values()
        if isinstance(p.get("free_gb"), (int, float))
    ]
    min_free_gb = min(free_values) if free_values else None
    work_writable = bool(resolved_paths["work_dir"]["writable"])
    out_writable = bool(resolved_paths["output_dir"]["writable"])
    in_writable = bool(resolved_paths["input_dir"]["writable"])
    writable_count = int(in_writable) + int(work_writable) + int(out_writable)

    config_exists = eff_cfg_path.is_file()
    if eff_cfg_path.exists():
        config_writable = config_exists and bool(os.access(eff_cfg_path, os.W_OK))
    else:
        cfg_anchor = _nearest_existing_path(eff_cfg_path)
        config_writable = bool(cfg_anchor is not None and os.access(cfg_anchor, os.W_OK))

    if config_exists:
        cfg_status_label = "config.json writable" if config_writable else "config.json read-only"
    else:
        cfg_status_label = "config.json not yet created" if config_writable else "config.json not writable"

    if not work_writable or not out_writable:
        dir_status = "down"
        dir_summary = f"{writable_count}/3 folders writable (work/output read-only) · {cfg_status_label}"
        dir_hint = "Fix directory permissions or update paths in Studio Settings"
    elif not in_writable:
        dir_status = "degraded"
        dir_summary = f"{writable_count}/3 folders writable (input read-only) · {cfg_status_label}"
        dir_hint = "Check permissions on paths.input_dir"
    elif not config_writable:
        dir_status = "degraded"
        dir_summary = f"{writable_count}/3 folders writable · {cfg_status_label}"
        dir_hint = f"Check write permissions on {eff_cfg_path}"
    elif min_free_gb is not None and min_free_gb < 2.0:
        dir_status = "degraded"
        dir_summary = f"Low disk space ({min_free_gb:.2f} GB free) · {cfg_status_label}"
        dir_hint = "Free up disk space or move work_dir/output_dir to a larger volume"
    else:
        dir_status = "ok"
        space_part = f" ({min_free_gb:.1f} GB free)" if min_free_gb is not None else ""
        dir_summary = f"{writable_count}/3 folders writable{space_part} · {cfg_status_label}"
        dir_hint = ""

    storage_dirs_comp = _make_component(
        comp_id="storage_dirs",
        category="storage",
        label="Studio Directories",
        status=dir_status,
        summary=dir_summary,
        hint=dir_hint,
        detail={
            "config_path": str(eff_cfg_path),
            "config_exists": config_exists,
            "config_writable": config_writable,
            "min_free_gb": min_free_gb,
            "paths": resolved_paths,
        },
    )

    det_info = models_map.get("det") if isinstance(models_map.get("det"), dict) else {}
    seg_info = models_map.get("seg") if isinstance(models_map.get("seg"), dict) else {}
    det_cached = bool(det_info.get("cached"))
    seg_cached = bool(seg_info.get("cached"))
    if det_cached and seg_cached:
        models_status = "ok"
        models_summary = "Detection & segmentation weights cached"
        models_hint = ""
    elif det_cached or seg_cached:
        models_status = "degraded"
        models_summary = "Partial YOLO weights cached"
        models_hint = "Missing YOLO model weights will auto-download on first reframe run"
    else:
        models_status = "degraded"
        models_summary = "YOLO weights not cached yet"
        models_hint = "Weights will auto-download on first reframe run"
    models_comp = _make_component(
        comp_id="yolo_models",
        category="storage",
        label="YOLO Reframe Models",
        status=models_status,
        summary=models_summary,
        hint=models_hint,
        detail={"det": det_info, "seg": seg_info},
    )

    fonts_dir = env.get("fonts_dir")
    if fonts_dir:
        fonts_comp = _make_component(
            comp_id="fonts",
            category="storage",
            label="Caption Fonts",
            status="ok",
            summary="Caption fonts ready",
            detail={"fonts_dir": str(fonts_dir)},
        )
    else:
        fonts_comp = _make_component(
            comp_id="fonts",
            category="storage",
            label="Caption Fonts",
            status="degraded",
            summary="Bundled caption fonts not found",
            hint="Verify assets/fonts directory or reinstall quik-clip-mcp",
            detail={"fonts_dir": None},
        )

    components: list[dict[str, Any]] = [
        studio_comp,
        mcp_comp,
        sqlite_comp,
        llm_comp,
        gpu_comp,
        enc_comp,
        whisper_comp,
        ffmpeg_comp,
        ffprobe_comp,
        yt_comp,
        ae_comp,
        tw_comp,
        hf_comp,
        storage_dirs_comp,
        models_comp,
        fonts_comp,
    ]

    if any(c["status"] == "down" for c in components if c["id"] in CRITICAL_COMPONENT_IDS):
        overall = "down"
    elif any(c["status"] in ("degraded", "down") for c in components):
        overall = "degraded"
    else:
        overall = "ok"

    return {
        "ok": True,
        "overall": overall,
        "checked_at": _utc_now(),
        "version": str(env.get("version") or get_version()),
        "install_mode": str(env.get("install_mode") or get_install_mode()),
        "mcp": mcp,
        "components": components,
    }
