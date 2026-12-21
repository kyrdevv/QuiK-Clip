"""Tests for v3.4 signal quality (chat comedy/shock + cold-start/intro/poll dampening) and Whisper model caching."""

from __future__ import annotations

import ctypes
import json
import site
import sys
import types
import wave
from pathlib import Path
from typing import Any

import numpy as np
import pytest

import dropzone_clipper.signals as sig_mod
from dropzone_clipper.config import (
    AsrConfig,
    Config,
    apply_overrides,
    config_to_dict,
    load_config,
)
from dropzone_clipper.signals import (
    _analyze_chat_message,
    _preload_cuda_libs,
    _score_chat_message,
    compute_chat_bins,
    load_chat_messages,
    release_whisper_cache,
    resolve_effective_whisper_device,
    transcribe_audio,
)


def _write_pcm16_wav(path: Path, samples: np.ndarray, rate: int = 16000) -> Path:
    pcm = np.clip(samples, -1.0, 1.0)
    int16 = (pcm * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(int16.tobytes())
    return path


def _make_speech_wav(path: Path, seconds: float = 0.5, rate: int = 16000) -> Path:
    t = np.linspace(0.0, seconds, int(rate * seconds), endpoint=False, dtype=np.float32)
    wave_sig = 0.25 * np.sin(2.0 * np.pi * 440.0 * t).astype(np.float32)
    return _write_pcm16_wav(path, wave_sig, rate=rate)


def _make_fake_segment(text: str = " hello", start: float = 0.0, end: float = 0.4) -> Any:
    word = types.SimpleNamespace(word=text, start=start, end=end, probability=0.95)
    return types.SimpleNamespace(no_speech_prob=0.05, avg_logprob=-0.1, words=[word])


# ---------------------------------------------------------------------------
# 1. Silence short-circuit (zero Whisper loads on silent/DMCA-muted clips)
# ---------------------------------------------------------------------------


def test_transcribe_audio_silence_short_circuit_never_touches_whisper(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    release_whisper_cache()
    created: list[Any] = []

    class _FailIfCalledWhisper:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            created.append((args, kwargs))
            raise AssertionError("WhisperModel must not be instantiated for silent audio")

    fake_mod = types.ModuleType("faster_whisper")
    fake_mod.WhisperModel = _FailIfCalledWhisper  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "faster_whisper", fake_mod)

    empty_wav = _write_pcm16_wav(tmp_path / "empty.wav", np.zeros(0, dtype=np.float32))
    silent_wav = _write_pcm16_wav(tmp_path / "silent.wav", np.zeros(16000, dtype=np.float32))
    # Ultra-quiet floor: peak < 1e-3 and rms < 1e-4
    quiet_wav = _write_pcm16_wav(
        tmp_path / "quiet.wav",
        np.full(16000, 5e-5, dtype=np.float32),
    )

    assert transcribe_audio(empty_wav, device="cpu", compute_type="int8") == []
    assert transcribe_audio(silent_wav, device="cpu", compute_type="int8") == []
    assert transcribe_audio(quiet_wav, device="cpu", compute_type="int8") == []
    assert created == []
    release_whisper_cache()


# ---------------------------------------------------------------------------
# 2. Whisper single-load cache + local_files_only fallback + sticky CUDA->CPU
# ---------------------------------------------------------------------------


def test_whisper_cache_single_load_local_fallback_sticky_cuda_and_release(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    release_whisper_cache()
    wav1 = _make_speech_wav(tmp_path / "clip1.wav")
    wav2 = _make_speech_wav(tmp_path / "clip2.wav")
    wav3 = _make_speech_wav(tmp_path / "clip3.wav")

    # Force resolve_whisper_device to honor caller's requested device/compute_type deterministically
    monkeypatch.setattr(sig_mod, "resolve_whisper_device", lambda dev, ct: (dev, ct))

    # Case A: local_files_only=True misses first -> falls back to local_files_only=False -> cached across clips
    init_calls: list[dict[str, Any]] = []
    transcribe_calls: list[str] = []

    class _FakeWhisperLocalFallback:
        def __init__(
            self,
            model_size: str,
            *,
            device: str,
            compute_type: str,
            local_files_only: bool = False,
        ) -> None:
            init_calls.append({
                "model_size": model_size,
                "device": device,
                "compute_type": compute_type,
                "local_files_only": local_files_only,
            })
            if local_files_only:
                raise FileNotFoundError("snapshot not in local HF cache")
            self.device = device

        def transcribe(self, audio_np: np.ndarray, **kwargs: Any) -> tuple[list[Any], dict[str, Any]]:
            transcribe_calls.append(self.device)
            return [_make_fake_segment(" cached")], {}

    fake_mod = types.ModuleType("faster_whisper")
    fake_mod.WhisperModel = _FakeWhisperLocalFallback  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "faster_whisper", fake_mod)

    w1 = transcribe_audio(wav1, model_size="tiny", device="cpu", compute_type="int8")
    w2 = transcribe_audio(wav2, model_size="tiny", device="cpu", compute_type="int8")
    assert [w.word for w in w1] == ["cached"]
    assert [w.word for w in w2] == ["cached"]
    # Tried local_files_only=True once, then local_files_only=False once; second clip hit cache!
    assert len(init_calls) == 2
    assert init_calls[0]["local_files_only"] is True
    assert init_calls[1]["local_files_only"] is False
    assert len(transcribe_calls) == 2

    # Release clears cache cleanly
    release_whisper_cache()
    assert len(sig_mod._WHISPER_MODEL_CACHE) == 0
    assert sig_mod._WHISPER_CUDA_BROKEN is False

    # Case B: Sticky CUDA -> CPU fallback on libcublas RuntimeError during load
    cuda_init_calls: list[tuple[str, str, bool]] = []

    class _FakeWhisperBrokenCuda:
        def __init__(
            self,
            model_size: str,
            *,
            device: str,
            compute_type: str,
            local_files_only: bool = False,
        ) -> None:
            cuda_init_calls.append((device, compute_type, local_files_only))
            if device == "cuda":
                raise RuntimeError("Library libcublas.so.12 is not found or cannot be loaded")
            self.device = device

        def transcribe(self, audio_np: np.ndarray, **kwargs: Any) -> tuple[list[Any], dict[str, Any]]:
            return [_make_fake_segment(" fallback")], {}

    fake_mod_cuda = types.ModuleType("faster_whisper")
    fake_mod_cuda.WhisperModel = _FakeWhisperBrokenCuda  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "faster_whisper", fake_mod_cuda)

    r1 = transcribe_audio(wav1, model_size="large-v3-turbo", device="cuda", compute_type="int8_float16")
    r2 = transcribe_audio(wav2, model_size="large-v3-turbo", device="cuda", compute_type="int8_float16")
    r3 = transcribe_audio(wav3, model_size="large-v3-turbo", device="cuda", compute_type="int8_float16")
    assert [w.word for w in r1] == ["fallback"]
    assert [w.word for w in r2] == ["fallback"]
    assert [w.word for w in r3] == ["fallback"]
    assert sig_mod._WHISPER_CUDA_BROKEN is True
    # CUDA was attempted ONLY ONCE across all 3 clips, and CPU model was loaded ONLY ONCE!
    assert cuda_init_calls == [
        ("cuda", "int8_float16", True),
        ("cpu", "int8", True),
    ]

    # Case C: Sticky CUDA -> CPU fallback when CUDA fails during transcribe() (not init)
    release_whisper_cache()
    assert sig_mod._WHISPER_CUDA_BROKEN is False
    infer_init_calls: list[str] = []

    class _FakeWhisperCudaFailsAtInfer:
        def __init__(
            self,
            model_size: str,
            *,
            device: str,
            compute_type: str,
            local_files_only: bool = False,
        ) -> None:
            infer_init_calls.append(device)
            self.device = device

        def transcribe(self, audio_np: np.ndarray, **kwargs: Any) -> tuple[list[Any], dict[str, Any]]:
            if self.device == "cuda":
                raise RuntimeError("cublasSgemm failed with CUBLAS_STATUS_EXECUTION_FAILED")
            return [_make_fake_segment(" recovered")], {}

    fake_mod_infer = types.ModuleType("faster_whisper")
    fake_mod_infer.WhisperModel = _FakeWhisperCudaFailsAtInfer  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "faster_whisper", fake_mod_infer)

    m1 = transcribe_audio(wav1, model_size="large-v3-turbo", device="cuda", compute_type="int8_float16")
    m2 = transcribe_audio(wav2, model_size="large-v3-turbo", device="cuda", compute_type="int8_float16")
    assert [w.word for w in m1] == ["recovered"]
    assert [w.word for w in m2] == ["recovered"]
    assert sig_mod._WHISPER_CUDA_BROKEN is True
    assert ("large-v3-turbo", "cuda", "int8_float16") not in sig_mod._WHISPER_MODEL_CACHE
    assert ("large-v3-turbo", "cpu", "int8") in sig_mod._WHISPER_MODEL_CACHE
    assert infer_init_calls == ["cuda", "cpu"]

    release_whisper_cache()
    assert sig_mod._WHISPER_CUDA_BROKEN is False
    assert sig_mod._WHISPER_MODEL_CACHE == {}


