"""Typed dataclass configuration loader for dropzone_clipper."""

from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .campaigns import VALID_WATERMARK_POSITIONS
from .paths import get_data_root, resolve_model_path
from .renderers import VALID_CODECS, VALID_RENDERER_PROFILES, parse_gpu_devices

DEFAULT_ROOT_DIR = get_data_root()

DEFAULT_FILLER_WORDS: tuple[str, ...] = (
    "uh", "um", "umm", "uhh", "er", "ah", "yeah", "yep", "nah",
    "like", "bro", "chat", "wait", "so", "well", "okay", "ok", "yo",
    "hey", "man", "guys", "literally", "actually", "honestly", "right",
)


@dataclass(frozen=True)
class WeightsConfig:
    audio_zscore: float = 0.35
    chat_velocity: float = 0.40
    transcript_hooks: float = 0.25


@dataclass(frozen=True)
class DetectionConfig:
    max_clips: int = 0
    min_virality_score: float = 45.0
    highlight_top_k: int = 5
    min_duration_sec: float = 18.0
    max_duration_sec: float = 55.0
    clip_len_sec: float = 30.0
    pre_padding_sec: float = 5.0
    post_padding_sec: float = 4.0
    min_gap_sec: float = 45.0
    weights: WeightsConfig = field(default_factory=WeightsConfig)
    heatmap_weight: float = 0.65
    scene_weight: float = 0.25
    centroid_weight: float = 0.10
    snap_max_delta_sec: float = 1.0
    chat_bin_sec: float = 10.0
    chat_pre_roll_sec: float = 20.0
    chat_reaction_lag_sec: float = 3.0
    scene_threshold: float = 3.0
    min_scene_len: int = 30
    heatmap_lag_shift_sec: float = 4.0
    hook_keywords: tuple[str, ...] = (
        "no way",
        "clip that",
        "wait what",
        "clutch",
        "wtf",
    )
    filler_words: tuple[str, ...] = DEFAULT_FILLER_WORDS
    hook_fallback: str = "WAIT FOR IT"
    hook_max_chars: int = 34
    snap_to_sentence: bool = True
    voice_bookmarks_enabled: bool = True
    strict_duration: bool = False


@dataclass(frozen=True)
class AsrConfig:
    enabled: bool = True
    model: str = "large-v3-turbo"
    probe_model: str = "auto"
    device: str = "auto"
    compute_type: str = "int8_float16"
    vad_filter: bool = True
    no_speech_threshold: float = 0.6
    avg_logprob_min: float = -0.8
    hotwords: tuple[str, ...] = ()
    ocr_vocab: bool = True
    preprocess_speech: bool = False


@dataclass(frozen=True)
class CaptionsConfig:
    enabled: bool = True
    preset: str = "wordpop"
    font: str = "Fira Sans"
    font_size: int = 74
    hook_font_size: int = 58
    primary_color: str = "&H0000FFFF"
    secondary_color: str = "&H00FFFFFF"
    outline_color: str = "&H00000000"
    back_color: str = "&H80000000"
    outline: int = 6
    shadow: int = 2
    margin_l: int = 80
    margin_r: int = 150
    margin_v: int = 500
    hook_margin_v: int = 210
    max_words: int = 3
    max_gap_sec: float = 0.6
    uppercase: bool = True
    hook_duration_sec: float = 3.5
    safe_zone: str = "none"
    kinetic_bounce: bool = True
    export_srt: bool = True
    llm_proofread: bool = False
    credit_enabled: bool = True
    credit_text: str = ""
    credit_platform: str = "auto"


@dataclass(frozen=True)
class ReframeConfig:
    default_mode: str = "split"
    overlay: str = "none"
    handle: str = "@dropzoneclips"
    blur_radius: int = 36
    blur_brightness: float = -0.16
    track_sample_fps: int = 20
    shift_thresh: float = 160.0
    min_hold_sec: float = 0.75
    cutout_target_height: int = 430
    cutout_xy: tuple[str, str] = ("16", "H-h+6")
    cutout_batch_size: int = 32
    det_model: str = "./models/yolo11n.pt"
    seg_model: str = "./models/yolo11n-seg.pt"
    punch_zoom: bool = False
    punch_zoom_factor: float = 1.14
    logo_protect: bool = True


@dataclass(frozen=True)
class DuckingConfig:
    enabled: bool = True
    threshold: float = 0.03
    ratio: float = 8.0
    attack_ms: int = 50
    release_ms: int = 400


@dataclass(frozen=True)
class BgEqConfig:
    enabled: bool = True
    highpass_hz: int = 100
    lowpass_hz: int = 3200


@dataclass(frozen=True)
class AmbientFallbackConfig:
    enabled: bool = True
    type: str = "brown"
    volume: float = 0.035
    lowpass_hz: int = 450


@dataclass(frozen=True)
class BgPresetConfig:
    mood_dir: str = ""
    base_volume: float = 0.12
    highpass_hz: int = 100
    lowpass_hz: int = 3200
    ambient_type: str = "brown"
    ambient_volume: float = 0.03
    ducking_ratio: float = 8.0
    notes: str = ""


