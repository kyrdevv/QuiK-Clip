"""Reusable campaign / bounty profile loader, validator, and watermark filter builder.

Stdlib-only module with zero stdout writes and zero mutable module-level state.
"""

from __future__ import annotations

import copy
import json
import math
import os
import re
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .paths import resolve_campaign_dirs

VALID_WATERMARK_POSITIONS: tuple[str, ...] = (
    "top-left",
    "top-right",
    "bottom-left",
    "bottom-right",
    "top-center",
    "bottom-center",
)

VALID_CAMPAIGN_MODES: tuple[str, ...] = (
    "split",
    "blur",
    "pip",
    "greenscreen",
    "track",
    "dual",
    "dynamic",
)

VALID_CENSOR_AUDIO_MODES: tuple[str, ...] = ("none", "mute", "bleep")

_CAMPAIGN_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z")
_MIN_WATERMARK_SCALE = 0.03
_MAX_WATERMARK_SCALE = 0.60
_DURATION_TOLERANCE_SEC = 0.05


def log_err(msg: str) -> None:
    """Write diagnostic warnings to stderr only so stdio MCP remains uncorrupted."""
    sys.stderr.write(f"{msg.rstrip()}\n")
    sys.stderr.flush()


@dataclass(frozen=True)
class WatermarkSpec:
    """Static PNG watermark placement and styling specification."""

    path: str = ""
    position: str = "top-right"
    scale: float = 0.18
    opacity: float = 0.85
    margin_x: int = 36
    margin_y: int = 120


@dataclass(frozen=True)
class CampaignProfile:
    """Reusable campaign / bounty profile configuration."""

    name: str
    description: str = ""
    source_path: str = ""
    watermark: WatermarkSpec | None = None
    hashtags: tuple[str, ...] = ()
    max_hashtags: int | None = None
    post_description: str | None = None
    post_extra_lines: tuple[str, ...] | None = None
    handle: str | None = None
    min_duration_sec: float | None = None
    max_duration_sec: float | None = None
    clip_len_sec: float | None = None
    strict_duration: bool = False
    censor: dict[str, Any] | None = None
    mode: str | None = None
    caption_style: str | None = None
    safe_zone: str | None = None
    bg_preset: str | None = None
    export_kits: bool | None = None
    overrides: dict[str, Any] = field(default_factory=dict)


def validate_campaign_name(name: str) -> str:
    """Validate a campaign identifier, rejecting path traversal and unsafe characters."""
    if not isinstance(name, str):
        raise ValueError("Campaign name must be a string")
    if "\x00" in name or "/" in name or "\\" in name or ".." in name:
        raise ValueError(
            f"Invalid campaign name {name!r}: path separators, '..', and null bytes are not allowed"
        )
    if not _CAMPAIGN_NAME_RE.match(name):
        raise ValueError(
            f"Invalid campaign name {name!r}: must match ^[A-Za-z0-9][A-Za-z0-9._-]{{0,63}}$"
        )
    return name


def _parse_float(value: Any, field_name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"Campaign field '{field_name}' must be a number, got {type(value).__name__}")
    out = float(value)
    if not math.isfinite(out):
        raise ValueError(f"Campaign field '{field_name}' must be finite")
    return out


def _parse_int(value: Any, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"Campaign field '{field_name}' must be an integer, got {type(value).__name__}")
    return int(value)


def _parse_bool(value: Any, field_name: str) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"Campaign field '{field_name}' must be a boolean, got {type(value).__name__}")
    return value


def _parse_optional_str(data: dict[str, Any], key: str) -> str | None:
    if key not in data or data[key] is None:
        return None
    val = data[key]
    if not isinstance(val, str):
        raise ValueError(f"Campaign field '{key}' must be a string, got {type(val).__name__}")
    return val


