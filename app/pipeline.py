"""End-to-end pipeline: video → audio chunks → ASR → translation → SRT."""
from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import __version__
from .asr import ASRError, transcribe
from .audio import extract_audio, probe_duration, require_ffmpeg, split_wav
from .config import Settings
from .i18n import get_language, is_english, tr
from .languages import (
    TARGET_LANGUAGES,
    language_name,
    language_name_for_prompt,
    suffix_for_language,
    target_display_name,
)
from .models import (
    MODELS,
    ModelEntry,
    ModelError,
    all_entries,
    ensure_model,
    get_entry,
    validate_custom_dir,
)
from .paths import cache_dir, find_ffmpeg
from .providers import ProviderError, resolve_provider
from .subtitles import (
    Subtitle,
    estimate_readability,
    normalize_segments,
    write_mixed_srt,
    write_srt,
)
from .system import gpu_info
from .translate import ChatTranslator, TranslationError

ProgressCb = Callable[[int, str], None]
LogCb = Callable[[str], None]

VIDEO_SUFFIXES = {
    ".mp4", ".mkv", ".mov", ".avi", ".webm", ".flv", ".wmv", ".m4v",
    ".ts", ".mts", ".m2ts", ".mpg", ".mpeg",
}


class PipelineError(RuntimeError):
    pass


class CancelledError(RuntimeError):
    pass


@dataclass
class PipelineOptions:
    input_path: Path
    output_dir: Path
    settings: Settings
    api_key: str = ""
    provider_id: str = ""
    api_base_url: str = ""
    api_model: str = ""
    translate: bool = True
    force: bool = False
    cancel: threading.Event = field(default_factory=threading.Event)


@dataclass
class PipelineResult:
    ok: bool
    output_dir: Path
    video: Path
    source_srt: Path | None = None
    target_srts: dict[str, Path] = field(default_factory=dict)
    mixed_srt: Path | None = None
    segment_count: int = 0
    model_used: str = ""
    device: str = ""
    duration: float = 0.0
    elapsed: float = 0.0
    warnings: list[str] = field(default_factory=list)
    work_dir: Path | None = None
    source_language: str = ""
    source_language_name: str = ""
    source_display_name: str = ""
    provider_name: str = ""
    targets: list[str] = field(default_factory=list)

    # Backward-compatible aliases.
    @property
    def ja_srt(self) -> Path | None:
        return self.source_srt if self.source_language == "ja" else self.target_srts.get("ja")

    @property
    def zh_srt(self) -> Path | None:
        return self.target_srts.get("zh")

    @property
    def bilingual_srt(self) -> Path | None:
        return self.mixed_srt


def _video_key(video: Path) -> str:
    try:
        stat = video.stat()
        raw = f"{video.resolve()}|{stat.st_size}|{int(stat.st_mtime)}"
    except OSError:
        raw = str(video)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


def _asr_cache_key(video_key: str, entry: ModelEntry) -> str:
    raw = f"{video_key}|{entry.id}|{entry.language_code}"
    try:
        model_bin = entry.directory / "model.bin" if entry.directory else None
        if model_bin and model_bin.exists():
            stat = model_bin.stat()
            raw += f"|{stat.st_size}|{int(stat.st_mtime)}"
    except OSError:
        pass
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def _progress_stage(progress: ProgressCb | None, start: int, end: int, text: str = ""):
    def report(fraction: float, detail: str = "") -> None:
        if progress:
            value = int(round(start + (end - start) * max(0.0, min(1.0, fraction))))
            progress(value, detail or text)

    return report


def _load_transcript(path: Path) -> tuple[list[Subtitle], dict] | None:
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        segments = [
            Subtitle(float(x["start"]), float(x["end"]), str(x["text"]))
            for x in data.get("segments", [])
        ]
        if not segments:
            return None
        meta = {k: v for k, v in data.items() if k != "segments"}
        return segments, meta
    except Exception:
        return None


def _save_transcript(path: Path, segments: list[Subtitle], meta: dict) -> None:
    payload = dict(meta)
    payload["segments"] = [
        {"start": s.start, "end": s.end, "text": s.text} for s in segments
    ]
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _log(log: LogCb | None, message: str) -> None:
    if log:
        log(message)


