"""Standalone LLM hook & story-setup pass (stdlib-only, OpenAI/Ollama compatible)."""

from __future__ import annotations

import json
import math
import os
import re
import sys
import urllib.error
import urllib.request
from urllib.parse import urlparse
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .signals import WordTiming

_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", flags=re.IGNORECASE | re.DOTALL)
_UNCLOSED_THINK_RE = re.compile(r"<think>.*\Z", flags=re.IGNORECASE | re.DOTALL)
_VERSION_SUFFIX_RE = re.compile(r"/v\d+(?:alpha|beta)?$", flags=re.IGNORECASE)
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]+")
_HASHTAG_RE = re.compile(r"(?:^|\s)#[^\s]+")
_URL_RE = re.compile(r"(?:https?://|www\.)\S+", flags=re.IGNORECASE)
_WORD_RE = re.compile(r"[a-z0-9]+")
_MULTI_PUNCT_RE = re.compile(r"(?:!{2,}|\?{2,}|!\?|\?!)")
_STRETCHED_HYPE_RE = re.compile(
    r"^(?:"
    r"no{3,}|"
    r"w{3,}|"
    r"l{3,}|"
    r"lmf?ao{2,}|"
    r"a?(?:ha){2,}h*|"
    r"bro{3,}|"
    r"na{2,}h+|"
    r"na+h{2,}|"
    r"wt+f{2,}|"
    r"pog{3,}|"
    r"shee+sh+|"
    r"let+s+go{2,}|"
    r"yo{3,}|"
    r"omg{2,}|"
    r"bru{2,}h+|"
    r"bru+h{2,}|"
    r"kekw{2,}|"
    r"lulw{2,}"
    r")$",
    flags=re.IGNORECASE,
)

_BOT_AUTHORS: frozenset[str] = frozenset({
    "nightbot",
    "streamelements",
    "moobot",
    "fossabot",
    "wizebot",
    "streamlabs",
    "soundalerts",
})

_HYPE_WORD_TOKENS: frozenset[str] = frozenset({
    "kekw", "lul", "lulw", "omegalul", "icant", "pepelaugh",
    "pog", "pogu", "pogchamp", "poggers", "pagman", "catjam",
    "monkas", "monkaw", "pepehands", "sadge", "aware", "despair",
    "xdd", "w", "ww", "www", "l", "lll",
    "nooo", "noooo", "clip", "clipit", "clipped",
    "clutch", "insane", "crazy", "goat", "cooked", "wtf",
    "lmaooo", "lmfao", "lmao", "bruh", "nahhh", "aintnoway",
    "cinema", "peak", "omg", "sheesh", "nah", "yo",
})

_HYPE_EMOJI_TOKENS: tuple[str, ...] = (
    "💀", "😭", "🔥", "😂", "🤯", "😱", "🗣️", "🐐",
)

_DANGLING_HOOK_END_WORDS: frozenset[str] = frozenset({
    "THE", "A", "AN", "TO", "OF", "AND", "BUT", "OR", "IN", "ON",
    "WITH", "THAT", "WHEN", "BECAUSE", "SO", "IF", "LIKE", "JUST",
    "FOR", "FROM", "AT", "BY", "AS", "IS", "ARE", "WAS", "WERE",
})

_SURROUNDING_WRAP_CHARS = "\"'`“”‘’[](){}<>"
_TRAIL_TOKEN_PUNCT = ".,!?;:'\"-)]}>"

_TIMEOUT_MIN_SEC = 2.0
_TIMEOUT_MAX_SEC = 120.0
_DEFAULT_TIMEOUT_SEC = 15.0
_DEFAULT_MAX_TOKENS = 256
_DEFAULT_TEMPERATURE = 0.25
_MAX_SETUP_TRIM_SEC = 6.0
_PEAK_SAFETY_MARGIN_SEC = 3.0
_MAX_STORY_SETUP_CHARS = 120
_MAX_CHAT_SAMPLE_CHARS = 80


@dataclass(frozen=True)
class LlmClientConfig:
    base_url: str
    model: str
    api_key: str = ""
    timeout_sec: float = _DEFAULT_TIMEOUT_SEC
    max_tokens: int = _DEFAULT_MAX_TOKENS
    temperature: float = _DEFAULT_TEMPERATURE