def _resolve_watermark_path(
    raw_path: str,
    profile_file: Path,
    root_dir: Path | None,
    *,
    search_dir: Path | None = None,
    allow_file_path: bool = True,
) -> str:
    cleaned = raw_path.strip()
    if not cleaned:
        return ""
    wm_p = Path(cleaned).expanduser()

    allowed_roots: list[Path] = []
    if not allow_file_path:
        base_dir = search_dir.resolve() if search_dir is not None else profile_file.parent.resolve()
        allowed_roots.append(base_dir)
        if root_dir is not None:
            resolved_root = Path(root_dir).expanduser().resolve()
            if resolved_root not in allowed_roots:
                allowed_roots.append(resolved_root)

    def _within_allowed(resolved: Path) -> bool:
        return any(resolved.is_relative_to(ar) for ar in allowed_roots)

    if wm_p.is_absolute():
        if not allow_file_path:
            if wm_p.is_symlink():
                raise ValueError("Campaign watermark.path cannot be a symlink")
            resolved_abs = wm_p.resolve()
            if not _within_allowed(resolved_abs):
                raise ValueError("Campaign watermark.path escapes allowed directories")
            return str(resolved_abs)
        return str(wm_p.resolve())

    raw_profile_cand = profile_file.parent / wm_p
    cand_profile = raw_profile_cand.resolve()
    if not allow_file_path and raw_profile_cand.is_symlink():
        raise ValueError("Campaign watermark.path cannot be a symlink")
    if cand_profile.exists():
        if not allow_file_path and not _within_allowed(cand_profile):
            raise ValueError("Campaign watermark.path escapes allowed directories")
        return str(cand_profile)

    cand_root: Path | None = None
    if root_dir is not None:
        raw_root_cand = Path(root_dir).expanduser().resolve() / wm_p
        cand_root = raw_root_cand.resolve()
        if not allow_file_path and raw_root_cand.is_symlink():
            raise ValueError("Campaign watermark.path cannot be a symlink")
        if cand_root.exists():
            if not allow_file_path and not _within_allowed(cand_root):
                raise ValueError("Campaign watermark.path escapes allowed directories")
            return str(cand_root)

    if not allow_file_path:
        profile_ok = _within_allowed(cand_profile)
        root_ok = cand_root is not None and _within_allowed(cand_root)
        if not (profile_ok or root_ok):
            raise ValueError("Campaign watermark.path escapes allowed directories")

    return os.path.normpath(cleaned)


def _parse_watermark(
    raw: Any,
    profile_file: Path,
    root_dir: Path | None,
    *,
    search_dir: Path | None = None,
    allow_file_path: bool = True,
) -> WatermarkSpec | None:
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ValueError(f"Campaign field 'watermark' must be an object, got {type(raw).__name__}")

    raw_path = raw.get("path", "")
    if raw_path is None:
        raw_path = ""
    if not isinstance(raw_path, str):
        raise ValueError("Campaign field 'watermark.path' must be a string")
    resolved_path = _resolve_watermark_path(
        raw_path,
        profile_file,
        root_dir,
        search_dir=search_dir,
        allow_file_path=allow_file_path,
    )

    raw_pos = raw.get("position", WatermarkSpec.position)
    if not isinstance(raw_pos, str):
        raise ValueError("Campaign field 'watermark.position' must be a string")
    position = raw_pos.strip().lower()
    if position not in VALID_WATERMARK_POSITIONS:
        raise ValueError(
            f"Invalid watermark.position {position!r}. Must be one of {VALID_WATERMARK_POSITIONS}"
        )

    scale = _parse_float(raw.get("scale", WatermarkSpec.scale), "watermark.scale")
    if not (_MIN_WATERMARK_SCALE <= scale <= _MAX_WATERMARK_SCALE):
        raise ValueError(
            f"Invalid watermark.scale {scale}: must be between {_MIN_WATERMARK_SCALE} and {_MAX_WATERMARK_SCALE}"
        )

    opacity = _parse_float(raw.get("opacity", WatermarkSpec.opacity), "watermark.opacity")
    if not (0.0 <= opacity <= 1.0):
        raise ValueError(f"Invalid watermark.opacity {opacity}: must be between 0.0 and 1.0")

    margin_x = _parse_int(raw.get("margin_x", WatermarkSpec.margin_x), "watermark.margin_x")
    if margin_x < 0:
        raise ValueError(f"Invalid watermark.margin_x {margin_x}: must be >= 0")

    margin_y = _parse_int(raw.get("margin_y", WatermarkSpec.margin_y), "watermark.margin_y")
    if margin_y < 0:
        raise ValueError(f"Invalid watermark.margin_y {margin_y}: must be >= 0")

    return WatermarkSpec(
        path=resolved_path,
        position=position,
        scale=scale,
        opacity=opacity,
        margin_x=margin_x,
        margin_y=margin_y,
    )


