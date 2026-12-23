"""Resumable Hugging Face model downloader (works with hf-mirror.com).

Usage:
  python scripts/download_hf_model.py --repo CheshireCC/kotoba-whisper-v2.1-faster --dest models/kotoba-v2.1-ct2

Only uses the Python standard library so it works before venv setup.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

FILES = [
    "config.json",
    "generation_config.json",
    "model.bin",
    "preprocessor_config.json",
    "tokenizer.json",
    "vocabulary.json",
    "normalizer.json",
    "special_tokens_map.json",
    "tokenizer_config.json",
    "vocab.json",
    "added_tokens.json",
]


def human(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.1f}{unit}"
        n /= 1024
    return f"{n}B"


def head_size(url: str) -> int | None:
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            v = r.headers.get("content-length")
            return int(v) if v else None
    except Exception:
        return None


def download(url: str, dest: Path, expected: int | None, retries: int = 8) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    attempt = 0
    while True:
        attempt += 1
        have = part.stat().st_size if part.exists() else 0
        if expected is not None and have == expected:
            if dest.exists():
                dest.unlink()
            part.replace(dest)
            print(f"OK {dest.name} {human(have)}", flush=True)
            return
        if expected is not None and have > expected:
            part.unlink(missing_ok=True)
            have = 0
        headers = {"User-Agent": "Mozilla/5.0"}
        if have:
            headers["Range"] = f"bytes={have}-"
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                mode = "ab" if have and r.status == 206 else "wb"
                if mode == "wb":
                    have = 0
                total = expected
                if total is None:
                    cr = r.headers.get("content-range", "")
                    total = int(cr.split("/")[-1]) if "/" in cr else None
                t0 = time.time()
                with open(part, mode) as f:
                    while True:
                        chunk = r.read(1024 * 1024)
                        if not chunk:
                            break
                        f.write(chunk)
                        have += len(chunk)
                        if have % (32 * 1024 * 1024) < 1024 * 1024:
                            speed = (have / 1048576) / max(0.1, time.time() - t0)
                            pct = f" {have * 100 / total:.1f}%" if total else ""
                            print(f"  {dest.name}: {human(have)}{pct} @ {speed:.1f}MB/s", flush=True)
                if total is None or have >= total:
                    if dest.exists():
                        dest.unlink()
                    part.replace(dest)
                    print(f"OK {dest.name} {human(have)}", flush=True)
                    return
        except urllib.error.HTTPError as e:
            if e.code == 416 and expected and have == expected:
                part.replace(dest)
                return
            if e.code in (401, 403):
                raise RuntimeError(f"HTTP {e.code} for {url}; repo may be gated") from e
            print(f"  retry {attempt}/{retries} HTTP {e.code}", flush=True)
        except Exception as e:
            print(f"  retry {attempt}/{retries} {type(e).__name__}: {e}", flush=True)
        if attempt >= retries:
            raise RuntimeError(f"failed to download {url}")
        time.sleep(min(30, 2 * attempt))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default="CheshireCC/kotoba-whisper-v2.1-faster")
    ap.add_argument("--dest", required=True)
    ap.add_argument("--endpoint", default=os.environ.get("HF_ENDPOINT", "https://hf-mirror.com"))
    ap.add_argument("--only", nargs="*", help="optional subset of filenames")
    args = ap.parse_args()
    dest = Path(args.dest).resolve()
    dest.mkdir(parents=True, exist_ok=True)
    files = args.only or FILES
    manifest = {}
    for name in files:
        url = f"{args.endpoint.rstrip('/')}/{args.repo}/resolve/main/{name}"
        target = dest / name
        expected = head_size(url)
        if expected is None and target.exists():
            print(f"OK {name} (cached)", flush=True)
            manifest[name] = target.stat().st_size
            continue
        print(f"GET {name} ({human(expected) if expected else 'unknown'})", flush=True)
        download(url, target, expected)
        manifest[name] = target.stat().st_size
    (dest / "download_manifest.json").write_text(
        json.dumps({"repo": args.repo, "endpoint": args.endpoint, "files": manifest}, indent=2),
        encoding="utf-8",
    )
    print(f"DONE {dest}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
