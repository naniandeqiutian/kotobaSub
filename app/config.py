"""Windows DPAPI-backed secret storage and JSON settings."""
from __future__ import annotations

import base64
import ctypes
import json
import os
import sys
from ctypes import wintypes
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .paths import config_path, ensure_dirs
from .provider_presets import (
    DEFAULT_PROVIDER_ID,
    PROVIDER_PRESETS,
    default_provider_profiles,
    merged_provider_profiles,
)

CRYPTPROTECT_UI_FORBIDDEN = 0x1


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _blob(data: bytes) -> tuple[_DATA_BLOB, ctypes.Array]:
    buf = ctypes.create_string_buffer(data, len(data))
    return _DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf


def dpapi_encrypt(text: str) -> str:
    if sys.platform != "win32":
        return "plain:" + base64.b64encode(text.encode("utf-8")).decode("ascii")
    data_in, _keep = _blob(text.encode("utf-8"))
    data_out = _DATA_BLOB()
    ok = ctypes.windll.crypt32.CryptProtectData(
        ctypes.byref(data_in),
        "KotobaSub API key",
        None,
        None,
        None,
        CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(data_out),
    )
    if not ok:
        raise ctypes.WinError()
    try:
        raw = ctypes.string_at(data_out.pbData, data_out.cbData)
        return "dpapi:" + base64.b64encode(raw).decode("ascii")
    finally:
        ctypes.windll.kernel32.LocalFree(data_out.pbData)


def dpapi_decrypt(token: str) -> str:
    if not token:
        return ""
    if token.startswith("plain:"):
        return base64.b64decode(token[6:]).decode("utf-8")
    if not token.startswith("dpapi:"):
        return token
    raw = base64.b64decode(token[6:])
    data_in, _keep = _blob(raw)
    data_out = _DATA_BLOB()
    ok = ctypes.windll.crypt32.CryptUnprotectData(
        ctypes.byref(data_in),
        None,
        None,
        None,
        None,
        CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(data_out),
    )
    if not ok:
        raise ctypes.WinError()
    try:
        return ctypes.string_at(data_out.pbData, data_out.cbData).decode("utf-8")
    finally:
        ctypes.windll.kernel32.LocalFree(data_out.pbData)


@dataclass
class Settings:
    # UI language: empty means "follow Windows" on a brand-new install.
    ui_language: str = ""
    # Selected model entry: built-in ("kotoba-v2.1", "large-v2") or custom:<id>.
    model: str = "kotoba-v2.1"
    fallback_model: str = "large-v2"
    compute_preset: str = "safe"
    compute_type: str = "int8_float16"
    batch_size: int = 4
    beam_size: int = 5
    chunk_seconds: int = 480
    vad_filter: bool = True
    translate: bool = True
    translation_targets: list[str] = field(default_factory=lambda: ["zh"])
    translation_provider: str = DEFAULT_PROVIDER_ID
    providers: dict = field(default_factory=default_provider_profiles)
    # Legacy DeepSeek fields, kept for migration and older CLI flags.
    api_base_url: str = "https://api.deepseek.com"
    api_model: str = "deepseek-chat"
    output_dir: str = ""
    last_video_dir: str = ""
    api_key_encrypted: str = ""
    model_endpoint: str = "https://hf-mirror.com"
    max_line_chars: int = 34
    use_cache: bool = True
    extra: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.providers = merged_provider_profiles(self.providers)
        if self.translation_provider not in PROVIDER_PRESETS:
            self.translation_provider = DEFAULT_PROVIDER_ID
        if not isinstance(self.translation_targets, list):
            self.translation_targets = ["zh"]
        self.translation_targets = [
            t for t in self.translation_targets if t in ("zh", "en", "ja")
        ][:2]
        if not self.translation_targets:
            self.translation_targets = ["zh"]

    @classmethod
    def load(cls, path: Path | None = None) -> "Settings":
        p = path or config_path()
        if not p.exists():
            return cls()
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return cls()
        if not isinstance(raw, dict):
            return cls()
        # Existing users keep the Chinese UI until they switch manually.
        raw.setdefault("ui_language", "zh_CN")
        if not raw.get("providers"):
            profiles = default_provider_profiles()
            preset = PROVIDER_PRESETS[DEFAULT_PROVIDER_ID]
            legacy_key = str(raw.get("api_key_encrypted", "") or "")
            legacy_base = str(raw.get("api_base_url", "") or "").strip()
            legacy_model = str(raw.get("api_model", "") or "").strip()
            profiles[DEFAULT_PROVIDER_ID]["api_key_encrypted"] = legacy_key
            if legacy_base:
                profiles[DEFAULT_PROVIDER_ID]["base_url"] = legacy_base
            if legacy_model:
                profiles[DEFAULT_PROVIDER_ID]["model"] = legacy_model
            provider_id = DEFAULT_PROVIDER_ID
            non_default = (
                legacy_base and legacy_base.rstrip("/") != preset["base_url"].rstrip("/")
            ) or (legacy_model and legacy_model != preset["model"])
            if non_default:
                profiles["custom"].update(
                    {
                        "base_url": legacy_base or preset["base_url"],
                        "model": legacy_model or preset["model"],
                        "api_key_encrypted": legacy_key,
                    }
                )
                provider_id = "custom"
            raw["providers"] = profiles
            raw["translation_provider"] = provider_id
        raw.setdefault("translation_provider", DEFAULT_PROVIDER_ID)
        raw.setdefault("translation_targets", ["zh"])
        raw.setdefault("model", "kotoba-v2.1")
        raw.setdefault("fallback_model", "large-v2")
        known = {f for f in cls.__dataclass_fields__}
        try:
            return cls(**{k: v for k, v in raw.items() if k in known})
        except Exception:
            return cls()

    def save(self, path: Path | None = None) -> None:
        p = path or config_path()
        ensure_dirs()
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, p)

    def set_api_key(self, key: str) -> None:
        """Backward-compatible helper: set the key of the active provider."""
        from .providers import set_provider_key

        set_provider_key(self, self.translation_provider, key)
        if self.translation_provider == DEFAULT_PROVIDER_ID:
            self.api_key_encrypted = dpapi_encrypt(key.strip()) if key.strip() else ""

    def get_api_key(self) -> str:
        """Backward-compatible helper: key of the active provider (or env)."""
        try:
            from .providers import get_provider_key

            key = get_provider_key(self)
            if key:
                return key
        except Exception:
            pass
        if self.api_key_encrypted:
            try:
                return dpapi_decrypt(self.api_key_encrypted)
            except Exception:
                return ""
        return os.environ.get("DEEPSEEK_API_KEY", "").strip()


PRESETS = {
    "safe": {
        "label": "8GB 显存安全（推荐）",
        "detail": "int8_float16 · batch 4",
        "compute_type": "int8_float16",
        "batch_size": 4,
    },
    "quality": {
        "label": "质量优先",
        "detail": "float16 · batch 2",
        "compute_type": "float16",
        "batch_size": 2,
    },
    "lean": {
        "label": "长时间视频 · 最稳",
        "detail": "int8_float16 · batch 1",
        "compute_type": "int8_float16",
        "batch_size": 1,
    },
}