def _profile_from_dict(
    data: dict[str, Any],
    profile_file: Path,
    root_dir: Path | None = None,
    *,
    search_dir: Path | None = None,
    allow_file_path: bool = True,
) -> CampaignProfile:
    if not isinstance(data, dict):
        raise ValueError(f"Campaign profile must be a JSON/TOML object: {profile_file}")

    raw_name = data.get("name")
    if raw_name is not None:
        name = validate_campaign_name(str(raw_name))
    else:
        name = validate_campaign_name(profile_file.stem)

    description = str(data.get("description") or "")
    watermark = _parse_watermark(
        data.get("watermark"),
        profile_file,
        root_dir,
        search_dir=search_dir,
        allow_file_path=allow_file_path,
    )

    raw_hashtags = data.get("hashtags")
    if raw_hashtags is None:
        hashtags: tuple[str, ...] = ()
    elif isinstance(raw_hashtags, (list, tuple)):
        hashtags = tuple(str(x).strip() for x in raw_hashtags if str(x).strip())
    elif isinstance(raw_hashtags, str):
        hashtags = tuple(t.strip() for t in raw_hashtags.replace(",", " ").split() if t.strip())
    else:
        raise ValueError("Campaign field 'hashtags' must be a list of strings")

    max_hashtags: int | None = None
    if "max_hashtags" in data and data["max_hashtags"] is not None:
        max_hashtags = _parse_int(data["max_hashtags"], "max_hashtags")
        if max_hashtags < 1:
            raise ValueError(f"Invalid max_hashtags {max_hashtags}: must be >= 1")

    post_description = _parse_optional_str(data, "post_description")

    post_extra_lines: tuple[str, ...] | None = None
    if "post_extra_lines" in data and data["post_extra_lines"] is not None:
        raw_extra = data["post_extra_lines"]
        if isinstance(raw_extra, str):
            post_extra_lines = (raw_extra,) if raw_extra.strip() else ()
        elif isinstance(raw_extra, (list, tuple)):
            post_extra_lines = tuple(str(x) for x in raw_extra)
        else:
            raise ValueError("Campaign field 'post_extra_lines' must be a list of strings")

    handle = _parse_optional_str(data, "handle")
    if handle is not None:
        handle = handle.strip()

    min_duration_sec: float | None = None
    if "min_duration_sec" in data and data["min_duration_sec"] is not None:
        min_duration_sec = _parse_float(data["min_duration_sec"], "min_duration_sec")
        if min_duration_sec <= 0.0:
            raise ValueError(f"Invalid min_duration_sec {min_duration_sec}: must be > 0")

    max_duration_sec: float | None = None
    if "max_duration_sec" in data and data["max_duration_sec"] is not None:
        max_duration_sec = _parse_float(data["max_duration_sec"], "max_duration_sec")
        if max_duration_sec <= 0.0:
            raise ValueError(f"Invalid max_duration_sec {max_duration_sec}: must be > 0")

    if (
        min_duration_sec is not None
        and max_duration_sec is not None
        and min_duration_sec > max_duration_sec
    ):
        raise ValueError(
            f"Invalid duration bounds: min_duration_sec ({min_duration_sec}) "
            f"must be <= max_duration_sec ({max_duration_sec})"
        )

    clip_len_sec: float | None = None
    if "clip_len_sec" in data and data["clip_len_sec"] is not None:
        clip_len_sec = _parse_float(data["clip_len_sec"], "clip_len_sec")
        if clip_len_sec <= 0.0:
            raise ValueError(f"Invalid clip_len_sec {clip_len_sec}: must be > 0")

    strict_duration = False
    if "strict_duration" in data and data["strict_duration"] is not None:
        strict_duration = _parse_bool(data["strict_duration"], "strict_duration")

    censor: dict[str, Any] | None = None
    if "censor" in data and data["censor"] is not None:
        if not isinstance(data["censor"], dict):
            raise ValueError("Campaign field 'censor' must be an object")
        censor = copy.deepcopy(data["censor"])
        if "audio_mode" in censor and censor["audio_mode"] is not None:
            if not isinstance(censor["audio_mode"], str):
                raise ValueError("Campaign field 'censor.audio_mode' must be a string")
            norm_am = censor["audio_mode"].strip().lower()
            if norm_am not in VALID_CENSOR_AUDIO_MODES:
                raise ValueError(
                    f"Invalid campaign censor.audio_mode {norm_am!r}. Must be one of {VALID_CENSOR_AUDIO_MODES}"
                )
            censor["audio_mode"] = norm_am

    mode = _parse_optional_str(data, "mode")
    if mode is not None:
        mode = mode.strip().lower()
        if not mode:
            mode = None
        elif mode not in VALID_CAMPAIGN_MODES:
            raise ValueError(
                f"Invalid campaign mode {mode!r}. Must be one of {VALID_CAMPAIGN_MODES}"
            )
    caption_style = _parse_optional_str(data, "caption_style")
    if caption_style is not None:
        caption_style = caption_style.strip()
    safe_zone = _parse_optional_str(data, "safe_zone")
    if safe_zone is not None:
        safe_zone = safe_zone.strip()
    bg_preset = _parse_optional_str(data, "bg_preset")
    if bg_preset is not None:
        bg_preset = bg_preset.strip()

    export_kits: bool | None = None
    if "export_kits" in data and data["export_kits"] is not None:
        export_kits = _parse_bool(data["export_kits"], "export_kits")

    overrides: dict[str, Any] = {}
    if "overrides" in data and data["overrides"] is not None:
        if not isinstance(data["overrides"], dict):
            raise ValueError("Campaign field 'overrides' must be an object")
        overrides = copy.deepcopy(data["overrides"])
        if not allow_file_path:
            ov_ren = overrides.get("render")
            if isinstance(ov_ren, dict) and isinstance(ov_ren.get("watermark"), dict):
                ov_wm = ov_ren["watermark"]
                if "path" in ov_wm and ov_wm["path"] is not None:
                    if not isinstance(ov_wm["path"], str):
                        raise ValueError("Campaign field 'overrides.render.watermark.path' must be a string")
                    ov_wm["path"] = _resolve_watermark_path(
                        ov_wm["path"],
                        profile_file,
                        root_dir,
                        search_dir=search_dir,
                        allow_file_path=False,
                    )

    return CampaignProfile(
        name=name,
        description=description,
        source_path=str(profile_file.resolve()),
        watermark=watermark,
        hashtags=hashtags,
        max_hashtags=max_hashtags,
        post_description=post_description,
        post_extra_lines=post_extra_lines,
        handle=handle,
        min_duration_sec=min_duration_sec,
        max_duration_sec=max_duration_sec,
        clip_len_sec=clip_len_sec,
        strict_duration=strict_duration,
        censor=censor,
        mode=mode,
        caption_style=caption_style,
        safe_zone=safe_zone,
        bg_preset=bg_preset,
        export_kits=export_kits,
        overrides=overrides,
    )


