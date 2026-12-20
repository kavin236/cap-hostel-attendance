# CAP – Smart Hostel Attendance Management System

**Second Prize Winner – 24-Hour Hardware Hackathon** *(Theme: Smart Campus and Buildings)*  
Built by **Team The Outlaws** — KPR Institute of Engineering and Technology (KPRIET), Coimbatore.

- **Live Full-Stack App (Railway — Flask + OpenCV YuNet/SFace + SQLite):** https://cap-hostel-attendance-production.up.railway.app
- **Public Dashboard (GitHub Pages):** https://kavin236.github.io/cap-hostel-attendance/
- **Repository:** https://github.com/kavin236/cap-hostel-attendance

> **Repository Note:** This repository contains a clean, runnable reconstruction of the **CAP** software stack (Python/Flask backend, OpenCV YuNet + SFace facial recognition pipeline, SQLite/SQLAlchemy database, live web dashboard, and ESP32-WROOM-32 Arduino firmware) rebuilt from the team's hackathon system architecture and project report. GitHub Pages hosts the interactive browser dashboard (with demo controls and optional live backend connection); real server-side OpenCV inference runs when connected to the Python/Flask backend.

---

## Team The Outlaws

| Member | Roll No | Primary Focus |
|---|---|---|
| **Kavien V R** *(Team Leader)* | 26AM043 | Project coordination, Flask backend, and ESP32 state API |
| **Bharathkumar D** | 26AM012 | OpenCV YuNet face detection and SFace recognition pipeline |
| **Praveen K** | 26EC375 | ESP32-WROOM-32 firmware, breadboard wiring, and hardware testing |
| **Kavin M** | 26EC128 | Web dashboard (HTML/CSS/JS) and SQLite/SQLAlchemy database schema |
| **Sabari Murugesh S** | 26IT132 | End-to-end integration testing, live demo, and documentation |

---

## System Architecture

```mermaid
flowchart LR
    Cam["Camera / Browser Webcam"] -->|"POST /api/frame"| Flask["Flask Backend (app.py)"]
    Flask -->|"YuNet + SFace"| CV["OpenCV Recognition Engine (recognition.py)"]
    CV -->|"Store / Query Embeddings & Logs"| DB["SQLite via SQLAlchemy (models.py)"]
    Flask -->|"GET /api/state (Wi-Fi Polling)"| ESP["ESP32-WROOM-32"]
    ESP -->|"GPIO 25 + GPIO 27"| Green["Green LED + Short Beep (Recognized)"]
    ESP -->|"GPIO 26"| Red["Red LED, Silent (Unknown)"]
    Flask -->|"GET /dashboard & /api/attendance"| UI["Live Web Dashboard"]
```

### How It Works
1. **Image Acquisition:** A webcam (directly via the browser dashboard or `scripts/camera_client.py`, optionally triggered by a PIR motion sensor) sends frames to `POST /api/frame`.
2. **Face Detection (YuNet):** OpenCV's `FaceDetectorYN` locates the approaching student's face in the frame. If no face is present, the recognition state returns to `idle`.
3. **Feature Extraction & Matching (SFace):** `FaceRecognizerSF` extracts a 128-dimensional facial embedding and matches it against registered students in SQLite using cosine similarity (`>= 0.363`).
4. **Attendance Logging & State Update:**
   - **Registered student:** Logs an `AttendanceRecord` with timestamp and confidence score, and sets `/api/state` to `recognized`.
   - **Unregistered person:** Sets `/api/state` to `unknown` without creating an attendance entry.
5. **ESP32 Hardware Feedback:** The ESP32 polls `GET /api/state` every 500 ms over Wi-Fi:
   - `recognized` → **Green LED ON** (`GPIO 25`) + **one short beep** (`GPIO 27`)
   - `unknown` → **Red LED ON** (`GPIO 26`), buzzer silent
   - `idle` → Both LEDs and buzzer **OFF**

---

## Technology Stack

| Layer | Technology |
|---|---|
| Backend Framework | Python, Flask, Gunicorn |
| Computer Vision | OpenCV (`FaceDetectorYN` YuNet + `FaceRecognizerSF` SFace), NumPy |
| Database & ORM | SQLite, Flask-SQLAlchemy |
| Web Frontend | HTML5, CSS3, Vanilla JavaScript, Jinja2 |
| Hardware Controller | ESP32-WROOM-32 (Arduino C++ / `WiFi.h` + `HTTPClient.h`) |
| Indicators & Sensors | Green LED, Red LED, 5V Active Buzzer, 220 Ω Resistors, HC-SR501 PIR Sensor |

---

## Project Structure

