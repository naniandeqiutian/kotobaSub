from __future__ import annotations

from pathlib import Path

import pytest

from app.i18n import EN, SUPPORTED_LANGUAGES, get_language, set_language, tr
from app.languages import (
    TARGET_LANGUAGES,
    is_valid_language_code,
    normalize_language_code,
    suffix_for_language,
    target_display_name,
)


def test_catalog_has_both_languages():
    assert SUPPORTED_LANGUAGES == ("zh_CN", "en_US")
    assert len(EN) > 100
    assert all(isinstance(k, str) and k for k in EN)
    assert all(isinstance(v, str) and v for v in EN.values())


def test_switch_language_roundtrip():
    old = get_language()
    try:
        assert set_language("en_US") == "en_US"
        assert tr("开始生成字幕") == "Start generating subtitles"
        assert tr("已就绪 · {size}", size="2.9GB") == "Ready · 2.9GB"
        assert set_language("zh_CN") == "zh_CN"
        assert tr("开始生成字幕") == "开始生成字幕"
        # Unknown key/string falls back to the source text.
        assert set_language("en_US") == "en_US"
        assert tr("未收录的测试文案") == "未收录的测试文案"
    finally:
        set_language(old)


def test_language_codes_and_targets():
    assert TARGET_LANGUAGES == ("zh", "en", "ja")
    assert is_valid_language_code("ja")
    assert is_valid_language_code("auto")
    assert is_valid_language_code("fr")
    assert not is_valid_language_code("xx-invalid")
    assert normalize_language_code("") == "auto"
    assert suffix_for_language("ja") == "ja"
    assert target_display_name("zh", "en_US") == "Chinese (Simplified)"
    assert target_display_name("ja", "zh_CN") == "日本語"
