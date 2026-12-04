import logging
import collections
from pathlib import Path
from typing import Dict, Any, List, Optional
import numpy as np
import torch
import torch.nn as nn

logger = logging.getLogger("app.models.behavior")

NUM_FRAMES = 16
NUM_LANDMARKS = 33
FEATURES_PER_LM = 4
FEATURE_DIM = NUM_LANDMARKS * FEATURES_PER_LM  # 132
HIDDEN_SIZE = 128
NUM_LAYERS = 2
DROPOUT = 0.3

class ViolenceLSTM(nn.Module):
    """LSTM model matching Behaviour Detection Model architecture."""
    def __init__(self, input_size: int = FEATURE_DIM, hidden_size: int = HIDDEN_SIZE, num_layers: int = NUM_LAYERS, dropout: float = DROPOUT):
        super().__init__()
        self.lstm = nn.LSTM(
            input_size=input_size,
            hidden_size=hidden_size,
            num_layers=num_layers,
            batch_first=True,
            dropout=dropout if num_layers > 1 else 0.0,
        )
        self.drop = nn.Dropout(dropout)
        self.fc = nn.Linear(hidden_size, 1)
        self.sigmoid = nn.Sigmoid()

    def forward(self, x):
        out, _ = self.lstm(x)
        out = out[:, -1, :]
        out = self.drop(out)
        out = self.fc(out)
        out = self.sigmoid(out)
        return out.squeeze(1)


class BehaviorDetector:
    """
    Abnormal Behavior / Violence Detection Inference Module.
    Takes 16 frames or pre-extracted sequence features and performs violence classification.
    """
    def __init__(self, model_path: Optional[Path] = None, conf_threshold: Optional[float] = None):
        from app.config import settings
        self.model_path = Path(model_path or settings.BEHAVIOR_MODEL_PATH)
        self.conf_threshold = conf_threshold if conf_threshold is not None else settings.BEHAVIOR_CONFIDENCE_THRESHOLD
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.model = None
        self.is_loaded = False
        self.pose_tracker = None
        self._init_pose()
        self.load_model()

    def _init_pose(self):
        self.pose_tracker = None
        self.landmarker = None

        # 1. Try modern MediaPipe Tasks PoseLandmarker (MediaPipe 0.10+ / 1.0+)
        try:
            from mediapipe.tasks import python as mp_python
            from mediapipe.tasks.python import vision
            from app.config import settings

            task_path = settings.DATA_DIR / "pose_landmarker_lite.task"
            if not task_path.exists():
                import urllib.request
                url = "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/latest/pose_landmarker_lite.task"
                urllib.request.urlretrieve(url, str(task_path))

            base_options = mp_python.BaseOptions(model_asset_path=str(task_path))
            options = vision.PoseLandmarkerOptions(base_options=base_options, output_segmentation_masks=False)
            self.landmarker = vision.PoseLandmarker.create_from_options(options)
            logger.info("Initialized MediaPipe Tasks PoseLandmarker successfully.")
            return
        except Exception as e:
            logger.debug(f"MediaPipe Tasks PoseLandmarker init notice: {e}")

        # 2. Try legacy mp.solutions.pose (MediaPipe < 0.10)
        try:
            import mediapipe as mp
            if hasattr(mp, "solutions") and hasattr(mp.solutions, "pose"):
                self.mp_pose = mp.solutions.pose
                self.pose_tracker = self.mp_pose.Pose(
                    static_image_mode=False,
                    model_complexity=1,
                    enable_segmentation=False,
                    smooth_landmarks=True,
                )
                logger.info("Initialized legacy MediaPipe Solutions Pose tracker successfully.")
                return
        except Exception as e:
            logger.debug(f"MediaPipe legacy Pose init notice: {e}")

        logger.warning("No MediaPipe pose extractor available. Behavior detector will use motion-variance fallback.")

    def load_model(self):
        from app.config import PROJECT_ROOT
        candidates = [
            self.model_path,
            self.model_path.parent / "violence_lstm.pt",
            PROJECT_ROOT / "Models" / "Behavioural-model" / "violence_lstm.pt",
            PROJECT_ROOT / "Models" / "Behaviour Detection Model" / "violence_lstm.pt",
            self.model_path.parent / "violence_gru.pt",
            self.model_path.parent / "model.pt",
        ]
        found_path = None
        for candidate in candidates:
            if candidate.exists():
                found_path = candidate
                break

        if not found_path:
            logger.warning(
                f"[CHECKPOINT MISSING] Behavior detection checkpoint not found at: {self.model_path}. "
                f"Operating with heuristic motion-energy pose estimator fallback."
            )
            self.model = ViolenceLSTM().to(self.device)
            self.model.eval()
            self.is_loaded = False
            return

        try:
            self.model = ViolenceLSTM().to(self.device)
            self.model.load_state_dict(torch.load(str(found_path), map_location=self.device))
            self.model.eval()
            self.is_loaded = True
            logger.info(f"Loaded behavior detection model from {found_path}")
        except Exception as e:
            logger.error(f"Failed to load behavior checkpoint {found_path}: {e}")
            self.model = ViolenceLSTM().to(self.device)
            self.model.eval()
            self.is_loaded = False

    def extract_frame_pose(self, frame: np.ndarray) -> np.ndarray:
        """Extract 132-dim pose feature vector from a single frame."""
        feature = np.zeros(FEATURE_DIM, dtype=np.float32)
        if frame is None or frame.size == 0:
            return feature

        # Modern PoseLandmarker
        if self.landmarker is not None:
            try:
                import cv2
                import mediapipe as mp
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                res = self.landmarker.detect(mp_img)
                if res.pose_landmarks and len(res.pose_landmarks) > 0:
                    row = []
                    for lm in res.pose_landmarks[0]:
                        row.extend([lm.x, lm.y, lm.z, getattr(lm, "visibility", 1.0)])
                    if len(row) == FEATURE_DIM:
                        return np.array(row, dtype=np.float32)
            except Exception as e:
                logger.debug(f"PoseLandmarker extraction error: {e}")
            return feature

        # Legacy PoseTracker
        if self.pose_tracker is not None:
            try:
                import cv2
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                result = self.pose_tracker.process(rgb)
                if result.pose_landmarks:
                    row = []
                    for lm in result.pose_landmarks.landmark:
                        row.extend([lm.x, lm.y, lm.z, lm.visibility])
                    if len(row) == FEATURE_DIM:
                        return np.array(row, dtype=np.float32)
            except Exception as e:
                logger.debug(f"Legacy pose extraction error: {e}")

        return feature

    def detect_video(self, video_path: str, num_samples: int = 16) -> Dict[str, Any]:
        """
        Extract 16 evenly spaced frames across the video and run violence detection.
        Matches the training feature extraction pipeline from violence_model.py.
        """
        import cv2
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            return {"label": "NonViolence", "confidence": 0.0, "raw_prob": 0.0}

        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        sampled_frames = []

        if total <= 0:
            frames = []
            while True:
                ret, frame = cap.read()
                if not ret:
                    break
                frames.append(frame)
            cap.release()
            if not frames:
                return {"label": "NonViolence", "confidence": 0.0, "raw_prob": 0.0}
            indices = np.linspace(0, len(frames) - 1, num_samples, dtype=int)
            sampled_frames = [frames[i] for i in indices]
        else:
            indices = np.linspace(0, total - 1, num_samples, dtype=int)
            for idx in indices:
                cap.set(cv2.CAP_PROP_POS_FRAMES, int(idx))
                ret, frame = cap.read()
                if ret and frame is not None:
                    sampled_frames.append(frame)
            cap.release()

        return self.detect(sampled_frames)

    def detect(self, frame_sequence: List[np.ndarray]) -> Dict[str, Any]:
        """
        Detect violent/abnormal behavior across a 16-frame sequence.

        Parameters:
            frame_sequence: List of 16 BGR frames or list of 16 (132,) pose vectors

        Returns:
            {"label": "Violence" | "NonViolence", "confidence": float, "raw_prob": float}
        """
        if not frame_sequence or len(frame_sequence) == 0:
            return {"label": "NonViolence", "confidence": 0.0, "raw_prob": 0.0}

        # Check if input is already feature vectors or images
        first_item = frame_sequence[0]
        if isinstance(first_item, np.ndarray) and first_item.ndim == 1 and first_item.shape[0] == FEATURE_DIM:
            # Already feature vectors
            features = np.array(frame_sequence[:NUM_FRAMES], dtype=np.float32)
        else:
            # Extract features from frames
            features_list = [self.extract_frame_pose(f) for f in frame_sequence[:NUM_FRAMES]]
            # Pad if fewer than 16 frames
            while len(features_list) < NUM_FRAMES:
                features_list.append(np.zeros(FEATURE_DIM, dtype=np.float32))
            features = np.array(features_list, dtype=np.float32)

        # Reshape to (1, 16, 132)
        tensor_x = torch.from_numpy(features).unsqueeze(0).to(self.device)

        if self.is_loaded and self.model is not None:
            with torch.no_grad():
                prob = self.model(tensor_x).item()
        else:
            # Heuristic calculation based on pose motion variance between frames
            diffs = np.linalg.norm(features[1:] - features[:-1], axis=1)
            mean_motion = float(np.mean(diffs)) if len(diffs) > 0 else 0.0
            # Normalize to [0, 1] range: high sudden limb acceleration -> higher prob
            prob = float(min(1.0, max(0.05, mean_motion * 1.5)))

        is_violent = prob >= self.conf_threshold
        label = "Violence" if is_violent else "NonViolence"
        confidence = prob if is_violent else (1.0 - prob)

        return {
            "label": label,
            "confidence": round(float(confidence), 4),
            "raw_prob": round(float(prob), 4),
        }


