"""
enroll.py
---------
Run this ONCE (or whenever you add a new person) BEFORE the live demo.

What it does:
  1. Scans data/enrolled_faces/<person_id>_<name>/ folders
  2. For each photo, uses YOLOv8-face to detect + crop the face automatically
     (you never draw a bounding box by hand)
  3. Passes each crop through ArcFace to get an embedding
  4. Averages all embeddings per person into one representative vector
  5. Saves everything into database/gallery_embeddings.pkl
  6. Ensures each enrolled person has a row in database/identities.csv

Folder naming convention expected:
  data/enrolled_faces/P0001_swapnil/img1.jpg
  data/enrolled_faces/P0001_swapnil/img2.jpg
  data/enrolled_faces/P0002_kirti/img1.jpg
  data/enrolled_faces/P0003_aditi/img1.jpg

Usage:
    python -m src.enroll
"""

import os
import glob
import numpy as np
import pandas as pd
import cv2
from ultralytics import YOLO

from src import config, utils


def detect_and_crop_face(yolo_model, image_bgr):
    """
    Runs YOLOv8-face on a single image and returns the crop of the
    largest/most confident detected face (BGR numpy array), or None
    if no face was found.
    """
    results = yolo_model.predict(
        source=image_bgr,
        conf=config.YOLO_CONFIDENCE_THRESHOLD,
        verbose=False
    )

    boxes = results[0].boxes
    if boxes is None or len(boxes) == 0:
        return None

    # Pick the highest-confidence detection (in case of multiple faces
    # in an enrollment photo, e.g. someone photobombing)
    best_idx = int(boxes.conf.argmax())
    x1, y1, x2, y2 = boxes.xyxy[best_idx].tolist()

    h, w = image_bgr.shape[:2]
    x1, y1 = max(0, int(x1)), max(0, int(y1))
    x2, y2 = min(w, int(x2)), min(h, int(y2))

    if x2 <= x1 or y2 <= y1:
        return None

    return image_bgr[y1:y2, x1:x2]


def parse_folder_name(folder_name):
    """
    Splits 'P0001_swapnil' into ('P0001', 'swapnil').
    Falls back gracefully if there's no underscore.
    """
    if "_" in folder_name:
        person_id, name = folder_name.split("_", 1)
    else:
        person_id, name = folder_name, folder_name
    return person_id, name


def ensure_identity_row(identities_df, person_id, name):
    """
    Adds a default row to identities.csv for this person if one doesn't
    already exist. Doesn't overwrite existing metadata (e.g. if you've
    already manually set watchlist_flag=true for someone).
    """
    if person_id not in identities_df.index:
        identities_df.loc[person_id] = {
            "name": name,
            "gender": "unspecified",
            "consent_status": "consented",   # only enroll people who consented
            "watchlist_flag": "false",
        }
    return identities_df


def main():
    print("Loading YOLOv8-face model...")
    yolo_model = YOLO(config.YOLO_FACE_MODEL_PATH)

    identities_df = utils.load_identities()
    gallery = utils.load_gallery()

    person_folders = sorted(glob.glob(os.path.join(config.ENROLLED_FACES_DIR, "*")))
    if not person_folders:
        print(f"No folders found in {config.ENROLLED_FACES_DIR}. "
              f"Add photos as data/enrolled_faces/<person_id>_<name>/img1.jpg etc.")
        return

    for folder_path in person_folders:
        if not os.path.isdir(folder_path):
            continue

        folder_name = os.path.basename(folder_path)
        person_id, name = parse_folder_name(folder_name)

        image_paths = glob.glob(os.path.join(folder_path, "*.jpg")) + \
                      glob.glob(os.path.join(folder_path, "*.jpeg")) + \
                      glob.glob(os.path.join(folder_path, "*.png"))

        if not image_paths:
            print(f"  [skip] {folder_name}: no images found")
            continue

        print(f"Enrolling {person_id} ({name}) from {len(image_paths)} image(s)...")

        embeddings_for_person = []
        for img_path in image_paths:
            image_bgr = cv2.imread(img_path)
            if image_bgr is None:
                print(f"    [warn] could not read {img_path}, skipping")
                continue

            face_crop = detect_and_crop_face(yolo_model, image_bgr)
            if face_crop is None:
                print(f"    [warn] no face detected in {img_path}, skipping")
                continue

            embedding = utils.get_embedding(face_crop)
            if embedding is None:
                print(f"    [warn] could not compute embedding for {img_path}, skipping")
                continue

            embeddings_for_person.append(embedding)

        if not embeddings_for_person:
            print(f"    [error] no usable embeddings for {person_id}, not enrolled")
            continue

        # Average all embeddings into one representative vector per person,
        # then re-normalize (standard practice for multi-shot enrollment).
        avg_embedding = np.mean(embeddings_for_person, axis=0)
        avg_embedding = avg_embedding / np.linalg.norm(avg_embedding)

        gallery[person_id] = avg_embedding
        identities_df = ensure_identity_row(identities_df, person_id, name)

        print(f"    -> enrolled with {len(embeddings_for_person)} usable photo(s)")

    utils.save_gallery(gallery)

    os.makedirs(config.DATABASE_DIR, exist_ok=True)
    identities_df.reset_index().to_csv(config.IDENTITIES_CSV, index=False)

    print(f"\nDone. Gallery saved to {config.GALLERY_PATH}")
    print(f"Identities saved to {config.IDENTITIES_CSV}")
    print(f"Total people enrolled: {len(gallery)}")


if __name__ == "__main__":
    main()