def _load_campaign_file(
    profile_file: Path,
    root_dir: Path | None = None,
    *,
    search_dir: Path | None = None,
    allow_file_path: bool = True,
) -> CampaignProfile:
    suffix = profile_file.suffix.lower()
    raw_text = profile_file.read_text(encoding="utf-8")
    if suffix == ".json":
        payload = json.loads(raw_text)
    elif suffix == ".toml":
        payload = tomllib.loads(raw_text)
    else:
        raise ValueError(f"Unsupported campaign file format {suffix!r}: expected .json or .toml")
    return _profile_from_dict(
        payload,
        profile_file,
        root_dir=root_dir,
        search_dir=search_dir,
        allow_file_path=allow_file_path,
    )


def list_campaigns(root_dir: Path | None = None) -> list[dict[str, Any]]:
    """Scan campaign search directories and return sorted metadata summaries.

    Higher-priority directories shadow lower-priority files of the same name.
    Within the same directory, ``.json`` takes precedence over ``.toml``.
    Malformed or symlinked files are skipped with a stderr warning.
    """
    seen_stems: set[str] = set()
    seen_names: set[str] = set()
    entries: list[dict[str, Any]] = []

    for search_dir in resolve_campaign_dirs(root_dir):
        if not search_dir.is_dir():
            continue
        resolved_dir = search_dir.resolve()
        for ext in (".json", ".toml"):
            for cand in sorted(search_dir.glob(f"*{ext}")):
                if cand.is_symlink():
                    log_err(f"[warn] skipping symlink campaign file {cand}")
                    continue
                try:
                    resolved_cand = cand.resolve()
                except OSError as exc:
                    log_err(f"[warn] skipping unreadable campaign file {cand}: {exc}")
                    continue
                if not resolved_cand.is_relative_to(resolved_dir) or not resolved_cand.is_file():
                    log_err(f"[warn] skipping campaign file outside search directory {cand}")
                    continue
                stem = cand.stem
                if stem in seen_stems:
                    continue
                try:
                    validate_campaign_name(stem)
                except ValueError as exc:
                    log_err(f"[warn] skipping campaign file with invalid name {cand}: {exc}")
                    continue
                try:
                    profile = _load_campaign_file(
                        resolved_cand,
                        root_dir=root_dir,
                        search_dir=resolved_dir,
                    )
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, tomllib.TOMLDecodeError) as exc:
                    log_err(f"[warn] skipping malformed campaign profile {cand}: {exc}")
                    continue
                if profile.name in seen_names:
                    seen_stems.add(stem)
                    continue
                seen_stems.add(stem)
                seen_names.add(profile.name)
                entries.append(
                    {
                        "name": profile.name,
                        "description": profile.description,
                        "strict_duration": profile.strict_duration,
                        "has_watermark": bool(profile.watermark is not None and bool(profile.watermark.path)),
                        "censor_enabled": bool(isinstance(profile.censor, dict) and profile.censor.get("enabled")),
                        "source_path": profile.source_path,
                    }
                )

    entries.sort(key=lambda item: item["name"])
    return entries


