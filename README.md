# KotobaSub

**导入视频 → GPU 识别日语/英语/自定义语言 → 翻译成中文、English 或日本語 → 输出 SRT**

KotobaSub 是一个面向 Windows 的桌面字幕工具，针对 **RTX 4060 Laptop 8GB + 16GB DDR5** 调优：
本地使用 faster-whisper / CTranslate2 做语音识别，再通过 DeepSeek 或其他 OpenAI 兼容 API 翻译字幕。

![KotobaSub 中文界面](docs/screenshots/ui_zh.png)

[English README](README_EN.md) · [开源发布指南](OPEN_SOURCE_GUIDE.md) · [使用说明](使用说明.md)

## 功能

- **界面语言**：中文 / English，一键即时切换，不重启、不丢输入。
- **识别语言**：日语（Kotoba-Whisper v2.1）、英语（faster-whisper large-v2），以及自定义导入的语言模型。
- **模型管理**：查看模型状态/大小、下载、重新下载、导入自定义模型、删除模型。
- **自定义模型**：支持 CTranslate2 / faster-whisper 格式的 Whisper 模型目录，导入时复制到软件管理目录。
- **翻译目标**：中文 / English / 日本語。可选 1 个或 2 个目标；选两个时生成混合双语字幕。
- **翻译服务**：DeepSeek（默认）及主流 OpenAI 兼容接口：OpenAI、OpenRouter、硅基流动、Moonshot/Kimi、智谱 GLM、Groq、xAI、Ollama、LM Studio、自定义。
- **高级设置**：独立对话框，修复旧版内嵌展开时 UI 重叠的问题。
- **输出**：原文、单语译文、混合双语 SRT，UTF-8 BOM。
- **本地识别**：视频/音频不离开本机；只有字幕文本会发送到你选择的翻译服务。
- **隐私**：API Key 使用 Windows DPAPI 加密保存在本机，不写入日志或项目文件。
- **缓存**：音频、识别结果按视频 + 模型 + 语言隔离缓存，切换语言不会误用旧字幕。

## 四个独立设置

| 设置 | 作用 | 选项 |
|---|---|---|
| 界面语言 | 软件显示语言 | 中文 / English |
| 识别模型 | 原声语言与 ASR 模型 | 日语 Kotoba / 英语 large-v2 / 自定义语言 |
| 翻译目标 | 生成哪种字幕译文 | 中文 / English / 日本語，最多两种 |
| 翻译服务 | 调用哪个大模型 API | DeepSeek / OpenAI 兼容服务商 / 本地服务 |

## 识别语言与模型

| 语言 | 模型 | 大小 | 说明 |
|---|---|---|---|
| 日语 | Kotoba-Whisper v2.1 | 约 2.9GB | 日语专用，默认模型 |
| 英语 | faster-whisper large-v2 | 约 2.9GB | 多语言模型，`language=en` |

- 第一次使用某种语言时自动下载对应模型，支持断点续传和镜像（默认 `hf-mirror.com`）。
- 模型下载顺序已修正：Kotoba 缺失的 tokenizer 会优先从镜像上的官方仓库获取，避免卡在直连 `huggingface.co`。
- 日语回退：Kotoba → 降低 batch → large-v2 → CPU。
- 英语回退：large-v2 → 降低 batch → CPU。
- 自定义模型回退：同模型降低 batch → CPU。

### 自定义模型

第一版支持 **CTranslate2 / faster-whisper 格式的 Whisper 模型目录**：

```text
model.bin
config.json
tokenizer.json
vocabulary.json      # 或 vocabulary.txt
```

在「模型管理」→「导入自定义模型」中填写语言显示名、语言代码（如 `fr`、`de`，或自动检测）并选择目录。
模型会被复制到软件管理目录 `models/custom/<id>/`，之后可像内置语言一样选择。删除时只删除软件复制的那一份，不删除原始文件夹。

不支持直接导入 Transformers `safetensors`、GGUF、ONNX 或仓库 ID 自动转换。

## 翻译目标与输出规则

原文始终生成：`视频名.<识别语言>.srt`。