# ---------------------------------------------------------------------------
# 3. Comedy / shock hype + reaction tokens
# ---------------------------------------------------------------------------


def test_comedy_and_shock_tokens_score_as_hype_and_reaction() -> None:
    for msg in ("LOL", "LOOOOL", "🤣🤣🤣", "WTF", "ICANT", "OMFG", "crying", "screaming", "dead", "ayo", "whaaattt"):
        w, is_hype = _score_chat_message(msg)
        assert is_hype is True, msg
        assert w >= 2.5, msg
        w2, is_hype2, _is_clip, is_signoff, is_reaction, _is_greeting = _analyze_chat_message(msg)
        assert w2 == w
        assert is_hype2 is True
        assert is_signoff is False
        assert is_reaction is True, msg

    # Backward-compatible non-hype baseline phrases stay untouched
    assert _score_chat_message("hello everyone") == (1.0, False)
    assert _score_chat_message("GG") == (1.0, False)
    assert _score_chat_message("nah") == (1.0, False)


# ---------------------------------------------------------------------------
# 4. Cold-start intro greeting/giveaway flood dampened vs mid-VOD comedy spike
# ---------------------------------------------------------------------------


def test_cold_start_intro_greeting_flood_dampened_below_mid_vod_comedy_spike() -> None:
    duration = 7148.0
    msgs: list[dict[str, Any]] = []

    # Steady baseline across the ~2h VOD (2 msgs per 10s bin starting at t=50s)
    for b in range(5, 715):
        msgs.append({"t": b * 10.0 + 1.0, "author": f"baseA_{b}", "text": "watching"})
        msgs.append({"t": b * 10.0 + 5.0, "author": f"baseB_{b}", "text": "nice"})

    # Cold-start intro flood at t=20..45s: greetings + giveaway begging (40 distinct viewers!)
    intro_texts = [
        "yo", "yoooo", "hello", "hey", "wsg", "first", "i was here",
        "early", "pls me", "gimme", "what's up", "welcome",
    ]
    for k in range(40):
        msgs.append({
            "t": 20.0 + (k % 25),
            "author": f"intro_{k}",
            "text": intro_texts[k % len(intro_texts)],
        })

    # Real mid-VOD comedy spike at t=3600s: 35 distinct viewers laughing hard
    comedy_texts = ["LOL", "LMAOOO", "🤣🤣🤣", "LOOOOL", "ICANT 😭", "WTF LOL"]
    for k in range(35):
        msgs.append({
            "t": 3600.0 + (k % 9) * 0.9,
            "author": f"laugh_{k}",
            "text": comedy_texts[k % len(comedy_texts)],
        })

    bins = compute_chat_bins(msgs, duration=duration, bin_sec=10.0)
    intro_bins = [b for b in bins if 0.0 <= b["t"] < 90.0]
    comedy_bin = bins[360]  # t=3600s

    assert comedy_bin["reaction_ratio"] >= 0.9
    assert comedy_bin["greeting_ratio"] == 0.0
    assert comedy_bin["z"] > 6.0

    # Every intro bin must be heavily dampened and cleanly outscored by the mid-VOD comedy spike
    max_intro_z = max(b["z"] for b in intro_bins)
    assert max_intro_z < 2.0
    assert comedy_bin["z"] > max_intro_z * 4.0
    top_bin = max(bins, key=lambda b: b["z"])
    assert top_bin["t"] == pytest.approx(3600.0)


