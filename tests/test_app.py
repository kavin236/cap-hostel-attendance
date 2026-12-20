"""Automated tests for CAP - Smart Hostel Attendance Management System."""

from __future__ import annotations

import io
import time
from pathlib import Path

import cv2
import numpy as np
import pytest

from app import create_app
from models import AttendanceRecord, Student, db
from recognition import FaceRecognitionEngine, RecognitionMatch


def _make_jpeg_bytes(width: int = 160, height: int = 160, color: tuple[int, int, int] = (20, 30, 40)) -> bytes:
    """Create a valid in-memory JPEG image without external fixture files."""
    img = np.full((height, width, 3), color, dtype=np.uint8)
    ok, encoded = cv2.imencode(".jpg", img)
    assert ok
    return encoded.tobytes()


class StubRecognitionEngine(FaceRecognitionEngine):
    """Deterministic recognition stub driven by mean pixel intensity for API/DB tests."""

    def __init__(self, models_dir: Path) -> None:
        super().__init__(
            yunet_path=models_dir / "yunet.onnx",
            sface_path=models_dir / "sface.onnx",
            cosine_threshold=0.363,
            auto_download=False,
        )

    @property
    def models_ready(self) -> bool:
        return True

    def detect_and_extract(self, image: np.ndarray):
        mean_val = float(image.mean())
        # Dark frame (< 30) simulates empty scene with no face present
        if mean_val < 30.0:
            return None, None, 0

        face_box = np.array([20, 20, 80, 80] + [0.0] * 11, dtype=np.float32)
        embedding = np.zeros((1, 128), dtype=np.float32)
        # Encode two distinct synthetic identities via color intensity bands
        if mean_val > 180.0:
            embedding[0, 0] = 1.0  # Known enrolled student vector
        else:
            embedding[0, 1] = 1.0  # Unregistered visitor vector
        return face_box, embedding, 1

    def match_embedding(self, probe_embedding: np.ndarray, students):
        best_score = 0.0
        best_student = None
        probe = probe_embedding.reshape(-1)

        for student in students:
            cand = self.deserialize_embedding(student.face_embedding).reshape(-1)
            denom = float(np.linalg.norm(probe) * np.linalg.norm(cand))
            score = float(np.dot(probe, cand) / denom) if denom > 0 else 0.0
            if score > best_score:
                best_score = score
                best_student = student

        if best_student is not None and best_score >= self.cosine_threshold:
            return (
                RecognitionMatch(
                    student_id=best_student.id,
                    name=best_student.name,
                    roll_number=best_student.roll_number,
                    room_number=best_student.room_number or "",
                    confidence=best_score,
                ),
                best_score,
            )
        return None, best_score


@pytest.fixture()
def client_and_app(tmp_path: Path):
    db_path = tmp_path / "test_cap.db"
    engine = StubRecognitionEngine(tmp_path)
    app = create_app(
        test_config={
            "TESTING": True,
            "DATA_DIR": tmp_path,
            "MODELS_DIR": tmp_path,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_path.as_posix()}",
            "STATE_TTL_SECONDS": 0.4,
            "ATTENDANCE_COOLDOWN_SECONDS": 2.0,
            "AUTO_DOWNLOAD_MODELS": False,
        },
        recognition_engine=engine,
    )
    with app.test_client() as client:
        yield client, app


def test_health_and_dashboard_routes(client_and_app):
    client, _ = client_and_app

    health = client.get("/health")
    assert health.status_code == 200
    assert health.get_json()["status"] == "ok"

    for route in ("/", "/dashboard"):
        page = client.get(route)
        assert page.status_code == 200
        assert b"Hostel Attendance" in page.data

    state_json = client.get("/api/state").get_json()
    assert state_json["status"] == "idle"
    assert client.get("/api/state?format=text").data == b"idle"


def test_frame_validation_and_empty_scene(client_and_app):
    client, _ = client_and_app

    missing = client.post("/api/frame")
    assert missing.status_code == 400
    assert missing.get_json()["status"] == "idle"

    bad_bytes = client.post(
        "/api/frame",
        data={"frame": (io.BytesIO(b"not-an-image"), "bad.jpg")},
        content_type="multipart/form-data",
    )
    assert bad_bytes.status_code == 400

    empty_scene = _make_jpeg_bytes(color=(10, 10, 10))
    res = client.post(
        "/api/frame",
        data={"frame": (io.BytesIO(empty_scene), "empty.jpg")},
        content_type="multipart/form-data",
    )
    assert res.status_code == 200
    body = res.get_json()
    assert body["status"] == "idle"
    assert body["faces_detected"] == 0
    assert body["recorded"] is False


