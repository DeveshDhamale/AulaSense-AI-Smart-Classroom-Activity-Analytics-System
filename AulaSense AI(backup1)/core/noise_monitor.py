"""Privacy-preserving classroom noise intensity monitor (RMS energy only, no audio storage)."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import List, Optional, Tuple

import numpy as np
from PySide6.QtCore import QObject, Signal

from core.analytics_engine import NoiseSample
from utils.error_handler import AudioDeviceError
from utils.logger import get_logger

logger = get_logger("noise_monitor")


@dataclass(frozen=True)
class AudioInputDevice:
    """Metadata for an available local/mobile microphone input."""

    index: int
    name: str
    max_input_channels: int
    default_samplerate: float


def list_audio_input_devices() -> List[AudioInputDevice]:
    """Query available input microphones without opening streams."""
    try:
        import sounddevice as sd

        devices = sd.query_devices()
        results: List[AudioInputDevice] = []
        for idx, dev in enumerate(devices):
            if int(dev.get("max_input_channels", 0)) > 0:
                results.append(
                    AudioInputDevice(
                        index=idx,
                        name=str(dev.get("name", f"Microphone {idx}")),
                        max_input_channels=int(dev.get("max_input_channels", 1)),
                        default_samplerate=float(dev.get("default_samplerate", 16000.0)),
                    )
                )
        return results
    except Exception as exc:
        logger.warning("Failed querying audio devices: %s", exc)
        return []


def classify_noise_level(
    rms: float,
    baseline_rms: float = 0.008,
    moderate_ratio: float = 2.5,
    high_ratio: float = 6.0,
    moderate_abs: float = 0.025,
    high_abs: float = 0.080,
) -> Tuple[str, float]:
    """Classify scalar RMS intensity into LOW / MODERATE / HIGH and a relative 0-10 index.

    Uses relative baseline scaling plus minimum absolute thresholds to avoid false alarms
    in very quiet environments. Never claims calibrated decibel (dB SPL) values.
    """
    rms_val = max(0.0, float(rms))
    base = max(0.002, float(baseline_rms))

    eff_moderate = max(float(moderate_abs), base * float(moderate_ratio))
    eff_high = max(float(high_abs), base * float(high_ratio), eff_moderate * 1.4)

    normalized_index = min(10.0, (rms_val / eff_high) * 8.0)

    if rms_val >= eff_high:
        return "HIGH", normalized_index
    if rms_val >= eff_moderate:
        return "MODERATE", normalized_index
    return "LOW", normalized_index


def measure_microphone_baseline(
    device_index: Optional[int] = None,
    sample_rate: int = 16000,
    duration_sec: float = 0.8,
) -> Tuple[bool, float, str]:
    """Measure ambient microphone RMS baseline in memory and immediately discard audio."""
    try:
        import sounddevice as sd

        frames = max(1024, int(sample_rate * duration_sec))
        recording = sd.rec(
            frames,
            samplerate=sample_rate,
            channels=1,
            dtype="float32",
            device=device_index,
        )
        sd.wait()
        rms = float(np.sqrt(np.mean(np.square(recording))))
        # Explicitly drop reference to transient buffer
        del recording
        return True, rms, "Microphone calibrated successfully."
    except Exception as exc:
        return False, 0.008, f"Microphone calibration unavailable: {exc}"


class NoiseMonitorWorker(QObject):
    """Background worker measuring scalar microphone RMS without recording audio."""

    sample_ready = Signal(object)  # emits NoiseSample
    status_changed = Signal(str)
    error_occurred = Signal(str)
    finished = Signal()

    def __init__(
        self,
        device_index: Optional[int] = None,
        sample_rate: int = 16000,
        baseline_rms: float = 0.008,
        moderate_ratio: float = 2.5,
        high_ratio: float = 6.0,
        moderate_abs: float = 0.025,
        high_abs: float = 0.080,
    ) -> None:
        super().__init__()
        self.device_index = device_index
        self.sample_rate = int(sample_rate)
        self.baseline_rms = float(baseline_rms)
        self.moderate_ratio = float(moderate_ratio)
        self.high_ratio = float(high_ratio)
        self.moderate_abs = float(moderate_abs)
        self.high_abs = float(high_abs)

        self._stop_event = threading.Event()
        self._running = False

    def update_calibration(
        self,
        baseline_rms: float,
        moderate_ratio: float,
        high_ratio: float,
        moderate_abs: float,
        high_abs: float,
    ) -> None:
        self.baseline_rms = float(baseline_rms)
        self.moderate_ratio = float(moderate_ratio)
        self.high_ratio = float(high_ratio)
        self.moderate_abs = float(moderate_abs)
        self.high_abs = float(high_abs)

    def stop(self) -> None:
        self._stop_event.set()

    def run(self) -> None:
        """Continuously compute 0.25s RMS windows in memory until stopped."""
        self._stop_event.clear()
        self._running = True
        chunk_duration = 0.25
        chunk_frames = max(512, int(self.sample_rate * chunk_duration))

        try:
            import sounddevice as sd

            with sd.InputStream(
                samplerate=self.sample_rate,
                channels=1,
                dtype="float32",
                blocksize=chunk_frames,
                device=self.device_index,
            ) as stream:
                self.status_changed.emit("Connected")
                last_tick = time.monotonic()

                while not self._stop_event.is_set():
                    data, overflowed = stream.read(chunk_frames)
                    now = time.monotonic()
                    dt = max(0.0, min(now - last_tick, 1.0))
                    last_tick = now

                    if overflowed:
                        logger.debug("Audio input buffer overflowed; continuing.")

                    rms = float(np.sqrt(np.mean(np.square(data))))
                    # Immediately discard audio buffer reference
                    del data

                    level, norm_idx = classify_noise_level(
                        rms=rms,
                        baseline_rms=self.baseline_rms,
                        moderate_ratio=self.moderate_ratio,
                        high_ratio=self.high_ratio,
                        moderate_abs=self.moderate_abs,
                        high_abs=self.high_abs,
                    )
                    self.sample_ready.emit(
                        NoiseSample(
                            level=level,
                            relative_rms=rms,
                            normalized_index=norm_idx,
                            duration_sec=dt,
                        )
                    )
        except Exception as exc:
            err = AudioDeviceError(f"Audio monitoring unavailable: {exc}")
            logger.warning(err.message)
            self.status_changed.emit("Unavailable")
            self.sample_ready.emit(
                NoiseSample(level="UNAVAILABLE", relative_rms=0.0, normalized_index=0.0, duration_sec=0.0)
            )
            self.error_occurred.emit(err.message)
        finally:
            self._running = False
            self.status_changed.emit("Stopped")
            self.finished.emit()