# ---------------------------------------------------------------------------
# 5. Mid-VOD bare poll votes / giveaway begging dampened below comedy spike
# ---------------------------------------------------------------------------


def test_mid_vod_poll_vote_and_giveaway_beg_dampened_below_comedy_spike() -> None:
    duration = 1200.0
    msgs: list[dict[str, Any]] = []

    for b in range(120):
        msgs.append({"t": b * 10.0 + 1.0, "author": f"base_{b}", "text": "watching"})

    # Bin 40 (t=400s): 40 viewers spamming poll votes + giveaway begging
    poll_beg_texts = ["1", "2", "PLS MEE", "GIMME", "yes", "no", "3", "please me", "paypal", "meeee"]
    for k in range(40):
        msgs.append({
            "t": 400.0 + (k % 9) * 0.8,
            "author": f"beg_{k}",
            "text": poll_beg_texts[k % len(poll_beg_texts)],
        })

    # Bin 75 (t=750s): 20 viewers with genuine comedy reaction spike (half as many messages!)
    comedy_texts = ["LOL", "LOOOOL", "🤣🤣🤣", "LMAOOO", "WTF", "ICANT"]
    for k in range(20):
        msgs.append({
            "t": 750.0 + (k % 8) * 0.9,
            "author": f"fan_{k}",
            "text": comedy_texts[k % len(comedy_texts)],
        })

    bins = compute_chat_bins(msgs, duration=duration, bin_sec=10.0)
    poll_bin = bins[40]
    comedy_bin = bins[75]

    assert poll_bin["greeting_ratio"] >= 0.9
    assert comedy_bin["reaction_ratio"] >= 0.9
    assert comedy_bin["z"] > poll_bin["z"] * 3.0


