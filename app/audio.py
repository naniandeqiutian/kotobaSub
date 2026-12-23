"""FFmpeg probing, audio extraction and chunking."""
from __future__ import annotations

import json
import re
import subprocess
import wave
from pathlib import Path
from typing import Callable

from .i18n import tr
from .paths import find_ffmpeg, find_ffprobe

CREATE_NO_WINDOW = 0x08000000 if hasattr(subprocess, "CREATE_NO_WINDOW") else 0


class MediaError(RuntimeError):
    pass


def _run(cmd: list[str], timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        creationflags=CREATE_NO_WINDOW,
    )


def require_ffmpeg() -> tuple[Path, Path]:
    ffmpeg = find_ffmpeg()
    ffprobe = find_ffprobe()
    if not ffmpeg:
        raise MediaError(
            tr(
                "未找到 ffmpeg.exe。请把 ffmpeg.exe 放到程序的 tools\\ffmpeg 目录，或安装 FFmpeg 并加入 PATH。"
            )
        )
    if not ffprobe:
        # ffprobe is optional; fall back to parsing ffmpeg -i output.
        ffprobe = ffmpeg
    return ffmpeg, ffprobe


def ffmpeg_version(ffmpeg: Path) -> str:
    try:
        p = _run([str(ffmpeg), "-version"], timeout=20)
        return (p.stdout or p.stderr).splitlines()[0].strip()
    except Exception:
        return "unknown"


def probe_duration(path: Path) -> float:
    ffmpeg, ffprobe = require_ffmpeg()
    if ffprobe.name.lower() == "ffprobe.exe":
        try:
            p = _run(
                [
                    str(ffprobe),
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "json",
                    str(path),
                ],
                timeout=60,
            )
            if p.returncode == 0:
                data = json.loads(p.stdout)
                return float(data["format"]["duration"])
        except Exception:
            pass
    p = _run([str(ffmpeg), "-hide_banner", "-i", str(path)], timeout=60)
    text = (p.stderr or "") + (p.stdout or "")
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", text)
    if not m:
        raise MediaError(tr("无法读取视频时长，请确认文件完整且格式受支持。"))
    h, mnt, sec = int(m.group(1)), int(m.group(2)), float(m.group(3))
    return h * 3600 + mnt * 60 + sec


def extract_audio(
    video: Path,
    output_wav: Path,
    *,
    duration: float | None = None,
    progress: Callable[[float, str], None] | None = None,
    cancel=None,
) -> Path:
    ffmpeg, _ = require_ffmpeg()
    output_wav.parent.mkdir(parents=True, exist_ok=True)
    total = duration or 0.0
    cmd = [
        str(ffmpeg),
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(video),
        "-vn",
        "-sn",
        "-dn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
        "-progress",
        "pipe:1",
        "-nostats",
        str(output_wav),
    ]
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=CREATE_NO_WINDOW,
    )
    assert proc.stdout is not None
    for line in proc.stdout:
        if cancel is not None and cancel.is_set():
            proc.kill()
            raise InterruptedError(tr("已取消"))
        line = line.strip()
        if line.startswith("out_time_ms=") and total > 0:
            try:
                seconds = int(line.split("=", 1)[1]) / 1_000_000
                if progress:
                    progress(min(1.0, seconds / total), tr("提取音频 {seconds:.0f}/{total:.0f}s", seconds=seconds, total=total))
            except ValueError:
                pass
    _, err = proc.communicate()
    if proc.returncode != 0:
        raise MediaError(tr("FFmpeg 提取音频失败：{error}", error=err.strip()[-800:]))
    if not output_wav.exists() or output_wav.stat().st_size < 44:
        raise MediaError(tr("FFmpeg 未生成有效音频，请检查视频是否包含音轨。"))
    return output_wav


def split_wav(
    wav_path: Path,
    out_dir: Path,
    chunk_seconds: int = 480,
    *,
    progress: Callable[[int, int], None] | None = None,
) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("chunk_*.wav"):
        try:
            old.unlink()
        except OSError:
            pass
    chunk_seconds = max(60, min(1800, int(chunk_seconds)))
    chunks: list[Path] = []
    with wave.open(str(wav_path), "rb") as src:
        channels = src.getnchannels()
        width = src.getsampwidth()
        rate = src.getframerate()
        if channels != 1 or width != 2:
            raise MediaError(tr("内部音频不是 16kHz 单声道 PCM。"))
        frames_per_chunk = rate * chunk_seconds
        total = src.getnframes()
        index = 0
        while True:
            frames = src.readframes(frames_per_chunk)
            if not frames:
                break
            index += 1
            target = out_dir / f"chunk_{index:04d}.wav"
            with wave.open(str(target), "wb") as dst:
                dst.setnchannels(1)
                dst.setsampwidth(2)
                dst.setframerate(rate)
                dst.writeframes(frames)
            chunks.append(target)
            if progress:
                progress(index, max(1, (total + frames_per_chunk - 1) // frames_per_chunk))
            if len(frames) < frames_per_chunk * 2:
                break
    if not chunks:
        raise MediaError(tr("音频为空，无法识别。"))
    return chunks


def chunk_duration(path: Path) -> float:
    try:
        with wave.open(str(path), "rb") as w:
            return w.getnframes() / float(w.getframerate())
    except Exception:
        return 0.0
