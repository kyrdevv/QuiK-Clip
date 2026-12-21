"""Phase-2 integration tests for v3.4 features: censor, campaigns, watermarks, strict_duration, and LLM hooks."""

from __future__ import annotations

import asyncio
import json
import struct
import subprocess
import urllib.request
import zlib
from pathlib import Path
from typing import Any

import pytest

from dropzone_clipper import build_cli_overrides, build_parser
from dropzone_clipper import mcp_server as mcp_mod
from dropzone_clipper import pipeline as pipeline_mod
from dropzone_clipper import publish_kit as publish_kit_mod
from dropzone_clipper import ui_server as ui_mod
from dropzone_clipper.campaigns import WatermarkSpec, load_campaign
from dropzone_clipper.config import (
    BgMusicConfig,
    CaptionsConfig,
    CensorConfig,
    Config,
    DetectionConfig,
    LlmConfig,
    PathsConfig,
    QueueConfig,
    ReframeConfig,
    RenderConfig,
    ServerConfig,
    WatermarkConfig,
    apply_overrides,
    config_to_dict,
    load_config,
)
from dropzone_clipper.queue import JobQueue
from dropzone_clipper.reframe import build_blur_stack_filter
from dropzone_clipper.render import render_clip_nvenc
from dropzone_clipper.selector import ClipCandidate, derive_hook_text
from dropzone_clipper.signals import VideoMeta, WordTiming, has_audio_stream, probe_video


def _make_png(path: Path, width: int = 32, height: int = 32, rgba: tuple[int, int, int, int] = (255, 40, 40, 220)) -> Path:
    """Write a minimal valid RGBA PNG without external image dependencies."""
    raw_rows = b"".join(b"\x00" + bytes(rgba) * width for _ in range(height))

    def _chunk(tag: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", zlib.compress(raw_rows))
        + _chunk(b"IEND", b"")
    )
    path.write_bytes(png)
    return path


def _make_synthetic_clip(path: Path, duration: float = 3.0) -> Path:
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", f"testsrc=duration={duration}:size=640x360:rate=30",
            "-f", "lavfi", "-i", f"sine=frequency=440:duration={duration}",
            "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
            str(path),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    return path


