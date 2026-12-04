"""
recognize_webcam.py
--------------------
This is what you run LIVE in front of the judge panel.

Pipeline per frame:
  1. Capture frame from laptop webcam (OpenCV)
  2. YOLOv8-face detects all faces in the frame, draws boxes automatically
     (no manual annotation involved anywhere in this process)
  3. Each detected face is cropped and passed to ArcFace to get an embedding
  4. The embedding is compared against database/gallery_embeddings.pkl
     (built beforehand by enroll.py)
  5. If similarity clears the threshold -> box turns green (or orange if
     watchlist_flag=true for that person) and shows their name
     If not -> box stays red and shows "Unknown"
  6. Every detection is appended to data/logs/detection_log.csv for
     a demo-able "detection history" (nice to show the panel)

Usage:
    python -m src.recognize_webcam

Press 'q' to quit the webcam window.
"""

import os
import csv
from datetime import datetime

import cv2
from ultralytics import YOLO

from src import config, utils


def init_log_file():
    """Creates the log CSV with headers if it doesn't already exist."""
    os.makedirs(config.LOGS_DIR, exist_ok=True)
    if not os.path.exists(config.DETECTION_LOG_PATH):
        with open(config.DETECTION_LOG_PATH, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["timestamp", "person_id", "name", "similarity", "watchlisted"])


def log_detection(person_id, name, similarity, watchlisted):
    with open(config.DETECTION_LOG_PATH, "a", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([
            datetime.now().isoformat(timespec="seconds"),
            person_id if person_id else "UNKNOWN",
            name,
            f"{similarity:.3f}",
            watchlisted,
        ])


def main():
    print("Loading YOLOv8-face model...")
    yolo_model = YOLO(config.YOLO_FACE_MODEL_PATH)

    print("Loading gallery + identities...")
    gallery = utils.load_gallery()
    identities_df = utils.load_identities()

    if not gallery:
        print("WARNING: gallery is empty. Run `python -m src.enroll` first, "
              "or every face will show as Unknown.")

    init_log_file()

    print(f"Opening webcam (index {config.WEBCAM_INDEX})...")
    cap = cv2.VideoCapture(config.WEBCAM_INDEX)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, config.FRAME_WIDTH)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, config.FRAME_HEIGHT)

    if not cap.isOpened():
        print("ERROR: could not open webcam. Check WEBCAM_INDEX in config.py.")
        return

    print("Webcam live. Press 'q' to quit.")

    # Simple cooldown so we don't spam the log file every single frame
    # for the same person (log once every N frames per person instead).
    last_logged_frame = {}
    frame_count = 0
    LOG_COOLDOWN_FRAMES = 60  # roughly once every ~2 seconds at 30fps

    while True:
        ok, frame = cap.read()
        if not ok:
            print("Failed to read frame from webcam.")
            break

        frame_count += 1

        results = yolo_model.predict(
            source=frame,
            conf=config.YOLO_CONFIDENCE_THRESHOLD,
            verbose=False
        )
        boxes = results[0].boxes

        if boxes is not None:
            for box in boxes:
                x1, y1, x2, y2 = box.xyxy[0].tolist()
                x1, y1 = max(0, int(x1)), max(0, int(y1))
                x2, y2 = min(frame.shape[1], int(x2)), min(frame.shape[0], int(y2))
                if x2 <= x1 or y2 <= y1:
                    continue

                face_crop = frame[y1:y2, x1:x2]
                embedding = utils.get_embedding(face_crop)

                if embedding is None:
                    # YOLO found something face-shaped but ArcFace couldn't
                    # get a clean embedding (too blurry/small) - still show
                    # the box so the detection stage is visibly working.
                    utils.draw_face_box(frame, (x1, y1, x2, y2), "Detecting...", config.BOX_COLOR_UNKNOWN)
                    continue

                person_id, similarity = utils.match_face(embedding, gallery)

                if person_id:
                    name = utils.get_display_name(person_id, identities_df)
                    watchlisted = utils.is_watchlisted(person_id, identities_df)
                    color = config.BOX_COLOR_WATCHLIST if watchlisted else config.BOX_COLOR_MATCH
                    label = f"{'ALERT: ' if watchlisted else ''}{name} ({similarity:.2f})"
                else:
                    name = "Unknown"
                    watchlisted = False
                    color = config.BOX_COLOR_UNKNOWN
                    label = f"Unknown ({similarity:.2f})"

                utils.draw_face_box(frame, (x1, y1, x2, y2), label, color)

                # Log with a per-person cooldown to avoid flooding the CSV
                key = person_id if person_id else "UNKNOWN"
                if frame_count - last_logged_frame.get(key, -999) >= LOG_COOLDOWN_FRAMES:
                    log_detection(person_id, name, similarity, watchlisted)
                    last_logged_frame[key] = frame_count

        cv2.imshow("Crime Detection Demo - Live Recognition", frame)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
