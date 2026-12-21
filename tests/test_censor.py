"""Tests for profanity / brand-safety text & audio censoring (censor.py)."""

from __future__ import annotations

import array
import subprocess
import wave
from pathlib import Path

import pytest

from dropzone_clipper.censor import (
    DEFAULT_PROFANITY_WORDS,
    build_audio_censor_filter,
    censor_text,
    censor_words,
    contains_profanity,
)
from dropzone_clipper.signals import WordTiming


def _wav_window_peak(wav_path: Path, start_sec: float, end_sec: float) -> float:
    """Return normalized peak sample amplitude in [0.0, 1.0] across [start_sec, end_sec]."""
    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate()
        nch = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        assert sampwidth == 2, f"Expected 16-bit PCM WAV, got {sampwidth * 8}-bit"
        raw = wf.readframes(wf.getnframes())

    samples = array.array("h")
    samples.frombytes(raw)
    i0 = max(0, int(start_sec * sr)) * nch
    i1 = min(len(samples), int(end_sec * sr) * nch)
    if i1 <= i0:
        return 0.0
    peak_int = max(abs(s) for s in samples[i0:i1])
    return peak_int / 32768.0


def _wav_window_zero_crossings_hz(wav_path: Path, start_sec: float, end_sec: float) -> float:
    """Estimate dominant frequency in Hz on channel 0 via zero-crossing rate."""
    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate()
        nch = wf.getnchannels()
        raw = wf.readframes(wf.getnframes())

    samples = array.array("h")
    samples.frombytes(raw)
    ch0 = samples[0::nch]
    i0 = max(0, int(start_sec * sr))
    i1 = min(len(ch0), int(end_sec * sr))
    seg = ch0[i0:i1]
    if len(seg) < 2:
        return 0.0
    crossings = sum(1 for a, b in zip(seg, seg[1:]) if (a <= 0 < b) or (a >= 0 > b))
    dur = len(seg) / float(sr)
    return crossings / (2.0 * dur)


# ---------------------------------------------------------------------------
# 1. Lexicon & text masking tests
# ---------------------------------------------------------------------------


def test_default_lexicon_structure_and_coverage() -> None:
    assert isinstance(DEFAULT_PROFANITY_WORDS, frozenset)
    assert len(DEFAULT_PROFANITY_WORDS) >= 50
    for term in ("fuck", "fucking", "shit", "bitch", "cunt", "dick", "pussy", "wtf", "stfu", "lmfao"):
        assert term in DEFAULT_PROFANITY_WORDS
    assert all(w == w.strip().lower() and w for w in DEFAULT_PROFANITY_WORDS)


def test_censor_text_casing_punctuation_inflections_and_repeats() -> None:
    assert censor_text("FUCKING!") == "F******!"
    assert censor_text("shit,") == "s***,"
    assert censor_text("What the fuck?! Shit shit SHIT.") == "What the f***?! S*** s*** S***."
    assert censor_text("WTF bro, stfu lmao lmfao!") == "W** bro, s*** lmao l****!"
    assert censor_text("That bullshit motherfucker bitched out.") == "That b******* m*********** b****** out."
    assert censor_text("Line 1: fuck\nLine 2: shitty!") == "Line 1: f***\nLine 2: s*****!"
    assert censor_text("") == ""
    assert contains_profanity("") is False
    assert contains_profanity("Clean clutch win!") is False
    assert contains_profanity("No fucking way!") is True


def test_censor_text_safe_for_ass_srt_edl_fcpxml_and_post() -> None:
    masked = censor_text("FUCKING INSANE! \"shit\" (wtf)")
    assert masked == "F****** INSANE! \"s***\" (w**)"
    for forbidden in ("{", "}", "\\", "<", ">", "&"):
        assert forbidden not in masked


