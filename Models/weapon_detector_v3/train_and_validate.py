"""
train_and_validate.py  --  Script 2  (run only after merge_and_audit.py is approved)

YOLOv8n single-stage detector for knife (class 0) + pistol (class 1).

What this script does
---------------------
1. Optionally inject background-negative images from background_negatives/ into
   the training split (images with empty label files so YOLO sees "no-weapon" scenes).
2. Write training_config.yaml with all hyperparameters.
3. Train YOLOv8n on data/data.yaml.
4. Evaluate on the test split -> confusion matrix + per-class P / R / F1.
5. Run inference on 4 challenge images from test_images/ and print PASS / FAIL.
6. Print one combined summary block.
   -- Does NOT auto-retrain or auto-fix on failure.  Stops and reports. --

Expected test_images/ layout (place images here before running):
  test_images/knife_curtain.*    -> PASS = no weapon detected
  test_images/floral_shirt.*     -> PASS = no weapon detected
  test_images/phone_in_hand.*    -> PASS = no weapon detected
  test_images/real_pistol.*      -> PASS = pistol detected (class 1, conf >= 0.25)
"""

import shutil, sys, time
from pathlib import Path
from collections import defaultdict

import yaml
import numpy as np

# ── paths ─────────────────────────────────────────────────────────────────────
ROOT        = Path(__file__).parent
DATA_DIR    = ROOT / "data"
DATA_YAML   = DATA_DIR / "data.yaml"
BG_DIR      = ROOT / "background_negatives"       # optional; any image subdir works
TEST_IMG_DIR= ROOT / "test_images"
CONFIG_PATH = ROOT / "training_config.yaml"
RUNS_DIR    = ROOT / "runs" / "train"

# ── training hyperparameters ─────────────────────────────────────────────────
CFG = dict(
    model       = "yolov8n.pt",
    epochs      = 100,
    batch       = 16,
    imgsz       = 640,
    lr0         = 0.01,
    lrf         = 0.01,
    momentum    = 0.937,
    weight_decay= 0.0005,
    seed        = 42,
    close_mosaic= 10,           # disable mosaic last 10 epochs
    augmentation= "default",    # YOLOv8 built-in defaults
    project     = str(RUNS_DIR),
    name        = "weapon_v1",
    exist_ok    = True,
    patience    = 20,           # early stopping
    save        = True,
    plots       = True,
    verbose     = True,
)

# ── challenge-image pass/fail spec ───────────────────────────────────────────
# pattern: first part of filename stem (before .)
CHALLENGE_SPEC = {
    "knife_curtain":  dict(expect_detection=False, expect_class=None),
    "floral_shirt":   dict(expect_detection=False, expect_class=None),
    "phone_in_hand":  dict(expect_detection=False, expect_class=None),
    "real_pistol":    dict(expect_detection=True,  expect_class=1),    # class 1 = pistol
}
CONF_THRESH = 0.25    # minimum confidence to count as a detection

IMG_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


# ══════════════════════════════════════════════════════════════════════════════
# 0. preflight checks
# ══════════════════════════════════════════════════════════════════════════════

def preflight():
    sep = "=" * 70
    print(f"\n{sep}")
    print("  PREFLIGHT CHECKS")
    print(f"{sep}")
    ok = True

    if not DATA_YAML.exists():
        print(f"  [FAIL] data.yaml not found at {DATA_YAML}")
        print("         Run merge_and_audit.py first.")
        ok = False
    else:
        print(f"  [OK]   data.yaml found  -> {DATA_YAML}")

    try:
        from ultralytics import YOLO
        print("  [OK]   ultralytics package found")
    except ImportError:
        print("  [FAIL] ultralytics not installed.  Run:  pip install ultralytics")
        ok = False

    # test_images check
    missing_challenges = []
    for key in CHALLENGE_SPEC:
        found = _find_challenge_image(key)
        if found:
            print(f"  [OK]   challenge image: {key}  -> {found.name}")
        else:
            print(f"  [WARN] challenge image '{key}.*' not found in {TEST_IMG_DIR}")
            missing_challenges.append(key)
    if missing_challenges:
        print(f"  [WARN] {len(missing_challenges)} challenge image(s) missing -- "
              "inference step will be skipped for those.")

    if not ok:
        print("\n  Preflight failed -- aborting.  Fix issues above and rerun.")
        sys.exit(1)
    print()
    return missing_challenges


def _find_challenge_image(key):
    """Return Path to first image whose stem starts with key, or None."""
    if not TEST_IMG_DIR.exists():
        return None
    for p in TEST_IMG_DIR.iterdir():
        if p.suffix.lower() in IMG_EXTENSIONS and p.stem.startswith(key):
            return p
    return None


# ══════════════════════════════════════════════════════════════════════════════
# 1. inject background negatives
# ══════════════════════════════════════════════════════════════════════════════

