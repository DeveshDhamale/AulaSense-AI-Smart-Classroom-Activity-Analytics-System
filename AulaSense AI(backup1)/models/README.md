# Offline MediaPipe Task Models

CLASSMATE AI uses MediaPipe Tasks (`FaceLandmarker` and `PoseLandmarker`) for local, offline vision analysis.

Required model files in this directory:
- `face_landmarker.task` — Facial landmark detection for eye openness (EAR) and face visibility checks.
- `pose_landmarker_lite.task` — Pose landmark detection for observable sitting/standing posture and movement tracking.

These models run 100% locally with no network access required during application operation.
If a model file is missing, download from the official MediaPipe model repository:
- Face Landmarker: https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task
- Pose Landmarker Lite: https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task
