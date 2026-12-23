"""Built-in translation provider presets (OpenAI-compatible chat APIs)."""
from __future__ import annotations

from copy import deepcopy

# Names/URLs are intentionally editable in the UI.  Presets only fill sensible
# defaults; users may point them at a proxy or a self-hosted compatible server.
PROVIDER_PRESETS: dict[str, dict] = {
    "deepseek": {
        "name": "DeepSeek",
        "base_url": "https://api.deepseek.com",
        "model": "deepseek-chat",
        "requires_key": True,
        "env": "DEEPSEEK_API_KEY",
        "custom_label": False,
    },
    "openai": {
        "name": "OpenAI",
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
        "requires_key": True,
        "env": "OPENAI_API_KEY",
        "custom_label": False,
    },
    "openrouter": {
        "name": "OpenRouter",
        "base_url": "https://openrouter.ai/api/v1",
        "model": "openai/gpt-4o-mini",
        "requires_key": True,
        "env": "OPENROUTER_API_KEY",
        "custom_label": False,
    },
    "siliconflow": {
        "name": "SiliconFlow",
        "base_url": "https://api.siliconflow.cn/v1",
        "model": "",
        "requires_key": True,
        "env": "SILICONFLOW_API_KEY",
        "custom_label": False,
    },
    "moonshot": {
        "name": "Moonshot (Kimi)",
        "base_url": "https://api.moonshot.cn/v1",
        "model": "",
        "requires_key": True,
        "env": "MOONSHOT_API_KEY",
        "custom_label": False,
    },
    "zhipu": {
        "name": "Zhipu GLM",
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "model": "",
        "requires_key": True,
        "env": "ZHIPUAI_API_KEY",
        "custom_label": False,
    },
    "groq": {
        "name": "Groq",
        "base_url": "https://api.groq.com/openai/v1",
        "model": "",
        "requires_key": True,
        "env": "GROQ_API_KEY",
        "custom_label": False,
    },
    "xai": {
        "name": "xAI Grok",
        "base_url": "https://api.x.ai/v1",
        "model": "",
        "requires_key": True,
        "env": "XAI_API_KEY",
        "custom_label": False,
    },
    "ollama": {
        "name": "Ollama (local)",
        "base_url": "http://localhost:11434/v1",
        "model": "",
        "requires_key": False,
        "env": "",
        "custom_label": True,
        "label_key": "Ollama（本地）",
    },
    "lmstudio": {
        "name": "LM Studio (local)",
        "base_url": "http://localhost:1234/v1",
        "model": "",
        "requires_key": False,
        "env": "",
        "custom_label": True,
        "label_key": "LM Studio（本地）",
    },
    "custom": {
        "name": "Custom (OpenAI-compatible)",
        "base_url": "",
        "model": "",
        "requires_key": False,
        "env": "",
        "custom_label": True,
        "label_key": "自定义（OpenAI 兼容）",
    },
}

DEFAULT_PROVIDER_ID = "deepseek"


def default_provider_profiles() -> dict[str, dict]:
    profiles: dict[str, dict] = {}
    for key, preset in PROVIDER_PRESETS.items():
        profiles[key] = {
            "base_url": preset["base_url"],
            "model": preset["model"],
            "api_key_encrypted": "",
        }
    return profiles


def merged_provider_profiles(raw: dict | None) -> dict[str, dict]:
    profiles = default_provider_profiles()
    for key, value in (raw or {}).items():
        if key not in profiles or not isinstance(value, dict):
            continue
        for field in ("base_url", "model", "api_key_encrypted"):
            if field in value and isinstance(value[field], str):
                profiles[key][field] = value[field]
    return profiles


def provider_profile_copy(profiles: dict[str, dict]) -> dict[str, dict]:
    return deepcopy(profiles)
