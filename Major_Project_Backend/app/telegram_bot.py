import logging
from datetime import datetime
from typing import Optional, Dict, Any
from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import Broadcast, Alert
from app.prediction.timeutil import now_ist

logger = logging.getLogger("app.telegram_bot")

class TelegramBroadcaster:
    """
    Telegram Alert Broadcast Integration using python-telegram-bot.
    Dispatches automated priority messages to emergency response groups
    when Danger alerts are confirmed by human operators.
    """

    def __init__(self):
        self.bot_token = settings.TELEGRAM_BOT_TOKEN
        self.chat_id = settings.TELEGRAM_CHAT_ID
        self.bot = None
        self._init_bot()

    def _init_bot(self):
        if self.bot_token and self.bot_token not in ("YOUR_TELEGRAM_BOT_TOKEN", "test_token", ""):
            try:
                from telegram import Bot
                self.bot = Bot(token=self.bot_token)
                logger.info("Telegram Bot client initialized successfully.")
            except Exception as e:
                logger.warning(f"Failed to initialize Telegram Bot: {e}")
                self.bot = None
        else:
            logger.info("Telegram Bot token not set. Operating in broadcast simulation mode.")

    async def send_message(self, text: str) -> Dict[str, Any]:
        """Send message via Telegram API or simulate if credentials not configured."""
        if self.bot and self.chat_id and self.chat_id not in ("YOUR_TELEGRAM_CHAT_ID", ""):
            try:
                res = await self.bot.send_message(
                    chat_id=self.chat_id,
                    text=text,
                    parse_mode="Markdown"
                )
                logger.info(f"Telegram alert broadcast sent to chat {self.chat_id} (msg_id={res.message_id})")
                return {"status": "sent", "message_id": res.message_id, "chat_id": self.chat_id}
            except Exception as e:
                logger.error(f"Error transmitting message to Telegram API: {e}")
                return {"status": "failed", "error": str(e)}

        logger.info(f"[SIMULATED TELEGRAM BROADCAST]\nTo: {self.chat_id or 'Demo-Channel'}\nMessage:\n{text}")
        return {"status": "simulated", "note": "Simulation mode (no live Telegram token)"}

    async def broadcast_danger_alert(self, alert: Alert, db: Session, notes: Optional[str] = None) -> Broadcast:
        """
        Triggered when a Danger alert is confirmed by human operator.
        Dispatches to Telegram and records the broadcast in the database.
        """
        zone_info = f"Zone {alert.zone_id}"
        if alert.zone:
            zone_info = f"{alert.zone.name} (Zone {alert.zone_id})"

        msg = (
            f"🚨 *CRITICAL DANGER ALERT CONFIRMED* 🚨\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"• *Alert ID:* `#{alert.id}`\n"
            f"• *Zone:* {zone_info}\n"
            f"• *Camera:* `{alert.camera_id}`\n"
            f"• *Threat Type:* *{alert.type}*\n"
            f"• *Severity:* 🔴 *{alert.severity.upper()}*\n"
            f"• *Confidence:* `{alert.confidence:.1f}%`\n"
            f"• *Timestamp:* `{alert.timestamp.strftime('%Y-%m-%d %H:%M:%S UTC')}`\n"
            f"• *Trigger Rule:* `{alert.rule_name or 'N/A'}`\n"
            f"• *Reviewer Confirmation:* Human Verified (Confirmed Suspect/Threat)\n"
            f"{f'• *Operator Notes:* {notes}' if notes else ''}\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"⚠️ *ACTION REQUIRED:* Dispatching immediate tactical response."
        )

        result = await self.send_message(msg)

        broadcast_record = Broadcast(
            alert_id=alert.id,
            channel="telegram",
            message=msg,
            sent_at=now_ist().replace(tzinfo=None),
            status=result.get("status", "sent"),
            response_meta=result,
        )
        db.add(broadcast_record)
        db.commit()
        db.refresh(broadcast_record)
        return broadcast_record

    async def broadcast_manual_message(self, message: str, db: Session, channel: str = "telegram") -> Broadcast:
        result = await self.send_message(message)
        broadcast_record = Broadcast(
            alert_id=None,
            channel=channel,
            message=message,
            sent_at=now_ist().replace(tzinfo=None),
            status=result.get("status", "sent"),
            response_meta=result,
        )
        db.add(broadcast_record)
        db.commit()
        db.refresh(broadcast_record)
        return broadcast_record


telegram_broadcaster = TelegramBroadcaster()
