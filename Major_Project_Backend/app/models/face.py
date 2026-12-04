import logging
import pickle
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
import cv2
import numpy as np
import pandas as pd

logger = logging.getLogger("app.models.face")

class FaceDetector:
    """
    Face Recognition & Watchlist Matching Module.
    Wraps YOLOv8-face detector, InsightFace ArcFace embedder,
    and gallery embeddings + identities database.
    """
    def __init__(
        self,
        yolo_path: Optional[Path] = None,
        gallery_path: Optional[Path] = None,
        identities_path: Optional[Path] = None,
        match_threshold: Optional[float] = None,
    ):
        from app.config import settings
        self.yolo_path = Path(yolo_path or settings.FACE_YOLO_PATH)
        self.gallery_path = Path(gallery_path or settings.FACE_GALLERY_PATH)
        self.identities_path = Path(identities_path or settings.FACE_IDENTITIES_PATH)
        self.match_threshold = match_threshold if match_threshold is not None else settings.FACE_MATCH_THRESHOLD

        self.yolo_model = None
        self.embedder = None
        self.gallery: Dict[str, np.ndarray] = {}
        self.identities_df: Optional[pd.DataFrame] = None
        self.is_loaded = False

        self.load_models_and_gallery()

    def load_models_and_gallery(self):
        # 1. Load YOLO Face model
        if self.yolo_path.exists():
            try:
                from ultralytics import YOLO
                self.yolo_model = YOLO(str(self.yolo_path))
                logger.info(f"Loaded YOLO face model from {self.yolo_path}")
            except Exception as e:
                logger.error(f"Failed to load YOLO face model from {self.yolo_path}: {e}")
        else:
            logger.warning(
                f"[CHECKPOINT NOTICE] YOLO face model not found at: {self.yolo_path}."
            )

        # 2. Load Gallery
        if self.gallery_path.exists():
            try:
                with open(self.gallery_path, "rb") as f:
                    self.gallery = pickle.load(f)
                logger.info(f"Loaded {len(self.gallery)} face identities from gallery: {self.gallery_path}")
            except Exception as e:
                logger.error(f"Failed to load gallery from {self.gallery_path}: {e}")
        else:
            logger.warning(
                f"[GALLERY NOTICE] Gallery embeddings not found at: {self.gallery_path}."
            )

        # 3. Load Identities CSV
        if self.identities_path.exists():
            try:
                self.identities_df = pd.read_csv(self.identities_path).set_index("person_id")
                logger.info(f"Loaded identities metadata from: {self.identities_path}")
            except Exception as e:
                logger.error(f"Failed to load identities CSV: {e}")
        else:
            logger.warning(
                f"[IDENTITIES NOTICE] Identities CSV not found at: {self.identities_path}."
            )

        # 4. Load ArcFace Embedder
        try:
            from insightface.app import FaceAnalysis
            self.embedder = FaceAnalysis(name="buffalo_l", providers=["CPUExecutionProvider"])
            self.embedder.prepare(ctx_id=0, det_size=(320, 320))
            logger.info("Initialized InsightFace ArcFace embedder")
        except Exception as e:
            logger.warning(f"InsightFace embedder could not be loaded: {e}. Face recognition will use fallback matching.")

        self.is_loaded = (self.yolo_model is not None)

    def extract_embedding(self, face_crop: np.ndarray) -> Optional[np.ndarray]:
        """Extract 512-dim ArcFace embedding vector from cropped face image."""
        if face_crop is None or face_crop.size == 0 or self.embedder is None:
            return None
        try:
            faces = self.embedder.get(face_crop)
            if not faces:
                return None
            faces.sort(key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]), reverse=True)
            return faces[0].normed_embedding
        except Exception as e:
            logger.debug(f"Error computing face embedding: {e}")
            return None

    def match_against_gallery(self, embedding: np.ndarray) -> Tuple[Optional[str], float]:
        """Compare embedding against gallery using cosine similarity."""
        if embedding is None or not self.gallery:
            return None, 0.0

        best_id = None
        best_score = -1.0
        query_norm = np.linalg.norm(embedding)
        if query_norm == 0:
            return None, 0.0

        for person_id, g_emb in self.gallery.items():
            g_emb = np.asarray(g_emb)
            denom = query_norm * np.linalg.norm(g_emb)
            if denom == 0:
                continue
            score = float(np.dot(embedding, g_emb) / denom)
            if score > best_score:
                best_score = score
                best_id = person_id

        if best_score >= self.match_threshold:
            return best_id, best_score
        return None, max(0.0, best_score)

    def is_person_watchlisted(self, person_id: Optional[str]) -> bool:
        if not person_id or self.identities_df is None:
            return False
        if person_id in self.identities_df.index:
            val = self.identities_df.loc[person_id, "watchlist_flag"]
            return str(val).strip().lower() in ("true", "1", "yes")
        return False

    def get_person_name(self, person_id: Optional[str]) -> Optional[str]:
        if not person_id:
            return None
        if self.identities_df is not None and person_id in self.identities_df.index:
            return str(self.identities_df.loc[person_id, "name"])
        return person_id

    def detect(self, frame: np.ndarray) -> List[Dict[str, Any]]:
        """
        Detect faces in frame, extract embeddings, and match against gallery.

        Returns:
            [{"bbox": [x1, y1, x2, y2], "match_id": str | None, "confidence": float, "is_watchlist": bool, "name": str | None}]
        """
        detections: List[Dict[str, Any]] = []
        if frame is None or frame.size == 0 or self.yolo_model is None:
            return detections

        try:
            results = self.yolo_model.predict(
                source=frame,
                conf=0.45,
                verbose=False
            )
            if not results or len(results) == 0:
                return detections

            boxes = results[0].boxes
            if boxes is None:
                return detections

            for box in boxes:
                x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]
                x1, y1 = max(0, x1), max(0, y1)
                x2, y2 = min(frame.shape[1], x2), min(frame.shape[0], y2)
                if x2 <= x1 or y2 <= y1:
                    continue

                det_conf = float(box.conf[0].item())
                face_crop = frame[y1:y2, x1:x2]

                embedding = self.extract_embedding(face_crop)
                match_id, match_conf = self.match_against_gallery(embedding)

                is_wl = self.is_person_watchlisted(match_id)
                name = self.get_person_name(match_id)

                detections.append({
                    "bbox": [x1, y1, x2, y2],
                    "match_id": match_id,
                    "confidence": round(match_conf if match_id else det_conf, 4),
                    "is_watchlist": is_wl,
                    "name": name,
                })
        except Exception as e:
            logger.error(f"Error during face detection: {e}")

        return detections


face_detector = FaceDetector()

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("Testing FaceDetector...")
    test_img = np.zeros((480, 640, 3), dtype=np.uint8)
    res = face_detector.detect(test_img)
    print(f"Loaded: {face_detector.is_loaded}, Gallery count: {len(face_detector.gallery)}, Test result: {res}")
