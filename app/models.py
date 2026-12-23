"""Model catalogue, custom model registry and first-run provisioning."""
from __future__ import annotations

import json
import os
import shutil
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .downloader import DownloadCancelled, check_disk_space, download_file, human_size
from .languages import (
    is_valid_language_code,
    language_name,
    normalize_language_code,
)
from .paths import app_root, data_root, resource_path


class ModelError(RuntimeError):
    pass


@dataclass(frozen=True)
class ModelSpec:
    key: str
    label: str
    repo: str
    size: int
    files: tuple[str, ...]
    description: str
    language_code: str = "ja"
    language_zh: str = "日语"
    language_en: str = "Japanese"


KOTOBA_FILES = (
    "config.json",
    "model.bin",
    "tokenizer.json",
    "vocabulary.json",
    "preprocessor_config.json",
    "tokenizer_config.json",
    "vocab.json",
)

LARGE_V2_FILES = (
    "config.json",
    "model.bin",
    "tokenizer.json",
    "vocabulary.txt",
)

MODELS: dict[str, ModelSpec] = {
    "kotoba-v2.1": ModelSpec(
        key="kotoba-v2.1",
        label="Kotoba-Whisper v2.1",
        repo="CheshireCC/kotoba-whisper-v2.1-faster",
        size=3_025_831_547,
        files=KOTOBA_FILES,
        description="日语专用，标点与汉字识别更自然（推荐）",
        language_code="ja",
        language_zh="日语",
        language_en="Japanese",
    ),
    "large-v2": ModelSpec(
        key="large-v2",
        label="faster-whisper large-v2",
        repo="Systran/faster-whisper-large-v2",
        size=3_086_912_962,
        files=LARGE_V2_FILES,
        description="通用多语言模型，英语识别及日语失败回退",
        language_code="en",
        language_zh="英语",
        language_en="English",
    ),
}

# Extra files the CT2 conversion repo does not ship. The official Kotoba repo
# contains the matching Whisper tokenizer.
TOKENIZER_FALLBACK = {
    "kotoba-v2.1": {
        "tokenizer.json": "kotoba-tech/kotoba-whisper-v2.1",
        "tokenizer_config.json": "kotoba-tech/kotoba-whisper-v2.1",
        "vocab.json": "kotoba-tech/kotoba-whisper-v2.1",
    }
}

BUILTIN_IDS = tuple(MODELS.keys())
CUSTOM_ID_PREFIX = "custom:"
CUSTOM_REQUIRED_FILES = ("model.bin", "config.json", "tokenizer.json")
CUSTOM_VOCAB_FILES = ("vocabulary.json", "vocabulary.txt")


@dataclass
class ModelEntry:
    id: str
    kind: str  # "builtin" | "custom"
    language_code: str
    display_name: str
    spec: ModelSpec | None = None
    custom_name: str = ""
    directory: Path | None = None
    original_path: str = ""
    imported_at: float = 0.0
    size_bytes: int = 0
    extra: dict = field(default_factory=dict)

    @property
    def is_custom(self) -> bool:
        return self.kind == "custom"

    @property
    def label(self) -> str:
        if self.spec is not None:
            return self.spec.label
        return self.custom_name or self.display_name

    @property
    def is_complete(self) -> bool:
        if self.spec is not None:
            return bool(self.directory and is_complete(self.spec, self.directory))
        return bool(self.directory and not validate_custom_dir(self.directory))


