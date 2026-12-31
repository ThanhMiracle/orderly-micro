import logging
import os
from datetime import UTC, datetime

import redis
from psycopg.types.json import Jsonb
from redis.backoff import NoBackoff
from redis.retry import Retry

events = redis.Redis(
    password=os.getenv("REDIS_PASSWORD"),
    host=os.getenv("REDIS_HOST", "redis"),
    socket_connect_timeout=0.5,
    socket_timeout=0.5,
    retry=Retry(NoBackoff(), 0),
)


def publish_change(row):
    """Call only after commit. Subscribers reload through the authorized orders API."""
    try:
        with events.pipeline(transaction=False) as pipe:
            for audience in ("all", "user:" + row["uid"], f"branch:{row['branch_id']}"):
                pipe.publish("orders:" + audience, row["status"])
            pipe.execute()
    except redis.RedisError:
        # A missed refresh must not turn a committed order into a failed checkout.
        logging.getLogger(__name__).warning("Order update missed by Redis", exc_info=True)


def next_step(row):
    return {
        "confirmed": "preparing",
        "preparing": "ready",
        "ready": "completed" if row["method"] == "pickup" else "delivering",
        "delivering": "completed",
    }.get(row["status"])


def record(c, row, status, actor, message, reason=None, tracking=None):
    stamp = datetime.now(UTC)
    step = {"status": status, "at": stamp.isoformat(), "actor": actor}
    updated = c.execute(
        """UPDATE orders SET status=%s, reason=%s,tracking=coalesce(%s,tracking),
        completed_at=%s, timeline=timeline || %s
        WHERE id=%s RETURNING *""",
        (
            status,
            reason,
            tracking,
            stamp if status == "completed" else None,
            Jsonb([step]),
            row["id"],
        ),
    ).fetchone()
    event = {"oid": row["id"], "uid": row["uid"], "message": message, "status": status}
    # One outbox entry per status. Replayed deliveries are deduplicated by the inbox.
    c.execute(
        "INSERT INTO outbox(oid,payload) VALUES (%s,%s)",
        (row["id"] + ":" + status, Jsonb(event)),
    )
    return updated