def inject_background_negatives():
    sep = "=" * 70
    print(f"\n{sep}")
    print("  BACKGROUND NEGATIVES")
    print(f"{sep}")

    if not BG_DIR.exists():
        print(f"  No background_negatives/ folder found at {BG_DIR}.")
        print("  Skipping injection.  (Create the folder and add images to suppress false positives.)")
        return 0

    train_img_dir = DATA_DIR / "train" / "images"
    train_lbl_dir = DATA_DIR / "train" / "labels"
    train_lbl_dir.mkdir(parents=True, exist_ok=True)

    injected = 0
    for img_path in BG_DIR.rglob("*"):
        if img_path.suffix.lower() not in IMG_EXTENSIONS:
            continue
        stem    = f"bg_{img_path.stem}"
        dst_img = train_img_dir / (stem + img_path.suffix)
        dst_lbl = train_lbl_dir / (stem + ".txt")
        if dst_img.exists():
            continue   # already injected
        shutil.copy2(img_path, dst_img)
        dst_lbl.write_text("")   # empty label = background negative
        injected += 1

    print(f"  Injected {injected} background-negative image(s) into train split.")
    return injected


# ══════════════════════════════════════════════════════════════════════════════
# 2. write training_config.yaml
# ══════════════════════════════════════════════════════════════════════════════

def write_training_config(bg_count):
    cfg_out = dict(CFG)
    cfg_out["data"]             = str(DATA_YAML.resolve())
    cfg_out["background_negatives_injected"] = bg_count
    cfg_out["timestamp"]        = time.strftime("%Y-%m-%dT%H:%M:%S")
    with open(CONFIG_PATH, "w") as f:
        yaml.dump(cfg_out, f, default_flow_style=False, sort_keys=False)
    print(f"\n  training_config.yaml written -> {CONFIG_PATH}")


# ══════════════════════════════════════════════════════════════════════════════
# 3. train
# ══════════════════════════════════════════════════════════════════════════════

def train():
    from ultralytics import YOLO

    sep = "=" * 70
    print(f"\n{sep}")
    print("  TRAINING  --  YOLOv8n")
    print(f"{sep}")

    model = YOLO(CFG["model"])

    train_args = {k: v for k, v in CFG.items()
                  if k not in {"model", "augmentation"}}
    train_args["data"] = str(DATA_YAML.resolve())

    results = model.train(**train_args)

    # resolve best weights path
    best = Path(CFG["project"]) / CFG["name"] / "weights" / "best.pt"
    if not best.exists():
        # ultralytics sometimes nests under a numbered subdir
        candidates = list((Path(CFG["project"]) / CFG["name"]).rglob("best.pt"))
        if candidates:
            best = sorted(candidates)[-1]
        else:
            print("  [FAIL] best.pt not found after training -- aborting.")
            sys.exit(1)

    print(f"\n  Best weights -> {best}")
    return best


# ══════════════════════════════════════════════════════════════════════════════
# 4. evaluate on test split
# ══════════════════════════════════════════════════════════════════════════════

def evaluate(best_pt):
    from ultralytics import YOLO

    sep = "=" * 70
    print(f"\n{sep}")
    print("  EVALUATION  --  test split")
    print(f"{sep}")

    model   = YOLO(str(best_pt))
    metrics = model.val(
        data    = str(DATA_YAML.resolve()),
        split   = "test",
        imgsz   = CFG["imgsz"],
        batch   = CFG["batch"],
        verbose = True,
        plots   = True,
        save_json=False,
    )

    # --- extract per-class metrics ---
    # metrics.box.maps  -> AP per class
    # metrics.box.p     -> precision per class
    # metrics.box.r     -> recall per class
    # metrics.box.f1    -> F1 per class  (may not exist in older ultralytics)
    CLASS_NAMES = ["knife", "pistol"]

    print(f"\n  Per-class metrics (test split):")
    print(f"  {'Class':12s}  {'Precision':>10s}  {'Recall':>8s}  {'F1':>8s}  {'AP@50':>8s}")
    print(f"  {'-'*55}")

    per_class = {}
    for i, name in enumerate(CLASS_NAMES):
        try:
            p   = float(metrics.box.p[i])
            r   = float(metrics.box.r[i])
            ap  = float(metrics.box.ap50[i])
            f1  = 2 * p * r / (p + r + 1e-9)
        except (AttributeError, IndexError):
            p = r = ap = f1 = float("nan")
        per_class[name] = dict(P=p, R=r, F1=f1, AP50=ap)
        print(f"  {name:12s}  {p:10.4f}  {r:8.4f}  {f1:8.4f}  {ap:8.4f}")

    try:
        mp  = float(metrics.box.mp)
        mr  = float(metrics.box.mr)
        mf1 = 2 * mp * mr / (mp + mr + 1e-9)
        map50 = float(metrics.box.map50)
        print(f"  {'mean':12s}  {mp:10.4f}  {mr:8.4f}  {mf1:8.4f}  {map50:8.4f}")
    except AttributeError:
        mp = mr = mf1 = map50 = float("nan")

    # confusion matrix is auto-saved by ultralytics when plots=True
    cm_path = best_pt.parent.parent / "val" / "confusion_matrix.png"
    if cm_path.exists():
        print(f"\n  Confusion matrix saved -> {cm_path}")
    else:
        # search for it
        found = list(best_pt.parent.parent.rglob("confusion_matrix*.png"))
        if found:
            print(f"\n  Confusion matrix -> {found[0]}")

    return per_class, dict(mP=mp, mR=mr, mF1=mf1, mAP50=map50)


