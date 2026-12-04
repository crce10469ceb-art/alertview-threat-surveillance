"""
utils.py
--------
Shared helper functions used by both enroll.py and recognize_webcam.py:
  - loading the ArcFace embedding model
  - computing embeddings from a cropped face
  - comparing embeddings (cosine similarity)
  - loading/saving the gallery (pickle file of person_id -> embedding)
  - loading identities.csv (for names + watchlist flags)
  - drawing bounding boxes + labels on frames
"""

import os
import pickle
import numpy as np
import pandas as pd
import cv2
from insightface.app import FaceAnalysis

from src import config


# ---------------------------------------------------------------------
# Embedding model (ArcFace via InsightFace)
# ---------------------------------------------------------------------
_face_app = None  # cached singleton so we don't reload the model every call


def get_face_embedder():
    """
    Loads (once) and returns the InsightFace FaceAnalysis app, which
    internally uses an ArcFace-style model to turn a face crop into a
    512-d embedding vector.

    Note: InsightFace's FaceAnalysis also does its OWN face detection
    internally. We use YOLOv8 for the live bounding box (since that's
    what draws the box you see on screen), but we pass the YOLO-cropped
    face into InsightFace just to get the embedding vector back.
    """
    global _face_app
    if _face_app is None:
        _face_app = FaceAnalysis(name="buffalo_l", providers=["CPUExecutionProvider"])
        _face_app.prepare(ctx_id=0, det_size=(320, 320))
    return _face_app


def get_embedding(face_crop_bgr):
    """
    Given a cropped face image (BGR, as OpenCV reads it), returns a
    512-d normalized embedding vector, or None if no face was found
    inside the crop (rare, since YOLO already found it, but crops can
    sometimes be too small/blurry for ArcFace's internal detector).
    """
    app = get_face_embedder()
    faces = app.get(face_crop_bgr)
    if len(faces) == 0:
        return None
    # If multiple faces detected inside the crop (shouldn't normally happen
    # since we already cropped tightly), take the largest one.
    faces.sort(key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]), reverse=True)
    embedding = faces[0].normed_embedding  # already L2-normalized
    return embedding


def cosine_similarity(vec_a, vec_b):
    """
    Standard cosine similarity between two vectors.
    Since InsightFace embeddings are already normalized, this is just
    the dot product, but we compute it properly here in case a vector
    ever comes from elsewhere un-normalized.
    """
    a = np.asarray(vec_a)
    b = np.asarray(vec_b)
    denom = (np.linalg.norm(a) * np.linalg.norm(b))
    if denom == 0:
        return 0.0
    return float(np.dot(a, b) / denom)


# ---------------------------------------------------------------------
# Gallery (person_id -> embedding) persistence
# ---------------------------------------------------------------------
def load_gallery():
    """
    Loads database/gallery_embeddings.pkl into a dict:
        { person_id: embedding_vector }
    Returns an empty dict if the file doesn't exist yet (first run).
    """
    if not os.path.exists(config.GALLERY_PATH):
        return {}
    with open(config.GALLERY_PATH, "rb") as f:
        return pickle.load(f)


def save_gallery(gallery_dict):
    """Persists the gallery dict to database/gallery_embeddings.pkl."""
    os.makedirs(config.DATABASE_DIR, exist_ok=True)
    with open(config.GALLERY_PATH, "wb") as f:
        pickle.dump(gallery_dict, f)


def match_face(query_embedding, gallery_dict, threshold=None):
    """
    Compares a query embedding against every entry in the gallery and
    returns the best match.

    Returns:
        (person_id, similarity_score) if similarity >= threshold
        (None, best_similarity_score) if nothing clears the threshold
    """
    if threshold is None:
        threshold = config.MATCH_THRESHOLD

    if not gallery_dict:
        return None, 0.0

    best_id, best_score = None, -1.0
    for person_id, gallery_embedding in gallery_dict.items():
        score = cosine_similarity(query_embedding, gallery_embedding)
        if score > best_score:
            best_id, best_score = person_id, score

    if best_score >= threshold:
        return best_id, best_score
    return None, best_score


# ---------------------------------------------------------------------
# identities.csv helpers
# ---------------------------------------------------------------------
def load_identities():
    """
    Loads database/identities.csv into a DataFrame indexed by person_id.
    Returns an empty DataFrame with the right columns if the file doesn't
    exist yet.
    """
    columns = ["person_id", "name", "gender", "consent_status", "watchlist_flag"]
    if not os.path.exists(config.IDENTITIES_CSV):
        return pd.DataFrame(columns=columns).set_index("person_id")
    df = pd.read_csv(config.IDENTITIES_CSV)
    return df.set_index("person_id")


def get_display_name(person_id, identities_df):
    """Looks up a friendly display name for a person_id, with a safe fallback."""
    if identities_df is not None and person_id in identities_df.index:
        return str(identities_df.loc[person_id, "name"])
    return person_id  # fallback: just show the ID if no metadata found


def is_watchlisted(person_id, identities_df):
    """Checks the watchlist_flag column for this person_id."""
    if identities_df is not None and person_id in identities_df.index:
        val = identities_df.loc[person_id, "watchlist_flag"]
        return str(val).strip().lower() in ("true", "1", "yes")
    return False


# ---------------------------------------------------------------------
# Drawing helpers
# ---------------------------------------------------------------------
def draw_face_box(frame, bbox, label, box_color):
    """
    Draws a bounding box + label above it on the given frame (in place).
    bbox: (x1, y1, x2, y2) in pixel coordinates.
    """
    x1, y1, x2, y2 = [int(v) for v in bbox]
    cv2.rectangle(frame, (x1, y1), (x2, y2), box_color, 2)

    # Label background for readability
    (text_w, text_h), _ = cv2.getTextSize(label, config.FONT, 0.6, 2)
    cv2.rectangle(frame, (x1, y1 - text_h - 10), (x1 + text_w + 6, y1), box_color, -1)
    cv2.putText(frame, label, (x1 + 3, y1 - 6), config.FONT, 0.6, (255, 255, 255), 2)
