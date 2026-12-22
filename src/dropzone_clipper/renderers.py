"""Multi-renderer NVIDIA GTX/RTX introspection, capability probing, and FFmpeg arg builders."""

from __future__ import annotations

import functools
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .config import RenderConfig

VALID_CODECS: tuple[str, ...] = ("h264", "hevc", "av1")
VALID_RENDERER_PROFILES: tuple[str, ...] = ("auto", "balanced", "quality", "speed", "legacy")

CODEC_ENCODERS: dict[str, tuple[str, ...]] = {
    "h264": (
        "h264_nvenc",
        "h264_videotoolbox",
        "h264_amf",
        "h264_qsv",
        "h264_vaapi",
        "libx264",
    ),
    "hevc": (
        "hevc_nvenc",
        "hevc_videotoolbox",
        "hevc_amf",
        "hevc_qsv",
        "hevc_vaapi",
        "libx265",
    ),
    "av1": (
        "av1_nvenc",
        "av1_amf",
        "av1_qsv",
        "av1_vaapi",
        "libsvtav1",
    ),
}

KNOWN_VIDEO_ENCODERS: tuple[str, ...] = tuple(
    enc for codec in VALID_CODECS for enc in CODEC_ENCODERS[codec]
)
VALID_ENCODERS: tuple[str, ...] = ("auto",) + KNOWN_VIDEO_ENCODERS
VALID_FALLBACK_ENCODERS: tuple[str, ...] = KNOWN_VIDEO_ENCODERS

SDR_BT709_SETPARAMS: str = (
    "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv"
)

_DEFAULT_NVENC_PRESET = "p4"
_DEFAULT_NVENC_TUNE = "hq"
_DEFAULT_X264_PRESET = "veryfast"

_ENTRY_NO_NVENC_RE = re.compile(r"\b(?:GT\s*10[13]0|MX\s*[1-5][0-9]{2})\b", re.IGNORECASE)
_DATACENTER_NO_NVENC_RE = re.compile(
    r"\b(?:A100|A30|H100|H200|GH200|V100|P100|B100|B200)\b",
    re.IGNORECASE,
)
_GTX_1650_RE = re.compile(r"\bGTX\s*1650\b", re.IGNORECASE)
_GTX_16_RE = re.compile(r"\bGTX\s*16[0-9]{2}\b", re.IGNORECASE)
_GTX_10_RE = re.compile(r"\bGTX\s*10[0-9]{2}\b", re.IGNORECASE)
_RTX_20_RE = re.compile(r"\bRTX\s*20[0-9]{2}\b", re.IGNORECASE)
_RTX_30_RE = re.compile(r"\bRTX\s*30[0-9]{2}\b", re.IGNORECASE)
_RTX_40_RE = re.compile(r"\bRTX\s*40[0-9]{2}\b", re.IGNORECASE)
_RTX_50_RE = re.compile(r"\bRTX\s*(?:PRO\s*)?50[0-9]{2}\b", re.IGNORECASE)
_ADA_DUAL_NVENC_RE = re.compile(
    r"\b(?:4070\s*TI|4080|4090|L40S?|6000\s*ADA|5000\s*ADA|4500\s*ADA)\b",
    re.IGNORECASE,
)
_BLACKWELL_TRIPLE_NVENC_RE = re.compile(r"\b5090\b", re.IGNORECASE)
_BLACKWELL_DUAL_NVENC_RE = re.compile(r"\b50(?:70\s*TI|80)\b", re.IGNORECASE)


@dataclass(frozen=True)
class NvidiaGpuInfo:
    index: int
    name: str
    compute_cap: str
    vram_mb: int
    driver_version: str
    architecture: str
    tier: str
    nvenc_gen: int
    nvenc_engines: int
    supports_hevc: bool
    supports_av1: bool
    supports_bframes_hint: bool
    recommended_max_sessions: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "name": self.name,
            "compute_cap": self.compute_cap,
            "vram_mb": self.vram_mb,
            "driver_version": self.driver_version,
            "architecture": self.architecture,
            "tier": self.tier,
            "nvenc_gen": self.nvenc_gen,
            "nvenc_engines": self.nvenc_engines,
            "supports_hevc": self.supports_hevc,
            "supports_av1": self.supports_av1,
            "supports_bframes_hint": self.supports_bframes_hint,
            "recommended_max_sessions": self.recommended_max_sessions,
        }


@dataclass(frozen=True)
class EncoderCapabilities:
    encoder: str
    gpu_index: int | None
    available: bool
    works: bool
    supports_bframes: bool
    supports_multipass: bool
    supports_lookahead: bool


@dataclass(frozen=True)
class RendererPlan:
    encoder: str
    codec: str
    gpu_index: int | None
    profile: str
    args: tuple[str, ...]
    output_args: tuple[str, ...]
    fallback_chain: tuple[str, ...]