class CameraSequenceManager:
    """
    Maintains rolling 16-frame buffers per camera stream to feed the behavior detector.
    """
    def __init__(self, detector: BehaviorDetector):
        self.detector = detector
        self.buffers: Dict[str, collections.deque] = {}

    def push_frame(self, camera_id: str, frame: np.ndarray) -> Optional[Dict[str, Any]]:
        """
        Pushes a frame to camera's rolling buffer.
        Extracts pose vector immediately to save memory.
        If buffer has 16 frames, returns behavior detection output.
        """
        if camera_id not in self.buffers:
            self.buffers[camera_id] = collections.deque(maxlen=NUM_FRAMES)

        pose_vec = self.detector.extract_frame_pose(frame)
        self.buffers[camera_id].append(pose_vec)

        if len(self.buffers[camera_id]) >= NUM_FRAMES:
            return self.detector.detect(list(self.buffers[camera_id]))
        return None

    def reset_camera(self, camera_id: str):
        if camera_id in self.buffers:
            self.buffers[camera_id].clear()


behavior_detector = BehaviorDetector()
camera_sequence_manager = CameraSequenceManager(behavior_detector)

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("Testing BehaviorDetector...")
    dummy_seq = [np.zeros((100, 100, 3), dtype=np.uint8) for _ in range(16)]
    res = behavior_detector.detect(dummy_seq)
    print(f"Loaded: {behavior_detector.is_loaded}, Result: {res}")
