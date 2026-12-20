"""Download official OpenCV Zoo ONNX models for YuNet and SFace."""

from __future__ import annotations

import os
import shutil
import sys
import urllib.request
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_MODELS_DIR = Path(os.getenv("CAP_MODELS_DIR", str(BASE_DIR / "models")))

MODEL_SPECS: dict[str, tuple[str, int]] = {
    "face_detection_yunet_2023mar.onnx": (
        "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
        100_000,
    ),
    "face_recognition_sface_2021dec.onnx": (
        "https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx",
        10_000_000,
    ),
}


def download_file(url: str, destination: Path, min_bytes: int) -> None:
    """Download a model file atomically via a temporary path and validate size."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = destination.with_suffix(destination.suffix + ".tmp")

    req = urllib.request.Request(url, headers={"User-Agent": "CAP-Hostel-Attendance/1.0"})
    with urllib.request.urlopen(req, timeout=120) as response, tmp_path.open("wb") as out:
        shutil.copyfileobj(response, out)

    size = tmp_path.stat().st_size
    if size < min_bytes:
        tmp_path.unlink(missing_ok=True)
        raise RuntimeError(
            f"Downloaded model {destination.name} is unexpectedly small ({size} bytes)."
        )

    tmp_path.replace(destination)


def ensure_models(models_dir: Path | None = None, force: bool = False) -> dict[str, Path]:
    """Ensure both YuNet and SFace ONNX models exist locally."""
    target_dir = models_dir or DEFAULT_MODELS_DIR
    resolved: dict[str, Path] = {}

    for filename, (url, min_bytes) in MODEL_SPECS.items():
        path = target_dir / filename
        if force or not path.exists() or path.stat().st_size < min_bytes:
            print(f"Downloading {filename} -> {path} ...")
            download_file(url, path, min_bytes)
            print(f"Saved {filename} ({path.stat().st_size:,} bytes)")
        resolved[filename] = path

    return resolved


if __name__ == "__main__":
    force_flag = "--force" in sys.argv
    ensure_models(force=force_flag)
