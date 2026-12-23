"""Download the large NVIDIA Windows wheels through a faster PEP 503 mirror."""
from __future__ import annotations

import os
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
    ("nvidia-cublas-cu12", "12.4.5.8", r"nvidia_cublas_cu12-12\.4\.5\.8-py3-none-win_amd64\.whl"),
    ("nvidia-cuda-runtime-cu12", "12.4.127", r"nvidia_cuda_runtime_cu12-12\.4\.127-py3-none-win_amd64\.whl"),
    ("nvidia-cudnn-cu12", "9.1.0.70", r"nvidia_cudnn_cu12-9\.1\.0\.70-py3-none-win_amd64\.whl"),
]


def find_url(package: str, pattern: str) -> str:
    index = f"{MIRROR}/{package}/"
    html = urllib.request.urlopen(
        urllib.request.Request(index, headers={"User-Agent": UA}), timeout=45
    ).read().decode("utf-8", "replace")
    links = [urllib.parse.urljoin(index, x) for x in re.findall(r'href="([^"]+)"', html)]
    matches = [x for x in links if re.search(pattern, x)]
    if not matches:
        raise RuntimeError(f"no wheel for {package}")
    return matches[-1]


def download(url: str, dest: Path, expected: int) -> None:
    part = dest.with_suffix(dest.suffix + ".part")
    for attempt in range(1, 8):
        have = part.stat().st_size if part.exists() else 0
        if have == expected:
            dest.unlink(missing_ok=True)
            part.replace(dest)
            print("OK", dest.name, flush=True)
            return
        headers = {"User-Agent": UA}
        if have:
            headers["Range"] = f"bytes={have}-"
        try:
            with urllib.request.urlopen(
                urllib.request.Request(url, headers=headers), timeout=90
            ) as response:
                if have and response.status != 206:
                    have = 0
                    mode = "wb"
                else:
                    mode = "ab" if have else "wb"
                with open(part, mode) as fh:
                    last = time.time()
                    while True:
                        chunk = response.read(1024 * 1024)
                        if not chunk:
                            break
                        fh.write(chunk)
                        have += len(chunk)
                        if time.time() - last > 3:
                            last = time.time()
                            print(
                                f"  {dest.name}: {have/1048576:.0f}/{expected/1048576:.0f}MB",
                                flush=True,
                            )
                if have == expected:
                    dest.unlink(missing_ok=True)
                    part.replace(dest)
                    print("OK", dest.name, flush=True)
                    return
                print(f"incomplete {have}/{expected}, retry", flush=True)
        except Exception as exc:
            print(f"retry {attempt}/7 {type(exc).__name__}: {exc}", flush=True)
            time.sleep(2 * attempt)
    raise RuntimeError(f"failed {dest.name}")


def main() -> int:
    DEST.mkdir(exist_ok=True)
    for package, version, pattern in PACKAGES:
        url = find_url(package, pattern)
        print("URL", url, flush=True)
        expected = None
        # HEAD is cheap and gives the exact length.
        try:
            with urllib.request.urlopen(
                urllib.request.Request(url, method="HEAD", headers={"User-Agent": UA}),
                timeout=45,
            ) as r:
                expected = int(r.headers["content-length"])
        except Exception:
            pass
        if not expected:
            raise RuntimeError(f"no content-length for {package}")
        filename = Path(urllib.parse.urlparse(url).path).name
        download(url, DEST / filename, expected)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