| 识别语言 | 目标选择 | 单独文件 | 主文件 `视频名.srt` |
|---|---|---|---|
| 日语 | 中文 | `.ja.srt`、`.zh.srt` | 日语原文 + 中文 |
| 日语 | English | `.ja.srt`、`.en.srt` | 日语原文 + English |
| 日语 | 中文 + English | `.ja.srt`、`.zh.srt`、`.en.srt` | 中文 + English |
| 英语 | 中文 + 日本語 | `.en.srt`、`.zh.srt`、`.ja.srt` | 中文 + 日本語 |
| 自定义 `fr` | 中文 | `.fr.srt`、`.zh.srt` | 法语原文 + 中文 |

- 只选 1 个目标：主文件 = 原文 + 目标（保持旧版双语习惯）。
- 选 2 个目标：主文件 = 目标1 + 目标2 的混合双语。
- 目标语言不能与识别语言相同，两个目标不能相同；界面会自动禁用/纠正。
- 每种目标语言分别调用一次翻译 API，选两种时费用和耗时约为两倍。
- 勾选「仅生成识别语言字幕」时不调用翻译 API，只输出原文。

## 翻译服务商

所有服务商通过 OpenAI 兼容的 `POST /chat/completions` 调用；不引入各厂家 SDK。

| 预设 | 默认 Base URL | 默认模型 |
|---|---|---|
| DeepSeek | `https://api.deepseek.com` | `deepseek-chat` |
| OpenAI | `https://api.openai.com/v1` | `gpt-4o-mini`（可改） |
| OpenRouter | `https://openrouter.ai/api/v1` | `openai/gpt-4o-mini`（可改） |
| 硅基流动 | `https://api.siliconflow.cn/v1` | 手填或获取列表 |
| Moonshot / Kimi | `https://api.moonshot.cn/v1` | 手填或获取列表 |
| 智谱 GLM | `https://open.bigmodel.cn/api/paas/v4` | 手填或获取列表 |
| Groq | `https://api.groq.com/openai/v1` | 手填或获取列表 |
| xAI Grok | `https://api.x.ai/v1` | 手填或获取列表 |
| Ollama（本地） | `http://localhost:11434/v1` | 本机模型 |
| LM Studio（本地） | `http://localhost:1234/v1` | 本机模型 |
| 自定义（OpenAI 兼容） | 自填 | 自填 |

- 每个服务商独立保存 Base URL、模型和加密后的 API Key，切换不互相覆盖。
- 支持「获取模型列表」（调用 `GET /models`，服务商支持时）和「测试连接」。
- 模型名始终可手动编辑；表里的默认模型只是预设。
- Claude、Gemini 可通过 OpenRouter 等兼容网关使用；不包含 Anthropic / Gemini 原生 API 适配器。
- 对拒绝 `temperature` / `top_p` / `max_tokens` 的模型自动退回最小请求体重试。
- 严格保持字幕行数与编号；格式不符会自动重试、拆批，仍失败则保留已生成的原文。

### 翻译目标提示词

- 中文目标：只输出简体中文。
- English 目标：只输出 English。
- 日本語 目标：只输出日本語。
- 三类提示词都要求：不解释、不添加前后缀、行数/编号一一对应、不合并拆分字幕。

## 界面语言

- 首次启动跟随 Windows 显示语言；已有配置保持原语言。
- 右上角 `中文 / English` 切换立即刷新整个界面并保存设置。
- 已显示的旧日志不重写；切换后新产生的日志、状态、错误使用新语言。
- 模型名、服务商名、文件路径和底层 CUDA 异常保留原文。

## 高级设置

旧版内嵌高级面板已改为独立对话框，避免小屏或 125%/150% 缩放时挤压重叠：

- 音频分段：5 / 8 / 10 分钟
- Beam size：5 / 1
- VAD 静音过滤
- 失败时回退 large-v2（仅日语）
- 字幕最大行宽

翻译服务设置同样使用独立对话框。主窗口左侧内容在高度不足时可滚动，不会重叠。

## 快速开始（发布版）

1. 解压 `KotobaSub-Windows-x64.zip`，双击 `KotobaSub.exe`。
2. 首次使用某种语言时会自动下载对应模型（日语/英语各约 2.9GB）。
3. 选择视频、输出目录、识别模型。
4. 选择第一翻译目标，必要时选择第二翻译目标。
5. 打开「翻译服务…」填写 API Key 并测试连接。
6. 点击「开始生成字幕」。

发布包根目录有 `portable.flag`：配置、缓存、日志和模型默认保存在程序目录；
若程序目录不可写，会自动回退到 `%LOCALAPPDATA%\KotobaSub` 或临时目录。

离线使用：把完整模型放到 `KotobaSub\models\kotoba-v2.1` 或 `KotobaSub\models\large-v2`。

