"""Translation provider profile handling and OpenAI-compatible helpers."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

import requests

from .config import dpapi_decrypt, dpapi_encrypt
from .i18n import tr
from .provider_presets import (
    DEFAULT_PROVIDER_ID,
    PROVIDER_PRESETS,
    merged_provider_profiles,
)

if TYPE_CHECKING:  # pragma: no cover
    from .config import Settings


class ProviderError(RuntimeError):
    pass


@dataclass
class ProviderConfig:
    provider_id: str
    name: str
    base_url: str
    model: str
    api_key: str
    requires_key: bool


def provider_label(provider_id: str) -> str:
    preset = PROVIDER_PRESETS.get(provider_id, PROVIDER_PRESETS[DEFAULT_PROVIDER_ID])
    if preset.get("custom_label") and preset.get("label_key"):
        return tr(preset["label_key"])
    return preset["name"]


def provider_ids() -> list[str]:
    return list(PROVIDER_PRESETS.keys())


def ensure_profiles(settings: "Settings") -> dict[str, dict]:
    merged = merged_provider_profiles(getattr(settings, "providers", None))
    settings.providers = merged
    if settings.translation_provider not in PROVIDER_PRESETS:
        settings.translation_provider = DEFAULT_PROVIDER_ID
    return merged


def get_profile(settings: "Settings", provider_id: str | None = None) -> dict:
    profiles = ensure_profiles(settings)
    pid = provider_id if provider_id in PROVIDER_PRESETS else settings.translation_provider
    if pid not in profiles:
        pid = DEFAULT_PROVIDER_ID
    return profiles[pid]


def get_provider_key(settings: "Settings", provider_id: str | None = None) -> str:
    pid = provider_id if provider_id in PROVIDER_PRESETS else settings.translation_provider
    profile = get_profile(settings, pid)
    token = profile.get("api_key_encrypted", "")
    if token:
        try:
            return dpapi_decrypt(token)
        except Exception:
            return ""
    env_name = PROVIDER_PRESETS.get(pid, {}).get("env", "")
    if env_name:
        return os.environ.get(env_name, "").strip()
    return ""


def set_provider_key(settings: "Settings", provider_id: str, api_key: str) -> None:
    profiles = ensure_profiles(settings)
    if provider_id not in profiles:
        raise ProviderError(f"Unknown provider: {provider_id}")
    profiles[provider_id]["api_key_encrypted"] = (
        dpapi_encrypt(api_key.strip()) if api_key.strip() else ""
    )


def resolve_provider(
    settings: "Settings",
    *,
    provider_id: str | None = None,
    api_key_override: str = "",
    base_url_override: str = "",
    model_override: str = "",
) -> ProviderConfig:
    pid = provider_id if provider_id in PROVIDER_PRESETS else settings.translation_provider
    if pid not in PROVIDER_PRESETS:
        pid = DEFAULT_PROVIDER_ID
    preset = PROVIDER_PRESETS[pid]
    profile = get_profile(settings, pid)
    base_url = (base_url_override or profile.get("base_url") or preset["base_url"]).strip()
    model = (model_override or profile.get("model") or preset["model"]).strip()
    api_key = (api_key_override or get_provider_key(settings, pid)).strip()
    if not base_url:
        raise ProviderError(tr("请填写 Base URL 和模型名。"))
    if not model:
        raise ProviderError(tr("请填写 Base URL 和模型名。"))
    return ProviderConfig(
        provider_id=pid,
        name=provider_label(pid),
        base_url=base_url.rstrip("/"),
        model=model,
        api_key=api_key,
        requires_key=bool(preset.get("requires_key", False)),
    )


def api_root(base_url: str) -> str:
    value = (base_url or "").strip().rstrip("/")
    if value.endswith("/chat/completions"):
        value = value[: -len("/chat/completions")]
    return value


def chat_completions_url(base_url: str) -> str:
    value = (base_url or "").strip().rstrip("/")
    if value.endswith("/chat/completions"):
        return value
    return value + "/chat/completions"


def models_url(base_url: str) -> str:
    return api_root(base_url) + "/models"


def fetch_models(base_url: str, api_key: str = "", timeout: int = 30) -> list[str]:
    base = (base_url or "").strip()
    if not re.match(r"^https?://", base, re.I):
        raise ProviderError(tr("Base URL 必须以 http:// 或 https:// 开头。"))
    headers = {"Accept": "application/json", "User-Agent": "KotobaSub/1.0"}
    if api_key.strip():
        headers["Authorization"] = f"Bearer {api_key.strip()}"
    try:
        response = requests.get(models_url(base), headers=headers, timeout=(10, timeout))
    except requests.RequestException as exc:
        raise ProviderError(tr("获取模型列表失败：{error}", error=exc)) from exc
    if response.status_code != 200:
        raise ProviderError(tr("获取模型列表失败：HTTP {status} {body}", status=response.status_code, body=response.text[:300]))
    try:
        data = response.json()
    except Exception as exc:
        raise ProviderError(tr("获取模型列表失败：返回的不是 JSON。")) from exc
    items = data.get("data") if isinstance(data, dict) else data
    if items is None and isinstance(data, dict):
        items = data.get("models")
    models: list[str] = []
    for item in items or []:
        if isinstance(item, str):
            models.append(item)
        elif isinstance(item, dict):
            name = item.get("id") or item.get("name") or item.get("model")
            if name:
                models.append(str(name))
    return sorted(set(models), key=str.lower)