# ---------------------------------------------------------------------------
# 6. Optional real VOD 2916135200 smoke test (skipped if chat fixture absent)
# ---------------------------------------------------------------------------

_REAL_VOD_2916135200 = Path("/mnt/storage/quikclip/CLIPPING/work/ingest/twitch_2916135200.chat.json")


@pytest.mark.skipif(not _REAL_VOD_2916135200.exists(), reason="real VOD 2916135200 chat fixture not present")
def test_real_vod_2916135200_top_bins_not_cold_start_intro() -> None:
    msgs = load_chat_messages(_REAL_VOD_2916135200)
    assert len(msgs) > 1000
    bins = compute_chat_bins(msgs, bin_sec=10.0)
    top5 = sorted(bins, key=lambda b: b["z"], reverse=True)[:5]
    assert top5[0]["t"] >= 90.0
    assert all(b["t"] >= 90.0 for b in top5)
    assert top5[0]["reaction_ratio"] > 0.2


# ---------------------------------------------------------------------------
# 7. CUDA libcublas preloading, resolve_effective_whisper_device, AsrConfig.probe_model
# ---------------------------------------------------------------------------


def test_preload_cuda_libs_order_oserror_idempotent_and_reset(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    release_whisper_cache()
    fake_site = tmp_path / "site-packages"
    cublas_dir = fake_site / "nvidia" / "cublas" / "lib"
    cudnn_dir = fake_site / "nvidia" / "cudnn" / "lib"
    cublas_dir.mkdir(parents=True)
    cudnn_dir.mkdir(parents=True)

    lt_so = cublas_dir / "libcublasLt.so.12"
    cublas_so = cublas_dir / "libcublas.so.12"
    cudnn_so = cudnn_dir / "libcudnn.so.9"
    lt_so.write_bytes(b"fake")
    cublas_so.write_bytes(b"fake")
    cudnn_so.write_bytes(b"fake")

    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(site, "getsitepackages", lambda: [str(fake_site)])
    monkeypatch.setattr(site, "getusersitepackages", lambda: str(tmp_path / "missing_user_site"))
    fake_ct2 = types.ModuleType("ctranslate2")
    fake_ct2.__file__ = str(fake_site / "ctranslate2" / "__init__.py")
    monkeypatch.setitem(sys.modules, "ctranslate2", fake_ct2)

    cdll_calls: list[tuple[str, int]] = []

    def _fake_cdll(path: str, mode: int = 0) -> object:
        cdll_calls.append((path, mode))
        if path.endswith("libcudnn.so.9"):
            raise OSError("missing transitive dep")
        return object()

    monkeypatch.setattr(ctypes, "CDLL", _fake_cdll)

    loaded = _preload_cuda_libs()
    assert loaded == [str(lt_so.resolve()), str(cublas_so.resolve())]
    assert cdll_calls == [
        (str(lt_so.resolve()), ctypes.RTLD_GLOBAL),
        (str(cublas_so.resolve()), ctypes.RTLD_GLOBAL),
        (str(cudnn_so.resolve()), ctypes.RTLD_GLOBAL),
    ]

    # Idempotent on subsequent calls until release_whisper_cache()
    assert _preload_cuda_libs() == []
    assert len(cdll_calls) == 3

    # release_whisper_cache() resets _CUDA_LIBS_PRELOADED so it reloads cleanly
    release_whisper_cache()
    assert sig_mod._CUDA_LIBS_PRELOADED is False
    reloaded = _preload_cuda_libs()
    assert reloaded == [str(lt_so.resolve()), str(cublas_so.resolve())]
    assert len(cdll_calls) == 6

    # transcribe_audio invokes _preload_cuda_libs() before WhisperModel(..., device="cuda", ...)
    release_whisper_cache()
    events: list[str] = []
    monkeypatch.setattr(sig_mod, "resolve_whisper_device", lambda dev, ct: (dev, ct))
    monkeypatch.setattr(
        sig_mod,
        "_preload_cuda_libs",
        lambda: events.append("preload") or [],
    )

    class _OrderCheckWhisper:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            events.append(f"init:{kwargs.get('device')}")

        def transcribe(self, audio_np: np.ndarray, **kwargs: Any) -> tuple[list[Any], dict[str, Any]]:
            return [_make_fake_segment(" ok")], {}

    fake_fw = types.ModuleType("faster_whisper")
    fake_fw.WhisperModel = _OrderCheckWhisper  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "faster_whisper", fake_fw)

    wav = _make_speech_wav(tmp_path / "order.wav")
    out = transcribe_audio(wav, model_size="tiny", device="cuda", compute_type="int8_float16")
    assert [w.word for w in out] == ["ok"]
    assert events == ["preload", "init:cuda"]
    release_whisper_cache()


