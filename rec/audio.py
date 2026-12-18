"""컴퓨터 소리(스피커 출력) 녹음 — 윈도우 WASAPI 루프백
마이크는 사용하지 않습니다.
"""
import math
import os
import sys
import threading
import wave

import numpy as np

SAMPLERATE = 48000
CHANNELS = 2
BLOCK = 1024                 # 한 번에 읽는 양 (약 0.02초)
SOUND_THRESHOLD = 0.003      # '소리 나올 때 시작' 기준

# 테스트용 가짜 소리 (윈도우가 아닌 곳에서 화면 확인할 때)
FAKE = os.environ.get("REC_FAKE") == "1"


def _com_init():
    if sys.platform.startswith("win"):
        try:
            import ctypes
            ctypes.windll.ole32.CoInitializeEx(None, 0)  # 이 스레드에서 오디오 장치 사용 준비
        except Exception:
            pass


def _soundcard():
    """soundcard 불러오기.
    주의: soundcard 는 처음 불러올 때 스스로 COM(윈도우 오디오) 준비를 하는데,
    그 전에 우리가 먼저 준비해 두면 '이미 준비됨' 응답을 오류로 보고 실패한다.
    그래서 반드시 불러온 '뒤에' _com_init() 을 한다."""
    import soundcard
    _com_init()
    return soundcard


def list_outputs():
    """녹음할 수 있는 소리 장치(스피커/헤드셋) 목록: [(id, 이름, 기본장치?)]"""
    if FAKE:
        return [("fake-1", "스피커 (Realtek High Definition Audio)", True),
                ("fake-2", "헤드셋 (USB Audio)", False)]
    result = {}

    def work():
        try:
            sc = _soundcard()
            default = sc.default_speaker()
            result["v"] = [(s.id, s.name, s.id == default.id) for s in sc.all_speakers()]
        except Exception as e:
            result["e"] = e

    t = threading.Thread(target=work, daemon=True)
    t.start()
    t.join(15)
    if "e" in result:
        raise result["e"]
    return result.get("v", [])


# ------------------------------------------------------------------ 저장
class Mp3Writer:
    def __init__(self, path, bitrate):
        import lameenc
        self.f = open(path, "wb")
        self.enc = lameenc.Encoder()
        self.enc.set_bit_rate(bitrate)
        self.enc.set_in_sample_rate(SAMPLERATE)
        self.enc.set_channels(CHANNELS)
        self.enc.set_quality(2)  # 2 = 고음질

    def write(self, pcm):
        self.f.write(self.enc.encode(pcm.tobytes()))

    def close(self):
        self.f.write(self.enc.flush())
        self.f.close()


class WavWriter:
    def __init__(self, path):
        self.w = wave.open(path, "wb")
        self.w.setnchannels(CHANNELS)
        self.w.setsampwidth(2)
        self.w.setframerate(SAMPLERATE)

    def write(self, pcm):
        self.w.writeframes(pcm.tobytes())

    def close(self):
        self.w.close()


def make_writer(path, fmt, bitrate):
    return WavWriter(path) if fmt == "wav" else Mp3Writer(path, bitrate)


# ------------------------------------------------------------------ 녹음
class Recorder:
    """별도 스레드에서 녹음. 화면 쪽은 frames / level / state 를 읽어 가면 됨."""

    def __init__(self, device_id, path, fmt="mp3", bitrate=192, wait_for_sound=False,
                 on_error=None, on_sound=None):
        self.device_id = device_id
        self.path = path
        self.fmt = fmt
        self.bitrate = bitrate
        self.waiting = wait_for_sound
        self.on_error = on_error
        self.on_sound = on_sound
        self.paused = False
        self.frames = 0          # 저장된 양 (샘플 수)
        self.level = 0.0         # 현재 소리 크기 0~1
        self.error = None
        self._stop = threading.Event()
        self._thread = None

    @property
    def seconds(self):
        return self.frames / SAMPLERATE

    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(10)

    def _source(self):
        if FAKE:
            return _FakeSource()
        sc = _soundcard()
        mic = sc.get_microphone(id=self.device_id, include_loopback=True)
        return mic.recorder(samplerate=SAMPLERATE, channels=CHANNELS, blocksize=BLOCK)

    def _run(self):
        writer = None
        try:
            writer = make_writer(self.path, self.fmt, self.bitrate)
            with self._source() as rec:
                while not self._stop.is_set():
                    data = rec.record(numframes=BLOCK)
                    if data.ndim == 1:
                        data = data[:, None]
                    if data.shape[1] == 1:
                        data = np.repeat(data, 2, axis=1)
                    elif data.shape[1] > 2:
                        data = data[:, :2]
                    peak = float(np.max(np.abs(data))) if len(data) else 0.0
                    self.level = min(1.0, peak)
                    if self.paused:
                        continue
                    if self.waiting:
                        if peak < SOUND_THRESHOLD:
                            continue
                        self.waiting = False
                        if self.on_sound:
                            self.on_sound()
                    pcm = (np.clip(data, -1.0, 1.0) * 32767).astype("<i2")
                    writer.write(np.ascontiguousarray(pcm))
                    self.frames += len(pcm)
        except Exception as e:  # 장치가 빠졌을 때 등
            self.error = str(e) or e.__class__.__name__
            if self.on_error:
                self.on_error(self.error)
        finally:
            self.level = 0.0
            if writer is not None:
                try:
                    writer.close()
                except Exception:
                    pass


class _FakeSource:
    """테스트용: 440Hz 소리를 실시간 속도로 만들어 냄"""

    def __enter__(self):
        import time
        self.t0 = time.perf_counter()
        self.n = 0
        return self

    def __exit__(self, *a):
        return False

    def record(self, numframes):
        import time
        target = self.t0 + (self.n + numframes) / SAMPLERATE
        delay = target - time.perf_counter()
        if delay > 0:
            time.sleep(delay)
        t = (np.arange(self.n, self.n + numframes) / SAMPLERATE)
        amp = 0.4 * (0.5 + 0.5 * math.sin(self.n / SAMPLERATE * 2))
        x = (amp * np.sin(2 * np.pi * 440 * t)).astype("float32")
        self.n += numframes
        return np.stack([x, x], axis=1)