def test_extra_words_and_allowlist() -> None:
    assert contains_profanity("What the heck, bro?") is False
    assert contains_profanity("What the heck, bro?", extra_words=("Heck",)) is True
    assert censor_text("What the HECK, check this!", extra_words=("heck",)) == "What the H***, check this!"

    assert contains_profanity("wtf shit", allowlist=("WTF",)) is True
    assert censor_text("wtf shit", allowlist=("WTF",)) == "wtf s***"
    assert contains_profanity("WTF!", allowlist=("wtf",)) is False
    assert censor_text("WTF!", allowlist=("wtf",)) == "WTF!"


# ---------------------------------------------------------------------------
# 2. Scunthorpe false-positive regression suite
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "clean_word",
    [
        "class",
        "pass",
        "grass",
        "assassin",
        "document",
        "cocktail",
        "hello",
        "assume",
        "assist",
        "classic",
        "peacock",
        "therapist",
        "scrap",
        "shirt",
        "shift",
        "scunthorpe",
    ],
)
def test_scunthorpe_false_positives_never_match(clean_word: str) -> None:
    assert contains_profanity(clean_word) is False
    assert censor_text(clean_word) == clean_word
    # Even if mild roots like "hell" or "crap" are added via extra_words, boundaries hold
    assert contains_profanity(clean_word, extra_words=("hell", "crap")) is False
    assert censor_text(clean_word, extra_words=("hell", "crap")) == clean_word


def test_scunthorpe_sentence_untouched() -> None:
    sentence = (
        "Hello class, pass the classic document and cocktail to the therapist "
        "on the grass near Scunthorpe; assist the peacock assassin, do not assume "
        "a shirt shift is scrap."
    )
    assert contains_profanity(sentence) is False
    assert censor_text(sentence) == sentence


# ---------------------------------------------------------------------------
# 3. WordTiming censoring, subwords, clamping, merging, window filtering
# ---------------------------------------------------------------------------


def test_censor_words_split_subwords_and_hyphen_subwords() -> None:
    words = [
        WordTiming(10.0, 10.2, "no"),
        WordTiming(10.2, 10.35, "fuck"),
        WordTiming(10.35, 10.55, "ing"),
        WordTiming(10.6, 10.8, "way"),
        WordTiming(11.0, 11.15, "y"),
        WordTiming(11.15, 11.3, "'all"),
        WordTiming(12.0, 12.2, "fuck"),
        WordTiming(12.2, 12.35, "-ing"),
    ]
    censored, spans = censor_words(words, clip_start=10.0, clip_end=15.0, pad_sec=0.03)
    texts = [w.word for w in censored]
    assert texts == ["no", "f******", "way", "y'all", "f***-ing"]
    assert spans == [(0.17, 0.58), (1.97, 2.38)]


def test_censor_words_clamping_merging_and_out_of_window_ignored() -> None:
    words = [
        # Out of window before clip_start
        WordTiming(5.0, 5.4, "shit"),
        # Overlapping clip start -> clamped to 0.0
        WordTiming(9.95, 10.10, "fuck"),
        # Two nearby profane words whose padded spans overlap -> merged
        WordTiming(11.00, 11.20, "fucking"),
        WordTiming(11.24, 11.40, "bullshit!"),
        # Clean word inside window
        WordTiming(12.00, 12.30, "classic"),
        # Overlapping clip end -> clamped to clip_dur (5.0)
        WordTiming(14.90, 15.10, "wtf"),
        # Out of window after clip_end
        WordTiming(16.0, 16.3, "bitch"),
    ]
    censored, spans = censor_words(words, clip_start=10.0, clip_end=15.0, pad_sec=0.03)
    assert [w.word for w in censored] == [
        "s***",
        "f***",
        "f******",
        "b*******!",
        "classic",
        "w**",
        "b****",
    ]
    assert spans == [(0.0, 0.13), (0.97, 1.43), (4.87, 5.0)]


def test_censor_words_extra_words_and_allowlist() -> None:
    words = [
        WordTiming(1.0, 1.2, "heck"),
        WordTiming(2.0, 2.2, "shit"),
    ]
    censored, spans = censor_words(
        words,
        clip_start=0.0,
        clip_end=5.0,
        pad_sec=0.02,
        extra_words=("heck",),
        allowlist=("shit",),
    )
    assert [w.word for w in censored] == ["h***", "shit"]
    assert spans == [(0.98, 1.22)]


