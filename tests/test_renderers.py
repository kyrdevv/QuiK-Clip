"""CPU-safe unit and integration tests for NVIDIA GTX/RTX multi-renderer support."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

import dropzone_clipper.hw as hw_mod
import dropzone_clipper.pipeline as pipeline_mod
import dropzone_clipper.render as render_mod
import dropzone_clipper.renderers as ren_mod
import dropzone_clipper.studio_config as studio_config
import dropzone_clipper.system_status as system_status
from dropzone_clipper import build_cli_overrides, build_parser, cmd_check
from dropzone_clipper.config import Config, ReframeConfig, RenderConfig, apply_overrides, config_to_dict, load_config
from dropzone_clipper.render import _encoder_args, render_clip_nvenc
from dropzone_clipper.renderers import (
    SDR_BT709_SETPARAMS,
    EncoderCapabilities,
    NvidiaGpuInfo,
    build_encoder_args,
    build_renderer_plan,
    cap_render_workers,
    classify_nvidia_gpu,
    codec_output_args,
    detect_nvidia_gpus,
    parse_gpu_devices,
    probe_renderer_summary,
    resolve_encoder_chain,
    select_render_gpus,
)
from dropzone_clipper.selector import ClipCandidate
from dropzone_clipper.signals import VideoMeta


@pytest.fixture(autouse=True)
def _clear_renderer_caches() -> Any:
    ren_mod.detect_nvidia_gpus.cache_clear()
    ren_mod.detect_available_video_encoders.cache_clear()
    ren_mod.probe_encoder_capabilities.cache_clear()
    yield
    ren_mod.detect_nvidia_gpus.cache_clear()
    ren_mod.detect_available_video_encoders.cache_clear()
    ren_mod.probe_encoder_capabilities.cache_clear()


# ---------------------------------------------------------------------------
# 1. GPU classification & nvidia-smi parsing
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "cc", "vram", "arch", "tier", "gen", "engines", "hevc", "av1", "bframes", "sessions"),
    [
        ("NVIDIA GeForce GTX 1060 6GB", "6.1", 6144, "pascal", "gtx_10", 6, 1, True, False, True, 2),
        ("NVIDIA GeForce GTX 1080 Ti", "6.1", 11264, "pascal", "gtx_10", 6, 1, True, False, True, 2),
        # GTX 1650 GDDR5 (TU117 without SUPER/Ti) -> Volta NVENC gen 6, no B-frames
        ("NVIDIA GeForce GTX 1650", "7.5", 4096, "turing_volta_nvenc", "gtx_16", 6, 1, True, False, False, 1),
        # GTX 1650 SUPER / GTX 1660 SUPER -> Turing NVENC gen 7
        ("NVIDIA GeForce GTX 1650 SUPER", "7.5", 4096, "turing", "gtx_16", 7, 1, True, False, True, 1),
        ("NVIDIA GeForce GTX 1660 SUPER", "7.5", 6144, "turing", "gtx_16", 7, 1, True, False, True, 2),
        # RTX 20 Turing
        ("NVIDIA GeForce RTX 2060", "7.5", 6144, "turing", "rtx_20", 7, 1, True, False, True, 2),
        ("NVIDIA GeForce RTX 2080 Ti", "7.5", 11264, "turing", "rtx_20", 7, 1, True, False, True, 2),
        # RTX 30 Ampere
        ("NVIDIA GeForce RTX 3060", "8.6", 12288, "ampere", "rtx_30", 7, 1, True, False, True, 2),
        ("NVIDIA GeForce RTX 3090", "8.6", 24576, "ampere", "rtx_30", 7, 1, True, False, True, 2),
        # RTX 40 Ada + dual NVENC + AV1
        ("NVIDIA GeForce RTX 4070", "8.9", 12288, "ada", "rtx_40", 8, 1, True, True, True, 2),
        ("NVIDIA GeForce RTX 4070 Ti", "8.9", 12288, "ada", "rtx_40", 8, 2, True, True, True, 4),
        ("NVIDIA GeForce RTX 4090", "8.9", 24576, "ada", "rtx_40", 8, 2, True, True, True, 4),
        # RTX 50 Blackwell + dual/triple NVENC + AV1
        ("NVIDIA GeForce RTX 5070 Ti", "12.0", 16384, "blackwell", "rtx_50", 9, 2, True, True, True, 4),
        ("NVIDIA GeForce RTX 5090", "12.0", 32768, "blackwell", "rtx_50", 9, 3, True, True, True, 4),
        # No-NVENC entry & datacenter cards
        ("NVIDIA GeForce GT 1030", "6.1", 2048, "pascal", "entry_no_nvenc", 0, 0, False, False, False, 0),
        ("NVIDIA GeForce MX450", "7.5", 2048, "turing", "entry_no_nvenc", 0, 0, False, False, False, 0),
        ("NVIDIA A100-SXM4-80GB", "8.0", 81920, "ampere", "datacenter_no_nvenc", 0, 0, False, False, False, 0),
        ("NVIDIA H100 80GB HBM3", "9.0", 81920, "unknown", "datacenter_no_nvenc", 0, 0, False, False, False, 0),
    ],
)
def test_classify_nvidia_gpu_matrix(
    name: str,
    cc: str,
    vram: int,
    arch: str,
    tier: str,
    gen: int,
    engines: int,
    hevc: bool,
    av1: bool,
    bframes: bool,
    sessions: int,
) -> None:
    info = classify_nvidia_gpu(0, name, cc, vram, "570.86.16")
    assert info.architecture == arch
    assert info.tier == tier
    assert info.nvenc_gen == gen
    assert info.nvenc_engines == engines
    assert info.supports_hevc is hevc
    assert info.supports_av1 is av1
    assert info.supports_bframes_hint is bframes
    assert info.recommended_max_sessions == sessions


def test_detect_nvidia_gpus_csv_and_missing_binary(monkeypatch: pytest.MonkeyPatch) -> None:
    # Missing nvidia-smi -> ()
    monkeypatch.setattr(ren_mod.shutil, "which", lambda _name: None)
    assert detect_nvidia_gpus() == ()

    # Mixed multi-GPU CSV output -> [RTX 4090, GTX 1660 SUPER]
    ren_mod.detect_nvidia_gpus.cache_clear()
    monkeypatch.setattr(ren_mod.shutil, "which", lambda name: "/usr/bin/nvidia-smi" if name == "nvidia-smi" else None)

    csv_out = (
        "0, NVIDIA GeForce RTX 4090, 8.9, 24576, 570.86.16\n"
        "1, NVIDIA GeForce GTX 1660 SUPER, 7.5, 6144, 570.86.16\n"
    )
    monkeypatch.setattr(
        ren_mod.subprocess,
        "run",
        lambda *a, **kw: subprocess.CompletedProcess(a[0], 0, stdout=csv_out, stderr=""),
    )
    gpus = detect_nvidia_gpus()
    assert len(gpus) == 2
    assert gpus[0].index == 0 and gpus[0].tier == "rtx_40" and gpus[0].supports_av1 is True
    assert gpus[1].index == 1 and gpus[1].tier == "gtx_16" and gpus[1].supports_av1 is False


# ---------------------------------------------------------------------------
# 2. Encoder arg builders, codec output args, and probe gating
# ---------------------------------------------------------------------------


def test_encoder_args_all_codecs_tiers_and_vaapi_invariant() -> None:
    rcfg = RenderConfig(cq=24)

    # Hard invariant: exact h264_vaapi args
    assert _encoder_args("h264_vaapi", 24, rcfg) == ["-c:v", "h264_vaapi", "-qp", "24"]
    assert build_encoder_args("hevc_vaapi", 24, rcfg) == ["-c:v", "hevc_vaapi", "-qp", "24"]
    assert build_encoder_args("av1_vaapi", 24, rcfg) == ["-c:v", "av1_vaapi", "-qp", "24"]

    # Non-NVIDIA backends across codecs
    assert build_encoder_args("hevc_videotoolbox", 24, rcfg)[:2] == ["-c:v", "hevc_videotoolbox"]
    assert build_encoder_args("av1_amf", 24, rcfg)[:2] == ["-c:v", "av1_amf"]
    assert build_encoder_args("hevc_qsv", 24, rcfg)[:2] == ["-c:v", "hevc_qsv"]
    assert build_encoder_args("libx265", 24, rcfg)[:2] == ["-c:v", "libx265"]

    svt_bal = build_encoder_args("libsvtav1", 26, RenderConfig(renderer_profile="balanced"))
    assert svt_bal == ["-c:v", "libsvtav1", "-preset", "6", "-crf", "26", "-pix_fmt", "yuv420p"]
    svt_fast = build_encoder_args("libsvtav1", 26, RenderConfig(renderer_profile="speed"))
    assert svt_fast[svt_fast.index("-preset") + 1] == "8"

    # Tier-aware NVENC tuning
    gtx1650 = classify_nvidia_gpu(0, "NVIDIA GeForce GTX 1650", "7.5", 4096)
    gtx1660s = classify_nvidia_gpu(0, "NVIDIA GeForce GTX 1660 SUPER", "7.5", 6144)
    rtx4090 = classify_nvidia_gpu(1, "NVIDIA GeForce RTX 4090", "8.9", 24576)

    args_1650 = build_encoder_args("h264_nvenc", 24, rcfg, gpu_index=0, gpu_info=gtx1650)
    assert "-gpu" in args_1650 and args_1650[args_1650.index("-gpu") + 1] == "0"
    assert "-bf" not in args_1650  # GTX 1650 GDDR5 has no B-frame support
    assert "-multipass" not in args_1650

    args_1660s = build_encoder_args("h264_nvenc", 24, rcfg, gpu_index=0, gpu_info=gtx1660s)
    assert args_1660s[args_1660s.index("-preset") + 1] == "p4"
    assert args_1660s[args_1660s.index("-multipass") + 1] == "qres"
    assert args_1660s[args_1660s.index("-bf") + 1] == "2"

    args_4090 = build_encoder_args("av1_nvenc", 24, rcfg, gpu_index=1, gpu_info=rtx4090)
    assert args_4090[:4] == ["-c:v", "av1_nvenc", "-gpu", "1"]
    assert args_4090[args_4090.index("-preset") + 1] == "p6"
    assert args_4090[args_4090.index("-multipass") + 1] == "fullres"

    # Explicit non-default nvenc_preset / nvenc_tune take precedence over auto tier defaults
    override_cfg = RenderConfig(nvenc_preset="p2", nvenc_tune="ll", renderer_profile="auto")
    args_override = build_encoder_args("h264_nvenc", 24, override_cfg, gpu_info=rtx4090)
    assert args_override[args_override.index("-preset") + 1] == "p2"
    assert args_override[args_override.index("-tune") + 1] == "ll"

    # Live capability probe failure drops unsupported -bf / -multipass / -rc-lookahead flags cleanly
    no_bf_caps = EncoderCapabilities(
        encoder="h264_nvenc",
        gpu_index=0,
        available=True,
        works=True,
        supports_bframes=False,
        supports_multipass=False,
        supports_lookahead=False,
    )
    args_gated = build_encoder_args("h264_nvenc", 24, rcfg, gpu_index=0, gpu_info=gtx1660s, caps=no_bf_caps)
    assert "-bf" not in args_gated
    assert "-multipass" not in args_gated
    assert "-rc-lookahead" not in args_gated


def test_codec_output_args_profiles_and_hvc1_tag() -> None:
    h264_out = codec_output_args("h264_nvenc", 30)
    assert "-g" in h264_out and h264_out[h264_out.index("-g") + 1] == "60"
    assert "-profile:v" in h264_out and h264_out[h264_out.index("-profile:v") + 1] == "high"
    assert "-tag:v" not in h264_out
    assert "-colorspace" in h264_out and "bt709" in h264_out

    hevc_out = codec_output_args("hevc_nvenc", 60)
    assert hevc_out[hevc_out.index("-g") + 1] == "120"
    assert hevc_out[hevc_out.index("-profile:v") + 1] == "main"
    assert "high" not in hevc_out
    assert hevc_out[hevc_out.index("-tag:v") + 1] == "hvc1"

    hevc_vaapi_out = codec_output_args("hevc_vaapi", 30)
    assert "-profile:v" not in hevc_vaapi_out
    assert hevc_vaapi_out[hevc_vaapi_out.index("-tag:v") + 1] == "hvc1"

    av1_out = codec_output_args("av1_nvenc", 30)
    assert "-profile:v" not in av1_out
    assert "high" not in av1_out
    assert "-tag:v" not in av1_out


# ---------------------------------------------------------------------------
# 3. Encoder chain resolution & fallbacks
# ---------------------------------------------------------------------------


def test_resolve_encoder_chain_av1_hevc_and_no_nvenc_fallbacks(monkeypatch: pytest.MonkeyPatch) -> None:
    all_encs = ("h264_nvenc", "hevc_nvenc", "av1_nvenc", "libx264", "libx265", "libsvtav1")
    monkeypatch.setattr(ren_mod, "detect_available_video_encoders", lambda _b="ffmpeg": all_encs)
    monkeypatch.setattr(hw_mod, "find_vaapi_device", lambda: None)

    def _ok_caps(enc: str, gpu_idx: int | None = None, _b: str = "ffmpeg") -> EncoderCapabilities:
        return EncoderCapabilities(enc, gpu_idx, True, True, True, True, True)

    monkeypatch.setattr(ren_mod, "probe_encoder_capabilities", _ok_caps)

    # Explicit non-auto encoder always wins
    assert resolve_encoder_chain(codec="av1", preferred="h264_nvenc", fallback="libx264") == [
        "h264_nvenc",
        "libx264",
    ]

    # GTX 1660 SUPER: AV1 unavailable -> falls back gracefully to hevc_nvenc -> h264_nvenc -> libx264
    gtx1660s = (classify_nvidia_gpu(0, "NVIDIA GeForce GTX 1660 SUPER", "7.5", 6144),)
    monkeypatch.setattr(ren_mod, "detect_nvidia_gpus", lambda: gtx1660s)
    assert resolve_encoder_chain(codec="av1", preferred="auto", fallback="libx264") == [
        "hevc_nvenc",
        "h264_nvenc",
        "libx264",
    ]
    assert resolve_encoder_chain(codec="hevc", preferred="auto", fallback="libx264")[0] == "hevc_nvenc"

    # RTX 4090: AV1 supported -> av1_nvenc first
    rtx4090 = (classify_nvidia_gpu(0, "NVIDIA GeForce RTX 4090", "8.9", 24576),)
    monkeypatch.setattr(ren_mod, "detect_nvidia_gpus", lambda: rtx4090)
    assert resolve_encoder_chain(codec="av1", preferred="auto", fallback="libx264")[0] == "av1_nvenc"

    # GT 1030 / A100 (no-NVENC): skips NVENC completely -> falls back to SW
    no_nvenc = (
        classify_nvidia_gpu(0, "NVIDIA GeForce GT 1030", "6.1", 2048),
        classify_nvidia_gpu(1, "NVIDIA A100-SXM4-80GB", "8.0", 81920),
    )
    monkeypatch.setattr(ren_mod, "detect_nvidia_gpus", lambda: no_nvenc)
    assert resolve_encoder_chain(codec="h264", preferred="auto", fallback="libx264") == ["libx264"]
    assert resolve_encoder_chain(codec="hevc", preferred="auto", fallback="libx264") == ["libx265", "libx264"]
    assert resolve_encoder_chain(codec="av1", preferred="auto", fallback="libx264") == ["libsvtav1", "libx264"]

    # Mixed multi-GPU: GPU 0 is RTX 4090 (AV1), GPU 1 is GTX 1660 SUPER (no AV1)
    mixed = (
        classify_nvidia_gpu(0, "NVIDIA GeForce RTX 4090", "8.9", 24576),
        classify_nvidia_gpu(1, "NVIDIA GeForce GTX 1660 SUPER", "7.5", 6144),
    )
    monkeypatch.setattr(ren_mod, "detect_nvidia_gpus", lambda: mixed)
    assert resolve_encoder_chain(codec="av1", gpu_index=0)[0] == "av1_nvenc"
    assert resolve_encoder_chain(codec="av1", gpu_index=1)[0] == "hevc_nvenc"

    plan = build_renderer_plan(RenderConfig(codec="av1"), fps=60, cq=23, gpu_index=0, probe=True)
    assert plan.encoder == "av1_nvenc"
    assert plan.codec == "av1"
    assert plan.gpu_index == 0
    assert "-gpu" in plan.args and "0" in plan.args


# ---------------------------------------------------------------------------
# 4. Multi-GPU selection, session budgeting, and pipeline round-robin
# ---------------------------------------------------------------------------


def test_select_render_gpus_and_cap_render_workers() -> None:
    gt1030 = classify_nvidia_gpu(0, "NVIDIA GeForce GT 1030", "6.1", 2048)
    gtx1650 = classify_nvidia_gpu(0, "NVIDIA GeForce GTX 1650", "7.5", 4096)
    gtx1660s = classify_nvidia_gpu(1, "NVIDIA GeForce GTX 1660 SUPER", "7.5", 6144)
    rtx4090 = classify_nvidia_gpu(0, "NVIDIA GeForce RTX 4090", "8.9", 24576)

    # Auto selects only NVENC-capable GPUs
    assert select_render_gpus((), gpus=(gt1030, gtx1660s)) == [1]
    assert select_render_gpus("auto", gpus=(rtx4090, gtx1660s)) == [0, 1]
    assert select_render_gpus("1,0", gpus=(rtx4090, gtx1660s)) == [1, 0]
    assert select_render_gpus([0, 1], gpus=(gt1030, gtx1660s)) == [1]

    # Session budgeting
    assert cap_render_workers(4, gpus=(gtx1650,), encoder="auto") == 1
    assert cap_render_workers(4, gpus=(gtx1660s,), encoder="auto") == 2
    assert cap_render_workers(4, gpus=(rtx4090,), encoder="auto") == 4
    assert cap_render_workers(4, gpus=(rtx4090, gtx1660s), encoder="auto") == 4
    # CPU / explicit non-NVENC preserves 1..4
    assert cap_render_workers(4, gpus=(), encoder="auto") == 4
    assert cap_render_workers(3, gpus=(gtx1650,), encoder="libx264") == 3


def test_run_pipeline_multi_gpu_round_robin(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    src_mp4 = tmp_path / "vod.mp4"
    src_mp4.write_bytes(b"fake")

    mixed_gpus = (
        classify_nvidia_gpu(0, "NVIDIA GeForce RTX 4090", "8.9", 24576),
        classify_nvidia_gpu(1, "NVIDIA GeForce GTX 1660 SUPER", "7.5", 6144),
    )
    monkeypatch.setattr(pipeline_mod, "detect_nvidia_gpus", lambda: mixed_gpus)
    monkeypatch.setattr(
        pipeline_mod,
        "load_or_extract_signals",
        lambda **kwargs: (VideoMeta(width=1920, height=1080, fps=30.0, duration=80.0), [], [], []),
    )
    cands = [
        ClipCandidate(start=i * 15.0, end=i * 15.0 + 10.0, peak=i * 15.0 + 5.0, score=80.0, score_breakdown={"virality": 80.0}, hook=f"H{i}")
        for i in range(4)
    ]
    monkeypatch.setattr(pipeline_mod, "_select_candidates", lambda **kwargs: cands)

    gpu_assignments: dict[int, int | None] = {}

    def _fake_render_one(**kwargs: Any) -> dict[str, Any]:
        clip_idx = int(kwargs["clip_index"])
        gpu_assignments[clip_idx] = kwargs.get("gpu_index")
        out_mp4 = Path(kwargs["out_mp4"])
        out_mp4.parent.mkdir(parents=True, exist_ok=True)
        out_mp4.write_bytes(b"mp4")
        return {
            "clip": str(out_mp4),
            "meta": "",
            "start": kwargs["clip_start"],
            "end": kwargs["clip_end"],
            "score": kwargs["score"],
            "hook": kwargs["hook"],
            "virality": kwargs["virality"],
            "virality_rank": kwargs["virality_rank"],
            "highlighted": kwargs["highlighted"],
            "badge": kwargs["badge"],
        }

    monkeypatch.setattr(pipeline_mod, "_render_one_clip", _fake_render_one)

    cfg = Config(
        reframe=ReframeConfig(default_mode="blur"),
        render=RenderConfig(render_workers=2, gpu_devices=(0, 1)),
    )
    res = pipeline_mod.run_pipeline(
        source=str(src_mp4),
        config=cfg,
        mode="blur",
        no_asr=True,
        work_dir=tmp_path / "work",
        output_dir=tmp_path / "out",
    )
    assert res["ok"] is True
    assert [gpu_assignments[i] for i in range(4)] == [0, 1, 0, 1]


def test_render_segment_auto_pins_nvenc_gpu_on_mixed_rig(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    src_mp4 = tmp_path / "clip.mp4"
    src_mp4.write_bytes(b"fake")

    mixed_gpus = (
        classify_nvidia_gpu(0, "NVIDIA GeForce GT 1030", "6.1", 2048),
        classify_nvidia_gpu(1, "NVIDIA GeForce RTX 4090", "8.9", 24576),
    )
    monkeypatch.setattr(ren_mod, "detect_nvidia_gpus", lambda: mixed_gpus)

    seen_gpu_indices: list[int | None] = []

    def _fake_render_one(**kwargs: Any) -> dict[str, Any]:
        seen_gpu_indices.append(kwargs.get("gpu_index"))
        return {
            "clip": str(kwargs["out_mp4"]),
            "meta": str(Path(kwargs["out_mp4"]).with_suffix(".meta.json")),
        }

    monkeypatch.setattr(pipeline_mod, "_render_one_clip", _fake_render_one)

    res = pipeline_mod.render_segment(
        source=str(src_mp4),
        start=0.0,
        end=5.0,
        config=Config(render=RenderConfig(gpu_devices=())),
        mode="blur",
        no_asr=True,
        work_dir=tmp_path / "work",
        output_dir=tmp_path / "out",
    )
    assert res["ok"] is True
    assert seen_gpu_indices == [1]


# ---------------------------------------------------------------------------
# 5. BT.709 setparams & codec args in render_clip_nvenc command
# ---------------------------------------------------------------------------


def test_render_clip_nvenc_injects_bt709_setparams_and_hevc_hvc1(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    src_mp4 = tmp_path / "src.mp4"
    src_mp4.write_bytes(b"00")
    out_mp4 = tmp_path / "out.mp4"

    monkeypatch.setattr(render_mod, "has_audio_stream", lambda _p: False)
    monkeypatch.setattr(render_mod, "_is_hdr_video", lambda _p: False)
    monkeypatch.setattr(
        render_mod,
        "probe_encoder_capabilities",
        lambda enc, idx=None: EncoderCapabilities(enc, idx, True, True, True, True, True),
    )

    captured_cmds: list[list[str]] = []

    class _OkProc:
        def __init__(self, cmd: list[str]) -> None:
            self.returncode = 0
            captured_cmds.append(list(cmd))

        def communicate(self) -> tuple[str, str]:
            return ("", "")

    monkeypatch.setattr(render_mod.subprocess, "Popen", lambda cmd, **_kw: _OkProc(cmd))

    # Simple -vf path with HEVC NVENC + explicit gpu_index
    render_clip_nvenc(
        video_path=src_mp4,
        start=0.0,
        duration=2.0,
        layout_filter="scale=1080:1920",
        ass_path=None,
        output_path=out_mp4,
        render_config=RenderConfig(codec="hevc", encoder="hevc_nvenc", fallback_encoder="libx264"),
        captions_enabled=False,
        gpu_index=1,
    )
    assert len(captured_cmds) == 1
    cmd = captured_cmds[0]
    vf = cmd[cmd.index("-vf") + 1]
    assert SDR_BT709_SETPARAMS in vf
    assert cmd[cmd.index("-c:v") + 1] == "hevc_nvenc"
    assert cmd[cmd.index("-gpu") + 1] == "1"
    assert cmd[cmd.index("-profile:v") + 1] == "main"
    assert cmd[cmd.index("-tag:v") + 1] == "hvc1"
    assert "high" not in cmd

    # Filter-complex path (with watermark) also injects BT.709 setparams
    wm_png = tmp_path / "logo.png"
    wm_png.write_bytes(b"png")
    captured_cmds.clear()
    render_clip_nvenc(
        video_path=src_mp4,
        start=0.0,
        duration=2.0,
        layout_filter="scale=1080:1920",
        ass_path=None,
        output_path=out_mp4,
        render_config=RenderConfig(codec="h264", encoder="h264_vaapi", fallback_encoder="libx264"),
        captions_enabled=False,
        watermark=RenderConfig().watermark.__class__(path=str(wm_png)),
    )
    fc_cmd = captured_cmds[0]
    fc = fc_cmd[fc_cmd.index("-filter_complex") + 1]
    assert f"{SDR_BT709_SETPARAMS},format=nv12,hwupload" in fc


# ---------------------------------------------------------------------------
# 6. Config, studio_config, CLI, system_status, and hard invariants
# ---------------------------------------------------------------------------


def test_config_studio_config_and_example_sync(tmp_path: Path) -> None:
    assert parse_gpu_devices("auto") == ()
    assert parse_gpu_devices("") == ()
    assert parse_gpu_devices("0, 1, 0") == (0, 1)
    assert parse_gpu_devices([1, 0]) == (1, 0)
    with pytest.raises(ValueError, match="gpu_devices"):
        parse_gpu_devices("abc")
    with pytest.raises(ValueError, match="gpu_devices"):
        parse_gpu_devices(",,,")
    with pytest.raises(ValueError, match="gpu_devices"):
        parse_gpu_devices("0,,1")
    with pytest.raises(ValueError, match="gpu_devices"):
        parse_gpu_devices([-1])

    cfg = Config(root_dir=tmp_path)
    res = studio_config.validate_and_save_config(
        cfg,
        {
            "render": {
                "codec": "hevc",
                "encoder": "hevc_nvenc",
                "fallback_encoder": "libx265",
                "renderer_profile": "quality",
                "gpu_devices": "0,1",
            }
        },
    )
    assert res["ok"] is True
    assert res["config"]["render"]["codec"] == "hevc"
    assert res["config"]["render"]["renderer_profile"] == "quality"
    assert res["config"]["render"]["gpu_devices"] == [0, 1]

    reloaded = load_config(Path(res["saved_path"]), root_dir=tmp_path)
    assert reloaded.render.codec == "hevc"
    assert reloaded.render.renderer_profile == "quality"
    assert reloaded.render.gpu_devices == (0, 1)
    assert config_to_dict(reloaded)["render"]["gpu_devices"] == [0, 1]

    # Accepts "auto" and list form too
    res_auto = studio_config.validate_and_save_config(reloaded, {"render": {"gpu_devices": "auto"}})
    assert res_auto["config"]["render"]["gpu_devices"] == []

    # Invalid values rejected
    for bad in (
        {"render": {"codec": "vp9"}},
        {"render": {"renderer_profile": "turbo"}},
        {"render": {"encoder": "nonexistent_enc"}},
        {"render": {"fallback_encoder": "auto"}},
        {"render": {"gpu_devices": "bad"}},
    ):
        with pytest.raises(ValueError):
            studio_config.validate_and_save_config(cfg, bad)

    # Root and bundled config.example.json remain byte-for-byte identical
    repo_root = Path(__file__).resolve().parents[1]
    root_ex = repo_root / "config.example.json"
    pkg_ex = repo_root / "src" / "dropzone_clipper" / "data" / "config.example.json"
    assert root_ex.read_bytes() == pkg_ex.read_bytes()
    ex_data = json.loads(root_ex.read_text(encoding="utf-8"))
    assert ex_data["render"]["codec"] == "h264"
    assert ex_data["render"]["renderer_profile"] == "auto"
    assert ex_data["render"]["gpu_devices"] == []


def test_cli_default_overrides_empty_and_new_flags(capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    parser = build_parser()
    for argv in (
        ["run", "video.mp4"],
        ["watch", "./replays"],
        ["detect", "video.mp4"],
    ):
        assert build_cli_overrides(parser.parse_args(argv)) == {}

    args = parser.parse_args([
        "run", "video.mp4",
        "--codec", "av1",
        "--renderer-profile", "quality",
        "--gpu-devices", "0,1",
    ])
    assert build_cli_overrides(args) == {
        "render": {
            "codec": "av1",
            "renderer_profile": "quality",
            "gpu_devices": [0, 1],
        }
    }

    # cmd_check prints concise renderer telemetry when GPUs are present
    monkeypatch.setattr(
        "dropzone_clipper.check_environment",
        lambda _cfg: {
            "ok": True,
            "version": "3.4.0",
            "install_mode": "repo",
            "data_root": "/tmp",
            "torch": "2.6.0",
            "cuda": True,
            "gpu": "NVIDIA GeForce GTX 1660 SUPER",
            "ctranslate2_cuda_devices": 1,
            "scenedetect": "0.6.0",
            "ultralytics": "8.3.0",
            "renderers": {
                "gpu_count": 1,
                "primary_tier": "gtx_16",
                "nvenc_gen": 7,
                "nvenc_engines": 1,
                "supported_codecs": ["h264", "hevc"],
            },
            "tools": {"ffmpeg": {"ok": True, "version": "ffmpeg 7.1"}},
        },
    )
    cmd_check(as_json=False)
    out = capsys.readouterr().out
    assert "renderers=tier:gtx_16 nvenc_gen:7 engines:1 codecs:h264,hevc gpus:1" in out


def test_probe_hardware_summary_5_keys_and_system_status_16_ids(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Hard invariant: probe_hardware_summary exact 5 keys
    monkeypatch.setattr(hw_mod, "_torch_cuda_available", lambda: False)
    monkeypatch.setattr(hw_mod, "_torch_mps_available", lambda: False)
    monkeypatch.setattr(hw_mod, "detect_available_encoders", lambda _b="ffmpeg": ("libx264",))
    monkeypatch.setattr(hw_mod, "_has_nvidia_gpu", lambda: False)
    hw_summary = hw_mod.probe_hardware_summary()
    assert set(hw_summary.keys()) == {
        "platform",
        "best_encoder",
        "available_encoders",
        "torch_device",
        "whisper_device",
    }

    # probe_renderer_summary telemetry shape
    rtx4090 = classify_nvidia_gpu(0, "NVIDIA GeForce RTX 4090", "8.9", 24576, "570.86.16")
    monkeypatch.setattr(ren_mod, "detect_nvidia_gpus", lambda: (rtx4090,))
    monkeypatch.setattr(
        ren_mod,
        "detect_available_video_encoders",
        lambda _b="ffmpeg": ("h264_nvenc", "hevc_nvenc", "av1_nvenc", "libx264"),
    )
    ren_summary = probe_renderer_summary()
    assert ren_summary["gpu_count"] == 1
    assert ren_summary["primary_tier"] == "rtx_40"
    assert ren_summary["driver_version"] == "570.86.16"
    assert ren_summary["nvenc_gen"] == 8
    assert ren_summary["nvenc_engines"] == 2
    assert ren_summary["supported_codecs"] == ["h264", "hevc", "av1"]
    assert ren_summary["recommended_max_workers"] == 4

    # system_status keeps exact 16 IDs and enriches gpu_cuda & video_encoder
    monkeypatch.setattr(system_status.shutil, "which", lambda n: "/usr/bin/ffprobe" if n == "ffprobe" else None)
    monkeypatch.setattr(
        system_status,
        "probe_whisper_cuda_status",
        lambda _cfg: {"status": "ok", "summary": "CUDA ready", "hint": "", "detail": {}},
    )
    cfg = apply_overrides(
        Config(root_dir=tmp_path),
        {"render": {"codec": "av1", "renderer_profile": "quality", "gpu_devices": [0]}},
    )
    for d in ("input", "work", "output"):
        (tmp_path / d).mkdir(exist_ok=True)
    env = {
        "ok": True,
        "version": "3.4.0",
        "install_mode": "repo",
        "fonts_dir": str(tmp_path),
        "twitch_downloader_cli": "",
        "models": {"det": {"cached": True}, "seg": {"cached": True}},
        "torch": "2.6.0+cu124",
        "cuda": True,
        "gpu": "NVIDIA GeForce RTX 4090",
        "hardware": {
            "platform": "linux",
            "best_encoder": "h264_nvenc",
            "available_encoders": ["h264_nvenc", "libx264"],
            "torch_device": "cuda",
            "whisper_device": "cuda",
        },
        "renderers": ren_summary,
        "tools": {
            "ffmpeg": {"ok": True, "version": "ffmpeg 7.1"},
            "yt_dlp": {"ok": True, "version": "2025"},
            "auto_editor": {"ok": True, "version": "26"},
            "hyperframes": {"ok": True, "version": "1.0"},
        },
    }
    status = system_status.build_system_status(
        cfg,
        env_health=env,
        mcp_presence={"state": "offline", "connected_agents": 0},
    )
    ids = tuple(c["id"] for c in status["components"])
    assert len(ids) == 16
    assert ids == system_status.SYSTEM_COMPONENT_IDS

    by_id = {c["id"]: c for c in status["components"]}
    gpu_d = by_id["gpu_cuda"]["detail"]
    assert gpu_d["gpu_count"] == 1
    assert gpu_d["primary_tier"] == "rtx_40"
    assert gpu_d["driver_version"] == "570.86.16"
    assert len(gpu_d["gpus"]) == 1
    assert "Ada" in by_id["gpu_cuda"]["summary"]

    enc_d = by_id["video_encoder"]["detail"]
    assert enc_d["configured_codec"] == "av1"
    assert enc_d["configured_profile"] == "quality"
    assert enc_d["configured_gpu_devices"] == [0]
    assert enc_d["nvenc_gen"] == 8
    assert enc_d["nvenc_engines"] == 2
    assert enc_d["supported_codecs"] == ["h264", "hevc", "av1"]
    assert enc_d["recommended_max_workers"] == 4
    assert "NVENC Gen 8" in by_id["video_encoder"]["summary"]