def default_bg_presets() -> dict[str, BgPresetConfig]:
    return {
        "chill_ukulele": BgPresetConfig(
            mood_dir="chill_ukulele",
            base_volume=0.11,
            highpass_hz=110,
            lowpass_hz=3200,
            ambient_type="brown",
            ambient_volume=0.03,
            ducking_ratio=8.0,
            notes="yung kai blue / acoustic ukulele vibe",
        ),
        "cozy_lofi": BgPresetConfig(
            mood_dir="cozy_lofi",
            base_volume=0.12,
            highpass_hz=100,
            lowpass_hz=3000,
            ambient_type="brown",
            ambient_volume=0.03,
            ducking_ratio=8.0,
            notes="Lukrembo / StreamBeats / massobeats vibe",
        ),
        "ambient_brown": BgPresetConfig(
            mood_dir="ambient_brown",
            base_volume=0.035,
            highpass_hz=60,
            lowpass_hz=450,
            ambient_type="brown",
            ambient_volume=0.035,
            ducking_ratio=4.0,
            notes="pure soft brown noise",
        ),
        "ambient_rain": BgPresetConfig(
            mood_dir="ambient_rain",
            base_volume=0.07,
            highpass_hz=140,
            lowpass_hz=2600,
            ambient_type="pink",
            ambient_volume=0.025,
            ducking_ratio=5.0,
            notes="soft rain / vinyl texture",
        ),
        "comedy_gaming": BgPresetConfig(
            mood_dir="comedy_gaming",
            base_volume=0.13,
            highpass_hz=120,
            lowpass_hz=3600,
            ambient_type="none",
            ambient_volume=0.0,
            ducking_ratio=9.0,
            notes="Kevin MacLeod Monkeys Spinning Monkeys / Sneaky Snitch vibe",
        ),
        "dreamy_ambient": BgPresetConfig(
            mood_dir="dreamy_ambient",
            base_volume=0.11,
            highpass_hz=100,
            lowpass_hz=2800,
            ambient_type="brown",
            ambient_volume=0.025,
            ducking_ratio=8.0,
            notes="soft pad / snowfall / guitar ambient",
        ),
    }


@dataclass(frozen=True)
class BgMusicConfig:
    enabled: bool = True
    track_dir: str = "./assets/music"
    selection: str = "random"
    track: str = ""
    preset: str = "chill_ukulele"
    base_volume: float = 0.12
    fade_in_sec: float = 1.5
    fade_out_sec: float = 2.0
    random_start_offset: bool = True
    normalize_track: bool = True
    eq: BgEqConfig = field(default_factory=BgEqConfig)
    ambient_fallback: AmbientFallbackConfig = field(default_factory=AmbientFallbackConfig)
    ducking: DuckingConfig = field(default_factory=DuckingConfig)
    presets: dict[str, BgPresetConfig] = field(default_factory=default_bg_presets)
    credit_in_meta: bool = True


def resolve_bg_music_config(bg: BgMusicConfig) -> BgMusicConfig:
    """Apply active preset values where explicit overrides were not set."""
    if not bg.preset or bg.preset not in bg.presets:
        return bg
    p = bg.presets[bg.preset]
    base_vol = p.base_volume if bg.base_volume == BgMusicConfig.base_volume else bg.base_volume
    hp_hz = p.highpass_hz if bg.eq.highpass_hz == BgEqConfig.highpass_hz else bg.eq.highpass_hz
    lp_hz = p.lowpass_hz if bg.eq.lowpass_hz == BgEqConfig.lowpass_hz else bg.eq.lowpass_hz
    amb_type = p.ambient_type if bg.ambient_fallback.type == AmbientFallbackConfig.type else bg.ambient_fallback.type
    amb_vol = p.ambient_volume if bg.ambient_fallback.volume == AmbientFallbackConfig.volume else bg.ambient_fallback.volume
    amb_lp = bg.ambient_fallback.lowpass_hz
    duck_ratio = p.ducking_ratio if bg.ducking.ratio == DuckingConfig.ratio else bg.ducking.ratio
    return BgMusicConfig(
        enabled=bg.enabled,
        track_dir=bg.track_dir,
        selection=bg.selection,
        track=bg.track,
        preset=bg.preset,
        base_volume=base_vol,
        fade_in_sec=bg.fade_in_sec,
        fade_out_sec=bg.fade_out_sec,
        random_start_offset=bg.random_start_offset,
        normalize_track=bg.normalize_track,
        eq=BgEqConfig(enabled=bg.eq.enabled, highpass_hz=hp_hz, lowpass_hz=lp_hz),
        ambient_fallback=AmbientFallbackConfig(
            enabled=bg.ambient_fallback.enabled,
            type=amb_type,
            volume=amb_vol,
            lowpass_hz=amb_lp,
        ),
        ducking=DuckingConfig(
            enabled=bg.ducking.enabled,
            threshold=bg.ducking.threshold,
            ratio=duck_ratio,
            attack_ms=bg.ducking.attack_ms,
            release_ms=bg.ducking.release_ms,
        ),
        presets=bg.presets,
        credit_in_meta=bg.credit_in_meta,
    )


@dataclass(frozen=True)
class WatermarkConfig:
    path: str = ""
    position: str = "top-right"
    scale: float = 0.18
    opacity: float = 0.85
    margin_x: int = 36
    margin_y: int = 120


@dataclass(frozen=True)
class RenderConfig:
    width: int = 1080
    height: int = 1920
    fps: int = 30
    codec: str = "h264"
    encoder: str = "auto"
    fallback_encoder: str = "libx264"
    renderer_profile: str = "auto"
    gpu_devices: tuple[int, ...] = ()
    cq: int = 25
    nvenc_preset: str = "p4"
    nvenc_tune: str = "hq"
    x264_preset: str = "veryfast"
    maxrate: str = "10M"
    bufsize: str = "20M"
    audio_bitrate: str = "192k"
    audio_sample_rate: int = 48000
    loudnorm_enabled: bool = True
    loudnorm_i: float = -14.0
    loudnorm_tp: float = -2.0
    loudnorm_lra: float = 11.0
    limiter_enabled: bool = True
    limiter_limit: float = 0.95
    default_hashtags: tuple[str, ...] = ("#shorts", "#gaming", "#clips")
    post_description: str = ""
    post_extra_lines: tuple[str, ...] = ()
    max_hashtags: int = 4
    render_workers: int = 1
    trim_silence: bool = False
    min_silence_sec: float = 0.7
    sfx_enabled: bool = False
    sfx_preset: str = "subtle"
    watermark: WatermarkConfig = field(default_factory=WatermarkConfig)


_VALID_CENSOR_AUDIO_MODES = ("none", "mute", "bleep")


@dataclass(frozen=True)
class CensorConfig:
    enabled: bool = False
    mask_text: bool = True
    audio_mode: str = "mute"
    reject_profane_hooks: bool = True
    extra_words: tuple[str, ...] = ()
    allowlist: tuple[str, ...] = ()
    bleep_hz: int = 1000
    pad_sec: float = 0.03


@dataclass(frozen=True)
class LlmConfig:
    enabled: bool = True
    base_url: str = ""
    model: str = ""
    timeout_sec: float = 15.0
    max_tokens: int = 256
    trim_setup: bool = False


