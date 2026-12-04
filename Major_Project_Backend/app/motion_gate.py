import cv2
import numpy as np
from typing import Dict, Tuple

class MotionGate:
    """
    OpenCV MOG2 background subtractor motion gate.
    Maintains independent MOG2 models per camera ID to filter out static scenes
    and skip expensive neural model inference when no significant motion is present.
    """
    def __init__(self, history: int = 200, var_threshold: float = 25.0, min_motion_area: float = 600.0):
        self.history = history
        self.var_threshold = var_threshold
        self.min_motion_area = min_motion_area
        self._subtractors: Dict[str, cv2.BackgroundSubtractorMOG2] = {}

    def _get_subtractor(self, camera_id: str) -> cv2.BackgroundSubtractorMOG2:
        if camera_id not in self._subtractors:
            self._subtractors[camera_id] = cv2.createBackgroundSubtractorMOG2(
                history=self.history,
                varThreshold=self.var_threshold,
                detectShadows=False
            )
        return self._subtractors[camera_id]

    def check_motion(self, frame: np.ndarray, camera_id: str = "default") -> Tuple[bool, float, np.ndarray]:
        """
        Evaluate whether the incoming frame exhibits significant motion.

        Returns:
            (has_motion: bool, motion_score: float, foreground_mask: np.ndarray)
        """
        if frame is None or frame.size == 0:
            return False, 0.0, np.zeros((1, 1), dtype=np.uint8)

        # Scale down for very fast motion evaluation if large frame
        h, w = frame.shape[:2]
        small_frame = frame
        scale = 1.0
        if w > 640:
            scale = 640.0 / w
            small_frame = cv2.resize(frame, (int(w * scale), int(h * scale)))

        subtractor = self._get_subtractor(camera_id)
        fg_mask = subtractor.apply(small_frame)

        # Remove small noise using opening morphology
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
        cleaned_mask = cv2.morphologyEx(fg_mask, cv2.MORPH_OPEN, kernel)

        # Count active moving pixels
        motion_pixel_count = float(cv2.countNonZero(cleaned_mask))
        scaled_min_area = self.min_motion_area * (scale ** 2)

        has_motion = motion_pixel_count >= scaled_min_area
        return has_motion, motion_pixel_count, cleaned_mask

    def reset_camera(self, camera_id: str):
        """Reset background model for a specific camera if lighting shifts abruptly."""
        if camera_id in self._subtractors:
            del self._subtractors[camera_id]

# Global motion gate singleton instance
motion_gate = MotionGate()
