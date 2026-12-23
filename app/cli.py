"""Command-line entry point for automation and smoke tests."""
from __future__ import annotations

import argparse
import json
import os
import threading
from pathlib import Path

from . import __version__
from .config import Settings
from .i18n import set_language, tr
from .languages import TARGET_LANGUAGES, suffix_for_language
from .models import get_entry
from .pipeline import PipelineOptions, run_pipeline
from .provider_presets import PROVIDER_PRESETS
from .selftest import run_self_test


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="KotobaSub", description="Video → multilingual SRT subtitles")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--input", "-i", type=Path, help="输入视频")
    parser.add_argument("--output", "-o", type=Path, help="输出目录（默认视频所在目录）")
    parser.add_argument("--api-key", default="")
    parser.add_argument("--provider", choices=list(PROVIDER_PRESETS.keys()), default="")
    parser.add_argument("--base-url", default="")
    parser.add_argument("--api-model", default="")
    parser.add_argument("--model", default="", help="模型 ID：kotoba-v2.1 / large-v2 / custom:<id>")
    parser.add_argument("--targets", default="", help="翻译目标，逗号分隔：zh,en,ja（最多两个）")
    parser.add_argument("--compute-type", default="")
    parser.add_argument("--batch-size", type=int, default=0)
    parser.add_argument("--chunk-seconds", type=int, default=0)
    parser.add_argument("--no-translate", action="store_true")
    parser.add_argument("--no-vad", action="store_true")
    parser.add_argument("--force", action="store_true", help="忽略识别缓存")
    parser.add_argument("--lang", choices=["zh_CN", "en_US"], default="")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出结果摘要")
    parser.add_argument("--summary-json", type=Path, help="把结果摘要写入文件（窗口版 exe 用）")
    parser.add_argument("--self-test", type=Path, metavar="REPORT.json")
    parser.add_argument("--require-gpu", action="store_true")
    parser.add_argument("--smoke-audio", type=Path, help="自检时用一段音频验证 GPU 推理")
    parser.add_argument("--cli", action="store_true", help=argparse.SUPPRESS)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.self_test:
        report = run_self_test(
            args.self_test, require_gpu=args.require_gpu, smoke_audio=args.smoke_audio
        )
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report.get("ok") else 1
    if not args.input:
        build_parser().print_help()
        return 2
    settings = Settings.load()
    set_language(args.lang or settings.ui_language or "zh_CN")
    if args.model:
        settings.model = args.model
    if args.compute_type:
        settings.compute_type = args.compute_type
    if args.batch_size:
        settings.batch_size = args.batch_size
    if args.chunk_seconds:
        settings.chunk_seconds = args.chunk_seconds
    if args.no_vad:
        settings.vad_filter = False
    if args.targets:
        targets = [t.strip() for t in args.targets.split(",") if t.strip() in TARGET_LANGUAGES]
        settings.translation_targets = targets[:2] or ["zh"]
    if args.provider:
        settings.translation_provider = args.provider
    pid = settings.translation_provider
    if pid in settings.providers:
        if args.base_url:
            settings.providers[pid]["base_url"] = args.base_url
        if args.api_model:
            settings.providers[pid]["model"] = args.api_model
    video = args.input.expanduser().resolve()
    output_dir = (args.output or video.parent).expanduser().resolve()
    cancel = threading.Event()

    def on_progress(percent: int, message: str) -> None:
        print(f"\r[{percent:3d}%] {message[:90]:<90}", end="", flush=True)

    def on_log(message: str) -> None:
        print(f"\n  {message}", flush=True)

    options = PipelineOptions(
        input_path=video,
        output_dir=output_dir,
        settings=settings,
        api_key=args.api_key,
        provider_id=pid,
        translate=not args.no_translate,
        force=args.force,
        cancel=cancel,
    )
    try:
        result = run_pipeline(options, progress=on_progress, log=on_log)
    except KeyboardInterrupt:
        cancel.set()
        print("\n" + tr("已取消。"))
        return 130
    except Exception as exc:
        print(f"\n失败：{type(exc).__name__}: {exc}")
        import traceback

        traceback.print_exc()
        return 1
    print()
    entry = get_entry(settings.model)
    summary = {
        "ok": result.ok,
        "source_srt": str(result.source_srt) if result.source_srt else None,
        "target_srts": {k: str(v) for k, v in result.target_srts.items()},
        "mixed_srt": str(result.mixed_srt) if result.mixed_srt else None,
        "ja_srt": str(result.ja_srt) if result.ja_srt else None,
        "zh_srt": str(result.zh_srt) if result.zh_srt else None,
        "bilingual_srt": str(result.bilingual_srt) if result.bilingual_srt else None,
        "segments": result.segment_count,
        "model": result.model_used,
        "model_entry": entry.id,
        "source_language": result.source_language,
        "targets": result.targets,
        "provider": result.provider_name,
        "device": result.device,
        "duration_seconds": round(result.duration, 2),
        "elapsed_seconds": round(result.elapsed, 2),
        "warnings": result.warnings,
    }
    if args.summary_json:
        args.summary_json.parent.mkdir(parents=True, exist_ok=True)
        args.summary_json.write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print(tr("完成"))
        for key in ("source_srt", "mixed_srt", "ja_srt", "zh_srt", "bilingual_srt"):
            if summary[key]:
                print(f"  {key}: {summary[key]}")
        for code, path in summary["target_srts"].items():
            print(f"  {code}: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
