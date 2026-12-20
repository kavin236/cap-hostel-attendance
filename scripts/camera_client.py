"""Optional local webcam capture client that streams frames to CAP /api/frame.

Usage:
    python scripts/camera_client.py --server http://127.0.0.1:5000 --camera 0
"""

from __future__ import annotations

import argparse
import time

import cv2
import requests


def run_camera_loop(server_url: str, camera_index: int, interval: float, show_preview: bool) -> None:
    """Capture frames from a local USB/laptop webcam and send them to /api/frame."""
    endpoint = server_url.rstrip("/") + "/api/frame"
    cap = cv2.VideoCapture(camera_index)
    if not cap.isOpened():
        raise RuntimeError(f"Unable to open camera index {camera_index}")

    print(f"Streaming webcam frames to {endpoint} every {interval:.1f}s (press 'q' to quit)...")
    last_sent = 0.0
    last_label = "IDLE"

    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                time.sleep(0.2)
                continue

            now = time.monotonic()
            if (now - last_sent) >= interval:
                last_sent = now
                ok_enc, encoded = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
                if ok_enc:
                    try:
                        resp = requests.post(
                            endpoint,
                            files={"frame": ("frame.jpg", encoded.tobytes(), "image/jpeg")},
                            timeout=5,
                        )
                        data = resp.json()
                        status = data.get("status", "idle")
                        if status == "recognized":
                            last_label = f"RECOGNIZED: {data.get('student')} ({data.get('roll_number')})"
                        elif status == "unknown":
                            last_label = "UNKNOWN PERSON"
                        else:
                            last_label = "IDLE"
                        print(f"[{time.strftime('%H:%M:%S')}] {last_label}")
                    except requests.RequestException as exc:
                        last_label = f"SERVER ERROR: {exc}"
                        print(last_label)

            if show_preview:
                overlay = frame.copy()
                color = (34, 197, 94) if "RECOGNIZED" in last_label else (239, 68, 68) if "UNKNOWN" in last_label else (148, 163, 184)
                cv2.putText(overlay, last_label, (16, 36), cv2.FONT_HERSHEY_SIMPLEX, 0.75, color, 2)
                cv2.imshow("CAP Hostel Attendance - Camera Feed", overlay)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
            else:
                time.sleep(0.05)
    finally:
        cap.release()
        if show_preview:
            cv2.destroyAllWindows()


def main() -> None:
    parser = argparse.ArgumentParser(description="CAP Local Camera Client")
    parser.add_argument("--server", default="http://127.0.0.1:5000", help="CAP Flask server base URL")
    parser.add_argument("--camera", type=int, default=0, help="OpenCV camera index")
    parser.add_argument("--interval", type=float, default=1.0, help="Seconds between recognition requests")
    parser.add_argument("--headless", action="store_true", help="Disable OpenCV preview window")
    args = parser.parse_args()

    run_camera_loop(args.server, args.camera, args.interval, show_preview=not args.headless)


if __name__ == "__main__":
    main()