def parse_gpu_devices(raw: Any) -> tuple[int, ...]:
    """Parse render.gpu_devices from 'auto', '', '0,1', or [0, 1] into a deduplicated tuple of non-negative ints."""
    if raw is None:
        return ()
    if isinstance(raw, str):
        cleaned = raw.strip()
        if not cleaned or cleaned.lower() == "auto":
            return ()
        parts = [p.strip() for p in cleaned.split(",")]
        if not parts or any(not part for part in parts):
            raise ValueError(
                f"Invalid render.gpu_devices {raw!r}: expected 'auto', comma-separated GPU indices, or list of non-negative integers"
            )
        out: list[int] = []
        for part in parts:
            if not re.fullmatch(r"\d+", part):
                raise ValueError(
                    f"Invalid render.gpu_devices {raw!r}: expected 'auto', comma-separated GPU indices, or list of non-negative integers"
                )
            idx = int(part)
            if idx not in out:
                out.append(idx)
        return tuple(out)
    if isinstance(raw, (list, tuple)):
        out = []
        for item in raw:
            if isinstance(item, bool) or not isinstance(item, int) or item < 0:
                raise ValueError(
                    f"Invalid render.gpu_devices item {item!r}: must be a non-negative integer"
                )
            if item not in out:
                out.append(item)
        return tuple(out)
    raise ValueError(
        f"Invalid render.gpu_devices {raw!r}: expected 'auto', comma-separated GPU indices, or list of non-negative integers"
    )


def _parse_compute_cap(compute_cap: str) -> tuple[int, int] | None:
    cleaned = str(compute_cap or "").strip()
    if not cleaned or cleaned.upper() in ("[N/A]", "N/A"):
        return None
    m = re.match(r"^(\d+)\.(\d+)$", cleaned)
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2)))


def _recommended_sessions_for_gpu(nvenc_engines: int, vram_mb: int) -> int:
    if nvenc_engines <= 0:
        return 0
    if nvenc_engines >= 2:
        return 4
    if 0 < vram_mb < 4500:
        return 1
    return 2


