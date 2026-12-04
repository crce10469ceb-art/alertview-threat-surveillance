"""
webcam_detect.py  --  Real-time knife/pistol detection from webcam
                       Uses a trained YOLOv8 model produced by train_and_validate.py

Usage
-----
  python webcam_detect.py                            # defaults
  python webcam_detect.py --conf 0.5                # higher threshold
  python webcam_detect.py --model path/to/best.pt   # custom weights
  python webcam_detect.py --camera 1                # secondary webcam

Press  q  to quit cleanly.
"""

import argparse
import time
from pathlib import Path

import cv2
import numpy as np

# ── default weights path (matches train_and_validate.py save location) ─────────
DEFAULT_MODEL = str(
    Path(__file__).parent / "runs" / "train" / "weapon_v1" / "weights" / "best.pt"
)

# ── class config ────────────────────────────────────────────────────────────────
CLASS_NAMES  = ["knife", "pistol"]
# BGR colours  (green=knife, red=pistol)
CLASS_COLORS = {
    0: (0,  200,   0),   # knife  -- vivid green
    1: (0,   30, 220),   # pistol -- vivid red (BGR)
}
DEFAULT_COLOR = (180, 180, 180)   # fallback for unknown class ids

ALERT_COLOR  = (0,   30, 220)    # red banner (BGR)
ALERT_BG     = (0,    0,   0)    # opaque black fill behind alert text
FPS_COLOR    = (220, 220,   0)   # cyan-ish for FPS

FONT         = cv2.FONT_HERSHEY_SIMPLEX
BOX_THICK    = 2
LABEL_SCALE  = 0.55
LABEL_THICK  = 1
ALERT_SCALE  = 0.75
ALERT_THICK  = 2
FPS_SCALE    = 0.50
FPS_THICK    = 1

BANNER_H     = 38   # pixels tall for the alert strip


# ── CLI args ────────────────────────────────────────────────────────────────────

def parse_args():
    p = argparse.ArgumentParser(
        description="Real-time weapon detection from webcam using a trained YOLOv8 model."
    )
    p.add_argument(
        "--model",
        type=str,
        default=DEFAULT_MODEL,
        help=f"Path to YOLOv8 best.pt weights  (default: {DEFAULT_MODEL})",
    )
    p.add_argument(
        "--conf",
        type=float,
        default=0.4,
        help="Confidence threshold for detections  (default: 0.4)",
    )
    p.add_argument(
        "--camera",
        type=int,
        default=0,
        help="Webcam device index  (default: 0)",
    )
    p.add_argument(
        "--source",
        type=str,
        default=None,
        help="Video file path or camera index; overrides --camera",
    )
    return p.parse_args()


# ── drawing helpers ──────────────────────────────────────────────────────────────

def draw_box(frame, x1, y1, x2, y2, cls_id, conf):
    """Draw a single bounding box with class name and confidence label."""
    color     = CLASS_COLORS.get(cls_id, DEFAULT_COLOR)
    cls_label = CLASS_NAMES[cls_id] if cls_id < len(CLASS_NAMES) else str(cls_id)
    text      = f"{cls_label} {conf:.2f}"

    # box
    cv2.rectangle(frame, (x1, y1), (x2, y2), color, BOX_THICK)

    # label background
    (tw, th), baseline = cv2.getTextSize(text, FONT, LABEL_SCALE, LABEL_THICK)
    label_y1 = max(y1 - th - baseline - 4, 0)
    label_y2 = label_y1 + th + baseline + 4
    cv2.rectangle(frame, (x1, label_y1), (x1 + tw + 6, label_y2), color, -1)

    # label text  (black on the coloured background for contrast)
    cv2.putText(
        frame, text,
        (x1 + 3, label_y2 - baseline - 2),
        FONT, LABEL_SCALE, (0, 0, 0), LABEL_THICK, cv2.LINE_AA
    )


def draw_alert_banner(frame, n_weapons):
    """Overwrite the top BANNER_H rows with a red ALERT strip."""
    h, w = frame.shape[:2]
    # solid red strip
    frame[:BANNER_H, :] = (0, 0, 180)   # dark-red fill

    text = f"ALERT: {n_weapons} weapon{'s' if n_weapons != 1 else ''} confirmed"
    (tw, th), _ = cv2.getTextSize(text, FONT, ALERT_SCALE, ALERT_THICK)
    tx = (w - tw) // 2
    ty = (BANNER_H + th) // 2

    # shadow pass for legibility
    cv2.putText(frame, text, (tx + 2, ty + 2),
                FONT, ALERT_SCALE, (0, 0, 0), ALERT_THICK + 1, cv2.LINE_AA)
    # main text  (bright white on red)
    cv2.putText(frame, text, (tx, ty),
                FONT, ALERT_SCALE, (255, 255, 255), ALERT_THICK, cv2.LINE_AA)


