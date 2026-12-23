from __future__ import annotations

import json

from app.config import Settings, dpapi_encrypt
from app.providers import (
    fetch_models,
    get_provider_key,
    provider_label,
    resolve_provider,
    set_provider_key,
)
from app.provider_presets import PROVIDER_PRESETS


def test_settings_roundtrip(tmp_path):
    path = tmp_path / "config.json"
    s = Settings()
    s.api_model = "deepseek-chat"
    s.set_api_key("sk-abc")
    s.save(path)
    loaded = Settings.load(path)
    assert loaded.api_model == "deepseek-chat"
    assert loaded.get_api_key() == "sk-abc"
    assert "sk-abc" not in path.read_text(encoding="utf-8")


def test_provider_keys_are_separate(tmp_path):
    s = Settings()
    set_provider_key(s, "deepseek", "sk-deep")
    set_provider_key(s, "openai", "sk-open")
    assert get_provider_key(s, "deepseek") == "sk-deep"
    assert get_provider_key(s, "openai") == "sk-open"
    path = tmp_path / "config.json"
    s.save(path)
    loaded = Settings.load(path)
    assert get_provider_key(loaded, "deepseek") == "sk-deep"
    assert get_provider_key(loaded, "openai") == "sk-open"
    assert "sk-open" not in path.read_text(encoding="utf-8")


def test_default_provider_catalog():
    s = Settings()
    assert s.translation_provider == "deepseek"
    assert set(s.providers) == set(PROVIDER_PRESETS)
    for name in ("deepseek", "openai", "openrouter", "moonshot", "siliconflow", "zhipu", "groq", "xai", "ollama", "lmstudio", "custom"):
        assert name in s.providers
    cfg = resolve_provider(s, provider_id="deepseek")
    assert cfg.base_url == "https://api.deepseek.com"
    assert cfg.model == "deepseek-chat"
    assert cfg.requires_key is True


def test_custom_provider_without_key():
    s = Settings()
    s.providers["custom"].update({"base_url": "http://127.0.0.1:9999/v1", "model": "my-model"})
    cfg = resolve_provider(s, provider_id="custom", api_key_override="")
    assert cfg.base_url == "http://127.0.0.1:9999/v1"
    assert cfg.model == "my-model"
    assert cfg.api_key == ""


def test_legacy_custom_base_is_migrated(tmp_path):
    path = tmp_path / "config.json"
    legacy = {
        "model": "kotoba-v2.1",
        "api_base_url": "http://127.0.0.1:8765",
        "api_model": "mock-model",
        "api_key_encrypted": dpapi_encrypt("sk-legacy"),
    }
    path.write_text(json.dumps(legacy), encoding="utf-8")
    loaded = Settings.load(path)
    assert loaded.translation_provider == "custom"
    assert loaded.ui_language == "zh_CN"
    assert loaded.translation_targets == ["zh"]
    cfg = resolve_provider(loaded)
    assert cfg.name == provider_label("custom")
    assert cfg.base_url == "http://127.0.0.1:8765"
    assert cfg.model == "mock-model"
    assert cfg.api_key == "sk-legacy"


def test_fetch_models_parses_openai_shape(monkeypatch):
    class Resp:
        status_code = 200
        text = ""

        def json(self):
            return {"object": "list", "data": [{"id": "model-b"}, {"id": "model-a"}]}

    monkeypatch.setattr("app.providers.requests.get", lambda *a, **k: Resp())
    assert fetch_models("https://example.com/v1", "sk-x") == ["model-a", "model-b"]
