"""Self-test used by both the source build and the packaged executable."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import traceback
from pathlib import Path

from . import __version__
from .asr import cleanup_text
from .audio import ffmpeg_version, probe_duration
from .i18n import EN, SUPPORTED_LANGUAGES
from .models import MODELS, all_entries, is_complete, model_dir
from .paths import find_ffmpeg, find_ffprobe
from .provider_presets import PROVIDER_PRESETS, default_provider_profiles
from .system import configure_cuda_dlls, environment_summary


def run_self_test(
    report_path: Path | None = None,
    *,
    require_gpu: bool = False,
    smoke_audio: Path | None = None,
) -> dict:
    report: dict = {
        "app": "KotobaSub",
        "version": __version__,
        "ok": False,
        "checks": {},
        "errors": [],
    }
    checks = report["checks"]
    try:
        env = environment_summary()
        checks["environment"] = env
        ffmpeg = find_ffmpeg()
        ffprobe = find_ffprobe()
        checks["ffmpeg"] = str(ffmpeg) if ffmpeg else None
        checks["ffprobe"] = str(ffprobe) if ffprobe else None
        if not ffmpeg:
            report["errors"].append("ffmpeg not found")
        else:
            checks["ffmpeg_version"] = ffmpeg_version(ffmpeg)
        if not ffprobe:
            report["errors"].append("ffprobe not found")

        configure_cuda_dlls()
        import ctranslate2
        import faster_whisper

        checks["ctranslate2"] = getattr(ctranslate2, "__version__", "?")
        checks["faster_whisper"] = getattr(faster_whisper, "__version__", "?")
        try:
            from janome.tokenizer import Tokenizer

            checks["janome_tokens"] = [
                token.surface for token in Tokenizer().tokenize("パック牛乳である")
            ]
        except Exception as exc:
            checks["janome_error"] = f"{type(exc).__name__}: {exc}"
        checks["cuda_device_count"] = int(ctranslate2.get_cuda_device_count())
        if require_gpu and checks["cuda_device_count"] <= 0:
            report["errors"].append("no CUDA device visible to CTranslate2")

        checks["models"] = {}
        for key, spec in MODELS.items():
            d = model_dir(spec)
            checks["models"][key] = {
                "path": str(d),
                "complete": is_complete(spec, d),
                "model_bin_size": (d / "model.bin").stat().st_size if (d / "model.bin").exists() else 0,
            }
        if not checks["models"]["kotoba-v2.1"]["complete"]:
            report["errors"].append("Kotoba-Whisper v2.1 model is not complete")
        checks["model_entries"] = [
            {
                "id": entry.id,
                "kind": entry.kind,
                "language_code": entry.language_code,
                "complete": entry.is_complete,
                "path": str(entry.directory or ""),
            }
            for entry in all_entries()
        ]
        checks["ui_languages"] = list(SUPPORTED_LANGUAGES)
        checks["i18n_english_keys"] = len(EN)
        checks["translation_providers"] = list(PROVIDER_PRESETS.keys())
        checks["provider_profiles_ok"] = set(default_provider_profiles()) == set(PROVIDER_PRESETS)

        if smoke_audio:
            audio = Path(smoke_audio)
            if not audio.exists():
                report["errors"].append(f"smoke audio missing: {audio}")
            else:
                checks["smoke_audio"] = str(audio)
                checks["smoke_duration"] = probe_duration(audio)
                try:
                    from .asr import Transcriber
                    from .audio import split_wav

                    chunks_dir = Path(tempfile.mkdtemp(prefix="kotobasub-smoke-"))
                    chunks = split_wav(audio, chunks_dir, chunk_seconds=600)
                    model_path = model_dir(MODELS["kotoba-v2.1"])
                    transcriber = Transcriber(
                        model_path,
                        device="cuda" if checks["cuda_device_count"] > 0 else "cpu",
                        compute_type="int8_float16",
                        batch_size=1,
                        language="ja",
                    )
                    segments = transcriber.transcribe_chunks(chunks)
                    checks["smoke_segments"] = len(segments)
                    checks["smoke_text"] = " / ".join(s.text for s in segments)[:300]
                    if not segments:
                        report["errors"].append("smoke transcription returned no segments")
                except Exception as exc:
                    report["errors"].append(f"smoke transcription failed: {type(exc).__name__}: {exc}")
        checks["output_writable"] = _check_writable()

        report["ok"] = not report["errors"]
    except Exception as exc:
        report["errors"].append(f"{type(exc).__name__}: {exc}")
        report["traceback"] = traceback.format_exc()
        report["ok"] = False
    if report_path:
        report_path = Path(report_path)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def _check_writable() -> bool:
    try:
        with tempfile.NamedTemporaryFile(dir=Path(tempfile.gettempdir()), delete=True) as fh:
            fh.write(b"ok")
        return True
    except Exception:
        return False