def draw_fps(frame, fps):
    """Print FPS in the bottom-left corner."""
    h, w = frame.shape[:2]
    text = f"FPS: {fps:.1f}"
    (tw, th), _ = cv2.getTextSize(text, FONT, FPS_SCALE, FPS_THICK)
    x, y = 8, h - 10
    # dark background chip
    cv2.rectangle(frame, (x - 2, y - th - 4), (x + tw + 4, y + 4), (0, 0, 0), -1)
    cv2.putText(frame, text, (x, y), FONT, FPS_SCALE, FPS_COLOR, FPS_THICK, cv2.LINE_AA)


# ── main loop ────────────────────────────────────────────────────────────────────

def main():
    args = parse_args()

    # ── load model ──────────────────────────────────────────────────────────────
    model_path = Path(args.model)
    if not model_path.exists():
        # try to find best.pt anywhere under runs/
        runs_dir   = Path(__file__).parent / "runs"
        candidates = sorted(runs_dir.rglob("best.pt")) if runs_dir.exists() else []
        if candidates:
            model_path = candidates[-1]   # most recent
            print(f"[INFO] Default path not found; using {model_path}")
        else:
            print(f"[ERROR] Model weights not found at '{args.model}'.")
            print("        Train the model first with train_and_validate.py,")
            print("        or pass --model <path/to/best.pt>")
            raise SystemExit(1)

    print(f"[INFO] Loading model  : {model_path}")
    print(f"[INFO] Conf threshold : {args.conf}")
    source = args.source if args.source is not None else args.camera
    if isinstance(source, str) and source.isdigit():
        source = int(source)
    print(f"[INFO] Source          : {source}")

    try:
        from ultralytics import YOLO
    except ImportError:
        print("[ERROR] ultralytics is not installed.  Run:  pip install ultralytics")
        raise SystemExit(1)

    model = YOLO(str(model_path))
    # warm-up pass so first-frame latency doesn't skew FPS
    dummy = np.zeros((640, 640, 3), dtype=np.uint8)
    model.predict(dummy, conf=args.conf, verbose=False)
    print("[INFO] Model loaded and warmed up.")

    # ── open webcam ─────────────────────────────────────────────────────────────
    cap = cv2.VideoCapture(source)
    if not cap.isOpened():
        print(f"[ERROR] Cannot open source {source}.")
        raise SystemExit(1)

    # request a decent resolution; camera may clamp to its max
    cap.set(cv2.CAP_PROP_FRAME_WIDTH,  1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT,  720)

    win_name = "Weapon Detector  [press q to quit]"
    cv2.namedWindow(win_name, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(win_name, 1280, 720)

    print("[INFO] Webcam open. Press 'q' in the video window to quit.\n")

    # ── frame loop ───────────────────────────────────────────────────────────────
    t_prev = time.perf_counter()
    fps    = 0.0
    ALPHA  = 0.1   # EMA smoothing factor for FPS

    while True:
        ret, frame = cap.read()
        if not ret:
            if isinstance(source, str):
                print("[INFO] Video ended.")
                break
            print("[WARN] Empty frame — retrying ...")
            time.sleep(0.05)
            continue

        # ── inference ──────────────────────────────────────────────────────────
        results    = model.predict(frame, conf=args.conf, verbose=False)
        detections = results[0].boxes   # may be None

        # ── collect above-threshold boxes ─────────────────────────────────────
        confirmed = []   # list of (x1, y1, x2, y2, cls_id, conf)
        if detections is not None and len(detections):
            xyxys = detections.xyxy.cpu().numpy().astype(int)
            clss  = detections.cls.cpu().numpy().astype(int)
            confs = detections.conf.cpu().numpy()
            for (x1, y1, x2, y2), cls_id, conf in zip(xyxys, clss, confs):
                if conf >= args.conf:
                    confirmed.append((x1, y1, x2, y2, int(cls_id), float(conf)))

        # ── draw alert banner (before boxes so boxes are drawn on top) ─────────
        if confirmed:
            draw_alert_banner(frame, len(confirmed))

        # ── draw boxes ─────────────────────────────────────────────────────────
        for (x1, y1, x2, y2, cls_id, conf) in confirmed:
            # push box down if it would overlap the banner
            if confirmed:
                y1 = max(y1, BANNER_H)
            draw_box(frame, x1, y1, x2, y2, cls_id, conf)

        # ── FPS ────────────────────────────────────────────────────────────────
        t_now  = time.perf_counter()
        inst   = 1.0 / max(t_now - t_prev, 1e-6)
        fps    = (1 - ALPHA) * fps + ALPHA * inst   # exponential moving average
        t_prev = t_now
        draw_fps(frame, fps)

        # ── show ───────────────────────────────────────────────────────────────
        cv2.imshow(win_name, frame)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            print("[INFO] 'q' pressed -- exiting.")
            break

    # ── cleanup ─────────────────────────────────────────────────────────────────
    cap.release()
    cv2.destroyAllWindows()
    print("[INFO] Done.")


if __name__ == "__main__":
    main()
