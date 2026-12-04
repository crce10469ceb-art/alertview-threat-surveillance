from .zones import router as zones_router
from .alerts import router as alerts_router
from .watchlist import router as watchlist_router
from .cameras import router as cameras_router
from .broadcasts import router as broadcasts_router
from .events import router as events_router
from .feedback import router as feedback_router
from .reports import router as reports_router
from .audit import router as audit_router
from .settings import router as settings_router
from .websocket import router as websocket_router
from .stream import router as stream_router
from .predictions import router as predictions_router

__all__ = [
    "zones_router",
    "predictions_router",
    "alerts_router",
    "watchlist_router",
    "cameras_router",
    "broadcasts_router",
    "events_router",
    "feedback_router",
    "reports_router",
    "audit_router",
    "settings_router",
    "websocket_router",
    "stream_router",
]
