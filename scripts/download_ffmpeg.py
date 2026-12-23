"""Download and extract a static FFmpeg build for Windows."""
from __future__ import annotations

import os
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

URL = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"


def main() -> int:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else "tools/ffmpeg").resolve()
    root.mkdir(parents=True, exist_ok=True)
    archive = root / "ffmpeg.zip"
    if not archive.exists() or archive.stat().st_size < 50_000_000:
        print(f"downloading {URL}", flush=True)
        req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=90) as r, open(archive, "wb") as f:
            total = int(r.headers.get("content-length") or 0)
            got = 0
            while True:
                chunk = r.read(1024 * 1024)
                if not chunk:
                    break
                f.write(chunk)
                got += len(chunk)
                if got % (16 * 1024 * 1024) < 1024 * 1024:
                    print(f"  {got/1048576:.1f}/{total/1048576:.1f} MB", flush=True)
    print("extracting", flush=True)
    with zipfile.ZipFile(archive) as z:
        z.extractall(root / "_extract")
    bins = list((root / "_extract").rglob("ffmpeg.exe"))
    if not bins:
        raise SystemExit("ffmpeg.exe not found in archive")
    src = bins[0].parent
    for exe in ("ffmpeg.exe", "ffprobe.exe", "ffplay.exe"):
        p = src / exe
        if p.exists():
            shutil.copy2(p, root / exe)
    print(f"installed to {root}", flush=True)
    os.startfile(root) if False else None
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
