"""CPU/CUDA environment probes and CUDA DLL bootstrap."""
from __future__ import annotations

import os
import platform
import subprocess
import sys
from pathlib import Path


def _site_roots() -> list[Path]:
    roots: list[Path] = []
    for value in (sys.prefix, sys.base_prefix, getattr(sys, "_MEIPASS", "")):
        if value:
            p = Path(value) / "Lib" / "site-packages"
            if p.exists():
                roots.append(p)
            p2 = Path(value) / "site-packages"
            if p2.exists():
                roots.append(p2)
    try:
        import site

        for p in site.getsitepackages():
            roots.append(Path(p))
    except Exception:
        pass
    out: list[Path] = []
    for p in roots:
        if p not in out:
            out.append(p)
    return out


def configure_cuda_dlls() -> list[str]:
    """Make pip-installed CUDA runtime DLLs visible to CTranslate2.

    PyInstaller puts them next to the exe; a source install keeps them under
    site-packages/nvidia/*/bin. Windows needs an explicit DLL search path.
    """
    dirs: list[Path] = []
    for root in _site_roots():
        nvidia = root / "nvidia"
        if nvidia.exists():
            for sub in nvidia.iterdir():
                for candidate in (sub / "bin", sub / "lib"):
                    if candidate.exists():
                        dirs.append(candidate)
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        dirs.append(Path(meipass))
        nv = Path(meipass) / "nvidia"
        if nv.exists():
            for sub in nv.iterdir():
                for candidate in (sub / "bin", sub / "lib"):
                    if candidate.exists():
                        dirs.append(candidate)
    exe_dir = Path(sys.executable).resolve().parent
    dirs.extend([exe_dir, exe_dir / "nvidia" / "cublas" / "bin", exe_dir / "nvidia" / "cudnn" / "bin"])
    applied: list[str] = []
    for d in dirs:
        if not d.exists():
            continue
        try:
            os.add_dll_directory(str(d))
            applied.append(str(d))
        except (AttributeError, OSError):
            pass
        current = os.environ.get("PATH", "")
        if str(d) not in current.split(os.pathsep):
            os.environ["PATH"] = str(d) + os.pathsep + current
    return applied


def gpu_info() -> dict:
    info = {
        "cuda_available": False,
        "device_count": 0,
        "name": "未检测到 NVIDIA GPU",
        "memory_total_mb": 0,
        "driver": "",
    }
    try:
        p = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total,driver_version",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=8,
            creationflags=0x08000000,
        )
        if p.returncode == 0 and p.stdout.strip():
            parts = [x.strip() for x in p.stdout.strip().splitlines()[0].split(",")]
            info["name"] = parts[0] if parts else info["name"]
            info["memory_total_mb"] = int(float(parts[1])) if len(parts) > 1 else 0
            info["driver"] = parts[2] if len(parts) > 2 else ""
    except Exception:
        pass
    try:
        configure_cuda_dlls()
        import ctranslate2

        count = int(ctranslate2.get_cuda_device_count())
        info["device_count"] = count
        info["cuda_available"] = count > 0
    except Exception as exc:
        info["error"] = f"{type(exc).__name__}: {exc}"
    return info


def environment_summary() -> dict:
    ffmpeg = None
    ffprobe = None
    try:
        from .paths import find_ffmpeg, find_ffprobe

        ffmpeg = find_ffmpeg()
        ffprobe = find_ffprobe()
    except Exception:
        pass
    return {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "frozen": bool(getattr(sys, "frozen", False)),
        "executable": sys.executable,
        "ffmpeg": str(ffmpeg) if ffmpeg else None,
        "ffprobe": str(ffprobe) if ffprobe else None,
        "gpu": gpu_info(),
    }