def _is_writable_dir(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".kotobasub_write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def _choose_models_root() -> Path:
    env = os.environ.get("KOTOBASUB_MODEL_DIR")
    if env:
        p = Path(env).expanduser().resolve()
        if p.name in MODELS or p.name == "custom":
            return p.parent
        if (p / "model.bin").exists():
            return p.parent
        return p
    local = app_root() / "models"
    if _is_writable_dir(local):
        return local
    fallback = data_root() / "models"
    if _is_writable_dir(fallback):
        return fallback
    return local


def models_root() -> Path:
    return _choose_models_root()


def model_dir(spec: ModelSpec) -> Path:
    env = os.environ.get("KOTOBASUB_MODEL_DIR")
    if env:
        p = Path(env).expanduser().resolve()
        if p.name == spec.key:
            return p
        return _choose_models_root() / spec.key
    for p in (
        app_root() / "models" / spec.key,
        resource_path("models", spec.key),
        data_root() / "models" / spec.key,
    ):
        if (p / "model.bin").exists():
            return p
    return _choose_models_root() / spec.key


def custom_root() -> Path:
    root = _choose_models_root() / "custom"
    root.mkdir(parents=True, exist_ok=True)
    return root


def registry_path() -> Path:
    return custom_root() / "registry.json"


def is_complete(spec: ModelSpec, directory: Path | None = None) -> bool:
    d = directory or model_dir(spec)
    if not (d / "model.bin").exists() or (d / "model.bin").stat().st_size < 100_000_000:
        return False
    for name in spec.files:
        p = d / name
        if not p.exists() or p.stat().st_size == 0:
            return False
    return True


def model_status(spec: ModelSpec, directory: Path | None = None) -> tuple[bool, Path, str]:
    d = directory or model_dir(spec)
    if is_complete(spec, d):
        return True, d, f"已就绪 · {human_size((d / 'model.bin').stat().st_size)}"
    if (d / "model.bin.part").exists():
        return False, d, f"下载中断 · {human_size((d / 'model.bin.part').stat().st_size)}"
    return False, d, "首次使用需下载"


def _endpoint_candidates(preferred: str) -> list[str]:
    # Always try the mirror before direct huggingface.co: direct HF is often
    # unreachable and would otherwise cause long hangs before the fallback.
    values = [
        preferred,
        "https://hf-mirror.com",
        os.environ.get("HF_ENDPOINT", ""),
        "https://huggingface.co",
    ]
    out: list[str] = []
    for value in values:
        v = (value or "").strip().rstrip("/")
        if v and v not in out:
            out.append(v)
    return out


def ensure_model(
    spec: ModelSpec,
    *,
    endpoint: str = "https://hf-mirror.com",
    progress: Callable[[int, int, str], None] | None = None,
    log: Callable[[str], None] | None = None,
    cancel: threading.Event | None = None,
) -> Path:
    d = model_dir(spec)
    if is_complete(spec, d):
        return d
    check_disk_space(d, spec.size)
    d.mkdir(parents=True, exist_ok=True)
    if log:
        log(f"准备模型 {spec.label} → {d}")
    for name in spec.files:
        target = d / name
        if target.exists() and target.stat().st_size > 0:
            continue
        extra_repo = TOKENIZER_FALLBACK.get(spec.key, {}).get(name)
        # Files missing from the CT2 conversion (tokenizer etc.) should be
        # fetched from the official repo first, not after a blocked HF attempt.
        repos = [extra_repo, spec.repo] if extra_repo else [spec.repo]
        last_error: Exception | None = None
        for repo in repos:
            for base in _endpoint_candidates(endpoint):
                url = f"{base}/{repo}/resolve/main/{name}"
                try:
                    if log:
                        log(f"下载 {name} ← {base}")
                    download_file(
                        url,
                        target,
                        progress=(lambda done, total, filename, _n=name: progress(done, total, f"{_n}")) if progress else None,
                        cancel=cancel,
                    )
                    last_error = None
                    break
                except DownloadCancelled:
                    raise
                except Exception as exc:
                    last_error = exc
                    if log:
                        log(f"  {name} 下载失败：{type(exc).__name__}: {exc}")
            if last_error is None:
                break
        if last_error is not None:
            raise ModelError(f"模型文件 {name} 下载失败：{last_error}")
    manifest = {name: (d / name).stat().st_size for name in spec.files if (d / name).exists()}
    (d / "download_manifest.json").write_text(
        json.dumps({"repo": spec.repo, "files": manifest}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    if not is_complete(spec, d):
        raise ModelError("模型文件不完整，请检查网络后重试")
    if log:
        log(f"模型已就绪：{d}")
    return d


# ---------------------------------------------------------------------------
# Custom model registry
# ---------------------------------------------------------------------------
def validate_custom_dir(directory: Path) -> list[str]:
    """Return a list of problems (empty means valid CT2 Whisper model dir)."""
    problems: list[str] = []
    d = Path(directory)
    if not d.is_dir():
        return ["not a directory"]
    model_bin = d / "model.bin"
    if not model_bin.is_file() or model_bin.stat().st_size < 1_000_000:
        problems.append("model.bin")
    for name in ("config.json", "tokenizer.json"):
        p = d / name
        if not p.is_file() or p.stat().st_size == 0:
            problems.append(name)
    if not any((d / name).is_file() and (d / name).stat().st_size > 0 for name in CUSTOM_VOCAB_FILES):
        problems.append("vocabulary.json / vocabulary.txt")
    return problems


def _read_registry() -> list[dict]:
    path = registry_path()
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        entries = data.get("models", []) if isinstance(data, dict) else data
        return [e for e in entries if isinstance(e, dict) and e.get("id")]
    except Exception:
        return []


def _write_registry(entries: list[dict]) -> None:
    path = registry_path()
    tmp = path.with_suffix(".tmp")
    tmp.write_text(
        json.dumps({"version": 1, "models": entries}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    os.replace(tmp, path)


def _dir_size(path: Path) -> int:
    total = 0
    try:
        for p in path.rglob("*"):
            if p.is_file():
                try:
                    total += p.stat().st_size
                except OSError:
                    pass
    except OSError:
        pass
    return total


def _custom_entries_from_registry() -> list[ModelEntry]:
    root = custom_root()
    out: list[ModelEntry] = []
    for item in _read_registry():
        raw_id = str(item.get("id", ""))
        if not raw_id.startswith(CUSTOM_ID_PREFIX):
            continue
        dir_name = str(item.get("dir_name", ""))
        if not dir_name or Path(dir_name).name != dir_name:
            continue
        directory = root / dir_name
        code = normalize_language_code(str(item.get("language_code", "auto")))
        if not is_valid_language_code(code):
            code = "auto"
        custom_name = str(item.get("display_name", "")).strip() or raw_id
        out.append(
            ModelEntry(
                id=raw_id,
                kind="custom",
                language_code=code,
                display_name=custom_name,
                custom_name=custom_name,
                directory=directory,
                original_path=str(item.get("original_path", "")),
                imported_at=float(item.get("imported_at", 0) or 0),
                size_bytes=_dir_size(directory) if directory.exists() else 0,
                extra={"dir_name": dir_name},
            )
        )
    return out


def all_entries() -> list[ModelEntry]:
    entries: list[ModelEntry] = []
    for key, spec in MODELS.items():
        lang_label = language_name(spec.language_code, english=False)
        entries.append(
            ModelEntry(
                id=key,
                kind="builtin",
                language_code=spec.language_code,
                display_name=lang_label,
                spec=spec,
                directory=model_dir(spec),
                size_bytes=spec.size,
                extra={"language_zh": spec.language_zh, "language_en": spec.language_en},
            )
        )
    entries.extend(_custom_entries_from_registry())
    return entries


def get_entry(model_id: str | None) -> ModelEntry:
    entries = {e.id: e for e in all_entries()}
    if model_id and model_id in entries:
        return entries[model_id]
    return next(e for e in entries.values() if e.id == "kotoba-v2.1")


def entry_language_label(entry: ModelEntry, english: bool = False) -> str:
    if entry.is_custom:
        return entry.custom_name or entry.display_name
    return language_name(entry.language_code, english=english)


def entry_status(entry: ModelEntry) -> str:
    if entry.spec is not None:
        ok = is_complete(entry.spec, entry.directory)
        if ok:
            return f"已就绪 · {human_size((entry.directory / 'model.bin').stat().st_size)}"
        if entry.directory and (entry.directory / "model.bin.part").exists():
            return f"下载中断 · {human_size((entry.directory / 'model.bin.part').stat().st_size)}"
        return "首次使用需下载"
    if entry.directory and not validate_custom_dir(entry.directory):
        return f"已就绪 · {human_size(_dir_size(entry.directory))}"
    return "模型文件缺失"


def _copy_file_with_progress(
    src: Path,
    dst: Path,
    *,
    cancel: threading.Event | None,
    on_bytes: Callable[[int], None] | None,
) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    with open(src, "rb") as fin, open(dst, "wb") as fout:
        while True:
            if cancel is not None and cancel.is_set():
                raise DownloadCancelled()
            chunk = fin.read(4 * 1024 * 1024)
            if not chunk:
                break
            fout.write(chunk)
            if on_bytes:
                on_bytes(len(chunk))
    try:
        shutil.copystat(src, dst)
    except OSError:
        pass


def import_custom_model(
    source_dir: Path,
    display_name: str,
    language_code: str,
    *,
    progress: Callable[[int, int], None] | None = None,
    log: Callable[[str], None] | None = None,
    cancel: threading.Event | None = None,
) -> ModelEntry:
    source = Path(source_dir).expanduser().resolve()
    name = (display_name or "").strip()
    if not name:
        raise ModelError("语言名称不能为空。")
    code = normalize_language_code(language_code)
    if not is_valid_language_code(code):
        raise ModelError(f"语言代码无效：{code}。可使用自动检测或 Whisper 支持的语言代码。")
    if not source.is_dir():
        raise ModelError("请选择有效的模型目录。")
    problems = validate_custom_dir(source)
    if problems:
        raise ModelError("模型文件不完整：" + ", ".join(problems))
    root = custom_root()
    try:
        source.relative_to(root.resolve())
        raise ModelError("不能从软件自己的 models/custom 目录再次导入模型。")
    except ValueError:
        pass
    files = [
        p for p in source.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and ".git" not in p.parts
    ]
    total = sum(p.stat().st_size for p in files)
    try:
        free = shutil.disk_usage(str(root)).free
    except OSError:
        free = total
    if free < total + 256 * 1024 * 1024:
        raise ModelError(f"磁盘空间不足：需要约 {human_size(total)}，可用 {human_size(free)}")
    raw_id = CUSTOM_ID_PREFIX + uuid.uuid4().hex[:8]
    dir_name = raw_id.replace(":", "_")
    final_dir = root / dir_name
    temp_dir = root / f".{dir_name}.importing"
    if temp_dir.exists():
        shutil.rmtree(temp_dir, ignore_errors=True)
    done = 0
    last_report = 0.0

    def on_bytes(n: int) -> None:
        nonlocal done, last_report
        done += n
        now = time.monotonic()
        if progress and (now - last_report > 0.25 or done >= total):
            last_report = now
            progress(done, total)

    try:
        temp_dir.mkdir(parents=True, exist_ok=True)
        for src in files:
            rel = src.relative_to(source)
            _copy_file_with_progress(src, temp_dir / rel, cancel=cancel, on_bytes=on_bytes)
        problems = validate_custom_dir(temp_dir)
        if problems:
            raise ModelError("模型文件不完整：" + ", ".join(problems))
        temp_dir.rename(final_dir)
        entries = _read_registry()
        entries.append(
            {
                "id": raw_id,
                "display_name": name,
                "language_code": code,
                "dir_name": dir_name,
                "original_path": str(source),
                "imported_at": time.time(),
                "size_bytes": total,
            }
        )
        _write_registry(entries)
        if log:
            log(f"自定义模型已导入：{name} → {final_dir}")
        return _custom_entries_from_registry()[-1]
    except DownloadCancelled:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise
    except Exception:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise


def delete_model(model_id: str) -> tuple[bool, str]:
    entries = {e.id: e for e in all_entries()}
    entry = entries.get(model_id)
    if entry is None:
        raise ModelError("没有选择模型。")
    if entry.is_custom:
        root = custom_root().resolve()
        directory = (entry.directory or Path()).resolve()
        if directory.parent != root or not directory.name.startswith("custom_"):
            raise ModelError("拒绝删除：路径不在软件管理的 models/custom 目录内。")
        shutil.rmtree(directory, ignore_errors=True)
        remaining = [e for e in _read_registry() if str(e.get("id")) != model_id]
        _write_registry(remaining)
        return True, "自定义模型只删除软件复制的那一份，不会删除你的原始文件夹。"
    # Built-in models.
    assert entry.spec is not None
    directory = model_dir(entry.spec).resolve()
    allowed_roots = {
        _choose_models_root().resolve(),
        (app_root() / "models").resolve(),
        (data_root() / "models").resolve(),
    }
    env = os.environ.get("KOTOBASUB_MODEL_DIR")
    if env:
        ep = Path(env).expanduser().resolve()
        allowed_roots.add((ep.parent if ep.name == entry.spec.key else ep).resolve())
    if directory.parent not in allowed_roots or directory.name != entry.spec.key:
        raise ModelError("拒绝删除：模型目录不在软件管理范围内。")
    shutil.rmtree(directory, ignore_errors=True)
    return True, "内置模型删除后，下次使用该语言时会重新下载。"


def download_builtin_model(
    model_id: str,
    *,
    endpoint: str = "https://hf-mirror.com",
    progress: Callable[[int, int, str], None] | None = None,
    log: Callable[[str], None] | None = None,
    cancel: threading.Event | None = None,
) -> Path:
    if model_id not in MODELS:
        raise ModelError("该模型不是内置模型。")
    return ensure_model(
        MODELS[model_id],
        endpoint=endpoint,
        progress=progress,
        log=log,
        cancel=cancel,
    )