## 从源码运行

要求：Windows 10/11 x64、Python 3.10–3.12、NVIDIA 驱动（建议 551+）、约 12GB 可用磁盘。

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
.\run_dev.ps1
```

`setup.ps1` 创建 `.venv`、安装依赖、下载 FFmpeg、下载 Kotoba 模型并检查 CUDA。

## 命令行

```powershell
# 仅识别，不翻译
.\.venv\Scripts\python.exe -m app.cli -i "D:\Videos\sample.mp4" -o "D:\Subtitles" --no-translate

# 日语识别 + 中文和 English 两个翻译目标 + 自定义 OpenAI 兼容服务
.\.venv\Scripts\python.exe -m app.cli -i "D:\Videos\sample.mp4" -o "D:\Subtitles" `
  --provider custom --base-url "https://api.example.com/v1" --api-model "your-model" `
  --api-key "sk-..." --targets zh,en --json

# 英语识别 + 中文和日本語
.\.venv\Scripts\python.exe -m app.cli -i "D:\Videos\english.mp4" --model large-v2 `
  --provider deepseek --api-key "sk-..." --targets zh,ja
```

窗口版 exe 也支持无界面模式，把结果写入 JSON：

```powershell
KotobaSub.exe --input "D:\Videos\sample.mp4" --output "D:\Subtitles" `
  --provider deepseek --api-key "sk-..." --targets zh,en `
  --summary-json "D:\Subtitles\result.json"
```

自检：

```powershell
KotobaSub.exe --self-test "D:\temp\selftest.json" --require-gpu `
  --smoke-audio "D:\temp\smoke_16k.wav"
```

## 测试

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
```

测试覆盖 i18n 双语、配置/服务商迁移、DPAPI、模型导入/删除、目标语言规则、SRT 混合输出、
翻译提示词/兼容参数回退、管线缓存等。端到端测试使用 `tests/mock_deepseek.py`：

```powershell
python tests\mock_deepseek.py 8765
.\.venv\Scripts\python.exe -m app.cli -i test_assets\sample_ja.mp4 `
  -o test_output --provider custom --base-url http://127.0.0.1:8765/v1 `
  --api-model mock-translator --api-key x --targets zh,en
```

## 目录结构

```text
app/
  main.py            # 入口
  gui.py             # PySide6 界面、模型管理、翻译服务、高级设置对话框
  i18n.py            # 中文/English 语言包
  languages.py       # 语言代码、名称、目标语言
  config.py          # 设置、DPAPI、旧配置迁移
  models.py          # 内置模型、自定义注册表、导入/删除/下载
  providers.py       # 服务商配置、OpenAI 兼容辅助、模型列表
  provider_presets.py
  pipeline.py        # 多语言识别、缓存隔离、多目标翻译、SRT 输出
  asr.py             # faster-whisper GPU 识别
  translate.py       # 多目标严格行对齐翻译
  subtitles.py       # 日语/通用断行、SRT/混合 SRT
  audio.py           # FFmpeg 提取与分段
scripts/             # 环境自举、模型/Wheel 下载
tests/               # 单元测试与 mock OpenAI 服务
KotobaSub.spec       # PyInstaller 配置
OPEN_SOURCE_GUIDE.md # 开源前清理、GitHub/Gitee 上传、Release 教程
```

## 常见问题

**AppData 拒绝访问 / 输出目录不可写**
发布包优先使用程序目录。若仍失败，把软件移到普通用户目录；SRT 输出目录请选择可写目录，
不要直接选只读位置。

**模型下载失败**
默认从 `hf-mirror.com` 下载，支持断点续传。可在高级/配置中换镜像，或把完整模型放进 `models`。

**CUDA 不可用**
更新 NVIDIA 驱动，确认 `nvidia-smi` 正常；程序会自动回退 CPU（较慢）。

**显存不足**
使用「8GB 显存安全」或「长时间视频 · 最稳」，关闭其他占显存的程序。

**翻译失败**
检查 API Key、余额、Base URL 和模型名；用「测试连接」。翻译失败不会删除原文，
成功的目标语言仍会单独保存，但两个目标未全部成功时不会生成混合主文件。

## 许可证

应用代码以 MIT 发布；第三方组件见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
发布二进制前请阅读 [OPEN_SOURCE_GUIDE.md](OPEN_SOURCE_GUIDE.md)。