@dataclass(frozen=True)
class HookSetupResult:
    hook: str
    story_setup: str = ""
    reason: str = ""
    setup_trim_sec: float | None = None
    used_llm: bool = False


def _log_err(msg: str) -> None:
    """Write diagnostic logs to stderr only so stdio MCP remains uncorrupted."""
    sys.stderr.write(f"{msg.rstrip()}\n")
    sys.stderr.flush()


def _strip_think_blocks(text: str) -> str:
    """Remove <think>...</think> reasoning blocks emitted by reasoning models."""
    cleaned = _THINK_BLOCK_RE.sub("", text or "")
    cleaned = _UNCLOSED_THINK_RE.sub("", cleaned)
    return cleaned.strip()


def _parse_finite_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    return num if math.isfinite(num) else None


def _clamp_timeout(value: float) -> float:
    return max(_TIMEOUT_MIN_SEC, min(_TIMEOUT_MAX_SEC, value))


def _cfg_get(cfg: Any, key: str, default: Any = None) -> Any:
    if cfg is None:
        return default
    if isinstance(cfg, Mapping):
        return cfg.get(key, default)
    return getattr(cfg, key, default)


def normalize_chat_completions_url(base_url: str) -> str:
    """Normalize Ollama and OpenAI-compatible base URLs to a /chat/completions endpoint."""
    cleaned = (base_url or "").strip().rstrip("/")
    if not cleaned:
        return ""
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        raise ValueError(
            f"Unsupported LLM base_url scheme or host: {base_url!r} (only http:// and https:// are allowed)"
        )
    if cleaned.endswith("/chat/completions"):
        return cleaned
    if _VERSION_SUFFIX_RE.search(cleaned):
        return f"{cleaned}/chat/completions"
    return f"{cleaned}/v1/chat/completions"


def resolve_llm_config(llm_cfg: Any | None = None) -> LlmClientConfig | None:
    """Resolve LLM client settings by merging optional config object with env overrides."""
    if llm_cfg is not None:
        enabled = _cfg_get(llm_cfg, "enabled", True)
        if enabled is False:
            return None

    cfg_base_url = str(_cfg_get(llm_cfg, "base_url", "") or "").strip()
    cfg_model = str(_cfg_get(llm_cfg, "model", "") or "").strip()
    cfg_api_key = str(_cfg_get(llm_cfg, "api_key", "") or "").strip()

    env_base_url = os.environ.get("QUIK_CLIP_LLM_BASE_URL", "").strip()
    env_model = os.environ.get("QUIK_CLIP_LLM_MODEL", "").strip()
    env_api_key = os.environ.get("QUIK_CLIP_LLM_API_KEY", "").strip()

    base_url = env_base_url or cfg_base_url
    model = env_model or cfg_model
    api_key = env_api_key or cfg_api_key

    if not base_url or not model:
        return None

    timeout_sec = _DEFAULT_TIMEOUT_SEC
    cfg_timeout = _parse_finite_float(_cfg_get(llm_cfg, "timeout_sec", None))
    if cfg_timeout is not None:
        timeout_sec = _clamp_timeout(cfg_timeout)

    env_timeout_raw = os.environ.get("QUIK_CLIP_LLM_TIMEOUT", "").strip()
    if env_timeout_raw:
        env_timeout = _parse_finite_float(env_timeout_raw)
        if env_timeout is not None:
            timeout_sec = _clamp_timeout(env_timeout)

    max_tokens = _DEFAULT_MAX_TOKENS
    raw_max_tokens = _cfg_get(llm_cfg, "max_tokens", None)
    if raw_max_tokens is not None and not isinstance(raw_max_tokens, bool):
        try:
            parsed_tokens = int(raw_max_tokens)
            if parsed_tokens > 0:
                max_tokens = parsed_tokens
        except (TypeError, ValueError):
            pass

    temperature = _DEFAULT_TEMPERATURE
    cfg_temp = _parse_finite_float(_cfg_get(llm_cfg, "temperature", None))
    if cfg_temp is not None:
        temperature = max(0.0, min(2.0, cfg_temp))

    return LlmClientConfig(
        base_url=base_url,
        model=model,
        api_key=api_key,
        timeout_sec=timeout_sec,
        max_tokens=max_tokens,
        temperature=temperature,
    )