```text
cap-hostel-attendance/
├── app.py                                # Flask app factory, REST API, and dashboard routes
├── config.py                             # Environment-driven configuration & thresholds
├── models.py                             # SQLAlchemy Student & AttendanceRecord models
├── recognition.py                        # Thread-safe OpenCV YuNet + SFace wrapper
├── scripts/
│   ├── download_models.py                # Downloads OpenCV Zoo YuNet & SFace ONNX weights
│   └── camera_client.py                  # Optional local USB/laptop webcam streamer
├── firmware/
│   └── esp32_indicator/
│       └── esp32_indicator.ino           # ESP32-WROOM-32 Wi-Fi polling sketch
├── templates/
│   └── dashboard.html                    # Hostel Attendance web dashboard
├── static/
│   ├── style.css                         # Dashboard styling
│   └── dashboard.js                      # Live polling, webcam scanning, and enrollment UI
├── tests/
│   └── test_app.py                       # Automated pytest suite
├── Dockerfile
├── fly.toml
├── render.yaml
├── requirements.txt
└── .env.example
```

---

## Quick Start (Local)

### 1. Create a virtual environment and install dependencies
```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

pip install -r requirements.txt
```

### 2. Download OpenCV YuNet & SFace ONNX models
*(Also downloaded automatically on first startup if `AUTO_DOWNLOAD_MODELS=true`.)*
```bash
python scripts/download_models.py
```

### 3. Run the Flask server
```bash
python app.py
```
Open **http://127.0.0.1:5000** in your browser.

### 4. Optional: Stream from a local USB/laptop webcam via OpenCV
```bash
python scripts/camera_client.py --server http://127.0.0.1:5000 --camera 0
```

---

## API Reference

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/` or `/dashboard` | Renders the live Hostel Attendance dashboard |
| `GET` | `/health` | Service health check (`status`, `models_ready`, `students_count`) |
| `GET` | `/api/state` | Returns current recognition state JSON (`status`: `idle` \| `recognized` \| `unknown`) |
| `GET` | `/api/state?format=text` | Plain-text status string for minimal microcontroller polling |
| `POST` | `/api/state/reset` | Resets current recognition state back to `idle` |
| `POST` | `/api/frame` | Accepts multipart `frame` or base64 JSON `image`; runs YuNet + SFace & logs attendance |
| `GET` | `/api/students` | Lists registered students (without raw embedding bytes) |
| `POST` | `/api/students` | Registers a student (`name`, `roll_number`, optional `room_number`, face `image`) |
| `DELETE` | `/api/students/<id>` | Deletes a student and cascades their attendance records |
| `GET` | `/api/attendance` | Returns today's count, student count, recent logs, and current state |
| `GET` | `/api/attendance/export` | Downloads attendance history as `cap_attendance_records.csv` |

---

## ESP32-WROOM-32 Hardware Setup

### Circuit Pinout

| Component | ESP32 Pin | Notes |
|---|---|---|
| Green LED | `GPIO 25` | Series `220 Ω` current-limiting resistor to GND |
| Red LED | `GPIO 26` | Series `220 Ω` current-limiting resistor to GND |
| Active Buzzer (5V) | `GPIO 27` | Single 150 ms beep per new `recognized` event |
| HC-SR501 PIR Sensor *(optional)* | `GPIO 33` | Digital motion input pin |

### Flashing Firmware
1. Open [firmware/esp32_indicator/esp32_indicator.ino](firmware/esp32_indicator/esp32_indicator.ino) in **Arduino IDE**.
2. Set `WIFI_SSID`, `WIFI_PASSWORD`, and `STATE_URL` (e.g., `http://<your-server-ip>:5000/api/state` or your deployed HTTPS/HTTP URL).
3. Select board **ESP32 Dev Module** and upload.

---

## Deployment (GitHub Pages / Fly.io / Render / Docker)

- **GitHub Pages (Public Frontend):** Deployed automatically via [deploy-pages.yml](.github/workflows/deploy-pages.yml) (`scripts/build_pages.py`). Optionally set repository variable `CAP_API_BASE_URL` in GitHub **Settings → Secrets and variables → Actions → Variables** (or enter your backend URL directly in the dashboard bar) to link the live Python/OpenCV server.
- **Docker:**
  ```bash
  docker build -t cap-hostel-attendance .
  docker run -p 8080:8080 -v cap_data:/data cap-hostel-attendance
  ```
- **Fly.io:** Includes `fly.toml` with persistent `/data` volume mount and `/health` check (`fly launch` / `fly deploy`).
- **Render:** Includes `render.yaml` ready for Blueprint deployment ([Deploy to Render](https://render.com/deploy?repo=https://github.com/kavin236/cap-hostel-attendance)).

---

## Running Tests

```bash
pytest -v
```