def _call_tool_sync(server: Any, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    async def _run() -> Any:
        res = await server.call_tool(name, arguments)
        if hasattr(res, "structured_content") and res.structured_content is not None:
            return res.structured_content
        if isinstance(res, tuple) and len(res) == 2 and isinstance(res[1], dict):
            return res[1]
        return res

    return asyncio.run(_run())


# ---------------------------------------------------------------------------
# 1. Config defaults, example sync, CLI overrides & campaign precedence
# ---------------------------------------------------------------------------


def test_v34_config_defaults_sync_and_cli_campaign_precedence(tmp_path: Path) -> None:
    cfg = Config()
    assert cfg.detection.strict_duration is False
    assert cfg.render.watermark == WatermarkConfig()
    assert cfg.censor == CensorConfig()
    assert cfg.llm == LlmConfig()
    assert not hasattr(cfg.llm, "api_key")
    assert "api_key" not in config_to_dict(cfg)["llm"]

    # Legacy config lacking new keys preserves exact defaults
    legacy = tmp_path / "legacy.json"
    legacy.write_text(json.dumps({"detection": {}, "render": {}}), encoding="utf-8")
    loaded = load_config(legacy, root_dir=tmp_path)
    assert loaded.detection.strict_duration is False
    assert loaded.render.watermark == WatermarkConfig()
    assert loaded.censor == CensorConfig()
    assert loaded.llm == LlmConfig()

    # Round-trip serialization
    custom = apply_overrides(
        cfg,
        {
            "detection": {"strict_duration": True},
            "render": {"watermark": {"path": "/tmp/wm.png", "position": "bottom-left", "scale": 0.22, "opacity": 0.7}},
            "censor": {"enabled": True, "audio_mode": "bleep", "extra_words": ["heck"], "bleep_hz": 880},
            "llm": {"enabled": False, "base_url": "http://127.0.0.1:11434", "model": "qwen2.5", "trim_setup": True},
        },
    )
    rt = tmp_path / "rt.json"
    rt.write_text(json.dumps(config_to_dict(custom)), encoding="utf-8")
    reloaded = load_config(rt, root_dir=tmp_path)
    assert reloaded.detection.strict_duration is True
    assert reloaded.render.watermark.path == "/tmp/wm.png"
    assert reloaded.render.watermark.position == "bottom-left"
    assert reloaded.censor.enabled is True
    assert reloaded.censor.audio_mode == "bleep"
    assert reloaded.censor.extra_words == ("heck",)
    assert reloaded.censor.bleep_hz == 880
    assert reloaded.llm.enabled is False
    assert reloaded.llm.base_url == "http://127.0.0.1:11434"
    assert reloaded.llm.trim_setup is True

    # config.example.json byte-for-byte sync
    repo_root = Path(__file__).resolve().parents[1]
    assert (repo_root / "config.example.json").read_bytes() == (
        repo_root / "src" / "dropzone_clipper" / "data" / "config.example.json"
    ).read_bytes()

    # CLI default invariant: build_cli_overrides(default_args) == {}
    parser = build_parser()
    assert build_cli_overrides(parser.parse_args(["run", "video.mp4"])) == {}
    assert build_cli_overrides(parser.parse_args(["watch", "./rec"])) == {}
    assert build_cli_overrides(parser.parse_args(["detect", "video.mp4"])) == {}

    # CLI flags emit expected overrides
    args_bleep = parser.parse_args(["run", "video.mp4", "--censor-audio", "bleep", "--no-llm-hooks"])
    assert build_cli_overrides(args_bleep) == {
        "censor": {"audio_mode": "bleep", "enabled": True},
        "llm": {"enabled": False},
    }

    # Precedence: cfg < campaign < explicit CLI overrides
    camp_dir = tmp_path / "campaigns"
    camp_dir.mkdir()
    camp_file = camp_dir / "bounty.json"
    camp_file.write_text(
        json.dumps(
            {
                "name": "bounty",
                "mode": "blur",
                "min_duration_sec": 20.0,
                "max_duration_sec": 40.0,
                "strict_duration": True,
                "censor": {"enabled": True, "audio_mode": "mute"},
                "export_kits": True,
            }
        ),
        encoding="utf-8",
    )
    base_cfg = Config(root_dir=tmp_path)
    cli_args = parser.parse_args(["run", "video.mp4", "--campaign", "bounty", "--censor-audio", "bleep"])
    merged_cfg, profile = pipeline_mod.apply_campaign_to_config(
        base_cfg,
        cli_args.campaign,
        overrides=build_cli_overrides(cli_args),
    )
    assert profile is not None
    assert profile.name == "bounty"
    assert profile.export_kits is True
    assert merged_cfg.detection.strict_duration is True
    assert merged_cfg.detection.min_duration_sec == 20.0
    assert merged_cfg.detection.max_duration_sec == 40.0
    assert merged_cfg.reframe.default_mode == "blur"
    assert merged_cfg.censor.enabled is True
    assert merged_cfg.censor.audio_mode == "bleep"  # CLI beats campaign "mute"


# ---------------------------------------------------------------------------
# 2. End-to-end FFmpeg render with censor (mute & bleep) + PNG watermark
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("audio_mode", ["mute", "bleep"])
def test_render_clip_nvenc_e2e_censor_and_watermark(tmp_path: Path, audio_mode: str) -> None:
    src_mp4 = _make_synthetic_clip(tmp_path / "src.mp4", duration=2.5)
    wm_png = _make_png(tmp_path / "logo.png")
    out_mp4 = tmp_path / f"out_{audio_mode}.mp4"

    ren_cfg = RenderConfig(
        width=540,
        height=960,
        fps=30,
        encoder="libx264",
        fallback_encoder="libx264",
        loudnorm_enabled=False,
    )
    wm_spec = WatermarkSpec(path=str(wm_png), position="top-right", scale=0.20, opacity=0.8, margin_x=20, margin_y=40)

    render_clip_nvenc(
        video_path=src_mp4,
        start=0.0,
        duration=2.0,
        layout_filter=build_blur_stack_filter(width=540, height=960),
        ass_path=None,
        output_path=out_mp4,
        fps=30,
        render_config=ren_cfg,
        censor_spans=[(0.5, 1.2)],
        censor_audio_mode=audio_mode,
        censor_bleep_hz=1000,
        watermark=wm_spec,
    )

    assert out_mp4.is_file()
    meta = probe_video(out_mp4)
    assert meta.width == 540
    assert meta.height == 960
    assert meta.duration >= 1.5
    assert has_audio_stream(out_mp4)


# ---------------------------------------------------------------------------
# 3. _render_one_clip & render_segment: censoring, meta, kits, strict_duration
# ---------------------------------------------------------------------------


def test_render_one_clip_censoring_and_strict_duration_guards(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    src_mp4 = tmp_path / "vod.mp4"
    src_mp4.write_bytes(b"fake-video")
    work_dir = tmp_path / "work"
    work_dir.mkdir()
    out_mp4 = tmp_path / "out" / "clip_censored.mp4"
    out_mp4.parent.mkdir(parents=True)

    captured_render: dict[str, Any] = {}
    captured_ass_text = {"text": ""}

    def _fake_render_nvenc(**kw: Any) -> Path:
        captured_render.update(kw)
        ass_p = kw.get("ass_path")
        if ass_p is not None and Path(ass_p).is_file():
            captured_ass_text["text"] = Path(ass_p).read_text(encoding="utf-8")
        Path(kw["output_path"]).write_bytes(b"fake-mp4")
        return Path(kw["output_path"])

    monkeypatch.setattr(pipeline_mod, "probe_video", lambda _p: VideoMeta(1920, 1080, 30.0, 60.0))
    monkeypatch.setattr(pipeline_mod, "render_clip_nvenc", _fake_render_nvenc)
    monkeypatch.setattr(publish_kit_mod, "extract_cover_frame", lambda mp4_path, cover_path=None, at_sec=None: None)
    monkeypatch.setattr(publish_kit_mod, "_probe_media_info", lambda _p: None)
    monkeypatch.setattr(publish_kit_mod, "_probe_audio_channels", lambda _p: 2)

    # Also prove strict_duration blocks trim_silence when kept_dur < min_duration_sec
    trim_called = {"called": False}
    monkeypatch.setattr(
        pipeline_mod,
        "plan_speech_keep_segments",
        lambda *_a, **_kw: [(0.0, 8.0)],  # 8s < 18s min_duration_sec!
    )
    monkeypatch.setattr(
        pipeline_mod,
        "trim_source_segment",
        lambda *_a, **_kw: trim_called.__setitem__("called", True),
    )

    words = [
        WordTiming(1.0, 1.4, "What", 0.99),
        WordTiming(1.4, 1.8, "the", 0.99),
        WordTiming(1.8, 2.3, "fuck", 0.98),
        WordTiming(2.4, 2.9, "happened!", 0.99),
        WordTiming(4.0, 4.4, "Clutch", 0.99),
        WordTiming(4.4, 4.9, "win", 0.99),
        WordTiming(4.9, 5.4, "confirmed!", 0.99),
    ]

    cfg = Config(
        detection=DetectionConfig(min_duration_sec=18.0, max_duration_sec=40.0, strict_duration=True),
        captions=CaptionsConfig(enabled=True, export_srt=True),
        reframe=ReframeConfig(default_mode="blur"),
        bg_music=BgMusicConfig(enabled=False),
        render=RenderConfig(
            trim_silence=True,
            post_description="Setup: {setup}",
            default_hashtags=("#bounty", "#gaming"),
        ),
        censor=CensorConfig(enabled=True, mask_text=True, audio_mode="bleep", reject_profane_hooks=True),
        llm=LlmConfig(enabled=False),
        queue=QueueConfig(cleanup_temp=True),
        root_dir=tmp_path,
    )

    item = pipeline_mod._render_one_clip(
        video_path=src_mp4,
        clip_start=0.0,
        clip_end=22.0,
        out_mp4=out_mp4,
        work_dir=work_dir,
        config=cfg,
        mode="blur",
        hook="HOLY SHIT WHAT A PLAY",
        story_setup="He screamed bullshit before clutching.",
        campaign="bounty-alpha",
        words=words,
        export_kits=True,
    )

    # Strict duration floor guard skipped trim_silence
    assert trim_called["called"] is False
    assert "silence_trimmed_sec" not in item

    # Hook, story_setup, ASS, SRT, post.txt, EDL, FCPXML, meta.json are all masked
    assert "SHIT" not in item["hook"].upper()
    assert "S***" in item["hook"]
    assert "bullshit" not in item["story_setup"].lower()
    assert "b*******" in item["story_setup"]
    assert item["campaign"] == "bounty-alpha"
    assert item["censor"]["enabled"] is True
    assert item["censor"]["masked_count"] == 1
    assert captured_render["censor_audio_mode"] == "bleep"
    assert len(captured_render["censor_spans"]) == 1

    assert "FUCK" not in captured_ass_text["text"].upper()
    assert "F***" in captured_ass_text["text"]

    srt_text = Path(item["srt"]).read_text(encoding="utf-8")
    assert "fuck" not in srt_text.lower()
    assert "f***" in srt_text.lower()

    post_text = Path(item["post_file"]).read_text(encoding="utf-8")
    assert "shit" not in post_text.lower()
    assert "bullshit" not in post_text.lower()
    assert "Setup: He screamed b******* before clutching." in post_text

    edl_text = Path(item["edl"]).read_text(encoding="utf-8")
    assert "SHIT" not in edl_text.upper()

    fcpxml_text = Path(item["fcpxml"]).read_text(encoding="utf-8")
    assert "SHIT" not in fcpxml_text.upper()

    meta_data = json.loads(Path(item["meta"]).read_text(encoding="utf-8"))
    assert meta_data["campaign"] == "bounty-alpha"
    assert meta_data["story_setup"] == item["story_setup"]
    assert meta_data["censor"]["audio_mode"] == "bleep"

    # render_segment rejects duration violating strict_duration
    strict_res = pipeline_mod.render_segment(
        source=str(src_mp4),
        start=0.0,
        end=5.0,
        config=cfg,
        no_asr=True,
    )
    assert "error" in strict_res
    assert "shorter than strict campaign minimum" in strict_res["error"]

    # derive_hook_text with reject_profanity skips profane clauses
    clean_hook = derive_hook_text(
        words,
        0.0,
        10.0,
        use_llm=False,
        reject_profanity=True,
    )
    assert "FUCK" not in clean_hook.upper()
    assert "CLUTCH WIN CONFIRMED" in clean_hook.upper()


# ---------------------------------------------------------------------------
# 4. Twitch chat-spike fast-path invokes generate_hook_and_story_setup
# ---------------------------------------------------------------------------


def test_twitch_chat_spike_fast_path_llm_hook_and_story_setup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    chat_file = tmp_path / "twitch_123456.chat.json"
    chat_msgs = [
        {"t": 100.0 + i * 0.4, "text": "NO WAY KEKW CLUTCH", "author": f"viewer{i}"}
        for i in range(18)
    ]
    chat_file.write_text(
        json.dumps(
            {
                "comments": [
                    {
                        "content_offset_seconds": m["t"],
                        "commenter": {"display_name": m["author"]},
                        "message": {"body": m["text"]},
                    }
                    for m in chat_msgs
                ]
            }
        ),
        encoding="utf-8",
    )

    seg_file = tmp_path / "seg.mp4"
    seg_file.write_bytes(b"fake-seg")
    llm_calls: list[dict[str, Any]] = []

    class _FakeResp:
        def __init__(self, body: str) -> None:
            self._body = body.encode("utf-8")

        def read(self) -> bytes:
            return self._body

        def __enter__(self) -> _FakeResp:
            return self

        def __exit__(self, *_a: Any) -> None:
            return None

    def _fake_urlopen(req: urllib.request.Request, timeout: float = 15.0) -> _FakeResp:
        payload = json.loads(req.data.decode("utf-8"))
        llm_calls.append(payload)
        reply = {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "hook": "1 HP CLUTCH SURVIVAL",
                                "story_setup": "After getting trapped on 1 HP, he lands an impossible final shot.",
                                "setup_start_sec": 0.0,
                                "reason": "Strong curiosity gap grounded in chat explosion.",
                            }
                        )
                    }
                }
            ]
        }
        return _FakeResp(json.dumps(reply))

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)
    monkeypatch.setattr(
        pipeline_mod,
        "probe_url_metadata",
        lambda *_a, **_kw: {"id": "v123456", "duration": 3600.0, "channel": "StreamerX", "extractor_key": "TwitchVod"},
    )
    monkeypatch.setattr(
        pipeline_mod,
        "select_chat_spike_windows",
        lambda **_kw: [
            ClipCandidate(start=85.0, end=115.0, peak=102.0, score=9.5, score_breakdown={"virality": 88.0})
        ],
    )
    monkeypatch.setattr(pipeline_mod, "download_video_section", lambda *_a, **_kw: seg_file)
    monkeypatch.setattr(pipeline_mod, "has_audio_stream", lambda _p: True)
    monkeypatch.setattr(pipeline_mod.subprocess, "run", lambda *_a, **_kw: None)
    monkeypatch.setattr(pipeline_mod, "compute_audio_bins", lambda _p: [{"t": 15.0, "db": -12.0}])
    monkeypatch.setattr(pipeline_mod, "harvest_asr_glossary", lambda *_a, **_kw: ())
    monkeypatch.setattr(
        pipeline_mod,
        "transcribe_audio",
        lambda *_a, **_kw: [
            WordTiming(1.0, 1.5, "Wait", 0.99),
            WordTiming(1.5, 2.1, "I", 0.99),
            WordTiming(2.1, 2.8, "am", 0.99),
            WordTiming(2.8, 3.5, "literally", 0.99),
            WordTiming(3.5, 4.2, "one", 0.99),
            WordTiming(4.2, 4.8, "HP!", 0.99),
        ],
    )
    monkeypatch.setattr(pipeline_mod, "probe_video", lambda _p: VideoMeta(1920, 1080, 30.0, 30.0))
    monkeypatch.setattr(
        pipeline_mod,
        "render_clip_nvenc",
        lambda **kw: Path(kw["output_path"]).write_bytes(b"fake-out"),
    )
    monkeypatch.setattr(publish_kit_mod, "extract_cover_frame", lambda mp4_path, cover_path=None, at_sec=None: None)
    monkeypatch.setattr(publish_kit_mod, "_probe_media_info", lambda _p: None)
    monkeypatch.setattr(publish_kit_mod, "_probe_audio_channels", lambda _p: 2)

    cfg = Config(
        reframe=ReframeConfig(default_mode="blur"),
        bg_music=BgMusicConfig(enabled=False),
        render=RenderConfig(post_description="{setup} — watch till the end!"),
        llm=LlmConfig(enabled=True, base_url="http://127.0.0.1:11434", model="qwen2.5:7b"),
        paths=PathsConfig(work_dir=str(tmp_path / "work"), output_dir=str(tmp_path / "out")),
        root_dir=tmp_path,
    )

    res = pipeline_mod.run_pipeline(
        source="https://www.twitch.tv/videos/123456",
        config=cfg,
        mode="blur",
        chat_path=str(chat_file),
        chat_only=True,
        export_kits=True,
    )
    assert res["ok"] is True
    assert len(llm_calls) == 1  # single LLM call, no double-call from derive_hook_text!
    assert "Twitch chat reactions:" in llm_calls[0]["messages"][1]["content"]
    clip = res["clips"][0]
    assert clip["hook"] == "1 HP CLUTCH SURVIVAL"
    assert clip["story_setup"] == "After getting trapped on 1 HP, he lands an impossible final shot."
    meta_data = json.loads(Path(clip["meta"]).read_text(encoding="utf-8"))
    assert meta_data["hook"] == "1 HP CLUTCH SURVIVAL"
    assert meta_data["story_setup"] == clip["story_setup"]
    post_text = Path(clip["post_file"]).read_text(encoding="utf-8")
    assert "After getting trapped on 1 HP, he lands an impossible final shot. — watch till the end!" in post_text


