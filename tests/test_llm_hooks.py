"""Unit tests for standalone LLM hook & story-setup pass (llm_hooks.py)."""

from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
from types import SimpleNamespace
from typing import Any

import pytest

import dropzone_clipper.llm_hooks as llm_hooks_mod
from dropzone_clipper.llm_hooks import (
    HookSetupResult,
    LlmClientConfig,
    generate_hook_and_story_setup,
    normalize_chat_completions_url,
    resolve_llm_config,
    summarize_chat_reactions,
    validate_curiosity_hook,
)
from dropzone_clipper.signals import WordTiming


class _FakeHTTPResponse:
    def __init__(self, payload: dict[str, Any]) -> None:
        self._buf = io.BytesIO(json.dumps(payload).encode("utf-8"))

    def read(self) -> bytes:
        return self._buf.read()

    def __enter__(self) -> _FakeHTTPResponse:
        return self

    def __exit__(self, *_exc: object) -> bool:
        return False


def _clear_llm_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in (
        "QUIK_CLIP_LLM_BASE_URL",
        "QUIK_CLIP_LLM_MODEL",
        "QUIK_CLIP_LLM_API_KEY",
        "QUIK_CLIP_LLM_TIMEOUT",
    ):
        monkeypatch.delenv(var, raising=False)


def _sample_clip_words(clip_start: float = 100.0) -> list[WordTiming]:
    return [
        WordTiming(start=clip_start + 0.0, end=clip_start + 0.4, word="Wait"),
        WordTiming(start=clip_start + 0.5, end=clip_start + 0.9, word="guys"),
        WordTiming(start=clip_start + 1.4, end=clip_start + 1.8, word="if"),
        WordTiming(start=clip_start + 1.9, end=clip_start + 2.3, word="I"),
        WordTiming(start=clip_start + 2.4, end=clip_start + 2.9, word="miss"),
        WordTiming(start=clip_start + 3.0, end=clip_start + 3.5, word="this"),
        WordTiming(start=clip_start + 3.6, end=clip_start + 4.1, word="jump"),
        WordTiming(start=clip_start + 4.2, end=clip_start + 4.8, word="we"),
        WordTiming(start=clip_start + 4.9, end=clip_start + 5.5, word="lose"),
        WordTiming(start=clip_start + 5.6, end=clip_start + 6.2, word="everything."),
        WordTiming(start=clip_start + 12.0, end=clip_start + 12.6, word="NO"),
        WordTiming(start=clip_start + 12.7, end=clip_start + 13.4, word="WAY!"),
    ]


# ---------------------------------------------------------------------------
# 1. URL Normalization
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw_url", "expected"),
    [
        ("http://127.0.0.1:11434", "http://127.0.0.1:11434/v1/chat/completions"),
        ("http://127.0.0.1:11434/", "http://127.0.0.1:11434/v1/chat/completions"),
        ("http://127.0.0.1:11434/v1", "http://127.0.0.1:11434/v1/chat/completions"),
        ("http://127.0.0.1:11434/v1/", "http://127.0.0.1:11434/v1/chat/completions"),
        (
            "http://127.0.0.1:11434/v1/chat/completions",
            "http://127.0.0.1:11434/v1/chat/completions",
        ),
        (
            "http://127.0.0.1:11434/v1/chat/completions/",
            "http://127.0.0.1:11434/v1/chat/completions",
        ),
        ("https://openrouter.ai/api/v1", "https://openrouter.ai/api/v1/chat/completions"),
        ("https://openrouter.ai/api/v1/", "https://openrouter.ai/api/v1/chat/completions"),
        ("  https://api.openai.com/v1/  ", "https://api.openai.com/v1/chat/completions"),
        ("", ""),
    ],
)
def test_normalize_chat_completions_url(raw_url: str, expected: str) -> None:
    assert normalize_chat_completions_url(raw_url) == expected


# ---------------------------------------------------------------------------
# 2. Config Resolution & Env Precedence
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad_url",
    [
        "file:///etc/passwd",
        "FILE:///etc/shadow",
        "ftp://evil.example.com/v1",
        "gopher://127.0.0.1:70/",
        "javascript:alert(1)",
        "http:///no-host",
        "not-a-url",
    ],
)
def test_normalize_and_transport_reject_non_http_schemes(bad_url: str) -> None:
    with pytest.raises(ValueError, match="http:// and https://"):
        normalize_chat_completions_url(bad_url)
    with pytest.raises(ValueError, match="http:// and https://"):
        llm_hooks_mod._default_http_transport(
            {"model": "m", "messages": []},
            LlmClientConfig(base_url=bad_url, model="m"),
        )


