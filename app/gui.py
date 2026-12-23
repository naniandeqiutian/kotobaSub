"""PySide6 desktop interface for KotobaSub (v3, bilingual UI)."""
from __future__ import annotations

import os
import sys
import threading
import time
import traceback
from pathlib import Path

from PySide6.QtCore import QEventLoop, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QScrollArea,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QProgressDialog,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from . import APP_NAME, __version__
from .config import PRESETS, Settings, dpapi_decrypt, dpapi_encrypt
from .downloader import human_size
from .i18n import SUPPORTED_LANGUAGES, is_english, set_language, system_ui_language, tr
from .languages import (
    TARGET_LANGUAGES,
    WHISPER_CODES,
    code_display,
    is_valid_language_code,
    language_name,
    normalize_language_code,
    target_display_name,
)
from .models import (
    MODELS,
    ModelEntry,
    all_entries,
    custom_root,
    delete_model,
    download_builtin_model,
    entry_language_label,
    get_entry,
    import_custom_model,
    is_complete as builtin_complete,
    model_dir,
    models_root,
    validate_custom_dir,
)
from .paths import find_ffmpeg, logs_dir, open_folder, resource_path, setup_logging
from .pipeline import CancelledError, PipelineOptions, PipelineResult, run_pipeline
from .provider_presets import PROVIDER_PRESETS, merged_provider_profiles
from .providers import (
    ProviderError,
    fetch_models,
    get_provider_key,
    provider_label,
    resolve_provider,
)
from .system import gpu_info
from .translate import ChatTranslator


def _video_filter() -> str:
    if is_english():
        return "Video files (*.mp4 *.mkv *.mov *.avi *.webm *.flv *.wmv *.m4v *.ts *.mts *.m2ts);;All files (*.*)"
    return "视频文件 (*.mp4 *.mkv *.mov *.avi *.webm *.flv *.wmv *.m4v *.ts *.mts *.m2ts);;所有文件 (*.*)"


QSS = """
* { font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif; }
QMainWindow, QDialog, QWidget#Root { background: #0b1220; color: #e6edf7; }
QFrame#Card { background: #121c2d; border: 1px solid #22314a; border-radius: 16px; }
QFrame#SoftCard { background: #0f1828; border: 1px solid #1d2a40; border-radius: 12px; }
QLabel { color: #e6edf7; background: transparent; }
QLabel#Muted { color: #8fa3bf; }
QLabel#Section { color: #a9bad3; font-size: 12px; font-weight: 700; letter-spacing: 1px; }
QLabel#Percent { color: #f2f7ff; font-size: 40px; font-weight: 800; }
QLabel#Stage { color: #d9e5f6; font-size: 14px; font-weight: 600; }
QLabel#Title { color: #f6f9ff; font-size: 27px; font-weight: 800; }
QLabel#Subtitle { color: #8fa3bf; font-size: 12px; }
QLabel#BrandBadge { background: #173d36; color: #56e1b6; border: 1px solid #2b6b5b;
    border-radius: 13px; font-size: 23px; font-weight: 800; }
QLabel#Chip { background: #0f2a24; color: #64e6bd; border: 1px solid #24594c;
    border-radius: 10px; padding: 6px 12px; font-size: 11px; font-weight: 600; }
QLabel#ChipWarn { background: #2c2316; color: #ffc56b; border: 1px solid #5b4520;
    border-radius: 10px; padding: 6px 12px; font-size: 11px; font-weight: 600; }
QLabel#PillIdle { background: #1a2639; color: #9fb2cb; border-radius: 9px;
    padding: 5px 11px; font-size: 11px; font-weight: 700; }
QLabel#PillRun { background: #133a32; color: #5fe3b8; border-radius: 9px;
    padding: 5px 11px; font-size: 11px; font-weight: 700; }
QLabel#PillDone { background: #1a3a2a; color: #79ee9f; border-radius: 9px;
    padding: 5px 11px; font-size: 11px; font-weight: 700; }
QLabel#PillError { background: #3a1e24; color: #ff8d9c; border-radius: 9px;
    padding: 5px 11px; font-size: 11px; font-weight: 700; }
QLineEdit, QComboBox, QSpinBox {
    background: #0c1524; color: #e6edf7; border: 1px solid #263754;
    border-radius: 9px; padding: 9px 11px; min-height: 20px;
    selection-background-color: #2d6a5c;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus { border: 1px solid #3ddbad; }
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled { color: #667b96; background: #101a2a; }
QLineEdit#PathEdit { color: #cfdcee; }
QComboBox::drop-down { border: none; width: 28px; }
QComboBox QAbstractItemView { background: #111d2f; color: #e6edf7; border: 1px solid #2a3d5c;
    selection-background-color: #1f5d50; padding: 4px; }
QPushButton { background: #17243a; color: #dce8f8; border: 1px solid #2b3f5f;
    border-radius: 9px; padding: 9px 15px; font-weight: 600; }
QPushButton:hover { background: #1d2e49; border-color: #3b567d; }
QPushButton:pressed { background: #142136; }
QPushButton:disabled { color: #5f728c; background: #111a29; border-color: #1d2a40; }
QPushButton#Primary { background: #3ddbad; color: #062019; border: none; border-radius: 11px;
    padding: 13px 20px; font-size: 14px; font-weight: 800; }
QPushButton#Primary:hover { background: #55e8bd; }
QPushButton#Primary:pressed { background: #2fc79c; }
QPushButton#Primary:disabled { background: #1d3e35; color: #6d9b8b; }
QPushButton#Ghost { background: transparent; border: 1px solid #293b58; color: #a9bad3; }
QPushButton#Ghost:hover { background: #162238; color: #dce8f8; }
QPushButton#Danger { background: #3a1d24; border: 1px solid #6b2e39; color: #ff9cab; }
QPushButton#Danger:hover { background: #4a232c; }
QToolButton { background: transparent; color: #8fa3bf; border: none; padding: 4px 6px; }
QToolButton:hover { color: #56e1b6; }
QProgressBar { background: #0a1321; border: 1px solid #1e2c43; border-radius: 6px; text-align: center; color: transparent; }
QProgressBar::chunk { background: #3ddbad; border-radius: 5px; }
QPlainTextEdit { background: #0a1220; color: #b8c9df; border: 1px solid #1d2a40;
    border-radius: 10px; padding: 8px; font-family: "Cascadia Mono", "Consolas", monospace;
    font-size: 11px; selection-background-color: #24594c; }
QCheckBox { color: #b9c9de; spacing: 8px; }
QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid #334b70; border-radius: 4px; background: #0c1524; }
QCheckBox::indicator:checked { background: #3ddbad; border-color: #3ddbad; }
QFrame#Divider { background: #1e2c43; max-height: 1px; min-height: 1px; border: none; }
QTableWidget { background: #0c1524; color: #e6edf7; border: 1px solid #22314a; border-radius: 10px;
    gridline-color: #1c2a40; selection-background-color: #1f5d50; selection-color: #ffffff; }
QHeaderView::section { background: #111d2f; color: #9fb2cb; border: none; padding: 7px; font-weight: 700; }
QToolTip { background: #16243a; color: #e6edf7; border: 1px solid #2b3f5f; padding: 6px; }
QScrollArea { border: none; background: transparent; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: #0c1524; width: 10px; margin: 0; border-radius: 5px; }
QScrollBar::handle:vertical { background: #2a3d5c; border-radius: 5px; min-height: 32px; }
QScrollBar::handle:vertical:hover { background: #3b567d; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
"""


def _icon() -> QIcon:
    path = resource_path("resources", "icon.png")
    if path.exists():
        return QIcon(str(path))
    pix = QPixmap(64, 64)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor("#3ddbad"))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(2, 2, 60, 60, 16, 16)
    p.setPen(QColor("#062019"))
    p.setFont(QFont("Microsoft YaHei UI", 28, QFont.Bold))
    p.drawText(pix.rect(), Qt.AlignCenter, "言")
    p.end()
    return QIcon(pix)


def _status_text(entry: ModelEntry) -> str:
    if entry.spec is not None:
        directory = entry.directory or model_dir(entry.spec)
        if builtin_complete(entry.spec, directory):
            model_bin = directory / "model.bin"
            return tr("已就绪 · {size}", size=human_size(model_bin.stat().st_size))
        part = directory / "model.bin.part"
        if part.exists():
            return tr("下载中断 · {size}", size=human_size(part.stat().st_size))
        return tr("首次使用需下载")
    if entry.directory and not validate_custom_dir(entry.directory):
        return tr("已就绪 · {size}", size=human_size(entry.size_bytes))
    return tr("模型文件缺失")


def _entry_size_text(entry: ModelEntry) -> str:
    size = entry.size_bytes
    if entry.spec is not None and not entry.is_complete:
        size = entry.spec.size
    return human_size(size)


# ---------------------------------------------------------------------------
# Background workers
# ---------------------------------------------------------------------------
class EnvWorker(QThread):
    done = Signal(dict)

    def run(self) -> None:
        try:
            self.done.emit(gpu_info())
        except Exception as exc:
            self.done.emit({"cuda_available": False, "name": tr("检测失败"), "error": str(exc)})


