"""녹음기 화면"""
import datetime
import os
import subprocess
import sys
import threading

from PySide6.QtCore import QObject, QRectF, QSettings, QSize, QStandardPaths, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QKeySequence, QLinearGradient, QPainter, QShortcut
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog, QFrame, QHBoxLayout,
                               QInputDialog, QLabel, QListWidget, QListWidgetItem, QMainWindow,
                               QMessageBox, QProgressDialog, QPushButton, QSpinBox, QVBoxLayout,
                               QWidget)

from . import APP_NAME, CREDIT, __version__, audio, updater

FORMATS = [("MP3 · 192kbps (추천)", "mp3", 192), ("MP3 · 320kbps (고음질)", "mp3", 320),
           ("MP3 · 128kbps (작은 용량)", "mp3", 128), ("WAV (무손실, 용량 큼)", "wav", 0)]
AUDIO_EXTS = (".mp3", ".wav")


def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def icon_path():
    for base in (app_dir(), getattr(sys, "_MEIPASS", "")):
        p = os.path.join(base, "icon.ico")
        if base and os.path.exists(p):
            return p
    return ""


def fmt_time(sec):
    sec = int(sec)
    return f"{sec // 3600:02d}:{sec % 3600 // 60:02d}:{sec % 60:02d}"


def human_size(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


def open_file(path):
    if sys.platform.startswith("win"):
        os.startfile(path)
    else:
        subprocess.Popen(["xdg-open", path])


class LevelMeter(QWidget):
    """소리 크기 막대"""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(16)
        self.level = 0.0
        self.peak = 0.0

    def set_level(self, v):
        # 사람 귀에 맞게 dB 로 바꿔서 표시 (-60dB ~ 0dB)
        import math
        db = 20 * math.log10(max(v, 1e-6))
        x = max(0.0, min(1.0, (db + 60) / 60))
        self.level = max(x, self.level * 0.82)
        self.peak = x if x > self.peak else max(0.0, self.peak - 0.012)
        self.update()

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#232328"))
        p.drawRoundedRect(r, 7, 7)
        if self.level > 0.005:
            g = QLinearGradient(r.left(), 0, r.right(), 0)
            g.setColorAt(0.0, QColor("#2fbf71"))
            g.setColorAt(0.7, QColor("#e8c547"))
            g.setColorAt(1.0, QColor("#ef4b4b"))
            fill = QRectF(r.left(), r.top(), r.width() * self.level, r.height())
            p.setBrush(g)
            p.drawRoundedRect(fill, 7, 7)
        if self.peak > 0.01:
            x = r.left() + r.width() * self.peak
            p.fillRect(QRectF(x - 1.5, r.top() + 2, 3, r.height() - 4), QColor("#ffffff"))
        p.end()


class RecordButton(QPushButton):
    """큰 동그란 녹음 버튼 (녹음 중엔 네모 = 정지)"""

    def __init__(self):
        super().__init__()
        self.setFixedSize(92, 92)
        self.setCursor(Qt.PointingHandCursor)
        self.recording = False
        self.setToolTip("녹음 시작 / 정지 (F9)")

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(3, 3, -3, -3)
        hover = self.underMouse()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#3a2025" if hover else "#2c1b1f"))
        p.drawEllipse(r)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#ff4d57" if hover else "#ef3b46"))
        if self.recording:
            s = r.width() * 0.34
            c = r.center()
            p.drawRoundedRect(QRectF(c.x() - s / 2, c.y() - s / 2, s, s), 6, 6)
        else:
            p.drawEllipse(r.adjusted(18, 18, -18, -18))
        p.end()


class _Bus(QObject):
    devices = Signal(object, str)
    error = Signal(str)
    sound = Signal()
    update = Signal(str)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = QSettings("BlueRocket", "SoundRecorder")
        self.setWindowTitle(APP_NAME)
        ic = icon_path()
        if ic:
            self.setWindowIcon(QIcon(ic))
        self.recorder = None
        self.bus = _Bus()
        self.bus.devices.connect(self._on_devices)
        self.bus.error.connect(self._on_error)
        self.bus.sound.connect(lambda: self._set_status("● 녹음 중", "#ff5a63"))
        self.bus.update.connect(self._on_update_found)

        root = QWidget()
        self.setCentralWidget(root)
        lay = QVBoxLayout(root)
        lay.setContentsMargins(22, 18, 22, 12)
        lay.setSpacing(10)

        # 제목
        head = QHBoxLayout()
        title = QLabel(APP_NAME)
        title.setObjectName("title")
        sub = QLabel("컴퓨터에서 나오는 소리를 그대로 녹음 (마이크 X)")
        sub.setObjectName("sub")
        tv = QVBoxLayout()
        tv.setSpacing(0)
        tv.addWidget(title)
        tv.addWidget(sub)
        head.addLayout(tv)
        head.addStretch(1)
        lay.addLayout(head)

        # 장치 선택
        dev_row = QHBoxLayout()
        dev_row.addWidget(QLabel("녹음할 소리"))
        self.dev = QComboBox()
        self.dev.setMinimumWidth(260)
        dev_row.addWidget(self.dev, 1)
        self.btn_refresh = QPushButton("새로고침")
        self.btn_refresh.clicked.connect(self.load_devices)
        dev_row.addWidget(self.btn_refresh)
        lay.addLayout(dev_row)

        # 녹음 패널
        panel = QFrame()
        panel.setObjectName("panel")
        pl = QVBoxLayout(panel)
        pl.setContentsMargins(20, 16, 20, 18)
        pl.setSpacing(10)
        self.lbl_time = QLabel("00:00:00")
        self.lbl_time.setObjectName("time")
        self.lbl_time.setAlignment(Qt.AlignCenter)
        self.lbl_status = QLabel("대기 중")
        self.lbl_status.setObjectName("status")
        self.lbl_status.setAlignment(Qt.AlignCenter)
        pl.addWidget(self.lbl_time)
        pl.addWidget(self.lbl_status)
        self.meter = LevelMeter()
        pl.addWidget(self.meter)
        btns = QHBoxLayout()
        btns.addStretch(1)
        self.btn_pause = QPushButton("일시정지")
        self.btn_pause.setObjectName("side")
        self.btn_pause.setEnabled(False)
        self.btn_pause.clicked.connect(self.toggle_pause)
        self.btn_rec = RecordButton()
        self.btn_rec.clicked.connect(self.toggle_record)
        self.btn_open_last = QPushButton("들어보기")
        self.btn_open_last.setObjectName("side")
        self.btn_open_last.setEnabled(False)
        self.btn_open_last.clicked.connect(self.play_last)
        btns.addWidget(self.btn_pause)
        btns.addSpacing(18)
        btns.addWidget(self.btn_rec)
        btns.addSpacing(18)
        btns.addWidget(self.btn_open_last)
        btns.addStretch(1)
        pl.addLayout(btns)
        lay.addWidget(panel)

        # 옵션
        opt = QHBoxLayout()
        opt.addWidget(QLabel("저장 형식"))
        self.fmt = QComboBox()
        for label, _, _ in FORMATS:
            self.fmt.addItem(label)
        self.fmt.setCurrentIndex(int(self.settings.value("fmt", 0)))
        opt.addWidget(self.fmt, 1)
        lay.addLayout(opt)

        opt2 = QHBoxLayout()
        self.chk_wait = QCheckBox("소리가 나오면 녹음 시작")
        self.chk_wait.setToolTip("녹음 버튼을 눌러 두면, 영상이 재생되어 소리가 나올 때부터 녹음합니다")
        self.chk_wait.setChecked(self.settings.value("wait", False, bool))
        self.chk_auto = QCheckBox("자동 정지")
        self.chk_auto.setChecked(self.settings.value("auto", False, bool))
        self.spin_auto = QSpinBox()
        self.spin_auto.setRange(1, 600)
        self.spin_auto.setSuffix(" 분 후")
        self.spin_auto.setValue(int(self.settings.value("auto_min", 60)))
        opt2.addWidget(self.chk_wait)
        opt2.addSpacing(16)
        opt2.addWidget(self.chk_auto)
        opt2.addWidget(self.spin_auto)
        opt2.addStretch(1)
        lay.addLayout(opt2)

        # 저장 폴더
        folder_row = QHBoxLayout()
        folder_row.addWidget(QLabel("저장 폴더"))
        default_dir = os.path.join(QStandardPaths.writableLocation(QStandardPaths.MusicLocation)
                                   or os.path.expanduser("~"), "녹음")
        self.folder = self.settings.value("folder", default_dir)
        self.lbl_folder = QLabel()
        self.lbl_folder.setObjectName("folder")
        self.lbl_folder.setTextInteractionFlags(Qt.TextSelectableByMouse)
        folder_row.addWidget(self.lbl_folder, 1)
        b = QPushButton("변경")
        b.clicked.connect(self.change_folder)
        folder_row.addWidget(b)
        b = QPushButton("폴더 열기")
        b.clicked.connect(lambda: (os.makedirs(self.folder, exist_ok=True), open_file(self.folder)))
        folder_row.addWidget(b)
        lay.addLayout(folder_row)

        # 녹음 목록
        lay.addWidget(QLabel("녹음한 파일  (더블클릭하면 재생)"))
        self.list = QListWidget()
        self.list.setObjectName("files")
        self.list.itemDoubleClicked.connect(lambda it: open_file(it.data(Qt.UserRole)))
        self.list.setIconSize(QSize(18, 18))
        lay.addWidget(self.list, 1)
        lb = QHBoxLayout()
        for text, slot in (("재생", self.play_selected), ("탐색기에서 보기", self.show_selected),
                           ("이름 바꾸기", self.rename_selected), ("삭제", self.delete_selected)):
            b = QPushButton(text)
            b.clicked.connect(slot)
            lb.addWidget(b)
        lb.addStretch(1)
        lay.addLayout(lb)

        # 아래 표시줄
        foot = QHBoxLayout()
        self.lbl_credit = QLabel(f"{CREDIT}  ·  v{__version__}")
        self.lbl_credit.setObjectName("credit")
        foot.addWidget(self.lbl_credit)
        foot.addStretch(1)
        self.btn_update = QPushButton("")
        self.btn_update.setObjectName("update")
        self.btn_update.hide()
        self.btn_update.clicked.connect(self.do_update)
        foot.addWidget(self.btn_update)
        lay.addLayout(foot)

        # 단축키
        QShortcut(QKeySequence("F9"), self, activated=self.toggle_record)
        QShortcut(QKeySequence("Ctrl+R"), self, activated=self.toggle_record)
        QShortcut(QKeySequence("F10"), self, activated=self.toggle_pause)
        QShortcut(QKeySequence("F2"), self, activated=self.rename_selected)
        QShortcut(QKeySequence("Del"), self, activated=self.delete_selected)

        self.timer = QTimer(self, interval=100, timeout=self._tick)
        self.timer.start()
        self._apply_style()
        self._show_folder()
        self.refresh_list()
        self.resize(560, 720)
        geo = self.settings.value("geometry")
        if geo is not None:
            self.restoreGeometry(geo)
        QTimer.singleShot(50, self.load_devices)
        QTimer.singleShot(1500, self.check_update)

    # ================================================================ 장치
    def load_devices(self):
        self.dev.clear()
        self.dev.addItem("장치 찾는 중…")
        self.dev.setEnabled(False)

        def work():
            try:
                self.bus.devices.emit(audio.list_outputs(), "")
            except Exception as e:
                self.bus.devices.emit([], str(e))

        threading.Thread(target=work, daemon=True).start()

    def _on_devices(self, devs, err):
        self.dev.clear()
        self.dev.setEnabled(True)
        if not devs:
            self.dev.addItem("소리 장치를 찾지 못했습니다")
            if err:
                self._set_status(f"장치 오류: {err}", "#ef9a4b")
            return
        saved = self.settings.value("device_name", "")
        pick = 0
        for i, (did, name, is_default) in enumerate(devs):
            self.dev.addItem(f"{name}" + ("  (기본)" if is_default else ""), did)
            if is_default and not saved:
                pick = i
        if saved:
            for i, (did, name, _) in enumerate(devs):
                if name == saved:
                    pick = i
                    break
            else:
                pick = next((i for i, d in enumerate(devs) if d[2]), 0)
        self.dev.setCurrentIndex(pick)

    # ================================================================ 녹음
    def toggle_record(self):
        if self.recorder is None:
            self.start_record()
        else:
            self.stop_record()

    def start_record(self):
        did = self.dev.currentData()
        if not did:
            QMessageBox.warning(self, APP_NAME, "녹음할 소리 장치가 없습니다.\n'새로고침'을 눌러 보세요.")
            return
        label, fmt, br = FORMATS[self.fmt.currentIndex()]
        try:
            os.makedirs(self.folder, exist_ok=True)
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, f"저장 폴더를 만들 수 없습니다.\n{e}")
            return
        name = datetime.datetime.now().strftime("녹음_%Y-%m-%d_%H%M%S") + "." + fmt
        path = os.path.join(self.folder, name)
        self.recorder = audio.Recorder(did, path, fmt, br, self.chk_wait.isChecked(),
                                       on_error=self.bus.error.emit, on_sound=self.bus.sound.emit)
        self.recorder.start()
        self.settings.setValue("device_name", self.dev.currentText().replace("  (기본)", ""))
        self._save_options()
        self.btn_rec.recording = True
        self.btn_rec.update()
        self.btn_pause.setEnabled(True)
        self.btn_pause.setText("일시정지")
        for w in (self.dev, self.fmt, self.btn_refresh, self.chk_wait):
            w.setEnabled(False)
        if self.chk_wait.isChecked():
            self._set_status("소리 기다리는 중… (영상을 재생하세요)", "#e8c547")
        else:
            self._set_status("● 녹음 중", "#ff5a63")

    def stop_record(self, quiet=False):
        rec = self.recorder
        if rec is None:
            return
        self.recorder = None
        rec.stop()
        self.btn_rec.recording = False
        self.btn_rec.update()
        self.btn_pause.setEnabled(False)
        for w in (self.dev, self.fmt, self.btn_refresh, self.chk_wait):
            w.setEnabled(True)
        self.meter.set_level(0)
        self.setWindowTitle(APP_NAME)
        if rec.frames == 0:
            try:
                os.remove(rec.path)
            except OSError:
                pass
            self._set_status("녹음된 소리가 없어서 저장하지 않았습니다", "#ef9a4b")
            return
        self.last_path = rec.path
        self.btn_open_last.setEnabled(True)
        self._set_status(f"저장됨: {os.path.basename(rec.path)}  ({fmt_time(rec.seconds)})", "#2fbf71")
        self.refresh_list(select=rec.path)

    def toggle_pause(self):
        if self.recorder is None:
            return
        self.recorder.paused = not self.recorder.paused
        if self.recorder.paused:
            self.btn_pause.setText("이어서 녹음")
            self._set_status("일시정지", "#e8c547")
        else:
            self.btn_pause.setText("일시정지")
            self._set_status("● 녹음 중", "#ff5a63")

    def _tick(self):
        rec = self.recorder
        if rec is None:
            if self.meter.level > 0 or self.meter.peak > 0:
                self.meter.set_level(0)
            return
        self.meter.set_level(rec.level)
        t = fmt_time(rec.seconds)
        self.lbl_time.setText(t)
        self.setWindowTitle(f"● {t} - {APP_NAME}")
        if self.chk_auto.isChecked() and rec.seconds >= self.spin_auto.value() * 60:
            self.stop_record()
            self._set_status(self.lbl_status.text() + "  · 자동 정지", "#2fbf71")

    def _on_error(self, msg):
        self.stop_record()
        QMessageBox.warning(self, APP_NAME, f"녹음 중 문제가 생겼습니다.\n\n{msg}\n\n"
                                            "소리 장치를 확인하고 '새로고침' 후 다시 해 보세요.")

    def _set_status(self, text, color="#a0a0a8"):
        self.lbl_status.setText(text)
        self.lbl_status.setStyleSheet(f"color:{color}")

    def _save_options(self):
        s = self.settings
        s.setValue("fmt", self.fmt.currentIndex())
        s.setValue("wait", self.chk_wait.isChecked())
        s.setValue("auto", self.chk_auto.isChecked())
        s.setValue("auto_min", self.spin_auto.value())

    # ================================================================ 파일 목록
    def _show_folder(self):
        self.lbl_folder.setText(self.folder)
        self.lbl_folder.setToolTip(self.folder)

    def change_folder(self):
        d = QFileDialog.getExistingDirectory(self, "저장 폴더 선택", self.folder)
        if d:
            self.folder = os.path.normpath(d)
            self.settings.setValue("folder", self.folder)
            self._show_folder()
            self.refresh_list()

    def refresh_list(self, select=None):
        self.list.clear()
        try:
            files = [os.path.join(self.folder, f) for f in os.listdir(self.folder)
                     if f.lower().endswith(AUDIO_EXTS)]
        except OSError:
            files = []
        files.sort(key=lambda p: os.path.getmtime(p), reverse=True)
        for p in files[:300]:
            st = os.stat(p)
            when = datetime.datetime.fromtimestamp(st.st_mtime).strftime("%m-%d %H:%M")
            it = QListWidgetItem(f"{os.path.basename(p)}\n{when}  ·  {human_size(st.st_size)}")
            it.setData(Qt.UserRole, p)
            self.list.addItem(it)
            if select and os.path.normcase(p) == os.path.normcase(select):
                self.list.setCurrentItem(it)
        if not files:
            it = QListWidgetItem("아직 녹음한 파일이 없습니다")
            it.setFlags(Qt.NoItemFlags)
            self.list.addItem(it)

    def _selected(self):
        it = self.list.currentItem()
        return it.data(Qt.UserRole) if it else None

    def play_selected(self):
        p = self._selected()
        if p:
            open_file(p)

    def play_last(self):
        p = getattr(self, "last_path", None)
        if p and os.path.exists(p):
            open_file(p)

    def show_selected(self):
        p = self._selected()
        if not p:
            return
        if sys.platform.startswith("win"):
            subprocess.Popen(f'explorer /select,"{os.path.normpath(p)}"')
        else:
            open_file(os.path.dirname(p))

    def rename_selected(self):
        p = self._selected()
        if not p:
            return
        if self.recorder and os.path.normcase(p) == os.path.normcase(self.recorder.path):
            return
        stem, ext = os.path.splitext(os.path.basename(p))
        new, ok = QInputDialog.getText(self, "이름 바꾸기", "새 이름:", text=stem)
        new = (new or "").strip()
        if not ok or not new or new == stem:
            return
        for ch in '\\/:*?"<>|':
            new = new.replace(ch, "_")
        target = os.path.join(os.path.dirname(p), new + ext)
        if os.path.exists(target):
            QMessageBox.warning(self, "이름 바꾸기", "같은 이름의 파일이 이미 있습니다.")
            return
        try:
            os.rename(p, target)
        except OSError as e:
            QMessageBox.warning(self, "이름 바꾸기", f"바꿀 수 없습니다.\n{e}")
            return
        if getattr(self, "last_path", None) == p:
            self.last_path = target
        self.refresh_list(select=target)

    def delete_selected(self):
        p = self._selected()
        if not p:
            return
        if self.recorder and os.path.normcase(p) == os.path.normcase(self.recorder.path):
            return
        r = QMessageBox.question(self, "삭제", f"'{os.path.basename(p)}' 을(를) 휴지통으로 보낼까요?",
                                 QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
        if r != QMessageBox.Yes:
            return
        try:
            from send2trash import send2trash
            send2trash(p)
        except Exception as e:
            QMessageBox.warning(self, "삭제", f"삭제하지 못했습니다.\n{e}")
            return
        self.refresh_list()

    # ================================================================ 업데이트
    def check_update(self):
        def work():
            v = updater.latest_version()
            if updater.is_newer(v):
                self.bus.update.emit(v)

        threading.Thread(target=work, daemon=True).start()

    def _on_update_found(self, v):
        self.new_version = v
        self.btn_update.setText(f"⬆ 새 버전 {v} 업데이트")
        self.btn_update.show()
        if self.recorder is None and self.settings.value("skip_version", "") != v:
            r = QMessageBox.question(self, "업데이트", f"새 버전({v})이 나왔습니다. 지금 업데이트할까요?\n"
                                                    f"(지금 버전: {__version__})",
                                     QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
            if r == QMessageBox.Yes:
                self.do_update()
            else:
                self.settings.setValue("skip_version", v)

    def do_update(self):
        if self.recorder is not None:
            QMessageBox.information(self, "업데이트", "녹음을 멈춘 뒤에 업데이트해 주세요.")
            return
        if not updater.is_installed():
            # 포터블/개발용은 다운로드 페이지를 열어 줌
            import webbrowser
            webbrowser.open(updater.PAGE_URL)
            return
        dlg = QProgressDialog("새 버전을 받는 중…", "취소", 0, 100, self)
        dlg.setWindowTitle("업데이트")
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(0)

        def progress(got, total):
            if total:
                dlg.setValue(int(got * 100 / total))
            QApplication.processEvents()
            return not dlg.wasCanceled()

        try:
            path = updater.download_setup(progress)
        except Exception as e:
            dlg.close()
            QMessageBox.warning(self, "업데이트", f"새 버전을 받지 못했습니다.\n{e}")
            return
        dlg.close()
        updater.run_setup(path)
        self.close()

    # ================================================================ 기타
    def closeEvent(self, ev):
        if self.recorder is not None:
            r = QMessageBox.question(self, APP_NAME, "녹음 중입니다. 지금까지 녹음한 것을 저장하고 끝낼까요?",
                                     QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
            if r != QMessageBox.Yes:
                ev.ignore()
                return
            self.stop_record()
        self._save_options()
        self.settings.setValue("geometry", self.saveGeometry())
        super().closeEvent(ev)

    def _apply_style(self):
        self.setStyleSheet("""
            QMainWindow, QWidget{background:#17171a;color:#e6e6ea}
            QLabel#title{font-size:20pt;font-weight:bold;color:#ffffff}
            QLabel#sub{color:#8a8a92}
            QFrame#panel{background:#1f1f24;border:1px solid #2c2c33;border-radius:16px}
            QFrame#panel QWidget{background:transparent}
            QLabel#time{font-size:40pt;font-weight:bold;color:#ffffff;font-family:'Consolas','Malgun Gothic'}
            QLabel#status{font-size:11pt;color:#a0a0a8}
            QLabel#folder{color:#9fb7ff}
            QLabel#credit{color:#5b8ff0;font-weight:bold}
            QPushButton{background:#2a2a31;border:1px solid #3a3a42;border-radius:8px;padding:6px 12px}
            QPushButton:hover{background:#34343c}
            QPushButton:disabled{color:#5c5c64}
            QPushButton#side{min-width:84px;padding:9px 12px}
            QPushButton#update{background:#2f6fde;border:none;color:white;font-weight:bold}
            QComboBox, QSpinBox{background:#232328;border:1px solid #3a3a42;border-radius:8px;padding:5px 8px}
            QComboBox QAbstractItemView{background:#26262b;selection-background-color:#2f6fde}
            QListWidget#files{background:#1f1f24;border:1px solid #2c2c33;border-radius:10px;padding:4px}
            QListWidget#files::item{padding:6px 8px;border-radius:6px}
            QListWidget#files::item:selected{background:#2f6fde;color:white}
            QCheckBox::indicator{width:15px;height:15px;border:1px solid #5a5a63;border-radius:4px;background:#232328}
            QCheckBox::indicator:checked{background:#2f6fde;border-color:#2f6fde}
            QMessageBox QLabel{color:#e6e6ea}
        """)