def test_resolve_llm_config_env_precedence_and_fallbacks(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_llm_env(monkeypatch)

    # Unconfigured -> None
    assert resolve_llm_config() is None

    # Config fallback when env vars absent
    cfg_obj = SimpleNamespace(
        enabled=True,
        base_url="http://127.0.0.1:11434",
        model="qwen3:8b",
        timeout_sec=22.0,
        max_tokens=320,
    )
    resolved = resolve_llm_config(cfg_obj)
    assert resolved == LlmClientConfig(
        base_url="http://127.0.0.1:11434",
        model="qwen3:8b",
        api_key="",
        timeout_sec=22.0,
        max_tokens=320,
        temperature=0.25,
    )

    # Env vars override config values
    monkeypatch.setenv("QUIK_CLIP_LLM_BASE_URL", "https://openrouter.ai/api/v1")
    monkeypatch.setenv("QUIK_CLIP_LLM_MODEL", "deepseek/deepseek-r1")
    monkeypatch.setenv("QUIK_CLIP_LLM_API_KEY", "sk-secret-key")
    monkeypatch.setenv("QUIK_CLIP_LLM_TIMEOUT", "45.5")
    overridden = resolve_llm_config(cfg_obj)
    assert overridden is not None
    assert overridden.base_url == "https://openrouter.ai/api/v1"
    assert overridden.model == "deepseek/deepseek-r1"
    assert overridden.api_key == "sk-secret-key"
    assert overridden.timeout_sec == 45.5
    assert overridden.max_tokens == 320


def test_resolve_llm_config_disabled_invalid_timeout_and_missing_fields(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_llm_env(monkeypatch)

    # Disabled toggle wins even when env vars are set
    monkeypatch.setenv("QUIK_CLIP_LLM_BASE_URL", "http://127.0.0.1:11434")
    monkeypatch.setenv("QUIK_CLIP_LLM_MODEL", "llama3.1")
    disabled_cfg = SimpleNamespace(enabled=False, base_url="http://127.0.0.1:11434", model="llama3.1")
    assert resolve_llm_config(disabled_cfg) is None

    # Invalid timeout env falls back cleanly to cfg / default
    monkeypatch.setenv("QUIK_CLIP_LLM_TIMEOUT", "not-a-float")
    res_invalid = resolve_llm_config(SimpleNamespace(enabled=True, timeout_sec=19.0))
    assert res_invalid is not None
    assert res_invalid.timeout_sec == 19.0

    # Timeout clamping to [2.0, 120.0]
    monkeypatch.setenv("QUIK_CLIP_LLM_TIMEOUT", "0.2")
    res_low = resolve_llm_config()
    assert res_low is not None and res_low.timeout_sec == 2.0

    monkeypatch.setenv("QUIK_CLIP_LLM_TIMEOUT", "999.0")
    res_high = resolve_llm_config()
    assert res_high is not None and res_high.timeout_sec == 120.0

    # Missing model or base_url -> None
    _clear_llm_env(monkeypatch)
    monkeypatch.setenv("QUIK_CLIP_LLM_BASE_URL", "http://127.0.0.1:11434")
    assert resolve_llm_config() is None

    _clear_llm_env(monkeypatch)
    monkeypatch.setenv("QUIK_CLIP_LLM_MODEL", "llama3.1")
    assert resolve_llm_config() is None


# ---------------------------------------------------------------------------
# 3. Chat Reaction Summarizer
# ---------------------------------------------------------------------------


def test_summarize_chat_reactions_filtering_dedup_hype_and_caps() -> None:
    long_hype = "NO WAY HE ACTUALLY LANDED THAT PIXEL PERFECT JUMP " + ("A" * 60)
    messages: list[Any] = [
        {"t": 95.0, "text": "too early before pre-pad", "author": "u1"},
        {"t": 98.5, "text": "nice try", "author": "u2"},
        {"t": 100.0, "text": "   ", "author": "u3"},
        {"t": 101.0, "text": "!discord", "author": "u4"},
        {"t": 101.5, "text": "check https://example.com/clip", "author": "u5"},
        {"t": 102.0, "text": "Follow on www.twitch.tv/stream", "author": "u6"},
        {"t": 102.2, "text": "Sub to the channel!", "author": "Nightbot"},
        {"t": 103.0, "text": "kekw", "author": "u7"},
        {"t": 103.2, "text": "KEKW", "author": "u8"},
        {"t": 103.4, "text": "KEKW", "author": "u9"},
        {"t": 104.0, "text": "CLIP IT!!!", "author": "u10"},
        {"t": 105.0, "text": long_hype, "author": "u11"},
        SimpleNamespace(t=124.5, text="WHAT A CLUTCH 💀", author="u12"),
        {"t": 126.0, "text": "too late after post-pad", "author": "u13"},
    ]

    samples = summarize_chat_reactions(
        messages,
        abs_start=100.0,
        abs_end=120.0,
        pre_pad_sec=2.0,
        post_pad_sec=5.0,
        max_samples=4,
    )
    assert len(samples) == 4
    # KEKW repeated 3x with hype should rank #1 and be deduplicated case-insensitively
    assert samples[0] == "KEKW"
    assert sum(1 for s in samples if s.lower() == "kekw") == 1
    # Bot commands, URLs, bot authors, and out-of-window messages excluded
    joined = " | ".join(samples).lower()
    assert "!discord" not in joined
    assert "http" not in joined
    assert "www." not in joined
    assert "too early" not in joined
    assert "too late" not in joined
    assert "sub to the channel" not in joined
    # All entries <= 80 chars
    assert all(len(s) <= 80 for s in samples)
    # High-energy messages beat mundane "nice try"
    assert "nice try" not in samples


# ---------------------------------------------------------------------------
# 4. Curiosity Hook Validation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ('<think>hmm let me craft a hook</think>\n"HE BET IT ALL ON ONE JUMP"', "HE BET IT ALL ON ONE JUMP"),
        ("[one mistake ends the run] #gaming #viral", "ONE MISTAKE ENDS THE RUN"),
        ('  "#shorts   he actually clutched it!"  ', "HE ACTUALLY CLUTCHED IT!"),
        ("WAIT\tFOR\nTHE\x00ENDING", "WAIT FOR THE ENDING"),
        ("<think>unclosed reasoning", ""),
        ("", ""),
        ("NO", ""),
        ("A" * 35, ""),
        ("HE JUMPED INTO THE", ""),
        ("WAIT UNTIL HE FINDS OUT BECAUSE", ""),
        ("WHAT HAPPENS WHEN", ""),
        ("WHY DID HE JUST?", ""),
        ("THIS RUN WAS", ""),
    ],
)
def test_validate_curiosity_hook(raw: str, expected: str) -> None:
    assert validate_curiosity_hook(raw, max_chars=34) == expected


