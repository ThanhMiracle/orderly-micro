import os

import pika

QUEUE = "orderly.notifications"


def connect():
    params = pika.URLParameters(
        os.getenv("AMQP_URL", "amqp://orderly:local_rabbit@rabbitmq:5672/%2F")
    )
    params.blocked_connection_timeout = 6
    conn = pika.BlockingConnection(params)
    ch = conn.channel()
    ch.queue_declare(queue=QUEUE, durable=True)
    return conn, ch
