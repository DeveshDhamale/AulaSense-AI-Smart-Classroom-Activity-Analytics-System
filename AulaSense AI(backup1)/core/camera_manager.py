"""Camera and video file capture worker managed off the Qt GUI thread."""

from __future__ import annotations

import platform
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

import cv2
import numpy as np
from PySide6.QtCore import QObject, Signal

from utils.error_handler import CameraError
from utils.logger import get_logger
from utils.validators import validate_camera_index, validate_stream_url, validate_video_file

logger = get_logger("camera_manager")


@dataclass(frozen=True)
class CameraSourceInfo:
    """Metadata describing a video input source."""

    source_type: str  # "webcam" | "stream" | "video"
    label: str
    camera_index: int = 0
    location: str = ""
    resolution: str = "Unknown"


def probe_local_cameras(max_index: int = 4) -> List[CameraSourceInfo]:
    """Detect available local camera indices without leaving devices open."""
    found: List[CameraSourceInfo] = []
    backend = cv2.CAP_DSHOW if platform.system() == "Windows" else cv2.CAP_ANY

    for idx in range(max_index):
        cap = None
        try:
            cap = cv2.VideoCapture(idx, backend)
            if cap is not None and cap.isOpened():
                w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
                h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
                res = f"{w}x{h}" if w > 0 and h > 0 else "Auto"
                found.append(
                    CameraSourceInfo(
                        source_type="webcam",
                        label=f"Laptop / USB Webcam #{idx}",
                        camera_index=idx,
                        resolution=res,
                    )
                )
        except Exception as exc:
            logger.debug("Camera probe index %d failed: %s", idx, exc)
        finally:
            if cap is not None:
                cap.release()
    return found


def verify_video_readable(file_path: str | Path) -> Tuple[bool, str, str]:
    """Verify OpenCV can open the video file and decode at least one frame."""
    ok, msg = validate_video_file(file_path)
    if not ok:
        return False, msg, "Unknown"

    path = Path(file_path)
    cap: Optional[cv2.VideoCapture] = None
    try:
        cap = cv2.VideoCapture(str(path))
        if cap is None or not cap.isOpened():
            return False, f"Could not open video '{path.name}'. Unsupported codec or corrupted file.", "Unknown"
        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        res = f"{w}x{h}" if w > 0 and h > 0 else "Unknown"
        ret, frame = cap.read()
        if not ret or frame is None or frame.size == 0:
            return False, f"Video '{path.name}' contains no readable frames.", res
        return True, "Video file verified.", res
    except Exception as exc:
        return False, f"Failed reading video '{path.name}': {exc}", "Unknown"
    finally:
        if cap is not None:
            cap.release()


def read_video_preview_frame(file_path: str | Path) -> Tuple[Optional[np.ndarray], str]:
    """Read the first frame of a video file as RGB numpy array for immediate preview."""
    ok, msg = validate_video_file(file_path)
    if not ok:
        raise CameraError(msg)

    cap: Optional[cv2.VideoCapture] = None
    try:
        cap = cv2.VideoCapture(str(Path(file_path)))
        if cap is None or not cap.isOpened():
            raise CameraError(f"Could not decode video file '{Path(file_path).name}'.")
        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        res = f"{w}x{h}" if w > 0 and h > 0 else "Unknown"
        ret, frame = cap.read()
        if not ret or frame is None or frame.size == 0:
            raise CameraError(f"Video file '{Path(file_path).name}' contains no readable frames.")
        return _to_rgb(frame), res
    finally:
        if cap is not None:
            cap.release()


def _to_rgb(frame: np.ndarray) -> np.ndarray:
    """Safely convert 1-, 3-, or 4-channel OpenCV frame to 3-channel RGB."""
    if frame.ndim == 2:
        return cv2.cvtColor(frame, cv2.COLOR_GRAY2RGB)
    if frame.shape[2] == 4:
        return cv2.cvtColor(frame, cv2.COLOR_BGRA2RGB)
    return cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)