# ---------------------------------------------------------------------------
# 5. End-to-End generate_hook_and_story_setup
# ---------------------------------------------------------------------------


def test_generate_hook_and_story_setup_unconfigured_returns_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_llm_env(monkeypatch)
    words = _sample_clip_words(100.0)
    res = generate_hook_and_story_setup(words, 100.0, 130.0, "WAIT FOR IT")
    assert res == HookSetupResult(hook="WAIT FOR IT", used_llm=False)


def test_generate_hook_and_story_setup_with_transport_prompt_and_chat() -> None:
    words = _sample_clip_words(100.0)
    chat = [
        {"t": 112.5, "text": "NO WAY CLUTCH!!!", "author": "viewer1"},
        {"t": 113.0, "text": "KEKW", "author": "viewer2"},
        {"t": 113.2, "text": "KEKW", "author": "viewer3"},
    ]
    seen_payloads: list[dict[str, Any]] = []

    def _fake_transport(payload: dict[str, Any], cfg: LlmClientConfig) -> str:
        seen_payloads.append(payload)
        assert cfg.model == "qwen3:8b"
        return json.dumps({
            "hook": "ONE JUMP TO LOSE EVERYTHING",
            "story_setup": "He risks his entire hardcore run on a single jump right before the finish.",
            "setup_start_sec": 1.6,
            "reason": "Clear stakes before the peak reaction.",
        })

    cfg = LlmClientConfig(base_url="http://127.0.0.1:11434", model="qwen3:8b")
    res = generate_hook_and_story_setup(
        words,
        100.0,
        130.0,
        "WAIT FOR IT",
        chat_messages=chat,
        abs_start=100.0,
        abs_end=130.0,
        peak_rel=12.5,
        llm_config=cfg,
        transport=_fake_transport,
    )

    assert len(seen_payloads) == 1
    user_msg = seen_payloads[0]["messages"][1]["content"]
    assert "[0.0s]" in user_msg
    assert "[PEAK ~12.5s]" in user_msg
    assert "KEKW" in user_msg
    assert "NO WAY CLUTCH!!!" in user_msg

    assert res.used_llm is True
    assert res.hook == "ONE JUMP TO LOSE EVERYTHING"
    assert res.story_setup == "He risks his entire hardcore run on a single jump right before the finish."
    assert res.reason == "Clear stakes before the peak reaction."
    # Snapped to nearest word start <= 1.6s -> 1.4s ("if")
    assert res.setup_trim_sec == 1.4


