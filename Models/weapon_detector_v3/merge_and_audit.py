import os, shutil, random, math
from pathlib import Path
from collections import defaultdict
import cv2, yaml, numpy as np

SEED = 42
random.seed(SEED)
np.random.seed(SEED)

ROOT       = Path(__file__).parent
RAW        = ROOT / "raw_sources"
KNIFE_SRC  = RAW / "knife_source"
PISTOL_SRC = RAW / "pistol_source"
DATA_DIR   = ROOT / "data"
AUDIT_DIR  = ROOT / "label_audit"
SPLITS     = ["train", "val", "test"]
SOURCE_CLASS = {"knife": 0, "pistol": 1}
CLASS_NAMES  = ["knife", "pistol"]
COLORS       = {0: (0, 255, 0), 1: (0, 120, 255)}
TRAIN_RATIO  = 0.80
VAL_RATIO    = 0.10
RENDER_TRAIN   = 25
RENDER_VALTEST = 10


# ── collect all image/label pairs from a source directory ────────────────────

def collect_source(src_dir, source_name):
    pairs = []
    for split_name in ["train", "valid", "test"]:
        img_dir = src_dir / split_name / "images"
        lbl_dir = src_dir / split_name / "labels"
        if not img_dir.exists():
            continue
        for img_path in sorted(img_dir.iterdir()):
            if img_path.suffix.lower() not in {".jpg", ".jpeg", ".png", ".bmp", ".webp"}:
                continue
            lbl_path = lbl_dir / (img_path.stem + ".txt")
            if lbl_path.exists():
                pairs.append((img_path, lbl_path))
            else:
                print(f"  [WARN] No label for {img_path.name} -- skipped")
    print(f"  [{source_name}] collected {len(pairs)} image-label pairs")
    return pairs


# ── print 5 sample label files ───────────────────────────────────────────────

def print_sample_labels(pairs, source_name, n=5, stage="BEFORE"):
    sep = "-" * 60
    print(f"\n{sep}")
    print(f"  {source_name} -- {stage} class-rewrite  (first {n} labels)")
    print(f"{sep}")
    for img_path, lbl_path in pairs[:n]:
        lines = lbl_path.read_text().strip().splitlines()
        print(f"  {lbl_path.name}:")
        for line in lines[:3]:
            print(f"    {line}")
        if len(lines) > 3:
            print(f"    ... ({len(lines)} rows total)")


# ── stratified split ─────────────────────────────────────────────────────────

def stratified_split(pairs):
    shuffled = list(pairs)
    random.shuffle(shuffled)
    n       = len(shuffled)
    n_val   = max(1, math.floor(n * VAL_RATIO))
    n_test  = max(1, math.floor(n * (1 - TRAIN_RATIO - VAL_RATIO)))
    n_train = n - n_val - n_test
    return (
        shuffled[:n_train],
        shuffled[n_train:n_train + n_val],
        shuffled[n_train + n_val:],
    )


# ── rewrite class ID in label file ───────────────────────────────────────────

def rewrite_label(src_lbl, dst_lbl, target_class):
    lines = src_lbl.read_text().strip().splitlines()
    new_lines = []
    for line in lines:
        parts = line.strip().split()
        if len(parts) < 5:
            continue
        parts[0] = str(target_class)
        new_lines.append(" ".join(parts))
    dst_lbl.write_text("\n".join(new_lines) + "\n")


# ── write one split ───────────────────────────────────────────────────────────

def write_split(pairs, split_name, target_class, source_name):
    img_out = DATA_DIR / split_name / "images"
    lbl_out = DATA_DIR / split_name / "labels"
    img_out.mkdir(parents=True, exist_ok=True)
    lbl_out.mkdir(parents=True, exist_ok=True)
    written = 0
    for img_path, lbl_path in pairs:
        stem    = f"{source_name}_{img_path.stem}"
        dst_img = img_out / (stem + img_path.suffix)
        dst_lbl = lbl_out / (stem + ".txt")
        shutil.copy2(img_path, dst_img)
        rewrite_label(lbl_path, dst_lbl, target_class)
        written += 1
    return written


# ── print sample labels AFTER rewrite ────────────────────────────────────────

