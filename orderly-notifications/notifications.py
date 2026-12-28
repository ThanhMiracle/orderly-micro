import json
import logging
import threading
import time
from typing import Annotated

from broker import QUEUE, connect
from common import db, user
from fastapi import APIRouter, Depends

log = logging.getLogger(__name__)

ready = threading.Event()
router = APIRouter()


def init():
    with db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS messages (
           oid text, status text, uid text, message text, created timestamptz DEFAULT now(), PRIMARY KEY(oid,status))""")


@router.get("/api/notifications")
def inbox(uid: Annotated[str, Depends(user)]):
    with db() as c:
        return c.execute(
            "SELECT oid,status,message,created FROM messages WHERE uid=%s ORDER BY created DESC LIMIT 50",
            (uid,),
        ).fetchall()


def receive(channel, method, properties, body):
    event = json.loads(body)
    with db() as c:
        c.execute(
            "INSERT INTO messages (oid,uid,message,status) VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING",
            (event["oid"], event["uid"], event["message"], event["status"]),
        )
    channel.basic_ack(method.delivery_tag)


def consume():
    while True:
        connection = None
        try:
            connection, ch = connect()
            ch.basic_qos(prefetch_count=8)
            ch.basic_consume(QUEUE, receive)
            ready.set()
            ch.start_consuming()
        except Exception:
            log.exception("Consumer reconnecting")
        finally:
            ready.clear()
            if connection and connection.is_open:
                try:
                    connection.close()
                except Exception:
                    log.exception("AMQP close")
        time.sleep(3)