def test_generate_hook_and_story_setup_urlopen_ollama_no_api_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_llm_env(monkeypatch)
    words = _sample_clip_words(50.0)
    captured: list[tuple[str, dict[str, str], float]] = []

    def _fake_urlopen(req: urllib.request.Request, timeout: float = 15.0) -> _FakeHTTPResponse:
        captured.append((req.full_url, dict(req.header_items()), timeout))
        return _FakeHTTPResponse({
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "hook": "HE ALMOST THREW EVERYTHING",
                        "story_setup": "One misstep costs the entire run.",
                        "setup_start_sec": 0.0,
                        "reason": "Tight curiosity gap.",
                    })
                }
            }]
        })

    monkeypatch.setattr(llm_hooks_mod.urllib.request, "urlopen", _fake_urlopen)

    cfg = LlmClientConfig(base_url="http://127.0.0.1:11434", model="llama3.2", api_key="", timeout_sec=11.0)
    res = generate_hook_and_story_setup(words, 50.0, 80.0, "FALLBACK HOOK", llm_config=cfg)

    assert len(captured) == 1
    url, headers, timeout = captured[0]
    assert url == "http://127.0.0.1:11434/v1/chat/completions"
    assert timeout == 11.0
    assert not any(k.lower() == "authorization" for k in headers)
    assert res.used_llm is True
    assert res.hook == "HE ALMOST THREW EVERYTHING"
    assert res.story_setup == "One misstep costs the entire run."
    assert res.setup_trim_sec is None


def test_generate_hook_and_story_setup_think_fenced_json_and_invalid_hook_fallback() -> None:
    words = _sample_clip_words(0.0)
    cfg = LlmClientConfig(base_url="http://127.0.0.1:11434/v1", model="deepseek-r1")

    # 1) Reasoning <think> block + fenced ```json
    fenced_reply = (
        "<think>Evaluating transcript stakes and peak timing...</think>\n"
        "Here is your JSON:\n"
        "```json\n"
        '{"hook": "ONE MISTAKE ENDS IT ALL", "story_setup": "He calls the jump live right before disaster.", "setup_start_sec": 0.0, "reason": "Direct tension"}\n'
        "```"
    )
    res1 = generate_hook_and_story_setup(
        words,
        0.0,
        30.0,
        "FALLBACK",
        llm_config=cfg,
        transport=lambda _p, _c: fenced_reply,
    )
    assert res1.used_llm is True
    assert res1.hook == "ONE MISTAKE ENDS IT ALL"
    assert res1.story_setup == "He calls the jump live right before disaster."

    # 2) Invalid fragment hook falls back to fallback_hook while preserving valid story_setup
    long_setup = "Line one of setup.\n" + ("context " * 20)
    bad_hook_reply = json.dumps({
        "hook": "HE RISKED IT ALL FOR THE",
        "story_setup": long_setup,
        "setup_start_sec": 0.0,
        "reason": "Fragment hook test",
    })
    res2 = generate_hook_and_story_setup(
        words,
        0.0,
        30.0,
        "KEEP THIS FALLBACK",
        llm_config=cfg,
        transport=lambda _p, _c: bad_hook_reply,
    )
    assert res2.used_llm is True
    assert res2.hook == "KEEP THIS FALLBACK"
    assert "\n" not in res2.story_setup
    assert 0 < len(res2.story_setup) <= 120