# ---------------------------------------------------------------------------
# 4. FFmpeg audio censor filtergraph unit tests
# ---------------------------------------------------------------------------


def test_build_audio_censor_filter_modes_and_edge_cases() -> None:
    assert build_audio_censor_filter([(1.0, 1.5)], 3.0, mode="none") == ("", False)
    assert build_audio_censor_filter([], 3.0, mode="mute") == ("", False)
    assert build_audio_censor_filter([], 3.0, mode="bleep") == ("", False)
    assert build_audio_censor_filter([(1.0, 1.5)], 0.0, mode="mute") == ("", False)
    assert build_audio_censor_filter([(1.0, 1.5)], -1.0, mode="bleep") == ("", False)
    assert build_audio_censor_filter([(5.0, 6.0)], 3.0, mode="mute") == ("", False)

    with pytest.raises(ValueError):
        build_audio_censor_filter([(1.0, 1.5)], 3.0, mode="beep")
    with pytest.raises(ValueError):
        build_audio_censor_filter([(1.0, 1.5)], 3.0, mode="")

    mute_f, mute_active = build_audio_censor_filter(
        [(1.0, 1.5)],
        3.0,
        mode="mute",
        in_label="0:a",
        out_label="censored_a",
    )
    assert mute_active is True
    assert mute_f == "[0:a]volume=0:enable='between(t,1.000,1.500)'[censored_a]"

    bleep_f, bleep_active = build_audio_censor_filter(
        [(1.0, 1.5), (1.4, 1.8), (2.2, 2.5)],
        3.0,
        mode="bleep",
        sample_rate=48000,
        bleep_hz=1000,
        in_label="main_a",
        out_label="clean_a",
    )
    assert bleep_active is True
    expected_enable = "between(t,1.000,1.800)+between(t,2.200,2.500)"
    assert bleep_f == (
        f"[main_a]volume=0:enable='{expected_enable}'[_censor_voice];"
        f"sine=frequency=1000:sample_rate=48000:duration=3.000,"
        f"aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
        f"volume=-12dB,volume=0:enable='not({expected_enable})'[_censor_tone];"
        f"[_censor_voice][_censor_tone]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[clean_a]"
    )


# ---------------------------------------------------------------------------
# 5. Real FFmpeg execution verification (mute & bleep)
# ---------------------------------------------------------------------------


