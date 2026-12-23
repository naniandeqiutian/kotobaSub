# KotobaSub

**Import a video → GPU speech recognition (Japanese / English / custom languages) → translate into Chinese, English or Japanese → export SRT**

KotobaSub is a Windows desktop subtitle tool tuned for an **RTX 4060 Laptop 8GB + 16GB DDR5** machine.
Speech recognition runs locally with faster-whisper / CTranslate2; translation uses DeepSeek or any
OpenAI-compatible chat API.

![KotobaSub English UI](docs/screenshots/ui_en.png)

[中文 README](README.md) · [Open-source release guide](OPEN_SOURCE_GUIDE.md) (Chinese)

## Features

- **UI language**: Chinese / English, switched instantly without restarting or losing input.
- **Recognition languages**: Japanese (Kotoba-Whisper v2.1), English (faster-whisper large-v2), and custom imported models.
- **Model manager**: view status/size, download, redownload, import and delete models.
- **Custom models**: CTranslate2 / faster-whisper Whisper model folders; imports are copied to the managed app folder.
- **Translation targets**: Simplified Chinese / English / Japanese. Choose one or two targets; two targets produce a mixed bilingual SRT.
- **Translation providers**: DeepSeek (default) plus mainstream OpenAI-compatible services: OpenAI, OpenRouter, SiliconFlow, Moonshot/Kimi, Zhipu GLM, Groq, xAI, Ollama, LM Studio, and a custom endpoint.
- **Advanced settings**: a separate dialog fixes the old inline-panel overlap problem.
- **Outputs**: source SRT, per-target SRTs, and a mixed SRT, all UTF-8 with BOM.
- **Privacy**: video/audio never leaves the machine; only subtitle text is sent to the selected translation service. API keys are encrypted with Windows DPAPI and never written to logs or the repo.
- **Cache isolation**: audio/transcripts are cached per video + model + language, so switching languages never reuses the wrong subtitles.

## Four independent settings

| Setting | Purpose | Options |
|---|---|---|
| UI language | App display language | 中文 / English |
| Recognition model | Source language + ASR model | Japanese Kotoba / English large-v2 / custom language |
| Translation targets | Languages to generate | Chinese / English / Japanese, up to two |
| Translation service | Which LLM API to call | DeepSeek / OpenAI-compatible provider / local service |

## Recognition languages and models

| Language | Model | Size | Notes |
|---|---|---|---|
| Japanese | Kotoba-Whisper v2.1 | ~2.9GB | Japanese-specialised default |
| English | faster-whisper large-v2 | ~2.9GB | multilingual, `language=en` |

- The model for a language is downloaded automatically the first time that language is used, with resume support and `hf-mirror.com` by default.
- The downloader was fixed so missing Kotoba tokenizer files are fetched from the official repo on the mirror **before** trying direct `huggingface.co`.
- Japanese fallback: Kotoba → lower batch → large-v2 → CPU.
- English fallback: large-v2 → lower batch → CPU.
- Custom fallback: same model with lower batch → CPU.

### Custom models

The first version supports **CTranslate2 / faster-whisper Whisper model folders** containing:

```text
model.bin
config.json
tokenizer.json
vocabulary.json      # or vocabulary.txt
```

Open **Model manager → Import custom model…**, enter a display language name, choose a Whisper
language code (e.g. `fr`, `de`, or auto detect), and select the folder. The model is copied to the
app-managed `models/custom/<id>/` folder. Deleting it removes only the app's copy, never the original folder.

Not supported: direct Transformers `safetensors`, GGUF, ONNX, or automatic Hub repo conversion.

## Translation targets and outputs

The source SRT is always written as `video.<source-language>.srt`.

| Source | Targets | Separate files | Main file `video.srt` |
|---|---|---|---|
| Japanese | Chinese | `.ja.srt`, `.zh.srt` | Japanese + Chinese |
| Japanese | English | `.ja.srt`, `.en.srt` | Japanese + English |
| Japanese | Chinese + English | `.ja.srt`, `.zh.srt`, `.en.srt` | Chinese + English |
| English | Chinese + Japanese | `.en.srt`, `.zh.srt`, `.ja.srt` | Chinese + Japanese |
| Custom `fr` | Chinese | `.fr.srt`, `.zh.srt` | French + Chinese |

- One target: the main file contains source + target (preserves the old bilingual behaviour).
- Two targets: the main file contains target 1 + target 2.
- A target equal to the source is disabled; the two targets must differ.
- Each target is a separate API pass. Two targets cost roughly twice as much/time.
- Check “Only generate source-language subtitles” to skip translation and only write the source SRT.

## Translation providers

All providers are called through the OpenAI-compatible `POST /chat/completions` API; no vendor SDKs are bundled.

