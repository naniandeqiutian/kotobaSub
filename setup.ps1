param(
    [switch]$SkipModel,
    [switch]$ForcePip
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

Write-Host "=== KotobaSub 环境自举 ===" -ForegroundColor Cyan

# 1. Python
$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python) {
    throw "未找到 Python。请安装 Python 3.10-3.12 x64（https://www.python.org/downloads/windows/），并勾选 Add to PATH。"
}
$version = & python -c "import sys; print('.'.join(map(str, sys.version_info[:2])))"
Write-Host "Python $version"
if (-not ($version -match '^3\.(10|11|12)$')) {
    throw "需要 Python 3.10/3.11/3.12，当前为 $version。"
}

# 2. venv
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "创建虚拟环境 .venv ..."
    & python -m venv .venv
}
$py = Join-Path $Root ".venv\Scripts\python.exe"

# 3. 依赖：优先使用已下载的 wheels，便于国内网络/离线安装
$wheels = Get-ChildItem (Join-Path $Root "wheels") -Filter *.whl -ErrorAction SilentlyContinue
if ($wheels -and -not $ForcePip) {
    Write-Host "从本地 wheels 安装 ($($wheels.Count) 个 wheel) ..."
    & $py -m pip install --no-index --no-deps @($wheels.FullName)
    if ($LASTEXITCODE -ne 0) { throw "本地 wheel 安装失败。" }
    & $py -m pip check
    if ($LASTEXITCODE -ne 0) { throw "依赖不完整。请运行 scripts\fetch_mirror_wheels.py 和 scripts\fetch_cuda_wheels.py 补齐 wheels。" }
} else {
    Write-Host "从 PyPI 安装依赖 ..."
    & $py -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw "pip 安装失败。可先运行 scripts\fetch_mirror_wheels.py 与 scripts\fetch_cuda_wheels.py 下载 wheel。" }
}

# 4. FFmpeg
if (-not (Test-Path "tools\ffmpeg\ffmpeg.exe")) {
    Write-Host "下载 FFmpeg/ffprobe ..."
    & python scripts\download_ffmpeg_npm.py
    if ($LASTEXITCODE -ne 0) { throw "FFmpeg 下载失败。" }
}

# 5. CUDA 检查
Write-Host "检查 CUDA ..."
& $py -c "import sys; from app.system import gpu_info; import json; print(json.dumps(gpu_info(), ensure_ascii=False, indent=2))"
if ($LASTEXITCODE -ne 0) { throw "CUDA/ctranslate2 检查失败。" }

# 6. 模型
if (-not $SkipModel) {
    & $py scripts\bootstrap_model.py
    if ($LASTEXITCODE -ne 0) { throw "模型下载失败。可重试，支持断点续传。" }
} else {
    Write-Host "已跳过模型下载 (-SkipModel)。"
}

Write-Host ""
Write-Host "=== 环境就绪 ===" -ForegroundColor Green
Write-Host "启动 GUI： .\run_dev.ps1"
Write-Host "运行测试： .\.venv\Scripts\python.exe -m pytest tests -q"
Write-Host "打包 exe： .\build.ps1"
