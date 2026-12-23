"""Subtitle segment model, Japanese sentence splitting and SRT writers."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

SENTENCE_END = re.compile(r"(?<=[。！？!?…」』）)])\s*")
SOFT_BREAK = re.compile(r"(?<=[、，,；;：:])\s*")
# Longest first. Breaking after a particle keeps the particle with its clause.
PARTICLES = (
    "から",
    "まで",
    "より",
    "ので",
    "けど",
    "けれど",
    "のに",
    "って",
    "には",
    "では",
    "とは",
    "でも",
    "ながら",
    "たり",
    "は",
    "が",
    "を",
    "に",
    "と",
    "も",
    "や",
)


@dataclass
class Subtitle:
    start: float
    end: float
    text: str

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)


def clean_text(text: str) -> str:
    text = (text or "").replace("\r", " ").replace("\n", " ")
    text = re.sub(r"[ \t]+", " ", text).strip()
    text = re.sub(r"^\s*(?:字幕|字幕：|Subtitle:)\s*", "", text, flags=re.I)
    return text.strip()


_TOKENIZER = None


def _get_tokenizer():
    global _TOKENIZER
    if _TOKENIZER is None:
        from janome.tokenizer import Tokenizer

        _TOKENIZER = Tokenizer()
    return _TOKENIZER


def _token_cut(text: str, limit: int) -> int | None:
    """Cut at a Japanese word boundary, preferring particles/punctuation."""
    try:
        tokens = list(_get_tokenizer().tokenize(text))
    except Exception:
        return None
    if not tokens:
        return None
    spans = []
    position = 0
    for token in tokens:
        surface = token.surface
        if not text.startswith(surface, position):
            return None
        start = position
        position += len(surface)
        spans.append((start, position, surface, token.part_of_speech.split(",")[0]))
    if position != len(text):
        return None
    low = max(4, int(limit * 0.5))
    candidates = [s for s in spans if s[1] <= limit and s[1] < len(text)]
    if not candidates:
        return None
    preferred = ("は", "が", "を", "に", "と", "も", "や", "から", "まで", "より", "ので", "けど", "けれど", "のに", "って", "には", "では", "とは", "でも", "ながら", "たり")
    best = None
    best_score = -1.0
    for index, (start, end, surface, pos) in enumerate(candidates):
        if end < low:
            continue
        score = end / max(1, limit) * 10
        if surface and surface[-1] in "、，,；;：:。！？!?":
            score += 100
        if pos == "助詞" and surface in preferred:
            score += 40
        if surface == "で" and index + 1 < len(spans) and spans[index + 1][2] == "ある":
            score -= 60
        if surface in ("て", "で") and index + 1 < len(spans) and spans[index + 1][2] in ("いる", "ある", "おく", "しまう"):
            score -= 30
        if score > best_score:
            best_score = score
            best = end
    if best is None:
        best = candidates[-1][1]
    return best


def _japanese_cut(text: str, limit: int) -> int:
    """Find a natural cut position at or before limit."""
    limit = max(2, min(limit, len(text) - 1))
    low = max(4, int(limit * 0.55))
    for i in range(limit, low - 1, -1):
        if text[i - 1] in "、，,；;：:。！？!?":
            return i
        for particle in PARTICLES:
            if i >= len(particle) and text[i - len(particle) : i] == particle:
                return i
    space = text.rfind(" ", low, limit + 1)
    if space > 0:
        return space
    return limit


def _is_katakana(ch: str) -> bool:
    code = ord(ch)
    return (
        0x30A0 <= code <= 0x30FF
        or 0x31F0 <= code <= 0x31FF
        or 0xFF66 <= code <= 0xFF9F
    )


def _is_ascii_word(ch: str) -> bool:
    return ch.isascii() and (ch.isalnum() or ch in "_+-")


def _protect_word_boundary(text: str, cut: int, max_chars: int) -> int:
    """Never cut in the middle of a katakana or ASCII token."""
    if cut <= 0 or cut >= len(text):
        return cut

    def same(a: str, b: str) -> bool:
        return (_is_katakana(a) and _is_katakana(b)) or (
            _is_ascii_word(a) and _is_ascii_word(b)
        )

    if not same(text[cut - 1], text[cut]):
        return cut
    start = cut
    while start > 0 and start < len(text) and same(text[start - 1], text[start]):
        start -= 1
    if start >= 4:
        return start
    # A token longer than our line budget: prefer its end (slight overrun)
    # over a visually broken word.
    end = cut
    while end < len(text) and same(text[end - 1], text[end]):
        end += 1
    if end - start <= max_chars + 8:
        return end
    return start


def _hard_split(text: str, max_chars: int) -> list[str]:
    pieces: list[str] = []
    remaining = text.strip()
    while len(remaining) > max_chars:
        cut = _token_cut(remaining, max_chars)
        if cut is None:
            cut = _japanese_cut(remaining, max_chars)
        cut = _protect_word_boundary(remaining, cut, max_chars)
        if cut <= 0:
            break
        pieces.append(remaining[:cut].strip())
        remaining = remaining[cut:].strip()
    if remaining:
        pieces.append(remaining)
    return [p for p in pieces if p]


def _split_by_pattern(text: str, pattern: re.Pattern[str], max_chars: int) -> list[str]:
    parts = [p.strip() for p in pattern.split(text) if p and p.strip()]
    if not parts:
        return [text.strip()] if text.strip() else []
    out: list[str] = []
    for part in parts:
        out.extend(_hard_split(part, max_chars) if len(part) > max_chars else [part])
    return out


def _hard_split_generic(text: str, max_chars: int) -> list[str]:
    """Word/punctuation-aware splitter that does not use the Japanese tokenizer."""
    pieces: list[str] = []
    remaining = text.strip()
    while len(remaining) > max_chars:
        cut = 0
        # Prefer punctuation or whitespace near the limit.
        for i in range(min(max_chars, len(remaining) - 1), max(2, max_chars // 2) - 1, -1):
            if remaining[i - 1] in "、，,；;：:。！？!?… .":
                if remaining[i - 1] != " " or i >= max(4, max_chars // 3):
                    cut = i
                    break
        if cut <= 0:
            space = remaining.rfind(" ", max(2, max_chars // 2), max_chars + 1)
            cut = space if space > 0 else max_chars
        cut = _protect_word_boundary(remaining, cut, max_chars)
        if cut <= 0:
            break
        pieces.append(remaining[:cut].strip())
        remaining = remaining[cut:].strip()
    if remaining:
        pieces.append(remaining)
    return [p for p in pieces if p]


def _word_wrap(text: str, max_chars: int) -> list[str]:
    if " " not in text:
        return [text] if len(text) <= max_chars else _hard_split_generic(text, max_chars)
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = word if not current else current + " " + word
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                lines.append(current)
            if len(word) > max_chars:
                pieces = _hard_split_generic(word, max_chars)
                lines.extend(pieces[:-1])
                current = pieces[-1] if pieces else ""
            else:
                current = word
    if current:
        lines.append(current)
    return lines


def _split_by_pattern_generic(text: str, pattern: re.Pattern[str], max_chars: int) -> list[str]:
    parts = [p.strip() for p in pattern.split(text) if p and p.strip()]
    if not parts:
        return [text.strip()] if text.strip() else []
    out: list[str] = []
    for part in parts:
        if len(part) <= max_chars:
            out.append(part)
        else:
            out.extend(_word_wrap(part, max_chars))
    return out


def _split_for_duration(
    pieces: list[str],
    total_duration: float,
    max_duration: float,
    max_chars: int,
    splitter=None,
) -> list[str]:
    """Split pieces until each estimated display time is within budget."""
    splitter = splitter or _hard_split
    result = list(pieces)
    for _ in range(30):
        total_weight = sum(max(1, len(p)) for p in result)
        if total_weight <= 0 or total_duration <= 0:
            break
        over = []
        for i, piece in enumerate(result):
            estimated = total_duration * max(1, len(piece)) / total_weight
            if estimated > max_duration * 1.02 and len(piece) >= 8:
                over.append((estimated, i))
        if not over:
            break
        estimated, index = max(over)
        piece = result[index]
        target = max(4, min(max_chars, max(len(piece) // 2, len(piece) - max_chars)))
        first = splitter(piece, target)
        if len(first) < 2:
            break
        result[index : index + 1] = first
    return result


def split_long_segment(
    subtitle: Subtitle,
    max_chars: int = 34,
    max_duration: float = 6.0,
    language: str = "ja",
) -> list[Subtitle]:
    text = clean_text(subtitle.text)
    if not text:
        return []
    language = (language or "ja").lower()
    japanese = language == "ja"
    if not japanese:
        max_chars = max(max_chars, 52)
    splitter = _hard_split if japanese else _hard_split_generic
    pieces = [text]
    if len(text) > max_chars:
        if japanese:
            pieces = _split_by_pattern(text, SENTENCE_END, max_chars)
            expanded: list[str] = []
            for piece in pieces:
                if len(piece) > max_chars:
                    expanded.extend(_split_by_pattern(piece, SOFT_BREAK, max_chars))
                else:
                    expanded.append(piece)
            pieces = expanded or [text]
        else:
            pieces = _split_by_pattern_generic(text, SENTENCE_END, max_chars)
            expanded = []
            for piece in pieces:
                if len(piece) > max_chars:
                    expanded.extend(_split_by_pattern_generic(piece, SOFT_BREAK, max_chars))
                else:
                    expanded.append(piece)
            pieces = expanded or [text]

    pieces = _split_for_duration(
        pieces, subtitle.duration, max_duration, max_chars, splitter=splitter
    )
    if len(pieces) == 1:
        return [Subtitle(round(subtitle.start, 3), round(subtitle.end, 3), text)]

    weights = [max(1, len(p)) for p in pieces]
    total_weight = sum(weights)
    total_duration = subtitle.duration
    min_duration = min(1.0, total_duration / max(1, len(pieces)) * 0.7)
    cursor = subtitle.start
    out: list[Subtitle] = []
    for index, (piece, weight) in enumerate(zip(pieces, weights)):
        if index == len(pieces) - 1:
            end = subtitle.end
        else:
            share = total_duration * weight / total_weight
            end = min(subtitle.end - min_duration * (len(pieces) - index - 1), cursor + share)
            end = max(cursor + 0.35, end)
        out.append(Subtitle(round(cursor, 3), round(max(cursor + 0.3, end), 3), piece))
        cursor = out[-1].end
    return out


def normalize_segments(
    segments: list[Subtitle],
    max_chars: int = 34,
    max_duration: float = 6.0,
    language: str = "ja",
) -> list[Subtitle]:
    language = (language or "ja").lower()
    japanese = language == "ja"
    no_space = language in ("ja", "zh", "yue")
    effective_max = max_chars if japanese else max(max_chars, 52)
    expanded: list[Subtitle] = []
    for seg in segments:
        expanded.extend(
            split_long_segment(
                seg, max_chars=max_chars, max_duration=max_duration, language=language
            )
        )

    merged: list[Subtitle] = []
    for seg in expanded:
        if not seg.text:
            continue
        if merged:
            prev = merged[-1]
            gap = seg.start - prev.end
            joiner = "" if no_space else " "
            combined = prev.text + joiner + seg.text
            max_combined = 24 if no_space else 40
            if (
                gap <= 0.06
                and len(combined) <= max_combined
                and (seg.end - prev.start) <= 5.0
                and not re.search(r"[。！？!?.]$", prev.text)
            ):
                prev.text = combined
                prev.end = seg.end
                continue
        merged.append(seg)

    fixed: list[Subtitle] = []
    previous_end = 0.0
    for seg in merged:
        start = max(previous_end + 0.02, seg.start)
        end = max(start + 0.35, seg.end)
        if fixed and start < fixed[-1].end:
            fixed[-1].end = max(fixed[-1].start + 0.2, start - 0.02)
        fixed.append(Subtitle(round(start, 3), round(end, 3), seg.text))
        previous_end = end
    return fixed


def srt_timestamp(seconds: float) -> str:
    seconds = max(0.0, float(seconds))
    millis = int(round(seconds * 1000))
    h, rem = divmod(millis, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def format_srt(segments: list[Subtitle], translated: list[str] | None = None, bilingual: bool = False) -> str:
    lines: list[str] = []
    for i, seg in enumerate(segments, 1):
        lines.append(str(i))
        lines.append(f"{srt_timestamp(seg.start)} --> {srt_timestamp(seg.end)}")
        if translated is not None and i - 1 < len(translated):
            zh = (translated[i - 1] or "").strip()
            if bilingual:
                lines.append(seg.text)
                lines.append(zh)
            else:
                lines.append(zh)
        else:
            lines.append(seg.text)
        lines.append("")
    return "\n".join(lines)


def write_srt(
    path: Path,
    segments: list[Subtitle],
    translated: list[str] | None = None,
    bilingual: bool = False,
) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    content = format_srt(segments, translated=translated, bilingual=bilingual)
    path.write_text(content, encoding="utf-8-sig", newline="\n")
    return path


def format_multiline_srt(segments: list[Subtitle], blocks: list[list[str]]) -> str:
    """Write SRT where each subtitle contains one line per text block."""
    lines: list[str] = []
    for i, seg in enumerate(segments, 1):
        lines.append(str(i))
        lines.append(f"{srt_timestamp(seg.start)} --> {srt_timestamp(seg.end)}")
        added = False
        for block in blocks:
            if i - 1 < len(block):
                value = (block[i - 1] or "").strip()
                if value:
                    lines.append(value)
                    added = True
        if not added:
            lines.append(seg.text)
        lines.append("")
    return "\n".join(lines)


def write_mixed_srt(path: Path, segments: list[Subtitle], blocks: list[list[str]]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    content = format_multiline_srt(segments, blocks)
    path.write_text(content, encoding="utf-8-sig", newline="\n")
    return path


def estimate_readability(segments: list[Subtitle]) -> tuple[int, float, float]:
    if not segments:
        return 0, 0.0, 0.0
    chars = sum(len(s.text) for s in segments)
    avg = chars / len(segments)
    cps = sum(len(s.text) / max(0.5, s.duration) for s in segments) / len(segments)
    return len(segments), round(avg, 1), round(cps, 2)
