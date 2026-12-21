"""Profanity / brand-safety text & audio censoring (stdlib-only, pure, word-boundary safe)."""

from __future__ import annotations

import math
import re
from collections.abc import Sequence

from .signals import WordTiming, merge_subwords

__all__ = (
    "DEFAULT_PROFANITY_WORDS",
    "VALID_CENSOR_MODES",
    "build_audio_censor_filter",
    "censor_text",
    "censor_words",
    "contains_profanity",
)

VALID_CENSOR_MODES: tuple[str, ...] = ("none", "mute", "bleep")

DEFAULT_PROFANITY_WORDS: frozenset[str] = frozenset({
    # F-family
    "fuck",
    "fucked",
    "fucker",
    "fuckers",
    "fuckin",
    "fucking",
    "fucks",
    "fuckboy",
    "fuckboi",
    "fuckface",
    "fuckhead",
    "fuckheads",
    "fuckup",
    "fuckups",
    "fuckwit",
    "fuckwits",
    "clusterfuck",
    "mindfuck",
    "motherfuck",
    "motherfucker",
    "motherfuckers",
    "motherfuckin",
    "motherfucking",
    "mofo",
    "mofos",
    # S-family
    "shit",
    "shits",
    "shitted",
    "shitter",
    "shitters",
    "shittier",
    "shittiest",
    "shittin",
    "shitting",
    "shitty",
    "shithead",
    "shitheads",
    "shitshow",
    "shitstain",
    "bullshit",
    "bullshits",
    "bullshitter",
    "bullshitting",
    "dipshit",
    "dipshits",
    "dogshit",
    "horseshit",
    "apeshit",
    "batshit",
    "chickenshit",
    "jackshit",
    "slut",
    "sluts",
    "slutty",
    "skank",
    "skanks",
    # B-family
    "bitch",
    "bitched",
    "bitches",
    "bitchin",
    "bitching",
    "bitchy",
    "bitchass",
    "sonofabitch",
    "bastard",
    "bastards",
    "bollocks",
    "blowjob",
    "blowjobs",
    "boner",
    "boners",
    # A-family
    "ass",
    "asses",
    "asshole",
    "assholes",
    "asshat",
    "asshats",
    "asswipe",
    "asswipes",
    "assclown",
    "assclowns",
    "badass",
    "dumbass",
    "dumbasses",
    "fatass",
    "jackass",
    "jackasses",
    "kickass",
    "lazyass",
    "smartass",
    "smartasses",
    "arse",
    "arsehole",
    "arseholes",
    # C-family
    "cunt",
    "cunts",
    "cunting",
    "cock",
    "cocks",
    "cockhead",
    "cockheads",
    "cocksucker",
    "cocksuckers",
    "cocksucking",
    "cum",
    "cums",
    "cumming",
    "cumshot",
    "cumshots",
    "clit",
    "clits",
    # D-family
    "dick",
    "dicks",
    "dickbag",
    "dickbags",
    "dickhead",
    "dickheads",
    "dickwad",
    "dickwads",
    "douche",
    "douches",
    "douchebag",
    "douchebags",
    "dildo",
    "dildos",
    # P-family
    "pussy",
    "pussies",
    "piss",
    "pissed",
    "pisser",
    "pisses",
    "pissing",
    "prick",
    "pricks",
    "penis",
    "penises",
    "porn",
    "porno",
    "pornography",
    # Other explicit / vulgar terms
    "twat",
    "twats",
    "tits",
    "titty",
    "titties",
    "whore",
    "whores",
    "wank",
    "wanker",
    "wankers",
    "wanking",
    "jizz",
    "handjob",
    "rimjob",
    "scrotum",
    "rape",
    "raped",
    "raping",
    "rapist",
    "rapists",
    # Slurs (brand-safety critical)
    "retard",
    "retarded",
    "retards",
    "fag",
    "fags",
    "faggot",
    "faggots",
    "faggy",
    "dyke",
    "dykes",
    "tranny",
    "trannies",
    "nigger",
    "niggers",
    "nigga",
    "niggas",
    "chink",
    "chinks",
    "spic",
    "spics",
    "kike",
    "kikes",
    "wetback",
    "wetbacks",
    "coon",
    "coons",
    "gook",
    "gooks",
    "beaner",
    "beaners",
    # Explicit internet acronyms
    "wtf",
    "stfu",
    "lmfao",
    "gtfo",
    "omfg",
    "fml",
    "milf",
    "milfs",
})

