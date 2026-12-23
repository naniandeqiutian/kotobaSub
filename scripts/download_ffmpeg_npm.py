import io
import tarfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "tools" / "ffmpeg"
ROOT.mkdir(parents=True, exist_ok=True)
PACKAGES = [
    ("@ffmpeg-installer/win32-x64", "win32-x64-4.1.0.tgz", "ffmpeg.exe"),
    ("@ffprobe-installer/win32-x64", "win32-x64-4.1.0.tgz", "ffprobe.exe"),
]
for pkg, archive, exe in PACKAGES:
    url = f"https://registry.npmmirror.com/{pkg}/-/{archive}"
    print("GET", url, flush=True)
    t = time.time()
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    data = urllib.request.urlopen(req, timeout=120).read()
    print("got", len(data), "bytes in", round(time.time() - t, 1), "s", flush=True)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tf:
        for member in tf.getmembers():
            if member.name.endswith("/" + exe) or member.name == exe:
                src = tf.extractfile(member)
                if src is None:
                    continue
                (ROOT / exe).write_bytes(src.read())
                print("wrote", ROOT / exe, (ROOT / exe).stat().st_size, flush=True)
                break
print("done", flush=True)
