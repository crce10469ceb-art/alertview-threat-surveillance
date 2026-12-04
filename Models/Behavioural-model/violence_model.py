"""
violence_model.py
=================
Violence detection from short video clips using MediaPipe Pose features
fed into an LSTM or GRU classifier.

Usage
-----
Train:
    python violence_model.py --mode train [--model lstm|gru] [--data_dir "Real Life Violence Dataset"]

Predict:
    python violence_model.py --mode predict --video path/to/clip.mp4 [--model lstm|gru]

Requirements
------------
    pip install torch mediapipe opencv-python numpy scikit-learn
"""

import argparse
import collections
import os
import sys
import glob
import time
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import Dataset, DataLoader
from sklearn.model_selection import train_test_split
from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    confusion_matrix,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
NUM_FRAMES      = 16          # evenly-spaced frames sampled per clip
NUM_LANDMARKS   = 33          # MediaPipe Pose landmarks
FEATURES_PER_LM = 4           # x, y, z, visibility
FEATURE_DIM     = NUM_LANDMARKS * FEATURES_PER_LM  # 132

HIDDEN_SIZE     = 128
NUM_LAYERS      = 2
DROPOUT         = 0.3

BATCH_SIZE      = 16
LR              = 1e-3
MAX_EPOCHS      = 50
PATIENCE        = 7           # early-stopping patience (val loss)

CACHE_DIR       = Path("cache")

# ---------------------------------------------------------------------------
# 1. Feature Extraction
# ---------------------------------------------------------------------------

def _sample_frames(cap: cv2.VideoCapture, n: int) -> list:
    """Return n evenly-spaced BGR frames from an open VideoCapture."""
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if total <= 0:
        # Fallback: read all frames then subsample
        frames = []
        while True:
            ret, frame = cap.read()
            if not ret:
                break
            frames.append(frame)
        if not frames:
            return []
        indices = np.linspace(0, len(frames) - 1, n, dtype=int)
        return [frames[i] for i in indices]

    indices = np.linspace(0, total - 1, n, dtype=int)
    frames = []
    for idx in indices:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(idx))
        ret, frame = cap.read()
        frames.append(frame if ret else None)
    return frames


def extract_pose_features(video_path: str) -> np.ndarray:
    """
    Extract pose landmarks for NUM_FRAMES evenly-spaced frames.

    Returns
    -------
    np.ndarray of shape (NUM_FRAMES, FEATURE_DIM)
        Each row is 33 * 4 = 132 values (x, y, z, visibility).
        Zero-vector when no person is detected in a frame.
    """
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise IOError(f"Cannot open video: {video_path}")

    frames = _sample_frames(cap, NUM_FRAMES)
    cap.release()

    pose = mp.solutions.pose.Pose(
        static_image_mode=True,
        model_complexity=1,
        enable_segmentation=False,
    )

    sequence = np.zeros((NUM_FRAMES, FEATURE_DIM), dtype=np.float32)
    for t, frame in enumerate(frames):
        if frame is None:
            continue
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        result = pose.process(rgb)
        if result.pose_landmarks:
            lm = result.pose_landmarks.landmark
            row = []
            for l in lm:
                row.extend([l.x, l.y, l.z, l.visibility])
            sequence[t] = np.array(row, dtype=np.float32)

    pose.close()
    return sequence  # (16, 132)