def classify_nvidia_gpu(
    index: int,
    name: str,
    compute_cap: str = "",
    vram_mb: int = 0,
    driver_version: str = "",
) -> NvidiaGpuInfo:
    """Classify an NVIDIA GPU by architecture, consumer tier, NVENC generation, engine count, and codec support."""
    clean_name = str(name or "").strip()
    clean_cc = str(compute_cap or "").strip()
    if clean_cc.upper() in ("[N/A]", "N/A"):
        clean_cc = ""
    clean_driver = str(driver_version or "").strip()
    if clean_driver.upper() in ("[N/A]", "N/A"):
        clean_driver = ""
    eff_vram = max(0, int(vram_mb or 0))
    cc = _parse_compute_cap(clean_cc)

    def _arch_from_cc() -> str:
        if cc is None:
            return "unknown"
        if cc >= (12, 0):
            return "blackwell"
        if cc == (8, 9):
            return "ada"
        if cc[0] == 8:
            return "ampere"
        if cc == (7, 5):
            return "turing"
        if cc[0] == 6:
            return "pascal"
        return "unknown"

    # 1. Explicit no-NVENC cards (entry-level GT/MX and compute-only datacenter GPUs)
    if _ENTRY_NO_NVENC_RE.search(clean_name):
        return NvidiaGpuInfo(
            index=int(index),
            name=clean_name,
            compute_cap=clean_cc,
            vram_mb=eff_vram,
            driver_version=clean_driver,
            architecture=_arch_from_cc(),
            tier="entry_no_nvenc",
            nvenc_gen=0,
            nvenc_engines=0,
            supports_hevc=False,
            supports_av1=False,
            supports_bframes_hint=False,
            recommended_max_sessions=0,
        )
    if _DATACENTER_NO_NVENC_RE.search(clean_name):
        return NvidiaGpuInfo(
            index=int(index),
            name=clean_name,
            compute_cap=clean_cc,
            vram_mb=eff_vram,
            driver_version=clean_driver,
            architecture=_arch_from_cc(),
            tier="datacenter_no_nvenc",
            nvenc_gen=0,
            nvenc_engines=0,
            supports_hevc=False,
            supports_av1=False,
            supports_bframes_hint=False,
            recommended_max_sessions=0,
        )

    # 2. GTX 1650 GDDR5 edge case (TU117 without SUPER / Ti -> 6th-gen Volta NVENC, no B-frames)
    if _GTX_1650_RE.search(clean_name) and not re.search(r"\b(?:SUPER|TI)\b", clean_name, re.IGNORECASE):
        return NvidiaGpuInfo(
            index=int(index),
            name=clean_name,
            compute_cap=clean_cc,
            vram_mb=eff_vram,
            driver_version=clean_driver,
            architecture="turing_volta_nvenc",
            tier="gtx_16",
            nvenc_gen=6,
            nvenc_engines=1,
            supports_hevc=True,
            supports_av1=False,
            supports_bframes_hint=False,
            recommended_max_sessions=_recommended_sessions_for_gpu(1, eff_vram),
        )

    # 3. RTX 50 / Blackwell (sm_120, 9th-gen NVENC, AV1, dual/triple NVENC on 5070 Ti/5080/5090)
    if _RTX_50_RE.search(clean_name) or (cc is not None and cc >= (12, 0)):
        if _BLACKWELL_TRIPLE_NVENC_RE.search(clean_name):
            engines = 3
        elif _BLACKWELL_DUAL_NVENC_RE.search(clean_name):
            engines = 2
        else:
            engines = 1
        return NvidiaGpuInfo(
            index=int(index),
            name=clean_name,
            compute_cap=clean_cc,
            vram_mb=eff_vram,
            driver_version=clean_driver,
            architecture="blackwell",
            tier="rtx_50",
            nvenc_gen=9,
            nvenc_engines=engines,
            supports_hevc=True,
            supports_av1=True,
            supports_bframes_hint=True,
            recommended_max_sessions=_recommended_sessions_for_gpu(engines, eff_vram),
        )

    # 4. RTX 40 / Ada Lovelace (sm_89, 8th-gen NVENC, AV1, dual NVENC on 4070 Ti/4080/4090)
    if (
        _RTX_40_RE.search(clean_name)
        or re.search(r"\b(?:L40S?|L4|(?:6000|5000|4500|4000|2000)\s*ADA)\b", clean_name, re.IGNORECASE)
        or cc == (8, 9)
    ):
        engines = 2 if _ADA_DUAL_NVENC_RE.search(clean_name) else 1
        tier = "rtx_40" if _RTX_40_RE.search(clean_name) or cc == (8, 9) else "other"
        return NvidiaGpuInfo(
            index=int(index),
            name=clean_name,
            compute_cap=clean_cc,
            vram_mb=eff_vram,
            driver_version=clean_driver,
            architecture="ada",
            tier=tier,
            nvenc_gen=8,
            nvenc_engines=engines,
            supports_hevc=True,
            supports_av1=True,
            supports_bframes_hint=True,
            recommended_max_sessions=_recommended_sessions_for_gpu(engines, eff_vram),
        )

    # 5. RTX 30 / Ampere (sm_86, 7th-gen NVENC, H.264 + HEVC)
    if (
        _RTX_30_RE.search(clean_name)
        or re.search(r"\b(?:RTX\s*A[0-9]{4}|A10G?)\b", clean_name, re.IGNORECASE)
        or (cc is not None and cc in ((8, 6), (8, 7)))
    ):
        tier = "rtx_30" if _RTX_30_RE.search(clean_name) or cc == (8, 6) else "other"
        return NvidiaGpuInfo(
            index=int(index),
            name=clean_name,
            compute_cap=clean_cc,
            vram_mb=eff_vram,
            driver_version=clean_driver,
            architecture="ampere",
            tier=tier,
            nvenc_gen=7,
            nvenc_engines=1,
            supports_hevc=True,
            supports_av1=False,
            supports_bframes_hint=True,
            recommended_max_sessions=_recommended_sessions_for_gpu(1, eff_vram),
        )

    # 6. GTX 1650 SUPER / GTX 1660* / RTX 20* / Turing (sm_75, 7th-gen NVENC, H.264 + HEVC)
    if (
        _GTX_16_RE.search(clean_name)
        or _RTX_20_RE.search(clean_name)
        or re.search(r"\b(?:QUADRO\s*RTX|TESLA\s*T4|\bT4\b)\b", clean_name, re.IGNORECASE)
        or cc == (7, 5)
    ):
        if _GTX_16_RE.search(clean_name):
            tier = "gtx_16"
        elif _RTX_20_RE.search(clean_name):
            tier = "rtx_20"
        else:
            tier = "other"
        return NvidiaGpuInfo(
            index=int(index),
            name=clean_name,
            compute_cap=clean_cc,
            vram_mb=eff_vram,
            driver_version=clean_driver,
            architecture="turing",
            tier=tier,
            nvenc_gen=7,
            nvenc_engines=1,
            supports_hevc=True,
            supports_av1=False,
            supports_bframes_hint=True,
            recommended_max_sessions=_recommended_sessions_for_gpu(1, eff_vram),
        )

    # 7. GTX 10* / Pascal (sm_6x, 6th-gen NVENC, H.264 + HEVC)
    if (
        _GTX_10_RE.search(clean_name)
        or re.search(r"\b(?:TITAN\s*XP?|P40?|P2000|P4000|P5000|P6000)\b", clean_name, re.IGNORECASE)
        or (cc is not None and cc[0] == 6)
    ):
        tier = "gtx_10" if _GTX_10_RE.search(clean_name) else "other"
        return NvidiaGpuInfo(
            index=int(index),
            name=clean_name,
            compute_cap=clean_cc,
            vram_mb=eff_vram,
            driver_version=clean_driver,
            architecture="pascal",
            tier=tier,
            nvenc_gen=6,
            nvenc_engines=1,
            supports_hevc=True,
            supports_av1=False,
            supports_bframes_hint=True,
            recommended_max_sessions=_recommended_sessions_for_gpu(1, eff_vram),
        )

    # 8. Unknown / older NVIDIA fallback
    return NvidiaGpuInfo(
        index=int(index),
        name=clean_name,
        compute_cap=clean_cc,
        vram_mb=eff_vram,
        driver_version=clean_driver,
        architecture="unknown",
        tier="other",
        nvenc_gen=6,
        nvenc_engines=1,
        supports_hevc=True,
        supports_av1=False,
        supports_bframes_hint=False,
        recommended_max_sessions=_recommended_sessions_for_gpu(1, eff_vram),
    )


