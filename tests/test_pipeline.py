from __future__ import annotations

from pathlib import Path

from app.models import ModelEntry
from app.pipeline import (
    PipelineResult,
    _asr_cache_key,
    _source_resolution,
    _validate_targets,
)


def test_validate_targets():
    assert _validate_targets(["zh", "en", "ja"]) == ["zh", "en"]
    assert _validate_targets(["zh", "zh", "xx"]) == ["zh"]
    assert _validate_targets([]) == []


def test_source_resolution_builtin():
    entry = ModelEntry(id="kotoba-v2.1", kind="builtin", language_code="ja", display_name="日语")
    assert _source_resolution(entry, {}) == ("ja", "Japanese")


def test_source_resolution_custom_auto_uses_detected():
    entry = ModelEntry(
        id="custom:abcd",
        kind="custom",
        language_code="auto",
        display_name="My Language",
        custom_name="My Language",
    )
    code, name = _source_resolution(entry, {"detected_language": "fr"})
    assert code == "fr"
    assert name == "My Language"
    code, name = _source_resolution(entry, {})
    assert code == "auto"
    assert name == "My Language"


def test_cache_key_depends_on_model_and_language(tmp_path):
    model_a = tmp_path / "a"
    model_b = tmp_path / "b"
    for d, size in ((model_a, 10), (model_b, 20)):
        d.mkdir()
        (d / "model.bin").write_bytes(b"\0" * size)
    ja = ModelEntry("kotoba-v2.1", "builtin", "ja", "日语", directory=model_a)
    en = ModelEntry("large-v2", "builtin", "en", "英语", directory=model_b)
    k1 = _asr_cache_key("video", ja)
    k2 = _asr_cache_key("video", en)
    assert k1 != k2
    assert k1 == _asr_cache_key("video", ja)


def test_result_legacy_aliases(tmp_path):
    r = PipelineResult(
        ok=True,
        output_dir=tmp_path,
        video=tmp_path / "v.mp4",
        source_srt=tmp_path / "v.ja.srt",
        target_srts={"zh": tmp_path / "v.zh.srt", "en": tmp_path / "v.en.srt"},
        mixed_srt=tmp_path / "v.srt",
        source_language="ja",
    )
    assert r.ja_srt == tmp_path / "v.ja.srt"
    assert r.zh_srt == tmp_path / "v.zh.srt"
    assert r.bilingual_srt == tmp_path / "v.srt"
