"""Validated Studio configuration persistence, redaction, and path inspection."""

from __future__ import annotations

import copy
import json
import math
import os
import shutil
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .config import Config, apply_overrides, config_to_dict
from .paths import _atomic_write_bytes
from .render import CAPTION_PRESETS, SAFE_ZONE_PROFILES
from .renderers import (
    VALID_CODECS,
    VALID_ENCODERS,
    VALID_FALLBACK_ENCODERS,
    VALID_RENDERER_PROFILES,
    parse_gpu_devices,
)

KNOWN_CONFIG_SECTIONS: frozenset[str] = frozenset({
    "detection",
    "asr",
    "captions",
    "reframe",
    "bg_music",
    "render",
    "queue",
    "paths",
    "server",
    "censor",
    "llm",
})

_VALID_AUDIO_SAMPLE_RATES: frozenset[int] = frozenset({22050, 44100, 48000, 96000})
_VALID_SFX_PRESETS: tuple[str, ...] = ("subtle", "punchy", "none")
_VALID_TRANSPORTS: tuple[str, ...] = ("stdio", "streamable-http", "sse")
_VALID_REFRAME_MODES: tuple[str, ...] = (
    "split",
    "blur",
    "pip",
    "greenscreen",
    "track",
    "dual",
    "dynamic",
)
_VALID_CENSOR_AUDIO_MODES: tuple[str, ...] = ("none", "mute", "bleep")

_RESTART_CHECK_FIELDS: tuple[tuple[str, str, str], ...] = (
    ("queue.db_path", "queue", "db_path"),
    ("queue.max_workers", "queue", "max_workers"),
    ("server.transport", "server", "transport"),
    ("server.host", "server", "host"),
    ("server.port", "server", "port"),
    ("server.path", "server", "path"),
    ("server.stateless_http", "server", "stateless_http"),
    ("server.public_base_url", "server", "public_base_url"),
)


def resolve_config_path(cfg: Config, config_path: Path | str | None = None) -> Path:
    """Resolve target config.json path from explicit override or cfg.root_dir."""
    if config_path is not None and str(config_path).strip():
        return Path(config_path).expanduser().resolve()
    return cfg.root_dir / "config.json"


def redact_config_dict(cfg: Config) -> dict[str, Any]:
    """Serialize Config for UI/API consumption with server.api_keys stripped."""
    data = config_to_dict(cfg)
    server = data.get("server")
    if isinstance(server, dict):
        server.pop("api_keys", None)
        server["auth_enabled"] = bool(cfg.server.api_keys)
        server["api_key_count"] = len(cfg.server.api_keys)
    return data


def _nearest_existing_path(path: Path) -> Path | None:
    cur = path
    while True:
        if cur.exists():
            return cur
        parent = cur.parent
        if parent == cur:
            return None
        cur = parent


def inspect_studio_paths(cfg: Config) -> dict[str, dict[str, Any]]:
    """Inspect configured input/work/output directories for existence, writability, space, and file counts."""
    raw_map = {
        "input_dir": cfg.paths.input_dir,
        "work_dir": cfg.paths.work_dir,
        "output_dir": cfg.paths.output_dir,
    }
    out: dict[str, dict[str, Any]] = {}
    for key, raw_str in raw_map.items():
        resolved = cfg.resolve_path(raw_str)
        exists = resolved.exists()
        is_dir = resolved.is_dir()

        anchor = resolved if exists else _nearest_existing_path(resolved)
        if anchor is None:
            writable = False
            free_gb: float | None = None
        else:
            writable = bool(os.access(anchor, os.W_OK))
            if exists and not is_dir:
                writable = False
            try:
                usage = shutil.disk_usage(anchor)
                free_gb = round(usage.free / float(1024 ** 3), 2)
            except OSError:
                free_gb = None

        file_count: int | None = None
        if is_dir:
            try:
                file_count = sum(1 for entry in resolved.iterdir() if entry.is_file())
            except OSError:
                file_count = None

        out[key] = {
            "configured": raw_str,
            "resolved": str(resolved),
            "exists": exists,
            "is_dir": is_dir,
            "writable": writable,
            "free_gb": free_gb,
            "file_count": file_count,
        }
    return out


def _check_no_null_bytes(obj: Any, path: str = "") -> None:
    if isinstance(obj, str):
        if "\x00" in obj:
            label = path or "value"
            raise ValueError(f"Null byte not allowed in {label}")
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(k, str) and "\x00" in k:
                raise ValueError(f"Null byte not allowed in key under {path or 'root'}")
            sub = f"{path}.{k}" if path else str(k)
            _check_no_null_bytes(v, sub)
        return
    if isinstance(obj, (list, tuple)):
        for idx, item in enumerate(obj):
            _check_no_null_bytes(item, f"{path}[{idx}]")


