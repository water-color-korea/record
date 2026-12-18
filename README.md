# 소리 녹음기

**블루로켓(전종근) 개발** · 최신 버전 1.0.0

유튜브 등 **컴퓨터에서 나오는 소리를 그대로 녹음**하는 윈도우 프로그램입니다. (마이크 녹음 아님)

## 다운로드

- **[설치 파일 받기 (SoundRecorder_Setup.exe)](https://github.com/water-color-korea/record/raw/main/download/SoundRecorder_Setup.exe)** — 더블클릭 → 설치 (관리자 권한 필요 없음)
- **[포터블 받기 (SoundRecorder_Portable.zip)](https://github.com/water-color-korea/record/raw/main/download/SoundRecorder_Portable.zip)** — 압축 풀고 SoundRecorder.exe 실행

링크는 항상 최신 버전을 가리킵니다. 설치한 프로그램은 켤 때 새 버전을 확인해서 자동으로 업데이트해 줍니다.
처음 실행할 때 'Windows의 PC 보호' 창이 뜨면 **추가 정보 → 실행**을 누르세요.

## 사용법

1. 유튜브 등에서 녹음할 영상을 준비합니다.
2. 빨간 버튼(또는 F9)을 누르면 녹음 시작, 다시 누르면 정지·저장됩니다.
3. 저장된 파일은 아래 목록에 나오고, 더블클릭하면 재생됩니다. (기본 저장 위치: 음악\녹음)

- **소리가 나오면 녹음 시작**: 버튼을 미리 눌러 두면 소리가 나오는 순간부터 녹음 (앞쪽 무음 없음)
- **자동 정지**: 정해 둔 시간이 지나면 저장하고 멈춤
- 저장 형식: MP3 128 / 192 / 320kbps, WAV
- 일시정지(F10), 이름 바꾸기(F2), 휴지통으로 삭제(Delete)
- 녹음 중에도 다른 소리(알림음 등)까지 같이 녹음되니, 녹음할 때는 다른 소리를 꺼 두세요.

## 직접 실행 / 배포 파일 만들기 (개발용)

- **start.bat** — 처음 한 번은 필요한 것을 설치(1~3분), 그 다음부터 바로 실행
- **update.bat** — GitHub 에서 최신 코드 받기
- **build.bat** — `release` 폴더에 `SoundRecorder_Setup.exe`, `SoundRecorder_Portable.zip`, `version.txt` 생성
  → 이 세 파일을 저장소 `download` 폴더에 올리면 배포 링크와 자동 업데이트가 함께 갱신됩니다.
- 버전을 올릴 때는 `rec/__init__.py` 의 `__version__` 을 바꾸고 build.bat 실행
