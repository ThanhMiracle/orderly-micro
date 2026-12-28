"""Exercise Redis Pub/Sub through the web gateway on an isolated Compose stack."""

import os
from contextlib import ExitStack
from getpass import getpass
from urllib.request import Request, urlopen
from uuid import uuid4

import roles
import smoke as s

MINE = "/api/orders/events"
MANAGE = "/api/orders/manage/events"


def expect(stream, event):
    while True:
        line = stream.readline()
        assert line, "Order stream closed"
        if line.startswith(b":") or not line.strip():
            continue
        assert line.strip() == b"data: " + event, line
        assert stream.readline() == b"\n"
        return


def subscribe(stack, token, path):
    req = Request(s.BASE + path, headers={"Authorization": "Bearer " + token})
    stream = stack.enter_context(urlopen(req, timeout=5))
    assert stream.headers.get_content_type() == "text/event-stream"
    expect(stream, b"ready")
    return stream


def main():
    admin = roles.login(
        os.getenv("TEST_ADMIN_USERNAME", "admin"),
        os.getenv("TEST_ADMIN_PASSWORD") or getpass("Mật khẩu admin cho lab: "),
    )
    s.api(MINE, expected=401)
    s.token = admin
    name = "live" + roles.suffix
    employee = s.api(
        "/api/auth/users",
        {"name": name, "password": roles.pw, "branch_id": 1, "role": "staff"},
        expected=201,
    )
    staff = roles.login(name, roles.pw)
    customer = roles.signup("buyer" + roles.suffix)
    guest = s.api("/api/auth/guest", {})["token"]
    s.token = customer
    s.api(MANAGE, expected=403)
    s.token = staff
    s.api(MANAGE + "?branch_id=2", expected=403)
    with ExitStack() as stack:
        mine = subscribe(stack, customer, MINE)
        store = subscribe(stack, staff, MANAGE)
        all_stores = subscribe(stack, admin, MANAGE)
        other_store = subscribe(stack, admin, MANAGE + "?branch_id=2")
        other_customer = subscribe(stack, guest, MINE)

        def changed():
            for stream in (mine, store, all_stores):
                expect(stream, b"changed")

        s.token = customer
        oid = roles.create_order("standard", 1)
        changed()  # Checkout committed.
        changed()  # Worker committed.
        assert s.api("/api/orders")[0]["status"] == "confirmed"
        for status in ("preparing", "ready", "delivering", "completed"):
            s.token = staff
            roles.progress(oid, status)
            changed()
            s.token = customer
            assert s.api("/api/orders")[0]["status"] == status
        print("PASS checkout, worker and staff updates for all three roles")

        s.token = admin
        s.api("/api/auth/users/" + employee["uid"], {"role": "customer"}, "PATCH")
        s.token = customer
        cart = s.api("/api/cart/3", {"qty": 1}, "PUT")
        order = s.api(
            "/api/orders",
            {
                "branch_id": 1,
                "recipient": "An",
                "phone": "0900000000",
                "method": "pickup",
                "version": cart["version"],
                "decline": True,
            },
            key=uuid4().hex,
            expected=202,
        )
        for _ in range(2):
            expect(mine, b"changed")
            expect(all_stores, b"changed")
        assert s.api("/api/orders")[0]["status"] == "cancelled"
        assert not store.read(), "Revoked staff stream still active"
        assert order["id"] != oid
        for stream in (other_store, other_customer):
            try:
                expect(stream, b"changed")
            except TimeoutError:
                continue
            raise AssertionError("Order event crossed account or branch boundary")
        print("PASS cancellation, role revocation, customer and branch isolation")


if __name__ == "__main__":
    main()
