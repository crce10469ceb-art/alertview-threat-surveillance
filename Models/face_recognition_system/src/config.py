"""
config.py
---------
Single source of truth for all paths, thresholds, and constants.
Both enroll.py and recognize_webcam.py import from here, so if you
move a folder or tune a threshold, you only change it in ONE place.
"""

import os

# ---------- Base paths ----------
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ENROLLED_FACES_DIR = os.path.join(BASE_DIR, "data", "enrolled_faces")
LOGS_DIR = os.path.join(BASE_DIR, "data", "logs")
DETECTION_LOG_PATH = os.path.join(LOGS_DIR, "detection_log.csv")

DATABASE_DIR = os.path.join(BASE_DIR, "database")
IDENTITIES_CSV = os.path.join(DATABASE_DIR, "identities.csv")
GALLERY_PATH = os.path.join(DATABASE_DIR, "gallery_embeddings.pkl")

MODELS_DIR = os.path.join(BASE_DIR, "models")
if os.path.exists(os.path.join(MODELS_DIR, "yolov8n-face-lindevs.pt")) and not os.path.exists(os.path.join(MODELS_DIR, "yolov8n-face.pt")):
    YOLO_FACE_MODEL_PATH = os.path.join(MODELS_DIR, "yolov8n-face-lindevs.pt")
else:
    YOLO_FACE_MODEL_PATH = os.path.join(MODELS_DIR, "yolov8n-face.pt")

# ---------- Detection settings ----------
YOLO_CONFIDENCE_THRESHOLD = 0.5   # Minimum confidence for YOLOv8 to count something as "a face"

# ---------- Recognition settings ----------
# Cosine similarity threshold for declaring a match.
# Higher = stricter (fewer false matches, but may miss real matches).
# 0.5-0.6 is a reasonable starting point for ArcFace embeddings — tune
# this during your test runs using known vs unknown faces.
MATCH_THRESHOLD = 0.55

# ---------- Webcam settings ----------
WEBCAM_INDEX = 0          # 0 = default laptop webcam
FRAME_WIDTH = 960
FRAME_HEIGHT = 720

# ---------- Display settings ----------
BOX_COLOR_MATCH = (0, 255, 0)     # Green box = recognized person
BOX_COLOR_UNKNOWN = (0, 0, 255)   # Red box = unrecognized / unknown
BOX_COLOR_WATCHLIST = (0, 140, 255)  # Orange box = matched AND flagged in identities.csv
FONT = 0  # cv2.FONT_HERSHEY_SIMPLEX (kept as int to avoid importing cv2 here)
