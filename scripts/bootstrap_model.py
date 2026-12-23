"""Download the Kotoba-Whisper v2.1 CT2 model with progress."""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.models import MODELS, ensure_model, is_complete, model_dir


def main() -> int:
    spec = MODELS["kotoba-v2.1"]
    directory = model_dir(spec)
    print(f"模型目录：{directory}")
    if is_complete(spec, directory):
        print("模型已完整，无需下载。")
        return 0
    last = 0.0

    def progress(done: int, total: int, name: str) -> None:
        nonlocal last
        now = time.time()
        if now - last < 1.0 and done < total:
            return
        last = now
        if total:
            print(f"\r  {name}: {done/1048576:.0f}/{total/1048576:.0f} MB ({done*100/total:.1f}%)", end="", flush=True)
        else:
            print(f"\r  {name}: {done/1048576:.0f} MB", end="", flush=True)

    print("开始下载 Kotoba-Whisper v2.1（约 2.9GB，可断点续传）...")
    ensure_model(
        spec,
        endpoint="https://hf-mirror.com",
        progress=progress,
        log=lambda m: print("\n" + m, flush=True),
    )
    print("\n完成。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
