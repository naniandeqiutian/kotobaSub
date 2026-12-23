"""Download an exact set of wheels from a PEP 503 mirror (no resolver)."""
from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEST = ROOT / "wheels"
MIRROR = "https://pypi.tuna.tsinghua.edu.cn/simple"
UA = "pip/24.0"

PACKAGES = [
    ("faster-whisper", "1.1.1"),
    ("huggingface-hub", "0.36.2"),
    ("PySide6-Essentials", "6.8.2.1"),
    ("shiboken6", "6.8.2.1"),
    ("pyinstaller", "6.11.1"),
    ("pytest", "9.2.0"),
    ("requests", "2.34.2"),
    ("pillow", "12.1.0"),
    ("nvidia-cuda-nvrtc-cu12", "12.4.127"),
    ("tqdm", "4.67.1"),
    ("filelock", "3.16.1"),
    ("fsspec", "2024.10.0"),
    ("pyyaml", "6.0.2"),
    ("typing-extensions", "4.12.2"),
    ("charset-normalizer", "3.4.1"),
    ("idna", "3.10"),
    ("urllib3", "2.3.0"),
    ("certifi", "2024.12.14"),
    ("protobuf", "5.29.3"),
    ("coloredlogs", "15.0.1"),
    ("flatbuffers", "24.12.23"),
    ("sympy", "1.13.3"),
    ("humanfriendly", "10.0"),
    ("mpmath", "1.3.0"),
    ("pyreadline3", "3.5.4"),
    ("altgraph", "0.17.4"),
    ("packaging", "24.2"),
    ("pefile", "2023.2.7"),
    ("pyinstaller-hooks-contrib", "2026.10"),
    ("pywin32-ctypes", "0.2.3"),
    ("setuptools", "75.6.0"),
    ("iniconfig", "2.0.0"),
    ("pluggy", "1.6.0"),
    ("pygments", "2.19.1"),
    ("colorama", "0.4.6"),
]


def normalize(name: str) -> str:
    return re.sub(r"[-_.]+", "_", name).lower()


def rank(filename: str) -> int:
    lower = filename.lower()
    if "win_amd64" in lower:
        if "cp312-cp312" in lower or "cp39-abi3" in lower:
            return 100
        if "cp310-abi3" in lower:
            return 95
        if "py3-none-win_amd64" in lower:
            return 90
        return 80
    if lower.endswith("-py3-none-any.whl") or lower.endswith("-py2.py3-none-any.whl"):
        return 50
    return -1


def pick_url(name: str, version: str) -> tuple[str, str]:
    index = f"{MIRROR}/{name}/"
    html = urllib.request.urlopen(
        urllib.request.Request(index, headers={"User-Agent": UA}), timeout=45
    ).read().decode("utf-8", "replace")
    links = [urllib.parse.urljoin(index, x) for x in re.findall(r'href="([^"]+)"', html)]
    candidates = []
    for link in links:
        filename = Path(urllib.parse.urlparse(link).path).name
        if not filename.endswith(".whl"):
            continue
        if version not in filename and version.replace(".", "_") not in filename:
            continue
        score = rank(filename)
        if score >= 0:
            candidates.append((score, filename, link))
    if not candidates:
        raise RuntimeError(f"no compatible wheel for {name}=={version}")
    score, filename, link = sorted(candidates, reverse=True)[0]
    return filename, link


def download(url: str, dest: Path) -> None:
    part = dest.with_suffix(dest.suffix + ".part")
    for attempt in range(1, 6):
        have = part.stat().st_size if part.exists() else 0
        headers = {"User-Agent": UA}
        if have:
            headers["Range"] = f"bytes={have}-"
        try:
            with urllib.request.urlopen(
                urllib.request.Request(url, headers=headers), timeout=90
            ) as r:
                mode = "ab" if have and r.status == 206 else "wb"
                if mode == "wb":
                    have = 0
                expected = int(r.headers.get("content-length", 0)) + have
                with open(part, mode) as f:
                    last = time.time()
                    while True:
                        chunk = r.read(1024 * 1024)
                        if not chunk:
                            break
                        f.write(chunk)
                        have += len(chunk)
                        if time.time() - last > 2:
                            last = time.time()
                            print(f"  {dest.name}: {have/1048576:.1f}MB", flush=True)
                if expected and have < expected:
                    raise IOError(f"incomplete {have}/{expected}")
                dest.unlink(missing_ok=True)
                part.replace(dest)
                print(f"OK {dest.name} {dest.stat().st_size/1048576:.1f}MB", flush=True)
                return
        except Exception as exc:
            print(f"retry {attempt}/5 {dest.name}: {type(exc).__name__}: {exc}", flush=True)
            time.sleep(2 * attempt)
    raise RuntimeError(f"failed {dest.name}")


def main() -> int:
    DEST.mkdir(exist_ok=True)
    failures = []
    for name, version in PACKAGES:
        try:
            filename, url = pick_url(name, version)
            target = DEST / filename
            if target.exists() and target.stat().st_size > 1000:
                print(f"cached {filename}", flush=True)
                continue
            print(f"GET {filename}", flush=True)
            download(url, target)
        except Exception as exc:
            failures.append(f"{name}: {exc}")
            print("ERR", failures[-1], flush=True)
    if failures:
        print("FAILURES", *failures, sep="\n  ", flush=True)
        return 1
    print("DONE", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
