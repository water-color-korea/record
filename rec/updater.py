"""새 버전 확인 / 자동 업데이트
GitHub 저장소의 download/version.txt 에 적힌 버전이 더 높으면 업데이트를 권합니다.
"""
import os
import subprocess
import sys
import tempfile
import urllib.request

from . import __version__

BASE = "https://raw.githubusercontent.com/water-color-korea/record/main/download/"
VERSION_URL = BASE + "version.txt"
SETUP_URL = BASE + "SoundRecorder_Setup.exe"
PAGE_URL = "https://github.com/water-color-korea/record"


def _ver(s):
    try:
        return tuple(int(x) for x in s.strip().split("."))
    except ValueError:
        return (0,)


def latest_version(timeout=6):
    """최신 버전 문자열, 확인 못 하면 None"""
    try:
        req = urllib.request.Request(VERSION_URL, headers={"Cache-Control": "no-cache",
                                                           "User-Agent": "SoundRecorder"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read(64).decode("utf-8", "ignore").strip()
    except Exception:
        return None


def is_newer(v):
    return v is not None and _ver(v) > _ver(__version__)


def is_installed():
    """설치 파일로 설치된 경우(바로 업데이트 가능)"""
    if not getattr(sys, "frozen", False):
        return False
    return os.path.exists(os.path.join(os.path.dirname(sys.executable), "uninstall.exe"))


def download_setup(progress=None):
    """설치 파일을 임시 폴더에 받기. progress(받은 바이트, 전체 바이트)"""
    path = os.path.join(tempfile.gettempdir(), "SoundRecorder_Setup.exe")
    req = urllib.request.Request(SETUP_URL, headers={"User-Agent": "SoundRecorder"})
    with urllib.request.urlopen(req, timeout=30) as r, open(path, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        got = 0
        while True:
            chunk = r.read(256 * 1024)
            if not chunk:
                break
            f.write(chunk)
            got += len(chunk)
            if progress and not progress(got, total):
                raise RuntimeError("취소했습니다")
    return path


def run_setup(path):
    """설치 파일을 '자동 업데이트' 모드로 실행 (끝나면 녹음기가 다시 켜짐)"""
    subprocess.Popen([path, "--auto"], close_fds=True)