_EDGE_PUNCT_RE = re.compile(r"^([^\w]*)(.*?)([^\w]*)$", re.UNICODE)
_SUBWORD_SUFFIXES: frozenset[str] = frozenset({
    "ed",
    "er",
    "ers",
    "es",
    "in",
    "ing",
    "ish",
    "s",
    "y",
    "uck",
    "ucked",
    "ucker",
    "uckers",
    "uckin",
    "ucking",
    "itch",
    "itches",
    "itching",
    "unt",
    "unts",
    "ock",
    "ocks",
    "ick",
    "icks",
    "ussy",
    "ussies",
    "iss",
    "issed",
    "issing",
    "ard",
    "arded",
    "ards",
    "got",
    "gots",
    "ga",
    "gas",
    "ger",
    "gers",
})


def _compile_lexicon_pattern(words: frozenset[str]) -> re.Pattern[str] | None:
    if not words:
        return None
    ordered = sorted(words, key=lambda w: (-len(w), w))
    alternation = "|".join(re.escape(w) for w in ordered)
    return re.compile(rf"\b(?:{alternation})\b", re.IGNORECASE)


_DEFAULT_PATTERN: re.Pattern[str] = _compile_lexicon_pattern(DEFAULT_PROFANITY_WORDS)  # type: ignore[assignment]


def _normalize_terms(terms: Sequence[str]) -> frozenset[str]:
    cleaned: set[str] = set()
    for raw in terms:
        if not isinstance(raw, str):
            continue
        tok = raw.strip().lower()
        if tok:
            cleaned.add(tok)
    return frozenset(cleaned)


def _resolve_pattern(
    extra_words: Sequence[str] = (),
    allowlist: Sequence[str] = (),
) -> re.Pattern[str] | None:
    if not extra_words and not allowlist:
        return _DEFAULT_PATTERN
    extra_set = _normalize_terms(extra_words)
    allow_set = _normalize_terms(allowlist)
    if not extra_set and not allow_set:
        return _DEFAULT_PATTERN
    effective = (DEFAULT_PROFANITY_WORDS | extra_set) - allow_set
    return _compile_lexicon_pattern(effective)


def _mask_match(match: re.Match[str]) -> str:
    word = match.group(0)
    if not word:
        return word
    return word[0] + ("*" * (len(word) - 1))


def contains_profanity(
    text: str,
    *,
    extra_words: Sequence[str] = (),
    allowlist: Sequence[str] = (),
) -> bool:
    """Return True if ``text`` contains any whole-word match in the active profanity lexicon."""
    if not text:
        return False
    pattern = _resolve_pattern(extra_words=extra_words, allowlist=allowlist)
    if pattern is None:
        return False
    return pattern.search(text) is not None


def censor_text(
    text: str,
    *,
    extra_words: Sequence[str] = (),
    allowlist: Sequence[str] = (),
) -> str:
    """Mask profane words in ``text`` as ``first_char + '*' * (len(word) - 1)``.

    Preserves first-character casing, whitespace, and all surrounding punctuation.
    Output is safe for ASS, SRT, EDL, FCPXML, and plain-text post files.
    """
    if not text:
        return text
    pattern = _resolve_pattern(extra_words=extra_words, allowlist=allowlist)
    if pattern is None:
        return text
    return pattern.sub(_mask_match, text)


def _split_edge_punct(word: str) -> tuple[str, str, str]:
    m = _EDGE_PUNCT_RE.match(word)
    if not m:
        return "", word, ""
    return m.group(1), m.group(2), m.group(3)


def _merge_profane_subwords(
    words: list[WordTiming],
    pattern: re.Pattern[str] | None,
) -> list[WordTiming]:
    """Coalesce adjacent ASR subword splits (e.g. 'fuck' + 'ing') that form a single profane token."""
    if len(words) < 2 or pattern is None:
        return words

    merged: list[WordTiming] = []
    for w in words:
        if merged:
            prev = merged[-1]
            if (w.start - prev.end) <= 0.15:
                _lead1, core1, trail1 = _split_edge_punct(prev.word)
                lead2, core2, _trail2 = _split_edge_punct(w.word)
                if (
                    not trail1
                    and not lead2
                    and core1.isalpha()
                    and core2.isalpha()
                ):
                    joined = core1 + core2
                    if pattern.fullmatch(joined) is not None and (
                        pattern.fullmatch(core1) is not None
                        or pattern.fullmatch(core2) is not None
                        or core2.lower() in _SUBWORD_SUFFIXES
                    ):
                        merged[-1] = WordTiming(
                            start=prev.start,
                            end=max(prev.end, w.end),
                            word=prev.word + w.word,
                            prob=round(min(prev.prob, w.prob), 3),
                        )
                        continue
        merged.append(w)
    return merged


def _merge_spans(spans: list[tuple[float, float]]) -> list[tuple[float, float]]:
    if not spans:
        return []
    ordered = sorted(spans, key=lambda pair: (pair[0], pair[1]))
    merged: list[tuple[float, float]] = [ordered[0]]
    for start, end in ordered[1:]:
        prev_start, prev_end = merged[-1]
        if start <= prev_end:
            merged[-1] = (prev_start, max(prev_end, end))
        else:
            merged.append((start, end))
    return merged


