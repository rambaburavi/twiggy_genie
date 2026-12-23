"""Background order-status simulator advancing orders through the lifecycle."""

import asyncio
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import SessionLocal
from app.models.order import Order
from app.services.commerce import ORDER_PIPELINE


def advance_orders_once(db: Session, stage_seconds: int = 10) -> int:
    """Advance eligible active orders by one lifecycle stage. Returns count advanced."""
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(seconds=stage_seconds)
    active_orders = (
        db.query(Order)
        .filter(Order.status.in_(ORDER_PIPELINE[:-1]))
        .all()
    )
    advanced = 0
    for order in active_orders:
        updated = order.updated_at
        if updated.tzinfo is None:
            updated = updated.replace(tzinfo=timezone.utc)
        if updated <= cutoff:
            idx = ORDER_PIPELINE.index(order.status)
            if idx + 1 < len(ORDER_PIPELINE):
                order.status = ORDER_PIPELINE[idx + 1]
                order.updated_at = now
                advanced += 1
    if advanced:
        db.commit()
    return advanced


async def order_simulator_loop(stop_event: asyncio.Event) -> None:
    """Periodically advance active orders until stop_event is set."""
    settings = get_settings()
    interval = max(2, settings.order_simulator_interval_seconds)
    while not stop_event.is_set():
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval)
            break
        except asyncio.TimeoutError:
            db = SessionLocal()
            try:
                advance_orders_once(db, stage_seconds=interval)
            finally:
                db.close()