def print_sample_labels_after(split_name, source_prefix, n=5):
    lbl_dir = DATA_DIR / split_name / "labels"
    files   = sorted(p for p in lbl_dir.iterdir() if p.stem.startswith(source_prefix))
    sep = "-" * 60
    print(f"\n{sep}")
    print(f"  {source_prefix} -- AFTER class-rewrite  (first {n} labels from {split_name})")
    print(f"{sep}")
    for lbl_path in files[:n]:
        lines = lbl_path.read_text().strip().splitlines()
        print(f"  {lbl_path.name}:")
        for line in lines[:3]:
            print(f"    {line}")
        if len(lines) > 3:
            print(f"    ... ({len(lines)} rows total)")


# ── audit split ───────────────────────────────────────────────────────────────

def audit_split(split_name):
    img_dir = DATA_DIR / split_name / "images"
    lbl_dir = DATA_DIR / split_name / "labels"
    imgs    = set(p.stem for p in img_dir.iterdir())
    lbls    = set(p.stem for p in lbl_dir.iterdir())
    missing_labels = imgs - lbls
    missing_images = lbls - imgs
    class_counts   = defaultdict(int)
    for lbl_path in lbl_dir.iterdir():
        for line in lbl_path.read_text().strip().splitlines():
            parts = line.strip().split()
            if parts:
                class_counts[int(parts[0])] += 1
    return {
        "images": len(imgs),
        "labels": len(lbls),
        "missing_labels": len(missing_labels),
        "missing_images": len(missing_images),
        "class_counts": dict(class_counts),
    }


def flag_imbalance(class_counts, threshold=2.0):
    vals = list(class_counts.values())
    if len(vals) < 2:
        return True, "only one class present"
    ratio = max(vals) / max(min(vals), 1)
    if ratio > threshold:
        return True, f"imbalance ratio {ratio:.1f}:1 (>{threshold:.0f}:1 threshold)"
    return False, f"ratio {ratio:.2f}:1  OK"


# ── render bounding boxes ─────────────────────────────────────────────────────

def render_boxes(split_name, class_id, n):
    class_label = CLASS_NAMES[class_id]
    out_dir     = AUDIT_DIR / split_name / class_label
    out_dir.mkdir(parents=True, exist_ok=True)
    img_dir = DATA_DIR / split_name / "images"
    lbl_dir = DATA_DIR / split_name / "labels"

    candidates = []
    for img_path in sorted(img_dir.iterdir()):
        lbl_path = lbl_dir / (img_path.stem + ".txt")
        if not lbl_path.exists():
            continue
        for line in lbl_path.read_text().strip().splitlines():
            parts = line.strip().split()
            if parts and int(parts[0]) == class_id:
                candidates.append((img_path, lbl_path))
                break

    random.shuffle(candidates)
    rendered = 0
    for img_path, lbl_path in candidates[:n]:
        img = cv2.imread(str(img_path))
        if img is None:
            print(f"  [WARN] Could not read {img_path.name}")
            continue
        h, w = img.shape[:2]
        for line in lbl_path.read_text().strip().splitlines():
            parts = line.strip().split()
            if len(parts) < 5:
                continue
            cls_id = int(parts[0])
            cx, cy, bw, bh = map(float, parts[1:5])
            x1 = int((cx - bw / 2) * w)
            y1 = int((cy - bh / 2) * h)
            x2 = int((cx + bw / 2) * w)
            y2 = int((cy + bh / 2) * h)
            color = COLORS.get(cls_id, (200, 200, 200))
            cv2.rectangle(img, (x1, y1), (x2, y2), color, 2)
            label_txt = CLASS_NAMES[cls_id] if cls_id < len(CLASS_NAMES) else str(cls_id)
            (tw, th), _ = cv2.getTextSize(label_txt, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 1)
            cv2.rectangle(img, (x1, y1 - th - 6), (x1 + tw + 4, y1), color, -1)
            cv2.putText(img, label_txt, (x1 + 2, y1 - 4),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 1, cv2.LINE_AA)
        out_path = out_dir / img_path.name
        cv2.imwrite(str(out_path), img)
        rendered += 1

    print(f"  Rendered {rendered}/{n} [{class_label}] from {split_name}  -> {out_dir}")


# ═════════════════════════════════════════════════════════════════════════════
# MAIN
# ═════════════════════════════════════════════════════════════════════════════

