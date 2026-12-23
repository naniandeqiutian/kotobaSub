"""GPU-accelerated Japanese ASR with faster-whisper / CTranslate2."""
from __future__ import annotations

import gc
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

from .audio import chunk_duration
from .i18n import tr
from .languages import normalize_language_code
from .subtitles import Subtitle
from .system import configure_cuda_dlls


class ASRError(RuntimeError):
    def __init__(self, message: str, kind: str = "error"):
        super().__init__(message)
        self.kind = kind


NOISE_PATTERNS = [
    re.compile(r"^\s*[\[\(（【]?(?:音楽|音乐|拍手|笑い声|笑い|無音|silence|music|applause)[\]\)）】]?\s*$", re.I),
    re.compile(r"^\s*[♪♫\s]+$"),
]


def cleanup_text(text: str) -> str:
    text = (text or "").strip()
    text = re.sub(r"^[\s\-–—]+", "", text)
    text = re.sub(r"\s+", " ", text)
    text = text.strip()
    if not text or any(p.match(text) for p in NOISE_PATTERNS):
        return ""
    return text


def _is_oom(exc: BaseException) -> bool:
    msg = str(exc).lower()
    return any(k in msg for k in ("out of memory", "cuda_error_out_of_memory", "cublas_status_alloc_failed", "oom"))


def _is_cuda_library_error(exc: BaseException) -> bool:
    msg = str(exc).lower()
    return any(
        k in msg
        for k in (
            "cublas",
            "cudnn",
            "cuda",
            "nvcuda",
            "dll",
            "library",
            "no kernel image",
            "device",
        )
    )


@dataclass
class ASRResult:
    segments: list[Subtitle]
    model_key: str
    model_path: Path
    device: str
    compute_type: str
    batch_size: int
    elapsed: float
    audio_duration: float
    detected_language: str = ""


