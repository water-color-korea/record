@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem 배포용 파일을 만듭니다.
rem   release\SoundRecorder_Setup.exe  - 이 파일 하나만 다른 사람에게 주면 됩니다
rem   release\SoundRecorder_Portable.zip - 설치 없이 압축만 풀어 쓰는 버전
if not exist ".venv\Scripts\python.exe" (
    echo 먼저 start.bat 을 한 번 실행해 주세요.
    pause
    exit /b 1
)
tasklist /fi "imagename eq SoundRecorder.exe" | find /i "SoundRecorder.exe" >nul
if %errorlevel%==0 (
    echo 소리 녹음기가 켜져 있습니다. 모두 닫고 다시 실행해 주세요.
    if not "%1"=="nopause" pause
    exit /b 1
)
".venv\Scripts\python.exe" -m pip install pyinstaller -q
".venv\Scripts\python.exe" build_release.py
if errorlevel 1 (
    echo 만들기에 실패했습니다.
    if not "%1"=="nopause" pause
    exit /b 1
)
echo.
echo 완료! release 폴더를 엽니다.
if not "%1"=="nopause" (
    start "" explorer "%~dp0release"
    pause
)
