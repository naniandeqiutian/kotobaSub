# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller build: self-contained Windows application folder."""
from pathlib import Path
import sys

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

project = Path(SPECPATH)
site_packages = Path(sys.prefix) / "Lib" / "site-packages"

binaries = []
for package in ("ctranslate2", "av", "onnxruntime"):
    try:
        binaries += collect_dynamic_libs(package)
    except Exception:
        pass

# CUDA runtime + cuBLAS + cuDNN + NVRTC, flat next to the Python DLLs so
# CTranslate2's Windows DLL loader can find them. configure_cuda_dlls() adds
# sys._MEIPASS to the search path before importing ctranslate2.
for component in ("cublas", "cuda_runtime", "cuda_nvrtc", "cudnn"):
    bin_dir = site_packages / "nvidia" / component / "bin"
    for dll in sorted(bin_dir.glob("*.dll")):
        binaries.append((str(dll), "."))

datas = []
for filename in ("ffmpeg.exe", "ffprobe.exe"):
    path = project / "tools" / "ffmpeg" / filename
    if path.exists():
        datas.append((str(path), "tools/ffmpeg"))
for filename in ("icon.png", "icon.ico"):
    path = project / "resources" / filename
    if path.exists():
        datas.append((str(path), "resources"))
datas += collect_data_files("faster_whisper")
datas += collect_data_files("janome")
# Janome loads its sysdic modules from source files next to the package at
# runtime, so the .py files must also be present as data (not only in the PYZ).
_janome_sysdic = site_packages / "janome" / "sysdic"
if _janome_sysdic.exists():
    for py_file in sorted(_janome_sysdic.glob("*.py")):
        datas.append((str(py_file), "janome/sysdic"))
for readme in ("README.md", "README_EN.md", "使用说明.md", "THIRD_PARTY_NOTICES.md", "LICENSE"):
    path = project / readme
    if path.exists():
        datas.append((str(path), "."))

hiddenimports = [
    "app.gui",
    "app.cli",
    "app.selftest",
    "app.pipeline",
    "app.i18n",
    "app.languages",
    "app.providers",
    "app.provider_presets",
    "ctranslate2",
    "av",
    "av.audio",
    "av.video",
    "onnxruntime",
    "onnxruntime.capi._pybind_state",
    "huggingface_hub",
    "tokenizers",
    "janome.tokenizer",
]
hiddenimports += collect_submodules("faster_whisper")
hiddenimports += collect_submodules("janome.sysdic")
hiddenimports += ["janome.tokenizer", "janome.analyzer", "janome.progress"]

excludes = [
    "torch",
    "torchaudio",
    "torchvision",
    "transformers",
    "matplotlib",
    "pandas",
    "scipy",
    "sklearn",
    "IPython",
    "notebook",
    "jupyter",
    "tkinter",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtQml",
    "PySide6.QtQuick",
    "PySide6.QtQuick3D",
    "PySide6.Qt3DCore",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "PySide6.QtBluetooth",
    "PySide6.QtPositioning",
    "PySide6.QtSerialPort",
    "PySide6.QtSql",
    "PySide6.QtTest",
    "pytest",
    "_pytest",
    "pygments",
    "PIL",
    "tensorflow",
]

a = Analysis(
    ["launcher.py"],
    pathex=[str(project)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=1,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="KotobaSub",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(project / "resources" / "icon.ico"),
    version=str(project / "build" / "version_info.txt"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="KotobaSub",
)
