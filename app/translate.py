"""OpenAI-compatible subtitle translation with strict line preservation."""
from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass
from typing import Callable

import requests

from .i18n import tr
from .languages import target_display_name, target_prompt_name
from .subtitles import Subtitle


def build_system_prompt(target_language: str, source_name: str) -> str:
    target = target_language if target_language in ("zh", "en", "ja") else "zh"
    source = source_name or "the source language"
    if target == "zh":
        return f"""你是专业的影视字幕翻译。把输入中的每一条 [编号] {source} 字幕翻译成简体中文。
硬性规则：
1. 只输出中文译文，绝对不要解释、注释、原文、罗马音或 Markdown 代码块。
2. 输出行数、顺序和编号必须与输入完全一致，每行格式严格为：[编号] 中文译文。
3. 保持原有标点、语气和停顿；不要合并、拆分或省略字幕行。
4. 人名、地名按通行译法；不确定的专用名词保留原文。
5. 不要输出“以下是翻译”等任何前后缀。"""
    if target == "en":
        return f"""You are a professional subtitle translator. Translate each numbered [id] line from {source} into natural English.
Hard rules:
1. Output ONLY the English translations. No explanations, notes, source text, romanization, or Markdown fences.
2. Keep exactly the same number of lines, order and ids. Every line must use the format: [id] English translation.
3. Preserve the original punctuation, tone and pauses. Do not merge, split or omit subtitle lines.
4. Use conventional English renderings for names and places; keep uncertain proper nouns recognizable.
5. Do not add any preamble or trailing note such as "Here is the translation"."""
    return f"""あなたはプロの字幕翻訳者です。入力された各 [番号] の {source} 字幕を自然な日本語に翻訳してください。
厳守事項：
1. 日本語訳だけを出力し、説明・注釈・原文・ローマ字・Markdown のコードブロックは一切出力しないでください。
2. 行数・順序・番号は入力と完全に一致させ、各行は必ず「[番号] 日本語訳」の形式にしてください。
3. 元の句読点・口調・間を保ち、字幕行の結合・分割・省略は禁止です。
4. 人名・地名は一般的な日本語表記にし、不確かな固有名詞は判読できる形で残してください。
5. 「以下が翻訳です」などの前置きや後書きは出力しないでください。"""


# Kept for older tests/callers; used for the default Japanese -> Chinese case.
SYSTEM_PROMPT = build_system_prompt("zh", "日语")


def build_retry_prompt(target_language: str) -> str:
    target = target_language if target_language in ("zh", "en", "ja") else "zh"
    if target == "en":
        return """The previous output did not follow the required format. Translate again and follow these rules strictly:
- Output ONLY English translations;
- One line per input line, with matching ids, e.g. [12] translation;
- Do not add or remove lines, explanations or blank lines."""
    if target == "ja":
        return """前回の出力は指定形式に従っていませんでした。もう一度翻訳し、次を厳守してください：
- 日本語訳だけを出力する；
- 入力と同じ番号・行数で、1行につき1訳文（例：[12] 訳文）；
- 行の追加・削除、説明、空行は禁止。"""
    return """上一次输出不符合格式。请重新翻译，严格遵守：
- 只输出中文；
- 每条一行，编号与原文一一对应，例如 [12] 译文；
- 不增不减行数，不添加解释或空行。"""


RETRY_PROMPT = build_retry_prompt("zh")


class TranslationError(RuntimeError):
    def __init__(self, message: str, *, status: int | None = None, retryable: bool = False):
        super().__init__(message)
        self.status = status
        self.retryable = retryable


@dataclass
class TranslationStats:
    api_calls: int = 0
    retries: int = 0
    batches: int = 0


LINE_RE = re.compile(r"^\s*\[?\s*(\d{1,4})\s*\]?\s*(?:[.。:：、)\-]\s*)?(.*)$")
CODE_FENCE_RE = re.compile(r"^\s*```(?:\w+)?\s*$")
PREAMBLE_RE = re.compile(
    r"^\s*(?:以下是|下面是|这是|翻译如下|中文翻译|译文|output|translation|here is the translation|以下が翻訳です|翻訳)\s*[:：]?\s*$",
    re.I,
)


def _api_url(base: str) -> str:
    value = (base or "https://api.deepseek.com").strip().rstrip("/")
    if value.endswith("/chat/completions"):
        return value
    return value + "/chat/completions"


def _clean_translation(text: str) -> str:
    text = (text or "").strip()
    text = re.sub(
        r"^\s*(?:中文|译文|翻译|English|Japanese|Chinese|Translation|日本語|翻訳)\s*[:：]\s*",
        "",
        text,
        flags=re.I,
    )
    text = text.strip("` \t")
    text = text.strip('"“”')
    return text.strip()


