"""Tiny in-app translation catalog (Chinese is the source language).

The rest of the application calls ``tr("中文文案", **values)``.  English
catalog entries use the Chinese text as key, so untranslated strings safely
fall back to Chinese instead of showing raw message ids.
"""
from __future__ import annotations

import ctypes
import sys
import threading
from typing import Any

SUPPORTED_LANGUAGES = ("zh_CN", "en_US")
_LOCK = threading.RLock()
_LANGUAGE = "zh_CN"


def normalize_language(code: str | None) -> str:
    value = (code or "").strip().replace("-", "_")
    if value.lower().startswith("en"):
        return "en_US"
    if value.lower().startswith("zh"):
        return "zh_CN"
    return "zh_CN" if value not in SUPPORTED_LANGUAGES else value


def set_language(code: str | None) -> str:
    global _LANGUAGE
    with _LOCK:
        _LANGUAGE = normalize_language(code)
        return _LANGUAGE


def get_language() -> str:
    with _LOCK:
        return _LANGUAGE


def is_english() -> bool:
    return get_language() == "en_US"


def system_ui_language() -> str:
    """Follow the Windows display language on first launch."""
    try:
        if sys.platform == "win32":
            lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            if (lang_id & 0x3FF) == 0x09:
                return "en_US"
            return "zh_CN"
    except Exception:
        pass
    import locale

    try:
        name = locale.getlocale()[0] or ""
    except Exception:
        name = ""
    return "en_US" if name.lower().startswith("en") else "zh_CN"


def tr(message: str, **values: Any) -> str:
    """Translate a UI/message template and format its placeholders."""
    template = EN.get(message, message) if get_language() == "en_US" else message
    if values:
        try:
            return template.format(**values)
        except Exception:
            return template
    return template


