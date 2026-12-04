import logging
from pathlib import Path
from typing import List, Dict, Any, Optional
import numpy as np

logger = logging.getLogger("app.models.weapon")

class WeaponDetector:
    """
    Weapon Detection Inference Module.
    Wraps YOLOv8 trained weights to detect threats such as knives and pistols.
    Loads weapon_detector_v3 best.pt (or trained fallback).
    """
    def __init__(self, model_path: Optional[Path] = None, fallback_path: Optional[Path] = None, conf_threshold: Optional[float] = None):
        from app.config import settings
        self.primary_path = Path(model_path or settings.WEAPON_MODEL_PATH)
        self.fallback_path = Path(fallback_path or settings.WEAPON_MODEL_FALLBACK_PATH)
        self.conf_threshold = conf_threshold if conf_threshold is not None else settings.WEAPON_CONFIDENCE_THRESHOLD
        self.model = None
        self.is_loaded = False
        self.active_path = None
        self.load_model()

    def load_model(self):
        chosen_path = None
        if self.primary_path.exists():
            chosen_path = self.primary_path
        elif self.fallback_path.exists():
            logger.warning(
                f"[CHECKPOINT NOTICE] Primary weapon weights not found at: {self.primary_path}. "
                f"Falling back to existing trained weights at: {self.fallback_path}"
            )
            chosen_path = self.fallback_path
        else:
            logger.warning(
                f"[CHECKPOINT MISSING] Weapon detection checkpoint not found at {self.primary_path} "
                f"or fallback {self.fallback_path}. Operating in standby/mock mode."
            )

        if chosen_path:
            try:
                from ultralytics import YOLO
                self.model = YOLO(str(chosen_path))
                self.is_loaded = True
                self.active_path = str(chosen_path)
                logger.info(f"Loaded weapon detector model from {chosen_path}")
            except Exception as e:
                logger.error(f"Failed to load YOLO model from {chosen_path}: {e}")
                self.model = None
                self.is_loaded = False

    @staticmethod
    def _is_implausible_box(box, frame_width: int, frame_height: int) -> bool:
        x1, y1, x2, y2 = box
        box_width = max(0, x2 - x1)
        box_height = max(0, y2 - y1)
        box_area_ratio = (box_width * box_height) / max(1, frame_width * frame_height)
        return (
            box_area_ratio > 0.45
            or box_height > frame_height * 0.90
            or box_width > frame_width * 0.75
        )

    def detect(self, frame: np.ndarray) -> List[Dict[str, Any]]:
        """
        Run weapon detection on a single frame.

        Parameters:
            frame: np.ndarray (BGR image format from OpenCV)

        Returns:
            List of detected objects: [{"class": str, "confidence": float, "bbox": [x1, y1, x2, y2]}]
        """
        detections: List[Dict[str, Any]] = []

        if frame is None or frame.size == 0:
            return detections

        if not self.is_loaded or self.model is None:
            # Standby mode: return empty list
            return detections

        try:
            frame_height, frame_width = frame.shape[:2]
            results = self.model.predict(
                source=frame,
                conf=self.conf_threshold,
                verbose=False
            )
            if not results or len(results) == 0:
                return detections

            boxes = results[0].boxes
            names = results[0].names

            if boxes is not None:
                for box in boxes:
                    conf = float(box.conf[0].item())
                    if conf < self.conf_threshold:
                        continue
                    cls_id = int(box.cls[0].item())
                    cls_name = str(names.get(cls_id, f"class_{cls_id}")).lower()

                    # Filter or normalize weapon classes
                    if cls_name in ("0", "knife") or "knife" in cls_name:
                        canonical_class = "knife"
                    elif cls_name in ("1", "pistol", "gun") or "pistol" in cls_name or "gun" in cls_name:
                        canonical_class = "pistol"
                    else:
                        canonical_class = cls_name

                    x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]
                    # Full-height, edge-spanning detections are common false positives
                    # from curtains, cables, and furniture in webcam scenes.
                    if self._is_implausible_box(
                        [x1, y1, x2, y2],
                        frame_width=frame_width,
                        frame_height=frame_height,
                    ):
                        logger.debug("Rejected implausible weapon box: %s", [x1, y1, x2, y2])
                        continue
                    detections.append({
                        "class": canonical_class,
                        "confidence": round(conf, 4),
                        "bbox": [x1, y1, x2, y2]
                    })
        except Exception as e:
            logger.error(f"Error during weapon detection: {e}")

        return detections


# Singleton instance
weapon_detector = WeaponDetector()

if __name__ == "__main__":
    import cv2
    logging.basicConfig(level=logging.INFO)
    print("Testing WeaponDetector...")
    test_img = np.zeros((480, 640, 3), dtype=np.uint8)
    res = weapon_detector.detect(test_img)
    print(f"Loaded: {weapon_detector.is_loaded}, Path: {weapon_detector.active_path}, Test result: {res}")