def _extract_chat_fields(item: Any) -> tuple[float | None, str, str]:
    """Extract (timestamp, text, author) from signals.py chat dicts or duck-typed objects."""
    if isinstance(item, Mapping):
        raw_t = item.get(
            "t",
            item.get(
                "offset",
                item.get("content_offset_seconds", item.get("timestamp")),
            ),
        )
        raw_text = item.get("text")
        if raw_text is None:
            msg_field = item.get("message")
            if isinstance(msg_field, Mapping):
                raw_text = msg_field.get("body", "")
            elif msg_field is not None:
                raw_text = msg_field
            else:
                raw_text = item.get("body", "")
        raw_author = item.get("author", item.get("user", item.get("username", "")))
    else:
        raw_t = None
        for attr in ("t", "offset", "content_offset_seconds", "timestamp"):
            val = getattr(item, attr, None)
            if val is not None:
                raw_t = val
                break
        raw_text = None
        for attr in ("text", "body", "message"):
            val = getattr(item, attr, None)
            if val is not None:
                raw_text = val.get("body", "") if isinstance(val, Mapping) else val
                break
        raw_author = ""
        for attr in ("author", "user", "username"):
            val = getattr(item, attr, None)
            if val is not None:
                raw_author = val
                break

    t_val = _parse_finite_float(raw_t)
    text = str(raw_text or "")
    author = str(raw_author or "").strip().lower()
    return t_val, text, author


def _chat_hype_energy(text: str) -> float:
    """Compute a lightweight hype/energy score for prioritizing chat reactions."""
    tokens = _WORD_RE.findall(text.lower())
    hype_hits = sum(
        1
        for tok in tokens
        if tok in _HYPE_WORD_TOKENS or _STRETCHED_HYPE_RE.match(tok)
    )
    emoji_hits = sum(text.count(em) for em in _HYPE_EMOJI_TOKENS)

    alphas = [ch for ch in text if ch.isalpha()]
    is_caps = len(alphas) >= 4 and (sum(1 for ch in alphas if ch.isupper()) / len(alphas)) >= 0.85
    has_multi_punct = bool(_MULTI_PUNCT_RE.search(text))

    score = float(min(3, hype_hits)) * 1.25 + float(min(3, emoji_hits)) * 1.0
    if is_caps:
        score += 1.0
    if has_multi_punct:
        score += 0.75
    return score


def _truncate_text(text: str, max_len: int) -> str:
    if len(text) <= max_len:
        return text
    if max_len <= 3:
        return text[:max_len]
    cut = text[: max_len - 3].rstrip()
    if " " in cut:
        word_cut = cut.rsplit(" ", 1)[0].rstrip()
        if len(word_cut) >= max_len // 2:
            cut = word_cut
    return f"{cut}..."


def summarize_chat_reactions(
    chat_messages: Sequence[Any] | None,
    abs_start: float,
    abs_end: float,
    *,
    pre_pad_sec: float = 2.0,
    post_pad_sec: float = 5.0,
    max_samples: int = 8,
) -> list[str]:
    """Extract deduplicated, hype-prioritized chat reactions inside the clip window."""
    if not chat_messages or max_samples <= 0:
        return []

    win_start = float(abs_start) - float(pre_pad_sec)
    win_end = float(abs_end) + float(post_pad_sec)

    # key -> [best_text, count, best_energy, first_idx]
    grouped: dict[str, list[Any]] = {}
    for idx, item in enumerate(chat_messages):
        t_val, raw_text, author = _extract_chat_fields(item)
        if t_val is None or t_val < win_start or t_val > win_end:
            continue
        if author in _BOT_AUTHORS:
            continue

        cleaned = " ".join(_CONTROL_CHARS_RE.sub(" ", raw_text).split())
        if not cleaned:
            continue
        if cleaned.startswith("!") or _URL_RE.search(cleaned):
            continue

        energy = _chat_hype_energy(cleaned)
        key = cleaned.lower()
        existing = grouped.get(key)
        if existing is None:
            grouped[key] = [cleaned, 1, energy, idx]
        else:
            existing[1] += 1
            if energy > existing[2]:
                existing[0] = cleaned
                existing[2] = energy

    if not grouped:
        return []

    ranked = sorted(
        grouped.values(),
        key=lambda rec: (
            -((rec[1] - 1) * 2.0 + rec[2]),
            -rec[1],
            -rec[2],
            rec[3],
        ),
    )
    return [_truncate_text(rec[0], _MAX_CHAT_SAMPLE_CHARS) for rec in ranked[:max_samples]]


