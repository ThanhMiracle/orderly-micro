import logging
import os

import redis.asyncio as redis
from common import identity
from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from httpx import HTTPError
from redis.exceptions import RedisError
from starlette.concurrency import run_in_threadpool


def stream(audience, actor, authorization):
    async def updates():
        try:
            async with redis.Redis(
                password=os.getenv("REDIS_PASSWORD"),
                host=os.getenv("REDIS_HOST", "redis"),
                socket_connect_timeout=2,
                socket_timeout=20,
            ) as client, client.pubsub() as sub:
                await sub.subscribe("orders:" + audience)
                while True:
                    message = await sub.get_message(timeout=15)
                    if message and message["type"] == "subscribe":
                        # Refresh after Redis acknowledges the subscription, including reconnects.
                        yield "data: ready\n\n"
                        continue

                    # Revoke an open stream on logout, role or branch changes.
                    current = await run_in_threadpool(identity, authorization)
                    if current != actor:
                        return
                    if message and message["type"] == "message":
                        yield "data: changed\n\n"
                    else:
                        yield ": keepalive\n\n"
        except (HTTPException, HTTPError):
            return
        except RedisError:
            logging.getLogger(__name__).warning("Redis order subscription lost", exc_info=True)

    return StreamingResponse(
        updates(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
