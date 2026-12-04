# Face Detection & Recognition Demo (YOLOv8 + ArcFace)

Live webcam pipeline: YOLOv8-face automatically detects and boxes faces,
ArcFace (via InsightFace) recognizes who they are by comparing against a
pre-enrolled gallery. No bounding boxes are ever drawn by hand.

## Folder Structure

```
face_recognition_system/
├── data/
│   ├── enrolled_faces/   # Raw photos to enroll, one subfolder per person
│   └── logs/              # Auto-generated detection history (CSV)
├── database/
│   ├── identities.csv             # Governance table: name, consent, watchlist flag
│   └── gallery_embeddings.pkl     # Auto-generated: person_id -> face embedding
├── models/
│   └── yolov8n-face.pt    # Pretrained YOLOv8 face detector weights
├── src/
│   ├── config.py           # All paths/thresholds in one place
│   ├── enroll.py           # Run once: builds the gallery from enrolled_faces/
│   ├── recognize_webcam.py # Run for the live demo
│   └── utils.py            # Shared embedding/matching/drawing functions
└── requirements.txt
```

## 1. Setup

```bash
cd face_recognition_system
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

Download the pretrained YOLOv8-face weights (trained on WIDER FACE) and
place the file at `models/yolov8n-face.pt`. A commonly used community
checkpoint is available here — search "yolov8n-face.pt" on GitHub/Hugging
Face and verify the source before downloading, since these are third-party
weights, not official Ultralytics releases.

InsightFace will auto-download its `buffalo_l` ArcFace model the first
time you run `enroll.py` (needs an internet connection once).

## 2. Enroll people BEFORE the demo

Add photos, organized like this:

```
data/enrolled_faces/P0001_swapnil/img1.jpg
data/enrolled_faces/P0001_swapnil/img2.jpg
data/enrolled_faces/P0002_sarvesh/img1.jpg
data/enrolled_faces/P0003_demo_volunteer/img1.jpg
```

15-30 photos per person is ideal, but even 3-5 clear photos will work for
a demo. Then run:

```bash
python -m src.enroll
```

This will:
- detect the face in each photo automatically (YOLOv8, no manual boxes)
- generate an ArcFace embedding for each photo
- average them into one vector per person
- save everything to `database/gallery_embeddings.pkl`
- add a row for each new person to `database/identities.csv`

## 3. Mark someone as "watchlisted" (simulated flagged individual)

Open `database/identities.csv` and set `watchlist_flag` to `true` for
whichever enrolled person you want to demo as a "flagged" match. Their
box will show in orange with an "ALERT:" prefix instead of the normal
green "matched" box.

## 4. Run the live demo

```bash
python -m src.recognize_webcam
```

- Green box = recognized, not flagged
- Orange box = recognized AND watchlist_flag=true
- Red box = detected but no match in gallery ("Unknown")

Press `q` to close the webcam window.

Every detection (timestamp, person, similarity score, watchlist status)
is appended to `data/logs/detection_log.csv` — useful to show the panel
a "detection history" after the live demo.

## 5. Tuning

If real matches are being missed, or unknown people are matching too
easily, adjust `MATCH_THRESHOLD` in `src/config.py` (default `0.55`).
Lower = more lenient matching, higher = stricter.

## Notes for your report

- `identities.csv` is the governance/metadata table (who, consent, watchlist
  status) — used for documentation and to resolve a match back to a name.
- `gallery_embeddings.pkl` is the operational table the live system actually
  queries — it contains only numeric vectors, no names or photos, which is
  a genuine privacy-by-design point worth mentioning in your ethics section.
- All "watchlisted" individuals in this demo are consenting volunteers or
  public-dataset faces labeled as flagged for demonstration purposes only —
  not real offender data, which students cannot legally access.