@dataclass(frozen=True)
class QueueConfig:
    db_path: str = "./work/dropzone_jobs.db"
    max_workers: int = 2
    cleanup_temp: bool = True


@dataclass(frozen=True)
class PathsConfig:
    input_dir: str = "./input"
    work_dir: str = "./work"
    output_dir: str = "./output"


_VALID_TRANSPORTS = ("stdio", "streamable-http", "sse")


@dataclass(frozen=True)
class ServerConfig:
    transport: str = "stdio"
    host: str = "127.0.0.1"
    port: int = 8000
    path: str = "/mcp"
    stateless_http: bool = False
    public_base_url: str = ""
    allowed_hosts: tuple[str, ...] = ()
    allowed_origins: tuple[str, ...] = ()
    api_keys: dict[str, dict[str, str]] = field(default_factory=dict)


@dataclass(frozen=True)
class Config:
    detection: DetectionConfig = field(default_factory=DetectionConfig)
    asr: AsrConfig = field(default_factory=AsrConfig)
    captions: CaptionsConfig = field(default_factory=CaptionsConfig)
    reframe: ReframeConfig = field(default_factory=ReframeConfig)
    bg_music: BgMusicConfig = field(default_factory=BgMusicConfig)
    render: RenderConfig = field(default_factory=RenderConfig)
    queue: QueueConfig = field(default_factory=QueueConfig)
    paths: PathsConfig = field(default_factory=PathsConfig)
    server: ServerConfig = field(default_factory=ServerConfig)
    censor: CensorConfig = field(default_factory=CensorConfig)
    llm: LlmConfig = field(default_factory=LlmConfig)
    root_dir: Path = field(default_factory=get_data_root)

    def resolve_path(self, raw: str | Path) -> Path:
        p = Path(raw)
        return p if p.is_absolute() else (self.root_dir / p).resolve()

    def resolve_model(self, raw: str | Path) -> Path:
        return resolve_model_path(raw, self.root_dir)


