"""소리 녹음기 — 컴퓨터에서 나오는 소리 녹음 (블루로켓(전종근) 개발)"""
import os
import sys
import traceback

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMessageBox

from rec import APP_ID, APP_NAME
from rec.ui import MainWindow, app_dir


def excepthook(et, ev, tb):
    text = "".join(traceback.format_exception(et, ev, tb))
    try:
        with open(os.path.join(app_dir(), "error.log"), "a", encoding="utf-8") as f:
            f.write(text + "\n")
    except OSError:
        pass
    try:
        QMessageBox.critical(None, "오류", f"문제가 생겼습니다. (error.log 에 기록됨)\n\n{ev}")
    except Exception:
        pass


def main():
    sys.excepthook = excepthook
    if sys.platform.startswith("win"):
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except Exception:
            pass
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    f = app.font()
    if sys.platform.startswith("win"):
        f.setFamily("Malgun Gothic")
    f.setPointSize(10)
    app.setFont(f)
    w = MainWindow()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