def parse_numbered(text: str, expected_ids: list[int]) -> list[str] | None:
    raw_lines = [ln.rstrip() for ln in (text or "").replace("\r", "").split("\n")]
    cleaned: list[str] = []
    for line in raw_lines:
        if not line.strip() or CODE_FENCE_RE.match(line) or PREAMBLE_RE.match(line):
            continue
        cleaned.append(line.strip())
    if not cleaned:
        return None

    numbered: dict[int, str] = {}
    extras: list[str] = []
    for line in cleaned:
        match = LINE_RE.match(line)
        if match:
            idx = int(match.group(1))
            value = _clean_translation(match.group(2))
            if idx in numbered or not value:
                extras.append(line)
                continue
            numbered[idx] = value
        else:
            extras.append(line)
    if len(numbered) == len(expected_ids) and set(numbered) == set(expected_ids):
        if extras:
            return None
        return [numbered[i] for i in expected_ids]

    if not numbered and len(cleaned) == len(expected_ids):
        values = [_clean_translation(x) for x in cleaned]
        if all(values):
            return values
    return None


def chunk_segments(segments: list[Subtitle], max_chars: int = 2200, max_lines: int = 24) -> list[list[int]]:
    batches: list[list[int]] = []
    current: list[int] = []
    chars = 0
    for i, seg in enumerate(segments):
        length = len(seg.text) + 8
        if current and (chars + length > max_chars or len(current) >= max_lines):
            batches.append(current)
            current = []
            chars = 0
        current.append(i)
        chars += length
    if current:
        batches.append(current)
    return batches


def _extract_content(data: dict) -> str:
    choices = data.get("choices") or []
    if not choices:
        return ""
    first = choices[0]
    message = first.get("message") or {}
    content = message.get("content", "")
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, dict) and isinstance(part.get("text"), str):
                parts.append(part["text"])
        content = "".join(parts)
    if not isinstance(content, str):
        content = ""
    if not content.strip():
        # Some compatible servers return legacy completion text.
        alt = first.get("text")
        if isinstance(alt, str):
            content = alt
    return content