def open_capture(source: CameraSourceInfo, width: int = 640, height: int = 480) -> Tuple[cv2.VideoCapture, str]:
    """Open and validate an OpenCV VideoCapture for webcam, network stream, or video file."""
    if source.source_type == "webcam":
        ok, msg = validate_camera_index(source.camera_index)
        if not ok:
            raise CameraError(msg)
        backend = cv2.CAP_DSHOW if platform.system() == "Windows" else cv2.CAP_ANY
        cap = cv2.VideoCapture(source.camera_index, backend)
        if not cap.isOpened():
            cap.release()
            # Retry default backend before failing
            cap = cv2.VideoCapture(source.camera_index)
        if not cap.isOpened():
            cap.release()
            raise CameraError(
                f"Webcam #{source.camera_index} is unavailable or already in use by another application."
            )
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)

    elif source.source_type == "stream":
        ok, msg = validate_stream_url(source.location)
        if not ok:
            raise CameraError(msg)
        cap = cv2.VideoCapture(source.location)
        if not cap.isOpened():
            cap.release()
            raise CameraError(f"Could not connect to mobile camera stream at '{source.location}'.")

    elif source.source_type == "video":
        ok, msg = validate_video_file(source.location)
        if not ok:
            raise CameraError(msg)
        cap = cv2.VideoCapture(str(Path(source.location)))
        if not cap.isOpened():
            cap.release()
            raise CameraError(f"Could not decode video file '{Path(source.location).name}'. File may be corrupt.")

    else:
        raise CameraError(f"Unsupported video source type: {source.source_type}")

    actual_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
    actual_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
    res_text = f"{actual_w}x{actual_h}" if actual_w > 0 and actual_h > 0 else "Unknown"
    return cap, res_text


class CameraWorker(QObject):
    """Non-blocking video capture worker that emits RGB numpy frames via Qt signals."""

    frame_captured = Signal(object, float, int)  # rgb_frame (np.ndarray), timestamp_sec, frame_idx
    connected = Signal(str, str)  # source_label, resolution
    status_changed = Signal(str)
    error_occurred = Signal(str)
    video_completed = Signal()
    finished = Signal()

    def __init__(
        self,
        source: CameraSourceInfo,
        target_width: int = 640,
        target_height: int = 480,
        target_fps: int = 15,
    ) -> None:
        super().__init__()
        self.source = source
        self.target_width = int(target_width)
        self.target_height = int(target_height)
        self.target_fps = max(1, int(target_fps))
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()

    def stop(self) -> None:
        self._stop_event.set()

    def set_paused(self, paused: bool) -> None:
        if paused:
            self._pause_event.set()
        else:
            self._pause_event.clear()

    def run(self) -> None:
        """Capture loop executing inside a dedicated QThread."""
        self._stop_event.clear()
        self._pause_event.clear()
        cap: Optional[cv2.VideoCapture] = None

        try:
            self.status_changed.emit("Connecting")
            cap, res_text = open_capture(self.source, self.target_width, self.target_height)
            self.connected.emit(self.source.label, res_text)
            self.status_changed.emit("Connected")

            if self.source.source_type == "video":
                file_fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
                effective_fps = file_fps if 1.0 <= file_fps <= 60.0 else float(self.target_fps)
            else:
                effective_fps = float(self.target_fps)

            frame_interval = 1.0 / effective_fps
            empty_streak = 0
            frame_idx = 0
            start_mono = time.monotonic()

            while not self._stop_event.is_set():
                if self._pause_event.is_set() and self.source.source_type == "video":
                    time.sleep(0.05)
                    continue

                loop_start = time.monotonic()
                ret, bgr_frame = cap.read()

                if not ret or bgr_frame is None or bgr_frame.size == 0:
                    if self.source.source_type == "video":
                        if frame_idx == 0:
                            raise CameraError(
                                f"Video file '{Path(self.source.location).name}' contains no readable frames."
                            )
                        logger.info("Recorded video playback finished (%d frames).", frame_idx)
                        self.status_changed.emit("Playback Completed")
                        self.video_completed.emit()
                        break

                    empty_streak += 1
                    if empty_streak >= 15:
                        raise CameraError(
                            f"Camera source '{self.source.label}' disconnected or stopped sending frames."
                        )
                    time.sleep(0.04)
                    continue

                empty_streak = 0
                frame_idx += 1
                rgb_frame = _to_rgb(bgr_frame)
                timestamp_sec = (
                    (frame_idx / effective_fps)
                    if self.source.source_type == "video"
                    else (time.monotonic() - start_mono)
                )

                self.frame_captured.emit(rgb_frame, timestamp_sec, frame_idx)

                elapsed = time.monotonic() - loop_start
                sleep_time = frame_interval - elapsed
                if sleep_time > 0:
                    time.sleep(sleep_time)

        except CameraError as exc:
            logger.warning("Camera worker error: %s", exc.message)
            self.status_changed.emit("Error")
            self.error_occurred.emit(exc.message)
        except Exception as exc:
            logger.exception("Unexpected camera worker failure: %s", exc)
            self.status_changed.emit("Error")
            self.error_occurred.emit(f"Unexpected video error: {exc}")
        finally:
            if cap is not None:
                cap.release()
            self.finished.emit()
