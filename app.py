"""Flask backend for CAP - Smart Hostel Attendance Management System."""

from __future__ import annotations

import base64
import csv
import io
import os
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from flask import Flask, Response, jsonify, render_template, request, url_for

from config import Config
from models import AttendanceRecord, Student, db, format_utc_iso, utc_now
from recognition import FaceRecognitionEngine


class RecognitionStateManager:
    """Thread-safe holder for the latest recognition state polled by the ESP32."""

    def __init__(self, ttl_seconds: float = 5.0) -> None:
        self.ttl_seconds = ttl_seconds
        self._lock = threading.Lock()
        self._event_id = 0
        self._last_mono = time.monotonic()
        self._state: dict[str, Any] = {
            "status": "idle",
            "student": None,
            "roll_number": None,
            "room_number": None,
            "confidence": None,
            "event_id": 0,
            "updated_at": format_utc_iso(utc_now()),
        }

    def set_state(
        self,
        status: str,
        *,
        student: str | None = None,
        roll_number: str | None = None,
        room_number: str | None = None,
        confidence: float | None = None,
        increment_event: bool = True,
    ) -> dict[str, Any]:
        """Update current recognition state and return a snapshot."""
        with self._lock:
            if increment_event:
                self._event_id += 1
            self._last_mono = time.monotonic()
            self._state = {
                "status": status,
                "student": student,
                "roll_number": roll_number,
                "room_number": room_number,
                "confidence": round(confidence, 4) if confidence is not None else None,
                "event_id": self._event_id,
                "updated_at": format_utc_iso(utc_now()),
            }
            return dict(self._state)

    def get_state(self) -> dict[str, Any]:
        """Return current state, automatically reverting expired detections to idle."""
        with self._lock:
            if (
                self._state["status"] != "idle"
                and self.ttl_seconds > 0
                and (time.monotonic() - self._last_mono) > self.ttl_seconds
            ):
                self._event_id += 1
                self._last_mono = time.monotonic()
                self._state = {
                    "status": "idle",
                    "student": None,
                    "roll_number": None,
                    "room_number": None,
                    "confidence": None,
                    "event_id": self._event_id,
                    "updated_at": format_utc_iso(utc_now()),
                }
            return dict(self._state)


def _extract_image_bytes(req: Any, file_keys: tuple[str, ...] = ("frame", "image")) -> bytes | None:
    """Read image bytes from multipart file upload or base64 JSON payload."""
    for key in file_keys:
        if key in req.files:
            uploaded = req.files[key]
            data = uploaded.read()
            if data:
                return data

    payload = req.get_json(silent=True) or {}
    raw_b64 = payload.get("image") or payload.get("frame")
    if isinstance(raw_b64, str) and raw_b64.strip():
        encoded = raw_b64.split(",", 1)[1] if "," in raw_b64 else raw_b64
        try:
            return base64.b64decode(encoded, validate=True)
        except Exception:
            return None

    return None


def _today_bounds_utc() -> tuple[datetime, datetime]:
    """Return UTC start/end timestamps corresponding to the current local day."""
    local_now = datetime.now().astimezone()
    local_start = local_now.replace(hour=0, minute=0, second=0, microsecond=0)
    local_end = local_start + timedelta(days=1)
    start_utc = local_start.astimezone(timezone.utc).replace(tzinfo=None)
    end_utc = local_end.astimezone(timezone.utc).replace(tzinfo=None)
    return start_utc, end_utc


def _safe_csv_cell(value: Any) -> str:
    """Guard spreadsheet export cells against CSV formula injection."""
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@"):
        return "'" + text
    return text


def _build_dashboard_summary(state_manager: RecognitionStateManager) -> dict[str, Any]:
    """Compute dashboard summary metrics and recent records."""
    start_utc, end_utc = _today_bounds_utc()
    total_students = Student.query.count()
    todays_count = AttendanceRecord.query.filter(
        AttendanceRecord.timestamp >= start_utc,
        AttendanceRecord.timestamp < end_utc,
    ).count()
    recent_records = (
        AttendanceRecord.query.order_by(AttendanceRecord.timestamp.desc(), AttendanceRecord.id.desc())
        .limit(50)
        .all()
    )
    current_state = state_manager.get_state()
    return {
        "current_state": current_state,
        "current_status": current_state["status"],
        "total_students": total_students,
        "todays_count": todays_count,
        "attendance_records": [record.to_dict() for record in recent_records],
    }