def validate_curiosity_hook(raw: str, *, max_chars: int = 34) -> str:
    """Sanitize and validate an uppercase curiosity-gap hook; returns '' if invalid."""
    if not raw or max_chars < 3:
        return ""

    text = _strip_think_blocks(str(raw))
    if not text:
        return ""

    text = _CONTROL_CHARS_RE.sub(" ", text)
    text = " ".join(text.split())

    def _strip_wrappers(val: str) -> str:
        prev = None
        while val != prev:
            prev = val
            val = val.strip().strip(_SURROUNDING_WRAP_CHARS).strip()
        return val

    text = _strip_wrappers(text)
    text = _HASHTAG_RE.sub(" ", text)
    text = _strip_wrappers(" ".join(text.split()))
    text = " ".join(text.split()).upper()
    if len(text) < 3 or len(text) > max_chars:
        return ""

    tokens = text.split()
    if not tokens:
        return ""

    last_word = tokens[-1].strip(_TRAIL_TOKEN_PUNCT)
    if not last_word or last_word in _DANGLING_HOOK_END_WORDS:
        return ""

    return text


def _sanitize_single_line(raw: Any, *, max_chars: int) -> str:
    if raw is None:
        return ""
    text = _strip_think_blocks(str(raw))
    text = _CONTROL_CHARS_RE.sub(" ", text)
    text = " ".join(text.split()).strip("\"'`")
    text = " ".join(text.split())
    if not text:
        return ""
    return _truncate_text(text, max_chars)


def _format_clip_transcript(
    words: Sequence[WordTiming],
    clip_start: float,
    clip_end: float,
    peak_rel: float | None = None,
) -> str:
    """Format clip-relative timestamped transcript with optional [PEAK ~Xs] marker."""
    in_win = sorted(
        (
            w
            for w in words
            if float(w.end) > clip_start and float(w.start) < clip_end and str(w.word).strip()
        ),
        key=lambda w: float(w.start),
    )
    if not in_win:
        return f"[PEAK ~{peak_rel:.1f}s]" if (peak_rel is not None and math.isfinite(peak_rel)) else ""

    chunks: list[tuple[float, float, str]] = []
    cur_words: list[WordTiming] = []
    cur_start = 0.0
    for w in in_win:
        rel_s = max(0.0, float(w.start) - clip_start)
        rel_e = max(rel_s, min(clip_end, float(w.end)) - clip_start)
        if cur_words:
            prev = cur_words[-1]
            prev_rel_e = max(0.0, min(clip_end, float(prev.end)) - clip_start)
            gap = rel_s - prev_rel_e
            prev_ended = str(prev.word).strip().rstrip("\"')").endswith((".", "?", "!"))
            if gap > 0.6 or prev_ended or (rel_e - cur_start) >= 5.0:
                chunks.append((
                    cur_start,
                    prev_rel_e,
                    " ".join(str(x.word).strip() for x in cur_words),
                ))
                cur_words = []
        if not cur_words:
            cur_start = rel_s
        cur_words.append(w)

    if cur_words:
        last_rel_e = max(0.0, min(clip_end, float(cur_words[-1].end)) - clip_start)
        chunks.append((
            cur_start,
            last_rel_e,
            " ".join(str(x.word).strip() for x in cur_words),
        ))

    lines: list[str] = []
    peak_inserted = False
    valid_peak = peak_rel if (peak_rel is not None and math.isfinite(peak_rel)) else None
    for c_start, c_end, text in chunks:
        if valid_peak is not None and not peak_inserted and valid_peak <= c_end + 0.25:
            lines.append(f"[{c_start:.1f}s] [PEAK ~{valid_peak:.1f}s] {text}")
            peak_inserted = True
        else:
            lines.append(f"[{c_start:.1f}s] {text}")

    if valid_peak is not None and not peak_inserted:
        lines.append(f"[PEAK ~{valid_peak:.1f}s]")

    return "\n".join(lines)


