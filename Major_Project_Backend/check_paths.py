import pathlib, sys
from app.config import settings
paths = {
    'YOLO': settings.FACE_YOLO_PATH,
    'GALLERY': settings.FACE_GALLERY_PATH,
    'IDENTITIES': settings.FACE_IDENTITIES_PATH,
}
for name, p in paths.items():
    print(f"{name}: {p}")
    print(f"Exists: {p.exists()}")
    try:
        with p.open('rb') as f:
            data = f.read(10)
        print('Readable: Yes')
    except Exception as e:
        print('Readable: No', e)
