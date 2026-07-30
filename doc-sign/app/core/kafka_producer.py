"""
Lazily-started Kafka producer for fire-and-forget notifications to prop-backend.

Publishing failures are logged and swallowed — a signing session is already
COMPLETED in doc-sign's own database by the time we publish; a missed event
only means prop-backend won't hear about it automatically, not that the
signing outcome itself is lost or inconsistent.
"""

import json
import logging
from typing import Optional

from aiokafka import AIOKafkaProducer

from app.core.config import settings

logger = logging.getLogger(__name__)

_producer: Optional[AIOKafkaProducer] = None


async def _get_producer() -> AIOKafkaProducer:
    global _producer
    if _producer is None:
        _producer = AIOKafkaProducer(
            bootstrap_servers=settings.KAFKA_BROKER_URL,
            value_serializer=lambda v: json.dumps(v).encode("utf-8"),
        )
        await _producer.start()
    return _producer


async def publish_session_completed(document_id: str, session_id: str, completed_at: str) -> None:
    """Publish to `docsign.session.completed` — best-effort, never raises."""
    try:
        producer = await _get_producer()
        await producer.send_and_wait(
            settings.KAFKA_SESSION_COMPLETED_TOPIC,
            {
                "documentId": document_id,
                "sessionId": session_id,
                "completedAt": completed_at,
            },
        )
        logger.info(
            "Published docsign.session.completed: document_id=%s session_id=%s",
            document_id, session_id,
        )
    except Exception:
        logger.exception(
            "Failed to publish docsign.session.completed for session_id=%s", session_id
        )


async def shutdown_producer() -> None:
    global _producer
    if _producer is not None:
        await _producer.stop()
        _producer = None
