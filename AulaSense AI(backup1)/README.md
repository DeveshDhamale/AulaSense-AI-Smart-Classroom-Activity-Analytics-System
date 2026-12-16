# CLASSMATE AI — Smart Classroom Activity Analytics System

**CLASSMATE AI** is a completely offline, privacy-preserving Python desktop application built with **PySide6**, **OpenCV**, **MediaPipe**, **NumPy**, **Matplotlib**, **SQLite**, **ReportLab**, **OpenPyXL**, and **SoundDevice**.

It demonstrates how local computer vision and microphone sound-intensity monitoring can produce aggregate classroom activity analytics without storing raw video, raw audio, or individual student identities.

---

## Key Features

- **100% Local & Offline Processing**: All frame analysis, sound-intensity measurement, analytics, and report generation run locally with zero cloud uploads.
- **Live Camera, Mobile Stream & Recorded Video Support**:
  - Laptop/USB webcam capture via OpenCV (`VideoCapture`) off the GUI thread.
  - Optional mobile camera network stream (`http://` MJPEG or `rtsp://`).
  - Recorded video upload and playback analysis (`.mp4`, `.avi`, `.mov`, `.mkv`, `.wmv`, `.webm`).
- **Observable Movement & Posture Analysis** (`MediaPipe PoseLandmarker`):
  - Sitting / Standing observations when required upper and lower-body landmarks are visible (`Insufficient visibility` reported otherwise — never fabricated).
  - Head movement, body movement, and posture change counts.
- **Eye Activity Monitoring** (`MediaPipe FaceLandmarker`):
  - Eye Aspect Ratio (EAR) estimation with a configurable continuous closure threshold (default **10 seconds**).
  - Pauses closure timer when the face is not reliably visible; resets when eyes reopen.
  - Triggers a dashboard alert (*"Prolonged Eye Closure Detected"*), local sound notification, and aggregate session counter (never labeled as confirmed sleep).
- **Classroom Sound Intensity Monitoring** (`SoundDevice` + `NumPy`):
  - Computes transient RMS energy in memory only and classifies intensity into **LOW**, **MODERATE**, and **HIGH** relative to calibrated baseline.
  - Never records audio, never performs speech recognition, and never identifies speakers.
  - HIGH noise triggers a dashboard indicator only (no sound alert).
- **7-Step Automatic Calibration**:
  - Verifies camera frames, face visibility, frame brightness/lighting, eye detector, movement detector, and microphone baseline before session start.
- **Session State Machine & SQLite History**:
  - Enforces valid transitions across `IDLE`, `CALIBRATING`, `READY`, `RUNNING`, `PAUSED`, `STOPPING`, `COMPLETED`, and `ERROR`.
  - Stores only aggregate session summaries in `data/classmate_ai.db`.
- **Smart PDF & Excel Reports**:
  - Exports structured `.pdf` (ReportLab) and `.xlsx` (OpenPyXL) reports containing session metadata, movement/eye/noise summaries, calibration status, data limitations, and clear distinction between staged demonstration footage and live sessions.

---

## Project Structure