class PipelineWorker(QThread):
    progress = Signal(int, str)
    log = Signal(str)
    success = Signal(object)
    failure = Signal(str, str)
    cancelled = Signal()

    def __init__(self, options: PipelineOptions):
        super().__init__()
        self.options = options

    def run(self) -> None:
        try:
            result = run_pipeline(
                self.options,
                progress=lambda p, m: self.progress.emit(int(p), m),
                log=lambda m: self.log.emit(m),
            )
            self.success.emit(result)
        except CancelledError:
            self.cancelled.emit()
        except Exception as exc:
            details = traceback.format_exc()
            try:
                setup_logging().error("Pipeline failed\n%s", details)
            except Exception:
                pass
            self.failure.emit(f"{type(exc).__name__}: {exc}", details)


class ProviderTestWorker(QThread):
    ok = Signal(str)
    failed = Signal(str)

    def __init__(self, key, base_url, model, provider_name, target_language):
        super().__init__()
        self.key = key
        self.base_url = base_url
        self.model = model
        self.provider_name = provider_name
        self.target_language = target_language

    def run(self) -> None:
        try:
            translator = ChatTranslator(
                self.key,
                base_url=self.base_url,
                model=self.model,
                provider_name=self.provider_name,
                max_retries=1,
            )
            self.ok.emit(translator.test_connection(self.target_language))
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class FetchModelsWorker(QThread):
    ok = Signal(list)
    failed = Signal(str)

    def __init__(self, base_url, key):
        super().__init__()
        self.base_url = base_url
        self.key = key

    def run(self) -> None:
        try:
            self.ok.emit(fetch_models(self.base_url, self.key))
        except Exception as exc:
            self.failed.emit(str(exc))


class ModelDownloadWorker(QThread):
    progress = Signal(int, int, str)
    success = Signal(str)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, model_id: str, endpoint: str, cancel: threading.Event):
        super().__init__()
        self.model_id = model_id
        self.endpoint = endpoint
        self.cancel = cancel

    def run(self) -> None:
        try:
            path = download_builtin_model(
                self.model_id,
                endpoint=self.endpoint,
                progress=lambda d, t, n: self.progress.emit(d, t, n),
                cancel=self.cancel,
            )
            self.success.emit(str(path))
        except InterruptedError:
            self.cancelled.emit()
        except Exception as exc:
            self.failed.emit(str(exc))


class ModelImportWorker(QThread):
    progress = Signal(int, int)
    success = Signal(object)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, source: Path, name: str, language_code: str, cancel: threading.Event):
        super().__init__()
        self.source = source
        self.name = name
        self.language_code = language_code
        self.cancel = cancel

    def run(self) -> None:
        try:
            entry = import_custom_model(
                self.source,
                self.name,
                self.language_code,
                progress=lambda d, t: self.progress.emit(d, t),
                cancel=self.cancel,
            )
            self.success.emit(entry)
        except InterruptedError:
            self.cancelled.emit()
        except Exception as exc:
            self.failed.emit(str(exc))


