import logging
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from app.utils.notifier import ws_manager

logger = logging.getLogger("app.routes.websocket")
router = APIRouter(tags=["WebSocket Real-Time Feed"])

@router.websocket("/ws/live")
async def websocket_live_stream(websocket: WebSocket):
    """
    WS /ws/live
    Bi-directional real-time WebSocket connection for live surveillance dashboards.
    Pushes:
      - NEW_ALERT: instantaneous threat notifications from the fusion pipeline
      - ALERT_REVIEWED: human review decisions
      - ZONE_TIER_CHANGED: threat engine tier shifts (Green/Yellow/Red)
      - PING/PONG heartbeats
    """
    await ws_manager.connect(websocket)
    try:
        # Send initial welcome state
        await websocket.send_json({
            "event": "CONNECTED",
            "message": "Connected to Surveillance Threat Engine live stream",
            "channels": ["alerts", "zones", "reviews"]
        })

        while True:
            # Keep connection alive and handle client pings
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception as e:
        logger.warning(f"WebSocket connection error: {e}")
        ws_manager.disconnect(websocket)