# ---------------------------------------------------------------------------
# English catalog.  Keys are the exact Chinese templates passed to tr().
# ---------------------------------------------------------------------------
EN: dict[str, str] = {
    # ---------------- app / header / footer ----------------
    "KotobaSub · 日语视频双语字幕": "KotobaSub · Video Subtitle Studio",
    "导入日语视频，自动生成日语原文字幕与中文翻译 · 输出 SRT": "Import a video, transcribe it on GPU, translate it, and export SRT",
    "界面语言": "Interface",
    "GPU 检测中…": "Detecting GPU…",
    "NVIDIA GPU": "NVIDIA GPU",
    "● {name} · {mem}MB · CUDA 就绪": "● {name} · {mem}MB · CUDA ready",
    "● CUDA 不可用 · 将使用 CPU": "● CUDA unavailable · CPU fallback",
    "检测失败": "Detection failed",
    "KotobaSub v{version} · 本地识别 · 仅字幕文本发送至翻译服务": "KotobaSub v{version} · Local ASR · Only subtitle text is sent to the translation service",
    "日志：{path}": "Log: {path}",
    "导入视频": "Import video",
    # ---------------- main window sections ----------------
    "01  视频与输出": "01  Video & output",
    "02  识别语言与模型": "02  Speech language & model",
    "03  翻译目标与服务": "03  Translation targets & service",
    "04  任务状态": "04  Task status",
    "拖入视频，或点击“浏览”选择文件": "Drop a video here, or click Browse",
    "默认保存到视频所在文件夹": "Defaults to the video folder",
    "浏览": "Browse",
    "选择": "Choose",
    "识别模型": "Recognition model",
    "显存策略": "VRAM preset",
    "模型状态": "Model status",
    "模型管理…": "Model manager…",
    "第一翻译目标": "Primary target",
    "第二翻译目标（可选）": "Secondary target (optional)",
    "翻译服务": "Translation service",
    "翻译服务…": "Translation service…",
    "不生成": "None",
    "中文": "Chinese (Simplified)",
    "中文（简体）": "Chinese (Simplified)",
    "中文（繁體）": "Chinese (Traditional)",
    "English": "English",
    "日本語": "Japanese",
    "日语": "Japanese",
    "英语": "English",
    "法语": "French",
    "德语": "German",
    "西班牙语": "Spanish",
    "韩语": "Korean",
    "俄语": "Russian",
    "自动检测": "Auto detect",
    "自动检测（Auto）": "Auto detect",
    "仅生成识别语言字幕（不调用翻译 API）": "Only generate source-language subtitles (do not call the translation API)",
    "高级设置…": "Advanced settings…",
    "首次使用某种语言时会自动下载对应模型；下载完成后开始识别。": "The model for a language is downloaded automatically the first time it is used.",
    "开始生成字幕": "Start generating subtitles",
    "取消": "Cancel",
    "已选择视频，点击“开始生成字幕”": "Video selected. Click Start generating subtitles.",
    "选择视频后开始": "Select a video to begin",
    "就绪": "Ready",
    "空闲": "Idle",
    "运行中": "Running",
    "已完成": "Completed",
    "失败": "Failed",
    "00:00": "00:00",
    "已用时间": "Elapsed",
    "视频时长": "Duration",
    "引擎": "Engine",
    "运行日志": "Run log",
    "打开日志": "Open log",
    "任务日志会显示在这里…": "Task messages will appear here…",
    "打开输出文件夹": "Open output folder",
    "复制日志": "Copy log",
    # ---------------- presets ----------------
    "8GB 显存安全（推荐）": "8GB VRAM safe (recommended)",
    "质量优先": "Quality first",
    "长时间视频 · 最稳": "Long videos · most stable",
    "8GB 显存安全（推荐） · int8_float16 · batch 4": "8GB VRAM safe (recommended) · int8_float16 · batch 4",
    "质量优先 · float16 · batch 2": "Quality first · float16 · batch 2",
    "长时间视频 · 最稳 · int8_float16 · batch 1": "Long videos · most stable · int8_float16 · batch 1",
    # ---------------- model status ----------------
    "已就绪 · {size}": "Ready · {size}",
    "首次使用需下载": "Downloaded on first use",
    "下载中断 · {size}": "Download interrupted · {size}",
    "模型文件缺失": "Model files missing",
    "内置下载": "Built-in download",
    "本地导入": "Local import",
    "当前使用": "In use",
    "已下载": "Downloaded",
    "未下载": "Not downloaded",
    "下载中断": "Interrupted",
    "缺失": "Missing",
    "自定义模型": "Custom model",
    "模型文件不完整：{missing}": "Model files incomplete: {missing}",
    # ---------------- target names for filenames/prompts ----------------
    "简体中文": "Simplified Chinese",
    "日文": "Japanese",
    "英文": "English",
    # ---------------- dialogs / buttons ----------------
    "确定": "OK",
    "关闭": "Close",
    "应用": "Apply",
    "保存": "Save",
    "删除": "Delete",
    "下载": "Download",
    "重新下载": "Redownload",
    "打开目录": "Open folder",
    "导入自定义模型…": "Import custom model…",
    "模型管理": "Model manager",
    "选择语言与模型": "Language and model",
    "语言": "Language",
    "模型": "Model",
    "状态": "Status",
    "大小": "Size",
    "来源": "Source",
    "路径": "Path",
    "选择一个模型查看详情。": "Select a model to see details.",
    "自定义模型导入": "Import custom model",
    "语言显示名": "Language display name",
    "语言代码": "Language code",
    "模型目录": "Model folder",
    "选择模型目录": "Select model folder",
    "支持的格式：CTranslate2 / faster-whisper 格式的 Whisper 模型目录。": "Supported format: a CTranslate2 / faster-whisper Whisper model folder.",
    "需要包含 model.bin、config.json、tokenizer.json，以及 vocabulary.json 或 vocabulary.txt。": "It must contain model.bin, config.json, tokenizer.json, and either vocabulary.json or vocabulary.txt.",
    "显示名示例：法语": "Example display name: French",
    "自动检测或输入语言代码": "Auto or type a language code",
    "导入时会复制到软件的 models/custom 目录，不会修改原始模型文件夹。": "Importing copies the model into the app's models/custom folder; the original folder is not changed.",
    "请填写语言名称和模型目录。": "Please enter a language name and select a model folder.",
    "语言名称不能为空。": "Language display name cannot be empty.",
    "请选择有效的模型目录。": "Please select a valid model folder.",
    "语言代码无效：{code}。可使用自动检测或 Whisper 支持的语言代码。": "Invalid language code: {code}. Use Auto or a Whisper-supported code.",
    "正在校验模型…": "Validating model…",
    "模型校验失败：\n{detail}": "Model validation failed:\n{detail}",
    "正在导入模型…": "Importing model…",
    "模型导入成功。": "Model imported successfully.",
    "导入失败：{error}": "Import failed: {error}",
    "删除模型": "Delete model",
    "确定要删除模型「{name}」吗？\n\n将释放约 {size}。": "Delete model \"{name}\"?\n\nAbout {size} will be freed.",
    "内置模型删除后，下次使用该语言时会重新下载。": "A deleted built-in model will be downloaded again the next time that language is used.",
    "自定义模型只删除软件复制的那一份，不会删除你的原始文件夹。": "For a custom model, only the app's copy is removed; your original folder is untouched.",
    "任务运行中不能删除模型。": "Models cannot be deleted while a task is running.",
    "没有选择模型。": "No model selected.",
    "模型删除成功。": "Model deleted.",
    "删除失败：{error}": "Delete failed: {error}",
    "确认删除": "Confirm deletion",
    "下载模型": "Download model",
    "正在下载模型…": "Downloading model…",
    "下载完成。": "Download complete.",
    "下载失败：{error}": "Download failed: {error}",
    "打开模型目录失败：{error}": "Could not open model folder: {error}",
    # ---------------- advanced settings ----------------
    "高级设置": "Advanced settings",
    "音频分段": "Audio chunk length",
    "字幕最大行宽": "Max subtitle line length",
    "失败时回退 large-v2（仅日语）": "Fall back to large-v2 on failure (Japanese only)",
    "这些设置只影响识别和字幕断行，不影响翻译服务。": "These options affect ASR and subtitle wrapping only, not the translation service.",
    "{minutes} 分钟": "{minutes} min",
    "5 分钟": "5 min",
    "8 分钟": "8 min",
    "10 分钟": "10 min",
    "VAD 静音过滤": "VAD silence filtering",
    "{n} · 质量优先": "{n} · quality",
    "{n} · 更快": "{n} · faster",
    "5 · 质量优先": "5 · quality first",
    "1 · 更快": "1 · faster",
    "保存": "Save",
    # ---------------- translation provider dialog ----------------
    "翻译服务设置": "Translation service settings",
    "服务商": "Provider",
    "Base URL": "Base URL",
    "模型名": "Model name",
    "获取模型列表": "Fetch models",
    "API Key": "API Key",
    "显示": "Show",
    "隐藏": "Hide",
    "清除密钥": "Clear key",
    "测试连接": "Test connection",
    "正在测试…": "Testing…",
    "正在获取模型列表…": "Fetching model list…",
    "已获取 {count} 个模型。": "Fetched {count} models.",
    "获取模型列表失败：{error}": "Could not fetch models: {error}",
    "该服务商不需要 API Key；本地服务请确认已启动。": "This provider does not require an API key. Make sure the local service is running.",
    "API Key 只保存在本机（Windows DPAPI 加密），不会写入日志或项目文件。": "The API key is stored only on this computer (Windows DPAPI) and is never written to logs or project files.",
    "Base URL 必须以 http:// 或 https:// 开头。": "Base URL must start with http:// or https://.",
    "请填写 Base URL 和模型名。": "Please enter a Base URL and model name.",
    "请填写 API Key。": "Please enter an API key.",
    "连接成功：{text}": "Connection OK: {text}",
    "连接失败：{error}": "Connection failed: {error}",
    "测试中…": "Testing…",
    "自定义（OpenAI 兼容）": "Custom (OpenAI-compatible)",
    "Ollama（本地）": "Ollama (local)",
    "LM Studio（本地）": "LM Studio (local)",
    # ---------------- start/validation messages ----------------
    "请选择视频": "Select a video",
    "请先选择一个视频文件。": "Please select a video file first.",
    "文件不存在": "File not found",
    "找不到视频：\n{video}": "Video not found:\n{video}",
    "设置错误": "Settings error",
    "输出目录不可写": "Output folder is not writable",
    "无法写入输出目录：\n{path}\n\n{error}\n\n请改选一个可写目录，例如 D 盘下的普通文件夹。": "Cannot write to the output folder:\n{path}\n\n{error}\n\nPlease choose a writable folder, for example a normal folder on drive D:.",
    "需要 API Key": "API key required",
    "翻译需要 {provider} 的 API Key。请打开「翻译服务…」填写密钥，或勾选“仅生成识别语言字幕”。": "Translation needs an API key for {provider}. Open Translation service… to enter one, or check \"Only generate source-language subtitles\".",
    "缺少 FFmpeg": "FFmpeg missing",
    "未找到 ffmpeg.exe。请重新安装或把 FFmpeg 放到 tools\\ffmpeg。": "ffmpeg.exe was not found. Reinstall or place FFmpeg in tools\\ffmpeg.",
    "未选择有效的翻译目标。请选择至少一个目标语言，或勾选仅生成识别语言字幕。": "No valid translation target. Select at least one target language or use source-only subtitles.",
    "翻译目标不能与识别语言相同。": "A translation target cannot be the same as the recognized language.",
    "两个翻译目标不能相同。": "The two translation targets must be different.",
    "启动任务…": "Starting task…",
    "开始处理：{name}": "Processing: {name}",
    "仅生成识别语言字幕，未启用翻译。": "Source-only mode: translation is disabled.",
    "正在取消…（当前分段结束后停止）": "Cancelling… (stops after the current segment)",
    "用户请求取消": "Cancel requested by user",
    "字幕生成完成": "Subtitles ready",
    "任务失败": "Task failed",
    "无法完成字幕生成。": "Could not generate subtitles.",
    "已取消": "Cancelled",
    "任务已取消。已生成的字幕文件会保留。": "Task cancelled. Any generated subtitles are kept.",
    "任务正在运行": "Task is running",
    "字幕任务仍在运行。确定取消并退出吗？": "A subtitle task is still running. Cancel and exit?",
    "正在取消并退出…": "Cancelling and exiting…",
    "✓ 已生成 {files}": "✓ Generated {files}",
    "输出文件：": "Output files:",
    "任务完成，用时 {elapsed}。": "Done in {elapsed}.",
    "字幕已生成，但部分翻译未完成：{warnings}": "Subtitles generated, but some translations failed: {warnings}",
    "已经是最新版本。": "Already up to date.",
    # ---------------- pipeline / model / ASR logs ----------------
    "读取视频信息": "Reading video info",
    "检查视频": "Checking video",
    "视频：{name} · {minutes:.1f} 分钟": "Video: {name} · {minutes:.1f} min",
    "视频时长为 0，无法处理。": "Video duration is 0 and cannot be processed.",
    "找不到视频文件：{path}": "Video file not found: {path}",
    "不支持的视频格式：{suffix}": "Unsupported video format: {suffix}",
    "未找到 ffmpeg.exe。请把 ffmpeg 放在 tools\\ffmpeg 或重新运行安装脚本。": "ffmpeg.exe was not found. Put FFmpeg in tools\\ffmpeg or run the setup script again.",
    "提取音频": "Extracting audio",
    "使用 FFmpeg 提取 16kHz 单声道音频": "Extracting 16kHz mono audio with FFmpeg",
    "复用已提取的音频缓存。": "Reusing cached audio.",
    "切分音频": "Splitting audio",
    "按固定时长切分音频": "Splitting audio into chunks",
    "音频分段 {cur}/{total}": "Audio chunk {cur}/{total}",
    "音频已切成 {count} 段（每段 ≤ {minutes:.0f} 分钟）。": "Audio split into {count} chunk(s), each ≤ {minutes:.0f} min.",
    "准备模型": "Preparing model",
    "下载模型 {name} · {done:.0f}/{total:.0f}MB": "Downloading model {name} · {done:.0f}/{total:.0f}MB",
    "下载模型 {name}": "Downloading model {name}",
    "准备模型 {label} → {path}": "Preparing model {label} → {path}",
    "下载 {name} ← {base}": "Downloading {name} ← {base}",
    "{name} 下载失败：{error}": "{name} download failed: {error}",
    "模型已就绪：{path}": "Model ready: {path}",
    "模型文件 {name} 下载失败：{error}": "Model file {name} download failed: {error}",
    "模型文件不完整，请检查网络后重试": "Model files are incomplete. Check your network and retry.",
    "模型准备失败：{error}": "Model preparation failed: {error}",
    "识别分段 {index}/{total} · {minutes:.1f} 分钟 · {device}/{compute}/batch={batch}": "Recognizing chunk {index}/{total} · {minutes:.1f} min · {device}/{compute}/batch={batch}",
    "识别 {done:.1f}/{total:.1f} 分钟 · {count} 条": "Recognizing {done:.1f}/{total:.1f} min · {count} lines",
    "识别完成 · 共 {count} 条": "Recognition finished · {count} lines",
    "字幕整理完成：{count} 条 · 平均 {avg} 字/条 · {cps} 字/秒": "Subtitles normalized: {count} lines · {avg} chars/line · {cps} chars/s",
    "GPU：{name} · {mem}MB · 驱动 {driver}": "GPU: {name} · {mem}MB · driver {driver}",
    "未检测到可用 CUDA，将使用 CPU（速度会明显变慢）。": "CUDA is not available; using CPU (much slower).",
    "首选": "preferred",
    "显存保护": "VRAM protection",
    "自动回退模型": "automatic fallback",
    "未检测到 CUDA，使用 CPU": "CUDA unavailable; using CPU",
    "自动回退": "fallback",
    "CPU 回退": "CPU fallback",
    "[{attempt}/{total}] {label} · {device}/{compute} · batch={batch}（{reason}）": "[{attempt}/{total}] {label} · {device}/{compute} · batch={batch} ({reason})",
    "加载 faster-whisper 失败：{error}": "Failed to load faster-whisper: {error}",
    "CUDA 初始化失败（{type}: {error}）。将尝试 CPU 或回退模型。": "CUDA initialization failed ({type}: {error}). Trying CPU or a fallback model.",
    "模型加载失败：{type}: {error}": "Model load failed: {type}: {error}",
    "语言置信度 {prob:.2f}": "language confidence {prob:.2f}",
    "完成：{count} 条，耗时 {elapsed:.1f}s，RTF {rtf:.2f}{extra}": "Done: {count} lines in {elapsed:.1f}s, RTF {rtf:.2f}{extra}",
    "识别失败（{type}: {error}）": "Recognition failed ({type}: {error})",
    "识别失败：{error}": "Recognition failed: {error}",
    "CUDA 运行库异常，后续尝试 CPU/回退模型。": "CUDA runtime error; trying CPU/fallback models.",
    "内存不足：{error}": "Out of memory: {error}",
    "所有识别方案均失败。请确认显卡驱动、CUDA 运行库和模型文件完整。\n{detail}": "All recognition attempts failed. Check the GPU driver, CUDA runtime and model files.\n{detail}",
    "没有识别到语音。请确认视频包含对白，或关闭 VAD 后重试。": "No speech was recognized. Check the audio or try disabling VAD.",
    "识别结果为空，无法生成字幕。": "Recognition returned no subtitles.",
    "复用上次识别结果（{count} 条），跳过 GPU 识别。": "Reusing cached recognition ({count} lines); skipping GPU ASR.",
    "读取识别缓存": "Reading recognition cache",
    "已读取识别缓存": "Recognition cache loaded",
    "生成原文字幕": "Writing source subtitles",
    "写入原文 SRT": "Writing source SRT",
    "原文字幕：{path}": "Source subtitles: {path}",
    "翻译中": "Translating",
    "翻译目标 {index}/{total}：{language}": "Translation target {index}/{total}: {language}",
    "翻译批次 {number}/{total} · {count} 行": "Translation batch {number}/{total} · {count} lines",
    "翻译 {done}/{total} 字": "Translating {done}/{total} chars",
    "翻译完成 · {calls} 次 API 调用": "Translation finished · {calls} API calls",
    "中文字幕：{path}": "Chinese subtitles: {path}",
    "英文字幕：{path}": "English subtitles: {path}",
    "日文字幕：{path}": "Japanese subtitles: {path}",
    "{language}字幕：{path}": "{language} subtitles: {path}",
    "混合字幕（{languages}）：{path}": "Mixed subtitles ({languages}): {path}",
    "翻译失败，仅保留原文字幕：{error}": "Translation failed; source subtitles kept: {error}",
    "翻译目标 {language} 已跳过：与识别语言相同。": "Translation target {language} skipped: same as the source language.",
    "所有翻译均失败，仅保留原文字幕。": "All translations failed; only source subtitles were kept.",
    "全部完成": "All done",
    "任务完成，总耗时 {minutes:.1f} 分钟。": "Task finished in {minutes:.1f} min.",
    # ---------------- CLI / self-test ----------------
    "日语视频 → 中日双语 SRT": "Video → multilingual SRT subtitles",
    "完成": "Done",
    "已取消。": "Cancelled.",
    # ---------------- translation errors ----------------
    "缺少 {provider} API Key。": "Missing API key for {provider}.",
    "{provider} 返回了空结果。": "{provider} returned an empty response.",
    "{provider} 返回内容为空。": "{provider} returned empty content.",
    "{provider} API Key 无效或没有权限，请检查密钥。": "The {provider} API key is invalid or not authorized.",
    "{provider} 账户余额不足，请充值。": "Insufficient balance for {provider}. Please top up.",
    "{provider} 暂时不可用（HTTP {status}）：{body}": "{provider} is temporarily unavailable (HTTP {status}): {body}",
    "{provider} 请求失败（HTTP {status}）：{body}": "{provider} request failed (HTTP {status}): {body}",
    "{provider} 请求超时：{error}": "{provider} request timed out: {error}",
    "无法连接 {provider}：{error}": "Cannot connect to {provider}: {error}",
    "{provider} 请求失败。": "{provider} request failed.",
    "{provider} 输出没有保持字幕行数/编号。已停止翻译以保护时间轴；请重试或检查模型设置。": "{provider} did not preserve subtitle line count/ids. Translation stopped to protect the timeline; retry or check the model settings.",
    # ---------------- v3 additions ----------------
    "语音识别": "Speech recognition",
    "读取视频信息失败：{error}": "Could not read video info: {error}",
    "已配置密钥": "API key configured",
    "无需 API Key": "No API key needed",
    "未配置 API Key": "API key not configured",
    "未配置": "Not configured",
    "获取模型列表失败：HTTP {status} {body}": "Could not fetch model list: HTTP {status} {body}",
    "获取模型列表失败：返回的不是 JSON。": "Could not fetch model list: the response was not JSON.",
    "选择输出文件夹": "Select output folder",
    "未知错误": "Unknown error",
    "未找到 ffmpeg.exe。请把 ffmpeg.exe 放到程序的 tools\\ffmpeg 目录，或安装 FFmpeg 并加入 PATH。": "ffmpeg.exe was not found. Put it in the app's tools\\ffmpeg folder, or install FFmpeg and add it to PATH.",
    "无法读取视频时长，请确认文件完整且格式受支持。": "Could not read the video duration. Check that the file is complete and supported.",
    "提取音频 {seconds:.0f}/{total:.0f}s": "Extracting audio {seconds:.0f}/{total:.0f}s",
    "FFmpeg 提取音频失败：{error}": "FFmpeg audio extraction failed: {error}",
    "FFmpeg 未生成有效音频，请检查视频是否包含音轨。": "FFmpeg produced no valid audio. Check that the video has an audio track.",
    "内部音频不是 16kHz 单声道 PCM。": "Internal audio is not 16kHz mono PCM.",
    "音频为空，无法识别。": "Audio is empty; nothing to recognize.",
    "混合字幕": "Mixed subtitles",
    "任务运行中不能删除模型。": "Models cannot be deleted while a task is running.",
    "清空": "Clear",
    "正在校验模型…": "Validating model…",
    "正在导入模型…": "Importing model…",
    "删除内置模型后，下次使用该语言时会重新下载。": "A deleted built-in model will be downloaded again the next time that language is used.",
    "已生成部分语言字幕，但混合字幕未生成。": "Some language subtitles were generated, but the mixed subtitle was not.",
    "无法安全保存 API Key：{error}": "Could not securely save the API key: {error}",
    # ---------------- misc ----------------
    "取消任务": "Cancel task",
    "输入框为空": "Empty input",
    "加载中…": "Loading…",
    "请稍候…": "Please wait…",
    "正在打开…": "Opening…",
    "没有可用的模型。": "No models available.",
    "下载完成后会自动刷新。": "The list refreshes after download.",
}


def english_catalog() -> dict[str, str]:
    return EN