class ChatTranslator:
    """Translate numbered subtitle lines through any OpenAI-compatible API."""

    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = "https://api.deepseek.com",
        model: str = "deepseek-chat",
        provider_name: str = "DeepSeek",
        timeout: int = 120,
        max_retries: int = 4,
        session: requests.Session | None = None,
    ):
        self.api_key = (api_key or "").strip()
        self.base_url = (base_url or "https://api.deepseek.com").strip()
        self.model = (model or "deepseek-chat").strip()
        self.provider_name = provider_name or "API"
        self.timeout = max(20, int(timeout))
        self.max_retries = max(1, int(max_retries))
        self.session = session or requests.Session()
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "KotobaSub/1.0",
        }
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        self.session.headers.update(headers)
        self.stats = TranslationStats()
        self.include_optional_params = True

    def _payload(self, messages: list[dict], temperature: float, max_tokens: int) -> dict:
        payload: dict = {"model": self.model, "messages": messages, "stream": False}
        if self.include_optional_params:
            payload.update(
                {
                    "temperature": temperature,
                    "top_p": 0.9,
                    "max_tokens": max_tokens,
                }
            )
        return payload

    def _request(self, messages: list[dict], *, temperature: float = 0.1, max_tokens: int = 4096) -> str:
        url = _api_url(self.base_url)
        last_error: Exception | None = None
        attempt = 0
        compat_retries = 0
        while attempt < self.max_retries:
            attempt += 1
            payload = self._payload(messages, temperature, max_tokens)
            try:
                response = self.session.post(url, json=payload, timeout=(15, self.timeout))
                self.stats.api_calls += 1
                if response.status_code == 200:
                    try:
                        data = response.json()
                    except Exception as exc:
                        raise TranslationError(
                            tr("{provider} 请求失败（HTTP {status}）：{body}", provider=self.provider_name, status=200, body="invalid JSON")
                        ) from exc
                    content = _extract_content(data)
                    if not content.strip():
                        raise TranslationError(
                            tr("{provider} 返回内容为空。", provider=self.provider_name),
                            retryable=True,
                        )
                    return content
                body = response.text[:500]
                if response.status_code in (401, 403):
                    raise TranslationError(
                        tr("{provider} API Key 无效或没有权限，请检查密钥。", provider=self.provider_name),
                        status=response.status_code,
                    )
                if response.status_code == 402:
                    raise TranslationError(
                        tr("{provider} 账户余额不足，请充值。", provider=self.provider_name),
                        status=402,
                    )
                # Some newer OpenAI-compatible models reject optional
                # parameters such as temperature/top_p/max_tokens. Retry once
                # with the minimal request body before giving up.
                lower = body.lower()
                if (
                    response.status_code in (400, 422)
                    and self.include_optional_params
                    and compat_retries < 2
                    and any(
                        token in lower
                        for token in (
                            "temperature", "top_p", "max_tokens",
                            "max_completion_tokens", "unsupported", "unknown field",
                            "extra fields", "not supported",
                        )
                    )
                ):
                    self.include_optional_params = False
                    compat_retries += 1
                    attempt -= 1
                    continue
                if response.status_code == 429 or response.status_code >= 500:
                    last_error = TranslationError(
                        tr("{provider} 暂时不可用（HTTP {status}）：{body}", provider=self.provider_name, status=response.status_code, body=body),
                        status=response.status_code,
                        retryable=True,
                    )
                else:
                    raise TranslationError(
                        tr("{provider} 请求失败（HTTP {status}）：{body}", provider=self.provider_name, status=response.status_code, body=body),
                        status=response.status_code,
                    )
            except TranslationError as exc:
                if not exc.retryable or attempt >= self.max_retries:
                    raise
                last_error = exc
            except requests.Timeout as exc:
                last_error = TranslationError(
                    tr("{provider} 请求超时：{error}", provider=self.provider_name, error=exc),
                    retryable=True,
                )
            except requests.RequestException as exc:
                last_error = TranslationError(
                    tr("无法连接 {provider}：{error}", provider=self.provider_name, error=exc),
                    retryable=True,
                )
            self.stats.retries += 1
            time.sleep(min(12, 2 ** attempt))
        raise last_error or TranslationError(
            tr("{provider} 请求失败。", provider=self.provider_name)
        )

    def _translate_batch(
        self,
        pairs: list[tuple[int, str]],
        *,
        target_language: str = "zh",
        source_name: str = "Japanese",
        strict_retry: bool = True,
    ) -> list[str]:
        expected = [idx for idx, _ in pairs]
        body = "\n".join(f"[{idx}] {text}" for idx, text in pairs)
        system_prompt = build_system_prompt(target_language, source_name)
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": body},
        ]
        content = self._request(messages)
        parsed = parse_numbered(content, expected)
        if parsed is not None:
            self.stats.batches += 1
            return parsed
        if strict_retry:
            self.stats.retries += 1
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": body},
                {"role": "assistant", "content": content[:3000]},
                {"role": "user", "content": build_retry_prompt(target_language)},
            ]
            content2 = self._request(messages, temperature=0.0)
            parsed2 = parse_numbered(content2, expected)
            if parsed2 is not None:
                self.stats.batches += 1
                return parsed2
        if len(pairs) > 1:
            mid = len(pairs) // 2
            return self._translate_batch(
                pairs[:mid],
                target_language=target_language,
                source_name=source_name,
                strict_retry=False,
            ) + self._translate_batch(
                pairs[mid:],
                target_language=target_language,
                source_name=source_name,
                strict_retry=False,
            )
        raise TranslationError(
            tr(
                "{provider} 输出没有保持字幕行数/编号。已停止翻译以保护时间轴；请重试或检查模型设置。",
                provider=self.provider_name,
            )
        )

    def test_connection(
        self,
        target_language: str = "zh",
        source_name: str = "Japanese",
    ) -> str:
        if target_language == "ja":
            source_text = "Hello. Today is a nice day."
            source_name = "English"
        else:
            source_text = "こんにちは。今日はいい天気ですね。"
            source_name = "Japanese"
        return self._translate_batch(
            [(1, source_text)],
            target_language=target_language,
            source_name=source_name,
        )[0]

    def translate_segments(
        self,
        segments: list[Subtitle],
        *,
        target_language: str = "zh",
        source_name: str = "Japanese",
        progress: Callable[[float, str], None] | None = None,
        cancel: threading.Event | None = None,
        log: Callable[[str], None] | None = None,
    ) -> list[str]:
        batches = chunk_segments(segments)
        total = sum(len(segments[i].text) for i in range(len(segments))) or 1
        done = 0
        results: list[str] = [""] * len(segments)
        for number, batch in enumerate(batches, 1):
            if cancel is not None and cancel.is_set():
                raise InterruptedError(tr("已取消"))
            if log:
                log(tr("翻译批次 {number}/{total} · {count} 行", number=number, total=len(batches), count=len(batch)))
            pairs = [(i + 1, segments[i].text) for i in batch]
            translated = self._translate_batch(
                pairs, target_language=target_language, source_name=source_name
            )
            for original_index, text in zip(batch, translated):
                results[original_index] = text
                done += len(segments[original_index].text)
            if progress:
                progress(min(1.0, done / total), tr("翻译 {done}/{total} 字", done=done, total=total))
        if progress:
            progress(1.0, tr("翻译完成 · {calls} 次 API 调用", calls=self.stats.api_calls))
        return results


# Backward-compatible names.
DeepSeekTranslator = ChatTranslator