def get_or_cache_features(video_path: str, cache_dir: Path) -> np.ndarray:
    """Load cached .npy if available, otherwise extract and cache."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    # Build a cache filename from the video's relative path
    safe_name = video_path.replace("\\", "_").replace("/", "_").replace(":", "") + ".npy"
    cache_path = cache_dir / safe_name

    if cache_path.exists():
        return np.load(str(cache_path))

    features = extract_pose_features(video_path)
    np.save(str(cache_path), features)
    return features


# ---------------------------------------------------------------------------
# 2. Dataset
# ---------------------------------------------------------------------------

class ViolenceDataset(Dataset):
    """
    Loads pre-extracted feature sequences and corresponding binary labels.

    Parameters
    ----------
    features : np.ndarray  shape (N, 16, 132)
    labels   : np.ndarray  shape (N,)  int {0, 1}
    """

    def __init__(self, features: np.ndarray, labels: np.ndarray):
        self.X = torch.from_numpy(features).float()   # (N, 16, 132)
        self.y = torch.from_numpy(labels).float()     # (N,)

    def __len__(self):
        return len(self.y)

    def __getitem__(self, idx):
        return self.X[idx], self.y[idx]


# ---------------------------------------------------------------------------
# 3. Model Definitions
# ---------------------------------------------------------------------------

class ViolenceLSTM(nn.Module):
    """
    2-layer LSTM classifier for violence detection.

    Input  : (batch, seq_len=16, input_size=132)
    Output : (batch,) -- probability in [0, 1]
    """

    def __init__(
        self,
        input_size:  int = FEATURE_DIM,
        hidden_size: int = HIDDEN_SIZE,
        num_layers:  int = NUM_LAYERS,
        dropout:     float = DROPOUT,
    ):
        super().__init__()
        self.lstm = nn.LSTM(
            input_size=input_size,
            hidden_size=hidden_size,
            num_layers=num_layers,
            batch_first=True,
            dropout=dropout if num_layers > 1 else 0.0,
        )
        self.drop    = nn.Dropout(dropout)
        self.fc      = nn.Linear(hidden_size, 1)
        self.sigmoid = nn.Sigmoid()

    def forward(self, x):
        # x: (B, 16, 132)
        out, _ = self.lstm(x)       # (B, 16, hidden_size)
        out = out[:, -1, :]         # last time-step: (B, hidden_size)
        out = self.drop(out)
        out = self.fc(out)          # (B, 1)
        out = self.sigmoid(out)
        return out.squeeze(1)       # (B,)


class ViolenceGRU(nn.Module):
    """
    2-layer GRU classifier for violence detection.

    Input  : (batch, seq_len=16, input_size=132)
    Output : (batch,) -- probability in [0, 1]
    """

    def __init__(
        self,
        input_size:  int = FEATURE_DIM,
        hidden_size: int = HIDDEN_SIZE,
        num_layers:  int = NUM_LAYERS,
        dropout:     float = DROPOUT,
    ):
        super().__init__()
        self.gru = nn.GRU(
            input_size=input_size,
            hidden_size=hidden_size,
            num_layers=num_layers,
            batch_first=True,
            dropout=dropout if num_layers > 1 else 0.0,
        )
        self.drop    = nn.Dropout(dropout)
        self.fc      = nn.Linear(hidden_size, 1)
        self.sigmoid = nn.Sigmoid()

    def forward(self, x):
        out, _ = self.gru(x)        # (B, 16, hidden_size)
        out = out[:, -1, :]         # last time-step: (B, hidden_size)
        out = self.drop(out)
        out = self.fc(out)          # (B, 1)
        out = self.sigmoid(out)
        return out.squeeze(1)       # (B,)


def build_model(model_type: str) -> nn.Module:
    if model_type == "lstm":
        return ViolenceLSTM()
    elif model_type == "gru":
        return ViolenceGRU()
    else:
        raise ValueError(f"Unknown model type: {model_type!r}. Choose 'lstm' or 'gru'.")


# ---------------------------------------------------------------------------
# 4. Data Loading helpers
# ---------------------------------------------------------------------------

def collect_video_paths(data_dir: str):
    """
    Scan data_dir for Violence/ and NonViolence/ sub-folders.

    Returns
    -------
    (paths, labels) where label 1 = Violence, 0 = NonViolence
    """
    violence_dir    = os.path.join(data_dir, "Violence")
    nonviolence_dir = os.path.join(data_dir, "NonViolence")

    paths, labels = [], []
    for pattern in ["*.mp4", "*.avi", "*.mov", "*.mkv"]:
        for p in glob.glob(os.path.join(violence_dir, pattern)):
            paths.append(p)
            labels.append(1)
        for p in glob.glob(os.path.join(nonviolence_dir, pattern)):
            paths.append(p)
            labels.append(0)

    if not paths:
        raise FileNotFoundError(
            f"No video files found under '{data_dir}/Violence/' or '{data_dir}/NonViolence/'."
        )
    return paths, labels


def load_all_features(paths: list, labels: list, cache_dir: Path):
    """Extract / load cached features for every video."""
    X, y = [], []
    total = len(paths)
    for i, (p, lbl) in enumerate(zip(paths, labels), 1):
        print(f"\r  [{i:>4}/{total}] {os.path.basename(p):<40}", end="", flush=True)
        try:
            feat = get_or_cache_features(p, cache_dir)
            X.append(feat)
            y.append(lbl)
        except Exception as exc:
            print(f"\n  [WARN] Skipping {p}: {exc}")

    print()  # newline after progress
    return np.array(X, dtype=np.float32), np.array(y, dtype=np.int64)


# ---------------------------------------------------------------------------
# 5. Training
# ---------------------------------------------------------------------------

def train_model(args):
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"[INFO] Device: {device}")
    print(f"[INFO] Model : {args.model.upper()}")
    print(f"[INFO] Data  : {args.data_dir}")

    # ---- collect paths ----
    paths, labels = collect_video_paths(args.data_dir)
    print(f"[INFO] Found {len(paths)} videos  "
          f"(Violence={sum(labels)}, NonViolence={len(labels)-sum(labels)})")

    # ---- extract / load cached features ----
    print("[INFO] Extracting pose features (cached runs are fast) ...")
    X, y = load_all_features(paths, labels, CACHE_DIR)
    print(f"[INFO] Feature array shape: {X.shape}")

    # ---- stratified split 80 / 10 / 10 ----
    idx = np.arange(len(y))
    idx_tr, idx_tmp, y_tr, y_tmp = train_test_split(
        idx, y, test_size=0.20, stratify=y, random_state=42
    )
    idx_val, idx_te, y_val, y_te = train_test_split(
        idx_tmp, y_tmp, test_size=0.50, stratify=y_tmp, random_state=42
    )

    train_ds = ViolenceDataset(X[idx_tr], y[idx_tr])
    val_ds   = ViolenceDataset(X[idx_val], y[idx_val])
    test_ds  = ViolenceDataset(X[idx_te],  y[idx_te])

    train_dl = DataLoader(train_ds, batch_size=BATCH_SIZE, shuffle=True,  num_workers=0)
    val_dl   = DataLoader(val_ds,   batch_size=BATCH_SIZE, shuffle=False, num_workers=0)
    test_dl  = DataLoader(test_ds,  batch_size=BATCH_SIZE, shuffle=False, num_workers=0)

    print(f"[INFO] Split -> Train={len(train_ds)}, Val={len(val_ds)}, Test={len(test_ds)}")

    # ---- model / optimiser / loss ----
    model     = build_model(args.model).to(device)
    criterion = nn.BCELoss()
    optimiser = torch.optim.Adam(model.parameters(), lr=LR)
    ckpt_path = f"violence_{args.model}.pt"

    # ---- training loop ----
    best_val_loss = float("inf")
    patience_ctr  = 0

    print(f"\n{'Epoch':>6} {'TrainLoss':>10} {'ValLoss':>9} {'ValAcc':>8}")
    print("-" * 40)

    for epoch in range(1, MAX_EPOCHS + 1):
        # --- train ---
        model.train()
        running_loss = 0.0
        for Xb, yb in train_dl:
            Xb, yb = Xb.to(device), yb.to(device)
            optimiser.zero_grad()
            preds = model(Xb)
            loss  = criterion(preds, yb)
            loss.backward()
            optimiser.step()
            running_loss += loss.item() * len(yb)
        train_loss = running_loss / len(train_ds)

        # --- validate ---
        model.eval()
        val_loss, val_correct = 0.0, 0
        with torch.no_grad():
            for Xb, yb in val_dl:
                Xb, yb = Xb.to(device), yb.to(device)
                preds  = model(Xb)
                loss   = criterion(preds, yb)
                val_loss    += loss.item() * len(yb)
                val_correct += ((preds >= 0.5).float() == yb).sum().item()
        val_loss /= len(val_ds)
        val_acc   = val_correct / len(val_ds)

        print(f"{epoch:>6}  {train_loss:>9.4f}  {val_loss:>8.4f}  {val_acc:>7.4f}")

        # --- early stopping ---
        if val_loss < best_val_loss:
            best_val_loss = val_loss
            patience_ctr  = 0
            torch.save(model.state_dict(), ckpt_path)
            print(f"         [SAVED] checkpoint -> {ckpt_path}")
        else:
            patience_ctr += 1
            if patience_ctr >= PATIENCE:
                print(f"\n[INFO] Early stopping at epoch {epoch} (patience={PATIENCE})")
                break

    # ---- evaluation on test set ----
    print("\n[INFO] Loading best checkpoint for test evaluation ...")
    model.load_state_dict(torch.load(ckpt_path, map_location=device))
    model.eval()

    all_preds, all_labels = [], []
    with torch.no_grad():
        for Xb, yb in test_dl:
            Xb = Xb.to(device)
            p  = model(Xb)
            all_preds.extend((p >= 0.5).cpu().numpy().tolist())
            all_labels.extend(yb.numpy().tolist())

    acc  = accuracy_score(all_labels,  all_preds)
    prec = precision_score(all_labels, all_preds, zero_division=0)
    rec  = recall_score(all_labels,    all_preds, zero_division=0)
    f1   = f1_score(all_labels,        all_preds, zero_division=0)
    cm   = confusion_matrix(all_labels, all_preds)

    result_lines = [
        "=" * 50,
        f"Model          : {args.model.upper()}",
        f"Checkpoint     : {ckpt_path}",
        f"Test Accuracy  : {acc:.4f}",
        f"Precision      : {prec:.4f}",
        f"Recall         : {rec:.4f}",
        f"F1 Score       : {f1:.4f}",
        "",
        "Confusion Matrix (rows=Actual, cols=Predicted):",
        "            NonViolence  Violence",
        f"NonViolence  {cm[0][0]:>11}  {cm[0][1]:>8}",
        f"Violence     {cm[1][0]:>11}  {cm[1][1]:>8}",
        "=" * 50,
    ]

    report = "\n".join(result_lines)
    print("\n" + report)

    with open("results.txt", "w") as f:
        f.write(report + "\n")
    print("\n[INFO] Results saved to results.txt")


# ---------------------------------------------------------------------------
# 6. Inference
# ---------------------------------------------------------------------------

def predict_video(args):
    if not args.video:
        print("[ERROR] --video is required for predict mode.", file=sys.stderr)
        sys.exit(1)
    if not os.path.exists(args.video):
        print(f"[ERROR] Video not found: {args.video}", file=sys.stderr)
        sys.exit(1)

    ckpt_path = f"violence_{args.model}.pt"
    if not os.path.exists(ckpt_path):
        print(
            f"[ERROR] Checkpoint '{ckpt_path}' not found. "
            f"Run with --mode train first.",
            file=sys.stderr,
        )
        sys.exit(1)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    # --- extract features ---
    print(f"[INFO] Extracting pose features from: {args.video}")
    features = get_or_cache_features(args.video, CACHE_DIR)  # (16, 132)
    X = torch.from_numpy(features).float().unsqueeze(0).to(device)  # (1, 16, 132)

    # --- load model ---
    model = build_model(args.model).to(device)
    model.load_state_dict(torch.load(ckpt_path, map_location=device))
    model.eval()

    with torch.no_grad():
        prob = model(X).item()          # scalar in [0, 1]

    label      = "Violence"    if prob >= 0.5 else "NonViolence"
    confidence = prob          if prob >= 0.5 else 1.0 - prob

    print(f"\n{'='*40}")
    print(f"  Video      : {args.video}")
    print(f"  Label      : {label}")
    print(f"  Confidence : {confidence:.4f}  (raw score: {prob:.4f})")
    print(f"{'='*40}\n")

    return label, confidence


# ---------------------------------------------------------------------------
# 6b. Webcam (live sliding-window inference)
# ---------------------------------------------------------------------------

def _load_model_from_checkpoint(model_type: str, device: torch.device) -> nn.Module:
    """Helper: build model, load checkpoint, set eval mode."""
    ckpt_path = f"violence_{model_type}.pt"
    if not os.path.exists(ckpt_path):
        print(
            f"[ERROR] Checkpoint '{ckpt_path}' not found. "
            f"Run with --mode train first.",
            file=sys.stderr,
        )
        sys.exit(1)
    model = build_model(model_type).to(device)
    model.load_state_dict(torch.load(ckpt_path, map_location=device))
    model.eval()
    return model


def run_webcam(args):
    """
    Open the default webcam (index 0) and run sliding-window violence
    detection on a rolling buffer of 16 pose-feature vectors.

    Overlay colour-coded label + confidence on every frame.
    Press 'q' to quit.
    """
    threshold = args.threshold
    device    = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"[INFO] Device    : {device}")
    print(f"[INFO] Model     : {args.model.upper()}")
    print(f"[INFO] Threshold : {threshold}")

    # -- load model once --
    model = _load_model_from_checkpoint(args.model, device)

    # -- MediaPipe Pose (streaming mode) --
    pose = mp.solutions.pose.Pose(
        static_image_mode=False,   # tracking mode for video stream
        model_complexity=1,
        enable_segmentation=False,
        smooth_landmarks=True,
    )

    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("[ERROR] Cannot open webcam (index 0).", file=sys.stderr)
        sys.exit(1)

    # Rolling buffer of 132-feature vectors
    buffer: collections.deque = collections.deque(maxlen=NUM_FRAMES)

    # Display state (carries over between frames so the label doesn't flicker)
    label      = "Warming up..."
    confidence = 0.0
    color      = (180, 180, 180)  # grey until buffer is full

    print("[INFO] Webcam running. Press 'q' to quit.")

    while True:
        ret, frame = cap.read()
        if not ret:
            print("[WARN] Failed to grab frame, retrying...")
            continue

        # ---- pose extraction on current frame ----
        rgb    = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        result = pose.process(rgb)

        if result.pose_landmarks:
            lm  = result.pose_landmarks.landmark
            vec = []
            for l in lm:
                vec.extend([l.x, l.y, l.z, l.visibility])
            feat = np.array(vec, dtype=np.float32)  # (132,)
        else:
            feat = np.zeros(FEATURE_DIM, dtype=np.float32)

        buffer.append(feat)

        # ---- inference once buffer is full ----
        if len(buffer) == NUM_FRAMES:
            seq = np.stack(buffer, axis=0)           # (16, 132)
            X   = torch.from_numpy(seq).float().unsqueeze(0).to(device)  # (1,16,132)

            with torch.no_grad():
                prob = model(X).item()               # scalar [0, 1]

            if prob >= threshold:
                label      = "Violence Detected"
                confidence = prob
                color      = (0, 0, 220)             # red (BGR)
            else:
                label      = "Normal"
                confidence = 1.0 - prob
                color      = (0, 200, 50)            # green (BGR)

        # ---- overlay ----
        # Semi-transparent dark banner at the top
        overlay = frame.copy()
        cv2.rectangle(overlay, (0, 0), (400, 70), (20, 20, 20), -1)
        cv2.addWeighted(overlay, 0.55, frame, 0.45, 0, frame)

        cv2.putText(
            frame, label,
            (12, 32),
            cv2.FONT_HERSHEY_DUPLEX, 0.9, color, 2, cv2.LINE_AA,
        )
        conf_text = f"Confidence: {confidence:.2%}  [thr={threshold:.2f}]"
        cv2.putText(
            frame, conf_text,
            (12, 58),
            cv2.FONT_HERSHEY_SIMPLEX, 0.52, (220, 220, 220), 1, cv2.LINE_AA,
        )

        # Optional: draw skeleton
        if result.pose_landmarks:
            mp.solutions.drawing_utils.draw_landmarks(
                frame,
                result.pose_landmarks,
                mp.solutions.pose.POSE_CONNECTIONS,
                landmark_drawing_spec=mp.solutions.drawing_utils.DrawingSpec(
                    color=(255, 200, 0), thickness=2, circle_radius=2
                ),
                connection_drawing_spec=mp.solutions.drawing_utils.DrawingSpec(
                    color=(200, 200, 200), thickness=1
                ),
            )

        cv2.imshow("Violence Detection (press q to quit)", frame)

        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

    cap.release()
    pose.close()
    cv2.destroyAllWindows()
    print("[INFO] Webcam session ended.")


# ---------------------------------------------------------------------------
# 7. CLI Entry Point
# ---------------------------------------------------------------------------

def parse_args():
    parser = argparse.ArgumentParser(
        description="Violence detection from video clips using Pose + LSTM/GRU.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--mode",
        choices=["train", "predict", "webcam"],
        required=True,
        help="'train' to train the model, 'predict' for single-clip inference, "
             "'webcam' for live sliding-window detection.",
    )
    parser.add_argument(
        "--model",
        choices=["lstm", "gru"],
        default="lstm",
        help="Model architecture to use.",
    )
    parser.add_argument(
        "--video",
        type=str,
        default=None,
        help="Path to the video clip (required for --mode predict).",
    )
    parser.add_argument(
        "--data_dir",
        type=str,
        default="Real Life Violence Dataset",
        help="Root directory containing Violence/ and NonViolence/ sub-folders.",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=0.5,
        help="Decision threshold for Violence label (predict and webcam modes).",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()

    if args.mode == "train":
        train_model(args)
    elif args.mode == "predict":
        predict_video(args)
    elif args.mode == "webcam":
        run_webcam(args)