class Transcriber:
    def __init__(
        self,
        model_path: Path,
        *,
        device: str = "cuda",
        compute_type: str = "int8_float16",
        batch_size: int = 4,
        beam_size: int = 5,
        vad_filter: bool = True,
        language: str = "ja",
    ):
        configure_cuda_dlls()
        self.model_path = Path(model_path)
        self.device = device
        self.compute_type = compute_type
        self.batch_size = max(1, int(batch_size))
        self.beam_size = max(1, int(beam_size))
        self.vad_filter = bool(vad_filter)
        code = normalize_language_code(language)
        self.language: str | None = None if code == "auto" else code
        self.detected_language = ""
        self.model = None
        self.pipeline = None
        self._load()

    def _load(self) -> None:
        try:
            from faster_whisper import BatchedInferencePipeline, WhisperModel
        except Exception as exc:
            raise ASRError(tr("加载 faster-whisper 失败：{error}", error=exc), kind="import") from exc
        kwargs = {
            "device": self.device,
            "compute_type": self.compute_type,
            "local_files_only": True,
        }
        if self.device == "cpu":
            kwargs["cpu_threads"] = max(1, min(8, (os.cpu_count() or 4) - 1))
            kwargs["num_workers"] = 1
        try:
            self.model = WhisperModel(str(self.model_path), **kwargs)
        except Exception as exc:
            if self.device == "cuda" and _is_cuda_library_error(exc):
                raise ASRError(
                    tr(
                        "CUDA 初始化失败（{type}: {error}）。将尝试 CPU 或回退模型。",
                        type=type(exc).__name__,
                        error=exc,
                    ),
                    kind="cuda",
                ) from exc
            raise ASRError(
                tr("模型加载失败：{type}: {error}", type=type(exc).__name__, error=exc),
                kind="model",
            ) from exc
        if self.device == "cuda" and self.batch_size > 1:
            try:
                self.pipeline = BatchedInferencePipeline(self.model)
            except Exception:
                self.pipeline = None

    def _transcribe_chunk(self, path: Path, offset: float, duration: float, on_progress, cancel):
        if self.model is None:
            raise ASRError("模型未加载", kind="model")
        kwargs = dict(
            language=self.language,
            task="transcribe",
            beam_size=self.beam_size,
            vad_filter=self.vad_filter,
            vad_parameters={
                "min_silence_duration_ms": 320,
                "speech_pad_ms": 220,
            },
            condition_on_previous_text=False,
            word_timestamps=False,
            no_speech_threshold=0.6,
            log_prob_threshold=-1.0,
            compression_ratio_threshold=2.4,
            temperature=0.0,
        )
        segments_iter, info = self.pipeline.transcribe(
            str(path), batch_size=self.batch_size, **kwargs
        ) if self.pipeline is not None else self.model.transcribe(str(path), **kwargs)
        info_language = getattr(info, "language", "") or ""
        if info_language and not self.detected_language:
            self.detected_language = str(info_language)
        out: list[Subtitle] = []
        for seg in segments_iter:
            if cancel is not None and cancel.is_set():
                raise InterruptedError("已取消")
            text = cleanup_text(seg.text)
            if text:
                start = max(0.0, offset + float(seg.start))
                end = max(start + 0.25, offset + float(seg.end))
                out.append(Subtitle(round(start, 3), round(end, 3), text))
            if on_progress:
                on_progress(min(duration, offset + float(seg.end)), len(out))
        return out, info

    def transcribe_chunks(
        self,
        chunks: list[Path],
        *,
        progress: Callable[[float, str], None] | None = None,
        log: Callable[[str], None] | None = None,
        cancel=None,
    ) -> list[Subtitle]:
        total = sum(chunk_duration(c) for c in chunks) or 1.0
        all_segments: list[Subtitle] = []
        offset = 0.0

        def report(done_abs: float, count: int) -> None:
            if progress:
                pct = min(1.0, done_abs / total)
                progress(pct, tr("识别 {done:.1f}/{total:.1f} 分钟 · {count} 条", done=done_abs / 60, total=total / 60, count=count))

        for index, chunk in enumerate(chunks, 1):
            if cancel is not None and cancel.is_set():
                raise InterruptedError("已取消")
            duration = chunk_duration(chunk)
            started = time.perf_counter()
            if log:
                log(
                    tr(
                        "识别分段 {index}/{total} · {minutes:.1f} 分钟 · {device}/{compute}/batch={batch}",
                        index=index,
                        total=len(chunks),
                        minutes=duration / 60,
                        device=self.device,
                        compute=self.compute_type,
                        batch=self.batch_size,
                    )
                )
            try:
                segments, info = self._transcribe_chunk(
                    chunk,
                    offset,
                    total,
                    lambda done_abs, count: report(done_abs, count),
                    cancel,
                )
            except InterruptedError:
                raise
            except Exception as exc:
                kind = "oom" if _is_oom(exc) else ("cuda" if _is_cuda_library_error(exc) else "runtime")
                raise ASRError(
                    tr("识别失败（{type}: {error}）", type=type(exc).__name__, error=exc),
                    kind=kind,
                ) from exc
            all_segments.extend(segments)
            offset += duration
            if log:
                elapsed = time.perf_counter() - started
                rtf = elapsed / max(0.1, duration)
                lang_prob = getattr(info, "language_probability", None)
                extra = (" · " + tr("语言置信度 {prob:.2f}", prob=lang_prob)) if lang_prob else ""
                log(
                    "  "
                    + tr(
                        "完成：{count} 条，耗时 {elapsed:.1f}s，RTF {rtf:.2f}{extra}",
                        count=len(segments),
                        elapsed=elapsed,
                        rtf=rtf,
                        extra=extra,
                    )
                )
            gc.collect()
        if progress:
            progress(1.0, tr("识别完成 · 共 {count} 条", count=len(all_segments)))
        return all_segments


def transcribe(
    chunks: list[Path],
    model_path: Path,
    *,
    model_key: str,
    device: str,
    compute_type: str,
    batch_size: int,
    beam_size: int,
    vad_filter: bool,
    language: str = "ja",
    progress: Callable[[float, str], None] | None = None,
    log: Callable[[str], None] | None = None,
    cancel=None,
) -> ASRResult:
    started = time.perf_counter()
    audio_duration = sum(chunk_duration(c) for c in chunks)
    transcriber = Transcriber(
        model_path,
        device=device,
        compute_type=compute_type,
        batch_size=batch_size,
        beam_size=beam_size,
        vad_filter=vad_filter,
        language=language,
    )
    segments = transcriber.transcribe_chunks(
        chunks, progress=progress, log=log, cancel=cancel
    )
    return ASRResult(
        segments=segments,
        model_key=model_key,
        model_path=model_path,
        device=device,
        compute_type=compute_type,
        batch_size=batch_size,
        elapsed=time.perf_counter() - started,
        audio_duration=audio_duration,
        detected_language=transcriber.detected_language,
    )
