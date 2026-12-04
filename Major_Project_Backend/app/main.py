import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import datetime
from zoneinfo import ZoneInfo
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from apscheduler.events import EVENT_JOB_ERROR
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.config import settings
from app.db.session import init_db, SessionLocal
from app.threat_engine import threat_engine
from app.prediction.service import prediction_service
from app.prediction.retrain import run_retraining_job
from app.routes import (
    zones_router,
    predictions_router,
    alerts_router,
    watchlist_router,
    cameras_router,
    broadcasts_router,
    events_router,
    feedback_router,
    reports_router,
    audit_router,
    settings_router,
    websocket_router,
    stream_router,
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("app.main")
IST = ZoneInfo("Asia/Kolkata")

from app.orchestrator import camera_orchestrator

def run_prediction_job():
    """Run one all-zone prediction cycle in an isolated database session."""
    db = SessionLocal()
    try:
        threat_engine.execute_periodic_update(db)
    finally:
        db.close()


def prediction_job_error_listener(event):
    logger.error(
        "Prediction scheduler job failed: %s\n%s",
        event.exception,
        event.traceback,
    )


async def weekly_retraining_worker():
    """Run retraining once per configured weekly interval outside request handlers."""
    logger.info(
        "Starting weekly retraining worker (Interval: %ss)...",
        settings.RETRAIN_INTERVAL_SECONDS,
    )
    while True:
        try:
            await asyncio.sleep(settings.RETRAIN_INTERVAL_SECONDS)
            result = await asyncio.to_thread(run_retraining_job)
            logger.info("Scheduled retraining completed with status=%s", result.get("status"))
        except asyncio.CancelledError:
            logger.info("Weekly retraining worker cancelled.")
            break
        except Exception:
            logger.exception("Scheduled retraining pass failed.")

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: Initialize DB tables & seed initial state
    logger.info("Initializing SQLite database & checking schema...")
    init_db()

    # Initialize Prediction Models (cold start safe)
    prediction_service.initialize_models()

    # Start the prediction scheduler immediately, then every 60 seconds.
    prediction_scheduler = AsyncIOScheduler(timezone=IST)
    prediction_scheduler.add_listener(prediction_job_error_listener, EVENT_JOB_ERROR)
    prediction_scheduler.add_job(
        run_prediction_job,
        "interval",
        seconds=settings.THREAT_ENGINE_INTERVAL_SECONDS,
        id="zone-threat-predictions",
        max_instances=1,
        next_run_time=datetime.now(IST),
    )
    prediction_scheduler.start()
    retraining_task = asyncio.create_task(weekly_retraining_worker())
    logger.info("Threat prediction scheduler started.")

    # Start live camera orchestrator background loop
    orchestrator_task = asyncio.create_task(camera_orchestrator.start_loop())
    logger.info("Live camera orchestrator worker spawned.")

    yield

    # Shutdown
    camera_orchestrator.stop()
    orchestrator_task.cancel()
    prediction_scheduler.shutdown(wait=False)
    retraining_task.cancel()
    try:
        await asyncio.gather(retraining_task, orchestrator_task, return_exceptions=True)
    except Exception:
        pass
    logger.info("Application shutdown complete.")

app = FastAPI(
    title="Multi-Modal Threat Surveillance Backend",
    description="FastAPI Backend for Real-Time Weapon, Behavior, Face Recognition & Threat Fusion System",
    version="1.0.0",
    lifespan=lifespan,
)

# Enable CORS for frontend local development
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount snapshots directory for image serving
app.mount("/snapshots", StaticFiles(directory=str(settings.SNAPSHOTS_DIR)), name="snapshots")

# Include all route groups
app.include_router(zones_router)
app.include_router(predictions_router)
app.include_router(alerts_router)
app.include_router(watchlist_router)
app.include_router(cameras_router)
app.include_router(broadcasts_router)
app.include_router(events_router)
app.include_router(feedback_router)
app.include_router(reports_router)
app.include_router(audit_router)
app.include_router(settings_router)
app.include_router(websocket_router)
app.include_router(stream_router)

@app.get("/", tags=["System Root"])
def read_root():
    return {
        "system": "Multi-Modal AI Threat Surveillance Backend",
        "version": "1.0.0",
        "docs_url": "/docs",
        "redoc_url": "/redoc",
        "websocket_live": "/ws/live",
        "status": "online",
    }

@app.get("/health", tags=["System Root"])
def health_check():
    return {
        "status": "healthy",
        "database": "sqlite_connected",
        "models": {
            "weapon": "initialized",
            "behavior": "initialized",
            "face": "initialized",
        },
    }