def test_resolve_effective_whisper_device_respects_sticky_cuda_broken(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    release_whisper_cache()
    monkeypatch.setattr(sig_mod, "resolve_whisper_device", lambda dev, ct: ("cuda", "int8_float16"))

    assert resolve_effective_whisper_device("auto", "int8_float16") == ("cuda", "int8_float16")

    sig_mod._WHISPER_CUDA_BROKEN = True
    assert resolve_effective_whisper_device("auto", "int8_float16") == ("cpu", "int8")

    release_whisper_cache()
    assert resolve_effective_whisper_device("auto", "int8_float16") == ("cuda", "int8_float16")


def test_asr_config_probe_model_default_override_and_example_sync(tmp_path: Path) -> None:
    cfg = Config()
    assert cfg.asr.probe_model == "auto"
    assert AsrConfig().probe_model == "auto"

    # Legacy config.json omitting probe_model defaults cleanly to "auto"
    legacy_path = tmp_path / "legacy_asr.json"
    legacy_path.write_text(json.dumps({"asr": {"model": "small"}}), encoding="utf-8")
    legacy_cfg = load_config(legacy_path, root_dir=tmp_path)
    assert legacy_cfg.asr.model == "small"
    assert legacy_cfg.asr.probe_model == "auto"

    # Override + round-trip via config_to_dict -> load_config
    overridden = apply_overrides(cfg, {"asr": {"probe_model": "tiny.en"}})
    assert overridden.asr.probe_model == "tiny.en"
    rt_path = tmp_path / "asr_roundtrip.json"
    rt_path.write_text(json.dumps(config_to_dict(overridden)), encoding="utf-8")
    reloaded = load_config(rt_path, root_dir=tmp_path)
    assert reloaded.asr.probe_model == "tiny.en"

    # Both config.example.json files carry probe_model="auto" and remain byte-for-byte identical
    repo_root = Path(__file__).resolve().parents[1]
    root_example = repo_root / "config.example.json"
    pkg_example = repo_root / "src" / "dropzone_clipper" / "data" / "config.example.json"
    assert root_example.read_bytes() == pkg_example.read_bytes()
    assert load_config(root_example, root_dir=repo_root).asr.probe_model == "auto"
