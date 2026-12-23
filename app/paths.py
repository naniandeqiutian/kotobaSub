"""Filesystem layout, bundled-resource lookup and logging."""
from __future__ import annotations

import logging
import os
import sys
import tempfile
from logging.handlers import RotatingFileHandler
from pathlib import Path

from . import APP_NAME

PROJECT_ROOT = Path(__file__).resolve().parent.parent
_DATA_ROOT: Path | None = None


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def bundle_root() -> Path:
    """Directory containing PyInstaller data files (or the project root)."""
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return PROJECT_ROOT


def app_root() -> Path:
    """Directory containing the executable (or the source checkout)."""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return PROJECT_ROOT


def _is_writable_dir(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".kotobasub_write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def data_root() -> Path:
    """Choose a writable per-user directory.

    AppData is the normal location, but locked-down/AppContainer launches can
    deny writes there. Fall back to the app folder, then the user temp folder,
    so logging/config never prevent the GUI from starting.
    """
    global _DATA_ROOT
    if _DATA_ROOT is not None:
        return _DATA_ROOT
    candidates: list[Path] = []
    override = os.environ.get("KOTOBASUB_HOME")
    if override:
        candidates.append(Path(override).expanduser().resolve())
    if (app_root() / "portable.flag").exists():
        candidates.append(app_root() / "data")
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    candidates.append(Path(base) / APP_NAME)
    candidates.append(app_root() / "data")
    candidates.append(Path(tempfile.gettempdir()) / APP_NAME)
    seen: set[Path] = set()
    for candidate in candidates:
        if candidate in seen:
            continue
        seen.add(candidate)
        if _is_writable_dir(candidate):
            _DATA_ROOT = candidate
            return candidate
    # Last resort: use temp without a probe so callers get a concrete path.
    _DATA_ROOT = Path(tempfile.gettempdir()) / APP_NAME
    return _DATA_ROOT


def cache_dir() -> Path:
    return data_root() / "cache"


def logs_dir() -> Path:
    return data_root() / "logs"


def config_path() -> Path:
    return data_root() / "config.json"


def ensure_dirs() -> None:
    for p in (data_root(), cache_dir(), logs_dir()):
        p.mkdir(parents=True, exist_ok=True)


def resource_path(*parts: str) -> Path:
    return bundle_root().joinpath(*parts)


def _candidate_ffmpeg_dirs() -> list[Path]:
    roots = [
        resource_path("tools", "ffmpeg"),
        app_root() / "tools" / "ffmpeg",
        data_root() / "tools" / "ffmpeg",
        resource_path("tools"),
        app_root() / "tools",
    ]
    seen: set[Path] = set()
    out: list[Path] = []
    for p in roots:
        if p not in seen:
            seen.add(p)
            out.append(p)
    return out


def find_executable(name: str) -> Path | None:
    """Find ffmpeg/ffprobe in env, bundle, app folder, data folder or PATH."""
    env_name = f"KOTOBASUB_{name.upper()}"
    override = os.environ.get(env_name)
    if override:
        p = Path(override).expanduser()
        if p.is_file():
            return p
    exe = f"{name}.exe"
    for d in _candidate_ffmpeg_dirs():
        for candidate in (d / exe, d / "bin" / exe):
            if candidate.is_file():
                return candidate
    import shutil

    found = shutil.which(name)
    return Path(found) if found else None


def find_ffmpeg() -> Path | None:
    return find_executable("ffmpeg")


def find_ffprobe() -> Path | None:
    return find_executable("ffprobe")


def setup_logging(level: int = logging.INFO) -> logging.Logger:
    logger = logging.getLogger(APP_NAME)
    if logger.handlers:
        return logger
    logger.setLevel(level)
    fmt = logging.Formatter("%(asctime)s | %(levelname)-7s | %(name)s | %(message)s")
    try:
        ensure_dirs()
        fh = RotatingFileHandler(
            logs_dir() / "app.log", maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8"
        )
        fh.setFormatter(fmt)
        fh.setLevel(level)
        logger.addHandler(fh)
    except Exception:
        # A logging directory must never stop the application from starting.
        pass
    if not is_frozen():
        try:
            sh = logging.StreamHandler()
            sh.setFormatter(fmt)
            sh.setLevel(level)
            logger.addHandler(sh)
        except Exception:
            pass
    if not logger.handlers:
        logger.addHandler(logging.NullHandler())
    logger.propagate = False
    return logger


def open_folder(path: Path) -> None:
    if sys.platform == "win32":
        os.startfile(str(path))  # type: ignore[attr-defined]
    else:
        import subprocess

        subprocess.Popen(["xdg-open", str(path)])