```text
CLASS MATE AI/
├── main.py                     # Application entry point
├── config.py                   # Pathlib-based paths & AppConfig settings
├── requirements.txt            # Python dependencies
├── README.md
├── app/
│   ├── application.py          # Qt application bootstrap & global exception hook
│   └── state_manager.py        # Central coordinator for workers, session & analytics
├── ui/
│   ├── main_window.py          # Top status bar, error banner, stacked 10-page shell
│   ├── sidebar.py              # Left navigation sidebar
│   ├── styles.py               # Dark PySide6 Qt stylesheet (QSS)
│   ├── dashboard.py            # Main Dashboard
│   ├── camera_control_page.py  # Webcam, mobile stream, video upload & mic control
│   ├── monitoring.py           # Live video preview & real-time telemetry
│   ├── analytics_page.py       # Matplotlib charts & aggregate analytics
│   ├── alerts_panel.py         # Filterable Alert Center
│   ├── session_control.py      # Session state controls & 7-step calibration view
│   ├── reports_page.py         # PDF / Excel report preview & export
│   ├── history_page.py         # SQLite session history search, inspect & delete
│   ├── system_status_page.py   # Runtime, model & privacy diagnostics
│   ├── settings_page.py        # Configurable thresholds & export settings
│   ├── dialogs/
│   │   ├── calibration_dialog.py
│   │   └── consent_dialog.py
│   └── widgets/
│       └── cards.py
├── core/
│   ├── camera_manager.py       # Non-blocking OpenCV capture worker
│   ├── video_processor.py      # Latest-frame AI inference & lighting worker
│   ├── movement_detector.py    # MediaPipe PoseLandmarker posture/movement analysis
│   ├── eye_detector.py         # MediaPipe FaceLandmarker EAR & closure timer
│   ├── noise_monitor.py        # SoundDevice RMS intensity worker
│   ├── calibration.py          # 7-step hardware/visibility calibration engine
│   ├── analytics_engine.py     # In-memory aggregate session analytics
│   └── session_manager.py      # Strict session state machine
├── services/
│   ├── alert_service.py        # Alert policy & local sound alert dispatch
│   ├── report_service.py       # Report data builder & disk checks
│   ├── export_service.py       # ReportLab PDF & OpenPyXL Excel generators
│   └── privacy_service.py      # Consent notice & ephemeral buffer purging
├── database/
│   ├── schema.sql              # SQLite schema v1
│   ├── models.py               # SessionRecord dataclass
│   └── db_manager.py           # Parameterized transactional SQLite manager
├── utils/
│   ├── logger.py               # Rotating file + console logger
│   ├── validators.py           # File, stream URL, threshold & date validators
│   ├── error_handler.py        # Centralized error hierarchy & dispatcher
│   └── helpers.py              # Duration formatting, disk & runtime checks
├── models/                     # Offline MediaPipe .task model files
├── data/                       # Local SQLite DB, settings.json & logs
├── reports/                    # Generated PDF & Excel reports
└── tests/                      # Pytest unit & integration tests
```

---

## Installation & Setup (Windows)

### 1. Create and Activate Virtual Environment
Tested on **Python 3.15.2 (64-bit, Windows)** inside `.venv`:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 2. Install Dependencies
```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 3. Verify Offline MediaPipe Models
Ensure the following files exist in `models/`:
- `models/face_landmarker.task`
- `models/pose_landmarker_lite.task`

See `models/README.md` for official download URLs if missing. After installation and model placement, **no internet connection is required**.

---

## Running the Application

```powershell
.\.venv\Scripts\python.exe main.py
```

### Optional Mobile Camera Stream Setup
1. Connect your mobile phone and laptop to the same local Wi-Fi network.
2. Open a compatible IP camera app on your phone (for example, *IP Webcam* on Android) and start the local server.
3. In **Camera Control**, enter the stream URL (e.g., `http://192.168.1.50:8080/video` or `rtsp://192.168.1.50:8554/live`) and click **Select Mobile Stream**.
4. If no mobile stream is available, use the laptop webcam or **Upload Recorded Video**.

---

## Running Automated Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

---

## Privacy & Ethical Limitations

- Designed strictly for **consent-based classroom demonstrations** with volunteering participants or staged video footage.
- **Never** saves raw video frames, raw audio recordings, speech transcripts, face images, biometric templates, or individual event timestamps.
- Sitting/Standing posture classification requires sufficient upper- and lower-body landmark visibility; otherwise `Insufficient visibility` is reported.
- Noise monitoring reports relative sound-intensity categories (`LOW`, `MODERATE`, `HIGH`), not calibrated acoustic decibel (`dB SPL`) measurements.
- Prolonged eye closure reports observable eye-closure duration only and never claims sleep, attention, or learning outcomes.