def _require_int(val: Any, field: str, lo: int, hi: int, *, even: bool = False) -> int:
    if isinstance(val, bool) or not isinstance(val, int):
        raise ValueError(f"Invalid {field}: expected integer, got {val!r}")
    if val < lo or val > hi:
        raise ValueError(f"Invalid {field} {val}: must be between {lo} and {hi}")
    if even and (val % 2) != 0:
        raise ValueError(f"Invalid {field} {val}: must be an even integer")
    return val


def _require_finite_float(val: Any, field: str, lo: float, hi: float) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ValueError(f"Invalid {field}: expected number, got {val!r}")
    num = float(val)
    if not math.isfinite(num) or num < lo or num > hi:
        raise ValueError(f"Invalid {field} {val!r}: must be a finite number between {lo} and {hi}")
    return num


def _require_choice(val: Any, field: str, allowed: tuple[str, ...] | dict[str, Any], *, lower: bool = True) -> str:
    if not isinstance(val, str):
        raise ValueError(f"Invalid {field}: expected string, got {val!r}")
    norm = val.strip().lower() if lower else val.strip()
    if norm not in allowed:
        opts = tuple(allowed.keys()) if isinstance(allowed, dict) else allowed
        raise ValueError(f"Invalid {field} {val!r}: must be one of {opts}")
    return norm


def _validate_sanitized_updates(sanitized: dict[str, Any]) -> None:
    _check_no_null_bytes(sanitized)

    ren = sanitized.get("render")
    if isinstance(ren, dict):
        if "width" in ren:
            _require_int(ren["width"], "render.width", 240, 4320, even=True)
        if "height" in ren:
            _require_int(ren["height"], "render.height", 240, 4320, even=True)
        if "fps" in ren:
            _require_finite_float(ren["fps"], "render.fps", 1.0, 240.0)
        if "codec" in ren:
            ren["codec"] = _require_choice(ren["codec"], "render.codec", VALID_CODECS)
        if "encoder" in ren:
            ren["encoder"] = _require_choice(ren["encoder"], "render.encoder", VALID_ENCODERS)
        if "fallback_encoder" in ren:
            ren["fallback_encoder"] = _require_choice(
                ren["fallback_encoder"],
                "render.fallback_encoder",
                VALID_FALLBACK_ENCODERS,
            )
        if "renderer_profile" in ren:
            ren["renderer_profile"] = _require_choice(
                ren["renderer_profile"],
                "render.renderer_profile",
                VALID_RENDERER_PROFILES,
            )
        if "gpu_devices" in ren:
            ren["gpu_devices"] = list(parse_gpu_devices(ren["gpu_devices"]))
        if "cq" in ren:
            _require_int(ren["cq"], "render.cq", 0, 51)
        if "audio_sample_rate" in ren:
            rate = ren["audio_sample_rate"]
            if isinstance(rate, bool) or not isinstance(rate, int) or rate not in _VALID_AUDIO_SAMPLE_RATES:
                raise ValueError(
                    f"Invalid render.audio_sample_rate {rate!r}: must be one of {sorted(_VALID_AUDIO_SAMPLE_RATES)}"
                )
        if "render_workers" in ren:
            _require_int(ren["render_workers"], "render.render_workers", 1, 4)
        if "sfx_preset" in ren:
            ren["sfx_preset"] = _require_choice(ren["sfx_preset"], "render.sfx_preset", _VALID_SFX_PRESETS)

    queue = sanitized.get("queue")
    if isinstance(queue, dict):
        if "max_workers" in queue:
            _require_int(queue["max_workers"], "queue.max_workers", 1, 2)
        if "db_path" in queue:
            if not isinstance(queue["db_path"], str) or not queue["db_path"].strip():
                raise ValueError("Invalid queue.db_path: must be a non-empty string")

    paths = sanitized.get("paths")
    if isinstance(paths, dict):
        for pkey in ("input_dir", "work_dir", "output_dir"):
            if pkey in paths:
                if not isinstance(paths[pkey], str) or not paths[pkey].strip():
                    raise ValueError(f"Invalid paths.{pkey}: must be a non-empty string")

    srv = sanitized.get("server")
    if isinstance(srv, dict):
        if "port" in srv:
            _require_int(srv["port"], "server.port", 1, 65535)
        if "transport" in srv:
            srv["transport"] = _require_choice(
                srv["transport"],
                "server.transport",
                _VALID_TRANSPORTS,
                lower=False,
            )

    cap = sanitized.get("captions")
    if isinstance(cap, dict):
        if "preset" in cap:
            cap["preset"] = _require_choice(cap["preset"], "captions.preset", CAPTION_PRESETS)
        if "safe_zone" in cap:
            cap["safe_zone"] = _require_choice(cap["safe_zone"], "captions.safe_zone", SAFE_ZONE_PROFILES)

    ref = sanitized.get("reframe")
    if isinstance(ref, dict):
        if "default_mode" in ref:
            ref["default_mode"] = _require_choice(
                ref["default_mode"],
                "reframe.default_mode",
                _VALID_REFRAME_MODES,
            )

    cen = sanitized.get("censor")
    if isinstance(cen, dict):
        if "audio_mode" in cen:
            cen["audio_mode"] = _require_choice(
                cen["audio_mode"],
                "censor.audio_mode",
                _VALID_CENSOR_AUDIO_MODES,
            )

    llm = sanitized.get("llm")
    if isinstance(llm, dict):
        if "base_url" in llm:
            raw_url = llm["base_url"]
            if not isinstance(raw_url, str):
                raise ValueError(f"Invalid llm.base_url: expected string, got {raw_url!r}")
            cleaned = raw_url.strip()
            if cleaned:
                parsed = urlparse(cleaned)
                if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
                    raise ValueError(
                        f"Invalid llm.base_url {raw_url!r}: must be empty or an http:// / https:// URL with a host"
                    )
            llm["base_url"] = cleaned