def _extract_assistant_content(raw_text: str) -> str:
    """Unwrap OpenAI/Ollama JSON envelope if present, otherwise return raw text."""
    stripped = (raw_text or "").strip()
    if not stripped:
        return ""
    if stripped.startswith("{") and ("\"choices\"" in stripped or "\"message\"" in stripped):
        try:
            obj = json.loads(stripped)
            if isinstance(obj, dict):
                choices = obj.get("choices")
                if isinstance(choices, list) and choices and isinstance(choices[0], dict):
                    msg = choices[0].get("message")
                    if isinstance(msg, dict) and msg.get("content") is not None:
                        return str(msg["content"])
                msg = obj.get("message")
                if isinstance(msg, dict) and msg.get("content") is not None:
                    return str(msg["content"])
        except json.JSONDecodeError:
            pass
    return raw_text


def _parse_json_object(raw_content: str) -> dict[str, Any] | None:
    """Strip <think> blocks and parse a raw or markdown-fenced JSON object."""
    text = _strip_think_blocks(raw_content)
    if not text:
        return None

    candidates: list[str] = []
    if "```" in text:
        parts = text.split("```")
        for idx in range(1, len(parts), 2):
            block = parts[idx].strip()
            if block.lower().startswith("json"):
                block = block[4:].strip()
            if block:
                candidates.append(block)
    candidates.append(text)

    decoder = json.JSONDecoder()
    for cand in candidates:
        try:
            parsed = json.loads(cand)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

        lo = cand.find("{")
        while lo != -1:
            try:
                parsed, _ = decoder.raw_decode(cand, lo)
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                pass
            lo = cand.find("{", lo + 1)

    return None


def _default_http_transport(payload: dict[str, Any], llm_config: LlmClientConfig) -> str:
    endpoint = normalize_chat_completions_url(llm_config.base_url)
    parsed = urlparse(endpoint)
    if not endpoint or parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        raise ValueError(
            f"Unsupported LLM endpoint URL: {llm_config.base_url!r} (only http:// and https:// are allowed)"
        )
    headers = {"Content-Type": "application/json"}
    api_key = llm_config.api_key.strip()
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(endpoint, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=llm_config.timeout_sec) as resp:
        raw_resp = resp.read().decode("utf-8")
    return _extract_assistant_content(raw_resp)


def _resolve_setup_trim_sec(
    raw_value: Any,
    *,
    words: Sequence[WordTiming],
    clip_start: float,
    clip_end: float,
    min_duration_sec: float,
    peak_rel: float | None,
) -> float | None:
    cand = _parse_finite_float(raw_value)
    if cand is None or cand <= 0.0:
        return None

    clip_dur = max(0.0, float(clip_end) - float(clip_start))
    max_trim = min(_MAX_SETUP_TRIM_SEC, max(0.0, clip_dur - float(min_duration_sec)))
    if peak_rel is not None and math.isfinite(peak_rel):
        max_trim = min(max_trim, float(peak_rel) - _PEAK_SAFETY_MARGIN_SEC)
    if max_trim <= 0.0:
        return None

    clamped = min(cand, max_trim)
    if clamped <= 0.0:
        return None

    rel_word_starts = sorted(
        float(w.start) - clip_start
        for w in words
        if clip_start <= float(w.start) <= clip_end and str(w.word).strip()
    )
    if rel_word_starts:
        eligible = [rs for rs in rel_word_starts if rs <= clamped + 1e-9]
        if not eligible:
            return None
        snapped = round(eligible[-1], 3)
        return snapped if snapped > 0.0 else None

    return round(clamped, 3)