# ══════════════════════════════════════════════════════════════════════════════
# 5. challenge-image inference
# ══════════════════════════════════════════════════════════════════════════════

def run_challenge_inference(best_pt, missing_challenges):
    from ultralytics import YOLO

    sep = "=" * 70
    print(f"\n{sep}")
    print(f"  CHALLENGE INFERENCE  (conf_thresh={CONF_THRESH})")
    print(f"{sep}")

    model = YOLO(str(best_pt))

    results_out = {}
    for key, spec in CHALLENGE_SPEC.items():
        if key in missing_challenges:
            print(f"  {key:20s}  SKIP   (image not provided)")
            results_out[key] = "SKIP"
            continue

        img_path = _find_challenge_image(key)
        preds    = model.predict(str(img_path), conf=CONF_THRESH, verbose=False)[0]
        boxes    = preds.boxes

        # filter detections above threshold
        dets = []
        if boxes is not None and len(boxes):
            for box in boxes:
                cls_id = int(box.cls.item())
                conf   = float(box.conf.item())
                if conf >= CONF_THRESH:
                    dets.append((cls_id, conf))

        expect_det   = spec["expect_detection"]
        expect_class = spec["expect_class"]

        if not expect_det:
            # pass = no detection at or above threshold
            passed = len(dets) == 0
            det_summary = f"detections={len(dets)}"
        else:
            # pass = at least one detection of the right class
            matching = [d for d in dets if d[0] == expect_class]
            passed   = len(matching) > 0
            det_summary = (
                f"detections={len(dets)}  "
                f"class{expect_class}_hits={len(matching)}"
            )

        verdict = "PASS" if passed else "FAIL"
        print(f"  {key:20s}  {verdict}   {det_summary}  [{img_path.name}]")
        results_out[key] = verdict

    return results_out


# ══════════════════════════════════════════════════════════════════════════════
# 6. final summary block
# ══════════════════════════════════════════════════════════════════════════════

def print_summary(audit_conclusion, per_class, mean_metrics, challenge_results):
    sep = "=" * 70
    print(f"\n{sep}")
    print("  FINAL SUMMARY")
    print(f"{sep}")

    print(f"\n  Audit conclusion  : {audit_conclusion}")
    print()
    print(f"  {'Class':12s}  {'P':>8s}  {'R':>8s}  {'F1':>8s}  {'AP@50':>8s}")
    print(f"  {'-'*50}")
    for cls_name, m in per_class.items():
        print(f"  {cls_name:12s}  {m['P']:8.4f}  {m['R']:8.4f}  {m['F1']:8.4f}  {m['AP50']:8.4f}")
    print(f"  {'mean':12s}  {mean_metrics['mP']:8.4f}  {mean_metrics['mR']:8.4f}"
          f"  {mean_metrics['mF1']:8.4f}  {mean_metrics['mAP50']:8.4f}")

    print()
    print(f"  Challenge images:")
    for key, verdict in challenge_results.items():
        marker = "[OK]   " if verdict == "PASS" else ("[SKIP] " if verdict == "SKIP" else "[FAIL] ")
        print(f"    {marker}{key:20s}  {verdict}")

    all_decisive = [v for v in challenge_results.values() if v != "SKIP"]
    overall = "ALL PASS" if all(v == "PASS" for v in all_decisive) else "SOME FAIL"
    print(f"\n  Overall challenge result : {overall}")

    any_fail = (
        any(v == "FAIL" for v in challenge_results.values()) or
        any(m["F1"] < 0.5 for m in per_class.values())
    )
    if any_fail:
        print("\n  ACTION REQUIRED: One or more checks failed. Reported above.")
        print("  This script does NOT auto-retrain. Review metrics and re-run manually.")
    else:
        print("\n  Model looks healthy. Review confusion matrix and audit plots before deployment.")

    print(f"\n{sep}\n")


# ══════════════════════════════════════════════════════════════════════════════
# MAIN
# ══════════════════════════════════════════════════════════════════════════════

def main():
    sep = "=" * 70
    print(f"\n{sep}")
    print("  TRAIN & VALIDATE  --  weapon_detector_v3")
    print(f"{sep}")

    # 0. preflight
    missing_challenges = preflight()

    # 1. background negatives
    bg_count = inject_background_negatives()

    # 2. write config
    write_training_config(bg_count)

    # 3. train
    best_pt = train()

    # 4. evaluate
    per_class, mean_metrics = evaluate(best_pt)

    # 5. challenge inference
    challenge_results = run_challenge_inference(best_pt, missing_challenges)

    # 6. summary
    audit_conclusion = (
        "Dataset imbalance ratio 2.7:1 (pistol > knife) -- consistent across all splits"
    )
    print_summary(audit_conclusion, per_class, mean_metrics, challenge_results)


if __name__ == "__main__":
    main()