def _read_on_disk_api_keys(target_path: Path) -> dict[str, dict[str, str]]:
    """Read server.api_keys directly from an existing config file without env injection."""
    if not target_path.is_file():
        return {}
    try:
        raw = json.loads(target_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(raw, dict):
        return {}
    srv = raw.get("server")
    if not isinstance(srv, dict):
        return {}
    raw_keys = srv.get("api_keys")
    if not isinstance(raw_keys, dict):
        return {}
    out: dict[str, dict[str, str]] = {}
    for tok, meta in raw_keys.items():
        if isinstance(meta, dict):
            out[str(tok)] = {"user_id": str(meta.get("user_id", "default"))}
    return out


def validate_and_save_config(
    cfg: Config,
    updates: dict[str, Any],
    *,
    config_path: Path | str | None = None,
    create_missing_dirs: bool = False,
) -> dict[str, Any]:
    """Validate partial/full config updates, preserve on-disk api_keys, and atomically save config.json."""
    if not isinstance(updates, dict):
        raise ValueError("Config updates must be a JSON object")

    sanitized: dict[str, Any] = {}
    for section, payload in updates.items():
        if not isinstance(section, str) or section not in KNOWN_CONFIG_SECTIONS:
            raise ValueError(f"Unknown config section: {section!r}")
        if not isinstance(payload, dict):
            raise ValueError(f"Config section {section!r} must be an object")
        sec_copy = copy.deepcopy(payload)
        if section == "server":
            if "api_keys" in sec_copy:
                raise ValueError("server.api_keys cannot be modified via dashboard")
            sec_copy.pop("auth_enabled", None)
            sec_copy.pop("api_key_count", None)
        sanitized[section] = sec_copy

    _validate_sanitized_updates(sanitized)

    try:
        new_cfg = apply_overrides(cfg, sanitized)
    except ValueError:
        raise
    except (TypeError, KeyError) as exc:
        raise ValueError(f"Invalid configuration value: {exc}") from exc

    target_path = resolve_config_path(new_cfg, config_path)
    on_disk_api_keys = _read_on_disk_api_keys(target_path)

    disk_dict = config_to_dict(new_cfg)
    disk_dict["server"]["api_keys"] = on_disk_api_keys

    serialized = (json.dumps(disk_dict, indent=2) + "\n").encode("utf-8")
    _atomic_write_bytes(target_path, serialized)

    if create_missing_dirs:
        for raw_dir in (
            new_cfg.paths.input_dir,
            new_cfg.paths.work_dir,
            new_cfg.paths.output_dir,
        ):
            new_cfg.resolve_path(raw_dir).mkdir(parents=True, exist_ok=True)

    restart_fields = [
        dotted
        for dotted, section, attr in _RESTART_CHECK_FIELDS
        if getattr(getattr(cfg, section), attr) != getattr(getattr(new_cfg, section), attr)
    ]

    return {
        "ok": True,
        "new_config": new_cfg,
        "saved_path": str(target_path),
        "restart_required": bool(restart_fields),
        "restart_fields": restart_fields,
        "config": redact_config_dict(new_cfg),
        "resolved_paths": inspect_studio_paths(new_cfg),
    }
