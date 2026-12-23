param(
    [switch]$SkipTests
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    & (Join-Path $Root "setup.ps1") -SkipModel
}
$py = Join-Path $Root ".venv\Scripts\python.exe"

if (-not $SkipTests) {
    Write-Host "=== 运行测试 ===" -ForegroundColor Cyan
    & $py -m pytest tests -q
    if ($LASTEXITCODE -ne 0) { throw "测试失败，停止打包。" }
}

Write-Host "=== PyInstaller 打包 ===" -ForegroundColor Cyan
& $py -m PyInstaller --noconfirm --clean KotobaSub.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller 打包失败。" }

$dist = Join-Path $Root "dist\KotobaSub"
Copy-Item README.md, README_EN.md, 使用说明.md, THIRD_PARTY_NOTICES.md, OPEN_SOURCE_GUIDE.md, LICENSE, BUILD_INFO.txt -Destination $dist -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force -Path (Join-Path $dist "models"), (Join-Path $dist "docs\screenshots") | Out-Null
New-Item -ItemType File -Force -Path (Join-Path $dist "portable.flag") | Out-Null
Copy-Item (Join-Path $Root "docs\screenshots\*") (Join-Path $dist "docs\screenshots") -Force -ErrorAction SilentlyContinue
@"
把完整模型放在这里可离线运行：
  models\kotoba-v2.1\model.bin   （日语 Kotoba-Whisper v2.1）
  models\large-v2\model.bin      （英语 faster-whisper large-v2，同时是日语回退模型）
不放置时，程序首次使用对应语言时会自动下载到本目录（可写时）。
"@ | Set-Content -Encoding UTF8 (Join-Path $dist "models\README.txt")

Write-Host ""
Write-Host "=== 打包完成 ===" -ForegroundColor Green
Write-Host "exe: $dist\KotobaSub.exe"
Write-Host "自检： $dist\KotobaSub.exe --self-test D:\temp\selftest.json --require-gpu"
