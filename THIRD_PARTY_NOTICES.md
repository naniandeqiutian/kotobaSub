# 第三方组件与许可

KotobaSub 的应用代码以 MIT 发布。发布包还包含以下组件：

## 模型

- **Kotoba-Whisper v2.1**
  - 来源：`kotoba-tech/kotoba-whisper-v2.1`（Apache-2.0）
  - CTranslate2 转换：`CheshireCC/kotoba-whisper-v2.1-faster`（Apache-2.0）
  - 用途：日语语音识别。模型在首次运行时下载，不随 exe 分发。
- **faster-whisper large-v2**
  - 来源：`Systran/faster-whisper-large-v2`（MIT）
  - 用途：英语识别模型，同时作为 Kotoba 加载失败或显存不足时的回退模型。
- **用户自定义模型**
  - 由用户自行导入的 CTranslate2 / faster-whisper 格式模型；其许可与合规责任由用户自行确认。
  - 应用只复制到本地管理目录，不上传、不再分发该模型。

## Python 运行时与库

- **faster-whisper** — MIT
- **CTranslate2** — MIT
- **PyAV / FFmpeg libraries** — LGPL/GPL（随 PyAV wheel）
- **ONNX Runtime** — MIT
- **PySide6 / Qt** — LGPL-3.0（动态链接；发布包内保留 Qt 库）
- **requests** — Apache-2.0
- **Hugging Face Hub** — Apache-2.0
- **NumPy** — BSD-3-Clause
- **Pillow** — HPND
- **Janome** — Apache-2.0（日语分词；打包时包含其词典源文件）
- **NVIDIA CUDA runtime / cuBLAS / cuDNN / NVRTC** — NVIDIA CUDA Toolkit EULA
  （通过 PyPI wheel 分发；仅用于本机 GPU 推理）

## 可执行工具

- **FFmpeg / ffprobe** — 取自 `@ffmpeg-installer` 与 `@ffprobe-installer` 的 Windows
  静态构建，遵循其 GPL/LGPL 许可。发布包内保留原始二进制，未修改。
- **PyInstaller** — GPL-2.0 with exception（仅用于打包，不改变应用代码许可）。

## 翻译服务

- 应用默认支持 **DeepSeek API**，并兼容 OpenAI Chat Completions 格式的第三方服务
  （OpenAI、OpenRouter、SiliconFlow、Moonshot、Zhipu GLM、Groq、xAI、Ollama、LM Studio 等）。
- 各服务由用户自行申请 Key / 启动本地服务，按其各自服务条款计费与使用。
- 应用只发送待翻译的字幕文本，不发送视频或音频。
- 应用不包含上述服务商的 SDK 或模型权重，仅使用公开的 HTTP 兼容接口。

如对再分发有合规要求，请保留本文件与所用组件的许可文本；发布二进制前请同时阅读 `OPEN_SOURCE_GUIDE.md`。