def test_build_audio_censor_filter_real_ffmpeg_mute_and_bleep(tmp_path: Path) -> None:
    src_wav = tmp_path / "sine_440.wav"
    gen_cmd = [
        "ffmpeg",
        "-y",
        "-v",
        "error",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:sample_rate=48000:duration=3.0",
        "-ac",
        "2",
        "-c:a",
        "pcm_s16le",
        str(src_wav),
    ]
    gen_res = subprocess.run(gen_cmd, capture_output=True, text=True, timeout=30)
    assert gen_res.returncode == 0, f"ffmpeg sine gen failed: {gen_res.stderr}"

    # 1) Mute mode on (1.0, 1.5)
    mute_filter, active = build_audio_censor_filter(
        [(1.0, 1.5)],
        3.0,
        mode="mute",
        sample_rate=48000,
        in_label="0:a",
        out_label="censored_a",
    )
    assert active is True

    muted_wav = tmp_path / "muted.wav"
    mute_cmd = [
        "ffmpeg",
        "-y",
        "-v",
        "error",
        "-i",
        str(src_wav),
        "-filter_complex",
        mute_filter,
        "-map",
        "[censored_a]",
        "-c:a",
        "pcm_s16le",
        str(muted_wav),
    ]
    mute_res = subprocess.run(mute_cmd, capture_output=True, text=True, timeout=30)
    assert mute_res.returncode == 0, f"ffmpeg mute failed: {mute_res.stderr}"

    pre_peak = _wav_window_peak(muted_wav, 0.2, 0.8)
    muted_peak = _wav_window_peak(muted_wav, 1.05, 1.45)
    post_peak = _wav_window_peak(muted_wav, 1.7, 2.5)
    assert pre_peak > 0.05, f"Expected loud source before mute, got {pre_peak}"
    assert muted_peak < 1e-3, f"Expected near-zero amplitude during mute, got {muted_peak}"
    assert post_peak > 0.05, f"Expected loud source after mute, got {post_peak}"

    # 2) Bleep mode (1000Hz) on (1.0, 1.5)
    bleep_filter, bleep_active = build_audio_censor_filter(
        [(1.0, 1.5)],
        3.0,
        mode="bleep",
        sample_rate=48000,
        bleep_hz=1000,
        in_label="0:a",
        out_label="censored_a",
    )
    assert bleep_active is True

    bleeped_wav = tmp_path / "bleeped.wav"
    bleep_cmd = [
        "ffmpeg",
        "-y",
        "-v",
        "error",
        "-i",
        str(src_wav),
        "-filter_complex",
        bleep_filter,
        "-map",
        "[censored_a]",
        "-c:a",
        "pcm_s16le",
        str(bleeped_wav),
    ]
    bleep_res = subprocess.run(bleep_cmd, capture_output=True, text=True, timeout=30)
    assert bleep_res.returncode == 0, f"ffmpeg bleep failed: {bleep_res.stderr}"

    bleep_pre_peak = _wav_window_peak(bleeped_wav, 0.2, 0.8)
    bleep_mid_peak = _wav_window_peak(bleeped_wav, 1.05, 1.45)
    bleep_post_peak = _wav_window_peak(bleeped_wav, 1.7, 2.5)
    assert bleep_pre_peak > 0.05, f"Expected loud source before bleep, got {bleep_pre_peak}"
    assert bleep_mid_peak > 0.01, f"Expected audible 1000Hz bleep tone, got {bleep_mid_peak}"
    assert bleep_post_peak > 0.05, f"Expected loud source after bleep, got {bleep_post_peak}"

    # Verify the bleep window is ~1000Hz (replacing 440Hz) while surrounding audio remains ~440Hz
    assert _wav_window_zero_crossings_hz(bleeped_wav, 0.2, 0.8) == pytest.approx(440.0, abs=15.0)
    assert _wav_window_zero_crossings_hz(bleeped_wav, 1.05, 1.45) == pytest.approx(1000.0, abs=25.0)
    assert _wav_window_zero_crossings_hz(bleeped_wav, 1.7, 2.5) == pytest.approx(440.0, abs=15.0)


def test_build_audio_censor_filter_real_ffmpeg_multi_span_bleep(tmp_path: Path) -> None:
    bleep_filter, active = build_audio_censor_filter(
        [(0.4, 0.8), (1.8, 2.2)],
        3.0,
        mode="bleep",
        sample_rate=48000,
        bleep_hz=1000,
        in_label="0:a",
        out_label="censored_a",
    )
    assert active is True

    out_wav = tmp_path / "multi_bleep.wav"
    cmd = [
        "ffmpeg",
        "-y",
        "-v",
        "error",
        "-f",
        "lavfi",
        "-i",
        "anullsrc=r=48000:cl=stereo:d=3.0",
        "-filter_complex",
        bleep_filter,
        "-map",
        "[censored_a]",
        "-c:a",
        "pcm_s16le",
        str(out_wav),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    assert res.returncode == 0, f"ffmpeg multi-span bleep failed: {res.stderr}"

    assert _wav_window_peak(out_wav, 0.05, 0.30) < 1e-3
    assert _wav_window_peak(out_wav, 0.45, 0.75) > 0.01
    assert _wav_window_peak(out_wav, 0.90, 1.70) < 1e-3
    assert _wav_window_peak(out_wav, 1.85, 2.15) > 0.01
    assert _wav_window_peak(out_wav, 2.30, 2.90) < 1e-3