@functools.lru_cache(maxsize=1)
def detect_nvidia_gpus() -> tuple[NvidiaGpuInfo, ...]:
    """Query nvidia-smi for attached NVIDIA GPUs and classify each card; returns () on error/absence."""
    smi = shutil.which("nvidia-smi")
    if not smi:
        return ()
    try:
        res = subprocess.run(
            [
                smi,
                "--query-gpu=index,name,compute_cap,memory.total,driver_version",
                "--format=csv,noheader,nounits",
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
        )
        if res.returncode != 0 or not res.stdout.strip():
            return ()
    except (OSError, subprocess.SubprocessError):
        return ()

    gpus: list[NvidiaGpuInfo] = []
    for raw_line in res.stdout.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 2:
            continue
        try:
            idx = int(parts[0])
        except ValueError:
            continue
        name = parts[1]
        cc = parts[2] if len(parts) > 2 else ""
        vram_raw = parts[3] if len(parts) > 3 else "0"
        try:
            vram_mb = int(float(vram_raw))
        except ValueError:
            vram_mb = 0
        driver = parts[4] if len(parts) > 4 else ""
        gpus.append(
            classify_nvidia_gpu(
                index=idx,
                name=name,
                compute_cap=cc,
                vram_mb=vram_mb,
                driver_version=driver,
            )
        )
    return tuple(gpus)


@functools.lru_cache(maxsize=8)
def detect_available_video_encoders(ffmpeg_bin: str = "ffmpeg") -> tuple[str, ...]:
    """Query FFmpeg for supported H.264, HEVC, and AV1 encoders; falls back to ('libx264',) on error."""
    try:
        res = subprocess.run(
            [ffmpeg_bin, "-hide_banner", "-encoders"],
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )
        if res.returncode != 0:
            return ("libx264",)
        tokens: set[str] = set()
        for line in res.stdout.splitlines():
            parts = line.split()
            if len(parts) >= 2:
                tokens.add(parts[1])
            elif len(parts) == 1:
                tokens.add(parts[0])
        found = tuple(enc for enc in KNOWN_VIDEO_ENCODERS if enc in tokens)
        return found if found else ("libx264",)
    except (OSError, subprocess.SubprocessError):
        return ("libx264",)


def encoder_codec(encoder: str) -> str:
    """Infer logical video codec ('h264', 'hevc', or 'av1') from an FFmpeg encoder name."""
    enc = str(encoder or "").strip().lower()
    if enc.startswith("hevc_") or enc in ("libx265", "x265"):
        return "hevc"
    if enc.startswith("av1_") or enc in ("libsvtav1", "libaom-av1", "librav1e"):
        return "av1"
    return "h264"


def _run_1frame_probe(
    encoder: str,
    *,
    gpu_index: int | None = None,
    extra_args: Sequence[str] = (),
    ffmpeg_bin: str = "ffmpeg",
) -> bool:
    from .hw import find_vaapi_device

    if not encoder:
        return False
    if encoder.endswith("_vaapi"):
        dev = find_vaapi_device()
        if not dev:
            return False
        cmd = [
            ffmpeg_bin, "-hide_banner", "-v", "error",
            "-vaapi_device", dev,
            "-f", "lavfi", "-i", "color=c=black:s=256x256:d=0.05",
            "-vf", "format=nv12,hwupload",
            "-frames:v", "1", "-c:v", encoder,
            *extra_args,
            "-f", "null", "-",
        ]
    else:
        cmd = [
            ffmpeg_bin, "-hide_banner", "-v", "error",
            "-f", "lavfi", "-i", "color=c=black:s=256x256:d=0.05",
            "-frames:v", "1", "-c:v", encoder,
        ]
        if encoder.endswith("_nvenc") and gpu_index is not None:
            cmd.extend(["-gpu", str(int(gpu_index))])
        cmd.extend([*extra_args, "-pix_fmt", "yuv420p", "-f", "null", "-"])

    try:
        res = subprocess.run(
            cmd,
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=6,
        )
        return res.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


@functools.lru_cache(maxsize=64)
def probe_encoder_capabilities(
    encoder: str,
    gpu_index: int | None = None,
    ffmpeg_bin: str = "ffmpeg",
) -> EncoderCapabilities:
    """Run cached 1-frame null FFmpeg probes to verify encoder and NVENC feature support."""
    enc = str(encoder or "").strip()
    available = enc in set(detect_available_video_encoders(ffmpeg_bin))
    if not enc:
        return EncoderCapabilities(
            encoder="",
            gpu_index=gpu_index,
            available=False,
            works=False,
            supports_bframes=False,
            supports_multipass=False,
            supports_lookahead=False,
        )

    works = _run_1frame_probe(enc, gpu_index=gpu_index, ffmpeg_bin=ffmpeg_bin)
    if not works:
        return EncoderCapabilities(
            encoder=enc,
            gpu_index=gpu_index,
            available=available,
            works=False,
            supports_bframes=False,
            supports_multipass=False,
            supports_lookahead=False,
        )

    if enc.endswith("_nvenc"):
        supports_bframes = _run_1frame_probe(
            enc, gpu_index=gpu_index, extra_args=("-bf", "2"), ffmpeg_bin=ffmpeg_bin
        )
        supports_multipass = _run_1frame_probe(
            enc, gpu_index=gpu_index, extra_args=("-multipass", "qres"), ffmpeg_bin=ffmpeg_bin
        )
        supports_lookahead = _run_1frame_probe(
            enc, gpu_index=gpu_index, extra_args=("-rc-lookahead", "16"), ffmpeg_bin=ffmpeg_bin
        )
        return EncoderCapabilities(
            encoder=enc,
            gpu_index=gpu_index,
            available=available,
            works=True,
            supports_bframes=supports_bframes,
            supports_multipass=supports_multipass,
            supports_lookahead=supports_lookahead,
        )

    return EncoderCapabilities(
        encoder=enc,
        gpu_index=gpu_index,
        available=available,
        works=True,
        supports_bframes=True,
        supports_multipass=False,
        supports_lookahead=False,
    )


def _gpu_for_index(gpus: Sequence[NvidiaGpuInfo], gpu_index: int | None) -> NvidiaGpuInfo | None:
    if not gpus:
        return None
    if gpu_index is not None:
        for g in gpus:
            if g.index == gpu_index:
                return g
        return None
    for g in gpus:
        if g.nvenc_engines > 0:
            return g
    return gpus[0]


def _nvenc_codec_supported_by_gpus(
    codec: str,
    gpus: Sequence[NvidiaGpuInfo],
    gpu_index: int | None,
) -> bool:
    if not gpus:
        return False
    targets = [g for g in gpus if gpu_index is None or g.index == gpu_index]
    if not targets:
        return False
    if codec == "av1":
        return any(g.nvenc_engines > 0 and g.supports_av1 for g in targets)
    if codec == "hevc":
        return any(g.nvenc_engines > 0 and g.supports_hevc for g in targets)
    return any(g.nvenc_engines > 0 for g in targets)


def _codec_hw_candidates(
    codec: str,
    available: set[str],
    gpus: Sequence[NvidiaGpuInfo],
    gpu_index: int | None,
    has_nvidia_fallback: bool,
) -> list[str]:
    from .hw import find_vaapi_device

    candidates: list[str] = []
    nvenc_name = f"{codec}_nvenc"
    if nvenc_name in available:
        if gpus:
            if _nvenc_codec_supported_by_gpus(codec, gpus, gpu_index):
                candidates.append(nvenc_name)
        elif has_nvidia_fallback and codec == "h264":
            candidates.append(nvenc_name)

    vt_name = f"{codec}_videotoolbox"
    if vt_name in available and sys.platform == "darwin":
        candidates.append(vt_name)

    amf_name = f"{codec}_amf"
    if amf_name in available and os.name == "nt":
        candidates.append(amf_name)

    qsv_name = f"{codec}_qsv"
    if qsv_name in available:
        candidates.append(qsv_name)

    vaapi_name = f"{codec}_vaapi"
    if (
        vaapi_name in available
        and sys.platform.startswith("linux")
        and find_vaapi_device() is not None
    ):
        candidates.append(vaapi_name)

    return candidates


def _same_codec_sw_encoder(codec: str) -> str:
    if codec == "hevc":
        return "libx265"
    if codec == "av1":
        return "libsvtav1"
    return "libx264"


_ORIG_SUBPROCESS_RUN = subprocess.run
_ORIG_SUBPROCESS_POPEN = subprocess.Popen
_ORIG_DETECT_NVIDIA_GPUS = detect_nvidia_gpus
_ORIG_DETECT_AVAILABLE_VIDEO_ENCODERS = detect_available_video_encoders
_ORIG_PROBE_ENCODER_CAPABILITIES = probe_encoder_capabilities


def _can_auto_detect_gpu() -> bool:
    return (
        subprocess.Popen is _ORIG_SUBPROCESS_POPEN
        or subprocess.run is not _ORIG_SUBPROCESS_RUN
        or detect_nvidia_gpus is not _ORIG_DETECT_NVIDIA_GPUS
    )


def _should_probe(probe: bool | None) -> bool:
    if probe is not None:
        return probe
    if probe_encoder_capabilities is not _ORIG_PROBE_ENCODER_CAPABILITIES:
        return True
    return detect_available_video_encoders is _ORIG_DETECT_AVAILABLE_VIDEO_ENCODERS


def resolve_encoder_chain(
    codec: str = "h264",
    preferred: str = "auto",
    fallback: str = "libx264",
    gpu_index: int | None = None,
    probe: bool | None = None,
) -> list[str]:
    """Return an ordered usable encoder chain honoring codec, explicit preferred override, GPU caps, and fallback."""
    from . import hw as _hw

    norm_codec = str(codec or "h264").strip().lower()
    if norm_codec not in VALID_CODECS:
        norm_codec = "h264"
    pref = str(preferred or "auto").strip()
    fb = str(fallback or "libx264").strip() or "libx264"

    if pref and pref != "auto":
        chain = [pref]
        if fb and fb not in chain:
            chain.append(fb)
        return chain

    # If H.264 with no explicit gpu_index and caller monkeypatched hw.* helpers, honor hw.detect_encoder_chain
    if (
        norm_codec == "h264"
        and gpu_index is None
        and (
            _hw.detect_available_encoders is not _hw._ORIG_DETECT_AVAILABLE_ENCODERS
            or _hw._probe_encoder_works is not _hw._ORIG_PROBE_ENCODER_WORKS
        )
    ):
        return _hw.detect_encoder_chain(preferred="auto", fallback=fb, probe=probe)

    available = set(detect_available_video_encoders())
    gpus = detect_nvidia_gpus()
    has_nvidia_fallback = False if gpus else _hw._has_nvidia_gpu()
    do_probe = _should_probe(probe)

    def _is_usable(enc: str) -> bool:
        if not do_probe:
            return True
        if enc in ("libx264", "libx265", "libsvtav1") and probe is None and probe_encoder_capabilities is _ORIG_PROBE_ENCODER_CAPABILITIES:
            return enc in available
        eff_gpu = gpu_index if enc.endswith("_nvenc") else None
        return probe_encoder_capabilities(enc, eff_gpu).works

    ordered: list[str] = []
    seen: set[str] = set()

    def _add_if_usable(enc: str) -> None:
        if enc in seen or enc not in available:
            return
        if _is_usable(enc):
            seen.add(enc)
            ordered.append(enc)

    # 1. Primary codec hardware encoders
    for cand in _codec_hw_candidates(norm_codec, available, gpus, gpu_index, has_nvidia_fallback):
        _add_if_usable(cand)

    # 2. Graceful cross-codec HW fallback when requested HEVC/AV1 is unavailable on the GPU
    if norm_codec == "av1":
        for fb_codec in ("hevc", "h264"):
            for cand in _codec_hw_candidates(fb_codec, available, gpus, gpu_index, has_nvidia_fallback):
                if cand.endswith("_nvenc"):
                    _add_if_usable(cand)
        if not ordered:
            _add_if_usable("libsvtav1")
    elif norm_codec == "hevc":
        for cand in _codec_hw_candidates("h264", available, gpus, gpu_index, has_nvidia_fallback):
            if cand.endswith("_nvenc"):
                _add_if_usable(cand)
        _add_if_usable("libx265")

    # 3. Same-codec SW encoder if nothing else worked (or fallback)
    sw_same = _same_codec_sw_encoder(norm_codec)
    if not ordered and sw_same in available:
        _add_if_usable(sw_same)

    if fb and fb not in seen:
        ordered.append(fb)
    return ordered if ordered else ["libx264"]


def _resolve_nvenc_tuning(
    encoder: str,
    profile: str,
    gpu_info: NvidiaGpuInfo | None,
    nvenc_preset: str,
    nvenc_tune: str,
    caps: EncoderCapabilities | None,
) -> tuple[str, str, str | None, int, int, bool]:
    """Return (preset, tune, multipass, lookahead, bframes, temporal_aq) for an NVENC encode."""
    arch = gpu_info.architecture if gpu_info is not None else "unknown"
    is_av1 = encoder == "av1_nvenc"
    is_hevc = encoder == "hevc_nvenc"

    if profile == "speed":
        preset, tune, multipass, lookahead, bframes, temporal_aq = (
            "p2", "ll", None, 8, 0, False
        )
    elif profile == "balanced":
        preset, tune, multipass, lookahead, bframes, temporal_aq = (
            "p4", "hq", "qres", 24, 2, True
        )
    elif profile == "quality":
        preset = "p7" if arch in ("ada", "blackwell") else "p6"
        tune, multipass, lookahead, bframes, temporal_aq = ("hq", "fullres", 32, 2, True)
    elif profile == "legacy":
        preset, tune, multipass, lookahead, bframes, temporal_aq = (
            "p4", "hq", None, 16, 0, False
        )
    else:
        # "auto": architecture-aware defaults
        if arch == "blackwell":
            preset, tune, multipass, lookahead, bframes, temporal_aq = (
                "p6", "hq", "fullres", 32, 2, True
            )
        elif arch == "ada":
            preset, tune, multipass, lookahead, bframes, temporal_aq = (
                "p6", "hq", "fullres", 32, 2, True
            )
        elif arch == "ampere":
            preset, tune, multipass, lookahead, bframes, temporal_aq = (
                "p5", "hq", "fullres", 32, 2, True
            )
        elif arch == "turing":
            preset, tune, multipass, lookahead, bframes, temporal_aq = (
                "p4", "hq", "qres", 32, 2, True
            )
        elif arch == "turing_volta_nvenc":
            preset, tune, multipass, lookahead, bframes, temporal_aq = (
                "p4", "hq", None, 16, 0, False
            )
        elif arch == "pascal":
            preset, tune, multipass, lookahead, bframes, temporal_aq = (
                "p4", "hq", None, 16, (0 if is_hevc else 2), (not is_hevc)
            )
        else:
            preset, tune, multipass, lookahead, bframes, temporal_aq = (
                nvenc_preset, nvenc_tune, None, 32, 0, True
            )

    # Explicit non-default user overrides always take precedence over auto/tier defaults
    if nvenc_preset != _DEFAULT_NVENC_PRESET:
        preset = nvenc_preset
    if nvenc_tune != _DEFAULT_NVENC_TUNE:
        tune = nvenc_tune

    # Hardware/probe safety gating so unsupported flags are omitted cleanly
    if gpu_info is not None and not gpu_info.supports_bframes_hint:
        bframes = 0
    if arch == "pascal" and is_hevc:
        bframes = 0
    if is_av1:
        bframes = min(bframes, 2) if (caps is not None and caps.supports_bframes) else 0
    if caps is not None:
        if not caps.supports_bframes:
            bframes = 0
        if not caps.supports_multipass:
            multipass = None
        if not caps.supports_lookahead:
            lookahead = 0

    return (preset, tune, multipass, lookahead, bframes, temporal_aq)


def build_encoder_args(
    encoder: str,
    cq: int | None,
    render_cfg: RenderConfig | None = None,
    *,
    gpu_index: int | None = None,
    gpu_info: NvidiaGpuInfo | None = None,
    caps: EncoderCapabilities | None = None,
) -> list[str]:
    """Build FFmpeg video encoder arguments across NVENC, VideoToolbox, AMF, QSV, VAAPI, and SW encoders."""
    default_cq = int(getattr(render_cfg, "cq", 25)) if render_cfg is not None else 25
    eff_cq = int(cq) if cq is not None else default_cq
    nvenc_preset = str(getattr(render_cfg, "nvenc_preset", _DEFAULT_NVENC_PRESET) or _DEFAULT_NVENC_PRESET)
    nvenc_tune = str(getattr(render_cfg, "nvenc_tune", _DEFAULT_NVENC_TUNE) or _DEFAULT_NVENC_TUNE)
    x264_preset = str(getattr(render_cfg, "x264_preset", _DEFAULT_X264_PRESET) or _DEFAULT_X264_PRESET)
    maxrate = str(getattr(render_cfg, "maxrate", "10M") or "10M")
    bufsize = str(getattr(render_cfg, "bufsize", "20M") or "20M")
    profile = str(getattr(render_cfg, "renderer_profile", "auto") or "auto").strip().lower()
    if profile not in VALID_RENDERER_PROFILES:
        profile = "auto"

    if encoder.endswith("_vaapi"):
        return [
            "-c:v", encoder,
            "-qp", str(eff_cq),
        ]

    if encoder.endswith("_nvenc"):
        eff_gpu_info = gpu_info
        if eff_gpu_info is None and _can_auto_detect_gpu():
            eff_gpu_info = _gpu_for_index(detect_nvidia_gpus(), gpu_index)
        preset, tune, multipass, lookahead, bframes, temporal_aq = _resolve_nvenc_tuning(
            encoder=encoder,
            profile=profile,
            gpu_info=eff_gpu_info,
            nvenc_preset=nvenc_preset,
            nvenc_tune=nvenc_tune,
            caps=caps,
        )
        args = ["-c:v", encoder]
        if gpu_index is not None:
            args.extend(["-gpu", str(int(gpu_index))])
        args.extend([
            "-preset", preset,
            "-tune", tune,
            "-rc", "vbr",
            "-cq", str(eff_cq),
            "-b:v", "0",
            "-maxrate", maxrate,
            "-bufsize", bufsize,
        ])
        if multipass:
            args.extend(["-multipass", multipass])
        if lookahead > 0:
            args.extend(["-rc-lookahead", str(lookahead)])
        if bframes > 0:
            args.extend(["-bf", str(bframes)])
        args.extend(["-spatial-aq", "1"])
        if temporal_aq:
            args.extend(["-temporal-aq", "1"])
        args.extend(["-aq-strength", "8", "-pix_fmt", "yuv420p"])
        return args

    if encoder.endswith("_videotoolbox"):
        q_v = max(25, min(95, int(round(100 - eff_cq * 1.5))))
        return [
            "-c:v", encoder,
            "-q:v", str(q_v),
            "-allow_sw", "1",
            "-realtime", "0",
            "-pix_fmt", "yuv420p",
        ]

    if encoder.endswith("_amf"):
        return [
            "-c:v", encoder,
            "-quality", "quality",
            "-rc", "cqp",
            "-qp_i", str(eff_cq),
            "-qp_p", str(eff_cq),
            "-pix_fmt", "yuv420p",
        ]

    if encoder.endswith("_qsv"):
        return [
            "-c:v", encoder,
            "-global_quality", str(eff_cq),
            "-pix_fmt", "yuv420p",
        ]

    if encoder == "libsvtav1":
        svt_preset = "8" if profile == "speed" else ("4" if profile == "quality" else "6")
        return [
            "-c:v", "libsvtav1",
            "-preset", svt_preset,
            "-crf", str(eff_cq),
            "-pix_fmt", "yuv420p",
        ]

    return [
        "-c:v", encoder,
        "-preset", x264_preset,
        "-crf", str(eff_cq),
        "-pix_fmt", "yuv420p",
    ]


def codec_output_args(encoder: str, fps: int) -> list[str]:
    """Build codec-aware GOP, profile, container tag, and BT.709 color metadata flags."""
    codec = encoder_codec(encoder)
    args = ["-g", str(int(fps) * 2)]
    if codec == "h264":
        args.extend(["-profile:v", "high"])
    elif codec == "hevc":
        if not encoder.endswith("_vaapi"):
            args.extend(["-profile:v", "main"])
        args.extend(["-tag:v", "hvc1"])
    elif codec == "av1":
        # AV1 encoders default to 8-bit Main profile 0 for yuv420p; skip -profile:v for cross-FFmpeg safety
        pass
    args.extend([
        "-colorspace", "bt709",
        "-color_primaries", "bt709",
        "-color_trc", "bt709",
        "-color_range", "tv",
    ])
    return args


def select_render_gpus(
    gpu_devices: Sequence[int] | str | None = (),
    gpus: Sequence[NvidiaGpuInfo] | None = None,
) -> list[int]:
    """Return ordered NVENC-capable GPU indices matching render.gpu_devices ('auto'/empty selects all NVENC GPUs)."""
    all_gpus = detect_nvidia_gpus() if gpus is None else tuple(gpus)
    nvenc_by_idx = {g.index: g for g in all_gpus if g.nvenc_engines > 0}
    requested = parse_gpu_devices(gpu_devices)
    if not requested:
        return [g.index for g in all_gpus if g.nvenc_engines > 0]
    return [idx for idx in requested if idx in nvenc_by_idx]


def cap_render_workers(
    requested_workers: int,
    gpus: Sequence[NvidiaGpuInfo] | None = None,
    encoder: str = "auto",
) -> int:
    """Cap parallel render workers to a safe per-GPU NVENC session budget while preserving 1..4 on CPU/non-NVENC."""
    req = max(1, min(4, int(requested_workers)))
    enc = str(encoder or "auto").strip().lower()
    if enc != "auto" and not enc.endswith("_nvenc"):
        return req
    all_gpus = detect_nvidia_gpus() if gpus is None else tuple(gpus)
    nvenc_gpus = [g for g in all_gpus if g.nvenc_engines > 0 and g.recommended_max_sessions > 0]
    if not nvenc_gpus:
        return req
    budget = sum(g.recommended_max_sessions for g in nvenc_gpus)
    return max(1, min(req, budget, 4))


def build_renderer_plan(
    render_cfg: RenderConfig | None = None,
    *,
    fps: int = 30,
    cq: int | None = None,
    gpu_index: int | None = None,
    probe: bool | None = None,
) -> RendererPlan:
    """Resolve a full RendererPlan combining encoder chain, GPU info, capability probes, and FFmpeg args."""
    codec = str(getattr(render_cfg, "codec", "h264") or "h264").strip().lower()
    preferred = str(getattr(render_cfg, "encoder", "auto") or "auto").strip()
    fallback = str(getattr(render_cfg, "fallback_encoder", "libx264") or "libx264").strip()
    profile = str(getattr(render_cfg, "renderer_profile", "auto") or "auto").strip().lower()
    if profile not in VALID_RENDERER_PROFILES:
        profile = "auto"

    chain = resolve_encoder_chain(
        codec=codec,
        preferred=preferred,
        fallback=fallback,
        gpu_index=gpu_index,
        probe=probe,
    )
    chosen = chain[0]
    eff_gpu_idx = gpu_index if chosen.endswith("_nvenc") else None
    gpus = detect_nvidia_gpus()
    gpu_info = _gpu_for_index(gpus, eff_gpu_idx) if chosen.endswith("_nvenc") else None
    caps: EncoderCapabilities | None = None
    if chosen.endswith("_nvenc") and _should_probe(probe):
        caps = probe_encoder_capabilities(chosen, eff_gpu_idx)
    enc_args = build_encoder_args(
        chosen,
        cq,
        render_cfg,
        gpu_index=eff_gpu_idx,
        gpu_info=gpu_info,
        caps=caps,
    )
    out_args = codec_output_args(chosen, fps)
    return RendererPlan(
        encoder=chosen,
        codec=encoder_codec(chosen),
        gpu_index=eff_gpu_idx,
        profile=profile,
        args=tuple(enc_args),
        output_args=tuple(out_args),
        fallback_chain=tuple(chain),
    )


def probe_renderer_summary() -> dict[str, Any]:
    """Return structured multi-GPU and NVENC codec telemetry for diagnostics and Studio /api/status."""
    gpus = detect_nvidia_gpus()
    avail_video = list(detect_available_video_encoders())
    avail_set = set(avail_video)

    nvenc_gpus = [g for g in gpus if g.nvenc_engines > 0]
    primary = nvenc_gpus[0] if nvenc_gpus else (gpus[0] if gpus else None)

    supported_codecs: list[str] = []
    if nvenc_gpus:
        if "h264_nvenc" in avail_set:
            supported_codecs.append("h264")
        if "hevc_nvenc" in avail_set and any(g.supports_hevc for g in nvenc_gpus):
            supported_codecs.append("hevc")
        if "av1_nvenc" in avail_set and any(g.supports_av1 for g in nvenc_gpus):
            supported_codecs.append("av1")
    if not supported_codecs:
        for codec in VALID_CODECS:
            if any(enc in avail_set for enc in CODEC_ENCODERS[codec]):
                supported_codecs.append(codec)
    if not supported_codecs:
        supported_codecs = ["h264"]

    rec_workers = cap_render_workers(4, gpus=nvenc_gpus, encoder="auto") if nvenc_gpus else 2

    return {
        "gpus": [g.to_dict() for g in gpus],
        "gpu_count": len(gpus),
        "primary_tier": primary.tier if primary is not None else "none",
        "driver_version": primary.driver_version if primary is not None else "",
        "nvenc_gen": max((g.nvenc_gen for g in gpus), default=0),
        "nvenc_engines": sum(g.nvenc_engines for g in gpus),
        "supported_codecs": supported_codecs,
        "available_video_encoders": avail_video,
        "recommended_max_workers": rec_workers,
    }