def _merge_dict(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for k, v in patch.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge_dict(out[k], v)
        else:
            out[k] = v
    return out


def _config_from_dict(data: dict[str, Any], root_dir: Path) -> Config:
    det_d = data.get("detection") or {}
    w_d = det_d.get("weights") or {}
    weights = WeightsConfig(
        audio_zscore=float(w_d.get("audio_zscore", 0.35)),
        chat_velocity=float(w_d.get("chat_velocity", 0.40)),
        transcript_hooks=float(w_d.get("transcript_hooks", 0.25)),
    )
    raw_kw = det_d.get("hook_keywords")
    hook_keywords = (
        tuple(str(x) for x in raw_kw)
        if raw_kw is not None
        else DetectionConfig.hook_keywords
    )
    raw_fw = det_d.get("filler_words")
    filler_words = (
        tuple(str(x) for x in raw_fw)
        if raw_fw is not None
        else DEFAULT_FILLER_WORDS
    )
    detection = DetectionConfig(
        max_clips=int(det_d.get("max_clips", 0)),
        min_virality_score=float(det_d.get("min_virality_score", 45.0)),
        highlight_top_k=int(det_d.get("highlight_top_k", 5)),
        min_duration_sec=float(det_d.get("min_duration_sec", 18.0)),
        max_duration_sec=float(det_d.get("max_duration_sec", 55.0)),
        clip_len_sec=float(det_d.get("clip_len_sec", 30.0)),
        pre_padding_sec=float(det_d.get("pre_padding_sec", 5.0)),
        post_padding_sec=float(det_d.get("post_padding_sec", 4.0)),
        min_gap_sec=float(det_d.get("min_gap_sec", 45.0)),
        weights=weights,
        heatmap_weight=float(det_d.get("heatmap_weight", 0.65)),
        scene_weight=float(det_d.get("scene_weight", 0.25)),
        centroid_weight=float(det_d.get("centroid_weight", 0.10)),
        snap_max_delta_sec=float(det_d.get("snap_max_delta_sec", 1.0)),
        chat_bin_sec=float(det_d.get("chat_bin_sec", 10.0)),
        chat_pre_roll_sec=float(det_d.get("chat_pre_roll_sec", 20.0)),
        chat_reaction_lag_sec=float(det_d.get("chat_reaction_lag_sec", 3.0)),
        scene_threshold=float(det_d.get("scene_threshold", 3.0)),
        min_scene_len=int(det_d.get("min_scene_len", 30)),
        heatmap_lag_shift_sec=float(det_d.get("heatmap_lag_shift_sec", 4.0)),
        hook_keywords=hook_keywords,
        filler_words=filler_words,
        hook_fallback=str(det_d.get("hook_fallback", "WAIT FOR IT")),
        hook_max_chars=int(det_d.get("hook_max_chars", 34)),
        snap_to_sentence=bool(det_d.get("snap_to_sentence", True)),
        voice_bookmarks_enabled=bool(det_d.get("voice_bookmarks_enabled", True)),
        strict_duration=bool(det_d.get("strict_duration", False)),
    )

    asr_d = data.get("asr") or {}
    raw_hw = asr_d.get("hotwords")
    if isinstance(raw_hw, str):
        hotwords = tuple(w.strip() for w in raw_hw.split(",") if w.strip())
    elif raw_hw is not None:
        hotwords = tuple(str(x).strip() for x in raw_hw if str(x).strip())
    else:
        hotwords = AsrConfig.hotwords
    raw_probe_model = asr_d.get("probe_model")
    probe_model = str(raw_probe_model).strip() if raw_probe_model is not None else "auto"
    if not probe_model:
        probe_model = "auto"
    asr = AsrConfig(
        enabled=bool(asr_d.get("enabled", True)),
        model=str(asr_d.get("model", "large-v3-turbo")),
        probe_model=probe_model,
        device=str(asr_d.get("device", "auto")),
        compute_type=str(asr_d.get("compute_type", "int8_float16")),
        vad_filter=bool(asr_d.get("vad_filter", True)),
        no_speech_threshold=float(asr_d.get("no_speech_threshold", 0.6)),
        avg_logprob_min=float(asr_d.get("avg_logprob_min", -0.8)),
        hotwords=hotwords,
        ocr_vocab=bool(asr_d.get("ocr_vocab", True)),
        preprocess_speech=bool(asr_d.get("preprocess_speech", False)),
    )

    cap_d = data.get("captions") or {}
    captions = CaptionsConfig(
        enabled=bool(cap_d.get("enabled", True)),
        preset=str(cap_d.get("preset", "wordpop")),
        font=str(cap_d.get("font", "Fira Sans")),
        font_size=int(cap_d.get("font_size", 74)),
        hook_font_size=int(cap_d.get("hook_font_size", 58)),
        primary_color=str(cap_d.get("primary_color", "&H0000FFFF")),
        secondary_color=str(cap_d.get("secondary_color", "&H00FFFFFF")),
        outline_color=str(cap_d.get("outline_color", "&H00000000")),
        back_color=str(cap_d.get("back_color", "&H80000000")),
        outline=int(cap_d.get("outline", 6)),
        shadow=int(cap_d.get("shadow", 2)),
        margin_l=int(cap_d.get("margin_l", 80)),
        margin_r=int(cap_d.get("margin_r", 150)),
        margin_v=int(cap_d.get("margin_v", 500)),
        hook_margin_v=int(cap_d.get("hook_margin_v", 210)),
        max_words=int(cap_d.get("max_words", 3)),
        max_gap_sec=float(cap_d.get("max_gap_sec", 0.6)),
        uppercase=bool(cap_d.get("uppercase", True)),
        hook_duration_sec=float(cap_d.get("hook_duration_sec", 3.5)),
        safe_zone=str(cap_d.get("safe_zone", "none")),
        kinetic_bounce=bool(cap_d.get("kinetic_bounce", True)),
        export_srt=bool(cap_d.get("export_srt", True)),
        llm_proofread=bool(cap_d.get("llm_proofread", False)),
        credit_enabled=bool(cap_d.get("credit_enabled", True)),
        credit_text=str(cap_d.get("credit_text") or ""),
        credit_platform=str(cap_d.get("credit_platform") or "auto").strip().lower() or "auto",
    )

    ref_d = data.get("reframe") or {}
    raw_xy = ref_d.get("cutout_xy")
    cutout_xy = (
        (str(raw_xy[0]), str(raw_xy[1]))
        if isinstance(raw_xy, (list, tuple)) and len(raw_xy) >= 2
        else ("16", "H-h+6")
    )
    reframe = ReframeConfig(
        default_mode=str(ref_d.get("default_mode", "split")),
        overlay=str(ref_d.get("overlay", "none")),
        handle=str(ref_d.get("handle", "@dropzoneclips")),
        blur_radius=int(ref_d.get("blur_radius", 36)),
        blur_brightness=float(ref_d.get("blur_brightness", -0.16)),
        track_sample_fps=int(ref_d.get("track_sample_fps", 20)),
        shift_thresh=float(ref_d.get("shift_thresh", 160.0)),
        min_hold_sec=float(ref_d.get("min_hold_sec", 0.75)),
        cutout_target_height=int(ref_d.get("cutout_target_height", 430)),
        cutout_xy=cutout_xy,
        cutout_batch_size=int(ref_d.get("cutout_batch_size", 32)),
        det_model=str(ref_d.get("det_model", "./models/yolo11n.pt")),
        seg_model=str(ref_d.get("seg_model", "./models/yolo11n-seg.pt")),
        punch_zoom=bool(ref_d.get("punch_zoom", False)),
        punch_zoom_factor=float(ref_d.get("punch_zoom_factor", 1.14)),
        logo_protect=bool(ref_d.get("logo_protect", True)),
    )

    bg_d = data.get("bg_music") or {}
    eq_d = bg_d.get("eq") or {}
    eq = BgEqConfig(
        enabled=bool(eq_d.get("enabled", True)),
        highpass_hz=int(eq_d.get("highpass_hz", 100)),
        lowpass_hz=int(eq_d.get("lowpass_hz", 3200)),
    )
    amb_d = bg_d.get("ambient_fallback") or {}
    ambient_fallback = AmbientFallbackConfig(
        enabled=bool(amb_d.get("enabled", True)),
        type=str(amb_d.get("type", "brown")),
        volume=float(amb_d.get("volume", 0.035)),
        lowpass_hz=int(amb_d.get("lowpass_hz", 450)),
    )
    duck_d = bg_d.get("ducking") or {}
    ducking = DuckingConfig(
        enabled=bool(duck_d.get("enabled", True)),
        threshold=float(duck_d.get("threshold", 0.03)),
        ratio=float(duck_d.get("ratio", 8.0)),
        attack_ms=int(duck_d.get("attack_ms", 50)),
        release_ms=int(duck_d.get("release_ms", 400)),
    )
    presets = default_bg_presets()
    presets_d = bg_d.get("presets")
    if isinstance(presets_d, dict):
        for p_name, p_val in presets_d.items():
            if isinstance(p_val, dict):
                base_p = presets.get(str(p_name), BgPresetConfig(mood_dir=str(p_name)))
                presets[str(p_name)] = BgPresetConfig(
                    mood_dir=str(p_val.get("mood_dir", base_p.mood_dir)),
                    base_volume=float(p_val.get("base_volume", base_p.base_volume)),
                    highpass_hz=int(p_val.get("highpass_hz", base_p.highpass_hz)),
                    lowpass_hz=int(p_val.get("lowpass_hz", base_p.lowpass_hz)),
                    ambient_type=str(p_val.get("ambient_type", base_p.ambient_type)),
                    ambient_volume=float(p_val.get("ambient_volume", base_p.ambient_volume)),
                    ducking_ratio=float(p_val.get("ducking_ratio", base_p.ducking_ratio)),
                    notes=str(p_val.get("notes", base_p.notes)),
                )
    bg_music = BgMusicConfig(
        enabled=bool(bg_d.get("enabled", True)),
        track_dir=str(bg_d.get("track_dir", "./assets/music")),
        selection=str(bg_d.get("selection", "random")),
        track=str(bg_d.get("track", "")),
        preset=str(bg_d.get("preset", "chill_ukulele")),
        base_volume=float(bg_d.get("base_volume", 0.12)),
        fade_in_sec=float(bg_d.get("fade_in_sec", 1.5)),
        fade_out_sec=float(bg_d.get("fade_out_sec", 2.0)),
        random_start_offset=bool(bg_d.get("random_start_offset", True)),
        normalize_track=bool(bg_d.get("normalize_track", True)),
        eq=eq,
        ambient_fallback=ambient_fallback,
        ducking=ducking,
        presets=presets,
        credit_in_meta=bool(bg_d.get("credit_in_meta", True)),
    )

    ren_d = data.get("render") or {}
    raw_tags = ren_d.get("default_hashtags")
    default_hashtags = (
        tuple(str(x) for x in raw_tags)
        if raw_tags is not None
        else RenderConfig.default_hashtags
    )
    post_description = str(ren_d.get("post_description") or "")
    raw_extra_lines = ren_d.get("post_extra_lines")
    if isinstance(raw_extra_lines, str):
        post_extra_lines = (raw_extra_lines,) if raw_extra_lines.strip() else ()
    elif raw_extra_lines is not None:
        post_extra_lines = tuple(str(x) for x in raw_extra_lines)
    else:
        post_extra_lines = RenderConfig.post_extra_lines
    max_hashtags = max(1, int(ren_d.get("max_hashtags", 4)))
    render_workers = max(1, min(4, int(ren_d.get("render_workers", 1))))
    raw_wm = ren_d.get("watermark")
    if raw_wm is None:
        wm_d: dict[str, Any] = {}
    elif isinstance(raw_wm, dict):
        wm_d = raw_wm
    else:
        raise ValueError("Invalid render.watermark: must be an object")

    raw_wm_path = wm_d.get("path", "")
    if raw_wm_path is None:
        raw_wm_path = ""
    if not isinstance(raw_wm_path, str):
        raise ValueError("Invalid render.watermark.path: must be a string")

    raw_wm_pos = wm_d.get("position", "top-right")
    if raw_wm_pos is None:
        raw_wm_pos = "top-right"
    if not isinstance(raw_wm_pos, str):
        raise ValueError("Invalid render.watermark.position: must be a string")
    wm_pos = raw_wm_pos.strip().lower()
    if wm_pos not in VALID_WATERMARK_POSITIONS:
        raise ValueError(
            f"Invalid render.watermark.position {wm_pos!r}. Must be one of {VALID_WATERMARK_POSITIONS}"
        )

    raw_wm_scale = wm_d.get("scale", 0.18)
    if isinstance(raw_wm_scale, bool) or not isinstance(raw_wm_scale, (int, float)):
        raise ValueError("Invalid render.watermark.scale: must be a number between 0.03 and 0.60")
    wm_scale = float(raw_wm_scale)
    if not math.isfinite(wm_scale) or not (0.03 <= wm_scale <= 0.60):
        raise ValueError(f"Invalid render.watermark.scale {wm_scale}: must be finite and between 0.03 and 0.60")

    raw_wm_opacity = wm_d.get("opacity", 0.85)
    if isinstance(raw_wm_opacity, bool) or not isinstance(raw_wm_opacity, (int, float)):
        raise ValueError("Invalid render.watermark.opacity: must be a number between 0.0 and 1.0")
    wm_opacity = float(raw_wm_opacity)
    if not math.isfinite(wm_opacity) or not (0.0 <= wm_opacity <= 1.0):
        raise ValueError(f"Invalid render.watermark.opacity {wm_opacity}: must be finite and between 0.0 and 1.0")

    raw_wm_mx = wm_d.get("margin_x", 36)
    if isinstance(raw_wm_mx, bool) or not isinstance(raw_wm_mx, int) or raw_wm_mx < 0:
        raise ValueError(f"Invalid render.watermark.margin_x {raw_wm_mx!r}: must be a non-negative integer")

    raw_wm_my = wm_d.get("margin_y", 120)
    if isinstance(raw_wm_my, bool) or not isinstance(raw_wm_my, int) or raw_wm_my < 0:
        raise ValueError(f"Invalid render.watermark.margin_y {raw_wm_my!r}: must be a non-negative integer")

    watermark = WatermarkConfig(
        path=raw_wm_path,
        position=wm_pos,
        scale=wm_scale,
        opacity=wm_opacity,
        margin_x=raw_wm_mx,
        margin_y=raw_wm_my,
    )
    raw_codec = ren_d.get("codec", "h264")
    if raw_codec is None:
        raw_codec = "h264"
    if not isinstance(raw_codec, str):
        raise ValueError("Invalid render.codec: must be a string")
    render_codec = raw_codec.strip().lower() or "h264"
    if render_codec not in VALID_CODECS:
        raise ValueError(f"Invalid render.codec {render_codec!r}. Must be one of {VALID_CODECS}")

    raw_profile = ren_d.get("renderer_profile", "auto")
    if raw_profile is None:
        raw_profile = "auto"
    if not isinstance(raw_profile, str):
        raise ValueError("Invalid render.renderer_profile: must be a string")
    renderer_profile = raw_profile.strip().lower() or "auto"
    if renderer_profile not in VALID_RENDERER_PROFILES:
        raise ValueError(
            f"Invalid render.renderer_profile {renderer_profile!r}. Must be one of {VALID_RENDERER_PROFILES}"
        )

    gpu_devices = parse_gpu_devices(ren_d.get("gpu_devices"))

    render = RenderConfig(
        width=int(ren_d.get("width", 1080)),
        height=int(ren_d.get("height", 1920)),
        fps=int(ren_d.get("fps", 30)),
        codec=render_codec,
        encoder=str(ren_d.get("encoder", "auto")),
        fallback_encoder=str(ren_d.get("fallback_encoder", "libx264")),
        renderer_profile=renderer_profile,
        gpu_devices=gpu_devices,
        cq=int(ren_d.get("cq", 25)),
        nvenc_preset=str(ren_d.get("nvenc_preset", "p4")),
        nvenc_tune=str(ren_d.get("nvenc_tune", "hq")),
        x264_preset=str(ren_d.get("x264_preset", "veryfast")),
        maxrate=str(ren_d.get("maxrate", "10M")),
        bufsize=str(ren_d.get("bufsize", "20M")),
        audio_bitrate=str(ren_d.get("audio_bitrate", "192k")),
        audio_sample_rate=int(ren_d.get("audio_sample_rate", 48000)),
        loudnorm_enabled=bool(ren_d.get("loudnorm_enabled", True)),
        loudnorm_i=float(ren_d.get("loudnorm_i", -14.0)),
        loudnorm_tp=float(ren_d.get("loudnorm_tp", -2.0)),
        loudnorm_lra=float(ren_d.get("loudnorm_lra", 11.0)),
        limiter_enabled=bool(ren_d.get("limiter_enabled", True)),
        limiter_limit=float(ren_d.get("limiter_limit", 0.95)),
        default_hashtags=default_hashtags,
        post_description=post_description,
        post_extra_lines=post_extra_lines,
        max_hashtags=max_hashtags,
        render_workers=render_workers,
        trim_silence=bool(ren_d.get("trim_silence", False)),
        min_silence_sec=float(ren_d.get("min_silence_sec", 0.7)),
        sfx_enabled=bool(ren_d.get("sfx_enabled", False)),
        sfx_preset=str(ren_d.get("sfx_preset", "subtle")),
        watermark=watermark,
    )

    q_d = data.get("queue") or {}
    max_workers = max(1, min(2, int(q_d.get("max_workers", 2))))
    queue = QueueConfig(
        db_path=str(q_d.get("db_path", "./work/dropzone_jobs.db")),
        max_workers=max_workers,
        cleanup_temp=bool(q_d.get("cleanup_temp", True)),
    )

    p_d = data.get("paths") or {}
    paths = PathsConfig(
        input_dir=str(p_d.get("input_dir", "./input")),
        work_dir=str(p_d.get("work_dir", "./work")),
        output_dir=str(p_d.get("output_dir", "./output")),
    )

    srv_d = data.get("server") or {}
    srv_transport = str(srv_d.get("transport", "stdio"))
    if srv_transport not in _VALID_TRANSPORTS:
        raise ValueError(f"Invalid server.transport '{srv_transport}'. Must be one of {_VALID_TRANSPORTS}")
    api_keys: dict[str, dict[str, str]] = {}
    raw_keys = srv_d.get("api_keys")
    if isinstance(raw_keys, dict):
        for tok, meta in raw_keys.items():
            if isinstance(meta, dict):
                api_keys[str(tok)] = {
                    "user_id": str(meta.get("user_id", "default")),
                }
    env_keys_raw = (
        os.environ.get("QUIK_CLIP_API_KEYS_JSON")
        or os.environ.get("DROPZONE_API_KEYS_JSON")
        or ""
    ).strip()
    if env_keys_raw:
        env_keys = json.loads(env_keys_raw)
        if isinstance(env_keys, dict):
            for tok, meta in env_keys.items():
                if isinstance(meta, dict):
                    api_keys[str(tok)] = {
                        "user_id": str(meta.get("user_id", "default")),
                    }
    server = ServerConfig(
        transport=srv_transport,
        host=str(srv_d.get("host", "127.0.0.1")),
        port=int(srv_d.get("port", 8000)),
        path=str(srv_d.get("path", "/mcp")),
        stateless_http=bool(srv_d.get("stateless_http", False)),
        public_base_url=str(srv_d.get("public_base_url", "")),
        allowed_hosts=tuple(str(x) for x in (srv_d.get("allowed_hosts") or ())),
        allowed_origins=tuple(str(x) for x in (srv_d.get("allowed_origins") or ())),
        api_keys=api_keys,
    )

    raw_cen = data.get("censor")
    if raw_cen is None:
        cen_d: dict[str, Any] = {}
    elif isinstance(raw_cen, dict):
        cen_d = raw_cen
    else:
        raise ValueError("Invalid censor config: must be an object")
    raw_censor_audio_mode = cen_d.get("audio_mode", "mute")
    if raw_censor_audio_mode is None:
        raw_censor_audio_mode = "mute"
    if not isinstance(raw_censor_audio_mode, str):
        raise ValueError("Invalid censor.audio_mode: must be a string")
    censor_audio_mode = raw_censor_audio_mode.strip().lower()
    if censor_audio_mode not in _VALID_CENSOR_AUDIO_MODES:
        raise ValueError(
            f"Invalid censor.audio_mode '{censor_audio_mode}'. Must be one of {_VALID_CENSOR_AUDIO_MODES}"
        )
    raw_extra_words = cen_d.get("extra_words")
    if isinstance(raw_extra_words, str):
        censor_extra_words = tuple(w.strip() for w in raw_extra_words.split(",") if w.strip())
    elif raw_extra_words is not None:
        censor_extra_words = tuple(str(x).strip() for x in raw_extra_words if str(x).strip())
    else:
        censor_extra_words = CensorConfig.extra_words
    raw_allowlist = cen_d.get("allowlist")
    if isinstance(raw_allowlist, str):
        censor_allowlist = tuple(w.strip() for w in raw_allowlist.split(",") if w.strip())
    elif raw_allowlist is not None:
        censor_allowlist = tuple(str(x).strip() for x in raw_allowlist if str(x).strip())
    else:
        censor_allowlist = CensorConfig.allowlist
    censor = CensorConfig(
        enabled=bool(cen_d.get("enabled", False)),
        mask_text=bool(cen_d.get("mask_text", True)),
        audio_mode=censor_audio_mode,
        reject_profane_hooks=bool(cen_d.get("reject_profane_hooks", True)),
        extra_words=censor_extra_words,
        allowlist=censor_allowlist,
        bleep_hz=max(20, int(cen_d.get("bleep_hz", 1000))),
        pad_sec=max(0.0, float(cen_d.get("pad_sec", 0.03))),
    )

    llm_d = data.get("llm") or {}
    if not isinstance(llm_d, dict):
        raise ValueError("Invalid llm config: must be an object")
    llm = LlmConfig(
        enabled=bool(llm_d.get("enabled", True)),
        base_url=str(llm_d.get("base_url") or "").strip(),
        model=str(llm_d.get("model") or "").strip(),
        timeout_sec=max(2.0, min(120.0, float(llm_d.get("timeout_sec", 15.0)))),
        max_tokens=max(1, int(llm_d.get("max_tokens", 256))),
        trim_setup=bool(llm_d.get("trim_setup", False)),
    )

    return Config(
        detection=detection,
        asr=asr,
        captions=captions,
        reframe=reframe,
        bg_music=bg_music,
        render=render,
        queue=queue,
        paths=paths,
        server=server,
        censor=censor,
        llm=llm,
        root_dir=root_dir,
    )


def config_to_dict(cfg: Config) -> dict[str, Any]:
    return {
        "detection": {
            "max_clips": cfg.detection.max_clips,
            "min_virality_score": cfg.detection.min_virality_score,
            "highlight_top_k": cfg.detection.highlight_top_k,
            "min_duration_sec": cfg.detection.min_duration_sec,
            "max_duration_sec": cfg.detection.max_duration_sec,
            "clip_len_sec": cfg.detection.clip_len_sec,
            "pre_padding_sec": cfg.detection.pre_padding_sec,
            "post_padding_sec": cfg.detection.post_padding_sec,
            "min_gap_sec": cfg.detection.min_gap_sec,
            "weights": {
                "audio_zscore": cfg.detection.weights.audio_zscore,
                "chat_velocity": cfg.detection.weights.chat_velocity,
                "transcript_hooks": cfg.detection.weights.transcript_hooks,
            },
            "heatmap_weight": cfg.detection.heatmap_weight,
            "scene_weight": cfg.detection.scene_weight,
            "centroid_weight": cfg.detection.centroid_weight,
            "snap_max_delta_sec": cfg.detection.snap_max_delta_sec,
            "chat_bin_sec": cfg.detection.chat_bin_sec,
            "chat_pre_roll_sec": cfg.detection.chat_pre_roll_sec,
            "chat_reaction_lag_sec": cfg.detection.chat_reaction_lag_sec,
            "scene_threshold": cfg.detection.scene_threshold,
            "min_scene_len": cfg.detection.min_scene_len,
            "heatmap_lag_shift_sec": cfg.detection.heatmap_lag_shift_sec,
            "hook_keywords": list(cfg.detection.hook_keywords),
            "filler_words": list(cfg.detection.filler_words),
            "hook_fallback": cfg.detection.hook_fallback,
            "hook_max_chars": cfg.detection.hook_max_chars,
            "snap_to_sentence": cfg.detection.snap_to_sentence,
            "voice_bookmarks_enabled": cfg.detection.voice_bookmarks_enabled,
            "strict_duration": cfg.detection.strict_duration,
        },
        "asr": {
            "enabled": cfg.asr.enabled,
            "model": cfg.asr.model,
            "probe_model": cfg.asr.probe_model,
            "device": cfg.asr.device,
            "compute_type": cfg.asr.compute_type,
            "vad_filter": cfg.asr.vad_filter,
            "no_speech_threshold": cfg.asr.no_speech_threshold,
            "avg_logprob_min": cfg.asr.avg_logprob_min,
            "hotwords": list(cfg.asr.hotwords),
            "ocr_vocab": cfg.asr.ocr_vocab,
            "preprocess_speech": cfg.asr.preprocess_speech,
        },
        "captions": {
            "enabled": cfg.captions.enabled,
            "preset": cfg.captions.preset,
            "font": cfg.captions.font,
            "font_size": cfg.captions.font_size,
            "hook_font_size": cfg.captions.hook_font_size,
            "primary_color": cfg.captions.primary_color,
            "secondary_color": cfg.captions.secondary_color,
            "outline_color": cfg.captions.outline_color,
            "back_color": cfg.captions.back_color,
            "outline": cfg.captions.outline,
            "shadow": cfg.captions.shadow,
            "margin_l": cfg.captions.margin_l,
            "margin_r": cfg.captions.margin_r,
            "margin_v": cfg.captions.margin_v,
            "hook_margin_v": cfg.captions.hook_margin_v,
            "max_words": cfg.captions.max_words,
            "max_gap_sec": cfg.captions.max_gap_sec,
            "uppercase": cfg.captions.uppercase,
            "hook_duration_sec": cfg.captions.hook_duration_sec,
            "safe_zone": cfg.captions.safe_zone,
            "kinetic_bounce": cfg.captions.kinetic_bounce,
            "export_srt": cfg.captions.export_srt,
            "llm_proofread": cfg.captions.llm_proofread,
            "credit_enabled": cfg.captions.credit_enabled,
            "credit_text": cfg.captions.credit_text,
            "credit_platform": cfg.captions.credit_platform,
        },
        "reframe": {
            "default_mode": cfg.reframe.default_mode,
            "overlay": cfg.reframe.overlay,
            "handle": cfg.reframe.handle,
            "blur_radius": cfg.reframe.blur_radius,
            "blur_brightness": cfg.reframe.blur_brightness,
            "track_sample_fps": cfg.reframe.track_sample_fps,
            "shift_thresh": cfg.reframe.shift_thresh,
            "min_hold_sec": cfg.reframe.min_hold_sec,
            "cutout_target_height": cfg.reframe.cutout_target_height,
            "cutout_xy": list(cfg.reframe.cutout_xy),
            "cutout_batch_size": cfg.reframe.cutout_batch_size,
            "det_model": cfg.reframe.det_model,
            "seg_model": cfg.reframe.seg_model,
            "punch_zoom": cfg.reframe.punch_zoom,
            "punch_zoom_factor": cfg.reframe.punch_zoom_factor,
            "logo_protect": cfg.reframe.logo_protect,
        },
        "bg_music": {
            "enabled": cfg.bg_music.enabled,
            "track_dir": cfg.bg_music.track_dir,
            "selection": cfg.bg_music.selection,
            "track": cfg.bg_music.track,
            "preset": cfg.bg_music.preset,
            "base_volume": cfg.bg_music.base_volume,
            "fade_in_sec": cfg.bg_music.fade_in_sec,
            "fade_out_sec": cfg.bg_music.fade_out_sec,
            "random_start_offset": cfg.bg_music.random_start_offset,
            "normalize_track": cfg.bg_music.normalize_track,
            "eq": {
                "enabled": cfg.bg_music.eq.enabled,
                "highpass_hz": cfg.bg_music.eq.highpass_hz,
                "lowpass_hz": cfg.bg_music.eq.lowpass_hz,
            },
            "ambient_fallback": {
                "enabled": cfg.bg_music.ambient_fallback.enabled,
                "type": cfg.bg_music.ambient_fallback.type,
                "volume": cfg.bg_music.ambient_fallback.volume,
                "lowpass_hz": cfg.bg_music.ambient_fallback.lowpass_hz,
            },
            "ducking": {
                "enabled": cfg.bg_music.ducking.enabled,
                "threshold": cfg.bg_music.ducking.threshold,
                "ratio": cfg.bg_music.ducking.ratio,
                "attack_ms": cfg.bg_music.ducking.attack_ms,
                "release_ms": cfg.bg_music.ducking.release_ms,
            },
            "presets": {
                name: {
                    "mood_dir": p.mood_dir,
                    "base_volume": p.base_volume,
                    "highpass_hz": p.highpass_hz,
                    "lowpass_hz": p.lowpass_hz,
                    "ambient_type": p.ambient_type,
                    "ambient_volume": p.ambient_volume,
                    "ducking_ratio": p.ducking_ratio,
                    "notes": p.notes,
                }
                for name, p in cfg.bg_music.presets.items()
            },
            "credit_in_meta": cfg.bg_music.credit_in_meta,
        },
        "render": {
            "width": cfg.render.width,
            "height": cfg.render.height,
            "fps": cfg.render.fps,
            "codec": cfg.render.codec,
            "encoder": cfg.render.encoder,
            "fallback_encoder": cfg.render.fallback_encoder,
            "renderer_profile": cfg.render.renderer_profile,
            "gpu_devices": list(cfg.render.gpu_devices),
            "cq": cfg.render.cq,
            "nvenc_preset": cfg.render.nvenc_preset,
            "nvenc_tune": cfg.render.nvenc_tune,
            "x264_preset": cfg.render.x264_preset,
            "maxrate": cfg.render.maxrate,
            "bufsize": cfg.render.bufsize,
            "audio_bitrate": cfg.render.audio_bitrate,
            "audio_sample_rate": cfg.render.audio_sample_rate,
            "loudnorm_enabled": cfg.render.loudnorm_enabled,
            "loudnorm_i": cfg.render.loudnorm_i,
            "loudnorm_tp": cfg.render.loudnorm_tp,
            "loudnorm_lra": cfg.render.loudnorm_lra,
            "limiter_enabled": cfg.render.limiter_enabled,
            "limiter_limit": cfg.render.limiter_limit,
            "default_hashtags": list(cfg.render.default_hashtags),
            "post_description": cfg.render.post_description,
            "post_extra_lines": list(cfg.render.post_extra_lines),
            "max_hashtags": cfg.render.max_hashtags,
            "render_workers": cfg.render.render_workers,
            "trim_silence": cfg.render.trim_silence,
            "min_silence_sec": cfg.render.min_silence_sec,
            "sfx_enabled": cfg.render.sfx_enabled,
            "sfx_preset": cfg.render.sfx_preset,
            "watermark": {
                "path": cfg.render.watermark.path,
                "position": cfg.render.watermark.position,
                "scale": cfg.render.watermark.scale,
                "opacity": cfg.render.watermark.opacity,
                "margin_x": cfg.render.watermark.margin_x,
                "margin_y": cfg.render.watermark.margin_y,
            },
        },
        "queue": {
            "db_path": cfg.queue.db_path,
            "max_workers": cfg.queue.max_workers,
            "cleanup_temp": cfg.queue.cleanup_temp,
        },
        "paths": {
            "input_dir": cfg.paths.input_dir,
            "work_dir": cfg.paths.work_dir,
            "output_dir": cfg.paths.output_dir,
        },
        "server": {
            "transport": cfg.server.transport,
            "host": cfg.server.host,
            "port": cfg.server.port,
            "path": cfg.server.path,
            "stateless_http": cfg.server.stateless_http,
            "public_base_url": cfg.server.public_base_url,
            "allowed_hosts": list(cfg.server.allowed_hosts),
            "allowed_origins": list(cfg.server.allowed_origins),
            "api_keys": {
                k: {"user_id": str(v.get("user_id", "default"))}
                for k, v in cfg.server.api_keys.items()
            },
        },
        "censor": {
            "enabled": cfg.censor.enabled,
            "mask_text": cfg.censor.mask_text,
            "audio_mode": cfg.censor.audio_mode,
            "reject_profane_hooks": cfg.censor.reject_profane_hooks,
            "extra_words": list(cfg.censor.extra_words),
            "allowlist": list(cfg.censor.allowlist),
            "bleep_hz": cfg.censor.bleep_hz,
            "pad_sec": cfg.censor.pad_sec,
        },
        "llm": {
            "enabled": cfg.llm.enabled,
            "base_url": cfg.llm.base_url,
            "model": cfg.llm.model,
            "timeout_sec": cfg.llm.timeout_sec,
            "max_tokens": cfg.llm.max_tokens,
            "trim_setup": cfg.llm.trim_setup,
        },
    }


def apply_overrides(cfg: Config, overrides: dict[str, Any] | None) -> Config:
    if not overrides:
        return cfg
    merged = _merge_dict(config_to_dict(cfg), overrides)
    return _config_from_dict(merged, root_dir=cfg.root_dir)


def load_config(
    path: Path | str | None = None,
    overrides: dict[str, Any] | None = None,
    root_dir: Path | None = None,
) -> Config:
    base_root = (root_dir or get_data_root()).resolve()
    data: dict[str, Any] = {}
    if path is not None:
        cfg_path = Path(path)
        if not cfg_path.is_file():
            raise FileNotFoundError(f"Config file not found: {cfg_path}")
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
    else:
        default_cfg = base_root / "config.json"
        if default_cfg.exists():
            data = json.loads(default_cfg.read_text(encoding="utf-8"))
    if overrides:
        data = _merge_dict(data, overrides)
    return _config_from_dict(data, root_dir=base_root)
