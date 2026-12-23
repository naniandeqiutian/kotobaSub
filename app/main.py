"""KotobaSub process entry point."""
from __future__ import annotations

import multiprocessing
import os
import sys
import traceback
from pathlib import Path

from . import APP_NAME
from .paths import setup_logging


def _configure_stdio() -> None:
    """Windowed PyInstaller builds can expose a cp1252/None stdout."""
    for name in ("stdout", "stderr"):
        stream = getattr(sys, name, None)
        if stream is None:
            try:
                setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))
            except Exception:
                pass
            continue
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def main() -> int:
    multiprocessing.freeze_support()
    _configure_stdio()
    logger = setup_logging()
    args = sys.argv[1:]
    if any(a == "--self-test" or a.startswith("--self-test=") for a in args):
        from .cli import main as cli_main

        return cli_main(args)
    if any(
        a in ("--cli", "--input", "-i", "--version", "-h", "--help")
        or a.startswith("--input=")
        for a in args
    ):
        from .cli import main as cli_main

        return cli_main(args)
    try:
        from .gui import run_gui

        return run_gui()
    except Exception as exc:
        logger.exception("GUI failed to start")
        try:
            from PySide6.QtWidgets import QApplication, QMessageBox

            app = QApplication.instance() or QApplication(sys.argv)
            QMessageBox.critical(
                None,
                "KotobaSub 启动失败",
                f"{type(exc).__name__}: {exc}\n\n详细日志：{Path.home() / 'AppData/Local/KotobaSub/logs/app.log'}",
            )
        except Exception:
            traceback.print_exc()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
