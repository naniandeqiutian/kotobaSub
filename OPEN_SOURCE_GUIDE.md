# KotobaSub 开源发布指南（GitHub + Gitee）

这份指南按顺序做完，就能把 KotobaSub 干净地开源，并发布可下载的 Windows 安装包。
命令里尖括号 `<...>` 的部分需要换成你自己的账号或名字。

---

## 1. 先分清两样东西

### 工程文件（源码）

```text
app/
tests/
scripts/            # 只保留环境自举、下载等脚本
resources/          # 图标
docs/screenshots/   # 干净的界面截图
launcher.py
KotobaSub.spec
build.ps1 / setup.ps1 / run_dev.ps1
requirements.txt / requirements-runtime.txt
README.md / README_EN.md / 使用说明.md
LICENSE / THIRD_PARTY_NOTICES.md / OPEN_SOURCE_GUIDE.md
.gitignore
```

这些文件上传到 **Git 仓库**，体积小，别人可以阅读、修改、提 Issue。

### 安装包（发布产物）

```text
KotobaSub-Windows-x64.zip     # 约 1.8GB，含 exe、CUDA、FFmpeg、PySide6
KotobaSub-Windows-x64.sha256.txt
```

它上传到 **GitHub Releases / Gitee 发行版**（或网盘），**不要提交进 Git 仓库**。
模型（约 2.9GB）也不要上传，程序第一次使用时会自动下载。

> Git 仓库里只放“怎么构建”，Release 里放“构建好的程序”。这是开源项目最常见的做法。

---

## 2. 发布前清理个人信息和密钥

工作区里有很多开发产物：`.venv`、`wheels`、`models`、`dist`、`build`、`appdata*`、`packaged_data*`、`test_output`、`test_assets`、`reports`、日志。
它们不应该进入源码仓库。

### 2.1 确认 API Key 不在工程里

- 应用把 Key 保存在运行目录的 `data/config.json` 或 `%LOCALAPPDATA%\KotobaSub\config.json`，并且是 Windows DPAPI 加密的。
- 源码里不应该出现真实 `sk-` Key。
- 截图里不要出现 Key（界面默认是密码框，测试时也不要点“显示”）。
- 测试文件里的 `sk-test`、`sk-legacy` 是假 Key，可以保留。

上传前在干净的源码目录运行：

```powershell
# 搜索 Windows 用户目录路径、常见 Key 形态；再人工检查自己的用户名
git grep -n -I -E "C:\\\\Users\\\\|sk-[A-Za-z0-9_-]{12,}" -- . ":!tests"
```

Windows 下也可以直接：

```powershell
Select-String -Path .\app\*.py,.\docs\*.md,.\README*.md -Pattern "C:\\Users\\|sk-[A-Za-z0-9]{12,}"
```

再搜索你自己的 Windows 用户名、工作区文件夹名，确认没有出现在源码、文档、截图里。

如果命中：

- 个人路径：改成 `D:\Videos\sample.mp4` 这类占位路径；
- 截图：重新截一张干净的；
- 真实 Key：立即在服务商后台删除/重置，**删掉文件里的字符串不能挽回已经泄露的 Key**；
- 日志/配置：直接不复制进源码仓库。

### 2.2 清理 Git 身份

Git 提交会带作者名和邮箱。不要用真实邮箱，建议用 GitHub 的 noreply 邮箱（Gitee 也会显示该邮箱）：

```powershell
git config --global user.name "<你的网名>"
git config --global user.email "<你的 GitHub noreply 邮箱>"
```

GitHub 的 noreply 邮箱在 GitHub Settings → Emails → Keep my email addresses private 中可以看到，形如
`12345678+username@users.noreply.github.com`。

Gitee 使用同一个邮箱也可以；如果你不想暴露任何邮箱，可以为 Gitee 单独设置一个专用别名邮箱。
不要使用包含真实姓名、手机号、QQ 号的用户名。

### 2.3 检查文件清单

准备上传的源码目录里不应包含：

```text
.venv/  wheels/  downloads/  models/  dist/  build/  tools/
appdata*/  packaged_data*/  data/  logs/  reports/  test_output/  test_assets/
*.log  *.srt  *.mp4  *.mkv  *.flac  *.wav  portable.flag  config.json
```

`app/`、`tests/`、`scripts/` 里已有的代码可以保留；测试音频、B 站缓存视频、模型权重和构建缓存都不要上传。

---

## 3. 许可证怎么选、怎么写

这个项目已经采用 **MIT License**（`LICENSE` 文件）。MIT 简单、宽松，允许别人商用、修改、再发布，只要保留版权和许可声明。

需要同时保留：

- `LICENSE`：本项目 MIT；
- `THIRD_PARTY_NOTICES.md`：模型、PySide6、FFmpeg、CTranslate2、faster-whisper、Janome 等第三方许可说明。

特别注意：

- **PySide6 / Qt** 使用 LGPL-3.0，动态链接发布时需保留 Qt 库和许可说明；
- **FFmpeg** 的发布包是 GPL/LGPL 静态构建，分发二进制时需遵守其许可证，保留 `ffmpeg` 的许可文本与源码获取方式说明；
- **Kotoba-Whisper 模型** 为 Apache-2.0，`faster-whisper large-v2` 为 MIT；模型不随源码仓库分发，首次运行自动下载，README 中要写明来源。

如果以后想换许可证，需要所有贡献者同意；现在定 MIT 最简单。

---

## 4. 创建 GitHub 仓库并上传源码

### 4.1 在网页上创建空仓库

1. 登录 GitHub，右上角 `+` → New repository。
2. 名称：`KotobaSub`。
3. 不要勾选 “Add a README / .gitignore / license”，因为本地已经准备好。
4. 创建后得到地址：`https://github.com/<你的用户名>/KotobaSub.git`。