| Preset | Default Base URL | Default model |
|---|---|---|
| DeepSeek | `https://api.deepseek.com` | `deepseek-chat` |
| OpenAI | `https://api.openai.com/v1` | `gpt-4o-mini` (editable) |
| OpenRouter | `https://openrouter.ai/api/v1` | `openai/gpt-4o-mini` (editable) |
| SiliconFlow | `https://api.siliconflow.cn/v1` | enter / fetch list |
| Moonshot / Kimi | `https://api.moonshot.cn/v1` | enter / fetch list |
| Zhipu GLM | `https://open.bigmodel.cn/api/paas/v4` | enter / fetch list |
| Groq | `https://api.groq.com/openai/v1` | enter / fetch list |
| xAI Grok | `https://api.x.ai/v1` | enter / fetch list |
| Ollama (local) | `http://localhost:11434/v1` | local model |
| LM Studio (local) | `http://localhost:1234/v1` | local model |
| Custom (OpenAI-compatible) | user supplied | user supplied |

- Each provider keeps its own Base URL, model and DPAPI-encrypted API key.
- **Fetch models** calls `GET /models` when supported; **Test connection** validates the key/model/URL.
- Model names are always editable.
- Claude and Gemini can be used through OpenRouter or another compatible gateway; native Anthropic/Gemini adapters are not included.
- If a model rejects `temperature` / `top_p` / `max_tokens`, the client retries with a minimal payload.
- Line count and ids are strictly validated; bad output is retried, split into halves, and on failure the source SRT is preserved.

## UI language

- First launch follows the Windows display language; existing settings keep their language.
- The `中文 / English` switch at the top-right updates the UI immediately and saves the choice.
- Old log lines are not rewritten; new logs, status and errors use the new language.
- Model names, provider names, file paths and raw CUDA errors stay untranslated.

## Advanced settings

The old inline panel is replaced by a standalone dialog to avoid overlap on small screens or at 125%/150% scaling:

- audio chunk length: 5 / 8 / 10 minutes
- Beam size: 5 / 1
- VAD silence filtering
- fallback to large-v2 (Japanese only)
- maximum subtitle line width

The left column can scroll when the window is short, so controls never overlap.

## Quick start (release build)

1. Extract `KotobaSub-Windows-x64.zip` and double-click `KotobaSub.exe`.
2. The model for the selected language downloads on first use (about 2.9GB each for Japanese/English).
3. Choose the video, output folder and recognition model.
4. Pick the primary translation target and optionally a secondary target.
5. Open **Translation service…**, enter the API key and test the connection.
6. Click **Start generating subtitles**.

`portable.flag` makes the app keep config/cache/logs/models in the app folder. If the folder is not writable, the app falls back to `%LOCALAPPDATA%\KotobaSub` or the temp folder.

Offline: place complete models in `KotobaSub\models\kotoba-v2.1` or `KotobaSub\models\large-v2`.

## Run from source

Requirements: Windows 10/11 x64, Python 3.10–3.12, NVIDIA driver (551+ recommended), ~12GB free disk.

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
.\run_dev.ps1
```

## Command line

```powershell
# Source subtitles only
.\.venv\Scripts\python.exe -m app.cli -i "D:\Videos\sample.mp4" -o "D:\Subtitles" --no-translate

# Japanese ASR + Chinese and English targets + custom OpenAI-compatible provider
.\.venv\Scripts\python.exe -m app.cli -i "D:\Videos\sample.mp4" -o "D:\Subtitles" `
  --provider custom --base-url "https://api.example.com/v1" --api-model "your-model" `
  --api-key "sk-..." --targets zh,en --json

# English ASR + Chinese and Japanese targets
.\.venv\Scripts\python.exe -m app.cli -i "D:\Videos\english.mp4" --model large-v2 `
  --provider deepseek --api-key "sk-..." --targets zh,ja
```

The windowed exe supports headless mode too:

```powershell
KotobaSub.exe --input "D:\Videos\sample.mp4" --output "D:\Subtitles" `
  --provider deepseek --api-key "sk-..." --targets zh,en `
  --summary-json "D:\Subtitles\result.json"
```

Self-test:

```powershell
KotobaSub.exe --self-test "D:\temp\selftest.json" --require-gpu `
  --smoke-audio "D:\temp\smoke_16k.wav"
```

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
```

Coverage includes i18n, settings/provider migration, DPAPI, custom model import/delete, target-language
rules, mixed SRT output, translation prompts/parameter fallback and cache keys. End-to-end tests use
`tests/mock_deepseek.py`, an OpenAI-compatible mock server.

## Project layout

```text
app/                  # source code
scripts/              # environment bootstrap and download helpers
tests/                # unit tests + mock OpenAI server
KotobaSub.spec        # PyInstaller spec
OPEN_SOURCE_GUIDE.md  # cleanup, GitHub/Gitee upload and release tutorial
```

## Troubleshooting

- **AppData access denied / output folder not writable**: the release prefers the app folder. Move the app to a normal user folder and choose a writable output folder.
- **Model download fails**: mirror downloads support resume; set `HF_ENDPOINT` or place a complete model under `models`.
- **CUDA unavailable**: update the NVIDIA driver and verify `nvidia-smi`; the app falls back to CPU.
- **Out of memory**: use “8GB VRAM safe” or “Long videos · most stable”.
- **Translation fails**: check key/balance/Base URL/model with **Test connection**. The source SRT is kept; successful targets are still written individually, while a two-target mixed file is only produced when both targets succeed.

## License

Application code is MIT-licensed. Third-party components are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
Read [OPEN_SOURCE_GUIDE.md](OPEN_SOURCE_GUIDE.md) before publishing binaries.