def create_app(
    test_config: dict[str, Any] | None = None,
    recognition_engine: FaceRecognitionEngine | None = None,
) -> Flask:
    """Create and configure the CAP Flask application."""
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    data_dir = app.config.get("DATA_DIR")
    if data_dir is not None:
        os.makedirs(data_dir, exist_ok=True)
    models_dir = app.config.get("MODELS_DIR")
    if models_dir is not None:
        os.makedirs(models_dir, exist_ok=True)

    db.init_app(app)
    with app.app_context():
        db.create_all()

    engine = recognition_engine or FaceRecognitionEngine(
        yunet_path=app.config["YUNET_MODEL_PATH"],
        sface_path=app.config["SFACE_MODEL_PATH"],
        score_threshold=app.config["YUNET_SCORE_THRESHOLD"],
        nms_threshold=app.config["YUNET_NMS_THRESHOLD"],
        cosine_threshold=app.config["SFACE_COSINE_THRESHOLD"],
        auto_download=app.config["AUTO_DOWNLOAD_MODELS"],
    )
    state_manager = RecognitionStateManager(ttl_seconds=app.config["STATE_TTL_SECONDS"])

    app.extensions["cap_engine"] = engine
    app.extensions["cap_state"] = state_manager

    @app.after_request
    def add_cors_headers(response: Response) -> Response:
        origin = request.headers.get("Origin")
        allowed = app.config.get("ALLOWED_ORIGINS", [])
        if origin and ("*" in allowed or origin in allowed):
            response.headers["Access-Control-Allow-Origin"] = "*" if "*" in allowed else origin
            response.headers["Access-Control-Allow-Methods"] = "GET, POST, DELETE, OPTIONS"
            response.headers["Access-Control-Allow-Headers"] = "Content-Type"
            response.headers.add("Vary", "Origin")
        return response

    @app.route("/")
    @app.route("/dashboard")
    def dashboard() -> str:
        summary = _build_dashboard_summary(state_manager)
        students = [s.to_dict() for s in Student.query.order_by(Student.name.asc()).all()]
        return render_template(
            "dashboard.html",
            students=students,
            models_ready=engine.models_ready,
            cosine_threshold=engine.cosine_threshold,
            css_url=url_for("static", filename="style.css"),
            js_url=url_for("static", filename="dashboard.js"),
            export_url=url_for("export_attendance_csv"),
            static_demo_mode=False,
            initial_api_base="",
            **summary,
        )

    @app.route("/health", methods=["GET"])
    def health() -> Response:
        return jsonify(
            {
                "status": "ok",
                "service": "cap-hostel-attendance",
                "models_ready": engine.models_ready,
                "students_count": Student.query.count(),
            }
        )

    @app.route("/api/state", methods=["GET"])
    def get_state() -> Response:
        state = state_manager.get_state()
        if request.args.get("format") == "text":
            return Response(state["status"], mimetype="text/plain")
        return jsonify(state)

    @app.route("/api/state/reset", methods=["POST"])
    def reset_state() -> Response:
        state = state_manager.set_state("idle")
        return jsonify(state)

    @app.route("/api/frame", methods=["POST"])
    def process_frame() -> tuple[Response, int] | Response:
        raw_bytes = _extract_image_bytes(request, ("frame", "image"))
        image = engine.decode_image(raw_bytes) if raw_bytes else None
        if image is None:
            state = state_manager.set_state("idle", increment_event=False)
            return (
                jsonify(
                    {
                        **state,
                        "error": "No readable image frame provided.",
                        "faces_detected": 0,
                        "recorded": False,
                    }
                ),
                400,
            )

        try:
            face, embedding, face_count = engine.detect_and_extract(image)
        except FileNotFoundError as exc:
            return jsonify({"error": str(exc), "status": "idle"}), 503

        if face is None or embedding is None:
            state = state_manager.set_state("idle")
            return jsonify({**state, "faces_detected": 0, "recorded": False})

        students = Student.query.all()
        match, best_score = engine.match_embedding(embedding, students)

        if match is None:
            state = state_manager.set_state("unknown", confidence=best_score)
            return jsonify({**state, "faces_detected": face_count, "recorded": False})

        force_flag = (
            request.args.get("force") == "1"
            or str(request.form.get("force", "")).lower() in {"1", "true"}
            or bool((request.get_json(silent=True) or {}).get("force"))
        )
        cooldown = float(app.config.get("ATTENDANCE_COOLDOWN_SECONDS", 3.0))
        recorded = True

        if cooldown > 0 and not force_flag:
            latest = (
                AttendanceRecord.query.filter_by(student_id=match.student_id)
                .order_by(AttendanceRecord.timestamp.desc(), AttendanceRecord.id.desc())
                .first()
            )
            if latest is not None:
                elapsed = (utc_now() - latest.timestamp).total_seconds()
                if elapsed < cooldown:
                    recorded = False

        record_payload = None
        if recorded:
            record = AttendanceRecord(
                student_id=match.student_id,
                status="recognized",
                confidence=match.confidence,
            )
            db.session.add(record)
            db.session.commit()
            record_payload = record.to_dict()

        state = state_manager.set_state(
            "recognized",
            student=match.name,
            roll_number=match.roll_number,
            room_number=match.room_number,
            confidence=match.confidence,
        )
        return jsonify(
            {
                **state,
                "faces_detected": face_count,
                "recorded": recorded,
                "record": record_payload,
            }
        )

    @app.route("/api/students", methods=["GET"])
    def list_students() -> Response:
        students = [s.to_dict() for s in Student.query.order_by(Student.name.asc()).all()]
        return jsonify({"students": students, "total": len(students)})

    @app.route("/api/students", methods=["POST"])
    def register_student() -> tuple[Response, int] | Response:
        payload = request.get_json(silent=True) or {}
        name = (request.form.get("name") or payload.get("name") or "").strip()
        roll_number = (
            request.form.get("roll_number") or payload.get("roll_number") or ""
        ).strip().upper()
        room_number = (request.form.get("room_number") or payload.get("room_number") or "").strip()

        if not name or not roll_number:
            return jsonify({"error": "Both 'name' and 'roll_number' are required."}), 400

        if Student.query.filter_by(roll_number=roll_number).first() is not None:
            return jsonify({"error": f"Roll number '{roll_number}' is already registered."}), 409

        raw_bytes = _extract_image_bytes(request, ("image", "frame"))
        image = engine.decode_image(raw_bytes) if raw_bytes else None
        if image is None:
            return jsonify({"error": "A clear face image ('image' or 'frame') is required."}), 400

        try:
            face, embedding, _ = engine.detect_and_extract(image)
        except FileNotFoundError as exc:
            return jsonify({"error": str(exc)}), 503

        if face is None or embedding is None:
            return (
                jsonify(
                    {
                        "error": "No face detected in the provided photo. Please face the camera clearly."
                    }
                ),
                422,
            )

        student = Student(
            name=name,
            roll_number=roll_number,
            room_number=room_number or None,
            face_embedding=engine.serialize_embedding(embedding),
        )
        db.session.add(student)
        db.session.commit()
        return jsonify({"student": student.to_dict()}), 201

    @app.route("/api/students/<int:student_id>", methods=["DELETE"])
    def delete_student(student_id: int) -> tuple[Response, int] | Response:
        student = db.session.get(Student, student_id)
        if student is None:
            return jsonify({"error": "Student not found."}), 404
        db.session.delete(student)
        db.session.commit()
        return jsonify({"deleted": student_id})

    @app.route("/api/attendance", methods=["GET"])
    def get_attendance() -> Response:
        limit = min(max(request.args.get("limit", default=50, type=int), 1), 200)
        summary = _build_dashboard_summary(state_manager)
        summary["attendance_records"] = summary["attendance_records"][:limit]
        return jsonify(summary)

    @app.route("/api/attendance/export", methods=["GET"])
    def export_attendance_csv() -> Response:
        records = (
            AttendanceRecord.query.order_by(AttendanceRecord.timestamp.desc(), AttendanceRecord.id.desc())
            .all()
        )
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["ID", "Student", "Roll Number", "Room", "Timestamp (UTC)", "Status", "Confidence"])
        for rec in records:
            data = rec.to_dict()
            writer.writerow(
                [
                    data["id"],
                    _safe_csv_cell(data["student"]),
                    _safe_csv_cell(data["roll_number"]),
                    _safe_csv_cell(data["room_number"]),
                    _safe_csv_cell(data["timestamp"]),
                    _safe_csv_cell(data["status"]),
                    data["confidence"] if data["confidence"] is not None else "",
                ]
            )

        return Response(
            buffer.getvalue(),
            mimetype="text/csv",
            headers={"Content-Disposition": "attachment; filename=cap_attendance_records.csv"},
        )

    return app


app = create_app()


if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=os.getenv("FLASK_DEBUG") == "1")
