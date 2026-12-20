"""OpenCV YuNet face detection and SFace feature-extraction/matching pipeline."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import cv2
import numpy as np

from scripts.download_models import ensure_models


@dataclass(frozen=True)
class RecognitionMatch:
    """Best student match returned by SFace cosine similarity comparison."""

    student_id: int
    name: str
    roll_number: str
    room_number: str
    confidence: float


class FaceRecognitionEngine:
    """Thread-safe wrapper around OpenCV YuNet detector and SFace recognizer."""

    def __init__(
        self,
        yunet_path: Path,
        sface_path: Path,
        score_threshold: float = 0.75,
        nms_threshold: float = 0.30,
        cosine_threshold: float = 0.363,
        auto_download: bool = True,
    ) -> None:
        self.yunet_path = Path(yunet_path)
        self.sface_path = Path(sface_path)
        self.score_threshold = score_threshold
        self.nms_threshold = nms_threshold
        self.cosine_threshold = cosine_threshold
        self.auto_download = auto_download

        self._lock = threading.Lock()
        self._detector: cv2.FaceDetectorYN | None = None
        self._recognizer: cv2.FaceRecognizerSF | None = None

    @property
    def models_ready(self) -> bool:
        """Return True when both ONNX model files exist on disk."""
        return self.yunet_path.is_file() and self.sface_path.is_file()

    def _ensure_loaded(self) -> tuple[cv2.FaceDetectorYN, cv2.FaceRecognizerSF]:
        if self._detector is not None and self._recognizer is not None:
            return self._detector, self._recognizer

        if not self.models_ready:
            if not self.auto_download:
                raise FileNotFoundError(
                    "YuNet/SFace ONNX models not found. Run `python scripts/download_models.py`."
                )
            ensure_models(self.yunet_path.parent)

        self._detector = cv2.FaceDetectorYN.create(
            str(self.yunet_path),
            "",
            (320, 320),
            self.score_threshold,
            self.nms_threshold,
            5000,
        )
        self._recognizer = cv2.FaceRecognizerSF.create(str(self.sface_path), "")
        return self._detector, self._recognizer

    @staticmethod
    def decode_image(raw_bytes: bytes) -> np.ndarray | None:
        """Decode raw JPEG/PNG bytes into a BGR OpenCV image matrix."""
        if not raw_bytes:
            return None
        buffer = np.frombuffer(raw_bytes, dtype=np.uint8)
        image = cv2.imdecode(buffer, cv2.IMREAD_COLOR)
        if image is None or image.size == 0:
            return None
        return image

    @staticmethod
    def serialize_embedding(embedding: np.ndarray) -> bytes:
        """Convert a (1, 128) float32 embedding to compact bytes for SQLite BLOB storage."""
        arr = np.asarray(embedding, dtype=np.float32).reshape(1, -1)
        return arr.tobytes()

    @staticmethod
    def deserialize_embedding(blob: bytes) -> np.ndarray:
        """Restore a (1, 128) float32 embedding from SQLite BLOB bytes."""
        return np.frombuffer(blob, dtype=np.float32).reshape(1, -1).copy()

    def detect_and_extract(
        self, image: np.ndarray
    ) -> tuple[np.ndarray | None, np.ndarray | None, int]:
        """Detect the largest face with YuNet and extract its SFace embedding.

        Returns:
            (face_box, embedding, total_faces_detected)
        """
        if image is None or image.ndim < 2:
            return None, None, 0

        height, width = image.shape[:2]
        if height <= 0 or width <= 0:
            return None, None, 0

        with self._lock:
            detector, recognizer = self._ensure_loaded()
            detector.setInputSize((width, height))
            _, faces = detector.detect(image)

            if faces is None or len(faces) == 0:
                return None, None, 0

            # Pick the most prominent face (largest bounding box area) at the monitoring point.
            primary_face = max(faces, key=lambda row: float(row[2] * row[3]))
            aligned = recognizer.alignCrop(image, primary_face)
            feature = recognizer.feature(aligned)
            embedding = np.asarray(feature, dtype=np.float32).reshape(1, -1).copy()
            return primary_face, embedding, int(len(faces))

    def match_embedding(
        self,
        probe_embedding: np.ndarray,
        students: Iterable[object],
    ) -> tuple[RecognitionMatch | None, float]:
        """Compare a probe SFace embedding against registered students via cosine similarity.

        Returns:
            (best_match_if_above_threshold, best_cosine_score)
        """
        best_score = -1.0
        best_student = None

        with self._lock:
            _, recognizer = self._ensure_loaded()
            probe = np.asarray(probe_embedding, dtype=np.float32).reshape(1, -1)

            for student in students:
                blob = getattr(student, "face_embedding", None)
                if not blob:
                    continue
                candidate = self.deserialize_embedding(blob)
                if candidate.shape != probe.shape:
                    continue
                score = float(
                    recognizer.match(probe, candidate, cv2.FaceRecognizerSF_FR_COSINE)
                )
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

        return None, max(best_score, 0.0)