def load_campaign(
    name_or_path: str,
    *,
    root_dir: Path | None = None,
    allow_file_path: bool = True,
) -> CampaignProfile:
    """Load and validate a campaign profile by name or (when permitted) direct file path."""
    if not isinstance(name_or_path, str) or not name_or_path.strip() or "\x00" in name_or_path:
        raise ValueError(f"Invalid campaign name or path: {name_or_path!r}")

    has_sep = "/" in name_or_path or "\\" in name_or_path
    has_ext = name_or_path.lower().endswith((".json", ".toml"))

    if not allow_file_path and (has_sep or ".." in name_or_path):
        raise ValueError(
            f"File paths and traversal sequences are not allowed for campaign lookup: {name_or_path!r}"
        )

    if allow_file_path and (has_sep or has_ext):
        cand = Path(name_or_path).expanduser()
        if cand.is_file():
            if cand.suffix.lower() not in (".json", ".toml"):
                raise ValueError(f"Unsupported campaign file format (expected .json or .toml): {cand}")
            return _load_campaign_file(cand, root_dir=root_dir, allow_file_path=True)
        if has_ext:
            raise FileNotFoundError(f"Campaign profile file not found: {cand}")

    name = validate_campaign_name(name_or_path)
    search_dirs = resolve_campaign_dirs(root_dir)
    for search_dir in search_dirs:
        resolved_dir = search_dir.resolve()
        for ext in (".json", ".toml"):
            cand = search_dir / f"{name}{ext}"
            if cand.is_symlink():
                raise ValueError(f"Symlink campaign profile is not allowed: {name!r}")
            if cand.is_file():
                resolved_cand = cand.resolve()
                if not resolved_cand.is_relative_to(resolved_dir):
                    raise ValueError(f"Campaign profile escapes search directory: {name!r}")
                return _load_campaign_file(
                    resolved_cand,
                    root_dir=root_dir,
                    search_dir=resolved_dir,
                    allow_file_path=allow_file_path,
                )

    if not allow_file_path:
        raise FileNotFoundError(f"Campaign profile '{name}' not found")
    searched = ", ".join(str(d) for d in search_dirs)
    raise FileNotFoundError(f"Campaign profile '{name}' not found (searched: {searched})")