# ---------------------------------------------------------------------------
# Dialogs
# ---------------------------------------------------------------------------
class AdvancedDialog(QDialog):
    def __init__(self, settings: Settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle(tr("高级设置"))
        self.setModal(True)
        self.setMinimumWidth(520)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(14)
        title = QLabel(tr("高级设置"))
        title.setObjectName("Title")
        title.setStyleSheet("font-size:20px;")
        layout.addWidget(title)
        note = QLabel(tr("这些设置只影响识别和字幕断行，不影响翻译服务。"))
        note.setObjectName("Muted")
        note.setWordWrap(True)
        layout.addWidget(note)
        form = QFormLayout()
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(12)
        self.chunk_combo = QComboBox()
        for minutes in (5, 8, 10):
            self.chunk_combo.addItem(tr("{minutes} 分钟", minutes=minutes), minutes * 60)
        self.beam_combo = QComboBox()
        self.beam_combo.addItem(tr("{n} · 质量优先", n=5), 5)
        self.beam_combo.addItem(tr("{n} · 更快", n=1), 1)
        self.vad_check = QCheckBox(tr("VAD 静音过滤"))
        self.fallback_check = QCheckBox(tr("失败时回退 large-v2（仅日语）"))
        self.max_chars_spin = QSpinBox()
        self.max_chars_spin.setRange(20, 90)
        self.max_chars_spin.setValue(int(settings.max_line_chars))
        form.addRow(tr("音频分段"), self.chunk_combo)
        form.addRow("Beam size", self.beam_combo)
        form.addRow("", self.vad_check)
        form.addRow("", self.fallback_check)
        form.addRow(tr("字幕最大行宽"), self.max_chars_spin)
        layout.addLayout(form)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton(tr("取消"))
        cancel.setObjectName("Ghost")
        cancel.clicked.connect(self.reject)
        ok = QPushButton(tr("保存"))
        ok.setObjectName("Primary")
        ok.clicked.connect(self.accept)
        buttons.addWidget(cancel)
        buttons.addWidget(ok)
        layout.addLayout(buttons)
        # Set current values.
        for combo, value in (
            (self.chunk_combo, settings.chunk_seconds),
            (self.beam_combo, settings.beam_size),
        ):
            idx = combo.findData(value)
            if idx >= 0:
                combo.setCurrentIndex(idx)
        self.vad_check.setChecked(settings.vad_filter)
        self.fallback_check.setChecked(bool(settings.fallback_model))

    def values(self) -> dict:
        return {
            "chunk_seconds": int(self.chunk_combo.currentData()),
            "beam_size": int(self.beam_combo.currentData()),
            "vad_filter": self.vad_check.isChecked(),
            "fallback_model": "large-v2" if self.fallback_check.isChecked() else "",
            "max_line_chars": int(self.max_chars_spin.value()),
        }


class ProviderDialog(QDialog):
    def __init__(self, settings: Settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle(tr("翻译服务设置"))
        self.setModal(True)
        self.setMinimumWidth(640)
        self._drafts: dict[str, dict] = {}
        profiles = merged_provider_profiles(settings.providers)
        for pid, profile in profiles.items():
            key = ""
            token = profile.get("api_key_encrypted", "")
            if token:
                try:
                    key = dpapi_decrypt(token)
                except Exception:
                    key = ""
            self._drafts[pid] = {
                "base_url": profile.get("base_url", ""),
                "model": profile.get("model", ""),
                "key": key,
            }
        self._result_profile = settings.translation_provider

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(14)
        title = QLabel(tr("翻译服务设置"))
        title.setStyleSheet("font-size:20px;font-weight:800;color:#f6f9ff;")
        layout.addWidget(title)
        form = QFormLayout()
        form.setHorizontalSpacing(16)
        form.setVerticalSpacing(11)
        self.provider_combo = QComboBox()
        for pid in PROVIDER_PRESETS:
            self.provider_combo.addItem(provider_label(pid), pid)
        form.addRow(tr("服务商"), self.provider_combo)
        self.base_edit = QLineEdit()
        self.base_edit.setPlaceholderText("https://api.example.com/v1")
        form.addRow("Base URL", self.base_edit)
        model_row = QHBoxLayout()
        self.model_combo = QComboBox()
        self.model_combo.setEditable(True)
        self.model_combo.setInsertPolicy(QComboBox.NoInsert)
        self.fetch_button = QPushButton(tr("获取模型列表"))
        self.fetch_button.setObjectName("Ghost")
        self.fetch_button.clicked.connect(self._fetch_models)
        model_row.addWidget(self.model_combo, 1)
        model_row.addWidget(self.fetch_button)
        form.addRow(tr("模型名"), model_row)
        key_row = QHBoxLayout()
        self.key_edit = QLineEdit()
        self.key_edit.setEchoMode(QLineEdit.Password)
        self.key_edit.setPlaceholderText("sk-…")
        self.show_button = QToolButton()
        self.show_button.setText(tr("显示"))
        self.show_button.setCheckable(True)
        self.show_button.toggled.connect(self._toggle_key)
        self.clear_key_button = QToolButton()
        self.clear_key_button.setText(tr("清除密钥"))
        self.clear_key_button.clicked.connect(lambda: self.key_edit.clear())
        key_row.addWidget(self.key_edit, 1)
        key_row.addWidget(self.show_button)
        key_row.addWidget(self.clear_key_button)
        form.addRow("API Key", key_row)
        layout.addLayout(form)
        self.hint_label = QLabel("")
        self.hint_label.setObjectName("Muted")
        self.hint_label.setWordWrap(True)
        layout.addWidget(self.hint_label)
        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet("color:#8fa3bf;")
        layout.addWidget(self.status_label)
        buttons = QHBoxLayout()
        self.test_button = QPushButton(tr("测试连接"))
        self.test_button.setObjectName("Ghost")
        self.test_button.clicked.connect(self._test_connection)
        buttons.addWidget(self.test_button)
        buttons.addStretch(1)
        cancel = QPushButton(tr("取消"))
        cancel.setObjectName("Ghost")
        cancel.clicked.connect(self.reject)
        ok = QPushButton(tr("保存"))
        ok.setObjectName("Primary")
        ok.clicked.connect(self._on_accept)
        buttons.addWidget(cancel)
        buttons.addWidget(ok)
        layout.addLayout(buttons)

        current = settings.translation_provider
        idx = self.provider_combo.findData(current)
        self.provider_combo.setCurrentIndex(max(0, idx))
        self._load_provider(self.provider_combo.currentData())
        self.provider_combo.currentIndexChanged.connect(self._on_provider_changed)

    def _current_draft(self) -> dict:
        return {
            "base_url": self.base_edit.text().strip(),
            "model": self.model_combo.currentText().strip(),
            "key": self.key_edit.text().strip(),
        }

    def _save_current(self) -> None:
        pid = self.provider_combo.currentData()
        if pid:
            self._drafts[pid] = self._current_draft()

    def _on_provider_changed(self, _index: int) -> None:
        self._save_current()
        self._load_provider(self.provider_combo.currentData())
        self.status_label.setText("")

    def _load_provider(self, pid: str) -> None:
        draft = self._drafts.get(pid, {"base_url": "", "model": "", "key": ""})
        self.base_edit.setText(draft["base_url"])
        self.model_combo.clear()
        if draft.get("model"):
            self.model_combo.addItem(draft["model"])
        self.model_combo.setCurrentText(draft.get("model", ""))
        self.key_edit.setText(draft.get("key", ""))
        preset = PROVIDER_PRESETS.get(pid, {})
        self.key_edit.setEnabled(True)
        if preset.get("requires_key", False):
            self.hint_label.setText(tr("API Key 只保存在本机（Windows DPAPI 加密），不会写入日志或项目文件。"))
        else:
            self.hint_label.setText(tr("该服务商不需要 API Key；本地服务请确认已启动。"))
        self.test_button.setEnabled(True)
        self.fetch_button.setEnabled(True)

    def _toggle_key(self, visible: bool) -> None:
        self.key_edit.setEchoMode(QLineEdit.Normal if visible else QLineEdit.Password)
        self.show_button.setText(tr("隐藏") if visible else tr("显示"))

    def _effective_key(self) -> str:
        pid = self.provider_combo.currentData()
        preset = PROVIDER_PRESETS.get(pid, {})
        return self.key_edit.text().strip() or os.environ.get(preset.get("env", ""), "").strip()

    def _validate_current(self) -> bool:
        pid = self.provider_combo.currentData()
        base = self.base_edit.text().strip()
        model = self.model_combo.currentText().strip()
        if not base.startswith(("http://", "https://")):
            QMessageBox.warning(self, tr("设置错误"), tr("Base URL 必须以 http:// 或 https:// 开头。"))
            return False
        if not model:
            QMessageBox.warning(self, tr("设置错误"), tr("请填写 Base URL 和模型名。"))
            return False
        preset = PROVIDER_PRESETS.get(pid, {})
        if preset.get("requires_key", False) and not self._effective_key():
            QMessageBox.warning(self, tr("需要 API Key"), tr("请填写 API Key。"))
            return False
        return True

    def _run_worker(self, worker: QThread, mode: str) -> None:
        loop = QEventLoop()
        outcome = {"kind": "", "data": None}
        self.test_button.setEnabled(False)
        self.fetch_button.setEnabled(False)
        if mode == "test":
            self.test_button.setText(tr("正在测试…"))
            worker.ok.connect(lambda text: outcome.update(kind="ok", data=text))
            worker.failed.connect(lambda err: outcome.update(kind="failed", data=err))
            self.status_label.setText(tr("正在测试…"))
        else:
            self.fetch_button.setText(tr("正在获取模型列表…"))
            worker.ok.connect(lambda models: outcome.update(kind="ok", data=models))
            worker.failed.connect(lambda err: outcome.update(kind="failed", data=err))
            self.status_label.setText(tr("正在获取模型列表…"))
        worker.finished.connect(loop.quit)
        worker.start()
        loop.exec()
        worker.wait()
        self.test_button.setEnabled(True)
        self.fetch_button.setEnabled(True)
        self.test_button.setText(tr("测试连接"))
        self.fetch_button.setText(tr("获取模型列表"))
        pid = self.provider_combo.currentData()
        preset = PROVIDER_PRESETS.get(pid, {})
        if mode == "test":
            if outcome["kind"] == "ok":
                text = tr("连接成功：{text}", text=str(outcome["data"])[:300])
                self.status_label.setText(text)
                self.status_label.setStyleSheet("color:#79ee9f;")
                QMessageBox.information(self, tr("测试连接"), text)
            else:
                text = tr("连接失败：{error}", error=str(outcome["data"])[:800])
                self.status_label.setText(text)
                self.status_label.setStyleSheet("color:#ff9cab;")
                QMessageBox.warning(self, tr("测试连接"), text)
        else:
            if outcome["kind"] == "ok":
                models = list(outcome["data"] or [])
                current = self.model_combo.currentText().strip()
                self.model_combo.blockSignals(True)
                self.model_combo.clear()
                self.model_combo.addItems(models)
                if current:
                    self.model_combo.setCurrentText(current)
                elif models:
                    self.model_combo.setCurrentIndex(0)
                self.model_combo.blockSignals(False)
                self.status_label.setStyleSheet("color:#79ee9f;")
                self.status_label.setText(tr("已获取 {count} 个模型。", count=len(models)))
            else:
                self.status_label.setStyleSheet("color:#ff9cab;")
                self.status_label.setText(str(outcome["data"])[:800])
                QMessageBox.warning(self, tr("翻译服务设置"), tr("获取模型列表失败：{error}", error=str(outcome["data"])[:800]))

    def _test_connection(self) -> None:
        if not self._validate_current():
            return
        pid = self.provider_combo.currentData()
        worker = ProviderTestWorker(
            self._effective_key(),
            self.base_edit.text().strip(),
            self.model_combo.currentText().strip(),
            provider_label(pid),
            self.settings.translation_targets[0] if self.settings.translation_targets else "zh",
        )
        self._run_worker(worker, "test")

    def _fetch_models(self) -> None:
        pid = self.provider_combo.currentData()
        base = self.base_edit.text().strip()
        if not base.startswith(("http://", "https://")):
            QMessageBox.warning(self, tr("设置错误"), tr("Base URL 必须以 http:// 或 https:// 开头。"))
            return
        worker = FetchModelsWorker(base, self._effective_key())
        self._run_worker(worker, "fetch")

    def _on_accept(self) -> None:
        if not self._validate_current():
            return
        self._save_current()
        profiles = merged_provider_profiles(self.settings.providers)
        try:
            for pid, draft in self._drafts.items():
                if pid not in profiles:
                    continue
                profiles[pid]["base_url"] = (draft.get("base_url") or "").strip()
                profiles[pid]["model"] = (draft.get("model") or "").strip()
                key = (draft.get("key") or "").strip()
                profiles[pid]["api_key_encrypted"] = dpapi_encrypt(key) if key else ""
        except Exception as exc:
            QMessageBox.warning(self, tr("设置错误"), tr("无法安全保存 API Key：{error}", error=exc))
            return
        self.settings.providers = profiles
        self.settings.translation_provider = self.provider_combo.currentData()
        self._result_profile = self.provider_combo.currentData()
        self.accept()


class ImportModelDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("自定义模型导入"))
        self.setModal(True)
        self.setMinimumWidth(600)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(12)
        title = QLabel(tr("自定义模型导入"))
        title.setStyleSheet("font-size:20px;font-weight:800;color:#f6f9ff;")
        layout.addWidget(title)
        note = QLabel(tr("支持的格式：CTranslate2 / faster-whisper 格式的 Whisper 模型目录。") + "\n" + tr("需要包含 model.bin、config.json、tokenizer.json，以及 vocabulary.json 或 vocabulary.txt。"))
        note.setObjectName("Muted")
        note.setWordWrap(True)
        layout.addWidget(note)
        form = QFormLayout()
        form.setHorizontalSpacing(16)
        form.setVerticalSpacing(11)
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText(tr("显示名示例：法语"))
        self.code_combo = QComboBox()
        self.code_combo.setEditable(True)
        self.code_combo.setInsertPolicy(QComboBox.NoInsert)
        self.code_combo.addItem(tr("自动检测"), "auto")
        for code in WHISPER_CODES:
            self.code_combo.addItem(code_display(code, english=is_english()), code)
        self.code_combo.setCurrentIndex(0)
        path_row = QHBoxLayout()
        self.path_edit = QLineEdit()
        self.path_edit.setPlaceholderText(tr("选择模型目录"))
        browse = QPushButton(tr("选择"))
        browse.clicked.connect(self._browse)
        path_row.addWidget(self.path_edit, 1)
        path_row.addWidget(browse)
        form.addRow(tr("语言显示名"), self.name_edit)
        form.addRow(tr("语言代码"), self.code_combo)
        form.addRow(tr("模型目录"), path_row)
        layout.addLayout(form)
        info = QLabel(tr("导入时会复制到软件的 models/custom 目录，不会修改原始模型文件夹。"))
        info.setObjectName("Muted")
        info.setWordWrap(True)
        layout.addWidget(info)
        self.error_label = QLabel("")
        self.error_label.setWordWrap(True)
        self.error_label.setStyleSheet("color:#ff9cab;")
        layout.addWidget(self.error_label)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton(tr("取消"))
        cancel.setObjectName("Ghost")
        cancel.clicked.connect(self.reject)
        ok = QPushButton(tr("导入自定义模型…").replace("…", ""))
        ok.setObjectName("Primary")
        ok.clicked.connect(self._accept)
        buttons.addWidget(cancel)
        buttons.addWidget(ok)
        layout.addLayout(buttons)

    def _browse(self) -> None:
        path = QFileDialog.getExistingDirectory(self, tr("选择模型目录"), str(Path.home()))
        if path:
            self.path_edit.setText(path)

    def _selected_code(self) -> str:
        text = self.code_combo.currentText().strip()
        idx = self.code_combo.findText(text)
        if idx >= 0:
            code = self.code_combo.itemData(idx)
            return normalize_language_code(code)
        return normalize_language_code(text)

    def _accept(self) -> None:
        name = self.name_edit.text().strip()
        if not name:
            self.error_label.setText(tr("语言名称不能为空。"))
            return
        path = Path(self.path_edit.text().strip()).expanduser()
        if not path.is_dir():
            self.error_label.setText(tr("请选择有效的模型目录。"))
            return
        code = self._selected_code()
        if not is_valid_language_code(code):
            self.error_label.setText(tr("语言代码无效：{code}。可使用自动检测或 Whisper 支持的语言代码。", code=code))
            return
        problems = validate_custom_dir(path)
        if problems:
            self.error_label.setText(tr("模型校验失败：\n{detail}", detail=", ".join(problems)))
            return
        self._name = name
        self._code = code
        self._source = path
        self.accept()

    def values(self) -> tuple[str, str, Path]:
        return self._name, self._code, self._source


class ModelManagerDialog(QDialog):
    changed = Signal()

    def __init__(self, settings: Settings, busy_provider, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.busy_provider = busy_provider
        self.entries: list[ModelEntry] = []
        self.setWindowTitle(tr("模型管理"))
        self.setModal(True)
        self.resize(900, 560)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(12)
        title = QLabel(tr("模型管理"))
        title.setStyleSheet("font-size:20px;font-weight:800;color:#f6f9ff;")
        layout.addWidget(title)
        note = QLabel(tr("删除内置模型后，下次使用该语言时会重新下载。") + " " + tr("自定义模型只删除软件复制的那一份，不会删除你的原始文件夹。"))
        note.setObjectName("Muted")
        note.setWordWrap(True)
        layout.addWidget(note)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            [tr("语言"), tr("模型"), tr("状态"), tr("大小"), tr("来源")]
        )
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.table.itemSelectionChanged.connect(self._update_buttons)
        layout.addWidget(self.table, 1)
        self.detail_label = QLabel(tr("选择一个模型查看详情。"))
        self.detail_label.setObjectName("Muted")
        self.detail_label.setWordWrap(True)
        layout.addWidget(self.detail_label)
        buttons = QHBoxLayout()
        self.import_button = QPushButton(tr("导入自定义模型…"))
        self.import_button.clicked.connect(self._import)
        self.download_button = QPushButton(tr("下载"))
        self.download_button.setObjectName("Ghost")
        self.download_button.clicked.connect(self._download)
        self.delete_button = QPushButton(tr("删除"))
        self.delete_button.setObjectName("Danger")
        self.delete_button.clicked.connect(self._delete)
        self.open_button = QPushButton(tr("打开目录"))
        self.open_button.setObjectName("Ghost")
        self.open_button.clicked.connect(self._open_folder)
        buttons.addWidget(self.import_button)
        buttons.addWidget(self.download_button)
        buttons.addWidget(self.delete_button)
        buttons.addWidget(self.open_button)
        buttons.addStretch(1)
        close = QPushButton(tr("关闭"))
        close.setObjectName("Ghost")
        close.clicked.connect(self.accept)
        buttons.addWidget(close)
        layout.addLayout(buttons)
        self._refresh()

    def _refresh(self, select_id: str | None = None) -> None:
        self.entries = all_entries()
        self.table.setRowCount(len(self.entries))
        selected_row = 0
        for row, entry in enumerate(self.entries):
            lang_label = entry_language_label(entry, english=is_english())
            model_label = entry.label
            values = [
                lang_label,
                model_label,
                _status_text(entry),
                _entry_size_text(entry),
                tr("本地导入") if entry.is_custom else tr("内置下载"),
            ]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                if col == 0:
                    item.setData(Qt.UserRole, entry.id)
                self.table.setItem(row, col, item)
            if select_id and entry.id == select_id:
                selected_row = row
        if self.entries:
            self.table.selectRow(selected_row)
        self._update_buttons()

    def _selected_entry(self) -> ModelEntry | None:
        row = self.table.currentRow()
        if row < 0 or row >= len(self.entries):
            return None
        return self.entries[row]

    def _update_buttons(self) -> None:
        entry = self._selected_entry()
        busy = bool(self.busy_provider())
        has = entry is not None
        self.delete_button.setEnabled(has and not busy)
        self.import_button.setEnabled(not busy)
        self.open_button.setEnabled(not busy and has)
        can_download = bool(
            has and entry.spec is not None and not builtin_complete(entry.spec, entry.directory or model_dir(entry.spec))
        )
        self.download_button.setEnabled(can_download and not busy)
        if entry is None:
            self.detail_label.setText(tr("选择一个模型查看详情。"))
        else:
            path = str(entry.directory or "")
            if entry.is_custom and entry.original_path:
                path += "  ←  " + entry.original_path
            self.detail_label.setText(f"{entry.label} · {_status_text(entry)}\n{path}")

    def _progress_run(self, worker: QThread, *, total: int = 0, title: str = "") -> dict:
        dlg = QProgressDialog(title or tr("请稍候…"), tr("取消"), 0, max(0, total), self)
        dlg.setWindowTitle(tr("模型管理"))
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(0)
        dlg.setAutoClose(False)
        dlg.setAutoReset(False)
        loop = QEventLoop()
        outcome: dict = {"kind": "", "data": None}
        cancel = getattr(worker, "cancel", None)
        if cancel is not None:
            dlg.canceled.connect(cancel.set)

        def on_progress(done: int, tot: int, name: str = "") -> None:
            if tot and dlg.maximum() != tot:
                dlg.setRange(0, tot)
            if tot:
                dlg.setValue(min(done, tot))
            if name:
                dlg.setLabelText(
                    tr("下载模型 {name} · {done:.0f}/{total:.0f}MB", name=name, done=done / 1048576, total=max(1, tot) / 1048576)
                    if tot
                    else tr("下载模型 {name}", name=name)
                )

        if isinstance(worker, ModelDownloadWorker):
            worker.progress.connect(on_progress)
        else:
            def on_import_progress(done: int, tot: int) -> None:
                if tot and dlg.maximum() != tot:
                    dlg.setRange(0, tot)
                if tot:
                    dlg.setValue(min(done, tot))
            worker.progress.connect(on_import_progress)
        worker.success.connect(lambda data: outcome.update(kind="ok", data=data))
        worker.failed.connect(lambda err: outcome.update(kind="failed", data=err))
        worker.cancelled.connect(lambda: outcome.update(kind="cancelled"))
        worker.finished.connect(loop.quit)
        worker.start()
        dlg.show()
        loop.exec()
        worker.wait()
        dlg.close()
        return outcome

    def _import(self) -> None:
        if self.busy_provider():
            QMessageBox.warning(self, tr("模型管理"), tr("任务运行中不能删除模型。"))
            return
        dialog = ImportModelDialog(self)
        if dialog.exec() != QDialog.Accepted:
            return
        name, code, source = dialog.values()
        cancel = threading.Event()
        worker = ModelImportWorker(source, name, code, cancel)
        outcome = self._progress_run(worker, title=tr("正在导入模型…"))
        if outcome["kind"] == "ok":
            entry = outcome["data"]
            self._refresh(select_id=getattr(entry, "id", None))
            self.changed.emit()
            QMessageBox.information(self, tr("模型管理"), tr("模型导入成功。"))
        elif outcome["kind"] == "failed":
            QMessageBox.critical(self, tr("模型管理"), tr("导入失败：{error}", error=outcome["data"]))
        self._refresh()

    def _download(self) -> None:
        entry = self._selected_entry()
        if entry is None or entry.spec is None:
            return
        if self.busy_provider():
            return
        cancel = threading.Event()
        worker = ModelDownloadWorker(entry.id, self.settings.model_endpoint, cancel)
        outcome = self._progress_run(worker, title=tr("正在下载模型…"))
        if outcome["kind"] == "ok":
            self._refresh(select_id=entry.id)
            self.changed.emit()
            QMessageBox.information(self, tr("模型管理"), tr("下载完成。"))
        elif outcome["kind"] == "failed":
            QMessageBox.critical(self, tr("模型管理"), tr("下载失败：{error}", error=outcome["data"]))
        self._refresh(select_id=entry.id)

    def _delete(self) -> None:
        entry = self._selected_entry()
        if entry is None:
            return
        if self.busy_provider():
            QMessageBox.warning(self, tr("模型管理"), tr("任务运行中不能删除模型。"))
            return
        detail = tr("内置模型删除后，下次使用该语言时会重新下载。") if not entry.is_custom else tr("自定义模型只删除软件复制的那一份，不会删除你的原始文件夹。")
        text = tr("确定要删除模型「{name}」吗？\n\n将释放约 {size}。", name=entry.label, size=_entry_size_text(entry)) + "\n\n" + detail
        reply = QMessageBox.question(
            self, tr("确认删除"), text, QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        if reply != QMessageBox.Yes:
            return
        try:
            delete_model(entry.id)
        except Exception as exc:
            QMessageBox.critical(self, tr("模型管理"), tr("删除失败：{error}", error=exc))
            return
        self._refresh(select_id="kotoba-v2.1")
        self.changed.emit()
        QMessageBox.information(self, tr("模型管理"), tr("模型删除成功。"))

    def _open_folder(self) -> None:
        entry = self._selected_entry()
        if entry is None:
            return
        target = entry.directory
        if target is None or not target.exists():
            target = models_root()
        try:
            open_folder(target if target.exists() else models_root())
        except Exception as exc:
            QMessageBox.warning(self, tr("模型管理"), tr("打开模型目录失败：{error}", error=exc))

    def accept(self) -> None:
        self.changed.emit()
        super().accept()


# ---------------------------------------------------------------------------
# Main window
# ---------------------------------------------------------------------------
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = Settings.load()
        if not self.settings.ui_language:
            self.settings.ui_language = system_ui_language()
        set_language(self.settings.ui_language)
        self.worker: PipelineWorker | None = None
        self.env_worker: EnvWorker | None = None
        self.result: PipelineResult | None = None
        self.started_at = 0.0
        self.close_when_done = False
        self._gpu_ok = False
        self.state = "idle"
        self._stage_key = "选择视频后开始"
        self._translations: list[tuple[QWidget, str, str]] = []
        self._sections: dict[str, QLabel] = {}
        self.elapsed_timer = QTimer(self)
        self.elapsed_timer.setInterval(1000)
        self.elapsed_timer.timeout.connect(self._tick_elapsed)
        self._build_ui()
        self._load_settings()
        self._apply_translations()
        self._refresh_left_min_height()
        self._set_state("idle")
        self._start_env_check()

    # ------------------------------------------------------------------ UI
    def _bind(self, widget: QWidget, key: str, kind: str = "text") -> None:
        self._translations.append((widget, key, kind))
        self._apply_one(widget, key, kind)

    @staticmethod
    def _apply_one(widget: QWidget, key: str, kind: str) -> None:
        text = tr(key)
        if kind == "placeholder":
            widget.setPlaceholderText(text)
        elif kind == "tooltip":
            widget.setToolTip(text)
        else:
            widget.setText(text)

    def _apply_translations(self) -> None:
        for widget, key, kind in self._translations:
            self._apply_one(widget, key, kind)

    def _refresh_left_min_height(self) -> None:
        if hasattr(self, "left_card"):
            self.left_card.setMinimumHeight(max(600, self.left_card.sizeHint().height()))

    def _build_ui(self) -> None:
        self.setWindowTitle(tr("KotobaSub · 日语视频双语字幕"))
        self.setWindowIcon(_icon())
        self.resize(1240, 800)
        self.setMinimumSize(1040, 670)
        self.setAcceptDrops(True)
        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(28, 22, 28, 18)
        outer.setSpacing(18)
        outer.addLayout(self._build_header())
        content = QHBoxLayout()
        content.setSpacing(18)
        left_card = self._build_left_card()
        self.left_card = left_card
        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_scroll.setFrameShape(QFrame.NoFrame)
        left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        left_scroll.setWidget(left_card)
        content.addWidget(left_scroll, 58)
        content.addWidget(self._build_right_card(), 42)
        outer.addLayout(content, 1)
        footer = QHBoxLayout()
        self.footer_left = QLabel("")
        self.footer_left.setObjectName("Muted")
        footer.addWidget(self.footer_left)
        footer.addStretch(1)
        self.footer_log = QLabel("")
        self.footer_log.setObjectName("Muted")
        footer.addWidget(self.footer_log)
        outer.addLayout(footer)
        self._update_footer()

    def _update_footer(self) -> None:
        self.footer_left.setText(
            tr("KotobaSub v{version} · 本地识别 · 仅字幕文本发送至翻译服务", version=__version__)
        )
        self.footer_log.setText(tr("日志：{path}", path="logs/app.log"))
        self.footer_log.setToolTip(str(logs_dir() / "app.log"))

    def _build_header(self) -> QHBoxLayout:
        layout = QHBoxLayout()
        layout.setSpacing(14)
        badge = QLabel("言")
        badge.setObjectName("BrandBadge")
        badge.setAlignment(Qt.AlignCenter)
        badge.setFixedSize(52, 52)
        layout.addWidget(badge)
        titles = QVBoxLayout()
        titles.setSpacing(3)
        self.title_label = QLabel("KotobaSub")
        self.title_label.setObjectName("Title")
        self.subtitle_label = QLabel("")
        self.subtitle_label.setObjectName("Subtitle")
        self.subtitle_label.setWordWrap(True)
        self._bind(self.subtitle_label, "导入日语视频，自动生成日语原文字幕与中文翻译 · 输出 SRT")
        titles.addWidget(self.title_label)
        titles.addWidget(self.subtitle_label)
        layout.addLayout(titles, 1)
        self.language_label = QLabel("")
        self.language_label.setObjectName("Muted")
        self._bind(self.language_label, "界面语言")
        layout.addWidget(self.language_label)
        self.ui_language_combo = QComboBox()
        self.ui_language_combo.addItem("中文", "zh_CN")
        self.ui_language_combo.addItem("English", "en_US")
        self.ui_language_combo.setFixedWidth(118)
        self.ui_language_combo.currentIndexChanged.connect(self._change_ui_language)
        layout.addWidget(self.ui_language_combo)
        self.gpu_chip = QLabel("")
        self.gpu_chip.setObjectName("Chip")
        self._bind(self.gpu_chip, "GPU 检测中…")
        layout.addWidget(self.gpu_chip)
        return layout

    def _card(self) -> tuple[QFrame, QVBoxLayout]:
        frame = QFrame()
        frame.setObjectName("Card")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(10)
        return frame, layout

    def _section(self, key: str) -> QLabel:
        label = QLabel("")
        label.setObjectName("Section")
        self._bind(label, key)
        self._sections[key] = label
        return label

    def _muted(self, key: str = "") -> QLabel:
        label = QLabel("")
        label.setObjectName("Muted")
        if key:
            self._bind(label, key)
        return label

    def _button(self, key: str, kind: str = "", bind: bool = True) -> QPushButton:
        button = QPushButton("")
        if kind:
            button.setObjectName(kind)
        if bind:
            self._bind(button, key)
        return button

    def _divider(self) -> QFrame:
        line = QFrame()
        line.setObjectName("Divider")
        line.setFrameShape(QFrame.HLine)
        return line

    def _build_left_card(self) -> QFrame:
        card, layout = self._card()
        layout.addWidget(self._section("01  视频与输出"))
        self.video_edit = QLineEdit()
        self.video_edit.setObjectName("PathEdit")
        self.video_edit.setReadOnly(True)
        self._bind(self.video_edit, "拖入视频，或点击“浏览”选择文件", "placeholder")
        browse = self._button("浏览")
        browse.clicked.connect(self._browse_video)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(self.video_edit, 1)
        row.addWidget(browse)
        layout.addLayout(row)
        self.output_edit = QLineEdit()
        self.output_edit.setObjectName("PathEdit")
        self._bind(self.output_edit, "默认保存到视频所在文件夹", "placeholder")
        out_browse = self._button("选择")
        out_browse.clicked.connect(self._browse_output)
        row2 = QHBoxLayout()
        row2.setSpacing(8)
        row2.addWidget(self.output_edit, 1)
        row2.addWidget(out_browse)
        layout.addLayout(row2)

        layout.addWidget(self._divider())
        layout.addWidget(self._section("02  识别语言与模型"))
        model_grid = QGridLayout()
        model_grid.setHorizontalSpacing(12)
        model_grid.setVerticalSpacing(6)
        model_grid.addWidget(self._muted("识别模型"), 0, 0)
        model_grid.addWidget(self._muted("显存策略"), 0, 1)
        self.model_combo = QComboBox()
        self.model_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.model_combo.setMinimumContentsLength(20)
        self.model_combo.currentIndexChanged.connect(self._on_model_changed)
        self.preset_combo = QComboBox()
        self.preset_combo.currentIndexChanged.connect(self._on_preset_changed)
        model_grid.addWidget(self.model_combo, 1, 0)
        model_grid.addWidget(self.preset_combo, 1, 1)
        self.model_status_label = QLabel("")
        self.model_status_label.setObjectName("Muted")
        self.model_status_label.setWordWrap(True)
        self.model_manager_button = self._button("模型管理…", "Ghost")
        self.model_manager_button.clicked.connect(self._open_model_manager)
        model_grid.addWidget(self.model_status_label, 2, 0)
        model_grid.addWidget(self.model_manager_button, 2, 1, Qt.AlignRight)
        layout.addLayout(model_grid)

        layout.addWidget(self._divider())
        layout.addWidget(self._section("03  翻译目标与服务"))
        target_grid = QGridLayout()
        target_grid.setHorizontalSpacing(12)
        target_grid.setVerticalSpacing(6)
        target_grid.addWidget(self._muted("第一翻译目标"), 0, 0)
        target_grid.addWidget(self._muted("第二翻译目标（可选）"), 0, 1)
        self.target1_combo = QComboBox()
        self.target2_combo = QComboBox()
        self.target1_combo.currentIndexChanged.connect(self._on_target_changed)
        self.target2_combo.currentIndexChanged.connect(self._on_target_changed)
        target_grid.addWidget(self.target1_combo, 1, 0)
        target_grid.addWidget(self.target2_combo, 1, 1)
        layout.addLayout(target_grid)
        provider_row = QHBoxLayout()
        provider_row.setSpacing(8)
        self.provider_summary = QLabel("")
        self.provider_summary.setWordWrap(True)
        self.provider_summary.setStyleSheet("color:#dbe8fa;font-weight:600;")
        self.provider_button = self._button("翻译服务…", "Ghost")
        self.provider_button.clicked.connect(self._open_provider_dialog)
        provider_row.addWidget(self.provider_summary, 1)
        provider_row.addWidget(self.provider_button)
        layout.addLayout(provider_row)
        self.only_source_check = QCheckBox("")
        self.only_source_check.toggled.connect(self._on_only_source_toggled)
        self._bind(self.only_source_check, "仅生成识别语言字幕（不调用翻译 API）")
        layout.addWidget(self.only_source_check)
        self.advanced_button = self._button("高级设置…", "Ghost")
        self.advanced_button.clicked.connect(self._open_advanced)
        layout.addWidget(self.advanced_button, 0, Qt.AlignLeft)
        layout.addStretch(1)
        self.hint_label = QLabel("")
        self.hint_label.setObjectName("Muted")
        self.hint_label.setWordWrap(True)
        self._bind(self.hint_label, "首次使用某种语言时会自动下载对应模型；下载完成后开始识别。")
        layout.addWidget(self.hint_label)
        actions = QHBoxLayout()
        actions.setSpacing(10)
        self.start_button = self._button("开始生成字幕", "Primary")
        self.start_button.clicked.connect(self._start)
        self.cancel_button = self._button("取消", "Ghost")
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self._cancel)
        actions.addWidget(self.start_button, 1)
        actions.addWidget(self.cancel_button)
        layout.addLayout(actions)
        return card

    def _build_right_card(self) -> QFrame:
        card, layout = self._card()
        top = QHBoxLayout()
        top.addWidget(self._section("04  任务状态"))
        top.addStretch(1)
        self.pill = QLabel("")
        self.pill.setObjectName("PillIdle")
        top.addWidget(self.pill)
        layout.addLayout(top)
        self.percent_label = QLabel("0%")
        self.percent_label.setObjectName("Percent")
        layout.addWidget(self.percent_label)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(10)
        layout.addWidget(self.progress)
        self.stage_label = QLabel("")
        self.stage_label.setObjectName("Stage")
        self.stage_label.setWordWrap(True)
        layout.addWidget(self.stage_label)
        meta = QGridLayout()
        meta.setHorizontalSpacing(12)
        meta.setVerticalSpacing(3)
        meta.addWidget(self._muted("视频时长"), 0, 0)
        meta.addWidget(self._muted("已用时间"), 0, 1)
        meta.addWidget(self._muted("引擎"), 0, 2)
        self.meta_video = QLabel("—")
        self.meta_elapsed = QLabel("—")
        self.meta_engine = QLabel("—")
        for label in (self.meta_video, self.meta_elapsed, self.meta_engine):
            label.setStyleSheet("color:#dbe8fa;font-weight:600;font-size:12px;")
        meta.addWidget(self.meta_video, 1, 0)
        meta.addWidget(self.meta_elapsed, 1, 1)
        meta.addWidget(self.meta_engine, 1, 2)
        layout.addLayout(meta)
        self.banner = QLabel("")
        self.banner.setWordWrap(True)
        self.banner.setVisible(False)
        self.banner.setStyleSheet("background:#12301f;color:#8ff0b0;border:1px solid #26593b;border-radius:10px;padding:10px;")
        layout.addWidget(self.banner)
        log_header = QHBoxLayout()
        log_header.addWidget(self._muted("运行日志"))
        log_header.addStretch(1)
        open_log = QToolButton()
        open_log.setObjectName("GhostTool")
        self._bind(open_log, "打开日志")
        open_log.clicked.connect(self._open_logs)
        log_header.addWidget(open_log)
        layout.addLayout(log_header)
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(800)
        self._bind(self.log_view, "任务日志会显示在这里…", "placeholder")
        layout.addWidget(self.log_view, 1)
        bottom = QHBoxLayout()
        self.open_output_button = self._button("打开输出文件夹", "Ghost")
        self.open_output_button.setEnabled(False)
        self.open_output_button.clicked.connect(self._open_output)
        self.copy_log_button = self._button("复制日志", "Ghost")
        self.copy_log_button.clicked.connect(self._copy_log)
        bottom.addWidget(self.open_output_button)
        bottom.addStretch(1)
        bottom.addWidget(self.copy_log_button)
        layout.addLayout(bottom)
        return card

    # ------------------------------------------------------------- settings
    def _fill_preset_combo(self) -> None:
        current = self.preset_combo.currentData() or self.settings.compute_preset
        self.preset_combo.blockSignals(True)
        self.preset_combo.clear()
        for key, item in PRESETS.items():
            label = tr(f"{item['label']} · {item['detail']}")
            self.preset_combo.addItem(label, key)
        idx = self.preset_combo.findData(current)
        self.preset_combo.setCurrentIndex(max(0, idx))
        self.preset_combo.blockSignals(False)

    def _fill_model_combo(self, select_id: str | None = None) -> None:
        wanted = select_id or self.model_combo.currentData() or self.settings.model
        entries = all_entries()
        self.model_combo.blockSignals(True)
        self.model_combo.clear()
        selected_index = 0
        for i, entry in enumerate(entries):
            label = entry_language_label(entry, english=is_english())
            self.model_combo.addItem(f"{label} · {entry.label}", entry.id)
            if entry.id == wanted:
                selected_index = i
        self.model_combo.setCurrentIndex(selected_index)
        self.model_combo.blockSignals(False)
        self._update_model_status()

    def _current_entry(self) -> ModelEntry:
        return get_entry(self.model_combo.currentData() or self.settings.model)

    def _update_model_status(self) -> None:
        try:
            entry = self._current_entry()
        except Exception:
            self.model_status_label.setText(tr("模型文件缺失"))
            return
        status = _status_text(entry)
        if entry.is_custom and entry.language_code == "auto":
            status += " · " + tr("自动检测")
        self.model_status_label.setText(status)

    def _allowed_targets(self) -> list[str]:
        entry = self._current_entry()
        code = entry.language_code
        allowed = [c for c in TARGET_LANGUAGES if code == "auto" or c != code]
        return allowed or list(TARGET_LANGUAGES)

    def _populate_target1(self, allowed: list[str], value: str) -> None:
        self.target1_combo.blockSignals(True)
        self.target1_combo.clear()
        for code in allowed:
            self.target1_combo.addItem(target_display_name(code, "en_US" if is_english() else "zh_CN"), code)
        idx = self.target1_combo.findData(value)
        if idx < 0:
            idx = 0
        self.target1_combo.setCurrentIndex(idx)
        self.target1_combo.blockSignals(False)

    def _populate_target2(self, allowed: list[str], first: str, value: str) -> None:
        self.target2_combo.blockSignals(True)
        self.target2_combo.clear()
        self.target2_combo.addItem(tr("不生成"), "")
        for code in allowed:
            if code == first:
                continue
            self.target2_combo.addItem(target_display_name(code, "en_US" if is_english() else "zh_CN"), code)
        idx = self.target2_combo.findData(value)
        if idx < 0:
            idx = 0
        self.target2_combo.setCurrentIndex(idx)
        self.target2_combo.blockSignals(False)

    def _fill_target_combos(self) -> None:
        allowed = self._allowed_targets()
        previous = self.settings.translation_targets or ["zh"]
        first = previous[0] if previous and previous[0] in allowed else ("zh" if "zh" in allowed else allowed[0])
        second = previous[1] if len(previous) > 1 and previous[1] in allowed and previous[1] != first else ""
        self._populate_target1(allowed, first)
        self._populate_target2(allowed, first, second)

    def _update_provider_summary(self) -> None:
        try:
            cfg = resolve_provider(self.settings)
            key = cfg.api_key
            if not cfg.requires_key:
                key_text = tr("无需 API Key")
            elif key:
                key_text = tr("已配置密钥")
            else:
                key_text = tr("未配置 API Key")
            self.provider_summary.setText(f"{cfg.name} · {cfg.model}  ·  {key_text}")
            self.provider_summary.setToolTip(f"{cfg.base_url}")
        except Exception as exc:
            self.provider_summary.setText(tr("未配置") + f" · {exc}")
            self.provider_summary.setToolTip("")

    def _load_settings(self) -> None:
        s = self.settings
        self.ui_language_combo.blockSignals(True)
        idx = self.ui_language_combo.findData(s.ui_language)
        self.ui_language_combo.setCurrentIndex(max(0, idx))
        self.ui_language_combo.blockSignals(False)
        self._fill_preset_combo()
        self._fill_model_combo(s.model)
        self._fill_target_combos()
        idx = self.preset_combo.findData(s.compute_preset)
        if idx >= 0:
            self.preset_combo.setCurrentIndex(idx)
        self.output_edit.setText(s.output_dir)
        self.only_source_check.blockSignals(True)
        self.only_source_check.setChecked(not s.translate)
        self.only_source_check.blockSignals(False)
        self._on_only_source_toggled(self.only_source_check.isChecked())
        self._update_provider_summary()

    def _apply_settings_from_ui(self) -> tuple[bool, str]:
        self.settings.model = self.model_combo.currentData() or "kotoba-v2.1"
        preset = PRESETS.get(self.preset_combo.currentData(), PRESETS["safe"])
        self.settings.compute_preset = self.preset_combo.currentData() or "safe"
        self.settings.compute_type = preset["compute_type"]
        self.settings.batch_size = preset["batch_size"]
        self.settings.translate = not self.only_source_check.isChecked()
        t1 = self.target1_combo.currentData() or ""
        t2 = self.target2_combo.currentData() or ""
        targets = [t for t in (t1, t2) if t]
        if t1 and t2 and t1 == t2:
            return False, tr("两个翻译目标不能相同。")
        self.settings.translation_targets = targets or ["zh"]
        self.settings.output_dir = self.output_edit.text().strip()
        return True, ""

    def _save_settings(self) -> None:
        try:
            self.settings.save()
        except Exception:
            setup_logging().exception("save settings failed")

    # --------------------------------------------------------------- actions
    def _browse_video(self) -> None:
        start = self.settings.last_video_dir or str(Path.home())
        path, _ = QFileDialog.getOpenFileName(self, tr("导入视频"), start, _video_filter())
        if path:
            self._set_video(Path(path))

    def _set_video(self, path: Path) -> None:
        if not path.is_file():
            return
        self.video_edit.setText(str(path))
        self.settings.last_video_dir = str(path.parent)
        if not self.output_edit.text().strip():
            self.output_edit.setText(str(path.parent))
        try:
            from .audio import probe_duration

            duration = probe_duration(path)
            self.meta_video.setText(self._format_duration(duration))
            if self.state == "idle":
                self._stage_key = "已选择视频，点击“开始生成字幕”"
                self.stage_label.setText(tr(self._stage_key))
        except Exception as exc:
            self.meta_video.setText("—")
            self._append_log(tr("读取视频信息失败：{error}", error=exc))
        self._save_settings()

    def _browse_output(self) -> None:
        path = QFileDialog.getExistingDirectory(
            self, tr("选择输出文件夹"), self.output_edit.text().strip() or str(Path.home())
        )
        if path:
            self.output_edit.setText(path)

    def _on_only_source_toggled(self, checked: bool) -> None:
        self.target1_combo.setEnabled(not checked)
        self.target2_combo.setEnabled(not checked)
        self.provider_button.setEnabled(not checked)

    def _on_model_changed(self, _index: int) -> None:
        self._update_model_status()
        self._fill_target_combos()
        if not self.worker:
            self.settings.model = self.model_combo.currentData() or "kotoba-v2.1"
            self._save_settings()

    def _on_preset_changed(self, _index: int) -> None:
        if not self.worker:
            self.settings.compute_preset = self.preset_combo.currentData() or "safe"

    def _on_target_changed(self, _index: int) -> None:
        if self.worker:
            return
        t1 = self.target1_combo.currentData() or ""
        t2 = self.target2_combo.currentData() or ""
        if t1 and t2 == t1:
            t2 = ""
        # Keep the secondary list in sync with the primary choice.
        allowed = self._allowed_targets()
        if t1:
            self._populate_target2(allowed, t1, t2)
        self.settings.translation_targets = [t for t in (t1, t2) if t] or ["zh"]

    def _change_ui_language(self, _index: int) -> None:
        code = self.ui_language_combo.currentData() or "zh_CN"
        if code == self.settings.ui_language:
            return
        set_language(code)
        self.settings.ui_language = code
        self._save_settings()
        self._retranslate_ui()

    def _retranslate_ui(self) -> None:
        self.setWindowTitle(tr("KotobaSub · 日语视频双语字幕"))
        self._apply_translations()
        self.title_label.setText("KotobaSub")
        self._fill_preset_combo()
        self._fill_model_combo()
        self._fill_target_combos()
        self._update_provider_summary()
        self._update_footer()
        self._refresh_left_min_height()
        self.banner.setVisible(False)
        self._apply_state_texts()
        # GPU chip and logs are dynamic; GPU label is refreshed from stored info.
        if hasattr(self, "_gpu_info"):
            self._on_env(self._gpu_info)

    def _apply_state_texts(self) -> None:
        state = self.state
        if state == "running":
            self.pill.setText(tr("运行中"))
            self.pill.setObjectName("PillRun")
        elif state == "done":
            self.pill.setText(tr("已完成"))
            self.pill.setObjectName("PillDone")
            self.stage_label.setText(tr("字幕生成完成"))
        elif state == "error":
            self.pill.setText(tr("失败"))
            self.pill.setObjectName("PillError")
            self.stage_label.setText(tr("任务失败"))
        elif state == "cancelled":
            self.pill.setText(tr("空闲"))
            self.pill.setObjectName("PillIdle")
            self.stage_label.setText(tr("已取消"))
        else:
            self.pill.setText(tr("空闲"))
            self.pill.setObjectName("PillIdle")
            self.stage_label.setText(tr(self._stage_key))
        try:
            self.pill.style().unpolish(self.pill)
            self.pill.style().polish(self.pill)
        except Exception:
            pass

    def _open_advanced(self) -> None:
        dialog = AdvancedDialog(self.settings, self)
        if dialog.exec() == QDialog.Accepted:
            for key, value in dialog.values().items():
                setattr(self.settings, key, value)
            self._save_settings()

    def _open_provider_dialog(self) -> None:
        dialog = ProviderDialog(self.settings, self)
        if dialog.exec() == QDialog.Accepted:
            self.settings.translation_provider = dialog._result_profile
            self._save_settings()
            self._update_provider_summary()

    def _open_model_manager(self) -> None:
        dialog = ModelManagerDialog(self.settings, lambda: self.worker is not None, self)
        dialog.exec()
        self._fill_model_combo(self.settings.model)
        self.settings.model = self.model_combo.currentData() or "kotoba-v2.1"
        self._update_model_status()
        self._fill_target_combos()
        self._save_settings()

    def _start(self) -> None:
        if self.worker is not None:
            return
        video_text = self.video_edit.text().strip()
        if not video_text:
            QMessageBox.information(self, tr("请选择视频"), tr("请先选择一个视频文件。"))
            return
        video = Path(video_text)
        if not video.exists():
            QMessageBox.warning(self, tr("文件不存在"), tr("找不到视频：\n{video}", video=video))
            return
        ok, message = self._apply_settings_from_ui()
        if not ok:
            QMessageBox.warning(self, tr("设置错误"), message)
            return
        translate_enabled = not self.only_source_check.isChecked()
        if translate_enabled:
            try:
                provider = resolve_provider(self.settings)
            except Exception as exc:
                QMessageBox.warning(self, tr("设置错误"), str(exc))
                return
            if provider.requires_key and not provider.api_key:
                QMessageBox.warning(
                    self,
                    tr("需要 API Key"),
                    tr("翻译需要 {provider} 的 API Key。请打开「翻译服务…」填写密钥，或勾选“仅生成识别语言字幕”。", provider=provider.name),
                )
                return
            t1 = self.target1_combo.currentData() or ""
            t2 = self.target2_combo.currentData() or ""
            if not t1 and not t2:
                QMessageBox.warning(self, tr("设置错误"), tr("未选择有效的翻译目标。请选择至少一个目标语言，或勾选仅生成识别语言字幕。"))
                return
            if t1 and t2 and t1 == t2:
                QMessageBox.warning(self, tr("设置错误"), tr("两个翻译目标不能相同。"))
                return
        if not find_ffmpeg():
            QMessageBox.critical(self, tr("缺少 FFmpeg"), tr("未找到 ffmpeg.exe。请重新安装或把 FFmpeg 放到 tools\\ffmpeg。"))
            return
        output_text = self.output_edit.text().strip()
        output_dir = Path(output_text) if output_text else video.parent
        try:
            output_dir.mkdir(parents=True, exist_ok=True)
            probe = output_dir / ".write_test"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
        except Exception as exc:
            QMessageBox.critical(
                self,
                tr("输出目录不可写"),
                tr("无法写入输出目录：\n{path}\n\n{error}\n\n请改选一个可写目录，例如 D 盘下的普通文件夹。", path=output_dir, error=exc),
            )
            return
        self.settings.last_video_dir = str(video.parent)
        self.settings.output_dir = str(output_dir)
        self._save_settings()
        self.result = None
        self.open_output_button.setEnabled(False)
        self.banner.setVisible(False)
        self.log_view.clear()
        self.progress.setValue(0)
        self.percent_label.setText("0%")
        self.stage_label.setText(tr("启动任务…"))
        self.meta_engine.setText("—")
        self.meta_elapsed.setText("00:00")
        self.started_at = time.monotonic()
        self._set_state("running")
        self._append_log(tr("开始处理：{name}", name=video.name))
        if not translate_enabled:
            self._append_log(tr("仅生成识别语言字幕，未启用翻译。"))
        options = PipelineOptions(
            input_path=video,
            output_dir=output_dir,
            settings=self.settings,
            translate=translate_enabled,
            force=False,
            cancel=threading.Event(),
        )
        self.worker = PipelineWorker(options)
        self.worker.progress.connect(self._on_progress)
        self.worker.log.connect(self._append_log)
        self.worker.success.connect(self._on_success)
        self.worker.failure.connect(self._on_failure)
        self.worker.cancelled.connect(self._on_cancelled)
        self.worker.finished.connect(self._on_worker_finished)
        self.worker.start()
        self.elapsed_timer.start(1000)

    def _cancel(self) -> None:
        if self.worker is None:
            return
        self.worker.options.cancel.set()
        self.cancel_button.setEnabled(False)
        self.stage_label.setText(tr("正在取消…（当前分段结束后停止）"))
        self._append_log(tr("用户请求取消"))

    def _on_progress(self, percent: int, message: str) -> None:
        value = max(0, min(100, percent))
        self.progress.setValue(value)
        self.percent_label.setText(f"{value}%")
        if message:
            self.stage_label.setText(message)
            if value % 10 < 2:
                self._append_log(message)

    def _on_success(self, result: PipelineResult) -> None:
        self.result = result
        self._set_state("done")
        self.progress.setValue(100)
        self.percent_label.setText("100%")
        self.stage_label.setText(tr("字幕生成完成"))
        self.meta_engine.setText(f"{result.model_used} · {result.device}")
        self.open_output_button.setEnabled(True)
        files = []
        if result.source_srt:
            source_label = result.source_display_name or result.source_language_name
            files.append(f"{source_label}: {result.source_srt.name}")
        for code, path in result.target_srts.items():
            files.append(f"{target_display_name(code, 'en_US' if is_english() else 'zh_CN')}: {path.name}")
        if result.mixed_srt:
            files.append(f"{'Mixed' if is_english() else '混合'}: {result.mixed_srt.name}")
        self.banner.setText(tr("✓ 已生成 {files}", files=" · ".join(files)))
        self.banner.setStyleSheet("background:#12301f;color:#8ff0b0;border:1px solid #26593b;border-radius:10px;padding:10px;")
        self.banner.setVisible(True)
        self._append_log(tr("输出文件："))
        for name in files:
            self._append_log("  " + name)
        if result.warnings:
            self.banner.setStyleSheet("background:#332813;color:#ffd28a;border:1px solid #5e4821;border-radius:10px;padding:10px;")
            self.banner.setText(tr("字幕已生成，但部分翻译未完成：{warnings}", warnings="; ".join(result.warnings)[:600]))
        self._append_log(tr("任务完成，用时 {elapsed}。", elapsed=self._format_elapsed(result.elapsed)))
        if self.close_when_done:
            self.close()

    def _on_failure(self, message: str, details: str) -> None:
        self._set_state("error")
        self._append_log(tr("失败") + f": {message}")
        self._append_log(details[-4000:])
        box = QMessageBox(self)
        box.setWindowTitle(tr("任务失败"))
        box.setIcon(QMessageBox.Critical)
        box.setText(tr("无法完成字幕生成。"))
        box.setInformativeText(message[:1500])
        box.setDetailedText(details[-6000:])
        box.exec()
        if self.close_when_done:
            self.close()

    def _on_cancelled(self) -> None:
        self._set_state("cancelled")
        self._append_log(tr("任务已取消。已生成的字幕文件会保留。"))
        if self.close_when_done:
            self.close()

    def _on_worker_finished(self) -> None:
        self.elapsed_timer.stop()
        worker = self.worker
        self.worker = None
        if worker is not None:
            worker.deleteLater()
        self._refresh_controls()
        if self.close_when_done:
            QTimer.singleShot(0, self.close)

    def _tick_elapsed(self) -> None:
        if self.started_at:
            self.meta_elapsed.setText(self._format_duration(time.monotonic() - self.started_at))

    # ------------------------------------------------------------- env
    def _start_env_check(self) -> None:
        self.env_worker = EnvWorker()
        self.env_worker.done.connect(self._on_env)
        self.env_worker.start()

    def _on_env(self, info: dict) -> None:
        self._gpu_info = dict(info)
        self._gpu_ok = bool(info.get("cuda_available"))
        name = info.get("name") or tr("NVIDIA GPU")
        if self._gpu_ok:
            mem = info.get("memory_total_mb") or 0
            self.gpu_chip.setText(tr("● {name} · {mem}MB · CUDA 就绪", name=name, mem=mem))
            self.gpu_chip.setObjectName("Chip")
        else:
            self.gpu_chip.setText(tr("● CUDA 不可用 · 将使用 CPU"))
            self.gpu_chip.setObjectName("ChipWarn")
        self.gpu_chip.style().unpolish(self.gpu_chip)
        self.gpu_chip.style().polish(self.gpu_chip)

    # --------------------------------------------------------------- helpers
    def _set_state(self, state: str) -> None:
        self.state = state
        running = state == "running"
        self.start_button.setEnabled(not running)
        self.cancel_button.setEnabled(running)
        for widget in (
            self.model_combo,
            self.preset_combo,
            self.target1_combo,
            self.target2_combo,
            self.only_source_check,
            self.provider_button,
            self.model_manager_button,
            self.advanced_button,
        ):
            widget.setEnabled(not running)
        if state == "running":
            self.pill.setText(tr("运行中"))
            self.pill.setObjectName("PillRun")
            self.elapsed_timer.start(1000)
        elif state == "done":
            self.pill.setText(tr("已完成"))
            self.pill.setObjectName("PillDone")
            self.stage_label.setText(tr("字幕生成完成"))
            self.elapsed_timer.stop()
        elif state == "error":
            self.pill.setText(tr("失败"))
            self.pill.setObjectName("PillError")
            self.stage_label.setText(tr("任务失败"))
            self.elapsed_timer.stop()
        elif state == "cancelled":
            self.pill.setText(tr("空闲"))
            self.pill.setObjectName("PillIdle")
            self.stage_label.setText(tr("已取消"))
            self.elapsed_timer.stop()
        else:
            self.pill.setText(tr("空闲"))
            self.pill.setObjectName("PillIdle")
            self.stage_label.setText(tr(self._stage_key))
            self.elapsed_timer.stop()
        self.pill.style().unpolish(self.pill)
        self.pill.style().polish(self.pill)
        if state != "running":
            self._refresh_controls()

    def _refresh_controls(self) -> None:
        if self.worker is not None:
            return
        only_source = self.only_source_check.isChecked()
        self.target1_combo.setEnabled(not only_source)
        self.target2_combo.setEnabled(not only_source)
        self.provider_button.setEnabled(not only_source)
        self.start_button.setEnabled(True)
        self.cancel_button.setEnabled(False)

    def _append_log(self, message: str) -> None:
        if not message:
            return
        stamp = time.strftime("%H:%M:%S")
        for line in str(message).splitlines():
            self.log_view.appendPlainText(f"[{stamp}] {line}")

    def _open_output(self) -> None:
        if self.result:
            open_folder(self.result.output_dir)
        elif self.output_edit.text().strip():
            open_folder(Path(self.output_edit.text().strip()))

    def _open_logs(self) -> None:
        open_folder(logs_dir())

    def _copy_log(self) -> None:
        QApplication.clipboard().setText(self.log_view.toPlainText())

    def _format_duration(self, seconds: float) -> str:
        seconds = int(max(0, seconds))
        h, rem = divmod(seconds, 3600)
        m, s = divmod(rem, 60)
        return f"{h:d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"

    def _format_elapsed(self, seconds: float) -> str:
        return self._format_duration(seconds)

    # --------------------------------------------------------------- events
    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        for url in event.mimeData().urls():
            if url.isLocalFile():
                path = Path(url.toLocalFile())
                if path.is_file():
                    self._set_video(path)
                    event.acceptProposedAction()
                    return

    def closeEvent(self, event) -> None:
        if self.worker is not None:
            if self.close_when_done:
                event.ignore()
                return
            reply = QMessageBox.question(
                self,
                tr("任务正在运行"),
                tr("字幕任务仍在运行。确定取消并退出吗？"),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if reply == QMessageBox.Yes:
                self.close_when_done = True
                self._cancel()
                self.stage_label.setText(tr("正在取消并退出…"))
            event.ignore()
            return
        self._save_settings()
        if self.env_worker and self.env_worker.isRunning():
            self.env_worker.wait(1500)
        event.accept()


def run_gui() -> int:
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("KotobaSub.Desktop.1")
        except Exception:
            pass
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setWindowIcon(_icon())
    app.setStyleSheet(QSS)
    app.setFont(QFont("Microsoft YaHei UI", 10))
    window = MainWindow()
    app.setApplicationDisplayName(tr("KotobaSub · 日语视频双语字幕"))
    window.show()
    return app.exec()
