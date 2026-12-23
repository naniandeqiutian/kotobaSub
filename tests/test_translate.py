from __future__ import annotations

from app.subtitles import Subtitle
from app.translate import (
    DeepSeekTranslator,
    TranslationError,
    chunk_segments,
    parse_numbered,
)


class FakeResponse:
    def __init__(self, content: str, status: int = 200):
        self.status_code = status
        self._content = content
        self.text = content

    def json(self):
        return {
            "choices": [
                {"message": {"role": "assistant", "content": self._content}}
            ]
        }


class FakeSession:
    def __init__(self, contents):
        self.contents = list(contents)
        self.headers = {}
        self.calls = 0
        self.payloads = []

    def post(self, url, json=None, timeout=None):
        self.calls += 1
        self.payloads.append(json)
        content = self.contents.pop(0)
        return FakeResponse(content)


def test_parse_numbered_exact():
    assert parse_numbered("[1] 你好。\n[2] 天气很好。", [1, 2]) == ["你好。", "天气很好。"]


def test_parse_numbered_without_ids():
    text = "你好。" + chr(10) + "天气很好。"
    assert parse_numbered(text, [1, 2]) == ["你好。", "天气很好。"]


def test_parse_numbered_rejects_extra_note():
    assert parse_numbered("[1] 你好。\n[2] 天气很好。\n以上。", [1, 2]) is None


def test_parse_numbered_chinese_colon():
    assert parse_numbered("[1]：你好。", [1]) == ["你好。"]


def test_parse_numbered_english_and_japanese():
    assert parse_numbered("[1] Hello.\n[2] Good morning.", [1, 2]) == ["Hello.", "Good morning."]
    assert parse_numbered("[1] こんにちは。\n[2] おはよう。", [1, 2]) == ["こんにちは。", "おはよう。"]


def test_batch_boundaries():
    segs = [Subtitle(i, i + 1, "あ" * 50) for i in range(20)]
    batches = chunk_segments(segs, max_chars=200, max_lines=24)
    assert len(batches) > 1
    assert sorted(i for batch in batches for i in batch) == list(range(20))


def test_translator_uses_strict_prompt():
    session = FakeSession(["[1] 你好。"])
    translator = DeepSeekTranslator("test-key", session=session)
    out = translator.translate_segments([Subtitle(0, 1, "こんにちは。")])
    assert out == ["你好。"]
    system = session.payloads[0]["messages"][0]["content"]
    assert "只输出中文译文" in system
    assert "行数" in system


def test_retry_on_bad_shape():
    session = FakeSession(["[1] 你好。\n说明：这是解释", "[1] 你好。"])
    translator = DeepSeekTranslator("test-key", session=session)
    out = translator.translate_segments([Subtitle(0, 1, "こんにちは。")])
    assert out == ["你好。"]
    assert session.calls == 2


def test_empty_key_allowed_for_local_providers():
    # Local/self-hosted OpenAI-compatible servers often have no API key.
    translator = DeepSeekTranslator("", provider_name="Ollama (local)")
    assert translator.api_key == ""
    assert "Authorization" not in translator.session.headers


def test_english_target_prompt_and_output():
    session = FakeSession(["[1] Hello."])
    translator = DeepSeekTranslator("test-key", session=session)
    out = translator.translate_segments(
        [Subtitle(0, 1, "こんにちは。")],
        target_language="en",
        source_name="Japanese",
    )
    assert out == ["Hello."]
    system = session.payloads[0]["messages"][0]["content"]
    assert "into natural English" in system
    assert "ONLY the English translations" in system


def test_japanese_target_prompt():
    session = FakeSession(["[1] こんにちは。"])
    translator = DeepSeekTranslator("test-key", session=session)
    out = translator.translate_segments(
        [Subtitle(0, 1, "Hello.")],
        target_language="ja",
        source_name="English",
    )
    assert out == ["こんにちは。"]
    system = session.payloads[0]["messages"][0]["content"]
    assert "日本語訳だけ" in system
    assert "日本語" in system


def test_optional_parameter_fallback():
    class CompatResponse(FakeResponse):
        def __init__(self, content, status=200):
            super().__init__(content, status)
            if status != 200:
                self.text = content

    class CompatSession(FakeSession):
        def post(self, url, json=None, timeout=None):
            self.calls += 1
            self.payloads.append(json)
            if self.calls == 1:
                return CompatResponse("Unsupported parameter: temperature", 400)
            return CompatResponse("[1] 你好。", 200)

    session = CompatSession([])
    translator = DeepSeekTranslator("test-key", session=session)
    assert translator.translate_segments([Subtitle(0, 1, "こんにちは。")]) == ["你好。"]
    assert session.calls == 2
    assert "temperature" in session.payloads[0]
    assert "temperature" not in session.payloads[1]