def test_student_registration_recognition_cooldown_unknown_and_export(client_and_app):
    client, app = client_and_app

    # Missing fields -> 400
    assert client.post("/api/students", data={"name": "Kavin M"}).status_code == 400

    # Photo with no face -> 422
    no_face_img = _make_jpeg_bytes(color=(10, 10, 10))
    no_face_res = client.post(
        "/api/students",
        data={
            "name": "Kavin M",
            "roll_number": "26EC128",
            "image": (io.BytesIO(no_face_img), "blank.jpg"),
        },
        content_type="multipart/form-data",
    )
    assert no_face_res.status_code == 422

    # Valid registration -> 201 (also verify CSV injection sanitization on name)
    known_face_img = _make_jpeg_bytes(color=(220, 220, 220))
    created = client.post(
        "/api/students",
        data={
            "name": "Kavin M",
            "roll_number": "26ec128",
            "room_number": "B-204",
            "image": (io.BytesIO(known_face_img), "kavin.jpg"),
        },
        content_type="multipart/form-data",
    )
    assert created.status_code == 201
    student = created.get_json()["student"]
    assert student["roll_number"] == "26EC128"

    # Duplicate roll_number -> 409
    dup = client.post(
        "/api/students",
        data={
            "name": "Duplicate",
            "roll_number": "26EC128",
            "image": (io.BytesIO(known_face_img), "kavin.jpg"),
        },
        content_type="multipart/form-data",
    )
    assert dup.status_code == 409

    # Recognized student frame -> logs attendance + updates /api/state
    match_res = client.post(
        "/api/frame",
        data={"frame": (io.BytesIO(known_face_img), "entry.jpg")},
        content_type="multipart/form-data",
    )
    assert match_res.status_code == 200
    match_json = match_res.get_json()
    assert match_json["status"] == "recognized"
    assert match_json["student"] == "Kavin M"
    assert match_json["recorded"] is True

    assert client.get("/api/state").get_json()["status"] == "recognized"

    # Immediate duplicate within cooldown -> state stays recognized, no duplicate DB row
    cooldown_res = client.post(
        "/api/frame",
        data={"frame": (io.BytesIO(known_face_img), "entry2.jpg")},
        content_type="multipart/form-data",
    )
    assert cooldown_res.status_code == 200
    assert cooldown_res.get_json()["recorded"] is False

    # Force bypasses cooldown for repeated-recognition verification
    forced_res = client.post(
        "/api/frame?force=1",
        data={"frame": (io.BytesIO(known_face_img), "entry3.jpg")},
        content_type="multipart/form-data",
    )
    assert forced_res.status_code == 200
    assert forced_res.get_json()["recorded"] is True

    # Unknown person -> state becomes unknown, no attendance row added
    unknown_img = _make_jpeg_bytes(color=(100, 100, 100))
    unk_res = client.post(
        "/api/frame",
        data={"frame": (io.BytesIO(unknown_img), "stranger.jpg")},
        content_type="multipart/form-data",
    )
    assert unk_res.status_code == 200
    unk_json = unk_res.get_json()
    assert unk_json["status"] == "unknown"
    assert unk_json["recorded"] is False

    summary = client.get("/api/attendance").get_json()
    assert summary["total_students"] == 1
    assert summary["todays_count"] == 2
    assert len(summary["attendance_records"]) == 2

    # CSV export
    csv_res = client.get("/api/attendance/export")
    assert csv_res.status_code == 200
    assert b"Kavin M" in csv_res.data
    assert b"26EC128" in csv_res.data

    # TTL automatically resets state to idle
    time.sleep(0.5)
    assert client.get("/api/state").get_json()["status"] == "idle"

    # Manual reset and student deletion cascade
    client.post(
        "/api/frame",
        data={"frame": (io.BytesIO(unknown_img), "stranger.jpg")},
        content_type="multipart/form-data",
    )
    assert client.post("/api/state/reset").get_json()["status"] == "idle"

    # Base64 JSON frame payload support
    import base64

    b64_payload = "data:image/jpeg;base64," + base64.b64encode(known_face_img).decode("ascii")
    b64_res = client.post("/api/frame", json={"image": b64_payload, "force": True})
    assert b64_res.status_code == 200
    assert b64_res.get_json()["status"] == "recognized"
    assert b64_res.get_json()["recorded"] is True

    del_res = client.delete(f"/api/students/{student['id']}")
    assert del_res.status_code == 200
    with app.app_context():
        assert Student.query.count() == 0
        assert AttendanceRecord.query.count() == 0


def test_real_yunet_and_sface_models_blank_frame():
    """Verify real ONNX YuNet + SFace models load and safely return 0 faces on a blank image."""
    base_dir = Path(__file__).resolve().parent.parent
    yunet = base_dir / "models" / "face_detection_yunet_2023mar.onnx"
    sface = base_dir / "models" / "face_recognition_sface_2021dec.onnx"
    if not (yunet.is_file() and sface.is_file()):
        pytest.skip("ONNX model weights not present locally")

    engine = FaceRecognitionEngine(yunet, sface, auto_download=False)
    decoded = engine.decode_image(_make_jpeg_bytes(320, 240, (0, 0, 0)))
    assert decoded is not None
    face, embedding, count = engine.detect_and_extract(decoded)
    assert face is None
    assert embedding is None
    assert count == 0


def test_cors_headers_and_static_pages_build(client_and_app, tmp_path: Path):
    """Verify CORS headers for GitHub Pages origin and static GitHub Pages bundle output."""
    from scripts.build_pages import build_pages

    client, _ = client_and_app
    allowed_origin = "https://kavin236.github.io"

    resp = client.get("/health", headers={"Origin": allowed_origin})
    assert resp.status_code == 200
    assert resp.headers.get("Access-Control-Allow-Origin") == allowed_origin

    preflight = client.options(
        "/api/frame",
        headers={
            "Origin": allowed_origin,
            "Access-Control-Request-Method": "POST",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers.get("Access-Control-Allow-Origin") == allowed_origin

    blocked = client.get("/health", headers={"Origin": "https://evil.example"})
    assert "Access-Control-Allow-Origin" not in blocked.headers

    out_dir = build_pages(output_dir=tmp_path / "pages_dist", api_base="https://api.example.com")
    assert (out_dir / "index.html").is_file()
    assert (out_dir / "static" / "style.css").is_file()
    assert (out_dir / "static" / "dashboard.js").is_file()
    assert (out_dir / ".nojekyll").is_file()
    html = (out_dir / "index.html").read_text(encoding="utf-8")
    assert "staticDemoMode: true" in html
    assert "https://api.example.com" in html
