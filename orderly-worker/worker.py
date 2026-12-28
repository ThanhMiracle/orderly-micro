import json
import logging
import time

import pika
from broker import QUEUE, connect
from common import call, db
from flow import publish_change, record

log = logging.getLogger(__name__)


def fulfill(order):
    oid = order["id"]
    items = {str(line["id"]): line["qty"] for line in order["lines"]}
    held = call(
        "inventory",
        "/internal/reserve/" + oid,
        {"items": items, "branch_id": order["branch_id"]},
    )
    if not held["ok"]:
        return "cancelled", "Không đủ hàng trong kho", None
    charge = call(
        "payments",
        "/internal/charge/" + oid,
        {"amount": order["total"], "decline": order["decline"]},
    )
    call("inventory", "/internal/finish/" + oid, charge)
    if not charge["paid"]:
        return "cancelled", "Thanh toán bị từ chối, đã hoàn tồn kho", None
    parcel = (
        {"tracking": None}
        if order["method"] == "pickup"
        else call("shipping", "/internal/ship/" + oid, {"address": order["address"]})
    )
    call("cart", f"/internal/clear/{order['uid']}/{order['version']}", {})
    return "confirmed", None, parcel["tracking"]


def process_one():
    # Effects in other services are idempotent by order ID. A crash before COMMIT
    # leaves a pending row that the next worker can safely replay.
    with db() as c:
        row = c.execute("""SELECT * FROM orders WHERE status='pending' AND retry_at<=now()
                          ORDER BY created LIMIT 1 FOR UPDATE SKIP LOCKED""").fetchone()
        if not row:
            return False
        oid = row["id"]
        try:
            status, reason, tracking = fulfill(row)
        except Exception:
            log.exception("Retrying order %s", oid)
            c.execute(
                "UPDATE orders SET retry_at=now()+interval '5 seconds' WHERE id=%s",
                (oid,),
            )
            return True
        updated = record(
            c,
            row,
            status,
            "system",
            reason or "Đã xác nhận đơn, đang chờ bếp tiếp nhận",
            reason,
            tracking,
        )
    publish_change(updated)
    print(oid, status, flush=True)
    return True


def publish_one():
    # At-least-once delivery. Notification service deduplicates by oid.
    with db() as c:
        row = c.execute(
            "SELECT * FROM outbox WHERE NOT sent LIMIT 1 FOR UPDATE SKIP LOCKED"
        ).fetchone()
        if not row:
            return False
        connection, channel = connect()
        try:
            channel.confirm_delivery()
            channel.basic_publish(
                "",
                QUEUE,
                json.dumps(row["payload"]).encode(),
                properties=pika.BasicProperties(delivery_mode=2),
                mandatory=True,
            )
            c.execute("UPDATE outbox SET sent=true WHERE oid=%s", (row["oid"],))
        finally:
            connection.close()
        return True


def run():
    next_publish = 0
    while True:
        try:
            busy = process_one()
            if time.monotonic() >= next_publish:
                try:
                    busy = publish_one() or busy
                except Exception:
                    log.exception("Outbox delivery deferred")
                    next_publish = time.monotonic() + 5
            if not busy:
                time.sleep(0.5)
        except Exception:
            log.exception("Worker will retry")
            time.sleep(3)