def test_setup_trim_sec_clamping_and_word_boundary_snapping() -> None:
    words = [
        WordTiming(start=10.0, end=10.4, word="uh"),
        WordTiming(start=11.2, end=11.6, word="okay"),
        WordTiming(start=12.7, end=13.1, word="watch"),
        WordTiming(start=14.3, end=14.8, word="this"),
        WordTiming(start=15.9, end=16.5, word="insane"),
        WordTiming(start=17.5, end=18.2, word="clutch"),
    ]
    cfg = LlmClientConfig(base_url="http://127.0.0.1:11434", model="qwen3:8b")

    def _run_trim(
        requested_trim: float,
        *,
        clip_end: float = 40.0,
        min_duration_sec: float = 18.0,
        peak_rel: float | None = 15.0,
    ) -> float | None:
        reply = json.dumps({
            "hook": "INSANE FINAL CLUTCH",
            "story_setup": "Watch the final move.",
            "setup_start_sec": requested_trim,
            "reason": "Trim filler",
        })
        return generate_hook_and_story_setup(
            words,
            10.0,
            clip_end,
            "FALLBACK",
            peak_rel=peak_rel,
            min_duration_sec=min_duration_sec,
            llm_config=cfg,
            transport=lambda _p, _c: reply,
        ).setup_trim_sec

    # Capped at 6.0s then snapped to nearest word start <= 6.0s -> 5.9s (abs 15.9)
    assert _run_trim(12.0, clip_end=40.0, min_duration_sec=18.0, peak_rel=15.0) == 5.9

    # Capped by clip_dur - min_duration_sec = 21.0 - 18.0 = 3.0s -> snaps to 2.7s (abs 12.7)
    assert _run_trim(5.0, clip_end=31.0, min_duration_sec=18.0, peak_rel=15.0) == 2.7

    # Clip already at min_duration_sec (18.0s) -> max_trim = 0 -> None
    assert _run_trim(2.0, clip_end=28.0, min_duration_sec=18.0, peak_rel=15.0) is None

    # Capped by peak_rel - 3.0 = 4.5 - 3.0 = 1.5s -> snaps to 1.2s (abs 11.2)
    assert _run_trim(4.0, clip_end=40.0, min_duration_sec=18.0, peak_rel=4.5) == 1.2

    # peak_rel <= 3.0 -> None
    assert _run_trim(2.0, clip_end=40.0, min_duration_sec=18.0, peak_rel=2.8) is None

    # Snapping below first positive word boundary (0.5s snaps to 0.0s) -> None
    assert _run_trim(0.5, clip_end=40.0, min_duration_sec=18.0, peak_rel=15.0) is None


@pytest.mark.parametrize(
    "failure_mode",
    ["url_error", "timeout", "bad_json", "non_dict_json"],
)
def test_generate_hook_and_story_setup_graceful_errors(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    failure_mode: str,
) -> None:
    words = _sample_clip_words(0.0)
    cfg = LlmClientConfig(base_url="http://127.0.0.1:11434", model="qwen3:8b")

    def _fake_urlopen(_req: Any, timeout: float = 15.0) -> Any:
        if failure_mode == "url_error":
            raise urllib.error.URLError("connection refused")
        if failure_mode == "timeout":
            raise TimeoutError("timed out")
        if failure_mode == "bad_json":
            return _FakeHTTPResponse({"choices": [{"message": {"content": "not json at all"}}]})
        return _FakeHTTPResponse({"choices": [{"message": {"content": '["array", "not", "object"]'}}]})

    monkeypatch.setattr(llm_hooks_mod.urllib.request, "urlopen", _fake_urlopen)

    res = generate_hook_and_story_setup(words, 0.0, 30.0, "SAFE FALLBACK", llm_config=cfg)
    captured = capsys.readouterr()

    assert res == HookSetupResult(hook="SAFE FALLBACK", used_llm=False)
    assert captured.out == ""
    assert "[warn] generate_hook_and_story_setup failed:" in captured.err
