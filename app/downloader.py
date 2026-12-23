"""Resumable HTTP downloads used by the first-run bootstrap."""
from __future__ import annotations

import os
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable

ProgressCb = Callable[[int, int, str], None]


class DownloadCancelled(InterruptedError):
    pass


def human_size(n: int) -> str:
    value = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:.1f}{unit}"
        value /= 1024
    return f"{value:.0f}B"


def remote_size(url: str, timeout: int = 45) -> int | None:
    req = urllib.request.Request(
        url, method="HEAD", headers={"User-Agent": "KotobaSub/1.0 (+Windows)"}
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            value = r.headers.get("content-length")
            return int(value) if value else None
    except Exception:
        return None


def download_file(
    url: str,
    dest: Path,
    expected: int | None = None,
    *,
    progress: ProgressCb | None = None,
    cancel: threading.Event | None = None,
    retries: int = 6,
) -> Path:
    """Download with HTTP Range resume and atomic rename."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    attempt = 0
    while True:
        if cancel and cancel.is_set():
            raise DownloadCancelled()
        attempt += 1
        have = part.stat().st_size if part.exists() else 0
        if expected is not None and have == expected and expected > 0:
            if dest.exists():
                dest.unlink()
            part.replace(dest)
            return dest
        if expected is not None and have > expected:
            part.unlink(missing_ok=True)
            have = 0
        headers = {"User-Agent": "KotobaSub/1.0 (+Windows)"}
        if have:
            headers["Range"] = f"bytes={have}-"
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=90) as response:
                if have and response.status != 206:
                    have = 0
                    mode = "wb"
                else:
                    mode = "ab" if have else "wb"
                total = expected
                if total is None:
                    content_range = response.headers.get("content-range", "")
                    if "/" in content_range:
                        try:
                            total = int(content_range.rsplit("/", 1)[1])
                        except ValueError:
                            total = None
                    elif response.headers.get("content-length"):
                        total = have + int(response.headers["content-length"])
                last_report = 0.0
                with open(part, mode) as fh:
                    while True:
                        if cancel and cancel.is_set():
                            raise DownloadCancelled()
                        chunk = response.read(1024 * 1024)
                        if not chunk:
                            break
                        fh.write(chunk)
                        have += len(chunk)
                        now = time.monotonic()
                        if progress and (now - last_report > 0.35 or (total and have >= total)):
                            last_report = now
                            progress(have, total or 0, dest.name)
                if total is None or have >= total:
                    if total and have != total:
                        raise IOError(f"incomplete download: {have}/{total}")
                    if dest.exists():
                        dest.unlink()
                    part.replace(dest)
                    if progress:
                        progress(have, total or have, dest.name)
                    return dest
        except urllib.error.HTTPError as exc:
            if exc.code == 416 and expected and have == expected:
                part.replace(dest)
                return dest
            if exc.code in (401, 403):
                raise PermissionError(f"HTTP {exc.code}: 模型仓库需要授权") from exc
            if exc.code == 404:
                raise FileNotFoundError(f"HTTP 404: {url}") from exc
            if attempt >= retries:
                raise
        except (DownloadCancelled, PermissionError, FileNotFoundError):
            raise
        except Exception:
            if attempt >= retries:
                raise
        time.sleep(min(20, 1.5 * attempt))


def check_disk_space(path: Path, need_bytes: int) -> None:
    import shutil

    path.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(str(path)).free
    if free < need_bytes + 512 * 1024 * 1024:
        raise OSError(
            f"磁盘空间不足：需要约 {human_size(need_bytes)}，当前可用 {human_size(free)}"
        )