def _entry_map() -> dict[str, ModelEntry]:
    return {entry.id: entry for entry in all_entries()}


def _candidate_plan(
    options: PipelineOptions, has_cuda: bool, selected: ModelEntry
) -> list[dict]:
    settings = options.settings
    plan: list[dict] = []
    source_code = selected.language_code

    def add(entry: ModelEntry, device: str, compute: str, batch: int, reason: str, language_code: str) -> None:
        item = {
            "model": entry.id,
            "device": device,
            "compute": compute,
            "batch": max(1, int(batch)),
            "reason": reason,
            "language": language_code,
        }
        if item not in plan:
            plan.append(item)

    if has_cuda:
        add(selected, "cuda", settings.compute_type, settings.batch_size, "首选", source_code)
        if settings.batch_size > 2:
            add(selected, "cuda", "int8_float16", max(2, settings.batch_size // 2), "显存保护", source_code)
        add(selected, "cuda", "int8_float16", 1, "显存保护", source_code)
        # Only the Japanese Kotoba model has a built-in fallback to large-v2.
        if (
            selected.id == "kotoba-v2.1"
            and settings.fallback_model in MODELS
            and settings.fallback_model != selected.id
        ):
            fallback = _entry_map().get(settings.fallback_model)
            if fallback is not None:
                add(fallback, "cuda", "int8_float16", 1, "自动回退模型", source_code)
        add(selected, "cpu", "int8", 1, "CPU 回退", source_code)
    else:
        add(selected, "cpu", "int8", 1, "未检测到 CUDA，使用 CPU", source_code)
    return plan


def _prepare_model_path(entry: ModelEntry, options: PipelineOptions, progress, log) -> Path:
    if entry.spec is not None:
        ensure = _progress_stage(progress, 15, 35, tr("准备模型"))
        return ensure_model(
            entry.spec,
            endpoint=options.settings.model_endpoint,
            progress=lambda done, total, name: ensure(
                (done / total) if total else 0.0,
                tr(
                    "下载模型 {name} · {done:.0f}/{total:.0f}MB",
                    name=name,
                    done=done / 1048576,
                    total=total / 1048576,
                )
                if total
                else tr("下载模型 {name}", name=name),
            ),
            log=lambda msg: _log(log, "  " + msg),
            cancel=options.cancel,
        )
    if not entry.directory:
        raise ModelError(tr("模型文件缺失"))
    problems = validate_custom_dir(entry.directory)
    if problems:
        raise ModelError(tr("模型文件不完整：{missing}", missing=", ".join(problems)))
    return entry.directory


def _transcribe_with_fallback(
    chunks: list[Path],
    options: PipelineOptions,
    selected: ModelEntry,
    *,
    progress: ProgressCb | None,
    log: LogCb | None,
) -> tuple[list[Subtitle], dict]:
    settings = options.settings
    gpu = gpu_info()
    has_cuda = bool(gpu.get("cuda_available"))
    if has_cuda:
        _log(
            log,
            tr(
                "GPU：{name} · {mem}MB · 驱动 {driver}",
                name=gpu.get("name"),
                mem=gpu.get("memory_total_mb"),
                driver=gpu.get("driver"),
            ),
        )
    else:
        _log(log, tr("未检测到可用 CUDA，将使用 CPU（速度会明显变慢）。"))
    plan = _candidate_plan(options, has_cuda, selected)
    entries = _entry_map()
    errors: list[str] = []
    for attempt, candidate in enumerate(plan, 1):
        if options.cancel.is_set():
            raise CancelledError()
        entry = entries.get(candidate["model"]) or selected
        label = f"[{attempt}/{len(plan)}] {entry.label} · {candidate['device']}/{candidate['compute']} · batch={candidate['batch']}（{tr(candidate['reason'])}）"
        _log(log, label)
        try:
            path = _prepare_model_path(entry, options, progress, log)
        except InterruptedError:
            raise CancelledError()
        except (ModelError, OSError, PermissionError) as exc:
            errors.append(f"{entry.label}: {exc}")
            _log(log, tr("模型准备失败：{error}", error=exc))
            continue
        stage = _progress_stage(progress, 35, 82, tr("语音识别"))
        try:
            result = transcribe(
                chunks,
                path,
                model_key=entry.id,
                device=candidate["device"],
                compute_type=candidate["compute"],
                batch_size=candidate["batch"],
                beam_size=settings.beam_size,
                vad_filter=settings.vad_filter,
                language=candidate["language"],
                progress=stage,
                log=lambda msg: _log(log, "  " + msg),
                cancel=options.cancel,
            )
        except InterruptedError:
            raise CancelledError()
        except ASRError as exc:
            errors.append(f"{entry.label} [{candidate['device']}]: {exc}")
            _log(log, tr("识别失败：{error}", error=exc))
            if exc.kind == "cuda" and candidate["device"] == "cuda":
                _log(log, tr("CUDA 运行库异常，后续尝试 CPU/回退模型。"))
            continue
        except MemoryError as exc:
            errors.append(f"{entry.label} [{candidate['device']}]: {exc}")
            _log(log, tr("内存不足：{error}", error=exc))
            continue
        meta = {
            "version": __version__,
            "model_id": entry.id,
            "requested_model": selected.id,
            "model_label": entry.label,
            "model_path": str(path),
            "device": candidate["device"],
            "compute_type": candidate["compute"],
            "batch_size": candidate["batch"],
            "language_code": selected.language_code,
            "detected_language": result.detected_language or "",
            "elapsed_seconds": round(result.elapsed, 2),
            "audio_duration": round(result.audio_duration, 2),
        }
        return result.segments, meta
    detail = "\n".join(errors[-4:]) if errors else tr("未知错误")
    raise PipelineError(
        tr("所有识别方案均失败。请确认显卡驱动、CUDA 运行库和模型文件完整。\n{detail}", detail=detail)
    )


def _source_resolution(entry: ModelEntry, meta: dict) -> tuple[str, str]:
    """Return (language code, prompt language name) for the recognized audio."""
    code = entry.language_code
    detected = str(meta.get("detected_language", "") or "")
    if code == "auto":
        code = detected or "auto"
        if entry.is_custom and entry.custom_name:
            prompt_name = entry.custom_name
        else:
            prompt_name = language_name_for_prompt(code) if code != "auto" else (entry.custom_name or "the source language")
    else:
        prompt_name = entry.custom_name if entry.is_custom and entry.custom_name else language_name_for_prompt(code)
    return code, prompt_name


def _validate_targets(targets: list[str]) -> list[str]:
    result: list[str] = []
    for code in targets or []:
        if code in TARGET_LANGUAGES and code not in result:
            result.append(code)
    return result[:2]


def run_pipeline(
    options: PipelineOptions,
    *,
    progress: ProgressCb | None = None,
    log: LogCb | None = None,
) -> PipelineResult:
    started = time.perf_counter()
    logger = logging.getLogger("KotobaSub")
    settings = options.settings
    video = Path(options.input_path).expanduser().resolve()
    if not video.is_file():
        raise PipelineError(tr("找不到视频文件：{path}", path=video))
    if video.suffix.lower() not in VIDEO_SUFFIXES:
        raise PipelineError(tr("不支持的视频格式：{suffix}", suffix=video.suffix))
    output_dir = Path(options.output_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    if not find_ffmpeg():
        raise PipelineError(tr("未找到 ffmpeg.exe。请把 ffmpeg 放在 tools\\ffmpeg 或重新运行安装脚本。"))
    require_ffmpeg()

    entries = _entry_map()
    selected = entries.get(settings.model) or entries.get("kotoba-v2.1") or get_entry("kotoba-v2.1")

    # Validate translation configuration before spending GPU time.
    targets = _validate_targets(list(settings.translation_targets)) if options.translate else []
    if options.translate and not targets:
        raise PipelineError(tr("未选择有效的翻译目标。请选择至少一个目标语言，或勾选仅生成识别语言字幕。"))
    provider = None
    if options.translate:
        try:
            provider = resolve_provider(
                settings,
                provider_id=options.provider_id or settings.translation_provider,
                api_key_override=options.api_key,
                base_url_override=options.api_base_url,
                model_override=options.api_model,
            )
        except ProviderError as exc:
            raise PipelineError(str(exc)) from exc
        if provider.requires_key and not provider.api_key:
            raise PipelineError(
                tr(
                    "需要 API Key",
                )
                + f": {provider.name}"
            )

    def check_cancel() -> None:
        if options.cancel.is_set():
            raise CancelledError()

    check_cancel()
    _progress_stage(progress, 0, 2, tr("检查视频"))(0.5, tr("读取视频信息"))
    duration = probe_duration(video)
    if duration <= 0:
        raise PipelineError(tr("视频时长为 0，无法处理。"))
    _log(log, tr("视频：{name} · {minutes:.1f} 分钟", name=video.name, minutes=duration / 60))

    video_key = _video_key(video)
    audio_dir = cache_dir() / f"{video.stem}_{video_key}"
    audio_dir.mkdir(parents=True, exist_ok=True)
    audio_wav = audio_dir / "audio_16k.wav"
    chunks_dir = audio_dir / "chunks"

    check_cancel()
    if audio_wav.exists() and audio_wav.stat().st_size > 44 and not options.force:
        _log(log, tr("复用已提取的音频缓存。"))
    else:
        extract_progress = _progress_stage(progress, 2, 10, tr("提取音频"))
        extract_progress(0.0, tr("使用 FFmpeg 提取 16kHz 单声道音频"))
        try:
            extract_audio(
                video,
                audio_wav,
                duration=duration,
                progress=lambda frac, msg: extract_progress(frac, msg),
                cancel=options.cancel,
            )
        except InterruptedError:
            raise CancelledError()
    check_cancel()

    split_progress = _progress_stage(progress, 10, 14, tr("切分音频"))
    split_progress(0.2, tr("按固定时长切分音频"))
    chunks = split_wav(
        audio_wav,
        chunks_dir,
        chunk_seconds=settings.chunk_seconds,
        progress=lambda cur, total: split_progress(cur / max(1, total), tr("音频分段 {cur}/{total}", cur=cur, total=total)),
    )
    _log(log, tr("音频已切成 {count} 段（每段 ≤ {minutes:.0f} 分钟）。", count=len(chunks), minutes=settings.chunk_seconds / 60))

    asr_key = _asr_cache_key(video_key, selected)
    transcript_path = audio_dir / f"transcript_{asr_key}.json"
    cached = _load_transcript(transcript_path) if settings.use_cache and not options.force else None
    if cached:
        cached_segments, meta = cached
        if meta.get("language_code") == selected.language_code and meta.get("requested_model") == selected.id:
            raw_segments = cached_segments
            _log(log, tr("复用上次识别结果（{count} 条），跳过 GPU 识别。", count=len(raw_segments)))
            _progress_stage(progress, 35, 82, tr("读取识别缓存"))(1.0, tr("已读取识别缓存"))
        else:
            cached = None
    if not cached:
        raw_segments, meta = _transcribe_with_fallback(
            chunks, options, selected, progress=progress, log=log
        )
        if not raw_segments:
            raise PipelineError(tr("没有识别到语音。请确认视频包含对白，或关闭 VAD 后重试。"))
        meta.update({"video": str(video), "duration": duration})
        _save_transcript(transcript_path, raw_segments, meta)

    source_code, prompt_source_name = _source_resolution(selected, meta)
    source_suffix = suffix_for_language(source_code)
    source_display = (
        selected.custom_name
        if selected.is_custom and selected.custom_name
        else language_name(source_code, english=is_english())
    )
    if source_code == "auto":
        source_display = selected.custom_name or ("Auto" if get_language() == "en_US" else "自动检测")

    segments = normalize_segments(
        raw_segments,
        max_chars=settings.max_line_chars,
        max_duration=6.0,
        language=source_code,
    )
    if not segments:
        raise PipelineError(tr("识别结果为空，无法生成字幕。"))
    count, avg, cps = estimate_readability(segments)
    _log(log, tr("字幕整理完成：{count} 条 · 平均 {avg} 字/条 · {cps} 字/秒", count=count, avg=avg, cps=cps))
    _progress_stage(progress, 82, 85, tr("生成原文字幕"))(0.6, tr("写入原文 SRT"))
    source_srt = write_srt(output_dir / f"{video.stem}.{source_suffix}.srt", segments)
    _log(log, tr("原文字幕：{path}", path=source_srt))

    warnings: list[str] = []
    target_srts: dict[str, Path] = {}
    translations_by_target: dict[str, list[str]] = {}
    mixed_srt: Path | None = None

    if options.translate and provider is not None:
        check_cancel()
        # A target matching the source language is meaningless; drop it.
        effective_targets: list[str] = []
        for code in targets:
            if code == source_code:
                warnings.append(tr("翻译目标 {language} 已跳过：与识别语言相同。", language=target_display_name(code, get_language())))
            else:
                effective_targets.append(code)
        targets = effective_targets

        translator = ChatTranslator(
            provider.api_key,
            base_url=provider.base_url,
            model=provider.model,
            provider_name=provider.name,
        )
        total_targets = len(targets) or 1
        for index, target in enumerate(targets, 1):
            check_cancel()
            base = 85 + 13 * (index - 1) / total_targets
            end = 85 + 13 * index / total_targets
            target_label = target_display_name(target, get_language())
            _log(log, tr("翻译目标 {index}/{total}：{language}", index=index, total=len(targets), language=target_label))
            target_stage = _progress_stage(progress, int(base), int(end), tr("翻译中"))
            target_stage(0.0, tr("翻译目标 {index}/{total}：{language}", index=index, total=len(targets), language=target_label))
            try:
                translated = translator.translate_segments(
                    segments,
                    target_language=target,
                    source_name=prompt_source_name,
                    progress=lambda frac, msg, _stage=target_stage: _stage(frac, msg),
                    cancel=options.cancel,
                    log=lambda msg: _log(log, "  " + msg),
                )
            except InterruptedError:
                raise CancelledError()
            except TranslationError as exc:
                warnings.append(f"{target_label}: {exc}")
                _log(log, tr("翻译失败，仅保留原文字幕：{error}", error=f"{target_label}: {exc}"))
                continue
            path = write_srt(output_dir / f"{video.stem}.{target}.srt", segments, translated)
            target_srts[target] = path
            translations_by_target[target] = translated
            _log(log, tr("{language}字幕：{path}", language=target_label, path=path))

        if not targets:
            warnings.append(tr("所有翻译均失败，仅保留原文字幕。"))
        elif len(translations_by_target) == len(targets):
            check_cancel()
            if len(targets) == 1:
                blocks = [[s.text for s in segments], translations_by_target[targets[0]]]
                mixed_langs = f"{source_display} + {target_display_name(targets[0], get_language())}"
            else:
                blocks = [translations_by_target[t] for t in targets]
                mixed_langs = " + ".join(target_display_name(t, get_language()) for t in targets)
            mixed_srt = write_mixed_srt(output_dir / f"{video.stem}.srt", segments, blocks)
            _log(log, tr("混合字幕（{languages}）：{path}", languages=mixed_langs, path=mixed_srt))
        else:
            warnings.append(tr("已生成部分语言字幕，但混合字幕未生成。"))
            _log(log, tr("字幕已生成，但部分翻译未完成：{warnings}", warnings="; ".join(warnings)[:400]))

    _progress_stage(progress, 98, 100, tr("全部完成"))(1.0, tr("全部完成"))
    elapsed = time.perf_counter() - started
    _log(log, tr("任务完成，总耗时 {minutes:.1f} 分钟。", minutes=elapsed / 60))
    return PipelineResult(
        ok=True,
        output_dir=output_dir,
        video=video,
        source_srt=source_srt,
        target_srts=target_srts,
        mixed_srt=mixed_srt,
        segment_count=len(segments),
        model_used=str(meta.get("model_id", selected.id)),
        device=str(meta.get("device", "")),
        duration=duration,
        elapsed=elapsed,
        warnings=warnings,
        work_dir=audio_dir,
        source_language=source_suffix,
        source_language_name=prompt_source_name,
        source_display_name=source_display,
        provider_name=provider.name if provider else "",
        targets=list(targets),
    )