def _deep_merge(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for k, v in patch.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def campaign_to_overrides(profile: CampaignProfile) -> dict[str, Any]:
    """Convert a CampaignProfile into a nested Config-compatible override dictionary.

    Starts from a deep copy of ``profile.overrides`` and applies explicitly set
    (non-None / non-empty) typed campaign fields on top.
    """
    out: dict[str, Any] = copy.deepcopy(profile.overrides) if profile.overrides else {}

    def _set(section: str, key: str, value: Any) -> None:
        sec = out.get(section)
        if not isinstance(sec, dict):
            sec = {}
            out[section] = sec
        sec[key] = value

    if profile.watermark is not None and profile.watermark.path:
        wm = profile.watermark
        _set(
            "render",
            "watermark",
            {
                "path": wm.path,
                "position": wm.position,
                "scale": wm.scale,
                "opacity": wm.opacity,
                "margin_x": wm.margin_x,
                "margin_y": wm.margin_y,
            },
        )
    if profile.hashtags:
        _set("render", "default_hashtags", list(profile.hashtags))
    if profile.max_hashtags is not None:
        _set("render", "max_hashtags", int(profile.max_hashtags))
    if profile.post_description is not None and profile.post_description != "":
        _set("render", "post_description", profile.post_description)
    if profile.post_extra_lines:
        _set("render", "post_extra_lines", list(profile.post_extra_lines))

    if profile.handle:
        _set("reframe", "handle", profile.handle)
    if profile.mode:
        _set("reframe", "default_mode", profile.mode)

    if profile.caption_style:
        _set("captions", "preset", profile.caption_style)
    if profile.safe_zone:
        _set("captions", "safe_zone", profile.safe_zone)

    if profile.bg_preset:
        _set("bg_music", "preset", profile.bg_preset)

    if profile.min_duration_sec is not None:
        _set("detection", "min_duration_sec", float(profile.min_duration_sec))
    if profile.max_duration_sec is not None:
        _set("detection", "max_duration_sec", float(profile.max_duration_sec))
    if profile.clip_len_sec is not None:
        _set("detection", "clip_len_sec", float(profile.clip_len_sec))
    if profile.strict_duration:
        _set("detection", "strict_duration", True)

    if profile.censor:
        if isinstance(out.get("censor"), dict):
            out["censor"] = _deep_merge(out["censor"], profile.censor)
        else:
            out["censor"] = copy.deepcopy(profile.censor)

    return out


def enforce_strict_duration(
    start: float,
    end: float,
    *,
    min_duration_sec: float,
    max_duration_sec: float,
    strict: bool,
) -> tuple[float, float]:
    """Validate clip duration bounds when strict=True, with a 50ms tolerance."""
    s = float(start)
    e = float(end)
    if strict:
        dur = e - s
        min_d = float(min_duration_sec)
        max_d = float(max_duration_sec)
        if dur < (min_d - _DURATION_TOLERANCE_SEC):
            raise ValueError(
                f"Clip duration {dur:.2f}s is shorter than strict campaign minimum {min_d:.2f}s"
            )
        if dur > (max_d + _DURATION_TOLERANCE_SEC):
            raise ValueError(
                f"Clip duration {dur:.2f}s exceeds strict campaign maximum {max_d:.2f}s"
            )
    return (s, e)


def _norm_pad_label(label: str) -> str:
    """Normalize an FFmpeg filter pad label, accepting either '[v0]' or 'v0'."""
    cleaned = str(label).strip()
    if not cleaned:
        raise ValueError("FFmpeg filter pad label must be non-empty")
    inner = cleaned[1:-1] if (cleaned.startswith("[") and cleaned.endswith("]")) else cleaned.strip("[]")
    if not inner:
        raise ValueError(f"Invalid FFmpeg filter pad label: {label!r}")
    return f"[{inner}]"


def _wm_field(watermark: Any, name: str, default: Any) -> Any:
    if isinstance(watermark, dict):
        return watermark.get(name, default)
    return getattr(watermark, name, default)


def build_watermark_filter(
    watermark: WatermarkSpec | Any,
    wm_input_idx: int,
    cur_label: str,
    out_label: str,
    *,
    out_w: int = 1080,
    out_h: int = 1920,
) -> str:
    """Build an FFmpeg filter_complex segment scaling and overlaying a PNG watermark.

    Accepts ``cur_label`` and ``out_label`` either with or without surrounding brackets
    (e.g. ``"[v0]"`` or ``"v0"``) and normalizes both to bracketed pad labels.
    """
    _ = out_h  # Reserved for caller symmetry; overlay expressions use FFmpeg frame H/h.
    if int(wm_input_idx) < 0:
        raise ValueError(f"wm_input_idx must be >= 0, got {wm_input_idx}")
    if int(out_w) <= 0 or int(out_h) <= 0:
        raise ValueError(f"Output dimensions must be positive, got {out_w}x{out_h}")

    _ = str(_wm_field(watermark, "path", "") or "")
    position = str(_wm_field(watermark, "position", WatermarkSpec.position) or "").strip().lower()
    if position not in VALID_WATERMARK_POSITIONS:
        raise ValueError(
            f"Invalid watermark position {position!r}. Must be one of {VALID_WATERMARK_POSITIONS}"
        )

    scale = _parse_float(_wm_field(watermark, "scale", WatermarkSpec.scale), "watermark.scale")
    if not (_MIN_WATERMARK_SCALE <= scale <= _MAX_WATERMARK_SCALE):
        raise ValueError(
            f"Invalid watermark scale {scale}: must be between {_MIN_WATERMARK_SCALE} and {_MAX_WATERMARK_SCALE}"
        )

    opacity = _parse_float(_wm_field(watermark, "opacity", WatermarkSpec.opacity), "watermark.opacity")
    if not (0.0 <= opacity <= 1.0):
        raise ValueError(f"Invalid watermark opacity {opacity}: must be between 0.0 and 1.0")

    mx = _parse_int(_wm_field(watermark, "margin_x", WatermarkSpec.margin_x), "watermark.margin_x")
    my = _parse_int(_wm_field(watermark, "margin_y", WatermarkSpec.margin_y), "watermark.margin_y")
    if mx < 0 or my < 0:
        raise ValueError(f"Watermark margins must be >= 0, got ({mx}, {my})")

    wm_w = max(16, int(round(int(out_w) * scale)))

    if position == "top-left":
        wx, wy = f"{mx}", f"{my}"
    elif position == "top-right":
        wx, wy = f"W-w-{mx}", f"{my}"
    elif position == "bottom-left":
        wx, wy = f"{mx}", f"H-h-{my}"
    elif position == "bottom-right":
        wx, wy = f"W-w-{mx}", f"H-h-{my}"
    elif position == "top-center":
        wx, wy = "(W-w)/2", f"{my}"
    else:  # bottom-center
        wx, wy = "(W-w)/2", f"H-h-{my}"

    in_lbl = _norm_pad_label(cur_label)
    out_lbl = _norm_pad_label(out_label)
    wm_idx = int(wm_input_idx)
    return (
        f"[{wm_idx}:v]scale={wm_w}:-1:flags=lanczos,format=rgba,colorchannelmixer=aa={opacity:.3f}[wm_layer];"
        f"{in_lbl}[wm_layer]overlay=x={wx}:y={wy}:eof_action=repeat:format=auto{out_lbl}"
    )