def generate_hook_and_story_setup(
    words: Sequence[WordTiming],
    clip_start: float,
    clip_end: float,
    fallback_hook: str,
    *,
    chat_messages: Sequence[Any] | None = None,
    abs_start: float | None = None,
    abs_end: float | None = None,
    peak_rel: float | None = None,
    max_chars: int = 34,
    min_duration_sec: float = 18.0,
    llm_config: LlmClientConfig | None = None,
    transport: Callable[[dict[str, Any], LlmClientConfig], str] | None = None,
) -> HookSetupResult:
    """Generate a curiosity-gap hook, 1-sentence story setup, and optional setup trim via LLM."""
    cfg = llm_config if llm_config is not None else resolve_llm_config()
    if cfg is None:
        return HookSetupResult(hook=fallback_hook, used_llm=False)

    transcript = _format_clip_transcript(words, clip_start, clip_end, peak_rel=peak_rel)
    reactions: list[str] = []
    if chat_messages is not None and abs_start is not None and abs_end is not None:
        reactions = summarize_chat_reactions(chat_messages, abs_start, abs_end)

    if not transcript and not reactions:
        return HookSetupResult(hook=fallback_hook, used_llm=False)

    clip_dur = max(0.0, float(clip_end) - float(clip_start))
    system_prompt = (
        "You are an expert short-form gaming/stream video editor. "
        "Return ONLY a strict JSON object with keys: "
        '{"hook": "...", "story_setup": "...", "setup_start_sec": 0.0, "reason": "..."}. '
        f"Rules: "
        f"1) hook: curiosity-gap title, 3-6 words, <= {max_chars} chars, ALL CAPS, "
        "NO raw transcript fragments, NO profanity, NO quotes, NO hashtags, NO emojis. "
        "2) story_setup: 1 concise single-line sentence (<= 120 chars) giving viewer context so the clip makes sense immediately. "
        "3) setup_start_sec: optional float seconds from clip start to trim leading dead-air/filler before the setup (0.0 if no trim needed). "
        "4) reason: brief explanation of why this hook and setup work."
    )

    user_parts = [f"Clip duration: {clip_dur:.1f}s"]
    if peak_rel is not None and math.isfinite(peak_rel):
        user_parts.append(f"Peak moment: ~{peak_rel:.1f}s")
    if transcript:
        user_parts.append(f"Transcript:\n{transcript[:2400]}")
    if reactions:
        chat_block = "\n".join(f"- {msg}" for msg in reactions)
        user_parts.append(f"Twitch chat reactions:\n{chat_block}")
    user_prompt = "\n\n".join(user_parts)

    payload: dict[str, Any] = {
        "model": cfg.model,
        "temperature": cfg.temperature,
        "max_tokens": cfg.max_tokens,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }

    try:
        raw_reply = (
            _extract_assistant_content(transport(payload, cfg))
            if transport is not None
            else _default_http_transport(payload, cfg)
        )
        parsed = _parse_json_object(raw_reply)
        if parsed is None:
            raise ValueError("LLM response did not contain a valid JSON object")
    except Exception as exc:  # noqa: BLE001
        _log_err(f"[warn] generate_hook_and_story_setup failed: {exc}")
        return HookSetupResult(hook=fallback_hook, used_llm=False)

    validated_hook = validate_curiosity_hook(str(parsed.get("hook") or ""), max_chars=max_chars)
    final_hook = validated_hook or fallback_hook
    story_setup = _sanitize_single_line(parsed.get("story_setup"), max_chars=_MAX_STORY_SETUP_CHARS)
    reason = _sanitize_single_line(parsed.get("reason"), max_chars=240)

    raw_trim = parsed.get("setup_start_sec")
    if raw_trim is None:
        raw_trim = parsed.get("setup_trim_sec")
    setup_trim_sec = _resolve_setup_trim_sec(
        raw_trim,
        words=words,
        clip_start=clip_start,
        clip_end=clip_end,
        min_duration_sec=min_duration_sec,
        peak_rel=peak_rel,
    )

    used_llm = bool(validated_hook or story_setup or setup_trim_sec is not None)
    return HookSetupResult(
        hook=final_hook,
        story_setup=story_setup,
        reason=reason,
        setup_trim_sec=setup_trim_sec,
        used_llm=used_llm,
    )
