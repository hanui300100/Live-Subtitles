"""오디오 캡처: WASAPI 루프백(스피커로 나가는 소리) 또는 마이크.

캡처한 소리는 16 kHz 모노 float32 로 변환되어 queue 로 전달된다.
"""
from __future__ import annotations

import queue
import threading

import numpy as np
import pyaudiowpatch as pyaudio

try:
    import soxr
except ImportError:  # soxr 이 없으면 단순 선형 보간으로 리샘플
    soxr = None

TARGET_RATE = 16000


def list_devices() -> dict:
    """{'loopback': [이름...], 'mic': [이름...], 'default_loopback': 이름, 'default_mic': 이름}"""
    p = pyaudio.PyAudio()
    try:
        wasapi = p.get_host_api_info_by_type(pyaudio.paWASAPI)
        loopbacks, mics = [], []
        for i in range(p.get_device_count()):
            d = p.get_device_info_by_index(i)
            if d.get("hostApi") != wasapi["index"] or d.get("maxInputChannels", 0) <= 0:
                continue
            if d.get("isLoopbackDevice"):
                loopbacks.append(d["name"])
            else:
                mics.append(d["name"])
        default_lb = ""
        try:
            default_lb = p.get_default_wasapi_loopback()["name"]
        except Exception:
            pass
        default_mic = ""
        try:
            idx = wasapi.get("defaultInputDevice", -1)
            if idx is not None and idx >= 0:
                default_mic = p.get_device_info_by_index(idx)["name"]
        except Exception:
            pass
        return {"loopback": loopbacks, "mic": mics,
                "default_loopback": default_lb, "default_mic": default_mic}
    finally:
        p.terminate()


def _find_device(p: "pyaudio.PyAudio", source: str, name: str) -> dict:
    wasapi = p.get_host_api_info_by_type(pyaudio.paWASAPI)
    if name:
        for i in range(p.get_device_count()):
            d = p.get_device_info_by_index(i)
            if d.get("hostApi") != wasapi["index"] or d.get("maxInputChannels", 0) <= 0:
                continue
            if bool(d.get("isLoopbackDevice")) == (source == "loopback") and d["name"] == name:
                return d
    # 기본 장치
    if source == "loopback":
        return p.get_default_wasapi_loopback()
    idx = wasapi.get("defaultInputDevice", -1)
    if idx is None or idx < 0:
        raise RuntimeError("기본 마이크를 찾을 수 없습니다.")
    return p.get_device_info_by_index(idx)


class _Resampler:
    def __init__(self, in_rate: int):
        self.in_rate = in_rate
        self.stream = None
        if in_rate != TARGET_RATE and soxr is not None:
            self.stream = soxr.ResampleStream(in_rate, TARGET_RATE, 1, dtype="float32")

    def __call__(self, x: np.ndarray) -> np.ndarray:
        if self.in_rate == TARGET_RATE:
            return x
        if self.stream is not None:
            return self.stream.resample_chunk(x)
        n_out = int(round(len(x) * TARGET_RATE / self.in_rate))
        if n_out <= 0:
            return np.zeros(0, np.float32)
        xp = np.linspace(0.0, 1.0, num=len(x), endpoint=False)
        fp = np.linspace(0.0, 1.0, num=n_out, endpoint=False)
        return np.interp(fp, xp, x).astype(np.float32)


class AudioCapture:
    """콜백 방식으로 캡처하여 out_queue 에 16k 모노 청크(np.float32)를 넣는다."""

    def __init__(self, source: str, device_name: str, out_queue: "queue.Queue[np.ndarray]"):
        self.source = source
        self.device_name = device_name
        self.q = out_queue
        self.p = None
        self.stream = None
        self.device_label = ""
        self._lock = threading.Lock()
        self.level = 0.0  # 최근 음량(RMS)

    def start(self) -> None:
        self.p = pyaudio.PyAudio()
        dev = _find_device(self.p, self.source, self.device_name)
        self.device_label = dev["name"]
        channels = int(dev["maxInputChannels"])
        rate = int(dev["defaultSampleRate"])
        resample = _Resampler(rate)

        def callback(in_data, frame_count, time_info, status):
            x = np.frombuffer(in_data, dtype=np.float32)
            if channels > 1:
                x = x.reshape(-1, channels).mean(axis=1)
            y = resample(np.ascontiguousarray(x, dtype=np.float32))
            if len(y):
                self.level = float(np.sqrt(np.mean(y * y)))
                self.q.put(y)
            return (None, pyaudio.paContinue)

        self.stream = self.p.open(
            format=pyaudio.paFloat32,
            channels=channels,
            rate=rate,
            input=True,
            input_device_index=dev["index"],
            frames_per_buffer=int(rate * 0.05),
            stream_callback=callback,
        )
        self.stream.start_stream()

    def stop(self) -> None:
        with self._lock:
            if self.stream is not None:
                try:
                    self.stream.stop_stream()
                    self.stream.close()
                except Exception:
                    pass
                self.stream = None
            if self.p is not None:
                try:
                    self.p.terminate()
                except Exception:
                    pass
                self.p = None
