"""Tests for v3.4 post-ASR dynamic window tightening, 2-stage oversample funnel,
DMCA/low-speech gate, multi-modal re-ranking, and meta.json absolute VOD timestamps."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from dropzone_clipper import pipeline as pipeline_mod
from dropzone_clipper import publish_kit as publish_kit_mod
from dropzone_clipper import signals as signals_mod
from dropzone_clipper.config import (
    AsrConfig,
    BgMusicConfig,
    CaptionsConfig,
    Config,
    DetectionConfig,
    LlmConfig,
    PathsConfig,
    QueueConfig,
    ReframeConfig,
    RenderConfig,
)
from dropzone_clipper.selector import (
    _snap_chat_reaction_window,
    compute_dialogue_quality,
    tighten_clip_window_post_asr,
)
from dropzone_clipper.signals import VideoMeta, WordTiming


# ---------------------------------------------------------------------------
# 1. _snap_chat_reaction_window plateau cap & tighten_clip_window_post_asr
# ---------------------------------------------------------------------------


def test_snap_chat_reaction_window_caps_long_plateau() -> None:
    # 12 consecutive elevated 10s bins (IRL plateau) around peak at idx=6 (t=60, z=6.0)
    chat_bins = [
        {"t": float(i * 10.0), "count": 40, "weighted": 80.0, "hype_count": 5, "z": 6.0 if i == 6 else 2.2, "burst_z": 6.0 if i == 6 else 2.2}
        for i in range(15)
    ]
    start, end = _snap_chat_reaction_window(
        peak_idx=6,
        chat_bins=chat_bins,
        bin_sec=10.0,
        duration=200.0,
        clip_len=30.0,
        pre_roll=20.0,
        lag=3.0,
        min_dur=18.0,
        max_dur=55.0,
    )
    # Walk is capped at 2 bins back (t=40) and 2 bins fwd (t=80) instead of walking 4 bins each way
    assert start >= 24.0
    assert end <= 90.0
    assert 18.0 <= (end - start) <= 55.0


def test_tighten_clip_window_trims_leading_and_trailing_dead_air() -> None:
    # 45s clip with speech ONLY from 8.0s..34.0s and quiet dead air before/after
    words: list[WordTiming] = []
    t = 8.0
    sentence_words = ["Watch", "this", "insane", "play", "right", "now."]
    idx = 0
    while t < 33.4:
        w_txt = sentence_words[idx % len(sentence_words)]
        words.append(WordTiming(start=round(t, 2), end=round(t + 0.45, 2), word=w_txt, prob=0.98))
        t += 0.55
        idx += 1
    words.append(WordTiming(start=33.5, end=34.0, word="done.", prob=0.99))

    audio_bins = [
        {
            "t": float(s),
            "db": -14.0 if 8 <= s <= 34 else -54.0,
            "voice_ratio": 0.75 if 8 <= s <= 34 else 0.0,
        }
        for s in range(45)
    ]

    new_start, new_end = tighten_clip_window_post_asr(
        words,
        audio_bins,
        45.0,
        peak_rel=22.0,
        min_dur=18.0,
        max_dur=45.0,
        target_dur=32.0,
        snap_sentences=True,
    )
    dur = new_end - new_start
    assert 0.0 <= new_start < new_end <= 45.0
    assert new_start >= 6.5
    assert new_end <= 35.5
    # Variable duration (~26-30s), NOT locked to full 45s
    assert 25.0 <= dur <= 30.5


def test_tighten_clip_window_focuses_climax_on_full_speech_clip_and_snaps_sentences() -> None:
    # Continuous speech across 0..45s (5-second sentences) with climax energy + hook keywords at 25..35s
    words: list[WordTiming] = []
    for sent_i in range(9):
        base = sent_i * 5.0
        if sent_i in (5, 6):  # 25..35s climax!
            toks = ["No", "way!", "Clutch", "play", "wtf!"]
        else:
            toks = ["Just", "walking", "around", "the", "map."]
        for k, tok in enumerate(toks):
            ws = base + k * 0.8
            we = ws + 0.65
            words.append(WordTiming(start=round(ws, 2), end=round(we, 2), word=tok, prob=0.99))

    audio_bins = [
        {
            "t": float(s),
            "db": -6.0 if 25 <= s <= 35 else -24.0,
            "voice_ratio": 0.90 if 25 <= s <= 35 else 0.35,
        }
        for s in range(45)
    ]

    new_start, new_end = tighten_clip_window_post_asr(
        words,
        audio_bins,
        45.0,
        peak_rel=30.0,
        min_dur=18.0,
        max_dur=40.0,
        target_dur=26.0,
        snap_sentences=True,
    )
    dur = new_end - new_start
    assert 18.0 <= dur <= 40.0
    assert dur < 35.0
    # Must capture the 25..35s climax window cleanly
    assert new_start <= 25.0
    assert new_end >= 34.0
    # Clean sentence boundaries (each sentence starts on multiple of 5.0 and ends on base + 3.85)
    sentence_starts = {round(i * 5.0, 2) for i in range(9)}
    sentence_ends = {round(i * 5.0 + 3.85, 2) for i in range(9)}
    assert round(new_start, 2) in sentence_starts
    assert round(new_end, 2) in sentence_ends


def test_tighten_clip_window_respects_min_dur_floor_on_short_clip() -> None:
    short_words = [
        WordTiming(start=2.0, end=2.5, word="Short", prob=0.99),
        WordTiming(start=2.6, end=3.1, word="clip.", prob=0.99),
    ]
    short_bins = [{"t": float(s), "db": -16.0 if 2 <= s <= 4 else -55.0, "voice_ratio": 0.5} for s in range(18)]

    # Clip already <= min_dur + 0.5 -> untouched
    assert tighten_clip_window_post_asr(short_words, short_bins, 18.2, min_dur=18.0, max_dur=45.0) == (0.0, 18.2)

    # Clip shorter than min_dur -> returns exact [0.0, clip_dur]
    assert tighten_clip_window_post_asr(short_words, short_bins[:12], 12.0, min_dur=18.0, max_dur=45.0) == (0.0, 12.0)

    # Longer clip (35s) with very short active burst (2s) -> never shrinks below min_dur (18s)
    s, e = tighten_clip_window_post_asr(
        short_words,
        [{"t": float(i), "db": -12.0 if 10 <= i <= 12 else -55.0, "voice_ratio": 0.6} for i in range(35)],
        35.0,
        min_dur=18.0,
        max_dur=45.0,
    )
    assert 0.0 <= s < e <= 35.0
    assert (e - s) >= 18.0 - 0.05


# ---------------------------------------------------------------------------
# 2. 2-Stage Oversample Funnel, DMCA/Low-Speech Gate, Multi-Modal Re-Rank & meta.json
# ---------------------------------------------------------------------------


def _write_six_spike_twitch_chat(path: Path) -> None:
    """Create a 1-hour Twitch VOD chat with 6 well-separated spikes of decreasing raw chat volume."""
    path.parent.mkdir(parents=True, exist_ok=True)
    comments: list[dict[str, Any]] = []
    # Steady baseline: 1 message every 30s across 3600s
    for s in range(0, 3600, 30):
        comments.append({
            "content_offset_seconds": float(s + 1.0),
            "commenter": {"display_name": f"base_{s}"},
            "message": {"body": "chilling"},
        })

    # 6 spikes (strongest chat spike is #1 -> DMCA-muted; #2 -> silent intro;
    # #3 -> flat monotone; #4 -> medium; #5 -> high-energy dialogue + hooks; #6 -> medium)
    spike_specs = [
        (300.0, 80, "CLIP THAT KEKW OMEGALUL"),   # Spike #1 (DMCA muted)
        (700.0, 65, "CLIP IT KEKW OMEGALUL"),     # Spike #2 (low-speech dead air)
        (1100.0, 55, "LMAO KEKW"),                # Spike #3 (flat monotone walking)
        (1500.0, 48, "POG KEKW"),                 # Spike #4 (medium dialogue)
        (1900.0, 42, "NO WAY KEKW CLIP THAT"),    # Spike #5 (highest audio energy + hook dialogue!)
        (2300.0, 38, "LULW KEKW"),                # Spike #6 (medium dialogue)
    ]
    for spike_t, n_msgs, body in spike_specs:
        for k in range(n_msgs):
            comments.append({
                "content_offset_seconds": spike_t + (k % 8) * 0.8,
                "commenter": {"display_name": f"u_{int(spike_t)}_{k}"},
                "message": {"body": body},
            })
    path.write_text(
        json.dumps({"streamer": {"name": "TestStreamer"}, "comments": comments}),
        encoding="utf-8",
    )


def _classify_spike_window(start: float, end: float) -> str:
    mid = 0.5 * (start + end)
    if abs(mid - 300.0) < 45.0:
        return "dmca_muted"
    if abs(mid - 700.0) < 45.0:
        return "silent_intro"
    if abs(mid - 1100.0) < 45.0:
        return "flat_monotone"
    if abs(mid - 1500.0) < 45.0:
        return "medium_a"
    if abs(mid - 1900.0) < 45.0:
        return "hype_dialogue"
    if abs(mid - 2300.0) < 45.0:
        return "medium_b"
    return "baseline"


def test_two_stage_funnel_dmca_gate_rerank_zero_dupes_and_meta_vod_timestamps(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    vod_id = "9988776655"
    vod_url = f"https://www.twitch.tv/videos/{vod_id}"
    wdir = tmp_path / "work"
    odir = tmp_path / "out"
    chat_file = wdir / "ingest" / f"twitch_{vod_id}.chat.json"
    _write_six_spike_twitch_chat(chat_file)

    download_calls: list[tuple[float, float, str]] = []
    transcribe_calls: list[str] = []
    wav_to_kind: dict[str, str] = {}

    def _fake_download_section(
        _url: str,
        start: float,
        end: float,
        out_dir: Path,
        stem: str = "seg",
    ) -> Path:
        kind = _classify_spike_window(start, end)
        download_calls.append((round(start, 2), round(end, 2), kind))
        out_dir.mkdir(parents=True, exist_ok=True)
        seg = out_dir / f"{stem}_{kind}.mp4"
        seg.write_bytes(b"fake-mp4")
        return seg

    def _fake_subprocess_run(cmd: list[str], *_a: Any, **_kw: Any) -> subprocess.CompletedProcess[str]:
        # Record wav path -> kind from the input seg filename
        in_idx = cmd.index("-i") + 1
        in_name = Path(cmd[in_idx]).stem
        out_wav = Path(cmd[-1])
        out_wav.parent.mkdir(parents=True, exist_ok=True)
        out_wav.write_bytes(b"RIFF")
        for kind in (
            "dmca_muted",
            "silent_intro",
            "flat_monotone",
            "medium_a",
            "hype_dialogue",
            "medium_b",
            "baseline",
        ):
            if kind in in_name:
                wav_to_kind[str(out_wav)] = kind
                break
        return subprocess.CompletedProcess(cmd, 0)

    def _fake_compute_audio_bins(wav_path: Path) -> list[dict[str, float]]:
        kind = wav_to_kind.get(str(wav_path), "baseline")
        if kind == "dmca_muted":
            return [{"t": float(s), "db": -60.0, "centroid": 100.0, "voice_ratio": 0.0} for s in range(30)]
        if kind == "silent_intro":
            return [{"t": float(s), "db": -30.0, "centroid": 500.0, "voice_ratio": 0.0} for s in range(30)]
        if kind in ("flat_monotone", "baseline"):
            return [{"t": float(s), "db": -26.0, "centroid": 900.0, "voice_ratio": 0.25} for s in range(30)]
        if kind == "hype_dialogue":
            return [
                {
                    "t": float(s),
                    "db": -5.0 if 8 <= s <= 22 else -20.0,
                    "centroid": 2200.0 if 8 <= s <= 22 else 1100.0,
                    "voice_ratio": 0.90 if 8 <= s <= 22 else 0.55,
                }
                for s in range(30)
            ]
        return [
            {
                "t": float(s),
                "db": -16.0 if 6 <= s <= 22 else -28.0,
                "centroid": 1300.0,
                "voice_ratio": 0.55,
            }
            for s in range(30)
        ]

    def _fake_transcribe_audio(wav_path: Path, **_kw: Any) -> list[WordTiming]:
        kind = wav_to_kind.get(str(wav_path), "baseline")
        transcribe_calls.append(str(wav_path))
        if kind in ("dmca_muted", "silent_intro"):
            return []
        if kind in ("flat_monotone", "baseline"):
            toks = ["okay", "just", "walking", "down", "the", "hallway", "right", "now", "going", "slowly."]
            return [
                WordTiming(start=round(2.0 + i * 2.5, 2), end=round(2.5 + i * 2.5, 2), word=tok, prob=0.95)
                for i, tok in enumerate(toks)
            ]
        if kind == "hype_dialogue":
            toks = [
                "No", "way!", "Wait", "what?!", "Clutch", "play", "wtf!", "Clip", "that", "right",
                "now!", "Insane", "ending", "to", "the", "entire", "match!", "No", "way", "he",
                "survived", "on", "one", "HP!", "Unbelievable", "clutch!", "Let's", "go!",
            ]
            return [
                WordTiming(start=round(1.0 + i * 0.75, 2), end=round(1.5 + i * 0.75, 2), word=tok, prob=0.99)
                for i, tok in enumerate(toks)
            ]
        toks = [
            "Pretty", "good", "moment", "here", "everyone", "saw", "that", "happen", "on", "stream",
            "today", "nice", "job", "team.",
        ]
        return [
            WordTiming(start=round(2.0 + i * 1.4, 2), end=round(2.5 + i * 1.4, 2), word=tok, prob=0.97)
            for i, tok in enumerate(toks)
        ]

    monkeypatch.setattr(
        pipeline_mod,
        "probe_url_metadata",
        lambda *_a, **_kw: {
            "id": vod_id,
            "channel": "TestStreamer",
            "extractor_key": "TwitchVod",
            "duration": 3600.0,
        },
    )
    monkeypatch.setattr(pipeline_mod, "find_twitch_downloader_cli", lambda: None)
    monkeypatch.setattr(pipeline_mod, "download_video_section", _fake_download_section)
    monkeypatch.setattr(pipeline_mod, "has_audio_stream", lambda _p: True)
    monkeypatch.setattr(pipeline_mod.subprocess, "run", _fake_subprocess_run)
    monkeypatch.setattr(pipeline_mod, "compute_audio_bins", _fake_compute_audio_bins)
    monkeypatch.setattr(pipeline_mod, "harvest_asr_glossary", lambda *_a, **_kw: ())
    monkeypatch.setattr(pipeline_mod, "transcribe_audio", _fake_transcribe_audio)
    monkeypatch.setattr(pipeline_mod, "probe_video", lambda _p: VideoMeta(1920, 1080, 30.0, 30.0))
    monkeypatch.setattr(
        pipeline_mod,
        "render_clip_nvenc",
        lambda **kw: (Path(kw["output_path"]).write_bytes(b"fake-out"), Path(kw["output_path"]))[1],
    )
    monkeypatch.setattr(publish_kit_mod, "extract_cover_frame", lambda mp4_path, cover_path=None, at_sec=None: None)
    monkeypatch.setattr(publish_kit_mod, "_probe_media_info", lambda _p: None)
    monkeypatch.setattr(publish_kit_mod, "_probe_audio_channels", lambda _p: 2)

    cfg = Config(
        detection=DetectionConfig(min_duration_sec=18.0, max_duration_sec=45.0, clip_len_sec=30.0),
        asr=AsrConfig(enabled=True, probe_model="same"),
        captions=CaptionsConfig(enabled=False),
        reframe=ReframeConfig(default_mode="blur"),
        bg_music=BgMusicConfig(enabled=True, track_dir=str(tmp_path / "empty_music_dir")),
        render=RenderConfig(render_workers=1),
        llm=LlmConfig(enabled=False),
        paths=PathsConfig(work_dir=str(wdir), output_dir=str(odir)),
        queue=QueueConfig(cleanup_temp=True),
        root_dir=tmp_path,
    )

    res = pipeline_mod.run_pipeline(
        vod_url,
        cfg,
        mode="blur",
        max_clips=4,
        work_dir=wdir,
        output_dir=odir,
    )

    assert res.get("ok") is True
    clips = res.get("clips") or []
    skipped = res.get("skipped") or []

    # 1. Spikes #1 (DMCA-muted) and #2 (low-speech dead air) rejected and recorded in skipped
    skip_reasons = {s["reason"] for s in skipped}
    assert "dmca_muted_or_silent" in skip_reasons
    assert "low_speech_dead_air" in skip_reasons
    assert len(skipped) == 2

    # 2. Spikes #3-#6 rendered (4 winners)
    assert len(clips) == 4
    rendered_kinds = [_classify_spike_window(c["start"], c["end"]) for c in clips]
    assert "dmca_muted" not in rendered_kinds
    assert "silent_intro" not in rendered_kinds
    assert set(rendered_kinds) == {"flat_monotone", "medium_a", "hype_dialogue", "medium_b"}

    # 3. High-energy + hook dialogue clip (#5, weaker initial chat!) outranks flat monotone clip (#3, stronger initial chat!)
    hype_clip = next(c for c in clips if _classify_spike_window(c["start"], c["end"]) == "hype_dialogue")
    mono_clip = next(c for c in clips if _classify_spike_window(c["start"], c["end"]) == "flat_monotone")
    assert hype_clip["virality"] > mono_clip["virality"]
    assert hype_clip["virality_rank"] < mono_clip["virality_rank"]

    # 4. ZERO duplicate section downloads and ZERO duplicate Whisper calls for winning clips!
    dl_windows = [(s, e) for s, e, _k in download_calls]
    assert len(dl_windows) == len(set(dl_windows)), f"Duplicate section downloads: {dl_windows}"
    assert len(transcribe_calls) == len(set(transcribe_calls)), f"Duplicate transcribe calls: {transcribe_calls}"
    # Winning clips were probed once in Stage 1 and reused directly in Stage 2 (no extra calls)
    assert len(transcribe_calls) == len(download_calls)

    # 5. .meta.json records TRUE absolute VOD start/end timestamps (NOT 0.0..dur!)
    for c in clips:
        meta_p = Path(c["meta"])
        assert meta_p.is_file()
        meta_data = json.loads(meta_p.read_text(encoding="utf-8"))
        assert meta_data["start"] == pytest.approx(c["start"], abs=0.01)
        assert meta_data["end"] == pytest.approx(c["end"], abs=0.01)
        assert meta_data["start"] > 500.0  # Spikes #3-#6 are at 1100..2300s, never 0.0!

    # 6. One-time bg_music missing-track observability log emitted exactly once
    stderr_out = capsys.readouterr().err
    assert stderr_out.count("bg_music enabled but no tracks found") == 1


def test_all_candidates_dmca_muted_returns_clean_empty_clips_with_skipped(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    vod_id = "111222333"
    vod_url = f"https://www.twitch.tv/videos/{vod_id}"
    wdir = tmp_path / "work"
    odir = tmp_path / "out"
    chat_file = wdir / "ingest" / f"twitch_{vod_id}.chat.json"
    chat_file.parent.mkdir(parents=True, exist_ok=True)
    chat_file.write_text(
        json.dumps({
            "streamer": {"name": "MutedStreamer"},
            "comments": [
                {"content_offset_seconds": 100.0 + k * 0.3, "commenter": {"display_name": f"u{k}"}, "message": {"body": "CLIP THAT KEKW"}}
                for k in range(25)
            ],
        }),
        encoding="utf-8",
    )

    def _fake_dl(_url: str, _s: float, _e: float, out_dir: Path, stem: str = "seg") -> Path:
        out_dir.mkdir(parents=True, exist_ok=True)
        p = out_dir / f"{stem}.mp4"
        p.write_bytes(b"muted")
        return p

    def _fake_sub(cmd: list[str], *_a: Any, **_kw: Any) -> subprocess.CompletedProcess[str]:
        Path(cmd[-1]).write_bytes(b"RIFF")
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(
        pipeline_mod,
        "probe_url_metadata",
        lambda *_a, **_kw: {"id": vod_id, "channel": "MutedStreamer", "extractor_key": "TwitchVod", "duration": 3600.0},
    )
    monkeypatch.setattr(pipeline_mod, "find_twitch_downloader_cli", lambda: None)
    monkeypatch.setattr(pipeline_mod, "download_video_section", _fake_dl)
    monkeypatch.setattr(pipeline_mod, "has_audio_stream", lambda _p: True)
    monkeypatch.setattr(pipeline_mod.subprocess, "run", _fake_sub)
    monkeypatch.setattr(
        pipeline_mod,
        "compute_audio_bins",
        lambda _wav: [{"t": float(s), "db": -60.0, "voice_ratio": 0.0} for s in range(25)],
    )
    monkeypatch.setattr(pipeline_mod, "harvest_asr_glossary", lambda *_a, **_kw: ())
    monkeypatch.setattr(pipeline_mod, "transcribe_audio", lambda *_a, **_kw: [])

    cfg = Config(
        asr=AsrConfig(enabled=True),
        reframe=ReframeConfig(default_mode="blur"),
        bg_music=BgMusicConfig(enabled=False),
        llm=LlmConfig(enabled=False),
        paths=PathsConfig(work_dir=str(wdir), output_dir=str(odir)),
        root_dir=tmp_path,
    )

    res = pipeline_mod.run_pipeline(vod_url, cfg, mode="blur", max_clips=2, work_dir=wdir, output_dir=odir)
    assert res.get("ok") is True
    assert res.get("clips") == []
    assert len(res.get("skipped") or []) >= 1
    assert all(s["reason"] == "dmca_muted_or_silent" for s in res["skipped"])
    # Temp section files were deleted immediately upon rejection
    assert list((wdir / "sections").glob("*.mp4")) == []


def test_stage1_mid_probe_cancel_cleans_temp_files_and_emits_selecting_progress(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    vod_id = "444333222"
    vod_url = f"https://www.twitch.tv/videos/{vod_id}"
    wdir = tmp_path / "work"
    odir = tmp_path / "out"
    chat_file = wdir / "ingest" / f"twitch_{vod_id}.chat.json"
    _write_six_spike_twitch_chat(chat_file)

    cancelled = {"flag": False}
    probe_count = {"n": 0}
    progress_events: list[tuple[str, float]] = []

    def _fake_dl(_url: str, _s: float, _e: float, out_dir: Path, stem: str = "seg") -> Path:
        out_dir.mkdir(parents=True, exist_ok=True)
        p = out_dir / f"{stem}.mp4"
        p.write_bytes(b"fake-seg")
        return p

    def _fake_sub(cmd: list[str], *_a: Any, **_kw: Any) -> subprocess.CompletedProcess[str]:
        Path(cmd[-1]).write_bytes(b"RIFF")
        return subprocess.CompletedProcess(cmd, 0)

    def _fake_transcribe(_wav: Path, **_kw: Any) -> list[WordTiming]:
        probe_count["n"] += 1
        if probe_count["n"] >= 2:
            # Simulate user cancel arriving while probe #2's seg_file + seg_wav exist on disk
            cancelled["flag"] = True
            raise RuntimeError("interrupted by cancel")
        return [
            WordTiming(start=round(1.0 + i * 1.0, 2), end=round(1.6 + i * 1.0, 2), word=f"word{i}", prob=0.99)
            for i in range(10)
        ]

    monkeypatch.setattr(
        pipeline_mod,
        "probe_url_metadata",
        lambda *_a, **_kw: {"id": vod_id, "channel": "CancelStreamer", "extractor_key": "TwitchVod", "duration": 3600.0},
    )
    monkeypatch.setattr(pipeline_mod, "find_twitch_downloader_cli", lambda: None)
    monkeypatch.setattr(pipeline_mod, "download_video_section", _fake_dl)
    monkeypatch.setattr(pipeline_mod, "has_audio_stream", lambda _p: True)
    monkeypatch.setattr(pipeline_mod.subprocess, "run", _fake_sub)
    monkeypatch.setattr(
        pipeline_mod,
        "compute_audio_bins",
        lambda _wav: [{"t": float(s), "db": -12.0, "voice_ratio": 0.7} for s in range(25)],
    )
    monkeypatch.setattr(pipeline_mod, "harvest_asr_glossary", lambda *_a, **_kw: ())
    monkeypatch.setattr(pipeline_mod, "transcribe_audio", _fake_transcribe)

    cfg = Config(
        asr=AsrConfig(enabled=True),
        reframe=ReframeConfig(default_mode="blur"),
        bg_music=BgMusicConfig(enabled=False),
        llm=LlmConfig(enabled=False),
        paths=PathsConfig(work_dir=str(wdir), output_dir=str(odir)),
        queue=QueueConfig(cleanup_temp=True),
        root_dir=tmp_path,
    )

    res = pipeline_mod.run_pipeline(
        vod_url,
        cfg,
        mode="blur",
        max_clips=3,
        work_dir=wdir,
        output_dir=odir,
        cancel_check=lambda: cancelled["flag"],
        progress_cb=lambda stage, pct, _eta=None: progress_events.append((stage, pct)),
    )

    assert res.get("ok") is False
    assert res.get("status") == "cancelled"
    # Zero leaked probe seg_file (.mp4) or seg_wav (.wav) in work/
    assert list(wdir.rglob("*.mp4")) == []
    assert list(wdir.rglob("*.wav")) == []
    # Incremental selecting progress heartbeats emitted in (0.35, 0.43] and monotonic
    selecting_pcts = [pct for st, pct in progress_events if st == "selecting"]
    assert len(selecting_pcts) >= 3  # initial 0.35 + probe #1 + probe #2
    assert all(0.35 <= p <= 0.43 for p in selecting_pcts)
    assert selecting_pcts == sorted(selecting_pcts)
    assert selecting_pcts[-1] > 0.35


# ---------------------------------------------------------------------------
# 3. Dialogue Lexical Diversity / Crowd-Filler Filter & Stage 1 Fast Probe Model
# ---------------------------------------------------------------------------


def _words_from_tokens(tokens: list[str], *, start: float = 0.5, step: float = 0.55) -> list[WordTiming]:
    return [
        WordTiming(
            start=round(start + i * step, 2),
            end=round(start + i * step + min(0.42, step * 0.8), 2),
            word=tok,
            prob=0.98,
        )
        for i, tok in enumerate(tokens)
    ]


def test_compute_dialogue_quality_rich_banter_vs_sparse_vs_crowd_filler_vs_empty() -> None:
    # 1. Rich multi-turn banter (Biggie Smalls / Miles Morales style confrontation & punchline)
    banter_tokens = (
        "What you mean I look alright? You literally walked up calling me Biggie Smalls "
        "in front of the whole neighborhood! Peter Parker would never disrespect Miles Morales "
        "like that on live stream, give me a hug before chat clips this entire confrontation!"
    ).split()
    banter_words = _words_from_tokens(banter_tokens, start=0.5, step=0.6)
    dq_banter = compute_dialogue_quality(banter_words, 0.0, 28.0)
    assert dq_banter["is_repetitive_filler"] is False
    assert dq_banter["dialogue_score"] >= 70.0
    assert dq_banter["unique_content_words"] >= 16
    assert dq_banter["sustained_coverage"] >= 0.60

    # 2. Sparse back-half yelling (strong 8s open, then sparse "yo" yelling over 22s -> 30s total)
    open_words = _words_from_tokens(
        ["Wait", "check", "that", "crazy", "stunt", "right", "there!"],
        start=0.5,
        step=0.6,
    )
    sparse_yells = [
        WordTiming(start=10.5, end=10.9, word="yo", prob=0.95),
        WordTiming(start=15.5, end=15.9, word="yo", prob=0.95),
        WordTiming(start=20.5, end=20.9, word="yo", prob=0.95),
        WordTiming(start=25.5, end=25.9, word="yo", prob=0.95),
    ]
    dq_sparse = compute_dialogue_quality(open_words + sparse_yells, 0.0, 30.0)
    assert dq_sparse["sustained_coverage"] < 0.45

    # 3. Pure repetitive crowd filler ("go in" x8 + "watch out" x15)
    crowd_tokens = (["go", "in"] * 8) + (["watch", "out"] * 15)
    crowd_words = _words_from_tokens(crowd_tokens, start=0.5, step=0.55)
    dq_crowd = compute_dialogue_quality(crowd_words, 0.0, 28.0)
    assert dq_crowd["is_repetitive_filler"] is True
    assert dq_crowd["top_token_share"] >= 0.42
    assert dq_crowd["dialogue_score"] <= 35.0

    # 4. Unigram yelling ("yo" x10)
    yo_words = _words_from_tokens(["yo"] * 10, start=0.5, step=0.5)
    dq_yo = compute_dialogue_quality(yo_words, 0.0, 10.0)
    assert dq_yo["is_repetitive_filler"] is True
    assert dq_yo["top_token_share"] >= 0.99
    assert dq_yo["dialogue_score"] <= 35.0

    # 5. Empty words / degenerate range -> neutral dict (unaffected no_asr behavior)
    dq_empty = compute_dialogue_quality([], 0.0, 30.0)
    assert dq_empty == {
        "word_count": 0,
        "unique_words": 0,
        "unique_content_words": 0,
        "lexical_diversity": 0.0,
        "top_token_share": 0.0,
        "sustained_coverage": 0.0,
        "dialogue_score": 50.0,
        "is_repetitive_filler": False,
    }
    assert compute_dialogue_quality(banter_words, 10.0, 10.0) == dq_empty


def test_stage1_funnel_demotes_crowd_filler_and_continues_probing_past_filler(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    vod_id = "2916135200"
    vod_url = f"https://www.twitch.tv/videos/{vod_id}"
    wdir = tmp_path / "work"
    odir = tmp_path / "out"
    chat_file = wdir / "ingest" / f"twitch_{vod_id}.chat.json"
    _write_six_spike_twitch_chat(chat_file)

    probed_kinds: list[str] = []
    wav_to_kind: dict[str, str] = {}

    def _fake_download_section(
        _url: str,
        start: float,
        end: float,
        out_dir: Path,
        stem: str = "seg",
    ) -> Path:
        kind = _classify_spike_window(start, end)
        probed_kinds.append(kind)
        out_dir.mkdir(parents=True, exist_ok=True)
        seg = out_dir / f"{stem}_{kind}.mp4"
        seg.write_bytes(b"fake-mp4")
        return seg

    def _fake_subprocess_run(cmd: list[str], *_a: Any, **_kw: Any) -> subprocess.CompletedProcess[str]:
        in_idx = cmd.index("-i") + 1
        in_name = Path(cmd[in_idx]).stem
        out_wav = Path(cmd[-1])
        out_wav.parent.mkdir(parents=True, exist_ok=True)
        out_wav.write_bytes(b"RIFF")
        for kind in (
            "dmca_muted",
            "silent_intro",
            "flat_monotone",
            "medium_a",
            "hype_dialogue",
            "medium_b",
            "baseline",
        ):
            if kind in in_name:
                wav_to_kind[str(out_wav)] = kind
                break
        return subprocess.CompletedProcess(cmd, 0)

    # Top 4 strongest chat spikes (#1..#4) are repetitive crowd filler; spikes #5 and #6 are rich banter!
    filler_kinds = {"dmca_muted", "silent_intro", "flat_monotone", "medium_a"}
    crowd_filler_tokens = (["go", "in"] * 8) + (["watch", "out"] * 15)
    banter_a_tokens = (
        "What you mean I look alright? You walked straight up calling me Biggie Smalls "
        "in front of everybody on the sidewalk! Nobody asked for that roast, clip that "
        "confrontation right now before security laughs us off the block!"
    ).split()
    banter_b_tokens = (
        "Peter Parker really hugged Miles Morales right in the middle of Times Square "
        "while tourists screamed for pictures! Unbelievable plot twist, the whole street "
        "cheered when he dropped the punchline on live broadcast!"
    ).split()

    def _fake_transcribe_audio(wav_path: Path, **_kw: Any) -> list[WordTiming]:
        kind = wav_to_kind.get(str(wav_path), "baseline")
        if kind in filler_kinds:
            return _words_from_tokens(crowd_filler_tokens, start=0.5, step=0.55)
        if kind == "hype_dialogue":
            return _words_from_tokens(banter_a_tokens, start=0.5, step=0.62)
        return _words_from_tokens(banter_b_tokens, start=0.5, step=0.62)

    monkeypatch.setattr(
        pipeline_mod,
        "probe_url_metadata",
        lambda *_a, **_kw: {
            "id": vod_id,
            "channel": "IRLStreamer",
            "extractor_key": "TwitchVod",
            "duration": 3600.0,
        },
    )
    monkeypatch.setattr(pipeline_mod, "find_twitch_downloader_cli", lambda: None)
    monkeypatch.setattr(pipeline_mod, "download_video_section", _fake_download_section)
    monkeypatch.setattr(pipeline_mod, "has_audio_stream", lambda _p: True)
    monkeypatch.setattr(pipeline_mod.subprocess, "run", _fake_subprocess_run)
    monkeypatch.setattr(
        pipeline_mod,
        "compute_audio_bins",
        lambda _wav: [{"t": float(s), "db": -12.0, "centroid": 1500.0, "voice_ratio": 0.75} for s in range(30)],
    )
    monkeypatch.setattr(pipeline_mod, "harvest_asr_glossary", lambda *_a, **_kw: ())
    monkeypatch.setattr(pipeline_mod, "transcribe_audio", _fake_transcribe_audio)
    monkeypatch.setattr(pipeline_mod, "probe_video", lambda _p: VideoMeta(1920, 1080, 30.0, 30.0))
    monkeypatch.setattr(
        pipeline_mod,
        "render_clip_nvenc",
        lambda **kw: (Path(kw["output_path"]).write_bytes(b"fake-out"), Path(kw["output_path"]))[1],
    )
    monkeypatch.setattr(publish_kit_mod, "extract_cover_frame", lambda mp4_path, cover_path=None, at_sec=None: None)
    monkeypatch.setattr(publish_kit_mod, "_probe_media_info", lambda _p: None)
    monkeypatch.setattr(publish_kit_mod, "_probe_audio_channels", lambda _p: 2)

    cfg = Config(
        detection=DetectionConfig(min_duration_sec=18.0, max_duration_sec=45.0, clip_len_sec=30.0),
        asr=AsrConfig(enabled=True, model="base", device="cpu"),
        captions=CaptionsConfig(enabled=False),
        reframe=ReframeConfig(default_mode="blur"),
        bg_music=BgMusicConfig(enabled=False),
        render=RenderConfig(render_workers=1),
        llm=LlmConfig(enabled=False),
        paths=PathsConfig(work_dir=str(wdir), output_dir=str(odir)),
        queue=QueueConfig(cleanup_temp=True),
        root_dir=tmp_path,
    )

    # max_clips=2 -> probe_target=4, pool_k=6.
    # Because top 4 spikes are crowd filler, smart early-stop must NOT halt at 4; it probes #5 & #6!
    res = pipeline_mod.run_pipeline(
        vod_url,
        cfg,
        mode="blur",
        max_clips=2,
        work_dir=wdir,
        output_dir=odir,
    )

    assert res.get("ok") is True
    assert len(probed_kinds) == 6
    clips = res.get("clips") or []
    assert len(clips) == 2
    rendered_kinds = {_classify_spike_window(c["start"], c["end"]) for c in clips}
    assert rendered_kinds == {"hype_dialogue", "medium_b"}
    for c in clips:
        sb = c.get("score_breakdown") or {}
        assert sb.get("is_repetitive_filler") is False
        assert sb.get("dialogue_score", 0.0) >= 70.0
        assert isinstance(sb.get("dialogue_quality"), dict)


def test_resolve_stage1_probe_model_and_cpu_stage2_upgrade_vs_zero_retranscribe(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 1. Unit checks on _resolve_stage1_probe_model
    monkeypatch.setattr(signals_mod, "resolve_effective_whisper_device", lambda *_a: ("cuda", "int8_float16"), raising=False)
    assert pipeline_mod._resolve_stage1_probe_model(
        SimpleNamespace(asr=SimpleNamespace(model="large-v3-turbo", device="auto", compute_type="int8_float16", probe_model="auto"))  # type: ignore[arg-type]
    ) == "large-v3-turbo"

    monkeypatch.setattr(signals_mod, "resolve_effective_whisper_device", lambda *_a: ("cpu", "int8"), raising=False)
    assert pipeline_mod._resolve_stage1_probe_model(
        SimpleNamespace(asr=SimpleNamespace(model="large-v3-turbo", device="cpu", compute_type="int8", probe_model="auto"))  # type: ignore[arg-type]
    ) == "base"
    assert pipeline_mod._resolve_stage1_probe_model(
        SimpleNamespace(asr=SimpleNamespace(model="tiny.en", device="cpu", compute_type="int8", probe_model="auto"))  # type: ignore[arg-type]
    ) == "tiny.en"
    assert pipeline_mod._resolve_stage1_probe_model(
        SimpleNamespace(asr=SimpleNamespace(model="large-v3-turbo", device="cpu", compute_type="int8", probe_model="same"))  # type: ignore[arg-type]
    ) == "large-v3-turbo"
    assert pipeline_mod._resolve_stage1_probe_model(
        SimpleNamespace(asr=SimpleNamespace(model="large-v3-turbo", device="cpu", compute_type="int8", probe_model="small"))  # type: ignore[arg-type]
    ) == "small"

    # 2. End-to-end CPU probe_model="auto" -> Stage 1 uses "base", Stage 2 upgrades ONLY the 2 winners to "large-v3-turbo"
    vod_id = "5566778899"
    vod_url = f"https://www.twitch.tv/videos/{vod_id}"
    wdir = tmp_path / "work_cpu"
    odir = tmp_path / "out_cpu"
    chat_file = wdir / "ingest" / f"twitch_{vod_id}.chat.json"
    _write_six_spike_twitch_chat(chat_file)

    transcribe_log: list[tuple[str, str]] = []
    download_count = {"n": 0}
    banter_words = _words_from_tokens(
        (
            "No way he actually pulled off that unbelievable street magic trick right "
            "in front of the entire crowd while everyone lost their minds cheering!"
        ).split(),
        start=0.5,
        step=0.65,
    )

    def _fake_dl(_url: str, _s: float, _e: float, out_dir: Path, stem: str = "seg") -> Path:
        download_count["n"] += 1
        out_dir.mkdir(parents=True, exist_ok=True)
        p = out_dir / f"{stem}.mp4"
        p.write_bytes(b"fake-mp4")
        return p

    def _fake_sub(cmd: list[str], *_a: Any, **_kw: Any) -> subprocess.CompletedProcess[str]:
        out_wav = Path(cmd[-1])
        out_wav.parent.mkdir(parents=True, exist_ok=True)
        out_wav.write_bytes(b"RIFF")
        return subprocess.CompletedProcess(cmd, 0)

    def _fake_transcribe(wav_path: Path, **kw: Any) -> list[WordTiming]:
        asr_cfg = kw.get("asr_config")
        model_used = str(getattr(asr_cfg, "model", kw.get("model_size", "")))
        transcribe_log.append((str(wav_path), model_used))
        return list(banter_words)

    monkeypatch.setattr(
        pipeline_mod,
        "probe_url_metadata",
        lambda *_a, **_kw: {"id": vod_id, "channel": "CpuStreamer", "extractor_key": "TwitchVod", "duration": 3600.0},
    )
    monkeypatch.setattr(pipeline_mod, "find_twitch_downloader_cli", lambda: None)
    monkeypatch.setattr(pipeline_mod, "download_video_section", _fake_dl)
    monkeypatch.setattr(pipeline_mod, "has_audio_stream", lambda _p: True)
    monkeypatch.setattr(pipeline_mod.subprocess, "run", _fake_sub)
    monkeypatch.setattr(
        pipeline_mod,
        "compute_audio_bins",
        lambda _wav: [{"t": float(s), "db": -12.0, "centroid": 1500.0, "voice_ratio": 0.75} for s in range(30)],
    )
    monkeypatch.setattr(pipeline_mod, "harvest_asr_glossary", lambda *_a, **_kw: ())
    monkeypatch.setattr(pipeline_mod, "transcribe_audio", _fake_transcribe)
    monkeypatch.setattr(pipeline_mod, "probe_video", lambda _p: VideoMeta(1920, 1080, 30.0, 30.0))
    monkeypatch.setattr(
        pipeline_mod,
        "render_clip_nvenc",
        lambda **kw: (Path(kw["output_path"]).write_bytes(b"fake-out"), Path(kw["output_path"]))[1],
    )
    monkeypatch.setattr(publish_kit_mod, "extract_cover_frame", lambda mp4_path, cover_path=None, at_sec=None: None)
    monkeypatch.setattr(publish_kit_mod, "_probe_media_info", lambda _p: None)
    monkeypatch.setattr(publish_kit_mod, "_probe_audio_channels", lambda _p: 2)

    cfg_cpu_upgrade = Config(
        detection=DetectionConfig(min_duration_sec=18.0, max_duration_sec=45.0, clip_len_sec=30.0),
        asr=AsrConfig(enabled=True, model="large-v3-turbo", device="cpu"),
        captions=CaptionsConfig(enabled=False),
        reframe=ReframeConfig(default_mode="blur"),
        bg_music=BgMusicConfig(enabled=False),
        render=RenderConfig(render_workers=1),
        llm=LlmConfig(enabled=False),
        paths=PathsConfig(work_dir=str(wdir), output_dir=str(odir)),
        queue=QueueConfig(cleanup_temp=True),
        root_dir=tmp_path,
    )

    res_cpu = pipeline_mod.run_pipeline(
        vod_url,
        cfg_cpu_upgrade,
        mode="blur",
        max_clips=2,
        work_dir=wdir,
        output_dir=odir,
    )
    assert res_cpu.get("ok") is True
    assert len(res_cpu.get("clips") or []) == 2
    stage1_calls = [m for _p, m in transcribe_log if m == "base"]
    stage2_calls = [m for _p, m in transcribe_log if m == "large-v3-turbo"]
    assert len(stage1_calls) == download_count["n"] == 4  # probe_target=4 for max_clips=2
    assert len(stage2_calls) == 2  # ONLY the 2 winning clips upgraded!

    # 3. When probe_model == cfg.asr.model (CPU + model="base"), ZERO Stage 2 re-transcribe happens!
    transcribe_log.clear()
    download_count["n"] = 0
    wdir_same = tmp_path / "work_same"
    odir_same = tmp_path / "out_same"
    _write_six_spike_twitch_chat(wdir_same / "ingest" / f"twitch_{vod_id}.chat.json")
    cfg_same = Config(
        detection=DetectionConfig(min_duration_sec=18.0, max_duration_sec=45.0, clip_len_sec=30.0),
        asr=AsrConfig(enabled=True, model="base", device="cpu"),
        captions=CaptionsConfig(enabled=False),
        reframe=ReframeConfig(default_mode="blur"),
        bg_music=BgMusicConfig(enabled=False),
        render=RenderConfig(render_workers=1),
        llm=LlmConfig(enabled=False),
        paths=PathsConfig(work_dir=str(wdir_same), output_dir=str(odir_same)),
        queue=QueueConfig(cleanup_temp=True),
        root_dir=tmp_path,
    )
    res_same = pipeline_mod.run_pipeline(
        vod_url,
        cfg_same,
        mode="blur",
        max_clips=2,
        work_dir=wdir_same,
        output_dir=odir_same,
    )
    assert res_same.get("ok") is True
    assert len(res_same.get("clips") or []) == 2
    assert len(transcribe_log) == download_count["n"] == 4
    assert all(m == "base" for _p, m in transcribe_log)


def test_filler_floor_zero_never_inflates_and_mid_stage1_cuda_fallback_switches_to_base(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    vod_id = "7788990011"
    vod_url = f"https://www.twitch.tv/videos/{vod_id}"
    wdir = tmp_path / "work_qa"
    odir = tmp_path / "out_qa"
    chat_file = wdir / "ingest" / f"twitch_{vod_id}.chat.json"
    chat_file.parent.mkdir(parents=True, exist_ok=True)
    # Exactly 3 separated spikes: #1 (300s, strongest chat) = filler; #2 (700s) & #3 (1100s) = clean sparse
    comments: list[dict[str, Any]] = []
    for spike_t, n_msgs in ((300.0, 60), (700.0, 45), (1100.0, 35)):
        for k in range(n_msgs):
            comments.append({
                "content_offset_seconds": spike_t + (k % 8) * 0.7,
                "commenter": {"display_name": f"u_{int(spike_t)}_{k}"},
                "message": {"body": "CLIP THAT KEKW"},
            })
    chat_file.write_text(
        json.dumps({"streamer": {"name": "QaStreamer"}, "comments": comments}),
        encoding="utf-8",
    )

    wav_to_kind: dict[str, str] = {}
    stage1_models: list[str] = []

    def _fake_dl(_url: str, start: float, end: float, out_dir: Path, stem: str = "seg") -> Path:
        kind = _classify_spike_window(start, end)
        out_dir.mkdir(parents=True, exist_ok=True)
        p = out_dir / f"{stem}_{kind}.mp4"
        p.write_bytes(b"fake-mp4")
        return p

    def _fake_sub(cmd: list[str], *_a: Any, **_kw: Any) -> subprocess.CompletedProcess[str]:
        in_name = Path(cmd[cmd.index("-i") + 1]).stem
        out_wav = Path(cmd[-1])
        out_wav.parent.mkdir(parents=True, exist_ok=True)
        out_wav.write_bytes(b"RIFF")
        for kind in ("dmca_muted", "silent_intro", "flat_monotone"):
            if kind in in_name:
                wav_to_kind[str(out_wav)] = kind
                break
        return subprocess.CompletedProcess(cmd, 0)

    filler_words = _words_from_tokens((["watch", "out"] * 12), start=0.5, step=0.6)
    # Clean sparse clip: diverse content words concentrated in first 8s (sustained_coverage < 0.45, not filler)
    clean_sparse_words = _words_from_tokens(
        ["Check", "out", "this", "wild", "stunt", "skateboard", "flip", "downtown", "today!"],
        start=0.5,
        step=0.65,
    )

    # Start with CUDA healthy; probe #1 flips _WHISPER_CUDA_BROKEN = True mid-Stage-1
    monkeypatch.setattr(signals_mod, "resolve_whisper_device", lambda *_a: ("cuda", "int8_float16"))
    monkeypatch.setattr(signals_mod, "_WHISPER_CUDA_BROKEN", False)

    def _fake_transcribe(wav_path: Path, **kw: Any) -> list[WordTiming]:
        kind = wav_to_kind.get(str(wav_path), "")
        model_used = str(getattr(kw.get("asr_config"), "model", ""))
        stage1_models.append(model_used)
        if len(stage1_models) == 1:
            signals_mod._WHISPER_CUDA_BROKEN = True
        if kind == "dmca_muted":
            return list(filler_words)
        return list(clean_sparse_words)

    def _fake_breakdown(*, start: float, end: float, **_kw: Any) -> dict[str, float]:
        kind = _classify_spike_window(start, end)
        # Low-virality filler (8.0) vs clean sparse clip (15.0)
        base_vir = 8.0 if kind == "dmca_muted" else 15.0
        return {"virality": base_vir, "energy": base_vir, "chat": base_vir, "hook": base_vir, "voice_bookmark": 0.0}

    monkeypatch.setattr(
        pipeline_mod,
        "probe_url_metadata",
        lambda *_a, **_kw: {"id": vod_id, "channel": "QaStreamer", "extractor_key": "TwitchVod", "duration": 3600.0},
    )
    monkeypatch.setattr(pipeline_mod, "find_twitch_downloader_cli", lambda: None)
    monkeypatch.setattr(pipeline_mod, "download_video_section", _fake_dl)
    monkeypatch.setattr(pipeline_mod, "has_audio_stream", lambda _p: True)
    monkeypatch.setattr(pipeline_mod.subprocess, "run", _fake_sub)
    monkeypatch.setattr(
        pipeline_mod,
        "compute_audio_bins",
        lambda _wav: [{"t": float(s), "db": -12.0, "centroid": 1500.0, "voice_ratio": 0.7} for s in range(30)],
    )
    monkeypatch.setattr(pipeline_mod, "harvest_asr_glossary", lambda *_a, **_kw: ())
    monkeypatch.setattr(pipeline_mod, "transcribe_audio", _fake_transcribe)
    monkeypatch.setattr(pipeline_mod, "_compute_score_breakdown", _fake_breakdown)
    monkeypatch.setattr(pipeline_mod, "probe_video", lambda _p: VideoMeta(1920, 1080, 30.0, 30.0))
    monkeypatch.setattr(
        pipeline_mod,
        "render_clip_nvenc",
        lambda **kw: (Path(kw["output_path"]).write_bytes(b"fake-out"), Path(kw["output_path"]))[1],
    )
    monkeypatch.setattr(publish_kit_mod, "extract_cover_frame", lambda mp4_path, cover_path=None, at_sec=None: None)
    monkeypatch.setattr(publish_kit_mod, "_probe_media_info", lambda _p: None)
    monkeypatch.setattr(publish_kit_mod, "_probe_audio_channels", lambda _p: 2)

    cfg = Config(
        detection=DetectionConfig(min_duration_sec=18.0, max_duration_sec=45.0, clip_len_sec=30.0),
        asr=AsrConfig(enabled=True, model="large-v3-turbo", probe_model="auto", device="auto"),
        captions=CaptionsConfig(enabled=False),
        reframe=ReframeConfig(default_mode="blur"),
        bg_music=BgMusicConfig(enabled=False),
        render=RenderConfig(render_workers=1),
        llm=LlmConfig(enabled=False),
        paths=PathsConfig(work_dir=str(wdir), output_dir=str(odir)),
        queue=QueueConfig(cleanup_temp=True),
        root_dir=tmp_path,
    )

    res = pipeline_mod.run_pipeline(
        vod_url,
        cfg,
        mode="blur",
        max_clips=3,
        work_dir=wdir,
        output_dir=odir,
    )
    assert res.get("ok") is True
    clips = res.get("clips") or []
    assert len(clips) == 3

    # 1. Per-probe re-resolution: probe #1 ran on large-v3-turbo (CUDA), then probes #2..#3 immediately dropped to base!
    assert stage1_models[0] == "large-v3-turbo"
    assert stage1_models[1:3] == ["base", "base"]

    # 2. Low-virality filler clip (dmca_muted, initial vir=8.0) is clamped to 0.0 (never inflated to 10.0)
    #    and ranks strictly below every clean sparse clip!
    filler_clip = next(c for c in clips if _classify_spike_window(c["start"], c["end"]) == "dmca_muted")
    sparse_clips = [c for c in clips if _classify_spike_window(c["start"], c["end"]) != "dmca_muted"]
    assert filler_clip["virality"] == 0.0
    assert filler_clip["virality_rank"] == 3
    assert len(sparse_clips) == 2
    assert all(c["virality"] > 0.0 and c["virality_rank"] < filler_clip["virality_rank"] for c in sparse_clips)
