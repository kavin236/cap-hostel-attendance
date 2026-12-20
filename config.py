"""Application configuration for CAP - Smart Hostel Attendance Management System."""

from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    return float(raw)


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


class Config:
    """Default Flask and recognition configuration."""

    DATA_DIR = Path(os.getenv("CAP_DATA_DIR", str(BASE_DIR / "instance")))
    MODELS_DIR = Path(os.getenv("CAP_MODELS_DIR", str(BASE_DIR / "models")))

    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL",
        f"sqlite:///{(DATA_DIR / 'cap_attendance.db').as_posix()}",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    MAX_CONTENT_LENGTH = int(os.getenv("MAX_UPLOAD_BYTES", str(8 * 1024 * 1024)))

    YUNET_MODEL_PATH = Path(
        os.getenv("YUNET_MODEL_PATH", str(MODELS_DIR / "face_detection_yunet_2023mar.onnx"))
    )
    SFACE_MODEL_PATH = Path(
        os.getenv("SFACE_MODEL_PATH", str(MODELS_DIR / "face_recognition_sface_2021dec.onnx"))
    )

    YUNET_SCORE_THRESHOLD = _env_float("YUNET_SCORE_THRESHOLD", 0.75)
    YUNET_NMS_THRESHOLD = _env_float("YUNET_NMS_THRESHOLD", 0.30)
    SFACE_COSINE_THRESHOLD = _env_float("SFACE_COSINE_THRESHOLD", 0.363)

    STATE_TTL_SECONDS = _env_float("STATE_TTL_SECONDS", 5.0)
    ATTENDANCE_COOLDOWN_SECONDS = _env_float("ATTENDANCE_COOLDOWN_SECONDS", 3.0)
    AUTO_DOWNLOAD_MODELS = _env_bool("AUTO_DOWNLOAD_MODELS", True)

    ALLOWED_ORIGINS = [
        origin.strip()
        for origin in os.getenv(
            "ALLOWED_ORIGINS",
            "https://kavin236.github.io,http://localhost:5000,http://127.0.0.1:5000",
        ).split(",")
        if origin.strip()
    ]