def censor_words(
    words: Sequence[WordTiming],
    clip_start: float,
    clip_end: float,
    *,
    pad_sec: float = 0.03,
    extra_words: Sequence[str] = (),
    allowlist: Sequence[str] = (),
) -> tuple[list[WordTiming], list[tuple[float, float]]]:
    """Mask profane ``WordTiming`` tokens and return merged clip-relative audio censor spans.

    Calls ``merge_subwords(list(words))`` first and coalesces split profane subwords
    (such as ``"fuck"`` + ``"ing"``) before matching. Spans are collected only for
    profane words overlapping ``[clip_start, clip_end]``, padded by ``pad_sec``,
    clamped to ``[0.0, max(0.0, clip_end - clip_start)]``, sorted, and merged.
    """
    pattern = _resolve_pattern(extra_words=extra_words, allowlist=allowlist)
    merged_words = _merge_profane_subwords(merge_subwords(list(words)), pattern)

    c_start = float(clip_start)
    c_end = float(clip_end)
    clip_dur = max(0.0, c_end - c_start)
    eff_pad = max(0.0, float(pad_sec)) if math.isfinite(float(pad_sec)) else 0.0

    censored_words: list[WordTiming] = []
    raw_spans: list[tuple[float, float]] = []

    for w in merged_words:
        if pattern is not None and pattern.search(w.word) is not None:
            masked_word = pattern.sub(_mask_match, w.word)
            censored_words.append(
                WordTiming(
                    start=w.start,
                    end=w.end,
                    word=masked_word,
                    prob=w.prob,
                )
            )
            if clip_dur > 0.0 and w.end > c_start and w.start < c_end:
                rel_start = round(max(0.0, (w.start - c_start) - eff_pad), 6)
                rel_end = round(min(clip_dur, (w.end - c_start) + eff_pad), 6)
                if rel_end > rel_start:
                    raw_spans.append((rel_start, rel_end))
        else:
            censored_words.append(w)

    return censored_words, _merge_spans(raw_spans)


def build_audio_censor_filter(
    spans: Sequence[tuple[float, float]],
    duration: float,
    *,
    mode: str = "mute",
    sample_rate: int = 48000,
    bleep_hz: int = 1000,
    in_label: str = "0:a",
    out_label: str = "censored_a",
) -> tuple[str, bool]:
    """Build an FFmpeg filtergraph fragment to mute or bleep profane audio spans.

    Valid ``mode`` values are ``"none"``, ``"mute"``, and ``"bleep"``.
    Raises ``ValueError`` for any other mode. Returns ``("", False)`` when
    disabled, when ``duration <= 0``, or when no valid spans remain.
    """
    if not isinstance(mode, str):
        raise ValueError(f"Invalid censor mode: {mode!r} (expected one of {VALID_CENSOR_MODES})")
    eff_mode = mode.strip().lower()
    if eff_mode not in VALID_CENSOR_MODES:
        raise ValueError(f"Invalid censor mode: {mode!r} (expected one of {VALID_CENSOR_MODES})")

    if eff_mode == "none":
        return ("", False)

    dur = float(duration)
    if not math.isfinite(dur) or dur <= 0.0:
        return ("", False)

    clamped: list[tuple[float, float]] = []
    for raw_s, raw_e in spans:
        s = float(raw_s)
        e = float(raw_e)
        if not (math.isfinite(s) and math.isfinite(e)):
            continue
        cs = max(0.0, min(dur, s))
        ce = max(0.0, min(dur, e))
        if ce > cs:
            clamped.append((cs, ce))

    merged = _merge_spans(clamped)
    if not merged:
        return ("", False)

    clean_in = in_label.strip().strip("[]") or "0:a"
    clean_out = out_label.strip().strip("[]") or "censored_a"
    enable_expr = "+".join(f"between(t,{s:.3f},{e:.3f})" for s, e in merged)

    if eff_mode == "mute":
        return (f"[{clean_in}]volume=0:enable='{enable_expr}'[{clean_out}]", True)

    sr = max(8000, int(sample_rate))
    hz = max(20, int(bleep_hz))
    chains = (
        f"[{clean_in}]volume=0:enable='{enable_expr}'[_censor_voice]",
        (
            f"sine=frequency={hz}:sample_rate={sr}:duration={dur:.3f},"
            f"aformat=sample_fmts=fltp:sample_rates={sr}:channel_layouts=stereo,"
            f"volume=-12dB,volume=0:enable='not({enable_expr})'[_censor_tone]"
        ),
        f"[_censor_voice][_censor_tone]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[{clean_out}]",
    )
    return (";".join(chains), True)
