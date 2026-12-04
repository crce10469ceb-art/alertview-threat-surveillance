import os
from pathlib import Path
BACKEND_DIR = Path(__file__).resolve().parent.parent
try:
    from dotenv import load_dotenv
    load_dotenv(BACKEND_DIR / ".env")
except ImportError:
    pass
PROJECT_ROOT = BACKEND_DIR.parent

class Settings:
    HOST: str = os.getenv("HOST", "0.0.0.0")
    PORT: int = int(os.getenv("PORT", "8000"))
    DEBUG: bool = os.getenv("DEBUG", "True").lower() in ("true", "1", "yes")
    
    CORS_ORIGINS: list[str] = [
        origin.strip()
        for origin in os.getenv(
            "CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174,http://127.0.0.1:5174,http://localhost:3000,http://127.0.0.1:3000",
        ).split(",")
        if origin.strip()
    ]

    _db_url = os.getenv("DATABASE_URL", "")
    if not _db_url or _db_url == "sqlite:///./data/threat_system.db":
        DATABASE_URL: str = f"sqlite:///{BACKEND_DIR.as_posix()}/data/threat_system.db"
    elif _db_url.startswith("sqlite:///."):
        rel = _db_url.replace("sqlite:///", "")
        DATABASE_URL: str = f"sqlite:///{(BACKEND_DIR / rel).resolve().as_posix()}"
    else:
        DATABASE_URL: str = _db_url

    # Model path resolution
    _raw_weapon = os.getenv("WEAPON_MODEL_PATH", "../Models/weapon_detector_v3/runs/train/weapon_v1/weights/best.pt")
    WEAPON_MODEL_PATH: Path = (BACKEND_DIR / _raw_weapon).resolve()

    _raw_weapon_fallback = os.getenv("WEAPON_MODEL_FALLBACK_PATH", "../Models/face_recognition_system/models/weapon_yolov8.pt")
    WEAPON_MODEL_FALLBACK_PATH: Path = (BACKEND_DIR / _raw_weapon_fallback).resolve()

    _raw_behavior = os.getenv("BEHAVIOR_MODEL_PATH", "../Models/Behavioural-model/violence_lstm.pt")
    BEHAVIOR_MODEL_PATH: Path = (BACKEND_DIR / _raw_behavior).resolve()

    _raw_face_yolo = os.getenv("FACE_YOLO_PATH", "../Models/face_recognition_system/models/yolov8n-face-lindevs.pt")
    FACE_YOLO_PATH: Path = (BACKEND_DIR / _raw_face_yolo).resolve()

    _raw_face_gallery = os.getenv("FACE_GALLERY_PATH", "../Models/face_recognition_system/database/gallery_embeddings.pkl")
    FACE_GALLERY_PATH: Path = (BACKEND_DIR / _raw_face_gallery).resolve()

    _raw_face_identities = os.getenv("FACE_IDENTITIES_PATH", "../Models/face_recognition_system/database/identities.csv")
    FACE_IDENTITIES_PATH: Path = (BACKEND_DIR / _raw_face_identities).resolve()

    # Thresholds
    WEAPON_CONFIDENCE_THRESHOLD: float = float(os.getenv("WEAPON_CONFIDENCE_THRESHOLD", "0.45"))
    BEHAVIOR_CONFIDENCE_THRESHOLD: float = float(os.getenv("BEHAVIOR_CONFIDENCE_THRESHOLD", "0.50"))
    FACE_MATCH_THRESHOLD: float = float(os.getenv("FACE_MATCH_THRESHOLD", "0.55"))
    ALERT_CONFIDENCE_THRESHOLD: float = float(os.getenv("ALERT_CONFIDENCE_THRESHOLD", "35"))
    MOTION_GATE_MIN_AREA: float = float(os.getenv("MOTION_GATE_MIN_AREA", "600"))

    # Threat Engine & Tiers
    THREAT_ENGINE_INTERVAL_SECONDS: int = int(os.getenv("THREAT_ENGINE_INTERVAL_SECONDS", "60"))
    BANDSTAND_CAMERA_ID: str = os.getenv("BANDSTAND_CAMERA_ID", "CAM-BANDSTAND-TEST")
    RED_TIER_THRESHOLD: float = float(os.getenv("RED_TIER_THRESHOLD", "0.66"))
    YELLOW_TIER_THRESHOLD: float = float(os.getenv("YELLOW_TIER_THRESHOLD", "0.33"))
    EVENT_OVERLAP_FACTOR: float = float(os.getenv("EVENT_OVERLAP_FACTOR", "0.30"))
    RETRAIN_ADMIN_TOKEN: str = os.getenv("RETRAIN_ADMIN_TOKEN", "")
    RETRAIN_INTERVAL_SECONDS: int = int(os.getenv("RETRAIN_INTERVAL_SECONDS", str(7 * 24 * 60 * 60)))

    # Telegram
    TELEGRAM_BOT_TOKEN: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
    TELEGRAM_CHAT_ID: str = os.getenv("TELEGRAM_CHAT_ID", "")

    # Storage paths
    DATA_DIR: Path = BACKEND_DIR / "data"
    PREDICTION_DATASET_PATH: Path = Path(
        os.getenv(
            "PREDICTION_DATASET_PATH",
            r"C:\Users\Aditi\Downloads\Crimes_-_2001_to_Present.csv",
        )
    )
    SNAPSHOTS_DIR: Path = DATA_DIR / "snapshots"
    REPORTS_DIR: Path = DATA_DIR / "reports"

settings = Settings()

# Ensure directories exist
settings.DATA_DIR.mkdir(parents=True, exist_ok=True)
settings.SNAPSHOTS_DIR.mkdir(parents=True, exist_ok=True)
settings.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