def main():
    sep = "=" * 70
    print(f"\n{sep}")
    print("  MERGE & AUDIT  --  weapon_detector_v3")
    print(f"{sep}")

    # 1. collect
    print("\n[1] Collecting image-label pairs from raw sources ...")
    knife_pairs  = collect_source(KNIFE_SRC,  "knife_source")
    pistol_pairs = collect_source(PISTOL_SRC, "pistol_source")

    # 2. BEFORE samples
    print("\n[2] Sample labels BEFORE class-rewrite ...")
    print_sample_labels(knife_pairs,  "knife_source",  n=5, stage="BEFORE")
    print_sample_labels(pistol_pairs, "pistol_source", n=5, stage="BEFORE")

    # 3. stratified split
    print("\n[3] Stratified 80/10/10 split ...")
    k_train, k_val, k_test = stratified_split(knife_pairs)
    p_train, p_val, p_test = stratified_split(pistol_pairs)

    split_map = {
        "train": (k_train, p_train),
        "val":   (k_val,   p_val),
        "test":  (k_test,  p_test),
    }
    for sp, (kp, pp) in split_map.items():
        print(f"  {sp:5s}: knife={len(kp):4d}  pistol={len(pp):4d}  total={len(kp)+len(pp):4d}")

    # 4. wipe old data/
    if DATA_DIR.exists():
        print(f"\n[4] Removing existing {DATA_DIR} ...")
        shutil.rmtree(DATA_DIR)
    DATA_DIR.mkdir(parents=True)
    if AUDIT_DIR.exists():
        shutil.rmtree(AUDIT_DIR)

    # 5. write merged dataset
    print("\n[5] Writing merged dataset ...")
    for sp, (kp, pp) in split_map.items():
        wk = write_split(kp, sp, SOURCE_CLASS["knife"],  "knife")
        wp = write_split(pp, sp, SOURCE_CLASS["pistol"], "pistol")
        print(f"  {sp:5s}: wrote knife={wk}  pistol={wp}")

    # 6. AFTER samples
    print("\n[6] Sample labels AFTER class-rewrite ...")
    print_sample_labels_after("train", "knife",  n=5)
    print_sample_labels_after("train", "pistol", n=5)

    # 7. data.yaml
    data_yaml_content = {
        "path":  str(DATA_DIR.resolve()),
        "train": "train/images",
        "val":   "val/images",
        "test":  "test/images",
        "nc":    2,
        "names": CLASS_NAMES,
    }
    yaml_path = DATA_DIR / "data.yaml"
    with open(yaml_path, "w") as f:
        yaml.dump(data_yaml_content, f, default_flow_style=False, sort_keys=False)
    print(f"\n[7] data.yaml written -> {yaml_path}")

    # 8. audit
    print("\n[8] Audit -- image/label counts and class distribution ...")
    concerns = []
    for sp in SPLITS:
        info = audit_split(sp)
        flags = []
        if info["missing_labels"] > 0:
            msg = f"{info['missing_labels']} images missing labels"
            flags.append(f"WARN: {msg}")
            concerns.append(f"{sp}: {msg}")
        if info["missing_images"] > 0:
            msg = f"{info['missing_images']} orphan label files"
            flags.append(f"WARN: {msg}")
            concerns.append(f"{sp}: {msg}")
        imbal, imbal_msg = flag_imbalance(info["class_counts"])
        if imbal:
            flags.append(f"WARN: class {imbal_msg}")
            concerns.append(f"{sp}: class {imbal_msg}")
        cc    = info["class_counts"]
        k_cnt = cc.get(0, 0)
        p_cnt = cc.get(1, 0)
        flag_txt = "  " + "  ".join(flags) if flags else ""
        print(
            f"  {sp:5s}  images={info['images']}  labels={info['labels']}"
            f"  | knife-boxes={k_cnt}  pistol-boxes={p_cnt}"
            f"  | {imbal_msg}{flag_txt}"
        )

    # 9. render
    print("\n[9] Rendering bounding-box audit images ...")
    render_boxes("train", 0, RENDER_TRAIN)
    render_boxes("train", 1, RENDER_TRAIN)
    render_boxes("val",   0, RENDER_VALTEST)
    render_boxes("val",   1, RENDER_VALTEST)
    render_boxes("test",  0, RENDER_VALTEST)
    render_boxes("test",  1, RENDER_VALTEST)

    # conclusion
    print(f"\n{sep}")
    if not concerns:
        print("  CONCLUSION: Dataset appears clean")
    else:
        print("  CONCLUSION: Concerns detected --")
        for c in concerns:
            print(f"    * {c}")
    print(f"{sep}")
    print("\n  Script 1 complete. Awaiting your go-ahead before any training code.\n")


if __name__ == "__main__":
    main()