### 4.2 本地初始化并推送

在**干净源码目录**（不是原始工作区！）打开 PowerShell：

```powershell
git init
git branch -M main
git add .
git status
```

`git status` 里确认没有 `.venv`、`models`、`dist`、`appdata`、`config.json`、API Key、视频。

```powershell
git commit -m "Initial release: KotobaSub 2.0.0"
git remote add origin https://github.com/<你的用户名>/KotobaSub.git
git push -u origin main
```

如果 GitHub 要求登录，推荐使用 Git Credential Manager / Personal Access Token，不要把 token 写进命令历史或 README。

---

## 5. 创建 Gitee 仓库并同步

1. 登录 Gitee，新建仓库 `KotobaSub`，同样不要初始化 README。
2. 在本地源码目录添加第二个远程：

```powershell
git remote add gitee https://gitee.com/<你的Gitee用户名>/KotobaSub.git
git push -u gitee main
```

之后每次更新：

```powershell
git push origin main
git push gitee main
```

---

## 6. 发布安装包（Release / 发行版）

### 6.1 版本标签

```powershell
git tag -a v2.0.0 -m "KotobaSub 2.0.0"
git push origin v2.0.0
git push gitee v2.0.0
```

### 6.2 上传 ZIP

- GitHub：仓库页右侧 **Releases** → Draft a new release → 选择 `v2.0.0` → 上传 `KotobaSub-Windows-x64.zip` 和 `KotobaSub-Windows-x64.sha256.txt` → Publish release。
- Gitee：仓库页 **发行版** → 新建发行版 → 选择 `v2.0.0` → 上传相同文件 → 发布。

**注意**：GitHub Release 单个附件上限约 2GiB，本项目的 ZIP 约 1.7–1.9GB，已接近上限。
如果上传失败：

```powershell
# 用 7-Zip 分卷，每卷约 900MB（在 dist 目录执行）
7z a -tzip -mx=1 -v900m KotobaSub-Windows-x64.zip KotobaSub
```

然后把 `KotobaSub-Windows-x64.zip.001`、`.002`、`.003` 一起上传；用户下载后用 7-Zip 解压第一卷。
也可以把完整 ZIP 放到网盘，Release 页面贴下载链接和 SHA-256。

### 6.3 Release 说明模板

```markdown
## KotobaSub 2.0.0

### 新增
- 界面中英文切换
- 日语 / 英语 / 自定义语言识别模型
- 模型管理：下载、导入、删除
- 中文 / English / 日本語翻译目标，单语或双语混合输出
- DeepSeek + 主流 OpenAI 兼容翻译服务商
- 高级设置独立对话框，修复 UI 重叠

### 下载
- `KotobaSub-Windows-x64.zip`（Windows x64，免安装）
- 解压后双击 `KotobaSub.exe`
- 首次使用语言模型会自动下载（约 2.9GB/语言）
- SHA-256：`<把文件哈希粘贴到这里>`

### 说明
- 需要 NVIDIA 显卡驱动；不需要安装完整 CUDA Toolkit
- 翻译需要自己的 API Key，Key 仅保存在本机 DPAPI
- 详细用法见 README
```

---

## 7. README 简介怎么写

README 开头用 3–5 句话回答：**这是什么、给谁用、能做什么、需要什么**。可以这样写：

> KotobaSub 是一个 Windows 桌面字幕工具。导入视频后，它会用本地 GPU 识别日语、英语或你导入的自定义语言，再通过 DeepSeek 或任意 OpenAI 兼容 API 翻译成中文、English、日本語。界面支持中英文切换，模型可以下载、导入和删除；所有识别都在本机完成，只有字幕文本会发送到翻译服务。

然后依次放：

1. 截图
2. 功能列表
3. 系统要求
4. 下载安装
5. 使用步骤（模型、翻译目标、API Key）
6. 支持的服务商
7. 隐私说明
8. 从源码运行
9. 构建
10. 许可证和致谢

本项目的 `README.md` 和 `README_EN.md` 已经按这个结构写好，可以直接用。

---

## 8. 最终发布检查清单

- [ ] 源码目录没有 `.venv`、`wheels`、`models`、`dist`、`build`、`appdata*`、`logs`
- [ ] 没有 `config.json`、API Key、`.env`、真实 sk- 字符串
- [ ] 截图没有本机用户名、个人路径、Key
- [ ] README 中所有路径都是占位路径（`D:\Videos\sample.mp4` 等）
- [ ] `LICENSE` 和 `THIRD_PARTY_NOTICES.md` 存在
- [ ] `git status` 干净，提交作者邮箱为 noreply/专用邮箱
- [ ] GitHub 和 Gitee 都有 `main` 分支
- [ ] Release 上传了 ZIP 和 `.sha256.txt`
- [ ] Release 说明包含版本、变更、下载方式、SHA-256
- [ ] 新用户按 README 步骤在干净目录解压即可启动
- [ ] 发布后检查一次在线仓库的文件列表，确认没有模型/安装包被误提交

## 9. 常见坑

- **把 dist 或 models 提交了**：仓库会变成几个 GB，GitHub 会拒绝；用 `.gitignore` 并确认 `git status`。
- **把 API Key 写进 README/截图**：立即撤销并更换 Key。
- **提交里带真实邮箱**：用 noreply 邮箱；已经推送的提交历史很难彻底清除，最好一开始就设置好。
- **Release 上传超时**：改用 7-Zip 分卷或网盘，同时保留 SHA-256 校验值。
- **只上传 exe**：`KotobaSub.exe` 必须和 `_internal`、`portable.flag` 一起分发，单独 exe 无法运行。
- **模型和安装包放进 Git LFS**：不推荐；Release/网盘更合适。