# ---------------------------------------------------------------------------
# 5. MCP (12 tools, campaigns, remote security) + Studio UI (/api/presets, /api/jobs, /api/rerender)
# ---------------------------------------------------------------------------


def test_mcp_campaigns_12_tools_and_remote_security(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    camp_dir = tmp_path / "campaigns"
    camp_dir.mkdir()
    (camp_dir / "promo.json").write_text(
        json.dumps({"name": "promo", "description": "Promo bounty", "strict_duration": True}),
        encoding="utf-8",
    )

    cfg = Config(
        queue=QueueConfig(db_path=str(tmp_path / "jobs.db")),
        server=ServerConfig(api_keys={"tok_remote": {"user_id": "remote_u1"}}),
        root_dir=tmp_path,
    )
    q = JobQueue(cfg, processor=lambda p: {"ok": True, "payload": p})
    server = mcp_mod.build_server(cfg, queue=q)
    try:
        # Exact 12 tools invariant
        tools = {t.name for t in server._tool_manager.list_tools()}
        assert len(tools) == 12

        # list_styles exposes campaigns
        styles = _call_tool_sync(server, "list_styles", {})
        assert styles["ok"] is True
        assert any(c["name"] == "promo" for c in styles["campaigns"])

        # Simulate authenticated remote caller
        from mcp.server.auth.provider import AccessToken

        fake_tok = AccessToken(token="tok_remote", client_id="remote_u1", scopes=["clip"], claims={"user_id": "remote_u1"})
        monkeypatch.setattr(mcp_mod, "get_access_token", lambda: fake_tok)

        # Remote path-traversal campaign rejected
        bad_camp_submit = _call_tool_sync(
            server,
            "submit_clip_job",
            {"source": "https://example.com/vod", "campaign": "../etc/passwd"},
        )
        assert "error" in bad_camp_submit

        bad_camp_detect = _call_tool_sync(
            server,
            "detect_highlights",
            {"source": "https://example.com/vod", "campaign": "/tmp/evil.json"},
        )
        assert "error" in bad_camp_detect

        # Remote caller injecting render.watermark.path rejected
        bad_wm_submit = _call_tool_sync(
            server,
            "submit_clip_job",
            {
                "source": "https://example.com/vod",
                "overrides": {"render": {"watermark": {"path": "/etc/passwd"}}},
            },
        )
        assert "error" in bad_wm_submit
        assert "watermark.path" in bad_wm_submit["error"]

        bad_wm_render = _call_tool_sync(
            server,
            "render_segment",
            {
                "source": "https://example.com/vod",
                "start": 0.0,
                "end": 20.0,
                "overrides": {"render": {"watermark": {"path": "/etc/shadow"}}},
            },
        )
        assert "error" in bad_wm_render
        assert "watermark.path" in bad_wm_render["error"]

        # Valid named campaign succeeds for remote caller
        good_submit = _call_tool_sync(
            server,
            "submit_clip_job",
            {
                "source": "https://example.com/vod",
                "campaign": "promo",
                "censor": True,
                "censor_audio": "bleep",
            },
        )
        assert good_submit.get("ok") is True
    finally:
        q.shutdown(wait=True)


def test_ui_presets_exposes_campaigns_and_accepts_campaign_censor(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import http.client
    import threading

    camp_dir = tmp_path / "campaigns"
    camp_dir.mkdir()
    (camp_dir / "bounty1.json").write_text(
        json.dumps({"name": "bounty1", "description": "UI bounty", "mode": "blur"}),
        encoding="utf-8",
    )
    vid = tmp_path / "input" / "clip.mp4"
    vid.parent.mkdir(parents=True)
    vid.write_bytes(b"fake-mp4")

    cfg = Config(
        paths=PathsConfig(input_dir=str(tmp_path / "input"), work_dir=str(tmp_path / "work"), output_dir=str(tmp_path / "out")),
        queue=QueueConfig(db_path=str(tmp_path / "work" / "jobs.db")),
        root_dir=tmp_path,
    )
    seen_rerender: dict[str, Any] = {}

    def _fake_render_segment(**kw: Any) -> dict[str, Any]:
        seen_rerender.update(kw)
        return {"ok": True, "clip": str(tmp_path / "out" / "rr.mp4"), "start": kw["start"], "end": kw["end"]}

    monkeypatch.setattr(ui_mod, "render_segment", _fake_render_segment)

    q = JobQueue(cfg, processor=lambda p: {"ok": True, "payload": p})
    srv = ui_mod.create_ui_server(cfg, host="127.0.0.1", port=0, queue=q)
    port = int(srv.server_address[1])
    t = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
    t.start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", "/api/presets")
        resp = conn.getresponse()
        assert resp.status == 200
        presets = json.loads(resp.read().decode("utf-8"))
        assert len(presets["modes"]) == 5
        assert len(presets["caption_presets"]) == 5
        assert any(c["name"] == "bounty1" for c in presets["campaigns"])

        # POST /api/jobs with campaign + censor
        body = json.dumps({"source": str(vid), "campaign": "bounty1", "censor": True, "censor_audio": "bleep"})
        conn.request("POST", "/api/jobs", body=body, headers={"Content-Type": "application/json"})
        resp2 = conn.getresponse()
        assert resp2.status == 202
        job_data = json.loads(resp2.read().decode("utf-8"))
        assert job_data["ok"] is True

        # POST /api/rerender with campaign + censor
        rr_body = json.dumps(
            {
                "source": str(vid),
                "start": 0.0,
                "end": 20.0,
                "campaign": "bounty1",
                "censor": True,
                "censor_audio": "mute",
            }
        )
        conn.request("POST", "/api/rerender", body=rr_body, headers={"Content-Type": "application/json"})
        resp3 = conn.getresponse()
        assert resp3.status == 200
        assert seen_rerender["campaign"] == "bounty1"
        assert seen_rerender["overrides"]["censor"] == {"audio_mode": "mute", "enabled": True}
        conn.close()
    finally:
        ui_mod.shutdown_ui_server(srv)
        t.join(timeout=2.0)
        q.shutdown(wait=True)


# ---------------------------------------------------------------------------
# 6. Targeted QA Regression Tests (B-1, H-1..H-3, M-1..M-5)
# ---------------------------------------------------------------------------


def test_b1_and_m4_remote_mcp_overrides_and_path_disclosure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from mcp.server.auth.provider import AccessToken

    camp_dir = tmp_path / "campaigns"
    camp_dir.mkdir()
    (camp_dir / "promo.json").write_text(
        json.dumps({"name": "promo", "description": "Promo"}),
        encoding="utf-8",
    )

    cfg = Config(
        queue=QueueConfig(db_path=str(tmp_path / "jobs.db")),
        server=ServerConfig(api_keys={"tok_remote": {"user_id": "remote_u1"}}),
        root_dir=tmp_path,
    )
    q = JobQueue(cfg, processor=lambda p: {"ok": True, "payload": p})
    server = mcp_mod.build_server(cfg, queue=q)
    try:
        # Local list_styles includes source_path
        local_styles = _call_tool_sync(server, "list_styles", {})
        local_promo = next(c for c in local_styles["campaigns"] if c["name"] == "promo")
        assert "source_path" in local_promo

        # Switch to authenticated remote caller
        fake_tok = AccessToken(token="tok_remote", client_id="remote_u1", scopes=["clip"], claims={"user_id": "remote_u1"})
        monkeypatch.setattr(mcp_mod, "get_access_token", lambda: fake_tok)

        # [M-4] Remote list_styles strips source_path
        remote_styles = _call_tool_sync(server, "list_styles", {})
        assert remote_styles["ok"] is True
        assert all("source_path" not in c for c in remote_styles["campaigns"])

        # [M-4] Remote missing campaign error does NOT leak filesystem directories
        miss = _call_tool_sync(
            server,
            "submit_clip_job",
            {"source": "https://example.com/vod", "campaign": "nonexistent_bounty_999"},
        )
        assert miss == {"error": "Campaign profile 'nonexistent_bounty_999' not found"}
        assert str(tmp_path) not in miss["error"]

        # [B-1] Blocked remote overrides raise ValueError and return {"error": ...} across all tools
        blocked_payloads = [
            {"llm": {"base_url": "https://attacker.example/v1"}},
            {"llm": {"model": "evil-model"}},
            {"llm": {"api_key": "exfil"}},
            {"paths": {"output_dir": "/tmp/pwn"}},
            {"queue": {"db_path": "/tmp/pwn.db"}},
            {"server": {"api_keys": {"x": {"user_id": "admin"}}}},
            {"bg_music": {"track": "/etc/passwd"}},
            {"bg_music": {"track_dir": "/etc"}},
            {"reframe": {"det_model": "/tmp/evil.pt"}},
            {"reframe": {"seg_model": "/tmp/evil-seg.pt"}},
            {"render": {"watermark": {"path": "/etc/passwd"}}},
        ]
        for ov in blocked_payloads:
            with pytest.raises(ValueError):
                mcp_mod._check_remote_overrides(ov, is_remote=True)
            res_sub = _call_tool_sync(
                server,
                "submit_clip_job",
                {"source": "https://example.com/vod", "overrides": ov},
            )
            assert "error" in res_sub and str(tmp_path) not in res_sub["error"]
            res_det = _call_tool_sync(
                server,
                "detect_highlights",
                {"source": "https://example.com/vod", "overrides": ov},
            )
            assert "error" in res_det and str(tmp_path) not in res_det["error"]
            res_seg = _call_tool_sync(
                server,
                "render_segment",
                {"source": "https://example.com/vod", "start": 0.0, "end": 15.0, "overrides": ov},
            )
            assert "error" in res_seg and str(tmp_path) not in res_seg["error"]

        # [B-1] Safe boolean llm toggles are allowed for remote callers
        safe_res = _call_tool_sync(
            server,
            "submit_clip_job",
            {
                "source": "https://example.com/vod",
                "overrides": {"llm": {"enabled": False, "trim_setup": True}},
            },
        )
        assert safe_res.get("ok") is True
    finally:
        q.shutdown(wait=True)


def test_h2_handle_override_and_m2_relative_watermark_root_dir(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root_dir = tmp_path / "project_root"
    other_cwd = tmp_path / "elsewhere"
    (root_dir / "assets").mkdir(parents=True)
    other_cwd.mkdir(parents=True)

    root_wm = _make_png(root_dir / "assets" / "brand.png")
    cwd_only_wm = _make_png(other_cwd / "cwd_logo.png")
    src_mp4 = root_dir / "vod.mp4"
    src_mp4.write_bytes(b"fake-video")
    work_dir = root_dir / "work"
    work_dir.mkdir()
    out_mp4 = root_dir / "out" / "clip_h2.mp4"
    out_mp4.parent.mkdir(parents=True)

    captured_wm: list[Any] = []

    def _fake_render_nvenc(**kw: Any) -> Path:
        captured_wm.append(kw.get("watermark"))
        Path(kw["output_path"]).write_bytes(b"fake-mp4")
        return Path(kw["output_path"])

    monkeypatch.setattr(pipeline_mod, "probe_video", lambda _p: VideoMeta(1920, 1080, 30.0, 40.0))
    monkeypatch.setattr(pipeline_mod, "render_clip_nvenc", _fake_render_nvenc)
    monkeypatch.setattr(publish_kit_mod, "extract_cover_frame", lambda mp4_path, cover_path=None, at_sec=None: None)
    monkeypatch.setattr(publish_kit_mod, "_probe_media_info", lambda _p: None)
    monkeypatch.setattr(publish_kit_mod, "_probe_audio_channels", lambda _p: 2)
    monkeypatch.chdir(other_cwd)

    cfg = Config(
        reframe=ReframeConfig(default_mode="blur", handle="@default_handle"),
        bg_music=BgMusicConfig(enabled=False),
        render=RenderConfig(
            post_extra_lines=("Follow {handle}",),
            watermark=WatermarkConfig(path="assets/brand.png"),
        ),
        llm=LlmConfig(enabled=False),
        root_dir=root_dir,
    )

    item = pipeline_mod._render_one_clip(
        video_path=src_mp4,
        clip_start=0.0,
        clip_end=20.0,
        out_mp4=out_mp4,
        work_dir=work_dir,
        config=cfg,
        mode="blur",
        hook="INSANE PLAY",
        handle="@cli_override_handle",
        export_kits=True,
    )

    # [H-2] post.txt uses eff_handle instead of config.reframe.handle
    post_text = Path(item["post_file"]).read_text(encoding="utf-8")
    assert "Follow @cli_override_handle" in post_text
    assert "@default_handle" not in post_text

    # [M-2] relative watermark.path resolved against config.root_dir despite CWD != root_dir
    assert captured_wm[0].path == str(root_wm.resolve())

    # [M-2] fallback to CWD when missing under root_dir but present in CWD
    cfg_cwd = apply_overrides(cfg, {"render": {"watermark": {"path": "cwd_logo.png"}}})
    pipeline_mod._render_one_clip(
        video_path=src_mp4,
        clip_start=0.0,
        clip_end=20.0,
        out_mp4=root_dir / "out" / "clip_m2_cwd.mp4",
        work_dir=work_dir,
        config=cfg_cwd,
        mode="blur",
        hook="INSANE PLAY",
        export_kits=False,
    )
    assert captured_wm[1].path == str(cwd_only_wm.resolve())


def test_h3_explicit_export_kits_false_overrides_campaign_everywhere(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import http.client
    import threading
    import dropzone_clipper as cli_mod

    camp_dir = tmp_path / "campaigns"
    camp_dir.mkdir()
    (camp_dir / "kits_on.json").write_text(
        json.dumps({"name": "kits_on", "mode": "blur", "export_kits": True}),
        encoding="utf-8",
    )
    vid = tmp_path / "input" / "vod.mp4"
    vid.parent.mkdir(parents=True)
    vid.write_bytes(b"fake-video")

    cfg = Config(
        paths=PathsConfig(input_dir=str(tmp_path / "input"), work_dir=str(tmp_path / "work"), output_dir=str(tmp_path / "out")),
        queue=QueueConfig(db_path=str(tmp_path / "work" / "jobs.db")),
        reframe=ReframeConfig(default_mode="blur"),
        bg_music=BgMusicConfig(enabled=False),
        llm=LlmConfig(enabled=False),
        root_dir=tmp_path,
    )

    # 1) Direct render_segment: export_kits=False overrides campaign export_kits=True; None inherits True
    seen_render_export: list[bool] = []

    def _fake_render_one_clip(**kw: Any) -> dict[str, Any]:
        seen_render_export.append(bool(kw["export_kits"]))
        return {"clip": str(kw["out_mp4"]), "start": kw["clip_start"], "end": kw["clip_end"]}

    monkeypatch.setattr(pipeline_mod, "_render_one_clip", _fake_render_one_clip)
    monkeypatch.setattr(pipeline_mod, "has_audio_stream", lambda _p: False)

    res_false = pipeline_mod.render_segment(str(vid), 0.0, 20.0, cfg, no_asr=True, export_kits=False, campaign="kits_on")
    assert res_false.get("ok") is True
    res_none = pipeline_mod.render_segment(str(vid), 0.0, 20.0, cfg, no_asr=True, export_kits=None, campaign="kits_on")
    assert res_none.get("ok") is True
    assert seen_render_export == [False, True]

    # 2) Direct run_pipeline: export_kits=False overrides campaign export_kits=True; None inherits True
    seen_render_export.clear()
    monkeypatch.setattr(
        pipeline_mod,
        "load_or_extract_signals",
        lambda **_kw: (VideoMeta(1920, 1080, 30.0, 40.0), [], [], []),
    )
    monkeypatch.setattr(
        pipeline_mod,
        "_select_candidates",
        lambda **_kw: [ClipCandidate(start=0.0, end=20.0, peak=10.0, score=8.0, score_breakdown={"virality": 80.0})],
    )
    res_p_false = pipeline_mod.run_pipeline(str(vid), cfg, mode="blur", no_asr=True, export_kits=False, campaign="kits_on")
    assert res_p_false.get("ok") is True
    res_p_none = pipeline_mod.run_pipeline(str(vid), cfg, mode="blur", no_asr=True, export_kits=None, campaign="kits_on")
    assert res_p_none.get("ok") is True
    assert seen_render_export == [False, True]

    # 3) CLI run: --no-kits -> False, omitted -> None, --export-kits -> True, default_args -> {}
    parser = build_parser()
    assert build_cli_overrides(parser.parse_args(["run", str(vid)])) == {}
    cli_seen: list[bool | None] = []
    monkeypatch.setattr(cli_mod, "load_config", lambda *_a, **_kw: cfg)
    monkeypatch.setattr(
        cli_mod,
        "run_pipeline",
        lambda *_a, **kw: (cli_seen.append(kw.get("export_kits")), {"ok": True, "clips": []})[1],
    )
    cli_mod.cmd_run(parser.parse_args(["run", str(vid), "--campaign", "kits_on", "--no-kits"]))
    cli_mod.cmd_run(parser.parse_args(["run", str(vid), "--campaign", "kits_on"]))
    cli_mod.cmd_run(parser.parse_args(["run", str(vid), "--campaign", "kits_on", "--export-kits"]))
    assert cli_seen == [False, None, True]

    # 3b) CLI watch --no-kits passes export_kits=False and overrides campaign export_kits=True
    from dropzone_clipper import watcher as watcher_mod

    watch_seen: list[bool | None] = []
    monkeypatch.setattr(
        watcher_mod,
        "watch_folder",
        lambda *_a, **kw: (watch_seen.append(kw.get("export_kits")), [])[1],
    )
    cli_mod.cmd_watch(parser.parse_args(["watch", str(vid.parent), "--campaign", "kits_on", "--no-kits", "--once"]))
    assert watch_seen == [False]

    # 4) Studio UI /api/jobs & /api/rerender: explicit false -> False; omitted -> None
    enqueued_payloads: list[dict[str, Any]] = []
    rerender_flags: list[bool | None] = []
    q = JobQueue(cfg, processor=lambda p: (enqueued_payloads.append(p), {"ok": True})[1])
    monkeypatch.setattr(
        ui_mod,
        "render_segment",
        lambda **kw: (rerender_flags.append(kw.get("export_kits")), {"ok": True, "clip": str(tmp_path / "out" / "r.mp4")})[1],
    )
    srv = ui_mod.create_ui_server(cfg, host="127.0.0.1", port=0, queue=q)
    port = int(srv.server_address[1])
    t = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
    t.start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        for body_obj in (
            {"source": str(vid), "campaign": "kits_on", "export_kits": False},
            {"source": str(vid), "campaign": "kits_on"},
        ):
            conn.request("POST", "/api/jobs", body=json.dumps(body_obj), headers={"Content-Type": "application/json"})
            resp = conn.getresponse()
            resp.read()
            assert resp.status == 202
        for body_obj in (
            {"source": str(vid), "start": 0.0, "end": 20.0, "campaign": "kits_on", "export_kits": False},
            {"source": str(vid), "start": 0.0, "end": 20.0, "campaign": "kits_on"},
        ):
            conn.request("POST", "/api/rerender", body=json.dumps(body_obj), headers={"Content-Type": "application/json"})
            resp = conn.getresponse()
            resp.read()
            assert resp.status == 200
        conn.close()
    finally:
        ui_mod.shutdown_ui_server(srv)
        t.join(timeout=2.0)
        q.shutdown(wait=True)

    assert [p["export_kits"] for p in enqueued_payloads] == [False, None]
    assert rerender_flags == [False, None]

    # 5) MCP submit_clip_job & render_segment: explicit False -> False; omitted -> None
    mcp_payloads: list[dict[str, Any]] = []
    mcp_seg_flags: list[bool | None] = []
    q_mcp = JobQueue(cfg, processor=lambda p: (mcp_payloads.append(p), {"ok": True})[1])
    monkeypatch.setattr(
        mcp_mod,
        "pipeline_render_segment",
        lambda *_a, **kw: (mcp_seg_flags.append(kw.get("export_kits")), {"ok": True, "clip": str(tmp_path / "out" / "m.mp4")})[1],
    )
    server = mcp_mod.build_server(cfg, queue=q_mcp)
    try:
        assert _call_tool_sync(server, "submit_clip_job", {"source": str(vid), "campaign": "kits_on", "export_kits": False})["ok"] is True
        assert _call_tool_sync(server, "submit_clip_job", {"source": str(vid), "campaign": "kits_on"})["ok"] is True
        assert _call_tool_sync(server, "render_segment", {"source": str(vid), "start": 0.0, "end": 20.0, "campaign": "kits_on", "export_kits": False})["ok"] is True
        assert _call_tool_sync(server, "render_segment", {"source": str(vid), "start": 0.0, "end": 20.0, "campaign": "kits_on"})["ok"] is True
    finally:
        q_mcp.shutdown(wait=True)

    assert [p["export_kits"] for p in mcp_payloads] == [False, None]
    assert mcp_seg_flags == [False, None]


def test_m1_config_watermark_censor_validation_and_ui_400(tmp_path: Path) -> None:
    import http.client
    import threading

    base = Config(root_dir=tmp_path)
    for bad_ov in (
        {"render": {"watermark": {"position": "diagonal"}}},
        {"render": {"watermark": {"scale": 0.01}}},
        {"render": {"watermark": {"scale": 0.99}}},
        {"render": {"watermark": {"scale": float("nan")}}},
        {"render": {"watermark": {"opacity": -0.1}}},
        {"render": {"watermark": {"opacity": 1.5}}},
        {"render": {"watermark": {"opacity": float("inf")}}},
        {"render": {"watermark": {"margin_x": -1}}},
        {"render": {"watermark": {"margin_y": -2}}},
        {"censor": {"audio_mode": "beep"}},
        {"censor": {"audio_mode": ""}},
    ):
        with pytest.raises(ValueError):
            apply_overrides(base, bad_ov)

    # _normalize_mode rejects invalid default_mode
    assert ui_mod._normalize_mode(None, "not_a_mode") is None
    assert ui_mod._normalize_mode("", "pip") == "greenscreen"

    # Studio UI POST /api/jobs returns 400 (never 202) on invalid watermark / censor / campaign
    vid = tmp_path / "input" / "vod.mp4"
    vid.parent.mkdir(parents=True)
    vid.write_bytes(b"fake-mp4")
    camp_dir = tmp_path / "campaigns"
    camp_dir.mkdir()
    (camp_dir / "bad_camp.json").write_text(
        json.dumps({"name": "bad_camp", "mode": "bogus_mode"}),
        encoding="utf-8",
    )

    cfg = Config(
        paths=PathsConfig(input_dir=str(tmp_path / "input"), work_dir=str(tmp_path / "work"), output_dir=str(tmp_path / "out")),
        queue=QueueConfig(db_path=str(tmp_path / "work" / "jobs.db")),
        root_dir=tmp_path,
    )
    q = JobQueue(cfg, processor=lambda p: {"ok": True})
    srv = ui_mod.create_ui_server(cfg, host="127.0.0.1", port=0, queue=q)
    port = int(srv.server_address[1])
    t = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
    t.start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        for bad_body in (
            {"source": str(vid), "overrides": {"render": {"watermark": {"position": "bad-pos"}}}},
            {"source": str(vid), "overrides": {"render": {"watermark": {"scale": 0.99}}}},
            {"source": str(vid), "overrides": {"censor": {"audio_mode": "beep"}}},
            {"source": str(vid), "campaign": "bad_camp"},
        ):
            conn.request("POST", "/api/jobs", body=json.dumps(bad_body), headers={"Content-Type": "application/json"})
            resp = conn.getresponse()
            data = json.loads(resp.read().decode("utf-8"))
            assert resp.status == 400, f"Expected 400 for {bad_body}, got {resp.status}: {data}"
            assert "error" in data
        conn.close()
    finally:
        ui_mod.shutdown_ui_server(srv)
        t.join(timeout=2.0)
        q.shutdown(wait=True)


def test_m3_cand_hook_does_not_short_circuit_llm_story_setup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from dropzone_clipper.llm_hooks import HookSetupResult

    vid = tmp_path / "vod.mp4"
    vid.write_bytes(b"fake-video")
    words = [
        WordTiming(10.0, 10.5, "Wait", 0.99),
        WordTiming(12.0, 12.6, "watch", 0.99),
        WordTiming(12.6, 13.2, "this", 0.99),
        WordTiming(20.0, 20.6, "clutch!", 0.99),
    ]
    llm_calls: list[dict[str, Any]] = []

    def _fake_generate(words_arg: Any, clip_start: float, clip_end: float, fallback_hook: str, **_kw: Any) -> HookSetupResult:
        llm_calls.append({"fallback_hook": fallback_hook, "clip_start": clip_start, "clip_end": clip_end})
        return HookSetupResult(
            hook="BETTER CURIOSITY HOOK",
            story_setup="He risks everything on the final boss fight.",
            setup_trim_sec=2.0,
            used_llm=True,
        )

    monkeypatch.setattr(pipeline_mod, "generate_hook_and_story_setup", _fake_generate)
    monkeypatch.setattr(
        pipeline_mod,
        "load_or_extract_signals",
        lambda **_kw: (VideoMeta(1920, 1080, 30.0, 60.0), [], [{"t": 20.0, "db": -10.0}], words),
    )
    monkeypatch.setattr(
        pipeline_mod,
        "_select_candidates",
        lambda **_kw: [
            ClipCandidate(
                start=10.0,
                end=35.0,
                peak=20.0,
                score=9.0,
                hook="SELECTOR CANDIDATE HOOK",
                score_breakdown={"virality": 85.0},
            )
        ],
    )
    monkeypatch.setattr(pipeline_mod, "probe_video", lambda _p: VideoMeta(1920, 1080, 30.0, 60.0))
    monkeypatch.setattr(
        pipeline_mod,
        "render_clip_nvenc",
        lambda **kw: Path(kw["output_path"]).write_bytes(b"fake-out"),
    )

    cfg = Config(
        reframe=ReframeConfig(default_mode="blur"),
        bg_music=BgMusicConfig(enabled=False),
        llm=LlmConfig(enabled=True, base_url="http://127.0.0.1:11434", model="qwen2.5:7b", trim_setup=True),
        paths=PathsConfig(work_dir=str(tmp_path / "work"), output_dir=str(tmp_path / "out")),
        root_dir=tmp_path,
    )

    # Without user --hook: cand.hook is passed as fallback_hook and generate_hook_and_story_setup STILL runs
    res = pipeline_mod.run_pipeline(str(vid), cfg, mode="blur", export_kits=False)
    assert res["ok"] is True
    assert len(llm_calls) == 1
    assert llm_calls[0]["fallback_hook"] == "SELECTOR CANDIDATE HOOK"
    clip = res["clips"][0]
    assert clip["hook"] == "BETTER CURIOSITY HOOK"
    assert clip["story_setup"] == "He risks everything on the final boss fight."
    assert clip["start"] == 12.0  # trimmed by setup_trim_sec=2.0

    # With explicit user --hook: generate_hook_and_story_setup is bypassed
    llm_calls.clear()
    res_explicit = pipeline_mod.run_pipeline(str(vid), cfg, mode="blur", hook="USER EXPLICIT HOOK", export_kits=False)
    assert res_explicit["ok"] is True
    assert llm_calls == []
    assert res_explicit["clips"][0]["hook"] == "USER EXPLICIT HOOK"
    assert "story_setup" not in res_explicit["clips"][0]


def test_m5_get_job_status_export_kits_rehydrates_campaign_and_overrides(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import time

    camp_dir = tmp_path / "campaigns"
    camp_dir.mkdir()
    (camp_dir / "sponsor_kit.json").write_text(
        json.dumps(
            {
                "name": "sponsor_kit",
                "hashtags": ["#sponsor", "#bounty"],
                "post_description": "Sponsored by {handle}",
                "handle": "@sponsor_brand",
                "censor": {"enabled": True, "mask_text": True, "audio_mode": "mute"},
            }
        ),
        encoding="utf-8",
    )

    out_dir = tmp_path / "out"
    out_dir.mkdir()
    clip_mp4 = out_dir / "demo_clip.mp4"
    clip_mp4.write_bytes(b"fake-mp4")

    monkeypatch.setattr(publish_kit_mod, "extract_cover_frame", lambda mp4_path, cover_path=None, at_sec=None: None)
    monkeypatch.setattr(publish_kit_mod, "_probe_media_info", lambda _p: None)
    monkeypatch.setattr(publish_kit_mod, "_probe_audio_channels", lambda _p: 2)

    cfg = Config(
        paths=PathsConfig(output_dir=str(out_dir), work_dir=str(tmp_path / "work")),
        queue=QueueConfig(db_path=str(tmp_path / "work" / "jobs.db")),
        root_dir=tmp_path,
    )
    q = JobQueue(
        cfg,
        processor=lambda _p: {
            "ok": True,
            "clips": [{"clip": str(clip_mp4), "hook": "HOLY SHIT CLUTCH", "start": 0.0, "end": 20.0}],
        },
    )
    server = mcp_mod.build_server(cfg, queue=q)
    try:
        sub = _call_tool_sync(
            server,
            "submit_clip_job",
            {
                "source": "https://example.com/vod",
                "campaign": "sponsor_kit",
                "export_kits": False,
                "overrides": {"render": {"post_extra_lines": ["Override line!"]}},
            },
        )
        assert sub["ok"] is True
        job_id = sub["job_id"]

        # Wait for job completion
        for _ in range(100):
            st = q.get_status(job_id)
            if st.get("status") == "completed":
                break
            time.sleep(0.02)

        # Now call get_job_status(export_kits=True) -> must apply sponsor_kit + overrides!
        st_kit = _call_tool_sync(server, "get_job_status", {"job_id": job_id, "export_kits": True})
        assert st_kit["ok"] is True
        clip_res = st_kit["result"]["clips"][0]
        post_text = Path(clip_res["post_file"]).read_text(encoding="utf-8")
        assert "Sponsored by @sponsor_brand" in post_text
        assert "Override line!" in post_text
        assert "#sponsor" in post_text
        assert "#bounty" in post_text
        assert "shit" not in post_text.lower()
    finally:
        q.shutdown(wait=True)
