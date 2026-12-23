"""Fetch exact Windows/Python 3.12 wheels from PyPI without a resolver.

This avoids pip's slow backtracking on a few CUDA packages. The downloaded
wheels are installed with ``pip install --no-index --no-deps``.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEST = ROOT / "wheels"
PY_TAG = "cp312"

PACKAGES: list[tuple[str, str | None]] = [
    ("faster-whisper", "1.1.1"),
    ("ctranslate2", "4.5.0"),
    ("av", "13.1.0"),
    ("huggingface-hub", "0.36.2"),
    ("tokenizers", "0.21.4"),
    ("onnxruntime", "1.20.1"),
    ("numpy", "1.26.4"),
    ("nvidia-cublas-cu12", "12.4.5.8"),
    ("nvidia-cuda-runtime-cu12", "12.4.127"),
    ("nvidia-cudnn-cu12", "9.1.0.70"),
    ("PySide6-Essentials", "6.8.2"),
    ("shiboken6", "6.8.2"),
    ("pyinstaller", "6.11.1"),
    ("pytest", None),
    ("requests", None),
    ("pillow", None),
    ("tqdm", None),
    ("filelock", None),
    ("fsspec", None),
    ("pyyaml", None),
    ("typing-extensions", None),
    ("charset-normalizer", None),
    ("idna", None),
    ("urllib3", None),
    ("certifi", None),
    ("protobuf", None),
    ("coloredlogs", None),
    ("flatbuffers", None),
    ("sympy", None),
    ("humanfriendly", None),
    ("mpmath", None),
    ("pyreadline3", None),
    ("altgraph", None),
    ("packaging", None),
    ("pefile", None),
    ("pywin32-ctypes", None),
    ("setuptools", None),
    ("iniconfig", None),
    ("pluggy", None),
    ("pygments", None),
    ("colorama", None),
]


def info_url(name: str, version: str | None) -> str:
    if version:
        return f"https://pypi.org/pypi/{name}/{version}/json"
    return f"https://pypi.org/pypi/{name}/json"


def wheel_rank(filename: str) -> tuple[int, str]:
    lower = filename.lower()
    if "win_amd64" not in lower:
        return (-1, filename)
    if "cp312-cp312-win_amd64" in lower:
        return (100, filename)
    if "cp312-abi3-win_amd64" in lower:
        return (90, filename)
    if "cp310-abi3-win_amd64" in lower:
        return (80, filename)
    if "cp39-abi3-win_amd64" in lower:
        return (70, filename)
    if "py3-none-win_amd64" in lower or "py2.py3-none-win_amd64" in lower:
        return (60, filename)
    return (-1, filename)


def main() -> int:
    DEST.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []
    for name, version in PACKAGES:
        if os.environ.get("KOTOBASUB_SKIP_CUDA") and name.startswith("nvidia-"):
            continue
        try:
            data = json.load(urllib.request.urlopen(info_url(name, version), timeout=40))
            ver = data["info"]["version"]
            urls = data["urls"]
            wheels = [u for u in urls if u["filename"].endswith(".whl")]
            ranked = sorted(((wheel_rank(u["filename"]), u) for u in wheels), reverse=True)
            chosen = next((u for (rank, _), u in ranked if rank >= 0), None)
            if not chosen:
                errors.append(f"no win_amd64 wheel for {name} {ver}")
                continue
            target = DEST / chosen["filename"]
            if target.exists() and target.stat().st_size == chosen["size"]:
                print(f"cached {target.name}", flush=True)
                continue
            print(f"GET {target.name} ({chosen['size']/1048576:.1f}MB)", flush=True)
            req = urllib.request.Request(chosen["url"], headers={"User-Agent": "KotobaSub-build/1.0"})
            t0 = time.time()
            with urllib.request.urlopen(req, timeout=120) as r, open(target, "wb") as f:
                got = 0
                while True:
                    chunk = r.read(1024 * 1024)
                    if not chunk:
                        break
                    f.write(chunk)
                    got += len(chunk)
                    if got % (40 * 1024 * 1024) < 1024 * 1024:
                        rate = got / 1048576 / max(0.1, time.time() - t0)
                        print(f"  {got/1048576:.0f}/{chosen['size']/1048576:.0f}MB @ {rate:.1f}MB/s", flush=True)
            if target.stat().st_size != chosen["size"]:
                errors.append(f"size mismatch {target.name}")
        except Exception as exc:
            errors.append(f"{name}: {type(exc).__name__}: {exc}")
            print("ERR", errors[-1], flush=True)
    print("DONE", len(list(DEST.glob('*.whl'))), "wheels", flush=True)
    if errors:
        print("ERRORS:", *errors, sep="\n  ", flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
