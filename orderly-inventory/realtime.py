import logging
import os

import redis
import redis.asyncio as async_redis
from common import identity
from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from httpx import HTTPError
from redis.backoff import NoBackoff
from redis.retry import Retry
from starlette.concurrency import run_in_threadpool

host = os.getenv("REDIS_HOST", "redis")
log = logging.getLogger(__name__)
events = redis.Redis(
    password=os.getenv("REDIS_PASSWORD"),
    host=host,
    socket_connect_timeout=0.5,
    socket_timeout=0.5,
    retry=Retry(NoBackoff(), 0),
)


def publish_stock(branch):
    """Publish only after commit. No order, account or private stock data is sent."""
    try:
        with events.pipeline(transaction=False) as pipe:
            pipe.publish(f"menu:branch:{branch}", "stock")
            pipe.publish("menu:summary", "stock")
            pipe.execute()
    except redis.RedisError:
        log.warning("Redis stock signal failed", exc_info=True)


def menu_stream(branch, actor, authorization):
    channels = ("menu:catalog", f"menu:branch:{branch}" if branch else "menu:summary")

    async def updates():
        try:
            async with async_redis.Redis(
                password=os.getenv("REDIS_PASSWORD"),
                host=host, socket_connect_timeout=2, socket_timeout=20, decode_responses=True
            ) as client, client.pubsub() as sub:
                await sub.subscribe(*channels)
                while True:
                    message = await sub.get_message(timeout=15)
                    if message and message["type"] == "subscribe":
                        # Refresh after both subscriptions are live, also on Redis reconnect.
                        if message["data"] == len(channels):
                            yield "data: ready\n\n"
                        continue
                    # Check the admin-only feed before each signal. Public signals
                    # contain no private data, so verify that session at idle time.
                    if not message or branch is None:
                        if await run_in_threadpool(identity, authorization) != actor:
                            return
                    if not message:
                        yield ": keepalive\n\n"
                    elif message["type"] == "message":
                        if message["channel"] == "menu:catalog":
                            yield "data: changed\n\n"
                        else:
                            yield "data: stock\n\n"
        except (HTTPException, HTTPError):
            return
        except redis.RedisError:
            log.warning("Redis menu subscription lost", exc_info=True)

    return StreamingResponse(
        updates(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
